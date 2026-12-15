"""Source-linked identities, composition and substance/product quality controls.

Only explicit structured source fields become display data. Specification-only
rows never become results, zeroes or passes. Supplied CTD metric comparisons are
reused, not recalculated. CTD S.4/P.5 or a narrowly explicit unclassified heading
establishes the control entity; generic material words do not. No I/O occurs.
All strings remain plain text and must be escaped by the final renderer.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re

from ctd_metrics import (_bases, _batch_label, _hold_ocr_comparison, _layout_continuation, _line_complete,
                         _norm, _origin, _separator, _split, _table_identity,
                         _units, _without_declarations)

MAX_CONTROLS = 1000
MAX_SECTIONS = 2000
MAX_SECTION_CHARS = 40_000
MAX_CELL_CHARS = 2000
MAX_IDENTITIES = 80
MAX_COMPOSITION = 500
IDENTITY_FIELDS = ("product", "ingredient", "strength", "dosage_form", "manufacturer", "route")
_HEADERS = {
    "test": {"test", "testitem", "parameter", "parameters", "parameterstested", "시험", "시험항목", "항목"},
    "criterion": {"specification", "specifications", "acceptancecriteria", "acceptancecriterion", "criterion", "기준", "규격", "허용기준", "기준규격"},
    "method": {"method", "methodreference", "testmethod", "analyticalmethod", "analyticalprocedure", "procedure", "시험방법", "시험법", "분석법", "분석절차", "시험법번호"},
    "result": {"result", "results", "testresult", "testresults", "시험결과", "결과", "측정결과"},
    "unit": {"unit", "units", "단위"}, "basis": {"basis", "reportingbasis", "보고기준", "환산기준"},
    "batch": {"batch", "batchno", "batchnumber", "lot", "lotno", "제조번호", "배치", "배치번호", "로트번호"},
}
_IDENTITY_LABELS = {
    "product": r"product name|drug product(?: name)?|trade name|제품명|품목명|제제명",
    "ingredient": r"drug substance(?: name)?|active ingredients?|active substance|API(?: name)?|ingredient name|INN|원료의약품명|성분명|주성분|유효성분",
    "strength": r"(?:drug product |product )?strength|label claim|content per (?:dosage )?unit|표시량|단위당\s*함량|제제함량",
    "dosage_form": r"(?:drug product |product )?dosage form|pharmaceutical form|제형",
    "manufacturer": r"(?:drug product |product )?manufacturer|manufacturing site|제조원|제조소|제조업체",
    "route": r"(?:drug product |product )?route(?: of administration)?|administration route|투여경로",
}
_LABEL = {field: re.compile(r"^\s*(?:" + text.replace(" ", r"[ \t]+") + r")\s*[:：=]\s*([^\n\r;|\t]+)\s*$", re.I) for field, text in _IDENTITY_LABELS.items()}
_LABEL_EXACT = {field: re.compile(r"^(?:" + text.replace(" ", r"[ \t]+") + r")$", re.I) for field, text in _IDENTITY_LABELS.items()}
_EXPLICIT_SUBSTANCE = re.compile(r"^\s*(?:drug substance(?: quality)? (?:specifications?|controls?)|(?:specifications? for|control of) (?:the )?drug substance|원료(?:의약품)?\s*(?:규격|기준(?:\s*및\s*시험방법)?|(?:품질\s*)?관리))\s*[:：]?(?:\s*\([^\n]{1,80}\))?\s*$", re.I)
_EXPLICIT_PRODUCT = re.compile(r"^\s*(?:drug product(?: quality)? (?:specifications?|controls?)|(?:specifications? for|control of) (?:the )?drug product|완제(?:의약품)?\s*(?:규격|기준(?:\s*및\s*시험방법)?|(?:품질\s*)?관리))\s*[:：]?(?:\s*\([^\n]{1,80}\))?\s*$", re.I)
_OTHER_HEADING = re.compile(r"^\s*(?:reference standards?|excipients?|raw materials?|starting materials?|표준품|첨가제|출발물질|원자재)(?:\s+(?:specifications?|controls?|quality))?\s*[:：]?\s*$", re.I)
_PURE_XREF = re.compile(r"^\s*(?:see\b|refer(?:red)?\s+to\b|cross[- ]reference\b|참조\s*[:：]?|참고\s*[:：]?|(?:3\.2\.[SP](?:\.\d+)*|2\.3\.[SP](?:\.\d+)*))", re.I)
_TABLET = re.compile(r"^\s*(?P<product>[A-Z][A-Za-z0-9'() .-]{0,55}\s+tablets?)\s+contain(?:s)?\s+(?P<strength>\d+(?:\.\d+)?\s*(?:mg|[µμu]g|mcg|g))\s+(?:of\s+)?(?P<ingredient>[A-Za-z][A-Za-z0-9'() \-]{1,70})\s*[.]?\s*$")
_HYPOTHETICAL = re.compile(r"\b(?:synthetic|fictional|hypothetical|example|should|would|could|may|not|do not|does not)\b|가상|예시|미함유|함유하지", re.I)
_MASS = re.compile(r"\d\s*(?:mg|[µμu]g|mcg|ng|g|mL|IU|units?)\b", re.I)
_SPEC_TEST_LABELS = {
    _norm(label) for label in (
        "Assay", "Content", "Water", "Water content", "Related substances", "Organic impurities", "Impurities",
        "Identity", "Identification", "Dissolution", "Uniformity of dosage units", "Content uniformity", "Residual solvents",
        "Loss on drying", "Residue on ignition", "pH", "Appearance", "Bacterial endotoxins", "Microbial limits",
        "함량", "정량", "수분", "유연물질", "순도", "확인", "확인시험", "용출", "제제균일성", "함량균일성",
        "잔류용매", "건조감량", "강열잔분", "성상", "엔도톡신", "미생물한도", "중금속", "Heavy metals", "Sterility", "무균", "pH측정", "제제균일성",
    )
}
_LABEL_CRITERION_START = re.compile(r"^(?:(?:NMT|NLT|not more than|not less than|less than|more than|at least|at most)\s*)?(?:[<>≤≥]=?\s*)?\d", re.I)
_LABEL_QUALITATIVE = re.compile(r"^(?:conforms?|complies|positive|negative|not detected|ND|BDL|BQL|적합|양성|음성|불검출)(?:\s+to\s+(?:the\s+)?(?:reference standard|standard|specification))?[.]?$", re.I)
_PREPARATION_VALUE = re.compile(r"\b(?:sample|standard|reference solution|dissolve|dilute|dilution|weigh|aliquot|preparation|prepared|purity|potency)\b|검액|표준액|조제|용해|희석|분취|역가|순도보정", re.I)
_PASSPORT_SENSITIVE = {"route", "strength", "dosage_form", "manufacturer"}
_STUDY_TITLE = re.compile(r"\b(?:nonclinical|preclinical|clinical|toxicolog\w*|toxic(?:ity)?|pharmacokinetic\w*|study|trial)\b|비임상|임상|독성|약동학|시험\s*(?:개요|설계|번호|보고서)", re.I)
_STUDY_BLOCK = re.compile(r"^\s*(?:(?:study|trial)\s*(?:ID|no\.?|number|title|design|type|route|report)|(?:toxicity|toxicology|nonclinical|preclinical|clinical)\s*(?:study|assessment|report|summary)|시험\s*(?:번호|명|설계|동물)|독성\s*시험|비임상\s*시험|임상\s*시험)\b", re.I | re.M)
_PRODUCT_INTRO = re.compile(r"\b(?:drug product|product)\s+(?:information|description|overview|profile|identity|particulars)\b|제품\s*(?:정보|개요|설명)|품목\s*(?:정보|개요)", re.I)
_PRODUCT_NAME_LINE = re.compile(r"^\s*(?:drug product name|product name|제품명|품목명|제제명)\s*(?:[:：=]|\t|\|)", re.I | re.M)
_RECIPE_ROLES = {_norm(value) for value in ("주성분", "유효성분", "약효성분", "부형제", "용해보조제", "항산화제", "보존제", "완충제", "용제", "착색제", "결합제", "붕해제", "활택제", "코팅제", "Active ingredient", "Active substance", "API", "Excipient", "Filler", "Solubilizer", "Antioxidant", "Preservative", "Buffer", "Solvent", "Vehicle")}
_ACTIVE_ROLE = re.compile(r"^(?:주성분|유효성분|약효성분|active ingredient|active substance|API)$", re.I)
_RECIPE_STANDARD = re.compile(r"^(?:KP|USP(?:[- ]?NF)?|EP|Ph\.?\s*Eur\.?|JP|BP|별규|사내규격|in[- ]?house(?: specification)?)$", re.I)
_IDENTITY_HEADER_ATOMS = {_norm(value) for value in ("Test substance", "Test material", "Ingredient", "Ingredient name", "Component", "Component name", "Batch", "Batch No", "Batch No.", "Lot", "Lot No.", "Purity", "Potency", "Amount", "Quantity", "Unit", "Function", "Role", "Specification", "Result", "Method", "시험물질", "시험물질명", "성분", "성분명", "원료명", "제조번호", "배치", "배치번호", "순도", "역가", "분량", "함량", "단위", "역할", "용도", "규격", "기준", "결과", "시험방법")}
_PDF_PASSPORT_PRODUCT = re.compile(
    r"^\s*Product(?:\s+name)?\s*[:：]\s*(?P<product>[^\n\t]{1,180}?)\s+"
    r"(?:Batch|Lot)\s*(?:No\.?|Number)?\s*[:：]\s*(?P<batch>[A-Za-z0-9][A-Za-z0-9_./-]{0,79})\s*$", re.I)
_PDF_PASSPORT_STRENGTH = re.compile(
    r"^\s*Strength\s*[:：]\s*(?P<strength>\d+(?:[.,]\d+)?\s*(?:mg|[µμu]g|mcg|ng|g|IU|units?)"
    r"(?:\s*/\s*(?:tablets?|capsules?|vials?|mL))?)"
    r"(?:\s+(?:Packaging|Container(?:\s+closure)?)\s*[:：]\s*[^\n]{1,200})?\s*$", re.I)
_CTD_PRODUCT_HEADER = re.compile(
    r"^\s*(?P<ingredient>[A-Za-z][A-Za-z0-9'’., -]{1,100}?)\s*"
    r"\((?P<product>[A-Za-z][A-Za-z0-9'’ .-]{0,59})\)\s+"
    r"(?P<strength>\d+(?:\.\d+)?\s*(?:mg|[µμu]g|mcg|ng|g))\s+"
    r"(?P<dosage_form>(?:film[- ]coated\s+)?(?:tablets?|capsules?))\s+"
    r"(?P<code>3\.2\.P(?:\.\d{1,2}){0,4})(?:[_ ]\d+(?:\.\d+){0,3})?\s*$", re.I)
_PRINTED_PAGE = re.compile(r"\bPage\s*[:：]?\s*(?P<page>[1-9]\d{0,4})\s*(?:/|of)\s*(?P<total>[1-9]\d{0,4})\s*$", re.I)


def _text(value) -> str:
    return value if isinstance(value, str) else "" if value is None else str(value) if isinstance(value, (int, float)) else ""


def _id(*parts) -> str:
    return sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:24]


def _entity(code: str, heading: str = "") -> str:
    if re.match(r"^3\.2\.S\.4(?:\.|$)", code, re.I):
        return "substance"
    if re.match(r"^3\.2\.P\.5(?:\.|$)", code, re.I):
        return "product"
    if code:
        return "unassigned"
    if _EXPLICIT_SUBSTANCE.fullmatch(heading):
        return "substance"
    if _EXPLICIT_PRODUCT.fullmatch(heading):
        return "product"
    return "unassigned"


def _quality_scope(section: dict) -> dict:
    scope = section.get("quality_scope")
    if not isinstance(scope, dict) or scope.get("entity") not in {"substance", "product"} or scope.get("status") != "explicit_heading":
        return {}
    evidence = scope.get("evidence")
    if not isinstance(evidence, dict) or not _text(evidence.get("text")).strip() or not (evidence.get("location") or evidence.get("source_ref")):
        return {}
    return scope


def _section_entity(section: dict) -> str:
    identified = _entity(_text(section.get("code")), _text(section.get("title")))
    return identified if identified != "unassigned" else _quality_scope(section).get("entity", "unassigned")


def _refs(value) -> dict:
    return deepcopy(value) if isinstance(value, dict) else {}


def _source_hash(section: dict, documents: dict) -> str:
    document = documents.get(section.get("document_id"), {})
    for value in (document.get("sha256"), document.get("source_hash"), document.get("file_id"), section.get("document_id")):
        if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{64}", value):
            return value
    return ""


def _rows(section: dict) -> list[dict]:
    """Use whole source lines and existing CTD origin/completeness guards."""
    text = _text(section.get("text"))[:MAX_SECTION_CHARS]
    if len(text) < len(_text(section.get("text"))):
        boundary = max(text.rfind("\n"), text.rfind("\r"))
        text = text[:boundary + 1] if boundary >= 0 else ""
    rows, offset = [], 0
    for number, original in enumerate(text.splitlines(keepends=True), 1):
        line = original.rstrip("\r\n")
        end = offset + len(line)
        location, reference, ambiguous = _origin(section, offset, end)
        rows.append({"text": line, "start": offset, "end": end, "line": number, "location": location,
                     "source_ref": reference, "complete": _line_complete(section, offset, end), "ambiguous": ambiguous})
        offset += len(original)
    return rows


def _header(cells: list[str]) -> dict | None:
    roles = {key: [] for key in _HEADERS}
    for index, raw in enumerate(cells):
        token = _norm(_without_declarations(raw))
        role = next((key for key, aliases in _HEADERS.items() if token in aliases), None)
        if role is None and re.match(r"^(?:results?|test results?|결과|시험결과)\s*(?:[([]|batch\b|lot\b)", _without_declarations(raw), re.I):
            role = "result"
        if role:
            roles[role].append(index)
    if len(roles["test"]) != 1 or not (roles["criterion"] or roles["method"]):
        return None
    if any(len(roles[key]) > 1 for key in ("criterion", "method", "unit", "basis", "batch")):
        return None
    if len(roles["result"]) > 1:
        batches = [_batch_label(cells[index]) for index in roles["result"]]
        if not all(batches) or len({_norm(batch) for batch in batches}) != len(batches):
            return None
    return {"roles": roles, "cells": cells}


def _single(values: set[str]) -> str:
    return next(iter(values)) if len(values) == 1 else ""


def _declarations(header: dict, cells: list[str], result_index: int | None) -> tuple[str, str]:
    roles = header["roles"]
    declarations = " ".join(header["cells"][roles[role][0]] for role in ("test", "criterion", "unit", "basis") if roles[role])
    for role in ("test", "criterion", "unit", "basis"):
        if roles[role]:
            declarations += " " + cells[roles[role][0]]
    if result_index is not None:
        declarations += " " + cells[result_index]
    bases = _bases(declarations)
    return _single(_units(declarations)), _single(bases) if len(bases) == 1 else "ambiguous" if bases else "unspecified"


def _test_identifier(value: str) -> bool:
    return bool(value.strip()) and len(value) <= 160 and "\n" not in value and len(value.split()) <= 18


def _tables(section: dict, limitations: list[str]) -> list[dict]:
    output, header = [], None
    code = _text(section.get("code"))
    section_entity = _section_entity(section)
    named_entity = section_entity
    context_identity = None
    fresh_heading = section_entity != "unassigned"
    rows = _rows(section)
    raw_lines = [row["text"] for row in rows]
    for index, row in enumerate(rows):
        text = row["text"]
        explicit = _entity("", text) if not code else "unassigned"
        if explicit != "unassigned":
            named_entity, header, context_identity, fresh_heading = explicit, None, None, True
            continue
        if not code and _OTHER_HEADING.fullmatch(text):
            named_entity, header, context_identity, fresh_heading = "unassigned", None, None, False
            continue
        cells = _split(text)
        if cells and all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells):
            continue
        detected = _header(cells) if cells else None
        if detected:
            identity = _table_identity(row["source_ref"])
            if not code and section_entity == "unassigned" and not fresh_heading and context_identity is not None and identity != context_identity:
                named_entity = "unassigned"
            context_identity = identity
            fresh_heading = False
            header = {**detected, "row": row, "separator": _separator(text), "entity": section_entity if code else named_entity}
            continue
        if not cells:
            header = None
            if text.strip() and not code:
                named_entity = section_entity
                context_identity = None
                fresh_heading = section_entity != "unassigned"
            continue
        if not header or len(cells) != len(header["cells"]) or any(len(cell) > MAX_CELL_CHARS for cell in cells):
            header = None
            continue
        if _separator(text) != header["separator"] and "space" in {_separator(text), header["separator"]}:
            header = None
            continue
        before, now = _table_identity(header["row"]["source_ref"]), _table_identity(row["source_ref"])
        if before is not None and now is not None and before != now:
            header = None
            continue
        if not row["complete"] or not header["row"]["complete"] or row["ambiguous"] or header["row"]["ambiguous"]:
            limitations.append("불완전하거나 위치가 불명확한 표 행을 관리항목에서 제외했습니다.")
            continue
        if header["separator"] == "space" and _layout_continuation(raw_lines, index, len(cells)):
            limitations.append("줄바꿈된 공간 정렬 표의 행은 추정하여 합치지 않았습니다.")
            continue
        roles = header["roles"]
        test = cells[roles["test"][0]]
        if not _test_identifier(test):
            limitations.append("긴 자유 서술형 시험명은 정형 관리항목으로 만들지 않았습니다.")
            continue
        criterion = cells[roles["criterion"][0]] if roles["criterion"] else ""
        method = cells[roles["method"][0]] if roles["method"] else ""
        for result_index in roles["result"] or [None]:
            result = cells[result_index] if result_index is not None else ""
            unit, basis = _declarations(header, cells, result_index)
            batch = cells[roles["batch"][0]] if roles["batch"] else _batch_label(header["cells"][result_index]) if result_index is not None else ""
            output.append({"test": test, "criterion": criterion, "result": result, "method": method, "batch": batch, "unit": unit, "basis": basis,
                           "entity": header["entity"], "row": row, "header": header["row"], "result_index": result_index,
                           "has_result_column": result_index is not None})
            if len(output) >= MAX_CONTROLS:
                limitations.append(f"개별 절의 관리항목은 {MAX_CONTROLS}행 범위로 제한했습니다.")
                return output
    return output


def _base_control(section: dict, source: dict, documents: dict, identity) -> dict:
    result = {"id": "quality_" + _id(section.get("id"), identity), "entity": source.get("entity", "unassigned"),
            "section_id": section.get("id", ""), "section_code": section.get("code", ""), "document_id": section.get("document_id", ""),
            "document_name": section.get("document_name", ""), "location": source.get("location", section.get("location", "")),
            "source_ref": _refs(source.get("source_ref", section.get("source_ref", {}))), "source_hash": _source_hash(section, documents),
            "test": "", "criterion": "", "result": "", "unit": "", "basis": "unspecified", "batch": "", "method": "",
            "comparison": "unassessed", "evidence_status": "mentioned", "excerpt": "", "value": None, "lower": None, "upper": None,
            "entity_scope_evidence": deepcopy(_quality_scope(section))}
    return _hold_ocr_comparison(result, result["source_ref"])


def _wide_pdf_specifications(section: dict, limitations: list[str]) -> list[dict]:
    """Read clear single-line PDF spec cells without joining wrapped clauses."""
    output, header = [], None
    for row in _rows(section):
        ref = row["source_ref"]
        if ref.get("format") != "pdf" or ref.get("text_mode") != "layout":
            continue
        if header and ref.get("page") != header["row"]["source_ref"].get("page"):
            header = None
        cells = [cell.strip() for cell in re.split(r" {8,}", row["text"].strip())]
        detected = _header(cells) if len(cells) == 3 else None
        if detected and all(len(detected["roles"][role]) == 1 for role in ("test", "criterion", "method")) and not detected["roles"]["result"]:
            header = {**detected, "row": row}
            continue
        if not header or not row["text"].strip() or re.match(r"\s*(?:Confidential|Page\s+\d)", row["text"], re.I):
            continue
        if not row["complete"] or row["ambiguous"] or not header["row"]["complete"] or header["row"]["ambiguous"] or len(cells) != 3:
            continue
        roles = header["roles"]
        test, criterion, method = (cells[roles[role][0]] for role in ("test", "criterion", "method"))
        normalized_test = _norm(test)
        known = normalized_test in _SPEC_TEST_LABELS or (normalized_test.endswith("시험") and normalized_test[:-2] in _SPEC_TEST_LABELS)
        if not known or not criterion or not method or not _test_identifier(test) or max(map(len, cells)) > MAX_CELL_CHARS:
            continue
        if re.search(r"related|impurit|residual|solvent|particul|유연|불순|잔류|미립자", test, re.I):
            limitations.append("PDF의 여러 줄 복합 규격은 단일 행의 일부 기준으로 축약하지 않고 원문 확인 대상으로 남겼습니다.")
            continue
        unit, basis = _declarations(header, cells, None)
        output.append({"test": test, "criterion": criterion, "method": method, "result": "", "batch": "", "unit": unit, "basis": basis,
                       "entity": _section_entity(section), "row": row, "header": header["row"], "result_index": None, "has_result_column": False})
        if len(output) >= MAX_CONTROLS:
            break
    return output


def _specification_labels(section: dict, documents: dict, limitations: list[str]) -> list[dict]:
    """Short known test labels only inside the explicit S.4.1/P.5.1 leaf."""
    code = _text(section.get("code"))
    if not re.fullmatch(r"3\.2\.(?:S\.4\.1|P\.5\.1)", code, re.I):
        return []
    output = []
    for row in _rows(section):
        match = re.fullmatch(r"\s*([^:：\t|]{1,80})\s*[:：]\s*(.{1,240})\s*", row["text"])
        if not match or _norm(match[1]) not in _SPEC_TEST_LABELS:
            continue
        criterion = match[2].strip()
        qualitative = bool(_LABEL_QUALITATIVE.fullmatch(criterion))
        if len(criterion.split()) > 25 or _PURE_XREF.match(criterion) or (not qualitative and _PREPARATION_VALUE.search(criterion)):
            continue
        if not (_LABEL_CRITERION_START.match(criterion) or qualitative):
            continue
        if not row["complete"] or row["ambiguous"]:
            limitations.append("불완전하거나 위치가 불명확한 규격 라벨 행을 관리항목에서 제외했습니다.")
            continue
        result = _base_control(section, {**row, "entity": _entity(code)}, documents, ["specification_label", row["start"], match[1].strip()])
        bases = _bases(criterion)
        result.update({"test": match[1].strip(), "criterion": criterion, "unit": _single(_units(criterion)),
                       "basis": _single(bases) if len(bases) == 1 else "ambiguous" if bases else "unspecified",
                       "evidence_status": "criterion_only", "excerpt": row["text"],
                       "evidence_ref": {"text_start": row["start"], "text_end": row["end"], "text_line": row["line"], "row_complete": True}})
        output.append(result)
        if len(output) >= MAX_CONTROLS:
            limitations.append(f"규격 라벨의 관리항목은 {MAX_CONTROLS}행 범위로 제한했습니다.")
            break
    return output


def _development_product_scope(section: dict, metric: dict) -> dict:
    """Keep a physically linked P.2 product comparison distinct from P.5."""
    scope = metric.get("entity_scope_evidence")
    if (metric.get("record_scope") != "development_batch_comparison"
            or metric.get("table_layout") != "pdf_development_multirow_batches"
            or metric.get("entity") != "product"
            or not re.match(r"^3\.2\.P\.2(?:\.|$)", _text(section.get("code")), re.I)
            or not isinstance(scope, dict) or scope.get("entity") != "product"
            or scope.get("status") != "source_development_header"):
        return {}
    evidence = scope.get("evidence")
    if not isinstance(evidence, dict) or not _text(evidence.get("text")).strip() or not evidence.get("location"):
        return {}
    source, header = metric.get("source_ref"), evidence.get("source_ref")
    if (not isinstance(source, dict) or not isinstance(header, dict)
            or source.get("format") != "pdf" or header.get("format") != "pdf"
            or type(source.get("page")) is not int or source["page"] < 1
            or type(source.get("table")) is not int or source["table"] < 1
            or _table_identity(source) != _table_identity(header)):
        return {}
    return deepcopy(scope)


def _from_metric(section: dict, metric: dict, table: dict | None, documents: dict) -> dict:
    source = {"entity": table["entity"] if table else _section_entity(section),
              "location": metric.get("location", ""), "source_ref": metric.get("source_ref", {})}
    result = _base_control(section, source, documents, metric.get("id") or [metric.get("test"), metric.get("result"), metric.get("location"), metric.get("batch")])
    for key in ("test", "criterion", "result", "unit", "basis", "batch", "excerpt", "value", "lower", "upper", "lower_inclusive", "upper_inclusive", "reason", "evidence_ref", "header_source_ref", "comparison_note", "record_kind", "record_scope", "status", "timepoint", "timepoint_date", "qualifier", "strand", "analyte", "context_evidence", "source_verification", "verification_required", "verification_reason", "batch_source_ref", "timepoint_source_ref", "parameter_header_source_ref", "criterion_header_source_ref", "result_header_source_ref", "product_header_source_ref", "criterion_source_ref", "test_group_source_ref", "timepoint_raw", "timepoint_months_candidate", "timepoint_interpretation", "timepoint_verification_required", "footnote_markers", "table_layout", "batch_label_as_stated", "batch_product_as_stated", "source_scope_note"):
        if key in metric:
            result[key] = deepcopy(metric[key])
    result["method"] = table["method"] if table else ""
    result["comparison"] = metric.get("comparison") if metric.get("comparison") in {"within", "outside", "unassessed"} else "unassessed"
    development_scope = _development_product_scope(section, metric)
    if development_scope:
        result.update(entity="product", entity_scope_evidence=development_scope, comparison="unassessed",
                      reason="development_comparison_not_release_specification")
    if _PURE_XREF.match(_text(result["criterion"])):
        result["criterion"] = ""
        result["comparison"] = "unassessed"
    result["evidence_status"] = "result_reported" if result["result"] != "" else "criterion_only" if result["criterion"] else "mentioned"
    result["metric_id"] = metric.get("id", "")
    return _hold_ocr_comparison(result, result["source_ref"], result.get("header_source_ref"), metric,
                                table["row"]["source_ref"] if table else {},
                                table["header"]["source_ref"] if table else {})


def _from_table(section: dict, table: dict, documents: dict) -> dict:
    source = {**table["row"], "entity": table["entity"]}
    result = _base_control(section, source, documents, [table["row"]["start"], table["result_index"], table["test"]])
    result.update({key: table[key] for key in ("test", "criterion", "result", "unit", "basis", "batch", "method")})
    result["excerpt"] = table["header"]["text"] + "\n" + table["row"]["text"]
    result["evidence_ref"] = {"text_start": table["row"]["start"], "text_end": table["row"]["end"], "text_line": table["row"]["line"], "row_complete": True, "header_complete": True}
    result["header_source_ref"] = _refs(table["header"]["source_ref"])
    if _PURE_XREF.match(result["criterion"]):
        result["criterion"] = ""
    if _PURE_XREF.match(result["method"]):
        result["method"] = ""
    result["evidence_status"] = "result_reported" if result["result"] != "" else "criterion_only" if result["criterion"] else "mentioned"
    return _hold_ocr_comparison(result, result["source_ref"], result["header_source_ref"])


def _metric_complete(metric: dict) -> bool:
    ref = metric.get("evidence_ref") if isinstance(metric.get("evidence_ref"), dict) else {}
    return not (ref.get("row_complete") is False or ref.get("header_complete") is False or metric.get("reason") in {
        "truncated_source_row", "truncated_table_header", "possible_wrapped_layout_cell", "ambiguous_row_source_location"})


def _matches(metric: dict, table: dict) -> bool:
    ref = metric.get("evidence_ref") if isinstance(metric.get("evidence_ref"), dict) else {}
    if type(ref.get("text_start")) is int:
        if ref["text_start"] != table["row"]["start"]:
            return False
        if ref.get("result_column") and table["result_index"] is not None and ref["result_column"] != table["result_index"] + 1:
            return False
    return all(_text(metric.get(key)) == table[key] for key in ("test", "criterion", "result")) and not (metric.get("batch") and table["batch"] and metric["batch"] != table["batch"])


def _candidate(section: dict, row: dict, value: str, entity: str = "") -> dict:
    return {"value": value, "document_id": section.get("document_id", ""), "document_name": section.get("document_name", ""),
            "location": row["location"], "excerpt": row["text"], "source_ref": _refs(row["source_ref"]), "section_code": section.get("code", ""),
            "entity_scope": entity or ("drug_substance" if _text(section.get("code")).startswith("3.2.S") else "drug_product" if _text(section.get("code")).startswith("3.2.P") else "unspecified")}


def _label_data(sections: list[dict]) -> tuple[list[tuple], list[dict]]:
    """Read explicit SmPC fields; study doses and names in prose are excluded.

    Presentation context is reset by each numbered product-name heading, so
    a multi-strength label keeps its individual compositions source scoped.
    """
    identities, composition, presentations = [], [], {}
    for section in sections:
        if section.get("document_family") != "regulatory_label" or section.get("kind") == "toc":
            continue
        number = section.get("source_number")
        rows = [row for row in _rows(section) if row["complete"] and not row["ambiguous"]]
        rows = [row for row in rows if row["text"].strip() and not re.fullmatch(r"\d+", row["text"].strip())]
        body = [row for row in rows if not re.match(r"^\s*\d+(?:\.\d+)*\.?\s+", row["text"])]
        document = section.get("document_id")
        if number == "1":
            presentations[document] = ""
            if body and len(body[0]["text"].strip()) <= 180:
                presentations[document] = body[0]["text"].strip()
                identities.append(("product", _candidate(section, body[0], presentations[document], "drug_product"), section))
        presentation = presentations.get(document, "")
        if not presentation:
            continue
        if number == "3" and body and re.fullmatch(r"(?:film[- ]coated\s+)?(?:tablets?|capsules?|solution|suspension)", body[0]["text"].strip(), re.I):
            identities.append(("dosage_form", _candidate(section, body[0], body[0]["text"].strip(), "drug_product"), section))
        excipient_context = False
        for row_index, row in enumerate(rows):
            text = row["text"].strip()
            if number == "2" and re.match(r"Excipient(?:\(s\)|s)?\s+with known effect", text, re.I):
                excipient_context = True
            if number == "2" and re.match(r"Each tablet contains\b", text, re.I):
                source_rows = [row]
                for following in rows[row_index + 1:row_index + 4]:
                    if text.endswith(".") and text.count("(") == text.count(")"):
                        break
                    if (following["source_ref"].get("page") != row["source_ref"].get("page")
                            or re.match(r"\s*(?:Each tablet|Excipient|For the full|\d+(?:\.\d+)*\.?\s+[A-Za-z])", following["text"], re.I)):
                        break
                    source_rows.append(following)
                    text += " " + following["text"].strip()
                if len(source_rows) > 1:
                    row = {**row, "text": "\n".join(source["text"] for source in source_rows),
                           "source_ref": {**row["source_ref"], "source_lines": [source["source_ref"] for source in source_rows],
                                          "line_join": "same_page_wrapped_label_sentence"}}
            contains = re.fullmatch(r"Each tablet contains\s+(.+?)\.", text, re.I) if number == "2" and text.count("(") == text.count(")") else None
            components = []
            if contains:
                for part in re.split(r"\s+and\s+(?=\d)|,\s*(?=\d)", contains[1]):
                    match = re.fullmatch(r"(?P<amount>\d+(?:\.\d+)?\s*(?:mg|g|[µμu]g|mcg))\s+(?P<component>[A-Za-z][A-Za-z0-9'() /,.-]{1,110}?)\.?", part.strip())
                    if match:
                        components.append((match["component"].strip().rstrip("."), match["amount"], "Excipient" if excipient_context else "Active ingredient"))
            elif number == "6.1" and row in body and re.fullmatch(r"[A-Za-z][A-Za-z0-9'() /,–-]{1,119}", text):
                components.append((text, "", "Excipient"))
            for component, amount, role in components:
                source = _candidate(section, row, component, "drug_product")
                item = {key: deepcopy(value) for key, value in source.items() if key != "value"}
                item.update(component=component, amount=amount, function=role, strength=presentation,
                            section_id=section.get("id", ""), evidence_status="source_stated",
                            record_scope="regulatory_label_composition")
                composition.append(item)
                if role == "Active ingredient":
                    candidate = {**source, "strength": presentation, "identity_context": "regulatory_label_composition"}
                    identities.append(("ingredient", candidate, section))
                    identities.append(("strength", {**candidate, "value": amount, "entity_context": component}, section))
    # Known-effect quantities and the full excipient list are complementary.
    # Retain the quantity-bearing declaration when their literal names agree.
    unique = {}
    for item in composition:
        key = (item["document_id"], item["strength"], item["component"].casefold(), item["function"])
        if key not in unique or item["amount"]:
            unique[key] = item
    return identities[:MAX_IDENTITIES * len(IDENTITY_FIELDS)], list(unique.values())[:MAX_COMPOSITION]


def _assessment_controls(section: dict, documents: dict) -> list[dict]:
    """A public assessment's test list is a mention, never a release limit."""
    if section.get("document_family") != "assessment_report" or _section_entity(section) == "unassigned":
        return []
    rows = _rows(section)
    output = []
    for index, row in enumerate(rows):
        direct = re.search(r"specifications?\s+includes?\s+tests", row["text"], re.I)
        additional = re.search(r"^\s*[A-Za-z][A-Za-z -]{1,70}\s+is tested according to specifications", row["text"], re.I)
        if not row["complete"] or row["ambiguous"] or not (direct or additional):
            continue
        parts = []
        for candidate in rows[index:index + 8]:
            if not candidate["complete"] or candidate["ambiguous"] or candidate["source_ref"].get("page") != row["source_ref"].get("page"):
                break
            if parts and not candidate["text"].strip():
                break
            if parts and additional and re.match(r"\s*(?:Stability\s+data|Batch\s+analysis\s+data|Based\s+on|No\s+significant\s+change)\b", candidate["text"], re.I):
                break
            parts.append(candidate)
            if (direct and re.search(r"\.(?:\s|$)", candidate["text"])) or (additional and re.search(r"additionally tested\s*:.*\.(?:\s|$)", " ".join(p["text"] for p in parts), re.I)):
                break
        statement = " ".join(part["text"].strip() for part in parts)
        match = re.search(r"specifications?\s+includes?\s+tests\s+(?:by validated methods\s+)?for\s+(.+?)(?:\.(?:\s|$)|$)", statement, re.I) if direct else re.search(r"parameters are additionally tested\s*:\s*(.+?)(?:\.(?:\s|$)|$)", statement, re.I)
        if not match:
            continue
        source = {**row, "entity": _section_entity(section), "source_ref": {**row["source_ref"], "source_lines": [p["source_ref"] for p in parts]}}
        analyte_match = re.match(r"\s*([A-Za-z][A-Za-z -]{1,70}?)\s+(?:specifications?|is tested)", statement, re.I)
        analyte = analyte_match[1].strip() if analyte_match and _section_entity(section) == "substance" else ""
        for raw in re.split(r",\s*(?![^()]*\))|\s+and\s+(?![^()]*\))", match[1]):
            raw = re.sub(r"^and\s+", "", raw.strip(), flags=re.I)
            if not raw or len(raw) > 150:
                continue
            method = re.search(r"\(([^()]{1,50})\)\s*$", raw)
            test = raw[:method.start()].strip() if method else raw
            incomplete_method = raw.count("(") != raw.count(")")
            if incomplete_method:
                test, method = raw.split("(", 1)[0].strip(), None
            control = _base_control(section, source, documents, (index, test))
            control.update(test=test, method=method[1] if method else "", excerpt="\n".join(p["text"] for p in parts),
                           analyte=analyte, method_text_incomplete=incomplete_method,
                           record_kind="narrative_test_mention", record_scope="public_assessment_summary", evidence_status="mentioned")
            output.append(control)
    return output


