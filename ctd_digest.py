"""Short display summaries, separate from unchanged CTD source evidence.

No source sentences, section excerpts or arbitrary source titles are returned as
overview text. Facts are narrowly labelled atomic values or typed table results.
Numeric comparison counts come only from supplied same-section metric records;
this module never calculates a result, compliance or an approval decision.
Strings are plain text; renderers must still escape them for HTML/Markdown.
"""
from __future__ import annotations

from copy import deepcopy
import re

from ctd_review import CHECKLIST

MAX_TEXT = 40_000
MAX_LINES = 2000
MAX_METRICS = 100
MAX_FACTS = 8
MAX_TOPICS = 8
_TITLES = {row["code"]: (row["title_ko"], row["title_en"]) for row in CHECKLIST}
_TOPICS = (
    ("identity", "제품·조성", "Identity and composition", r"product name|active ingredient|composition|dosage form|제품명|성분명|조성|제형|표시량"),
    ("manufacture", "제조·공정", "Manufacture and process", r"manufactur|process|in.process|제조|공정|중간체"),
    ("specification", "함량·규격", "Content and specifications", r"assay|specification|acceptance criteri|규격|허용기준|함량|한도"),
    ("methods", "분석법·조건", "Methods and conditions", r"analytical (?:method|procedure)|\bHPLC\b|\bLC[- /]UV\b|\bGC\b|\bIR\b|injection|wavelength|column|시험법|분석법|분석절차|주입량|파장|컬럼"),
    ("validation", "분석법 검증", "Method validation", r"validation|accuracy|precision|linearity|specificity|밸리데이션|정확성|정밀성|직선성|특이성"),
    ("batch", "배치·결과", "Batches and results", r"batch|\blot\b|test results?|reported results?|배치|제조번호|시험결과|측정결과"),
    ("impurities", "불순물·잔류물", "Impurities and residues", r"impurit|related substances|degrad|residual solvent|불순물|유연물질|분해산물|잔류용매"),
    ("stability", "안정성·보관", "Stability and storage", r"stability|storage|shelf.life|retest|안정성|보관|사용기간|유효기간|재시험"),
    ("packaging", "용기·포장", "Container and packaging", r"container|closure|packaging|용기|포장|밀봉"),
    ("microbiology", "미생물·무균", "Microbiology and sterility", r"microbi|steril|endotoxin|미생물|무균|엔도톡신"),
    ("qualifiers", "검출한계·정성 표기", "Limits and qualitative notation", r"\bND\b|\bBDL\b|\bBQL\b|\bLOD\b|\bLOQ\b|not detected|검출한계|정량한계|불검출"),
)
_TOPIC_REGEX = [(key, ko, en, re.compile(pattern, re.I)) for key, ko, en, pattern in _TOPICS]
_GAP = re.compile(r"\bnot\s+(?:yet\s+)?(?:been\s+)?(?:submitted|provided|available|performed|completed|included)\b|\b(?:pending|to be (?:provided|submitted))\b|\bno\s+[^.!?\n]{0,40}(?:data|evidence|reports?|results?)\b[^.!?\n]{0,40}\b(?:available|provided|submitted)\b|미제출|미제공|미수행|미완료|(?:자료|데이터)\s*(?:가|는)?\s*없|추후\s*제출|제출\s*예정|제출되지\s*않|제공되지\s*않", re.I)
_TAG = re.compile(r"<\s*/?\s*[A-Za-z][^>]*>")
_MARKDOWN = re.compile(r"!?\[[^\]]*\]\(|https?://|javascript:", re.I)
_NUMBER = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_UNIT = r"(?:%\s*(?:w/w|w/v|v/v)?|[µμunm]?g(?:\s*/\s*(?:mL|L|g|day))?|[µμum]?L(?:/min)?|nm|°\s*C|℃|months?|years?|days?|hours?|개월|개\s*월|년|일|시간|IU(?:/mL)?|EU/mL|ppm|ppb)"
_ATOMIC_NUMBER = re.compile(rf"\s*(?:(?:<=|>=|≤|≥|<|>|NMT|NLT|not above|not more than|below|above|up to)\s*)?{_NUMBER}(?:\s*(?:–|—|~|-|to|±)\s*{_NUMBER})?\s*(?:{_UNIT})?(?:\s*\((?:dry|dried|as-is|label claim|건조물|현물|표시량)(?:\s*basis|\s*기준)?\))?\s*", re.I)
_CENSORED = re.compile(r"(?:ND|N/D|BDL|BQL|not detected|불검출|(?:<=|>=|[<≤>≥])\s*(?:LOQ|LOD)|(?:<=|>=|[<≤>≥]|NMT|NLT)\s*" + _NUMBER + r"\s*(?:" + _UNIT + r")?)", re.I)
_QUALITATIVE = re.compile(r"(?:conforms?|complies|pass|fails?|no growth|N/A|not applicable|적합|부적합|불합격|발육없음|이상없음|해당없음)", re.I)
_STORAGE_PAIR = re.compile(rf"{_NUMBER}(?:\s*(?:–|-|~|±)\s*{_NUMBER})?\s*(?:°\s*C|℃)\s*[/,]\s*{_NUMBER}(?:\s*±\s*{_NUMBER})?\s*%\s*RH", re.I)
_FACT_LABELS = (
    ("storage", "보관 조건", "Storage condition", r"storage(?: conditions?)?|보관\s*조건", "condition"),
    ("shelf_life", "사용기간", "Shelf life", r"shelf[- ]?life|사용기간|유효기간", "condition"),
    ("retest", "재시험 기간", "Retest period", r"retest(?: period)?|재시험\s*기간", "condition"),
    ("batch", "배치 식별자", "Batch identifier", r"batch(?: number| no\.?)?|lot(?: number| no\.?)?|배치번호|배치|제조번호|로트번호", "identifier"),
    ("method_id", "시험법 번호", "Method identifier", r"(?:analytical )?method(?: number| no\.?| id)|procedure(?: number| id)|시험법\s*번호|분석법\s*번호|시험방법\s*번호", "identifier"),
    ("method_version", "시험법 판본", "Method version", r"(?:analytical )?method version|procedure version|시험법\s*(?:판본|버전)|분석법\s*(?:판본|버전)", "identifier"),
    ("document_version", "문서 판본", "Document version", r"document version|문서\s*(?:판본|버전)", "identifier"),
    ("wavelength", "검출 파장", "Detection wavelength", r"wavelength|UV wavelength|검출\s*파장|파장", "condition"),
    ("injection", "주입량", "Injection volume", r"injection volume|주입량", "condition"),
    ("flow", "유량", "Flow rate", r"flow(?: rate)?|유량", "condition"),
    ("temperature", "시험 온도", "Test temperature", r"column temperature|test temperature|컬럼\s*온도|시험\s*온도", "condition"),
    ("sample_amount", "조제 채취량", "Preparation amount", r"sample amount|sample mass|시료\s*채취량|검체량", "condition"),
    ("reference_potency", "표준품 지정값", "Assigned reference value", r"standard potency|reference potency|표준품\s*역가|표준품\s*순도", "condition"),
    ("qualifier", "정성·한계 표기", "Qualitative or limit notation", r"result|시험결과|결과", "qualifier"),
)
_FACT_REGEX = [(key, ko, en, re.compile(r"^\s*(?:" + labels + r")\s*(?:[:：=]|\t)\s*([^\n\r;|\t]+)", re.I), kind)
               for key, ko, en, labels, kind in _FACT_LABELS]


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _text(value) -> str:
    return value if isinstance(value, str) else "" if value is None else str(value) if isinstance(value, (int, float)) else ""


