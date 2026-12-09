"""Read an explicitly configured local review case without uploading its contents.

No case, product or company data is bundled here. The main case JSON retains its
existing fields. Optional local story and causal-review sidecars add presentation
data; they never turn a hypothesis into a confirmed cause or a source cell into
an analytical run. Consumers should show ``public_sources`` by default and reveal
original paths only through an explicit source-details action.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
from math import isfinite
import os
from pathlib import Path
import re
from typing import Any

ENVIRONMENT_KEY = "VCC_REVIEW_CASE_PATH"
MAX_CASE_BYTES = 8 * 1024 * 1024
MAX_SIDECAR_BYTES = 4 * 1024 * 1024
MAX_RECORDS = 20000
MAX_STORIES = 12
MAX_NODES = 200000
STORY_KINDS = ("formulation", "impurities", "preparation", "stability")
_COMPANIONS = {
    "methods": "VCC_기시법_원인검토.json",
    "impurities": "VCC_유연물질_원인검토.json",
}


class CaseDataError(ValueError):
    """A local case is unreadable or does not satisfy the data contract."""


def _local_path(value: str | Path) -> Path:
    raw = os.fspath(value)
    if not isinstance(raw, str) or not raw.strip():
        raise CaseDataError("A local JSON file path is required")
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw) or raw.startswith(("//", "\\\\")):
        raise CaseDataError("Only local file paths are supported")
    try:
        path = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError, ValueError) as exc:
        raise CaseDataError("The local case path could not be resolved") from exc
    if path.suffix.lower() != ".json":
        raise CaseDataError("The local case must be a JSON file")
    return path


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise CaseDataError("Duplicate JSON keys are not supported")
        result[key] = value
    return result


def _invalid_constant(value):
    raise CaseDataError("Nonfinite JSON numbers are not supported")


def _check_tree(value: Any) -> None:
    pending = [(value, 0)]
    count = 0
    while pending:
        node, depth = pending.pop()
        count += 1
        if count > MAX_NODES or depth > 60:
            raise CaseDataError("The case has too many nested data fields")
        if isinstance(node, dict):
            pending.extend((v, depth + 1) for v in node.values())
        elif isinstance(node, list):
            pending.extend((v, depth + 1) for v in node)
        elif isinstance(node, float) and not isfinite(node):
            raise CaseDataError("Nonfinite JSON numbers are not supported")


def _read_json(path: Path, limit: int, fingerprints: list | None = None, role: str = "") -> dict[str, Any]:
    try:
        if not path.is_file() or path.stat().st_size > limit:
            raise CaseDataError("The local JSON is missing, is not a file, or exceeds the size limit")
        # Bounded read also checks files that grow after stat(). Referenced paths
        # inside the JSON are metadata and are never opened by this loader.
        with path.open("rb") as stream:
            content = stream.read(limit + 1)
        if len(content) > limit:
            raise CaseDataError("The local JSON exceeds the size limit")
        if fingerprints is not None:
            fingerprints.append([role, sha256(content).hexdigest()])
        data = json.loads(content.decode("utf-8-sig"), object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant)
    except CaseDataError:
        raise
    except (OSError, UnicodeError, ValueError, RecursionError) as exc:
        raise CaseDataError("The local JSON could not be read") from exc
    if not isinstance(data, dict):
        raise CaseDataError("The local JSON must contain an object")
    _check_tree(data)
    return data


def _text(value: Any, limit: int = 4000) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        raise CaseDataError("Expected a text or numeric display value")
    text = str(value).strip()
    if len(text) > limit:
        raise CaseDataError("A display field exceeds the text limit")
    return text


def _records(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key, [])
    if not isinstance(value, list) or len(value) > MAX_RECORDS or any(not isinstance(record, dict) for record in value):
        raise CaseDataError(key + " must be a bounded list of objects")
    return deepcopy(value)


def _texts(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if not isinstance(value, list) or len(value) > 100:
        raise CaseDataError("Expected a bounded list of text fields")
    return [_text(item) for item in value]


def _normal_previews(story: dict[str, Any], source_ids: set[str], directory: Path) -> list[dict[str, str]]:
    previews = _records(story, "previews")
    if len(previews) > 4:
        raise CaseDataError("A story contains too many source previews")
    result = []
    for preview in previews:
        raw = _text(preview.get("path"))
        candidate = Path(raw)
        if not raw or candidate.is_absolute() or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", raw) or raw.startswith(("//", "\\\\")) or ".." in candidate.parts:
            raise CaseDataError("Source preview paths must stay relative to the local case folder")
        try:
            resolved = (directory / candidate).resolve()
        except (OSError, ValueError, RuntimeError) as exc:
            raise CaseDataError("The local source preview path could not be resolved") from exc
        if not resolved.is_relative_to(directory) or resolved.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            raise CaseDataError("Unsupported or out-of-folder source preview")
        try:
            if not resolved.is_file() or resolved.stat().st_size > MAX_CASE_BYTES:
                raise CaseDataError("The source preview is missing or exceeds the size limit")
            with resolved.open("rb") as stream:
                header = stream.read(16)
        except OSError as exc:
            raise CaseDataError("The local source preview could not be read") from exc
        valid = header.startswith(b"\x89PNG\r\n\x1a\n") if resolved.suffix.lower() == ".png" else header.startswith(b"\xff\xd8") if resolved.suffix.lower() in {".jpg", ".jpeg"} else header.startswith(b"RIFF") and header[8:12] == b"WEBP"
        if not valid:
            raise CaseDataError("The source preview does not match a supported image format")
        source_id = _text(preview.get("source_id"))
        if source_id and source_id not in source_ids:
            raise CaseDataError("A preview references an unknown source ID")
        result.append({"source_id": source_id, "location": _text(preview.get("location")), "caption": _text(preview.get("caption")), "path": str(resolved), "relative_path": raw})
    return result


def _normal_story(story: dict[str, Any], source_ids: set[str], directory: Path) -> dict[str, Any]:
    if not isinstance(story, dict) or story.get("kind") not in STORY_KINDS:
        raise CaseDataError("Each review story needs a supported kind")
    id, title = _text(story.get("id"), 120), _text(story.get("title"), 200)
    if not id or not title:
        raise CaseDataError("Each review story needs an ID and title")
    result = {"id": id, "title": title, "subtitle": _text(story.get("subtitle")), "kind": story["kind"], "issue_ids": _texts(story.get("issue_ids"))}
    definitions = {
        "facts": ("label", "value", "source_id", "location"),
        "evidence_nodes": ("label", "detail", "status"),
        "hypotheses": ("title", "mechanism", "expected_evidence", "status"),
        "checks": ("question", "evidence", "discriminates"),
    }
    for key, fields in definitions.items():
        values = _records(story, key)
        if len(values) > 40:
            raise CaseDataError("A review story contains too many presentation records")
        result[key] = []
        for value in values:
            row = {field: _text(value.get(field)) for field in fields}
            if key == "facts" and row["source_id"] and row["source_id"] not in source_ids:
                raise CaseDataError("A story fact references an unknown source ID")
            if key == "hypotheses":
                if row["status"] not in {"", "candidate"}:
                    raise CaseDataError("Story hypotheses must remain candidate hypotheses")
                row["status"] = "candidate"
            result[key].append(row)
    impact = story.get("impact", {})
    if not isinstance(impact, dict):
        raise CaseDataError("A story impact must contain an object")
    result["impact"] = {"known": _texts(impact.get("known")), "unknown": _texts(impact.get("unknown")), "next_action": _text(impact.get("next_action"))}
    graphic = story.get("graphic", {})
    if not isinstance(graphic, dict):
        raise CaseDataError("A story graphic must contain JSON data")
    result["graphic"] = deepcopy(graphic)
    result["previews"] = _normal_previews(story, source_ids, directory)
    return result


def _story_sidecars(path: Path) -> list[Path]:
    stem = path.stem
    prefix = stem.removesuffix("_case_data")
    return list(dict.fromkeys((path.with_name(prefix + "_review_stories.json"), path.with_name(stem + "_review_stories.json"), path.with_name("review_stories.json"))))


def _companion_reviews(path: Path, warnings: list[str], fingerprints: list) -> dict[str, Any]:
    reviews = {}
    for key, filename in _COMPANIONS.items():
        candidate = path.parent / "VCC개선검토" / filename
        if not candidate.exists():
            continue
        try:
            review = _read_json(candidate, MAX_SIDECAR_BYTES, fingerprints, key)
            collection = "cases" if key == "methods" else "competing_hypotheses"
            _records(review, collection)
            reviews[key] = review
        except CaseDataError:
            warnings.append("Optional " + key + " review data could not be read; original case data remains available.")
    return reviews


def _auto_stories(data: dict[str, Any], reviews: dict[str, Any]) -> list[dict[str, Any]]:
    """Conservative fallback: select supplied facts, never invent case numbers."""
    patterns = {
        "formulation": r"처방|총질량|질량.*분모|formulation|composition",
        "impurities": r"유연물질.*결과|유연.*차이|impurity.*result|impurit.*differ",
        "preparation": r"표준액|조제|희석|농도|preparation|dilution|concentration",
        "stability": r"안정성.*공란|개월.*안정성|stability|shelf.life",
    }
    stories = []
    issues = data["issues"]
    method_cases = reviews.get("methods", {}).get("cases", [])
    for kind, pattern in patterns.items():
        issue = next((item for item in issues if re.search(pattern, str(item.get("title", "")), re.I)), None)
        if issue is None:
            continue
        finding = str(issue.get("finding", ""))
        facts = [{"label": "원문 차이", "value": finding, "source_id": "", "location": str(issue.get("source", ""))}]
        hypotheses, checks = [], []
        related = next((item for item in method_cases if isinstance(item, dict) and re.search(pattern, str(item.get("issue", "")), re.I)), {}) if isinstance(method_cases, list) else {}
        candidates = related.get("competing_hypotheses", [])
        if not candidates and kind == "impurities":
            candidates = reviews.get("impurities", {}).get("competing_hypotheses", [])
        if isinstance(candidates, list):
            for candidate in candidates[:3]:
                if not isinstance(candidate, dict):
                    continue
                evidence = candidate.get("discriminating_evidence", [])
                if isinstance(evidence, list):
                    evidence_text = "; ".join(str(item) for item in evidence[:3])
                else:
                    evidence_text = str(evidence)
                hypotheses.append({"title": str(candidate.get("title", candidate.get("hypothesis", "검증할 원인 후보"))), "mechanism": str(candidate.get("impact_condition", "원문 차이의 원인은 아직 확인되지 않았습니다.")), "expected_evidence": evidence_text or str(issue.get("request", "")), "status": "candidate"})
        checks.append({"question": "어떤 원자료가 원인 후보를 구분하는가?", "evidence": str(issue.get("request", "")), "discriminates": "문서에 기재된 차이와 실제 배치에 적용된 조건을 구분"})
        stories.append({"id": "review_" + kind, "title": str(issue.get("title", kind)), "subtitle": "기재된 사실과 원인 후보를 나누어 검토합니다.", "issue_ids": [str(issue.get("id", ""))], "kind": kind, "facts": facts, "evidence_nodes": [{"label": "원문 차이", "detail": finding, "status": "unresolved"}], "hypotheses": hypotheses, "checks": checks, "impact": {"known": [finding], "unknown": [str(issue.get("impact", "원인과 실제 적용 범위는 미확인"))], "next_action": str(issue.get("request", ""))}, "graphic": {"type": "comparison", "items": [{"label": "확인할 차이", "value": finding, "detail": "원인 미확정", "status": "unresolved"}]}})
    return stories


def load_case(path: str | Path) -> dict[str, Any]:
    """Load one local case plus optional sibling review data; do not mutate files."""
    local = _local_path(path)
    fingerprints = []
    data = _read_json(local, MAX_CASE_BYTES, fingerprints, "case")
    if type(data.get("schema")) is not int or data["schema"] != 1:
        raise CaseDataError("Unsupported local case schema")
    normalized = deepcopy(data)
    normalized["name"] = _text(data.get("name", data.get("case")), 256)
    if not normalized["name"]:
        raise CaseDataError("The local case needs a name")
    workspace = data.get("analytical_workspace", {})
    if not isinstance(workspace, dict):
        raise CaseDataError("The analytical workspace must contain an object")
    product = data.get("product", workspace.get("product", {}))
    if not isinstance(product, dict):
        raise CaseDataError("The case product must contain an object")
    normalized["product"] = deepcopy(product)
    for key in ("sources", "issues", "observations", "calculations", "comparisons", "methods"):
        normalized[key] = _records(data, key)
    normalized["public_sources"] = [{"id": _text(source.get("id")), "title": _text(source.get("title")), "status": _text(source.get("status"))} for source in normalized["sources"]]
    registered_ids = [source["id"] for source in normalized["public_sources"] if source["id"]]
    if len(set(registered_ids)) != len(registered_ids):
        raise CaseDataError("Source IDs must be unique")
    normalized["show_source_paths"] = False
    normalized["warnings"] = []
    reviews = _companion_reviews(local, normalized["warnings"], fingerprints)
    normalized["causal_reviews"] = reviews
    normalized["investigations"] = deepcopy(data.get("investigations", reviews.get("methods", {}).get("cases", [])))
    if not isinstance(normalized["investigations"], list) or any(not isinstance(item, dict) for item in normalized["investigations"]):
        raise CaseDataError("Investigations must contain a list of objects")
    stories = data.get("stories")
    for candidate in _story_sidecars(local):
        if candidate.exists():
            sidecar = _read_json(candidate, MAX_SIDECAR_BYTES, fingerprints, "stories")
            if type(sidecar.get("schema")) is not int or sidecar["schema"] != 1:
                raise CaseDataError("Unsupported review story schema")
            stories = sidecar.get("stories")
            break
    if stories is None:
        stories = _auto_stories(normalized, reviews)
    if not isinstance(stories, list) or len(stories) > MAX_STORIES:
        raise CaseDataError("Review stories must contain a bounded list")
    source_ids = {_text(source.get("id")) for source in normalized["sources"] if source.get("id")}
    normalized["stories"] = [_normal_story(story, source_ids, local.parent) for story in stories]
    if len({story["id"] for story in normalized["stories"]}) != len(normalized["stories"]):
        raise CaseDataError("Review story IDs must be unique")
    normalized["review_status"] = "source_review_only; cause_and_batch_disposition_not_established"
    normalized["case_fingerprint"] = sha256(json.dumps(fingerprints, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
    normalized["fingerprint_scope"] = "Loaded case, story and companion JSON bytes; original source and preview image files are not rehashed"
    return normalized


def load_configured_case() -> dict[str, Any] | None:
    """Return None when no local case is explicitly configured."""
    configured = os.environ.get(ENVIRONMENT_KEY, "").strip()
    return load_case(configured) if configured else None