def _short_product_name(value: str) -> str:
    if len(value) <= 240 and value.count("(") == value.count(")") and value.count("（") == value.count("）"):
        return value
    # A bounded name before an explicitly printed long parenthetical remains
    # a literal source substring; do not invent a name or cut a chemical word.
    prefix = re.split(r"\s*[（(]", value, maxsplit=1)[0].strip()
    return prefix if 1 <= len(prefix) <= 100 and len(prefix) < len(value) and not _PURE_XREF.match(prefix) else ""


def _identity_is_table_header(candidate: dict, value_key: str = "value") -> bool:
    """A label inside a multi-column header does not name its next header."""
    cells = _split(_text(candidate.get("excerpt")))
    return bool(cells and len(cells) >= 3 and _norm(_text(candidate.get(value_key))) in _IDENTITY_HEADER_ATOMS
                and sum(_norm(cell) in _IDENTITY_HEADER_ATOMS for cell in cells) >= 3)


def _compositions(report: dict, sections: list[dict], limitations: list[str]) -> list[dict]:
    from ctd_composition_tables import extract_composition_matrices
    from ctd_development_composition import extract_development_compositions
    existing = report.get("composition") if isinstance(report.get("composition"), list) else []
    output = [deepcopy(item) for item in existing[:MAX_COMPOSITION] if isinstance(item, dict) and not _identity_is_table_header(item, "component")]
    seen = {(item.get("document_id"), item.get("location"), item.get("component"), item.get("amount"), item.get("function")) for item in output if isinstance(item, dict)}
    for section in sections:
        if section.get("kind") == "toc" or section.get("evidence_status") in {"heading_only", "cross_reference_only", "toc_only"}:
            continue
        if _STUDY_TITLE.search(_text(section.get("title"))) or _STUDY_BLOCK.search(_text(section.get("text"))):
            continue
        product_scope = _section_entity(section) == "product" or bool(re.match(r"^(?:3\.2|2\.3)\.P\.1(?:\.|$)", _text(section.get("code")), re.I))
        if not product_scope:
            continue
        for row in _rows(section):
            cells = _split(row["text"])
            if not row["complete"] or row["ambiguous"] or not cells or len(cells) != 4:
                continue
            role, component, standard, amount = cells
            if _norm(role) not in _RECIPE_ROLES or not _test_identifier(component) or not _RECIPE_STANDARD.fullmatch(standard) or len(amount) > 120 or not _MASS.search(amount):
                continue
            token = (section.get("document_id"), row["location"], component, amount, role)
            if token in seen:
                continue
            if len(output) >= MAX_COMPOSITION:
                limitations.append("조성표는 500행 범위로 제한했습니다.")
                return output
            seen.add(token)
            output.append({"component": component, "amount": amount, "function": role, "specification_reference": standard,
                           "document_id": section.get("document_id", ""), "document_name": section.get("document_name", ""),
                           "section_code": section.get("code", ""), "section_id": section.get("id", ""), "location": row["location"],
                           "source_ref": _refs(row["source_ref"]), "excerpt": row["text"], "entity_scope_evidence": deepcopy(_quality_scope(section))})
    for item in extract_composition_matrices(sections) + extract_development_compositions(sections):
        token = (item.get("document_id"), item.get("location"), item.get("component"), item.get("amount"), item.get("function"))
        if token not in seen and len(output) < MAX_COMPOSITION:
            seen.add(token)
            output.append(item)
    return output