def _safe(value: str, maximum: int = 100) -> bool:
    return bool(value) and len(value) <= maximum and not _TAG.search(value) and not _MARKDOWN.search(value) and not any(ord(c) < 32 for c in value)


def _reference(value) -> dict:
    if not isinstance(value, dict):
        return {}
    allowed = {"format", "page", "paragraph", "table", "row", "sheet", "cells", "cell", "line", "start", "end", "part"}
    result = {}
    for key, item in value.items():
        if key not in allowed:
            continue
        if type(item) in {int, bool} or item is None:
            result[key] = item
        elif isinstance(item, str) and _safe(item, 120):
            result[key] = item
        elif isinstance(item, list):
            result[key] = [entry for entry in item[:100] if isinstance(entry, str) and _safe(entry, 40)]
    return result


def _lines(section: dict) -> list[dict]:
    rows = []
    sources = section.get("line_sources")
    if not isinstance(sources, list) or not sources:
        sources = section.get("source_units")
    if not isinstance(sources, list) or not sources:
        if _text(section.get("text")):
            sources = [{"text": _text(section.get("text")), "location": section.get("location", ""), "source_ref": section.get("source_ref", {}), "truncated": bool(section.get("limited"))}]
        elif isinstance(section.get("summary_evidence"), list) and section["summary_evidence"]:
            sources = section["summary_evidence"]
        else:
            sources = [{"text": text, "location": section.get("location", ""), "source_ref": section.get("source_ref", {})} for text in section.get("summary", []) if isinstance(text, str)]
    characters = 0
    for source in sources[:MAX_LINES]:
        if not isinstance(source, dict):
            continue
        raw = _text(source.get("text"))
        remaining = MAX_TEXT - characters
        if remaining <= 0:
            break
        text = raw[:remaining]
        characters += len(text)
        lines = text.splitlines()
        for index, line in enumerate(lines):
            if len(rows) >= MAX_LINES:
                return rows
            clipped = (source.get("complete") is False or source.get("trailing_line_incomplete") or source.get("truncated")) and index == len(lines) - 1 and not text.endswith(("\n", "\r"))
            clipped = clipped or (len(text) != len(raw) and index == len(lines) - 1)
            if line.strip() and not clipped:
                rows.append({"text": line, "location": _text(source.get("location", section.get("location", "")))[:160],
                             "source_ref": _reference(source.get("source_ref", section.get("source_ref", {})))})
    return rows


