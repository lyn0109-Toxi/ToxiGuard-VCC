"""Private, local-only Sokcheong dossier reader and review-only comparisons.

No original documents, profile defaults, persistent stores or external services
are changed. Only load_live can attach validated live-api verification. Uploaded
or file-based copies always remain unverified snapshots.
"""
from __future__ import annotations

import copy
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.error import URLError, HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

MAX_BYTES = 2 * 1024 * 1024
API_PATH = "/api/work-materials/reviews/sokcheong"
HASH = re.compile(r"^[a-f0-9]{64}$")
RULES = {"gte", "lte", "between", "qualitative"}
SCOPES = {"summary", "detail-mean", "detail-individual", "qualitative"}


class DossierError(ValueError):
    """A bounded, user-actionable read or schema failure."""


def _require(condition, message):
    if not condition:
        raise DossierError(message)


def _text(value, name, optional=False):
    _require(isinstance(value, str) and (optional or bool(value.strip())) and len(value) <= 24000,
             f"Invalid text: {name}")


def _localized(value, name):
    _require(isinstance(value, dict), f"Expected Korean/English text: {name}")
    for lang in ("ko", "en"):
        _text(value.get(lang), f"{name}.{lang}", optional=True)


def label(value, language="ko"):
    if isinstance(value, dict):
        return str(value.get("en" if language == "en" else "ko", ""))
    return str(value) if value is not None else ""


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _rows(value, name, limit=600):
    _require(isinstance(value, list) and len(value) <= limit, f"Invalid list: {name}")
    ids = set()
    for row in value:
        _require(isinstance(row, dict), f"Invalid record: {name}")
        _text(row.get("id"), f"{name}.id")
        _require(row["id"] not in ids, f"Duplicate ID: {name}")
        ids.add(row["id"])
    return value


def _evidence(records, sources, name):
    _require(isinstance(records, list) and len(records) <= 80, f"Invalid evidence list: {name}")
    for evidence in records:
        _require(isinstance(evidence, dict) and evidence.get("documentId") in sources,
                 f"Unknown source: {name}")
        _require(isinstance(evidence.get("sha256"), str) and HASH.fullmatch(evidence["sha256"]),
                 f"Invalid evidence hash: {name}")
        page, locator = evidence.get("page"), evidence.get("locator")
        _require(page is None or (isinstance(page, int) and not isinstance(page, bool) and page > 0),
                 f"Invalid source page: {name}")
        _require(locator is None or isinstance(locator, (str, dict)), f"Invalid source locator: {name}")
        _require(page is not None or bool(locator), f"Missing source location: {name}")