def _passport_context(field: str, section: dict) -> bool:
    """A study route/dose/form/site is not a product identity declaration."""
    if section.get("kind") == "toc" or section.get("evidence_status") in {"heading_only", "cross_reference_only", "toc_only"}:
        return False
    code = _text(section.get("code")).upper()
    text = _text(section.get("text"))[:MAX_SECTION_CHARS]
    title = _text(section.get("title"))
    if re.match(r"^(?:2\.[4-7]|[45])(?:\.|$)", code):
        return False
    if _STUDY_TITLE.search(title) or _STUDY_BLOCK.search(text) or re.search(r"^\s*Study\s*ID[A-Z0-9_-]+", text, re.I | re.M):
        return False
    if re.match(r"^(?:3\.2|2\.3)\.S(?:\.|$)", code):
        return field == "manufacturer" and bool(re.match(r"^(?:3\.2|2\.3)\.S\.2(?:\.1)?$", code))
    if re.match(r"^(?:3\.2|2\.3)\.P(?:\.|$)", code):
        if re.match(r"^(?:3\.2|2\.3)\.P\.1(?:\.|$)", code):
            return True
        if field == "manufacturer" and re.match(r"^(?:3\.2|2\.3)\.P\.3(?:\.1)?$", code):
            return True
        return code in {"3.2.P", "2.3.P"} and bool(_PRODUCT_NAME_LINE.search(text) or _PRODUCT_INTRO.search(title))
    # An unclassified/admin/quality introduction needs an actual product
    # declaration; a generic Route/Strength label alone has no product scope.
    if not code or code in {"1", "2.3", "3"} or code.startswith("1."):
        return bool(_PRODUCT_NAME_LINE.search(text) or _PRODUCT_INTRO.search(title))
    return False