def _state(section: dict, rows: list[dict]) -> str:
    kind, evidence = section.get("kind"), section.get("evidence_status")
    if kind == "toc" or evidence == "toc_only":
        return "toc"
    if evidence in {"heading_only", "cross_reference_only"}:
        return "heading" if evidence == "heading_only" else "reference"
    if not rows:
        return "empty"
    texts = [row["text"].strip() for row in rows]
    if all(re.match(r"^(?:See\b|Refer\b|참조\s*[:：]|참고\s*[:：])", text, re.I) for text in texts):
        return "reference"
    nonheading = [text for text in texts if not re.match(r"^\s*(?:3\.2\.[SPAR]|2\.3|Module\s*[1-5]|모듈\s*[1-5])", text, re.I)]
    if not nonheading:
        return "heading"
    return "unclassified" if kind != "content" or (not section.get("code") and section.get("heading_scheme") != "source_heading") else "body"


def _title(section: dict, topics: list[dict], lang: str) -> str:
    if section.get("document_family") in {"ib", "protocol", "quality_document", "amendment", "template", "regulatory_label", "assessment_report"} and section.get("title"):
        return ((section.get("source_number", "") + " · ") if section.get("source_number") else "") + _text(section["title"])[:240]
    code = _text(section.get("code"))
    valid = re.fullmatch(r"[1-5](?:\.[A-Z0-9]{1,3}){0,5}", code, re.I)
    if valid:
        known = next((key for key in sorted(_TITLES, key=len, reverse=True) if code == key or code.startswith(key + ".")), None)
        if known:
            return code + " · " + _TITLES[known][0 if lang == "ko" else 1]
    if topics:
        return topics[0]["label"] + _t(lang, " · 내용 요약", " · content overview")
    source_title = _text(section.get("title"))[:300]
    for _, ko, en, expression in _TOPIC_REGEX:
        if expression.search(source_title):
            return _t(lang, ko + " · 검토 구간", en + " · review section")
    return _t(lang, "문서 내용 요약", "Document content overview")