def validate_dossier(data):
    _require(isinstance(data, dict), "Expected a dossier object")
    _require(type(data.get("version")) is int and data["version"] == 1, "Unsupported dossier version")
    _require(data.get("kind") == "sokcheong-method-review", "Unexpected dossier kind")
    _require(data.get("approval") is False, "A dossier must explicitly remain unapproved")
    _require(data.get("audience") == "external-review-draft", "Unexpected review audience")
    _text(data.get("id"), "id")
    _require(isinstance(data.get("revision"), (str, int)) and not isinstance(data.get("revision"), bool),
             "Missing dossier revision")
    _localized(data.get("title"), "title")
    _localized(data.get("summary"), "summary")
    source_rows = _rows(data.get("sources"), "sources", 100)
    sources = {source["id"]: source for source in source_rows}
    for source in source_rows:
        _require(isinstance(source.get("sha256"), str) and HASH.fullmatch(source["sha256"]), "Invalid source hash")
        _require(isinstance(source.get("label"), (str, dict)), "Missing source label")
        _text(source.get("role"), "source.role")
        _text(source.get("variant"), "source.variant")
    for guidance in _rows(data.get("guidance", []), "guidance", 40):
        _require(isinstance(guidance.get("title"), (str, dict)), "Missing guidance title")
        parsed = urlsplit(str(guidance.get("url", "")))
        _require(parsed.scheme == "https" and bool(parsed.hostname) and not parsed.username and not parsed.password,
                 "Guidance links must be HTTPS URLs without credentials")
    variants = _rows(data.get("variants"), "variants", 2)
    _require(bool(variants), "No product variant supplied")
    for variant in variants:
        _require(variant["id"] in {"care", "cue"}, "Unknown product variant")
        _localized(variant.get("title"), "variant.title")
        identity = variant.get("identity")
        _require(isinstance(identity, dict), "Missing product identity")
        _text(identity.get("specificationProductLabel"), "identity.specificationProductLabel")
        _text(identity.get("validationProductLabel"), "identity.validationProductLabel")
        _require(identity.get("mappingStatus") == "unconfirmed", "Product mapping must remain explicitly unconfirmed")
        _localized(identity.get("note"), "identity.note")
        for item in _rows(variant.get("specificationItems"), "specificationItems"):
            for name in ("name", "method", "criterion", "purpose"):
                _localized(item.get(name), f"specification.{name}")
            rationale = item.get("rationale")
            _require(isinstance(rationale, dict) and rationale.get("status") in {"documented", "partial", "not-documented"},
                     "Invalid rationale status")
            if rationale.get("documented") is not None:
                _localized(rationale["documented"], "rationale.documented")
            for name in ("interpretation", "missing"):
                _localized(rationale.get(name), f"rationale.{name}")
            _evidence(item.get("evidence"), sources, "specification")
        for row in _rows(variant.get("validationRows"), "validationRows"):
            for name in ("analyte", "group", "characteristic", "metric"):
                _require(isinstance(row.get(name), (str, dict)), f"Missing validation field: {name}")
            criterion, result = row.get("criterion"), row.get("result")
            _require(criterion is None or (isinstance(criterion, dict) and criterion.get("rule") in RULES),
                     "Invalid validation criterion")
            _require(isinstance(result, dict), "Invalid validation result")
            for obj, keys in ((criterion or {}, ("min", "max")), (result, ("value", "min", "max"))):
                for key in keys:
                    _require(obj.get(key) is None or _number(obj[key]), "Numeric fields must be finite numbers, never qualifiers")
                if obj.get("min") is not None and obj.get("max") is not None:
                    _require(obj["min"] <= obj["max"], "Reversed numeric range")
            _require(row.get("resultScope") in SCOPES, "Unknown result scope")
            _require("criterionConflict" not in row or type(row["criterionConflict"]) is bool, "Invalid conflict flag")
            _localized(row.get("note"), "validation.note")
            _evidence(row.get("evidence"), sources, "validation")
        for item in _rows(variant.get("interpretation"), "interpretation"):
            _require(item.get("kind") in {"document-fact", "reviewer-interpretation", "unresolved"}, "Unknown interpretation kind")
            _require(item.get("priority") in {"attention", "info"}, "Unknown review priority")
            _localized(item.get("title"), "interpretation.title")
            _localized(item.get("text"), "interpretation.text")
            _evidence(item.get("evidence"), sources, "interpretation")
        for question in _rows(variant.get("questions"), "questions"):
            _localized(question.get("text"), "question.text")
            _evidence(question.get("evidence"), sources, "question")
    cleaned = copy.deepcopy(data)
    cleaned.pop("verification", None)
    return cleaned


def evidence_issues(dossier):
    sources = {source["id"]: source["sha256"] for source in dossier["sources"]}
    issues = []
    for variant in dossier["variants"]:
        for collection in ("specificationItems", "validationRows", "interpretation", "questions"):
            for row in variant[collection]:
                for evidence in row["evidence"]:
                    if sources.get(evidence["documentId"]) != evidence["sha256"]:
                        issues.append({"variant": variant["id"], "recordId": row["id"], "documentId": evidence["documentId"]})
    return issues


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        _require(key not in result, "Duplicate JSON object key")
        result[key] = value
    return result


def _parse_float(value):
    number = float(value)
    _require(math.isfinite(number), "Non-finite JSON number")
    return number


def _verified_at(value):
    if not isinstance(value, str):
        return False
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).tzinfo is not None
    except ValueError:
        return False


def _parse(blob):
    _require(isinstance(blob, bytes) and len(blob) <= MAX_BYTES, "Dossier exceeds the 2 MiB input limit")
    try:
        return json.loads(blob.decode("utf-8-sig"), object_pairs_hook=_unique_object, parse_float=_parse_float,
                          parse_constant=lambda value: (_ for _ in ()).throw(DossierError("Non-finite JSON number")))
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise DossierError("The dossier is not valid bounded UTF-8 JSON") from exc


def _unpack(payload):
    return payload.get("dossier", payload) if isinstance(payload, dict) else payload