def _pdf_product_passports(sections: list[dict]) -> list[tuple[str, dict, dict]]:
    """Recover only literal Product/Batch + nearby Strength PDF passports.

    Plain Product is deliberately not a global identity alias. Both labels
    must occur inside the same document, page and supplied table, with a
    literal batch identifier. Clinical/nonclinical or substance contexts are
    excluded before pairing rows. No API, form, route or packaging inference
    is made from a product name or a study dose.
    """
    groups = {}
    for section in sections:
        if section.get("kind") == "toc" or section.get("evidence_status") in {"heading_only", "cross_reference_only", "toc_only"}:
            continue
        code = _text(section.get("code")).upper()
        title = _text(section.get("title"))
        text = _text(section.get("text"))[:MAX_SECTION_CHARS]
        study_text = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*[-–—:]?\s+", "", text, flags=re.M)
        if (re.match(r"^(?:2\.[4-7]|[45])(?:\.|$)", code)
                or re.match(r"^(?:3\.2|2\.3)\.S(?:\.|$)", code)
                or (_STUDY_TITLE.search(title) and (
                    not re.search(r"stability|안정성", title, re.I)
                    or re.search(r"\b(?:nonclinical|preclinical|clinical|toxic\w*|pharmacokinetic\w*)\b|비임상|전임상|독성|약동학|임상시험", title, re.I)))
                or _STUDY_BLOCK.search(study_text)
                or re.search(r"^\s*Study\s*ID[A-Z0-9_-]+", text, re.I | re.M)):
            continue
        document_id = section.get("document_id")
        if not isinstance(document_id, str) or not document_id:
            continue
        for row in _rows(section):
            ref = row["source_ref"]
            if (not row["complete"] or row["ambiguous"] or ref.get("format") != "pdf"
                    or type(ref.get("page")) is not int or ref["page"] < 1
                    or type(ref.get("table")) is not int or ref["table"] < 1
                    or type(ref.get("row")) is not int or ref["row"] < 1
                    or len(row["text"]) > MAX_CELL_CHARS):
                continue
            product = _PDF_PASSPORT_PRODUCT.fullmatch(row["text"])
            strength = _PDF_PASSPORT_STRENGTH.fullmatch(row["text"])
            if product or strength:
                key = (document_id, ref["page"], ref["table"])
                groups.setdefault(key, []).append((section, row, product, strength))
    output = []
    for rows in groups.values():
        products = [(section, row, match) for section, row, match, _ in rows if match]
        if len({(match["product"].strip(), match["batch"]) for _, _, match in products}) != 1:
            continue
        product_section, product_row, match = products[0]
        product, batch = match["product"].strip(), match["batch"]
        if (not _test_identifier(product) or _HYPOTHETICAL.search(product)
                or _PURE_XREF.match(product) or _norm(product) in _IDENTITY_HEADER_ATOMS):
            continue
        nearby = [(section, row, strength["strength"].strip())
                  for section, row, _, strength in rows if strength
                  and abs(row["source_ref"]["row"] - product_row["source_ref"]["row"]) <= 3]
        # A standalone Product field with a batch but no explicit dosage-unit
        # strength is still too weak to opt into this narrower parser.
        if len({value for _, _, value in nearby}) != 1:
            continue
        strength_section, strength_row, strength = nearby[0]
        evidence = [{"text": row["text"], "location": row["location"], "source_ref": _refs(row["source_ref"])}
                    for row in (product_row, strength_row)]
        for field, section, row, value in (("product", product_section, product_row, product),
                                           ("strength", strength_section, strength_row, strength)):
            candidate = _candidate(section, row, value, "drug_product")
            candidate.update(identity_context="pdf_product_batch_passport", entity_context=product,
                             batch=batch, review_status="unconfirmed", passport_evidence=deepcopy(evidence),
                             batch_source_ref=_refs(product_row["source_ref"]))
            _hold_ocr_comparison(candidate, product_row["source_ref"], strength_row["source_ref"])
            output.append((field, candidate, section))
    return output


