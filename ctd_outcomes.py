"""Source-bound quality, equivalence, stability and shelf-life visual data.

This module is a navigation and extraction layer. A reported f2, a confidence
interval, an observation duration and a proposed shelf life are different facts;
none is promoted to an approval, expiry date or in-vivo equivalence decision.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
from hashlib import sha256
import json
import math
import re

from ctd_dissolution_evidence import reported_similarity_factors
from ctd_metrics import extract_ctd_metrics
from ctd_quality_insights import extract_quality_insights

SCHEMA_VERSION = "ctd-outcomes-2026-12-14.3-regulatory-sources"
MAX_SECTIONS = 500
MAX_ROWS = 2000
MAX_RECORDS = 4000
_NUM = r"(?:\d+(?:\.\d+)?|\.\d+)"
_DURATION = rf"(?P<number>{_NUM})\s*(?P<unit>months?|years?|days?|개월|개\s*월|년|일)"
_SHELF = re.compile(
    rf"(?P<label>shelf[ -]?life|expiry\s+period|expiration\s+period|re[ -]?test\s+period|유효\s*기간|사용\s*기간|재시험\s*기간)"
    rf"(?:\s*(?:is|of|was|shall\s+be|has\s+been|set\s+at|established\s+as|proposed\s+as|proposed\s+to\s+be|:|=|은|는|을|를|으로|제조일로부터))*\s*{_DURATION}", re.I)
_SHELF_REVERSED = re.compile(
    rf"(?P<number>{_NUM})\s*[- ]?\s*(?P<unit>months?|years?|개월|개\s*월|년)\s*(?:의\s*|[- ]\s*)?(?P<label>shelf[ -]?life|re[ -]?test\s+period|유효\s*기간|사용\s*기간|재시험\s*기간)", re.I)
_STABILITY = re.compile(r"stability|안정성|장기\s*보존|가속\s*시험|가혹\s*시험|forced\s+degradation|강제\s*분해|stress\s+(?:test(?:ing|s)?|stud(?:y|ies)|conditions?)", re.I)
_BE = re.compile(r"bioequivalen|bioequivalency|생물학적\s*동등|생동", re.I)
_DISS = re.compile(r"dissolution|용출|similarity\s+factor|\bf\s*\(?\s*2\s*\)?", re.I)
_ENDPOINT = re.compile(r"\b(?:C\s*max|AUC(?:\s*0?\s*[-–_]?\s*(?:t|inf(?:inity)?|∞|last|24|72))?)\b", re.I)
_CI = re.compile(rf"(?<![\d.])(?P<lower>{_NUM})\s*(?P<lower_pct>%?)\s*(?:[-–~]|\bto\b|,)\s*(?P<upper>{_NUM})\s*(?P<upper_pct>%?)", re.I)
_CI_LABEL = re.compile(r"90\s*%\s*(?:CI|confidence\s+interval)|90\s*%?\s*신뢰\s*구간", re.I)
_QUALITATIVE_MISSING = re.compile(r"^(?:[-–—]+|n\s*/?\s*a|n\s*/?\s*t|not\s+(?:reported|tested|available)|미기재|미측정|미시험)$", re.I)
_NEGATIVE = re.compile(r"not\s+(?:bioequivalent|equivalent|similar|stable)|(?:bioequivalen\w*|equivalence)\s+(?:was\s+|is\s+)?(?:not\s+(?:demonstrated|established|confirmed)|inconclusive)|(?:failed|fails|did\s+not\s+meet|does\s+not\s+meet)|non[ -]equivalent|부적합|동등하지|비동등|안정하지|기준\s*(?:미충족|일탈)", re.I)
_POSITIVE = re.compile(r"bioequivalent|bioequivalen\w*\s+(?:was|is|has\s+been)\s+(?:demonstrated|established|confirmed)|(?:profiles?|results?)\s+(?:were|are|was|is)\s+similar|(?:was|were|is|are|remained)\s+stable|\bstable\s+(?:for|after|up\s+to)\s*\d|(?:all\s+)?(?:results|tests)\s+(?:comply|complied|conform|conformed)\b|no\s+significant\s+change|met\s+(?:the\s+)?(?:acceptance\s+)?criteria|모두\s*적합|동등(?:함|하였다|하다|성이\s*입증)|안정(?:함|하였다|하다)|유의(?:한|적인)\s*변화(?:가)?\s*없", re.I)
_FUTURE = re.compile(r"\b(?:will|shall|planned|proposed|expected|should|target|goal)\b|계획|예정|목표|예상|제안", re.I)
_CONTRACTED_NEGATION = re.compile(r"\b(?:isn|aren|wasn|weren|didn|doesn|hasn|haven|hadn|couldn|shouldn|wouldn|won|can)['’]t\b", re.I)
_UNRESOLVED_LANGUAGE = re.compile(
    r"\b(?:cannot|can\s+not|could\s+not|unable\s+to|insufficient|inconclusive|uncertain)\b"
    r"|no\s+(?:evidence|proof|conclusion)|not\s+(?:yet\s+)?(?:been\s+)?(?:supported|shown|observed)"
    r"|\bnot\s+not\b|결론.{0,20}(?:없|못)|(?:확립|입증|확인|판정).{0,12}(?:않|못|없)|근거.{0,12}(?:없|부족)", re.I)
_SHELF_DENIED = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:been\s+|be\s+)?(?:established|determined|approved|supported|validated|confirmed|proposed|valid)\b"
    r"|\b(?:cannot|can\s+not|could\s+not|unable\s+to)\b.{0,35}\b(?:establish|determine|approve|support|validate)"
    r"|\b(?:unsupported|rejected|withdrawn|revoked|invalid|incorrect|erroneous|superseded)\b|\blacks?\s+(?:support|evidence)\b"
    r"|미확정|미설정|미승인|(?:확정|설정|승인|입증|확립|뒷받침|지지).{0,16}(?:않|못|없|불가)|철회|취소|거절|잘못된|오류", re.I)
_STABILITY_CONCLUSION = re.compile(
    r"\b(?:stable|unstable)\b|\bstability\b.{0,40}(?:demonstrated|established|confirmed|failed|inconclusive)"
    r"|no\s+significant\s+change|(?:all\s+)?(?:results|tests)\s+(?:comply|complied|conform|conformed)\b"
    r"|met\s+(?:the\s+)?(?:acceptance\s+)?criteria|모두\s*적합|모든\s*결과.{0,15}적합"
    r"|불안정|안정(?:함|하였|하다|하지|성이.{0,15}(?:입증|확립))|유의(?:한|적인)\s*변화(?:가)?\s*없", re.I)
_BE_CONCLUSION = re.compile(r"\bbioequivalent\b|bioequivalen\w*\s+(?:was|is|has\s+been|has\s+not\s+been)?\s*(?:not\s+)?(?:demonstrated|established|confirmed|inconclusive)|bioequivalen\w*\s+(?:cannot|can\s+not|could\s+not)\s+be\s+(?:concluded|demonstrated|established|confirmed)|생물학적\s*동등|생동.{0,12}(?:입증|확인|판정)|동등성이.{0,15}(?:입증|확인)", re.I)
_DISS_CONCLUSION = re.compile(r"(?:dissolution\s+)?profiles?\s+(?:were|are|was|is)\s+(?:not\s+)?similar|(?:비교\s*용출|용출\s*양상).{0,25}(?:유사|동등|적합|부적합)", re.I)
_CI_NORMATIVE = re.compile(r"acceptance\s+(?:criteri\w*|range|interval|limits?)|acceptable\s+(?:range|interval|limits?)|reference\s+(?:range|interval)|\b(?:must|criterion|criteria|guidance|guideline|protocol|requires?|required)\b|(?:일반|허용|판정)\s*(?:기준|범위)|계획서|허용\s*구간", re.I)
_CI_CORRECTED = re.compile(r"\b(?:not|cannot|can\s+not|correction|corrected|erroneous|incorrect|wrong|superseded|revised)\b|\bdo\s+not\b|정정|오류|잘못|아니|않|미확인", re.I)
_CI_EXAMPLE = re.compile(r"\b(?:example|illustrative|hypothetical|simulation|simulated)\b|예시|가정|모의", re.I)
_RESIDUAL_NEGATION = re.compile(r"\b(?:not|no|neither|nor|without|lack|lacks|lacking)\b", re.I)


def _text(value):
    return "" if value is None else str(value).strip()


def _interpretation(text):
    """Normalize only the reading used by guards; preserve literal evidence."""
    contractions = {"isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not",
                    "didn't": "did not", "doesn't": "does not", "hasn't": "has not", "haven't": "have not",
                    "hadn't": "had not", "couldn't": "could not", "shouldn't": "should not", "wouldn't": "would not",
                    "won't": "will not", "can't": "cannot"}
    return _CONTRACTED_NEGATION.sub(lambda m: contractions.get(m.group(0).lower().replace("’", "'"), m.group(0)), text)


def _finite(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _id(*parts):
    return "ctdo_" + sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:24]


def _entity(section, record=None):
    value = (record or {}).get("entity")
    if value == "unassigned" and (record or {}).get("entity_role") in {"reference_standard", "reagent", "excipient", "packaging"}:
        return "unassigned"
    if value in {"product", "drug_product"}:
        return "product"
    if value in {"substance", "drug_substance"}:
        return "substance"
    code = _text(section.get("code") or (record or {}).get("section_code"))
    if re.match(r"^(?:3\.2|2\.3)\.P(?:\.|$)", code, re.I):
        return "product"
    if re.match(r"^(?:3\.2|2\.3)\.S(?:\.|$)", code, re.I):
        return "substance"
    scope = section.get("quality_scope", {})
    evidence = scope.get("evidence", {}) if isinstance(scope, dict) else {}
    if scope.get("status") == "explicit_heading" and evidence.get("text") and (evidence.get("location") or evidence.get("source_ref")):
        return scope.get("entity") if scope.get("entity") in {"product", "substance"} else "unassigned"
    return "unassigned"


def _ocr(record):
    # A value also depends on batch, result-cell, timepoint, caption and
    # condition refs. Inspect the whole bounded provenance object, including
    # lists of refs, rather than just its primary row/header.
    pending, seen = [(record, 0)], set()
    while pending:
        value, depth = pending.pop()
        if id(value) in seen or depth > 20:
            continue
        seen.add(id(value))
        if isinstance(value, dict):
            if value.get("ocr") is True or value.get("verification") == "ocr_unverified" or value.get("source_verification") == "ocr_unverified" or _text(value.get("text_mode")).startswith("ocr"):
                return True
            pending.extend((child, depth + 1) for child in value.values() if isinstance(child, (dict, list, tuple)))
        elif isinstance(value, (list, tuple)):
            pending.extend((child, depth + 1) for child in value if isinstance(child, (dict, list, tuple)))
    return False


def _source(section, record):
    row = deepcopy(record)
    for key in ("document_id", "document_name", "section_id", "section_code", "location"):
        fallback = section.get("id", "") if key == "section_id" else section.get("code", "") if key == "section_code" else section.get(key, "")
        row[key] = row.get(key) or fallback
    row.setdefault("section_title", section.get("title", ""))
    if not isinstance(row.get("source_ref"), dict):
        row["source_ref"] = deepcopy(section.get("source_ref", {}))
    row["entity"] = _entity(section, row)
    row["verification_required"] = bool(row.get("verification_required") or _ocr(row))
    row["verification_status"] = "ocr_unverified" if _ocr(row) else "source_extracted"
    if row["verification_status"] == "ocr_unverified" and row.get("comparison") in {"within", "outside"}:
        row.update(comparison="unassessed", reason="ocr_source_unverified")
    row.setdefault("id", _id(row.get("document_id"), row.get("source_ref"), row.get("statement"), row.get("result"), row.get("test")))
    return row


def _sections(report):
    return [s for s in report.get("sections", [])[:MAX_SECTIONS] if isinstance(s, dict) and s.get("kind") != "toc"
            and s.get("evidence_status") not in {"toc_only", "heading_only", "cross_reference_only"}]


def _rows(section):
    rows = section.get("source_units") or section.get("line_sources") or []
    if not rows and not section.get("limited") and section.get("text"):
        rows = [{"text": section["text"], "location": section.get("location", ""), "source_ref": section.get("source_ref", {})}]
    seen = set()
    yielded = 0
    for row in rows[:MAX_ROWS]:
        if not isinstance(row, dict) or row.get("truncated") or row.get("complete") is False:
            continue
        for index, line in enumerate(_text(row.get("text"))[:100000].splitlines(), 1):
            line = line.strip()
            token = (line, json.dumps(row.get("source_ref", {}), sort_keys=True, default=str))
            if not line or token in seen:
                continue
            if yielded >= MAX_ROWS:
                return
            seen.add(token)
            yielded += 1
            ref = deepcopy(row.get("source_ref", {}))
            if len(_text(row.get("text")).splitlines()) > 1:
                ref["line_in_unit"] = index
            yield {**row, "text": line, "source_ref": ref}


def _months(value):
    raw = _text(value)
    if re.fullmatch(r"(?:initial|baseline|t\s*0|초기|시작)(?:\s*\(\s*\d{1,4}[-./]\d{1,2}[-./]\d{1,4}\s*\))?", raw, re.I):
        return 0.0
    match = re.fullmatch(rf"(?:t\s*)?({_NUM})\s*(months?|m|개월|개\s*월|years?|y|년)(?:\s*\([^)]*\))?", raw, re.I)
    if not match:
        return None
    return float(match[1]) * (12 if re.match(r"years?|y|년", match[2], re.I) else 1)


def _has_result(row):
    raw = _text(row.get("result", row.get("raw", row.get("value_raw"))))
    return bool(raw and not _QUALITATIVE_MISSING.fullmatch(raw))


def _study_type(text):
    kinds = []
    for kind, pattern in (("long_term", r"long[ -]?term|장기\s*(?:보존|안정성|시험)?"),
                          ("accelerated", r"accelerated|가속"),
                          ("intermediate", r"intermediate|중간\s*조건"),
                          ("stress", r"stress|forced\s+degradation|가혹|강제\s*분해")):
        if re.search(pattern, text, re.I):
            kinds.append(kind)
    return kinds[0] if len(kinds) == 1 else "unassigned"


def _condition(text):
    # A condition is kept as literal text; it is never assigned to other tables.
    temperature = re.findall(r"[−-]?\d+(?:\.\d+)?(?:\s*±\s*\d+(?:\.\d+)?)?\s*(?:°\s*C|℃|degrees?\s*C)(?:\s*±\s*\d+(?:\.\d+)?\s*(?:°\s*C|℃))?", text, re.I)
    humidity = re.findall(r"(?:RH\s*\d+(?:\s*±\s*\d+)?\s*%|\d+(?:\s*±\s*\d+)?\s*%\s*RH)", text, re.I)
    return {"raw": text[:1500], "study_type": _study_type(text), "temperatures": temperature, "humidities": humidity}


def _quality(records):
    summary = {"total": len(records), "within": 0, "outside": 0, "unassessed": 0,
               "criterion_only": 0, "result_only": 0, "ocr_unverified": 0}
    for row in records:
        key = row.get("comparison")
        summary[key if key in {"within", "outside"} else "unassessed"] += 1
        summary["criterion_only"] += bool(_text(row.get("criterion")) and not _has_result(row))
        summary["result_only"] += bool(_has_result(row) and not _text(row.get("criterion")))
        summary["ocr_unverified"] += _ocr(row)
    return summary


def _quality_records(quality, sections, semantic):
    by_section = {s.get("id"): s for s in sections}
    records, seen = [], set()
    # Callers use merge_pdf_quality before this projection. Its converted leaf
    # IDs match semantic IDs; do not append the same physical observations twice.
    known_ids = {r.get("id") for r in quality.get("controls", []) if isinstance(r, dict)}
    candidates = [*quality.get("controls", []), *[r for r in semantic.get("quality_controls", []) if r.get("id") not in known_ids]]
    for original in candidates[:MAX_RECORDS]:
        if not isinstance(original, dict):
            continue
        if original.get("record_kind") == "timepoint_observation":
            continue
        row = _source(by_section.get(original.get("section_id"), {}), original)
        result_ref = row.get("result_source_ref") or row.get("source_ref", {})
        source_ref = row.get("source_ref", {})
        column = result_ref.get("result_cell", result_ref.get("cell", result_ref.get("column", row.get("evidence_ref", {}).get("result_column"))))
        namespace = tuple(source_ref.get(k) for k in ("format", "part", "sheet", "page", "table", "row"))
        normalize = lambda value: re.sub(r"\s+", " ", _text(value)).strip().casefold()
        token = (row.get("document_id"), namespace, column, normalize(row.get("test")), row.get("batch"),
                 normalize(row.get("criterion")), normalize(row.get("result")))
        if token in seen:
            continue
        seen.add(token)
        if row.get("numeric_value") is not None:
            row["value"] = _finite(row["numeric_value"])
        elif not isinstance(row.get("value"), (int, float)):
            row["value"] = None
        if _ocr(row):
            row["comparison"] = "unassessed"
            row["reason"] = "ocr_source_unverified"
        if row.get("comparison") not in {"within", "outside"}:
            row["comparison"] = "unassessed"
        row["display_status"] = ("ocr_unverified" if _ocr(row) else row["comparison"] if row["comparison"] in {"within", "outside"}
                                 else "criterion_only" if row.get("criterion") and not _has_result(row)
                                 else "criterion_unlinked" if _has_result(row) and not row.get("criterion") else "unassessed")
        records.append(row)
    groups = {}
    for row in records:
        key = (row["entity"], row["document_id"], row.get("batch", ""))
        groups.setdefault(key, []).append(row)
    return {"records": records, "summary": _quality(records),
            "groups": [{"entity": key[0], "document_id": key[1], "batch": key[2], "record_ids": [r["id"] for r in rows], "summary": _quality(rows)}
                       for key, rows in groups.items()]}


def _stability(metrics, sections):
    by_section = {s.get("id"): s for s in sections}
    observations, series, conditions = [], {}, []
    for original in metrics[:MAX_RECORDS]:
        section = by_section.get(original.get("section_id"), {})
        if original.get("record_kind") != "timepoint_observation" and not (
                original.get("timepoint") and re.match(r"^3\.2\.(?:S\.7|P\.8)(?:\.|$)", _text(section.get("code")))):
            continue
        row = _source(section, original)
        row["value"] = _finite(row.get("value"))
        row["time_months"] = _months(row.get("timepoint"))
        row["result_present"] = _has_result(row)
        context = row.get("context_evidence", {})
        condition = _condition(_text(context.get("text"))) if isinstance(context, dict) and context.get("text") else _condition("")
        row["condition"] = condition["raw"]
        row["study_type"] = condition["study_type"]
        row["comparison"] = "unassessed" if _ocr(row) else row.get("comparison", "unassessed")
        # These fields are copied only when present on the actual source record.
        # A sidebar product profile is not evidence that two stability tables
        # concern the same strength, formulation or container closure system.
        scope_fields = ("product_name", "strength", "packaging", "formulation", "scope_id")
        explicit_scope = {key: _text(row.get(key)) for key in scope_fields
                          if isinstance(row.get(key), (str, int, float)) and not isinstance(row.get(key), bool)}
        if condition["raw"] and (condition["temperatures"] or condition["study_type"] != "unassigned"):
            conditions.append(_source(section, {**deepcopy(context), **condition, "statement": condition["raw"], "id": _id(row["document_id"], context)}))
        observations.append(row)
        ref = row.get("source_ref", {})
        # Table, page and section identity deliberately remain in every group.
        key = (row["document_id"], row["entity"], row["section_id"], ref.get("format"), ref.get("part"), ref.get("page"), ref.get("table"),
               ref.get("sheet"), row.get("batch", ""), row.get("test", ""), row.get("analyte", ""),
               row.get("basis", ""), _text(row.get("method")), row["condition"], tuple(explicit_scope.get(key, "") for key in scope_fields))
        if key not in series:
            series[key] = {"id": _id(key), "label": " · ".join(_text(row.get(k)) for k in ("batch", "test") if row.get(k)),
                           "document_id": row["document_id"], "document_name": row["document_name"], "section_id": row["section_id"],
                           "section_code": row.get("section_code", ""), "section_title": row.get("section_title", ""),
                           "entity": row["entity"], "batch": row.get("batch", ""), "test": row.get("test", ""),
                           "analyte": row.get("analyte", ""), "unit": row.get("unit", ""), "basis": row.get("basis", ""),
                           "condition": row["condition"], "study_type": row["study_type"], "method": _text(row.get("method")), **explicit_scope,
                           "points": [], "observed_months": None}
        series[key]["points"].append(row)
    partitioned = []
    for group in series.values():
        units = {p.get("unit", "") for p in group["points"] if p.get("unit")}
        if len(units) <= 1:
            group["unit"] = next(iter(units)) if units else ""
            partitioned.append(group)
        else:
            for unit in [*sorted(units), ""]:
                points = [p for p in group["points"] if p.get("unit", "") == unit]
                if points:
                    partitioned.append({**group, "id": _id(group["id"], unit), "unit": unit, "points": points})
    series = {group["id"]: group for group in partitioned}
    for group in series.values():
        times = [p["time_months"] for p in group["points"] if p["time_months"] is not None and p["result_present"]]
        group["observed_months"] = max(times) if times else None
        group["verification_required"] = any(p["verification_required"] for p in group["points"])
    times = [s["observed_months"] for s in series.values() if s["observed_months"] is not None]
    return {"observations": observations, "series": list(series.values()), "conditions": conditions, "records": [],
            "statements": [], "observed_months": max(times) if times else None,
            "duration_scope": "maximum_reported_timepoint_with_result; not_shelf_life_or_full_study_duration"}


def _shelf_claims(section, row):
    text = row["text"]
    label_duration = (section.get("document_family") == "regulatory_label"
                      and section.get("source_number") == "6.3"
                      and re.fullmatch(r"shelf[ -]?life", _text(section.get("title")), re.I)
                      and re.fullmatch(_DURATION + r"\s*[.]?", text, re.I))
    if label_duration:
        # The heading supplies the explicit field, not a neighbouring study's
        # duration. Keep the original value and heading evidence separately.
        text = "Shelf life " + text
    output, spans = [], []
    for pattern in (_SHELF, _SHELF_REVERSED):
        for match in pattern.finditer(text):
            if any(match.start() < end and match.end() > start for start, end in spans):
                continue
            spans.append(match.span())
            number, unit = float(match["number"]), match["unit"].lower()
            months = number * 12 if unit.startswith("year") or unit == "년" else number if unit.startswith("month") or "월" in unit else None
            label = match["label"]
            kind = "retest_period" if re.search(r"re[ -]?test|재시험", label, re.I) else "shelf_life"
            left = max(text.rfind(";", 0, match.start()), text.rfind(". ", 0, match.start())) + 1
            endings = [pos for pos in (text.find(";", match.end()), text.find(". ", match.end())) if pos >= 0]
            right = min(endings) if endings else len(text)
            clause = text[left:right].strip()
            reading = _interpretation(clause)
            status = "proposed" if _FUTURE.search(reading) else "approved_as_stated" if re.search(r"\bapproved\b|허가(?:된|받은)|승인(?:된|받은)", reading, re.I) else "document_stated"
            negated = bool(_SHELF_DENIED.search(reading))
            explicit_substance = bool(re.search(r"\bAPI\b|drug\s+substance|원료의약품", clause, re.I))
            explicit_product = bool(re.search(r"drug\s+product|finished\s+product|완제의약품|완제품", clause, re.I))
            explicit_entity = "product" if label_duration else "substance" if explicit_substance and not explicit_product else "product" if explicit_product and not explicit_substance else _entity(section)
            role = ""
            for candidate, pattern in (("reference_standard", r"reference\s+standard|working\s+standard|표준품"),
                                       ("reagent", r"\breagent\b|시약"), ("excipient", r"\bexcipient\b|부형제|첨가제"),
                                       ("packaging", r"(?:packaging|container)\s+(?:material\s+)?(?:shelf|expiry)|포장재")):
                if re.search(pattern, clause, re.I) and not (explicit_product or explicit_substance):
                    role, explicit_entity = candidate, "unassigned"
                    break
            output.append(_source(section, {**row, "id": _id(section.get("document_id"), row.get("source_ref"), match.span(), kind),
                                           "entity": explicit_entity, "entity_role": role,
                                           "claim_kind": kind, "claim_status": "not_established_as_stated" if negated else status,
                                           "value_raw": row["text"] if label_duration else match.group(0), "months": months, "duration_value": number,
                                           "duration_unit": unit, "statement": row["text"] if label_duration else clause[:2000],
                                           **({"source_document_kind": "regulatory_label", "heading_context": {"title": section.get("title"), "source_number": section.get("source_number"), "location": section.get("location"), "source_ref": deepcopy(section.get("source_ref", {}))}} if label_duration else {}),
                                           "regulatory_verification": "not_performed"}))
    expiry = re.search(r"(?:expiry\s+date|expiration\s+date|사용\s*기한|유효\s*기한)\s*[:=]?\s*(\d{4}[-./]\d{1,2}[-./]\d{1,2})", text, re.I)
    if expiry and not re.search(r"reference\s+standard|working\s+standard|reagent|표준품|시약|인쇄|print(?:ing|ed)?|example|예시", text, re.I):
        try:
            date(*map(int, re.split(r"[-./]", expiry[1])))
            valid_date = True
        except ValueError:
            valid_date = False
        denied = _SHELF_DENIED.search(_interpretation(text)) or re.search(r"do\s+not\s+use|사용하지|사용\s*금지", _interpretation(text), re.I) or not valid_date
        output.append(_source(section, {**row, "claim_kind": "expiry_date", "claim_status": "not_established_as_stated" if denied else "proposed" if _FUTURE.search(text) else "document_stated",
                                       "value_raw": expiry.group(1), "months": None, "statement": text[:2000],
                                       "regulatory_verification": "not_performed"}))
    return output


def _conclusion(section, row, category):
    text = row["text"]
    reading = _interpretation(row.get("conclusion_context", text))
    pattern = {"stability": _STABILITY_CONCLUSION, "bioequivalence": _BE_CONCLUSION, "dissolution": _DISS_CONCLUSION}.get(category)
    if pattern is None or not pattern.search(reading):
        return None
    # Quality compliance in a BE/dissolution statement is not evidence of
    # storage stability, even when it occurs inside a broad P.8 section.
    if category == "stability" and (_BE.search(text) or _DISS.search(text)) and not re.search(r"\bstable\b|\bstability\b|안정", text, re.I):
        return None
    negative = bool(_NEGATIVE.search(reading) or re.search(r"\bunstable\b|불안정|not\s+all\b|(?:모든|모두).{0,25}(?:않|아니)|적합하지|일부.{0,12}부적합", reading, re.I))
    # Unknown negation syntax is a held document conclusion. Only the explicit
    # positive expression below is exempted; any additional negation remains.
    guard_reading = re.sub(r"\bno\s+significant\s+changes?\b", "", reading, flags=re.I)
    residual_negation = bool(_RESIDUAL_NEGATION.search(guard_reading))
    affirmative = bool(_POSITIVE.search(reading))
    uncertain = bool(row.get("development_goal_context") or _UNRESOLVED_LANGUAGE.search(reading) or _FUTURE.search(reading) or "?" in reading
                     or re.search(r"\b(?:developed|designed|intended|aims?|objectives?|purpose)\b.{0,90}\b(?:to\s+be|to\s+demonstrate|bioequivalen|equivalen)|개발\s*목표|입증하기\s*위", reading, re.I)
                     or (not negative and not affirmative)
                     or re.search(r"\b(?:must|requires?|required|definitions?|defined|means)\b|정의|요구사항|필수\s*조건", reading, re.I)
                     or residual_negation and not negative
                     or re.search(r"\b(?:if|whether|assuming|hypothetically)\b|가정|여부|수\s*없|(?:안정|동등|적합).{0,25}(?:못|않|미입증|부족|불가|아니)", reading, re.I))
    return _source(section, {**row, "category": category, "statement": text[:2000],
                             "reported_conclusion": "unclear" if uncertain else "negative" if negative else "positive",
                             "conclusion_scope": "document_statement_only", "regulatory_verification": "not_performed"})


def _split(text):
    if "\t" in text:
        return [c.strip() for c in text.split("\t")]
    if "|" in text:
        return [c.strip() for c in text.strip("|").split("|")]
    return re.split(r"\s{2,}", text.strip())


def _be_records(section, rows, unresolved=None):
    unresolved = unresolved if unresolved is not None else []
    output, header = [], None
    for row in rows:
        if len(output) >= MAX_RECORDS:
            break
        text = row["text"]
        reading = _interpretation(text)
        cells = _split(text)
        blocker = ("criterion_or_protocol_only" if _CI_NORMATIVE.search(reading) else
                   "prospective_statement" if _FUTURE.search(reading) or re.search(r"\b(?:if|assuming)\b|가정", reading, re.I) else
                   "negated_or_corrected_candidate" if _CI_CORRECTED.search(reading) else
                   "illustrative_or_hypothetical_candidate" if _CI_EXAMPLE.search(reading) else "")
        if _CI_LABEL.search(text) and not _ENDPOINT.search(text):
            positions = [i for i, c in enumerate(cells) if _CI_LABEL.search(c)]
            if len(positions) == 1 and len(cells) > 1:
                header = {"row": row, "cells": cells, "column": positions[0], "blocked_reason": blocker}
        endpoints = list(_ENDPOINT.finditer(text))
        if endpoints and (blocker or header and header.get("blocked_reason")):
            reason = blocker or header["blocked_reason"]
            unresolved.append(_source(section, {**row, "category": "bioequivalence", "record_kind": "unresolved_confidence_interval",
                                               "statement": text[:3000], "reason": reason, "assessment": "unassessed"}))
            continue
        if len(endpoints) > 1 and not (header and len(cells) == len(header["cells"])):
            sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z가-힣])", text)
            if len(sentences) > 1:
                child_rows = []
                cursor = 0
                for sentence in sentences:
                    start = text.find(sentence, cursor)
                    cursor = start + len(sentence)
                    ref = {**deepcopy(row.get("source_ref", {})), "text_start_in_line": start, "text_end_in_line": cursor}
                    child_rows.append({**row, "text": sentence, "source_ref": ref})
                output.extend(_be_records(section, child_rows, unresolved))
            continue
        if len(endpoints) != 1:
            continue
        ci_match, header_ref = None, None
        if _CI_LABEL.search(text):
            after_label = _CI_LABEL.split(text, maxsplit=1)[-1]
            after_label = _ENDPOINT.sub("", after_label)
            ci_match = _CI.search(after_label)
        elif header and len(cells) == len(header["cells"]):
            ref, other = row.get("source_ref", {}), header["row"].get("source_ref", {})
            namespace = ("format", "part", "sheet", "page", "table")
            if all(ref.get(k) == other.get(k) for k in namespace):
                ci_match = _CI.fullmatch(cells[header["column"]].strip("()[] "))
                header_ref = deepcopy(other)
        if ci_match is None:
            continue
        lower, upper = float(ci_match["lower"]), float(ci_match["upper"])
        if not math.isfinite(lower) or not math.isfinite(upper) or lower > upper:
            continue
        unit = "%" if ci_match["lower_pct"] or ci_match["upper_pct"] or header and "%" in header["cells"][header["column"]].replace("90%", "").replace("90 %", "") else ""
        record = _source(section, {**row, "id": _id(section.get("document_id"), row.get("source_ref"), text, "be_ci"),
                                   "endpoint": endpoints[0].group(0), "confidence_level": 90,
                                   "ci_lower": lower, "ci_upper": upper, "unit": unit,
                                   "statement": text[:2000], "assessment": "unassessed", "ratio": None,
                                   "reason": "reported_confidence_interval_only; applicable_criteria_and_study_design_not_verified",
                                   "regulatory_verification": "not_performed"})
        if header_ref:
            record["header_source_ref"] = header_ref
            # The header supplies the CI level/unit. Its provenance is a
            # dependency even if the actual numeric row used native text.
            record = _source(section, record)
        output.append(record)
    return output[:MAX_RECORDS]


def _dedupe(rows):
    output, seen = [], set()
    for row in rows:
        key = (row.get("document_id"), json.dumps(row.get("source_ref", {}), sort_keys=True, default=str),
               row.get("statement", row.get("text", "")), row.get("value_raw", row.get("raw_value", "")), row.get("category", ""),
               row.get("endpoint", ""), row.get("ci_lower"), row.get("ci_upper"))
        if key not in seen:
            seen.add(key)
            output.append(row)
    return output[:MAX_RECORDS]


def build_ctd_outcomes(report, metrics=None, intelligence=None, document_data=None):
    """Assemble visual facts using the same uploaded report and extracted data.

    Optional inputs reuse the review session's metrics and document inventory.
    The input report, source refs and previously reviewed records are not mutated.
    """
    if not isinstance(report, dict) or not isinstance(report.get("sections", []), list):
        raise ValueError("Use a CTD review report")
    sections = _sections(report)
    metrics = extract_ctd_metrics(sections) if metrics is None else metrics
    if not isinstance(metrics, list):
        raise ValueError("Use metric records")
    quality = intelligence.get("quality", {}) if isinstance(intelligence, dict) and isinstance(intelligence.get("quality"), dict) else extract_quality_insights(report, metrics)
    inventory = document_data if isinstance(document_data, dict) else {}
    if inventory.get("structured_data"):
        from pdf_semantic_data import merge_pdf_quality
        quality = merge_pdf_quality(quality, inventory)
    semantic = inventory.get("structured_data", {}).get("dissolution", {})
    if not isinstance(semantic, dict):
        semantic = {}
    stability = _stability(metrics, sections)
    stability_sections = {r.get("section_id") for r in stability["observations"]}
    stability_documents = {r.get("document_id") for r in stability["observations"]}
    equivalence = {"bioequivalence": [], "similarity_factors": [], "dissolution_points": [], "statements": [], "unresolved": [], "summary": {}}
    shelf = {"claims": [], "storage_conditions": [], "observed_months": stability["observed_months"], "conflicts": []}
    for section in sections:
        rows = list(_rows(section))
        section_text = _text(section.get("title")) + "\n" + _text(section.get("text"))[:100000]
        document_conclusion = section.get("document_id") in stability_documents and re.search(r"conclusion|comment|결론|고찰", _text(section.get("title")), re.I)
        stability_scope = bool(document_conclusion or section.get("id") in stability_sections or re.match(r"^3\.2\.(?:S\.7|P\.8)(?:\.|$)", _text(section.get("code"))) or _STABILITY.search(section.get("title", "")))
        be_scope = bool(_BE.search(section_text))
        if be_scope:
            equivalence["bioequivalence"].extend(_be_records(section, rows, equivalence["unresolved"]))
        for row_index, row in enumerate(rows):
            text = row["text"]
            shelf["claims"].extend(_shelf_claims(section, row))
            if re.search(r"\b(?:store|storage conditions?|recommended storage)\b|보관\s*(?:조건|방법)|저장\s*(?:조건|방법)|보관한다|보관할", text, re.I) and not re.search(r"(?:stability|안정성)\s*(?:study|시험)\s*(?:storage|보관)", text, re.I):
                shelf["storage_conditions"].append(_source(section, {**row, "statement": text[:1500], **_condition(text)}))
            assessment_condition = (section.get("document_family") == "assessment_report"
                                    and _entity(section) in {"substance", "product"}
                                    and bool(_condition(text)["temperatures"])
                                    and bool(_condition(text)["humidities"]))
            if stability_scope or _STABILITY.search(text) or assessment_condition:
                condition = _condition(text)
                stability["records"].append(_source(section, {**row, **condition,
                    "section_title": _text(section.get("title")), "record_kind": "stability_source_row",
                    "statement": text[:3000]}))
                if condition["temperatures"] or condition["study_type"] != "unassigned":
                    stability["conditions"].append(_source(section, {**row, **condition, "statement": text[:1500]}))
                # General excipient narrative is not a product stability result.
                if stability_scope:
                    conclusion = _conclusion(section, row, "stability")
                    if conclusion:
                        stability["statements"].append(conclusion)
            category = "bioequivalence" if _BE.search(text) else "dissolution" if _DISS.search(text) else ""
            if category:
                # PDF wrapping can put a development objective on the preceding
                # line. Preserve that guard within the same source page only.
                contextual = row
                context_rows = []
                for previous in reversed(rows[max(0, row_index - 4):row_index]):
                    if previous.get("source_ref", {}).get("page") != row.get("source_ref", {}).get("page") or re.search(r"[.!?]\s*$", previous["text"]):
                        break
                    context_rows.insert(0, previous)
                context_text = " ".join(item["text"] for item in [*context_rows, row])
                if context_rows and re.search(r"\b(?:developed|designed|intended|objective|purpose)\b", context_text, re.I):
                    contextual = {**row, "conclusion_context": context_text,
                                  "development_goal_context": True,
                                  "context_source_refs": [deepcopy(item.get("source_ref", {})) for item in context_rows]}
                conclusion = _conclusion(section, contextual, category)
                if conclusion:
                    equivalence["statements"].append(conclusion)
    by_section = {s.get("id"): s for s in sections}
    factor_sections = [s if s.get("source_units") or s.get("line_sources") else {**s, "source_units": list(_rows(s))} for s in sections]
    factors = [*semantic.get("similarity_factors", []), *reported_similarity_factors(factor_sections)]
    factor_seen = set()
    for original in factors[:MAX_RECORDS]:
        row = _source(by_section.get(original.get("section_id"), {}), original)
        row["numeric_value"] = _finite(original.get("numeric_value", original.get("value")))
        row["raw_value"] = original.get("raw_value", original.get("raw", _text(original.get("value"))))
        row["comparison"] = "unassessed"
        row["regulatory_verification"] = "not_performed"
        ref = row.get("source_ref", {})
        token = (row["document_id"], ref.get("format"), ref.get("page"), ref.get("table"), ref.get("row"), row["numeric_value"])
        if token not in factor_seen:
            factor_seen.add(token)
            equivalence["similarity_factors"].append(row)
    for original in semantic.get("dissolution_points", [])[:MAX_RECORDS]:
        row = _source({}, original)
        row["numeric_value"] = _finite(row.get("numeric_value"))
        row["comparison"] = "unassessed"
        equivalence["dissolution_points"].append(row)
    projection_limited = any(len(rows) > MAX_RECORDS for rows in (
        equivalence["bioequivalence"], equivalence["statements"], equivalence["unresolved"], stability["conditions"], stability["statements"], stability["records"],
        shelf["claims"], shelf["storage_conditions"], factors, semantic.get("dissolution_points", []),
        [*quality.get("controls", []), *semantic.get("quality_controls", [])]))
    equivalence["bioequivalence"] = _dedupe(equivalence["bioequivalence"])
    equivalence["statements"] = _dedupe(equivalence["statements"])
    equivalence["unresolved"] = _dedupe(equivalence["unresolved"])
    equivalence["summary"] = {"bioequivalence_records": len(equivalence["bioequivalence"]), "reported_f2": len(equivalence["similarity_factors"]),
                              "dissolution_points": len(equivalence["dissolution_points"]),
                              "unresolved_confidence_intervals": len(equivalence["unresolved"]),
                              "blank_dissolution_slots": sum(not _text(p.get("raw")) for p in equivalence["dissolution_points"])}
    stability["conditions"] = _dedupe(stability["conditions"])
    stability["statements"] = _dedupe(stability["statements"])
    stability["records"] = _dedupe(stability["records"])
    shelf["claims"] = _dedupe(shelf["claims"])
    shelf["storage_conditions"] = _dedupe(shelf["storage_conditions"])
    grouped_claims = {}
    for claim in shelf["claims"]:
        if claim["months"] is not None:
            # Different documents or drug entities are different claims; they
            # are not automatically called a conflict about a single product.
            key = (claim["document_id"], claim["entity"], claim["claim_kind"], claim["claim_status"])
            grouped_claims.setdefault(key, []).append(claim)
    for key, claims in grouped_claims.items():
        if len({c["months"] for c in claims}) > 1:
            shelf["conflicts"].append({"document_id": key[0], "entity": key[1], "claim_kind": key[2], "claim_status": key[3],
                                       "claim_ids": [c["id"] for c in claims], "reason": "different_document_stated_durations; verify_product_packaging_and_version_scope"})
    quality_bundle = _quality_records(quality, sections, semantic)
    gaps = []
    for category, present, reason in (
            ("quality", quality_bundle["records"], "읽은 범위에서 기준·시험결과 관리행을 구조화하지 못했습니다."),
            ("stability", stability["observations"], "배치·시점별 안정성 실측값이 아직 연결되지 않았습니다."),
            ("bioequivalence", equivalence["bioequivalence"] or [s for s in equivalence["statements"] if s["category"] == "bioequivalence"], "생동시험의 신뢰구간·문서 결론을 확인하지 못했습니다. 비교용출 결과와 구분합니다."),
            ("shelf_life", shelf["claims"], "명시된 사용기간·재시험기간을 찾지 못했습니다. 관찰기간으로 유효기간을 대신하지 않습니다.")):
        if not present:
            gaps.append({"category": category, "reason": reason})
    limitations = list(quality.get("limitations", []))
    row_limited = False
    for section in sections:
        source_rows = section.get("source_units") or section.get("line_sources") or []
        if len(source_rows) > MAX_ROWS or len(_text(section.get("text"))) > 100000:
            row_limited = True
            break
        line_count = 0
        for row in source_rows[:MAX_ROWS]:
            if not isinstance(row, dict):
                continue
            text = _text(row.get("text"))
            if len(text) > 100000:
                row_limited = True
                break
            line_count += len(text.splitlines())
            if line_count > MAX_ROWS:
                row_limited = True
                break
        if row_limited:
            break
    limited = bool(report.get("limited") or len(report.get("sections", [])) > MAX_SECTIONS or len(metrics) > MAX_RECORDS or projection_limited or row_limited)
    if limited:
        limitations.append("추출·표시 범위가 제한되어 있습니다. 미확인은 자료 부재를 뜻하지 않습니다.")
    if any(_ocr(r) for r in [*quality_bundle["records"], *stability["observations"], *shelf["claims"], *equivalence["bioequivalence"], *equivalence["similarity_factors"]]):
        limitations.append("OCR 후보 수치·기간은 원문 대조 전까지 미확인 상태를 유지합니다.")
    result = {"schema_version": SCHEMA_VERSION, "identity": deepcopy(quality.get("identity", {})),
            "quality": quality_bundle, "stability": stability, "equivalence": equivalence, "shelf_life": shelf,
            "gaps": gaps, "limited": limited, "limitations": list(dict.fromkeys(limitations)),
            "review_status": "source_extraction_and_same_row_numeric_comparison_only; no_regulatory_decision"}
    from stability_shelf_life import build_stability_assessment
    result["stability_assessment"] = build_stability_assessment(result)
    return result


def outcomes_memo(outcomes, lang="ko", *, stability_assessment=None):
    """A short exportable reading of the visual data, with the same scope."""
    ko = lang == "ko"
    quality = outcomes.get("quality", {}).get("summary", {})
    stability = outcomes.get("stability", {})
    equivalence = outcomes.get("equivalence", {})
    shelf = outcomes.get("shelf_life", {})
    title = "CTD 결과 요약" if ko else "CTD outcome summary"
    lines = [title, "", ("품질 수치 비교: " if ko else "Quality numeric comparison: ") +
             f"{quality.get('within', 0)} " + ("기준 내, " if ko else "within, ") +
             f"{quality.get('outside', 0)} " + ("기준 밖, " if ko else "outside, ") +
             f"{quality.get('unassessed', 0)} " + ("보류." if ko else "unassessed.")]
    for group in stability.get("series", []):
        duration = group.get("observed_months")
        if duration is not None:
            lines.append(("안정성 기재 관찰시점 최대: " if ko else "Latest reported stability observation: ") +
                         f"{group.get('document_name', '')} · {group.get('label', '')} · {duration:g} " + ("개월" if ko else "months") +
                         (" · OCR 원문 대조 필요" if ko and group.get("verification_required") else " · source verification required" if group.get("verification_required") else ""))
    lines.append(("생동 신뢰구간 기록: " if ko else "BE confidence-interval records: ") + str(len(equivalence.get("bioequivalence", []))))
    for factor in equivalence.get("similarity_factors", []):
        lines.append(("문서 기재 비교용출 f2: " if ko else "Reported dissolution f2: ") + str(factor.get("raw_value", factor.get("value", ""))))
    for claim in shelf.get("claims", []):
        source = " · ".join(_text(claim.get(key)) for key in ("document_name", "location") if claim.get(key))
        lines.append(f"{claim.get('claim_kind', '')} [{claim.get('claim_status', '')}]: {claim.get('value_raw', '')} · {source}")
    assessment = stability_assessment or outcomes.get("stability_assessment", {})
    if assessment:
        lines.extend(["", "안정성 사용기간 검토 · 조건부 외삽" if ko else "Stability shelf-life review · conditional extrapolation"])
        for scope in assessment.get("scopes", []):
            prediction = scope.get("assessment", {})
            lines.append(str(scope.get("label", "")))
            for key, label in (("observed_months", "연결된 실측기간" if ko else "Linked measured duration"),
                               ("scenario_basis_months", "가정 상한 계산에 사용한 장기 최대시점" if ko else "Latest long-term observation used for the hypothetical ceiling"),
                               ("scenario_months", "조건 충족을 가정한 상한 · 미확정" if ko else "Hypothetical rule ceiling · unconfirmed"),
                               ("candidate_basis_months", "제안 후보 평가의 공통 확보기간" if ko else "Common coverage used to assess the proposal candidate"),
                               ("candidate_months", "검토 조건을 반영한 제안 상한 · 승인 아님" if ko else "Reviewed conditional proposal ceiling · not approval")):
                value = _finite(prediction.get(key))
                if value is not None:
                    lines.append(f"{label}: {value:g} " + ("개월" if ko else "months"))
            lines.append(("확인 상태: " if ko else "Review state: ") + str(prediction.get("status", "insufficient")))
            for issue in scope.get("issues", []):
                lines.append("- " + _text(issue.get("label_ko" if ko else "label_en", issue.get("code", ""))))
            review = scope.get("review", {})
            for key in ("reviewer_source", "reviewer_note"):
                if review.get(key):
                    lines.append(f"{key}: {_text(review[key])}")
        lines.append("외삽 상한은 허가 유효기간과 구분하며, 원문 대조와 장기시험의 지속 확인이 필요합니다." if ko else
                     "Extrapolation ceilings remain separate from approved shelf life and require source review and continued long-term testing.")
    lines.extend(["", "관찰기간·문서의 제안기간·재시험기간은 서로 다릅니다. 동등성·출하·허가·사용기간의 최종 판정은 포함하지 않습니다." if ko else
                  "Observation duration, proposed shelf life and retest period remain distinct. No final BE, release, approval or shelf-life decision is made."])
    for gap in outcomes.get("gaps", []):
        lines.append(f"{gap.get('category', '')}: {gap.get('reason', '')}")
    return "\n".join(lines)