def _topics(rows: list[dict], lang: str) -> list[dict]:
    result = []
    for key, ko, en, expression in _TOPIC_REGEX:
        count = sum(bool(expression.search(row["text"])) for row in rows)
        if count:
            result.append({"key": key, "label": _t(lang, ko, en), "count": count})
    return result[:MAX_TOPICS]


def _facts(rows: list[dict], lang: str) -> list[dict]:
    facts, seen = [], set()
    for row in rows:
        for key, ko, en, expression, kind in _FACT_REGEX:
            match = expression.search(row["text"])
            if not match:
                continue
            value = match[1].strip()
            # Sentence punctuation is not part of an atomic value. A decimal
            # point remains untouched; no number, qualifier or unit is coerced.
            if value.endswith(".") and not re.fullmatch(r"\d+\.", value):
                value = value[:-1].rstrip()
            if not _safe(value, 80):
                continue
            if kind == "condition" and not (_ATOMIC_NUMBER.fullmatch(value) or (key == "storage" and _STORAGE_PAIR.fullmatch(value))):
                continue
            if kind == "identifier" and (len(value.split()) > 4 or not re.fullmatch(r"[A-Za-z0-9가-힣][A-Za-z0-9가-힣 ._()/\-]{0,63}", value)):
                continue
            if kind == "qualifier" and not (_CENSORED.fullmatch(value) or _QUALITATIVE.fullmatch(value)):
                continue
            token = (key, value)
            if token in seen:
                continue
            seen.add(token)
            facts.append({"label": _t(lang, ko, en), "value": value, "kind": key, "location": row["location"], "source_ref": deepcopy(row["source_ref"])})
            if len(facts) >= MAX_FACTS:
                return facts
    return facts


def _result_fact(metric: dict, number: int, lang: str) -> dict | None:
    raw = _text(metric.get("result"))
    incomplete = metric.get("evidence_ref", {}).get("row_complete") is False or metric.get("reason") in {"truncated_source_row", "truncated_table_header", "possible_wrapped_layout_cell"}
    if incomplete:
        value, kind = _t(lang, "불완전한 표기", "Incomplete notation"), "partial_result"
    elif raw == "":
        value, kind = _t(lang, "공란", "Blank"), "missing_result"
    elif raw in {"-", "--", "–", "—"}:
        value, kind = raw, "unspecified_result"
    elif _safe(raw, 80) and _CENSORED.fullmatch(raw):
        value, kind = raw, "censored_result"
    elif _safe(raw, 80) and _ATOMIC_NUMBER.fullmatch(raw):
        value, kind = raw, "reported_result"
    elif _safe(raw, 40) and _QUALITATIVE.fullmatch(raw):
        value, kind = raw, "qualitative_result"
    else:
        return None
    label = _t(lang, f"표 결과 {number}", f"Table result {number}")
    test = _text(metric.get("test"))[:300]
    for expression, ko, en in ((r"assay|함량", "함량", "Assay"), (r"impurit|related substances|불순물|유연", "불순물", "Impurities"),
                               (r"dissolution|용출", "용출", "Dissolution"), (r"water|수분|건조감량", "수분·건조감량", "Water / drying loss"),
                               (r"endotoxin|엔도톡신", "엔도톡신", "Endotoxin"), (r"uniformity|균일성", "제제균일성", "Uniformity")):
        if re.search(expression, test, re.I):
            label = _t(lang, ko, en)
            break
    if _safe(test, 80) and len(test.split()) <= 8 and re.fullmatch(r"[A-Za-z0-9가-힣µμ% ()/_,.\-–]+", test) and not re.search(r"\b(?:was|were|is|are|shall|should)\b|[!?;]", test, re.I):
        label = test
    batch = _text(metric.get("batch"))
    unit = _text(metric.get("unit"))
    unit = unit if _safe(unit, 25) and (re.fullmatch(_UNIT, unit, re.I) or unit.casefold() == "ph") else ""
    basis = _text(metric.get("basis"))
    basis_labels = {"dry": ("건조물 기준", "Dried basis"), "as_is": ("현물 기준", "As-is basis"), "anhydrous": ("무수물 기준", "Anhydrous basis"),
                    "label": ("표시량 대비", "Label claim"), "unspecified": ("보고 기준 미기재", "Basis not stated"), "ambiguous": ("보고 기준 불명확", "Basis ambiguous")}
    basis_label = basis_labels.get(basis, ("보고 기준 미확인", "Basis unconfirmed"))[0 if lang == "ko" else 1]
    parts = [label]
    if _safe(batch, 40) and re.fullmatch(r"[A-Za-z0-9가-힣._/\-]+", batch):
        parts.append(batch)
    parts += [unit, basis_label]
    return {"label": " · ".join(part for part in parts if part), "value": value, "kind": kind,
            "unit": unit, "basis": basis if basis in basis_labels else "unknown",
            "location": _text(metric.get("location"))[:160], "source_ref": _reference(metric.get("source_ref"))}