def _ctd_product_headers(sections: list[dict]) -> list[tuple[str, dict, dict]]:
    """Use an identical ingredient/brand/strength/form header on two pages.

    A complete CTD P header and distinct, source-identified pages are required.
    A page marker immediately preceding a pasted-text header is allowed; two
    repeated prose lines, a filename, or a study dose cannot establish identity.
    CTD code and page remain provenance, never part of the product name.
    """
    groups, previous = {}, None
    for section in sections:
        if section.get("kind") == "toc" or section.get("evidence_status") in {"heading_only", "cross_reference_only", "toc_only"}:
            previous = None
            continue
        code, title = _text(section.get("code")).upper(), _text(section.get("title"))
        text = _text(section.get("text"))[:MAX_SECTION_CHARS]
        study_text = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s*[-–—:]?\s+", "", text, flags=re.M)
        if (re.match(r"^(?:2\.[4-7]|[45]|(?:3\.2|2\.3)\.S)(?:\.|$)", code)
                or _STUDY_TITLE.search(title) or _STUDY_BLOCK.search(study_text)
                or re.search(r"^\s*Study\s*ID[A-Z0-9_-]+", text, re.I | re.M)):
            previous = None
            continue
        document_id = section.get("document_id")
        if not isinstance(document_id, str) or not document_id:
            previous = None
            continue
        for row in _rows(section):
            ref = row["source_ref"]
            match = _CTD_PRODUCT_HEADER.fullmatch(row["text"])
            page, page_evidence = ref.get("page"), None
            if match and (type(page) is not int or page < 1):
                if previous and previous[0] == document_id:
                    marker = _PRINTED_PAGE.search(previous[1]["text"])
                    if marker and previous[1]["complete"] and not previous[1]["ambiguous"] and int(marker["page"]) <= int(marker["total"]):
                        page = int(marker["page"])
                        page_evidence = {k: deepcopy(previous[1][k]) for k in ("text", "location", "source_ref")}
            if (match and row["complete"] and not row["ambiguous"] and type(page) is int and page > 0
                    and not _HYPOTHETICAL.search(match["product"])
                    and len(match["ingredient"].split()) <= 10):
                values = {field: match[field].strip() for field in ("product", "ingredient", "strength", "dosage_form")}
                key = (document_id, *(re.sub(r"\s+", " ", values[field]).casefold() for field in ("product", "ingredient", "strength", "dosage_form")), match["code"].upper())
                groups.setdefault(key, []).append((section, row, values, page, page_evidence, match["code"]))
            previous = (document_id, row)
    output = []
    for occurrences in groups.values():
        if len({occurrence[3] for occurrence in occurrences}) < 2:
            continue
        section, row, values, page, page_evidence, code = occurrences[0]
        evidence = [{"text": other[1]["text"], "location": other[1]["location"],
                     "source_ref": _refs(other[1]["source_ref"]), "page_as_stated": other[3],
                     **({"page_marker_evidence": deepcopy(other[4])} if other[4] else {})}
                    for other in occurrences[:MAX_IDENTITIES]]
        for field, value in values.items():
            candidate = _candidate(section, row, value, "drug_product")
            candidate.update(section_id=section.get("id", ""), identity_context="repeated_ctd_product_header",
                             entity_context=values["product"], source_header_code=code, header_page=page,
                             header_repetition_evidence=deepcopy(evidence))
            _hold_ocr_comparison(candidate, *(item["source_ref"] for item in evidence))
            output.append((field, candidate, section))
    return output