def _package(dossier, verification, transport, origin=None):
    issues = evidence_issues(dossier)
    if issues and verification["status"] == "current":
        verification["status"] = "requires-recheck"
    return {"dossier": dossier, "verification": verification, "transport": transport,
            "contentHash": hashlib.sha256(json.dumps(dossier, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
            "evidenceIssues": issues, "origin": origin}


def load_snapshot_bytes(blob):
    """Never trust verification carried by a file or an uploaded JSON copy."""
    dossier = validate_dossier(_unpack(_parse(blob)))
    verification = {"mode": "snapshot", "status": "unverified", "sources": [
        {"documentId": source["id"], "status": "unverified", "expectedHash": source["sha256"]}
        for source in dossier["sources"]]}
    return _package(dossier, verification, "snapshot")


def load_private_path(path):
    try:
        resolved = Path(path).expanduser()
        _require(resolved.is_absolute(), "Configure an absolute private dossier path")
        resolved = resolved.resolve(strict=True)
        _require(not {"dist", "public", "static", "assets"}.intersection(resolved.parts), "Read the dossier from a private location")
        _require(resolved.is_file() and resolved.stat().st_size <= MAX_BYTES, "Private dossier is unavailable or too large")
        return load_snapshot_bytes(resolved.read_bytes())
    except (OSError, RuntimeError) as exc:
        raise DossierError("The configured private dossier file could not be read") from exc


def validate_local_url(url):
    try:
        parsed = urlsplit(url)
        _require(parsed.scheme == "http" and parsed.hostname in {"localhost", "127.0.0.1", "::1"}, "Only an explicit loopback HTTP dossier API is allowed")
        _require(not parsed.username and not parsed.password and not parsed.query and not parsed.fragment, "API URLs cannot contain credentials, queries or fragments")
        _require(parsed.path == API_PATH and (parsed.port is None or 1 <= parsed.port <= 65535), "Unexpected dossier API path or port")
        return parsed
    except (ValueError, TypeError) as exc:
        if isinstance(exc, DossierError):
            raise
        raise DossierError("Invalid local dossier API URL") from exc


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise DossierError("Dossier API redirects are not allowed")


def _read_url(url):
    opener = build_opener(ProxyHandler({}), _NoRedirect())
    try:
        with opener.open(url, timeout=15) as response:
            return response.read(MAX_BYTES + 1)
    except (URLError, HTTPError, OSError, TimeoutError) as exc:
        raise DossierError("The local NORA dossier API could not be read; keep this page as unverified") from exc


def load_live(url, fetch_bytes=None):
    """The only path that can retain a validated live-api hash attestation."""
    parsed = validate_local_url(url)
    payload = _parse((fetch_bytes or _read_url)(url))
    dossier = validate_dossier(_unpack(payload))
    attestation = payload.get("verification", {})
    records = attestation.get("sources", []) if isinstance(attestation, dict) else []
    _require(isinstance(records, list), "Invalid API source verification")
    by_id = {}
    for record in records:
        _require(isinstance(record, dict) and isinstance(record.get("documentId"), str), "Invalid API source verification")
        _require(record["documentId"] not in by_id, "Duplicate API source verification")
        by_id[record["documentId"]] = record
    checked = []
    for source in dossier["sources"]:
        record = by_id.get(source["id"], {})
        current = (record.get("status") == "current" and record.get("expectedHash") == source["sha256"]
                   and record.get("actualHash") == source["sha256"] and _verified_at(record.get("verifiedAt")))
        checked.append({"documentId": source["id"], "status": "current" if current else "requires-recheck",
                        "expectedHash": source["sha256"], "actualHash": record.get("actualHash"),
                        "verifiedAt": record.get("verifiedAt")})
    current = bool(checked) and all(record["status"] == "current" for record in checked)
    current = current and attestation.get("mode") == "live-api" and attestation.get("status") == "current"
    verification = {"mode": "live-api", "status": "current" if current else "requires-recheck", "sources": checked}
    return _package(dossier, verification, "live-api", f"{parsed.scheme}://{parsed.netloc}")


def compare_validation(row):
    """Compare this row's own supplied criterion; never inherit another row/variant."""
    base = {"approval": False, "reviewOnly": True}
    if row.get("criterionConflict"):
        return {**base, "status": "criterion-conflict"}
    criterion, result = row.get("criterion"), row.get("result", {})
    if not criterion:
        return {**base, "status": "criterion-unconfirmed"}
    rule = criterion.get("rule")
    if rule == "qualitative":
        return {**base, "status": "qualitative-record" if result.get("text") else "result-missing"}
    if _number(result.get("value")):
        low = high = result["value"]
    elif _number(result.get("min")) and _number(result.get("max")):
        low, high = result["min"], result["max"]
    else:
        return {**base, "status": "result-missing"}
    if low > high:
        return {**base, "status": "invalid-range"}
    if rule == "gte" and _number(criterion.get("min")):
        within = low >= criterion["min"]
    elif rule == "lte" and _number(criterion.get("max")):
        within = high <= criterion["max"]
    elif rule == "between" and _number(criterion.get("min")) and _number(criterion.get("max")):
        within = low >= criterion["min"] and high <= criterion["max"]
    else:
        return {**base, "status": "criterion-unconfirmed"}
    return {**base, "status": "within-entered-criterion" if within else "outside-entered-criterion"}