def build_section_digest(section: dict, metrics: list[dict], lang: str = "ko") -> dict:
    """Build generated display copy without changing the source or metric data.

    ``source_units`` counts supplied source blocks, never pages or independent
    experiments. ``missing_mentions`` counts statements mentioning unavailable
    or follow-up material, without deciding its current regulatory absence.
    Numeric statuses mirror same-section typed metrics; no numeric comparison
    is inferred from prose, method versions, preparation quantities or limits.
    """
    if not isinstance(section, dict) or not isinstance(metrics, list) or lang not in {"ko", "en"}:
        raise ValueError("Use a section, metric records and ko/en language")
    rows = _lines(section)
    state = _state(section, rows)
    readable = state in {"body", "unclassified"}
    code = _text(section.get("code"))
    used = [row for row in rows if not (code and re.match(r"^\s*(?:CTD\s*)?" + re.escape(code) + r"(?:\s|$)", row["text"], re.I))] if readable else []
    topics = _topics(used, lang)
    missing = sum(bool(_GAP.search(row["text"])) for row in used)
    same_section = [metric for metric in metrics[:MAX_METRICS] if isinstance(metric, dict) and metric.get("section_id") == section.get("id")] if readable else []
    counts = {"within": 0, "outside": 0, "unassessed": 0}
    for metric in same_section:
        status = metric.get("comparison")
        counts[status if status in counts else "unassessed"] += 1
    source_units = section.get("source_units", [])
    units_count = sum(isinstance(unit, dict) for unit in source_units[:MAX_LINES]) if isinstance(source_units, list) else 0
    signals = {"results": len(same_section), **counts, "source_units": units_count, "missing_mentions": missing}
    status_labels = {"body": ("본문 기반 요약", "Body-based overview"), "unclassified": ("미분류 내용 요약", "Unclassified-text overview"),
                     "toc": ("목차 구간", "Contents entry"), "heading": ("제목만 식별", "Heading only"),
                     "reference": ("참조 안내 구간", "Cross-reference entry"), "empty": ("요약 근거 부족", "Insufficient summary evidence")}
    source_records = section.get("line_sources") or section.get("source_units") or []
    source_bound = isinstance(source_records, list) and (len(source_records) > MAX_LINES or sum(len(_text(item.get("text"))) for item in source_records[:MAX_LINES] if isinstance(item, dict)) > MAX_TEXT)
    display_limited = bool(source_bound or len(_text(section.get("text"))) > MAX_TEXT or len(metrics) > MAX_METRICS)
    limited = bool(section.get("limited")) or display_limited or bool(rows and not section.get("text") and not section.get("source_units") and not section.get("line_sources"))
    status_label = _t(lang, "표시 범위 제한", "Display scope limited") if display_limited and readable else _t(lang, "부분 추출 요약", "Partial-extraction overview") if limited and readable else status_labels[state][0 if lang == "ko" else 1]
    if not readable:
        coverage = _t(lang, "본문 근거 미식별", "Body evidence not identified")
        overview = {"toc": _t(lang, "목차의 구성 정보입니다. 본문 내용이나 시험 결과를 확인한 상태는 아닙니다.", "This is a contents entry. Body content and study results have not been established."),
                    "heading": _t(lang, "절 제목을 식별했습니다. 주요 내용과 결과를 요약할 본문 근거가 부족합니다.", "A section heading was identified; body evidence is insufficient for a content or results summary."),
                    "reference": _t(lang, "다른 자료를 참조하는 안내입니다. 참조 대상의 본문을 별도로 확인해야 합니다.", "This entry refers to other material. The referenced body evidence needs separate review."),
                    "empty": _t(lang, "읽은 범위에서 핵심 내용을 요약할 근거가 부족합니다. 원문과 추출 범위를 확인하세요.", "The readable input is insufficient for a substantive digest. Check the source and extraction scope.")}[state]
    else:
        coverage = _t(lang, "읽은 범위 일부 · 전체 구성 미확정", "Partial input · full coverage unconfirmed") if limited else _t(lang, "읽은 본문 범위 · 적용성 별도", "Readable input · applicability separate")
        if state == "unclassified":
            coverage = _t(lang, "CTD 분류 미확정 · 본문 범위 검토", "CTD classification unconfirmed · review input scope")
        overview = _t(lang, "본문의 주요 주제와 명시된 조건·표 결과를 정리했습니다. 적용 기준과 전체 자료의 완전성은 별도로 확인합니다.",
                      "This digest organises mentioned topics, explicit settings and table results. Applicability and full dossier completeness remain separate.") if topics or same_section else _t(lang, "절의 읽을 수 있는 텍스트를 식별했습니다. 핵심 조건·결과는 자동 요약 범위에서 미식별입니다.", "Readable section text was identified; key settings and results were not identified by this digest.")
    points = []
    if limited:
        points.append(_t(lang, "추출·표시한 범위가 일부이며 불완전한 행은 요약에서 제외합니다.", "The extraction or display scope is partial; incomplete lines are excluded from the digest."))
    if missing:
        points.append(_t(lang, f"미제출·후속 제출 관련 언급 {missing}건 · 현재 보완 상태 확인", f"{missing} mentions of unavailable or follow-up material · check current completion status"))
    if same_section:
        points.append(_t(lang, f"표 결과 {len(same_section)}건 · 기준 내 {counts['within']} · 기준 밖 {counts['outside']} · 대조 보류 {counts['unassessed']}",
                         f"{len(same_section)} table results · {counts['within']} within · {counts['outside']} outside · {counts['unassessed']} unassessed"))
    if topics:
        points.append(_t(lang, "주요 언급: ", "Mentioned topics: ") + " · ".join(topic["label"] for topic in topics[:3]))
    if not points:
        points.append(_t(lang, "원문 근거와 추가 확인 범위를 함께 검토하세요.", "Review the source evidence and the remaining scope together."))
    facts = _facts(used, lang)
    for index, metric in enumerate(same_section, 1):
        fact = _result_fact(metric, index, lang)
        if fact and len(facts) < MAX_FACTS:
            facts.append(fact)
    substantive=[]
    if readable:
        from document_summary_model import build_summary_details
        detail=build_summary_details({'sections':[section]},same_section,{},lang,clinical_documents={'documents':[]})
        substantive=detail['section_summaries'][0]['facts'] if detail['section_summaries'] else []
        if substantive:
            overview='; '.join(f['text'] for f in substantive[:3])
            if any(f['statement_state']=='planned' for f in substantive[:3]):
                overview+=_t(lang,' · 계획 기재이며 실행 결과와 구분합니다.',' · Planned content, separate from executed results.')
            points=[p for p in points if not p.startswith(('주요 언급:','Mentioned topics:'))]
            points += [f['text'] for f in substantive[:max(0,4-len(points))]]
    return {"title": _title(section, topics, lang), "overview": overview, "points": points[:4], "facts": facts,
            "substantive_facts":substantive,"topics": topics, "signals": signals, "status_label": status_label, "coverage_label": coverage}