def _candidate_sources(candidate: dict, sections: list[dict]) -> list[dict]:
    """Recover the source section for legacy candidates without section IDs."""
    document_id = candidate.get("document_id")
    if not document_id:
        return []
    matches = []
    for section in sections:
        if section.get("document_id") != document_id:
            continue
        score = 0
        if candidate.get("section_id") and candidate["section_id"] == section.get("id"):
            score += 1000
        excerpt = _text(candidate.get("excerpt"))
        if excerpt and excerpt in _text(section.get("text")):
            score += 100
        sources = [section] + [source for source in section.get("source_units", []) if isinstance(source, dict)]
        if candidate.get("location") and any(source.get("location") == candidate["location"] for source in sources):
            score += 10
        if candidate.get("source_ref") and any(source.get("source_ref") == candidate["source_ref"] for source in sources):
            score += 10
        if candidate.get("section_code") and candidate["section_code"] == section.get("code"):
            score += 5
        if score:
            matches.append((score, section))
    highest = max((score for score, _ in matches), default=0)
    return [section for score, section in matches if score == highest]


def _identity_allowed(field: str, candidate: dict, sections: list[dict], source_section: dict | None = None) -> bool:
    if field not in _PASSPORT_SENSITIVE:
        return True
    contexts = [source_section] if source_section is not None else _candidate_sources(candidate, sections)
    if not contexts:
        contexts = [{"code": candidate.get("section_code", ""), "title": candidate.get("section_title", ""),
                     "text": _text(candidate.get("excerpt")) + "\n" + _text(candidate.get("location"))}]
    if field == "strength" and candidate.get("identity_context") == "active_composition":
        return all((_section_entity(context) == "product" or bool(re.match(r"^(?:3\.2|2\.3)\.P\.1(?:\.|$)", _text(context.get("code")), re.I)))
                   and not _STUDY_TITLE.search(_text(context.get("title"))) and not _STUDY_BLOCK.search(_text(context.get("text"))) for context in contexts)
    return all(_passport_context(field, context) for context in contexts)


