"""Source-bound stability coverage and conditional shelf-life review.

The rule ceiling is an envelope, not a regression prediction or an approval.
Original observations, document claims and reviewer decisions remain separate.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
import re

SCHEMA_VERSION = "stability-shelf-life-2026-12-31-q1e"
MAX_RECORDS = 4000
STUDIES = ("long_term", "accelerated", "intermediate", "stress", "unassigned")
REFERENCES = [
    {"id": "ich_q1e", "label": "ICH Q1E / FDA", "url": "https://www.fda.gov/media/71722/download", "section": "2.4.1, 2.5.1.1", "status": "FDA final guidance (2004)"},
    {"id": "ich_q1_2026", "label": "ICH Q1 (2026)", "url": "https://database.ich.org/sites/default/files/ICH_Q1_Step4_FinalGuideline_2026_1711.pdf", "section": "13.3.1; Annex 2 A2-2.4", "status": "ICH Step 4 (17 November 2026); regional implementation separate"},
    {"id": "mfds_stability", "label": "의약품등의 안정성시험 기준", "url": "https://www.law.go.kr/admRulLsInfoP.do?admRulSeq=2100000189416", "section": "제3조, 제5조", "status": "제2019-132호"},
    {"id": "mfds_new_drug", "label": "의약품의 품목허가·신고·심사 규정", "url": "https://www.law.go.kr/행정규칙/의약품의품목허가ㆍ신고ㆍ심사규정", "section": "제7조 제3호 나목 1)", "status": "제2026-74호; 신약 12개월 장기+6개월 가속+가혹, 24개월 이내"},
]

_MISSING = re.compile(r"^(?:[-–—]+|n/?a|n/?t|[+-]?(?:nan|inf(?:inity)?)|not\s+(?:reported|tested|available)|미기재|미측정|미시험)$", re.I)
_FUTURE = re.compile(r"\b(?:will|shall|planned|proposed|expected|should|target|protocol|if|assuming)\b|계획|예정|목표|가정|시험계획", re.I)
_NEGATIVE = re.compile(r"\b(?:failed|fails|unstable|out.of.specification|significant\s+change\s+(?:was\s+)?observed)\b|부적합|기준\s*(?:일탈|초과)|불안정|유의.{0,8}변화.{0,8}(?:관찰|발생)", re.I)
_COMPLETED = re.compile(r"\b(?:showed|observed|detected|demonstrated|found|degraded)\b|관찰되|확인되|검출되|분해되", re.I)
_IDENTITY_KEYS = ("product_name", "strength", "packaging", "formulation", "scope_id")


def _text(value):
    return "" if value is None else str(value).strip()


def _items(value):
    return value if isinstance(value, (list, tuple)) else []


def _number(value):
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def _months(value):
    number = _number(value)
    return number if number is not None and 0 <= number <= 240 else None


def _safe(value, depth=0):
    if depth > 30:
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, dict):
        return {str(k): _safe(v, depth + 1) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_safe(v, depth + 1) for v in value]
    return value if value is None or isinstance(value, (str, int, float, bool)) else str(value)


def _hash(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:24]


def _ocr(record):
    stack, seen = [record], set()
    while stack:
        value = stack.pop()
        if id(value) in seen:
            continue
        seen.add(id(value))
        if isinstance(value, dict):
            if value.get("ocr") is True or value.get("verification_required") is True or value.get("verification") == "ocr_unverified" or value.get("verification_status") == "ocr_unverified" or _text(value.get("text_mode")).startswith("ocr"):
                return True
            stack.extend(v for v in value.values() if isinstance(v, (dict, list, tuple)))
        elif isinstance(value, (list, tuple)):
            stack.extend(value)
    return False


def _type(text):
    found = []
    for kind, pattern in (("long_term", r"long[ -]?term|장기\s*(?:보존|안정성|시험)?"),
                          ("accelerated", r"accelerated|가속"),
                          ("intermediate", r"intermediate|중간\s*조건"),
                          ("stress", r"stress|forced\s+degradation|가혹|강제\s*분해|photostability|광안정성")):
        if re.search(pattern, text, re.I):
            found.append(kind)
    return found[0] if len(found) == 1 else "unassigned"


def _condition_numbers(text):
    temperature = re.search(r"([−-]?\d+(?:\.\d+)?)\s*(?:±\s*\d+(?:\.\d+)?)?\s*(?:°\s*C|℃)", text, re.I)
    humidity = re.search(r"(\d+(?:\.\d+)?)\s*(?:±\s*\d+(?:\.\d+)?)?\s*%\s*(?:RH|상대습도)|(?:RH|상대습도)\s*(\d+(?:\.\d+)?)\s*(?:±\s*\d+(?:\.\d+)?)?\s*%", text, re.I)
    return (float(temperature[1].replace("−", "-")) if temperature else None,
            float(humidity[1] or humidity[2]) if humidity else None)


def _suggest(text):
    explicit = _type(text)
    if explicit != "unassigned":
        return explicit
    t, h = _condition_numbers(text)
    if (t, h) in {(25.0, 60.0), (30.0, 65.0), (30.0, 75.0), (25.0, 40.0), (30.0, 35.0)} or t == 5:
        return "long_term"
    if (t, h) in {(40.0, 75.0), (40.0, 25.0)}:
        return "accelerated"
    return "unassigned"


def _identity(record):
    context = record.get("scope_identity") if isinstance(record.get("scope_identity"), dict) else {}
    return {k: _text(record.get(k) or context.get(k)) for k in _IDENTITY_KEYS}


def _scope_key(record):
    identity = _identity(record)
    # A shared scope label never silently links different source documents.
    document = _text(record.get("document_id")) or "unidentified:" + _text(record.get("id"))
    return (document, _text(record.get("entity")) or "unassigned", *[identity[k] for k in _IDENTITY_KEYS])


def _record_text(record):
    return " ".join(_text(record.get(k)) for k in ("text", "statement", "result", "condition", "raw"))


def _present(point):
    raw = _text(point.get("result", point.get("raw", point.get("value_raw"))))
    if raw and _MISSING.fullmatch(raw):
        return False
    return bool(raw or _number(point.get("value")) is not None or _number(point.get("numeric_value")) is not None)


def _actual(point):
    return _present(point) and not _FUTURE.search(_record_text(point)) and not point.get("planned") and point.get("record_kind") not in {"protocol", "criterion_only", "plan"}


def _point_value(point):
    return _number(point.get("value", point.get("numeric_value")))


def _criterion(point, series):
    return bool(_text(point.get("criterion") or series.get("criterion")) or
                _number(point.get("lower", series.get("lower"))) is not None or
                _number(point.get("upper", series.get("upper"))) is not None)


def _qualitative_pass(point, series):
    """Recognise a literal, source-bound qualitative criterion/result pair.

    A conformance word is not a numeric comparison. Quantitative limits, units,
    censored values, plans and free narrative remain outside this narrow path.
    """
    criterion = _text(point.get("criterion") or series.get("criterion"))
    result = _text(point.get("result", point.get("raw")))
    if not criterion or not result or _point_value(point) is not None:
        return False
    if any(_number(point.get(key, series.get(key))) is not None for key in ("lower", "upper")):
        return False
    if _text(point.get("unit") or series.get("unit")):
        return False
    if re.search(r"\d|[%<>≤≥±]|\b(?:NMT|NLT|not\s+(?:more|less)\s+than|at\s+(?:least|most))\b", criterion, re.I):
        return False
    if _MISSING.fullmatch(criterion) or _MISSING.fullmatch(result) or _FUTURE.search(criterion + " " + result):
        return False
    if _NEGATIVE.search(result) or re.search(r"\bnot\b|않|아니", result, re.I):
        return False
    normalize = lambda value: re.sub(r"[\s.;:]+", "", value).casefold()
    allowed = {"conforms", "conform", "complies", "comply", "pass", "passed",
               "meetstherequirements", "meetsrequirements", "적합", "기준에적합", "규격에적합"}
    normal_result = normalize(result)
    normal_criterion = normalize(criterion)
    descriptive_test = bool(re.search(r"appearance|description|colou?r|clarity|identity|identification|foreign\s+matter|sterility|성상|색상|육안|확인시험|무균|이물", _text(series.get("test") or point.get("test")), re.I))
    descriptive_criterion = descriptive_test and not re.search(r"\b(?:was|were|showed|observed|reported|results?|stable)\b|시험\s*결과|관찰되|확인되|안정하", criterion, re.I)
    # Descriptive criteria are retained as literal evidence. A brief positive
    # conformance response or exact repeated description may establish a
    # qualitative comparison, never an approval or a substitute for testing.
    return bool(len(criterion) <= 300 and len(result) <= 300 and
                (normal_criterion in allowed or descriptive_criterion) and
                (normal_result in allowed or descriptive_criterion and normal_criterion == normal_result))


def _outside(point, series):
    if point.get("comparison") == "outside":
        return True
    if _NEGATIVE.search(_text(point.get("result", point.get("raw")))) or re.search(r"does?\s+not\s+(?:meet|comply|conform)|(?:기준|규격).{0,8}(?:벗어|미충족)|적합하지", _text(point.get("result", point.get("raw"))), re.I):
        return True
    value = _point_value(point)
    lower, upper = _number(point.get("lower", series.get("lower"))), _number(point.get("upper", series.get("upper")))
    return value is not None and ((lower is not None and value < lower) or (upper is not None and value > upper))


def _compared(point, series):
    """Require an actual comparison rather than a non-empty criterion label."""
    value = _point_value(point)
    if point.get("comparison") == "outside":
        return True
    if _qualitative_pass(point, series):
        return True
    if point.get("comparison") == "within":
        # Numeric comparisons cannot survive an invalid/non-finite numeric
        # value merely because an old source comparison flag says "within".
        return value is not None
    lower, upper = _number(point.get("lower", series.get("lower"))), _number(point.get("upper", series.get("upper")))
    return value is not None and (lower is not None or upper is not None)


def _series_facts(series):
    points = [p for p in _items(series.get("points"))[:MAX_RECORDS] if isinstance(p, dict)]
    actual = [p for p in points if _actual(p) and _months(p.get("time_months")) is not None]
    verified = [p for p in actual if not _ocr(p)]
    times = sorted({_months(p.get("time_months")) for p in actual})
    verified_times = sorted({_months(p.get("time_months")) for p in verified})
    negative = any(_outside(p, series) for p in verified)
    assay_change = False
    if re.search(r"\bassay\b|함량|content", _text(series.get("test")), re.I) and _text(series.get("unit")).strip() == "%":
        values = [(_months(p.get("time_months")), _point_value(p)) for p in verified if _point_value(p) is not None]
        baselines = [v for t, v in values if t == 0]
        if len(baselines) == 1 and baselines[0] != 0:
            assay_change = any(abs(v - baselines[0]) / abs(baselines[0]) >= .05 - 1e-12 for _, v in values)
    return {"observed_months": max(times) if times else None,
            "verified_months": max(verified_times) if verified_times else None,
            "times": times, "verified_times": verified_times,
            "actual_count": len(actual), "ocr": _ocr(series) or any(_ocr(p) for p in actual),
            "outside": negative, "assay_change": assay_change,
            "criteria_complete": bool(actual) and all(_criterion(p, series) and _compared(p, series) for p in actual),
            "unit_complete": bool(actual) and (all(_qualitative_pass(p, series) for p in actual) or
                bool(_text(series.get("unit"))) and all(not p.get("unit") or p.get("unit") == series.get("unit") for p in actual)),
            "basis_consistent": len({_text(p.get("basis") or series.get("basis")) for p in actual}) <= 1 and all(not p.get("basis") or not series.get("basis") or p.get("basis") == series.get("basis") for p in actual),
            "provenance_complete": bool(actual) and all(isinstance(p.get("source_ref"), dict) and bool(p.get("source_ref")) and bool(p.get("document_id") or series.get("document_id")) for p in actual),
            "unique_times": len(actual) == len(times),
            "baseline": 0.0 in verified_times,
            "enough_points": len(verified_times) >= 3,
            "points": points}


def _review(value, scope_id):
    value = value if isinstance(value, dict) and value.get("scope_id") == scope_id else {}
    enums = {"product_type": ({"synthetic", "biological", "unknown"}, "unknown"),
             "storage": ({"room", "refrigerated", "frozen", "unknown"}, "unknown"),
             "region": ({"ich", "mfds_new_drug", "mfds_other"}, "ich"),
             "trend_support": ({"little_change", "statistical_support", "unanalysed_change", "unknown"}, "unknown")}
    result = {"scope_id": scope_id}
    for key, (allowed, default) in enums.items():
        result[key] = value.get(key) if value.get(key) in allowed else default
    for key in ("scope_confirmed", "packaging_confirmed", "all_attributes_confirmed", "conditions_confirmed", "accelerated_no_change", "supporting_data_confirmed", "commitment_confirmed"):
        result[key] = value.get(key) is True
    for key in ("reviewer_source", "reviewer_note"):
        result[key] = _text(value.get(key))[:3000]
    result["study_mappings"] = {str(k): v for k, v in value.get("study_mappings", {}).items() if v in STUDIES and v != "unassigned"} if isinstance(value.get("study_mappings"), dict) else {}
    result["linked_scope_ids"] = list(dict.fromkeys(str(v) for v in _items(value.get("linked_scope_ids")) if isinstance(v, str) and v != scope_id))[:100]
    return result


def _empty_study():
    return {"series_ids": [], "records": [], "observed_months": None, "common_months": None,
            "batches": [], "tests": [], "source_count": 0, "status": "missing", "series": []}


def _stress_completed(record):
    if _ocr(record) or _FUTURE.search(_record_text(record)) or not isinstance(record.get("source_ref"), dict) or not record.get("source_ref"):
        return False
    if record.get("reported_conclusion") in {"positive", "negative"} and record.get("conclusion_scope") == "document_statement_only":
        return True
    text = _record_text(record)
    # A heading such as "stress testing results" or a named degradation
    # pathway contains no experimental result by itself.
    if _number(record.get("value", record.get("numeric_value"))) is not None and _present(record):
        return True
    return bool(_COMPLETED.search(text) and (re.search(r"\d+(?:\.\d+)?\s*%|\b(?:no|not)\s+(?:degradation|impurit|degradant)|분해.{0,10}(?:없|미검출)", text, re.I)))


def _issue(code, ko, en, severity="missing", ids=None):
    return {"code": code, "severity": severity, "label_ko": ko, "label_en": en, "evidence_ids": ids or []}


def _assess(scope, review):
    studies = scope["studies"]
    long_term, accelerated = studies["long_term"], studies["accelerated"]
    long_series, acc_series = long_term["series"], accelerated["series"]
    long_facts = [_series_facts(s) for s in long_series]
    acc_facts = [_series_facts(s) for s in acc_series]
    observed = long_term["observed_months"]
    common = long_term["common_months"]
    issues, conditions = [], []

    def gate(key, ko, en, passed, blocked=False, source="data", ids=None):
        status = "met" if passed else "blocked" if blocked else "missing"
        conditions.append({"key": key, "label_ko": ko, "label_en": en, "status": status, "source": source, "evidence_ids": ids or []})
        if not passed:
            issues.append(_issue(key, ko, en, "blocked" if blocked else "missing", ids))

    ids = long_term["series_ids"] + accelerated["series_ids"]
    biological = review["product_type"] == "biological"
    frozen = review["storage"] == "frozen"
    selected = review["product_type"] == "synthetic" and review["storage"] in {"room", "refrigerated"}
    gate("eligible_product", "합성의약품·보관구분 확인", "Confirm synthetic product and storage class", selected, biological or frozen, "review")
    gate("source_scope", "동일 제품·함량·처방·포장 범위 확인", "Confirm product, strength, formulation and pack scope", review["scope_confirmed"] and scope["entity"] in {"product", "substance"} and bool(scope["document_ids"]), scope["entity"] not in {"product", "substance"}, "review")
    gate("review_evidence", "검토 근거 위치와 판단 사유", "Review source location and rationale", bool(review["reviewer_source"] and review["reviewer_note"]), source="review")
    gate("complete_extraction", "추출범위·자료 한도 확인", "Complete extraction within resource limits", not scope.get("extraction_limited"), bool(scope.get("extraction_limited")))
    gate("linked_scope", "추가 문서의 대상·함량·포장 일치", "Linked documents agree on entity, strength and pack", not scope.get("link_conflicts"), bool(scope.get("link_conflicts")), "review")
    gate("long_term_results", "장기 공통 관찰기간·시험일정 확인", "Confirm common long-term coverage and testing schedule", bool(long_series) and common is not None and common > 0, ids=long_term["series_ids"])
    if observed is not None and observed > 0 and (common is None or common < observed):
        issues.append(_issue("long_term_schedule_review", "항목별 시험일정·적용시점 확인", "Review attribute-specific test schedules and applicable time points", "review", long_term["series_ids"]))
    gate("accelerated_results", "가속 6개월 실측 결과", "Six months of accelerated results", bool(acc_series) and accelerated["common_months"] is not None and accelerated["common_months"] >= 6, ids=accelerated["series_ids"])
    all_series = long_series + acc_series
    all_facts = long_facts + acc_facts
    ocr = any(f["ocr"] for f in all_facts)
    outside = any(f["outside"] for f in all_facts)
    acc_change = any(f["assay_change"] for f in acc_facts)
    # Document-level negative stability conclusions hold the scope; positive
    # narrative alone never qualifies it.
    negative_statement = any(r.get("reported_conclusion") == "negative" for r in scope["sources"] if not _ocr(r) and not _FUTURE.search(_record_text(r)))
    negative_statement = negative_statement or any(_NEGATIVE.search(_record_text(r)) for r in [*long_term["records"], *accelerated["records"]] if not _ocr(r) and not _FUTURE.search(_record_text(r)))
    gate("verified_sources", "OCR·원문 수치 대조", "Verify OCR and original values", bool(all_facts) and not ocr, ocr, ids=ids)
    gate("within_criteria", "실측값·시험기준 확인", "Observed results and acceptance criteria", bool(all_facts) and not outside and all(f["criteria_complete"] for f in all_facts), outside, ids=ids)
    gate("units", "시험별 단위·계산기준 확인", "Confirm units and analytical basis", bool(all_facts) and all(f["unit_complete"] and f["basis_consistent"] for f in all_facts), ids=ids)
    gate("provenance", "실측값·기준의 원문 위치 연결", "Link original result and criterion sources", bool(all_facts) and all(f["provenance_complete"] for f in all_facts), ids=ids)
    gate("timepoints", "초기값과 3개 이상 실측시점", "Baseline and at least three actual time points", bool(all_facts) and all(f["baseline"] and f["enough_points"] for f in all_facts), ids=ids)
    gate("unique_timepoints", "배치·항목별 중복 시점 확인", "Resolve duplicate batch/attribute time points", bool(all_facts) and all(f["unique_times"] for f in all_facts), bool(all_facts) and any(not f["unique_times"] for f in all_facts), ids=ids)
    role_conflict = any(s.get("role_conflict") for study in studies.values() for s in study["series"])
    gate("source_study_roles", "원문 시험구분과 검토 연결 일치", "Reviewed mappings agree with explicit source study roles", not role_conflict, role_conflict, ids=ids)
    gate("accelerated_no_change", "가속 유의변화 없음 확인", "Confirm no significant accelerated change", bool(acc_facts) and review["accelerated_no_change"] and not acc_change and not outside and not negative_statement, acc_change or outside or negative_statement, "review", accelerated["series_ids"])
    if acc_change or outside or negative_statement:
        issues.append(_issue("intermediate_review", "유의변화 원인·중간조건 자료 검토 필요", "Review significant change causes and intermediate data", "blocked", accelerated["series_ids"]))
    gate("three_batches", "대표 3배치 이상 확인", "Confirm at least three representative batches", len(long_term["batches"]) >= 3 and len(accelerated["batches"]) >= 3, ids=ids)
    long_batches = set(long_term["batches"])
    acc_batches = set(accelerated["batches"])
    gate("paired_batches", "장기·가속 배치 연결", "Link long-term and accelerated batches", bool(long_batches) and long_batches == acc_batches, ids=ids)
    def attributes(items):
        by_batch = {}
        for item in items:
            key = tuple(_text(item.get(k)) for k in ("test", "analyte", "unit", "basis"))
            by_batch.setdefault(_text(item.get("batch")), set()).add(key)
        return by_batch
    long_attributes, acc_attributes = attributes(long_series), attributes(acc_series)
    sets = [*long_attributes.values(), *acc_attributes.values()]
    comparable = bool(sets) and all(s == sets[0] for s in sets) and all(t[0] for s in sets for t in s)
    gate("paired_attributes", "장기·가속 3배치의 동일 시험항목 연결", "Link the same attributes across long-term and accelerated batches", comparable, ids=ids)
    # The user must establish the complete attribute set: the extraction layer
    # cannot know which expected tests are absent from a partial CTD document.
    gate("all_attributes", "전체 안정성 관리항목·배치 범위 확인", "Confirm all stability attributes and batches", review["all_attributes_confirmed"], source="review")
    gate("market_pack", "시판 예정 처방·포장 적합성 확인", "Confirm representative formulation and marketed pack", review["packaging_confirmed"], source="review")
    gate("storage_conditions", "장기·가속 보관조건 적합성 확인", "Confirm appropriate long-term and accelerated conditions", review["conditions_confirmed"] and bool(all_series) and all(_text(s.get("condition")) for s in all_series), source="review", ids=ids)
    source_temperatures = []
    wrong_condition = False
    for s in long_series:
        for text in (_text(s.get("condition")), _text(s.get("linked_condition"))):
            t, _ = _condition_numbers(text)
            if t is not None:
                source_temperatures.append(t)
    for kind, items in (("long_term", long_series), ("accelerated", acc_series)):
        for s in items:
            condition_values = [_condition_numbers(_text(s.get("condition"))), _condition_numbers(_text(s.get("linked_condition")))]
            for t, h in condition_values:
                if t is None:
                    continue
                if review["storage"] == "room":
                    permitted = ((25.0, 60.0), (30.0, 65.0), (30.0, 75.0), (25.0, 40.0), (30.0, 35.0)) if kind == "long_term" else ((40.0, 75.0), (40.0, 25.0))
                    wrong_condition = wrong_condition or ((t, h) not in permitted if h is not None else t not in ({25.0, 30.0} if kind == "long_term" else {40.0}))
                elif review["storage"] == "refrigerated":
                    wrong_condition = wrong_condition or (not 2 <= t <= 8 if kind == "long_term" else t != 25.0 or h is not None and h != 60.0)
    storage_conflict = bool(source_temperatures) and (
        review["storage"] == "room" and any(t < 15 or t > 35 for t in source_temperatures) or
        review["storage"] == "refrigerated" and any(not 2 <= t <= 8 for t in source_temperatures))
    gate("source_storage", "선택 보관구분과 원문 장기·가속조건 일치", "Selected storage class agrees with source long-term and accelerated conditions", selected and not storage_conflict and not wrong_condition and bool(source_temperatures), storage_conflict or wrong_condition, ids=ids)
    trend_known = review["trend_support"] in {"little_change", "statistical_support", "unanalysed_change"}
    gate("trend_evaluation", "변화·변동성 및 통계평가 근거", "Trend, variability and statistical support", trend_known and review["supporting_data_confirmed"], source="review")
    gate("commitment", "제안기간까지 장기시험 지속 계획", "Commit to long-term testing through the proposed period", review["commitment_confirmed"], source="review")
    if studies["unassigned"]["series_ids"]:
        gate("study_roles", "보관조건별 시험구분 연결", "Assign study roles to source conditions", False, ids=studies["unassigned"]["series_ids"])
    if review["region"] == "mfds_new_drug":
        gate("mfds_product", "국내 신약 완제 사용기간 적용 범위", "MFDS new drug product shelf-life scope",
             scope["entity"] == "product", scope["entity"] != "product", "review")
        gate("mfds_long_term", "국내 신약 장기 12개월 자료", "Twelve months long-term data for an MFDS new drug", common is not None and common >= 12, ids=long_term["series_ids"])
        gate("mfds_stress", "국내 신약 가혹시험 결과", "Stress study results for an MFDS new drug", studies["stress"]["status"] == "results_present", ids=[_text(r.get("id")) for r in studies["stress"]["records"]])
    elif studies["stress"]["status"] != "results_present":
        issues.append(_issue("stress_results", "가혹·분해경로 결과 연결 미확인", "Stress and degradation-pathway results are not linked", "review"))
    if review["region"] == "mfds_other":
        gate("regional_path", "국내 허가유형별 기간 설정 근거 검토", "Review the MFDS application-specific period rule", False, True, "review")

    # The hypothetical envelope uses the latest linked long-term observation.
    # A reviewed candidate uses the common period supported by every included
    # attribute/batch. Initial-only or scheduled-but-blank attributes therefore
    # retain a schedule gap without hiding the 9 -> 18 month rule scenario.
    # Neither route assumes product type or storage when they are unreviewed.
    scenario = candidate = None
    scenario_basis = observed if observed is not None and observed > 0 else None
    candidate_basis = common if common is not None and common > 0 else None
    cold = review["storage"] == "refrigerated"
    unanalysed = review["trend_support"] == "unanalysed_change"
    # FDA Q1E 2.5.1.1 uses a separate branch for this combination.
    if cold and unanalysed:
        rule = "L + 3 months (FDA Q1E 2.5.1.1)"
    elif cold or unanalysed:
        rule = "min(1.5 × L, L + 6 months)"
    else:
        rule = "min(2 × L, L + 12 months)"
    scenario_formula = candidate_formula = ""

    def ceiling(period):
        if cold and unanalysed:
            value = period + 3
        elif cold or unanalysed:
            value = min(1.5 * period, period + 6)
        else:
            value = min(2 * period, period + 12)
        if review["region"] == "mfds_new_drug":
            value = min(value, 24.0)
        return value

    if selected and scenario_basis is not None and review["region"] != "mfds_other":
        scenario = ceiling(scenario_basis)
        scenario_formula = rule
        if review["region"] == "mfds_new_drug":
            scenario_formula += "; MFDS new-drug initial proposal ≤24 months"
    if selected and candidate_basis is not None and review["region"] != "mfds_other":
        candidate_formula = rule
        if review["region"] == "mfds_new_drug":
            candidate_formula += "; MFDS new-drug initial proposal ≤24 months"
    blocked = any(c["status"] == "blocked" for c in conditions)
    all_met = bool(conditions) and all(c["status"] == "met" for c in conditions)
    if biological or frozen or review["region"] == "mfds_other":
        status = "not_applicable"
        scenario = None
        scenario_basis = None
    elif blocked:
        status = "held"
        scenario = None
        scenario_basis = None
    elif all_met and candidate_basis is not None:
        status, candidate = "conditional_candidate", ceiling(candidate_basis)
    elif scenario is not None:
        status = "scenario_only"
    else:
        status = "insufficient"
    return {"status": status, "observed_months": observed, "common_months": common,
            "scenario_months": scenario, "scenario_basis_months": scenario_basis if scenario is not None else None,
            "candidate_months": candidate, "candidate_basis_months": candidate_basis if candidate is not None else None,
            "scenario_formula": scenario_formula, "candidate_formula": candidate_formula if candidate is not None else "",
            "formula": candidate_formula if candidate is not None else scenario_formula,
            "conditions": conditions, "reason_codes": [c["key"] for c in conditions if c["status"] != "met"],
            "period_kind": "retest_period" if scope["entity"] == "substance" else "shelf_life",
            "approval_status": "not_assessed", "scope": "conditional_guideline_ceiling; not_regression_prediction_or_approval"}, issues


def build_stability_assessment(outcomes, review=None):
    """Build measured coverage, source inventory and explicitly conditional caps.

    ``review`` applies to exactly one ``scope_id``. All confirmations default to
    false and must be bound to source locations and a reviewer rationale.
    ``study_mappings`` may assign temperature-only series after source review;
    a suggested study type never silently becomes an actual assignment.
    """
    if not isinstance(outcomes, dict):
        raise ValueError("Use a CTD outcomes dictionary")
    stable = outcomes.get("stability", {}) if isinstance(outcomes.get("stability"), dict) else {}
    limits = []
    groups = {}

    def get_scope(record):
        key = _scope_key(record)
        scope_id = "stbs_" + _hash(key)
        if scope_id not in groups:
            identity = _identity(record)
            document = _text(record.get("document_id"))
            groups[scope_id] = {"id": scope_id, "label": " · ".join(v for v in (_text(record.get("document_name")) or document, _text(record.get("entity")), identity["product_name"], identity["strength"], identity["packaging"]) if v) or "Unassigned source scope",
                                "document_ids": [document] if document else [], "entity": _text(record.get("entity")) or "unassigned", "identity": identity,
                                "studies": {kind: _empty_study() for kind in STUDIES}, "study_suggestions": [], "claims": [], "sources": []}
        return groups[scope_id]

    raw_series = stable.get("series", []) if isinstance(stable.get("series"), list) else []
    if len(raw_series) > MAX_RECORDS:
        limits.append("series_limit")
    role_records = []
    for field in ("records", "conditions"):
        role_records.extend(r for r in _items(stable.get(field))[:MAX_RECORDS] if isinstance(r, dict))
    point_budget = MAX_RECORDS
    for original in raw_series[:MAX_RECORDS]:
        if not isinstance(original, dict):
            continue
        source_points = _items(original.get("points"))
        if len(source_points) > point_budget:
            limits.append("point_limit")
        series = _safe(deepcopy({k: v for k, v in original.items() if k != "points"}))
        series["points"] = _safe(deepcopy(source_points[:point_budget]))
        point_budget = max(0, point_budget - len(series["points"]))
        series["id"] = _text(series.get("id")) or "stbsr_" + _hash(series)
        scope = get_scope(series)
        decision = _review(review, scope["id"])
        declared = series.get("study_type") if series.get("study_type") in STUDIES else "unassigned"
        if declared == "unassigned":
            declared = _type(_text(series.get("condition")))
        declared_from_source = declared
        links = [r for r in role_records if r.get("document_id") == series.get("document_id")
                 and r.get("entity") == series.get("entity") and r.get("section_id")
                 and r.get("section_id") == series.get("section_id")
                 and r.get("kind") != "toc" and r.get("evidence_status") not in {"toc_only", "heading_only", "cross_reference_only"}]
        explicit_links = [(r, r.get("study_type") if r.get("study_type") in STUDIES and r.get("study_type") != "unassigned" else _type(_record_text(r))) for r in links]
        kinds = {k for r, k in explicit_links if k != "unassigned"}
        if declared == "unassigned" and len(kinds) == 1:
            declared = next(iter(kinds))
            references = [r for r, k in explicit_links if k == declared and _type(_record_text(r)) == declared]
            series["type_source_refs"] = [_safe(r) for r in references]
            series["linked_condition"] = " · ".join(dict.fromkeys(_text(r.get("statement") or r.get("raw") or r.get("text")) for r in references))[:4000]
            series["type_assignment"] = "same_document_entity_section_explicit_role; reviewer_confirmation_required"
        kind = decision["study_mappings"].get(series["id"], declared)
        series["declared_study_type"] = declared
        if declared != "unassigned" and kind != declared:
            series["role_conflict"] = True
        suggestion = declared if declared != "unassigned" else _suggest(_text(series.get("condition")))
        scope["study_suggestions"].append({"series_id": series["id"], "condition": _text(series.get("condition")),
                                           "suggested_study_type": suggestion, "source_type": declared_from_source,
                                           "needs_type_review": declared_from_source == "unassigned", "assigned_type": kind,
                                           "linked_condition": series.get("linked_condition", ""), "type_source_refs": series.get("type_source_refs", []),
                                           "document_id": _text(series.get("document_id")), "section_id": _text(series.get("section_id")),
                                           "source_context": _text(series.get("section_title")) or _text(series.get("linked_condition")) or _text(series.get("condition"))})
        study = scope["studies"][kind]
        study["series_ids"].append(series["id"])
        study["series"].append(series)
        study["records"].extend(p for p in _items(series.get("points"))[:MAX_RECORDS] if isinstance(p, dict))
        scope["sources"].extend(p for p in _items(series.get("points"))[:MAX_RECORDS] if isinstance(p, dict))

    for field in ("records", "conditions", "statements"):
        rows = stable.get(field, []) if isinstance(stable.get(field), list) else []
        if len(rows) > MAX_RECORDS:
            limits.append(field + "_limit")
        for original in rows[:MAX_RECORDS]:
            if not isinstance(original, dict):
                continue
            record = _safe(deepcopy(original))
            scope = get_scope(record)
            kind = record.get("study_type") if record.get("study_type") in STUDIES else "unassigned"
            if kind == "unassigned":
                kind = _type(_record_text(record))
            scope["studies"][kind]["records"].append(record)
            scope["sources"].append(record)

    claims = outcomes.get("shelf_life", {}).get("claims", []) if isinstance(outcomes.get("shelf_life"), dict) else []
    for original in claims[:MAX_RECORDS] if isinstance(claims, list) else []:
        if not isinstance(original, dict) or original.get("entity_role") in {"reference_standard", "reagent", "excipient", "packaging"}:
            continue
        record = _safe(deepcopy(original))
        # A claim is not a reason to create an otherwise empty stability scope.
        key = _scope_key(record)
        scope = groups.get("stbs_" + _hash(key))
        if scope:
            scope["claims"].append(record)
    selected_id = review.get("scope_id") if isinstance(review, dict) else None
    if selected_id in groups:
        selected_scope = groups[selected_id]
        normalized = _review(review, selected_id)
        selected_scope["linked_scope_ids"] = []
        selected_scope["link_conflicts"] = []
        for scope_id in normalized["linked_scope_ids"]:
            linked = groups.get(scope_id)
            if not linked:
                selected_scope["link_conflicts"].append({"scope_id": scope_id, "reason": "unavailable_source_scope"})
                continue
            conflicts = [key for key in _IDENTITY_KEYS if key != "scope_id" and selected_scope["identity"].get(key) and linked["identity"].get(key) and selected_scope["identity"][key].casefold() != linked["identity"][key].casefold()]
            if selected_scope["entity"] != linked["entity"] or selected_scope["entity"] not in {"product", "substance"}:
                conflicts.append("entity")
            if conflicts:
                selected_scope["link_conflicts"].append({"scope_id": scope_id, "reason": "conflicting_source_identity", "fields": conflicts})
                continue
            selected_scope["linked_scope_ids"].append(scope_id)
            selected_scope["document_ids"] = list(dict.fromkeys([*selected_scope["document_ids"], *linked["document_ids"]]))
            selected_scope["sources"].extend(deepcopy(linked["sources"]))
            selected_scope["claims"].extend(deepcopy(linked["claims"]))
            selected_scope["study_suggestions"].extend(deepcopy(linked["study_suggestions"]))
            for kind in STUDIES:
                selected_scope["studies"][kind]["series_ids"].extend(linked["studies"][kind]["series_ids"])
                selected_scope["studies"][kind]["series"].extend(deepcopy(linked["studies"][kind]["series"]))
                selected_scope["studies"][kind]["records"].extend(deepcopy(linked["studies"][kind]["records"]))
        # Apply the selected review's mappings to explicitly linked documents
        # too; their original standalone scope remains untouched.
        for kind in STUDIES:
            old = selected_scope["studies"][kind]
            for series in list(old["series"]):
                target_kind = normalized["study_mappings"].get(series["id"], kind)
                if target_kind == kind:
                    continue
                declared = series.get("declared_study_type", "unassigned")
                if declared != "unassigned" and target_kind != declared:
                    series["role_conflict"] = True
                old["series"].remove(series)
                old["series_ids"].remove(series["id"])
                point_ids = {_text(p.get("id")) or _hash(p) for p in _items(series.get("points")) if isinstance(p, dict)}
                old["records"] = [r for r in old["records"] if (_text(r.get("id")) or _hash(r)) not in point_ids]
                target = selected_scope["studies"][target_kind]
                target["series"].append(series)
                target["series_ids"].append(series["id"])
                target["records"].extend(p for p in _items(series.get("points")) if isinstance(p, dict))
                for suggestion in selected_scope["study_suggestions"]:
                    if suggestion["series_id"] == series["id"]:
                        suggestion["assigned_type"] = target_kind
    if outcomes.get("limited") or stable.get("limited"):
        limits.append("partial_document_extraction; unidentified_is_not_absent")
    for scope in groups.values():
        scope["extraction_limited"] = bool(limits)
        for kind, study in scope["studies"].items():
            unique = {}
            for record in study["records"]:
                unique[_text(record.get("id")) or _hash(record)] = record
            study["records"] = list(unique.values())
            facts = [_series_facts(s) for s in study["series"]]
            available = [f["observed_months"] for f in facts if f["observed_months"] is not None]
            # The common horizon is limited by EVERY extracted series in scope,
            # including a series whose endpoint is missing. Do not use a max.
            study["observed_months"] = max(available) if available else None
            study["common_months"] = min(f["observed_months"] for f in facts) if facts and all(f["observed_months"] is not None for f in facts) else None
            study["batches"] = sorted({_text(s.get("batch")) for s in study["series"] if _text(s.get("batch"))})
            study["tests"] = sorted({_text(s.get("test")) for s in study["series"] if _text(s.get("test"))})
            study["source_count"] = len(study["records"])
            actual = any(f["actual_count"] for f in facts)
            stress_results = kind == "stress" and any(_stress_completed(r) for r in study["records"])
            study["status"] = "results_present" if actual or stress_results else "conditions_only" if study["records"] else "missing"
            if any(f["ocr"] for f in facts) or any(_ocr(r) for r in study["records"]) and not stress_results:
                study["status"] = "unverified"
        scope["sources"] = list({_text(r.get("id")) or _hash(r): r for r in scope["sources"]}.values())
        scope["observed_months"] = scope["studies"]["long_term"]["observed_months"]
        scope["common_months"] = scope["studies"]["long_term"]["common_months"]
        available_months = [s["observed_months"] for s in scope["studies"].values() if s["observed_months"] is not None]
        scope["max_observed_months"] = max(available_months) if available_months else None
        scope["review"] = _review(review, scope["id"])
        scope["assessment"], scope["issues"] = _assess(scope, scope["review"])
    signature_input = {key: value for key, value in outcomes.items() if key != "stability_assessment"}
    return _safe({"schema_version": SCHEMA_VERSION, "signature": _hash(signature_input), "scopes": list(groups.values()),
                  "limitations": limits, "references": deepcopy(REFERENCES), "regulatory_decision": "not_performed"})