def _identities(report: dict, sections: list[dict], composition: list[dict]) -> dict:
    result = {field: [] for field in IDENTITY_FIELDS}
    seen = set()
    def add(field, candidate, source_section=None, *, pdf_passport=False):
        if _identity_is_table_header(candidate):
            return
        value = _text(candidate.get("value"))
        if field == "product":
            short = _short_product_name(value)
            if short != value:
                candidate = {**candidate, "value": short, "source_name_detail": value[:MAX_CELL_CHARS]}
                value = short
        token = (field, value, candidate.get("document_id"), candidate.get("location"))
        if value and len(value) <= 240 and token not in seen and len(result[field]) < MAX_IDENTITIES and (pdf_passport or _identity_allowed(field, candidate, sections, source_section)):
            seen.add(token)
            result[field].append(deepcopy(candidate))
    existing = report.get("identity", {}) if isinstance(report.get("identity"), dict) else {}
    for field in IDENTITY_FIELDS:
        for candidate in existing.get(field, [])[:MAX_IDENTITIES] if isinstance(existing.get(field), list) else []:
            if isinstance(candidate, dict):
                add(field, candidate)
    for section in sections:
        if section.get("kind") == "toc" or section.get("evidence_status") in {"heading_only", "cross_reference_only", "toc_only"}:
            continue
        for row in _rows(section):
            if not row["complete"] or row["ambiguous"]:
                continue
            for field, pattern in _LABEL.items():
                match = pattern.fullmatch(row["text"])
                cells = _split(row["text"])
                value = match[1].strip() if match else cells[1] if cells and len(cells) == 2 and _LABEL_EXACT[field].fullmatch(cells[0].strip()) else ""
                if value and (field != "strength" or ("%" not in value and _MASS.search(value))):
                    add(field, _candidate(section, row, value), section)
            if not _HYPOTHETICAL.search(row["text"]):
                match = _TABLET.fullmatch(row["text"])
                if match and not re.match(r"(?:the|these|those|each|all|oral|film.coated)\s+tablets?\b", match["product"], re.I) and not re.search(r"\band\b|\bplus\b|\bper\b|/", match["ingredient"], re.I):
                    for field in ("product", "ingredient", "strength"):
                        add(field, _candidate(section, row, match[field].strip().rstrip("."), "drug_product"), section)
                    add("dosage_form", _candidate(section, row, re.search(r"tablets?$", match["product"], re.I).group(), "drug_product"), section)
    for field, candidate, section in _pdf_product_passports(sections):
        add(field, candidate, section, pdf_passport=True)
    for field, candidate, section in _ctd_product_headers(sections):
        add(field, candidate, section, pdf_passport=True)
    for field, candidate, section in _label_data(sections)[0]:
        add(field, candidate, section, pdf_passport=True)
    for item in composition:
        if not isinstance(item, dict) or not _ACTIVE_ROLE.fullmatch(_text(item.get("function"))):
            continue
        for field, key in (("ingredient", "component"), ("strength", "amount")):
            candidate = {key: deepcopy(value) for key, value in item.items() if key in {"document_id", "document_name", "location", "source_ref", "excerpt", "section_code", "section_id"}}
            candidate.update({"value": _text(item.get(key)), "entity_scope": "drug_product", "entity_context": _text(item.get("component")), "identity_context": "active_composition"})
            add(field, candidate)
    return result


def extract_quality_insights(report: dict, metrics: list[dict]) -> dict:
    """Return bounded visual data while retaining separate source candidates."""
    if not isinstance(report, dict) or not isinstance(metrics, list):
        raise ValueError("Use a CTD review report and metric records")
    raw_sections = report.get("sections", [])
    if not isinstance(raw_sections, list):
        raise ValueError("CTD sections must be a list")
    sections = [section for section in raw_sections[:MAX_SECTIONS] if isinstance(section, dict)]
    documents = {document.get("id", document.get("file_id")): document for document in report.get("documents", []) if isinstance(document, dict)}
    limitations = []
    if report.get("limited"):
        limitations.append("원문 추출 범위가 일부이므로 관리항목과 식별 정보의 전체성을 확정하지 않았습니다.")
    if len(raw_sections) > MAX_SECTIONS:
        limitations.append("절 수 제한으로 일부 구간을 처리하지 않았습니다.")
    if len(metrics) > MAX_CONTROLS:
        limitations.append(f"입력 수치 결과는 {MAX_CONTROLS}행 범위로 제한했습니다.")
    composition = _compositions(report, sections, limitations)
    composition.extend(_label_data(sections)[1][:max(0, MAX_COMPOSITION - len(composition))])
    output = {"identity": _identities(report, sections, composition), "composition": composition,
              "controls": [], "limitations": limitations}
    if isinstance(report.get("composition"), list) and len(report["composition"]) > MAX_COMPOSITION:
        limitations.append("조성표는 500행 범위로 제한했습니다.")
    if any(len(values) >= MAX_IDENTITIES for values in output["identity"].values()):
        limitations.append("식별 정보 후보가 필드별 표시 상한에 이르렀으므로 추가 표기는 원문에서 확인하세요.")
    for section in sections:
        if section.get("kind") == "toc" or section.get("evidence_status") in {"heading_only", "cross_reference_only", "toc_only"}:
            continue
        if len(_text(section.get("text"))) > MAX_SECTION_CHARS:
            limitations.append("긴 본문 구간의 관리항목을 표시 크기 범위로 제한했습니다.")
        tables = _tables(section, limitations)
        table_keys = {(table["row"]["start"], table["test"]) for table in tables}
        tables.extend(table for table in _wide_pdf_specifications(section, limitations) if (table["row"]["start"], table["test"]) not in table_keys)
        candidates = [(index, metric) for index, metric in enumerate(metrics[:MAX_CONTROLS]) if isinstance(metric, dict) and metric.get("section_id") == section.get("id")
                      and (not metric.get("document_id") or metric.get("document_id") == section.get("document_id"))]
        used = set()
        ordered = [(control["evidence_ref"]["text_start"], control) for control in _specification_labels(section, documents, limitations)]
        for table in tables:
            matches = [(index, metric) for index, metric in candidates if index not in used and _matches(metric, table)]
            if matches:
                for index, metric in matches:
                    used.add(index)
                    if _metric_complete(metric):
                        ordered.append((table["row"]["start"], _from_metric(section, metric, table, documents)))
                    else:
                        limitations.append("불완전한 결과 표 행은 관리항목의 실측값으로 사용하지 않았습니다.")
            else:
                ordered.append((table["row"]["start"], _from_table(section, table, documents)))
        for index, metric in candidates:
            if index in used:
                continue
            if not _metric_complete(metric) or not _test_identifier(_text(metric.get("test"))):
                limitations.append("불완전하거나 자유 서술형인 결과 행은 관리항목으로 만들지 않았습니다.")
                continue
            start = metric.get("evidence_ref", {}).get("text_start") if isinstance(metric.get("evidence_ref"), dict) else None
            ordered.append((start if type(start) is int else MAX_SECTION_CHARS + index, _from_metric(section, metric, None, documents)))
        for _, control in sorted(ordered, key=lambda item: item[0]):
            if len(output["controls"]) >= MAX_CONTROLS:
                limitations.append(f"관리항목은 최대 {MAX_CONTROLS}행까지 표시하며 추가 행은 원문에서 확인해야 합니다.")
                break
            output["controls"].append(control)
        output["controls"].extend(_assessment_controls(section, documents)[:max(0, MAX_CONTROLS - len(output["controls"]))])
        if len(output["controls"]) >= MAX_CONTROLS:
            break
    if not output["controls"]:
        limitations.append("현재 읽은 범위에서 명시적인 관리항목 표 행을 식별하지 못했습니다. 규제상 자료 부재를 확정한 결과가 아닙니다.")
    if any(row.get("source_verification") == "ocr_unverified" for row in output["controls"]):
        limitations.append("OCR로 인식한 기준·결과는 원문 대조 전의 후보값이며 수치 적합 판정을 보류했습니다.")
    output["limitations"] = list(dict.fromkeys(limitations))
    return output
