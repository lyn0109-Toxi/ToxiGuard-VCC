"""Bounded, source-grounded CTD navigation over extracted document units.

Located text is not a completeness, applicability or compliance determination.
TOCs, QOS sections and cross-references do not substitute for Module 3 body
evidence. No product identity is inferred from a file name. This module performs
no file/network I/O and never mutates its inputs.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re
from typing import Any
from unicodedata import normalize

from evidence_clauses import denied, statements
from document_profile import classify_document, source_heading, REFERENCES as DOCUMENT_REFERENCES

MAX_DOCUMENTS = 50
MAX_UNITS = 8000
MAX_TOTAL_CHARS = 1_000_000
MAX_UNIT_CHARS = 50_000
MAX_SECTION_CHARS = 30_000
MAX_SECTIONS = 2000
MAX_IDENTITY_VALUES = 80
MAX_SUMMARY_LINES = 4
MAX_SUMMARY_CHARS = 700
MAX_COMPOSITION_ROWS = 500
MAX_GAP_RISKS = 200
SCOPES = ("quality", "substance", "product", "full")
REFERENCES = (
    {"id": "ICH-M4Q-R1", "title": "ICH M4Q(R1) · The CTD — Quality", "version": "2002-09-12",
     "url": "https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf", "location": "Table of contents; Module 3 / 3.2.S and 3.2.P"},
    {"id": "ICH-M4-R4", "title": "ICH M4(R4) · Organisation of the CTD", "version": "2016-06-15",
     "url": "https://database.ich.org/sites/default/files/M4_R4__Guideline.pdf", "location": "Scope; organisation of Modules 1–5"},
)
S_TITLES = (
    ("일반정보", "General information"), ("제조", "Manufacture"), ("특성규명", "Characterisation"),
    ("원료의약품 관리", "Control of drug substance"), ("표준품·표준물질", "Reference standards or materials"),
    ("용기·포장", "Container closure system"), ("안정성", "Stability"),
)
P_TITLES = (
    ("완제 개요·조성", "Description and composition"), ("제제개발", "Pharmaceutical development"),
    ("제조", "Manufacture"), ("첨가제 관리", "Control of excipients"), ("완제의약품 관리", "Control of drug product"),
    ("표준품·표준물질", "Reference standards or materials"), ("용기·포장", "Container closure system"), ("안정성", "Stability"),
)
MODULE_TITLES = (
    ("행정·지역별 자료", "Regional administrative information"), ("CTD 요약", "CTD summaries"),
    ("품질", "Quality"), ("비임상시험 보고서", "Nonclinical study reports"), ("임상시험 보고서", "Clinical study reports"),
)
CONTROL_LEAVES = (
    ("3.2.S.4.1", "규격", "Specification"), ("3.2.S.4.2", "분석절차", "Analytical procedures"),
    ("3.2.S.4.3", "분석법 밸리데이션", "Validation of analytical procedures"), ("3.2.S.4.4", "배치분석", "Batch analyses"),
    ("3.2.S.4.5", "규격 설정 근거", "Justification of specification"),
    ("3.2.P.5.1", "규격", "Specifications"), ("3.2.P.5.2", "분석절차", "Analytical procedures"),
    ("3.2.P.5.3", "분석법 밸리데이션", "Validation of analytical procedures"), ("3.2.P.5.4", "배치분석", "Batch analyses"),
    ("3.2.P.5.5", "불순물 특성", "Characterisation of impurities"), ("3.2.P.5.6", "규격 설정 근거", "Justification of specifications"),
    ("3.2.S.7.1", "안정성 요약·결론", "Stability summary and conclusions"),
    ("3.2.S.7.2", "허가후 안정성 계획·이행 약속", "Post-approval stability protocol and stability commitment"),
    ("3.2.S.7.3", "안정성 자료", "Stability data"),
    ("3.2.P.8.1", "안정성 요약·결론", "Stability summary and conclusion"),
    ("3.2.P.8.2", "허가후 안정성 계획·이행 약속", "Post-approval stability protocol and stability commitment"),
    ("3.2.P.8.3", "안정성 자료", "Stability data"),
)
CHECKLIST = tuple(
    [{"code": str(i), "title_ko": ko, "title_en": en} for i, (ko, en) in enumerate(MODULE_TITLES, 1)]
    + [{"code": f"3.2.S.{i}", "title_ko": ko, "title_en": en} for i, (ko, en) in enumerate(S_TITLES, 1)]
    + [{"code": f"3.2.P.{i}", "title_ko": ko, "title_en": en} for i, (ko, en) in enumerate(P_TITLES, 1)]
    + [{"code": code, "title_ko": ko, "title_en": en} for code, ko, en in CONTROL_LEAVES]
    + [{"code": "2.3", "title_ko": "품질평가자료 요약", "title_en": "Quality overall summary"}]
)
_TITLES = {item["code"]: item["title_en"] for item in CHECKLIST}
_CODE = r"(?:3\s*\.\s*2\s*\.\s*(?:S(?:\s*\.\s*[1-7](?:\s*\.\s*\d{1,2})*)?|P(?:\s*\.\s*[1-8](?:\s*\.\s*\d{1,2})*)?|A(?:\s*\.\s*\d{1,2})*|R(?:\s*\.\s*\d{1,2})*)|2\s*\.\s*3(?:\s*\.\s*[SP](?:\s*\.\s*\d{1,2})*)?|2\s*\.\s*[2-7](?:\s*\.\s*\d{1,2})*|4\s*\.\s*[1-3](?:\s*\.\s*\d{1,2})*|5\s*\.\s*[1-4](?:\s*\.\s*\d{1,2})*|1(?:\s*\.\s*\d{1,2})+)"
_HEADING = re.compile(r"^\s*(?:CTD\s*[:：-]?\s*)?(?P<code>" + _CODE + r")(?=$|[\s:：.)\-–])\s*[.):：-]?\s*(?P<title>.*?)\s*$", re.I)
_MODULE = re.compile(r"^\s*(?:Module|모듈)\s*([1-5])\b\s*[:：.\-–]?\s*(.*?)\s*$", re.I)
_BARE_MODULE = re.compile(r"^\s*([1-5])\s*[.\-:]?\s+(Administrative|Regional|CTD summaries|Quality|Nonclinical|Clinical|행정|지역별|CTD 요약|품질|비임상|임상)(.*)$", re.I)
_TOC_TITLE = re.compile(r"^\s*(?:(?:table\s+of\s+)?contents|목\s*차)\s*$", re.I)
_SOURCE_TITLE = re.compile(r"^(?:합성|기준\s*및\s*시험방법|시험기준|시험방법|원료|완제(?:의약품)?|원료약품\s*(?:및\s*그\s*)?분량|(?:가속|장기)?\s*안정성에\s*(?:관한|대한)\s*자료|(?:단회|반복)\s*투여\s*독성(?:시험)?|독성시험|비임상시험)(?:\s*$|\s*[:：])", re.I)
_NUMBERED_SOURCE_TITLE = re.compile(r"^\s*\d+(?:\.\d+)*\.?\s*(?:[-–—:]\s*|\s+)(?P<title>[A-Za-z][^\n\t]{1,199})$")
_EN_SOURCE_TITLE = re.compile(
    r"^(?:objectives?|reference documentation|safety|study management|subcontractor|study materials|reference items|test items|"
    r"formula|packaging|equipment|storage(?: site| conditions(?:/orientation)?)?|methods? and specifications?|"
    r"specifications? for\b.{1,150}|protocol|stability(?: study| schedule)?|sampling storage|controls at each time point|"
    r"results(?: part\b.{1,40})?|batch\s+\S.{0,150}|comments?|conclusions?|change(?:s)? and deviations?|samples?|archives?)$", re.I)
# Only the bounded suffix of a leader is needed. Unbounded repeated leaders
# followed by non-page text otherwise cause quadratic backtracking.
_TOC_LEADER = re.compile(r"(?:\.{2,80}|…{2,80}|(?:\.\s{0,4}){4,40}|\t{1,40}| {2,80})\s{0,8}(?:\d{1,7}|[ivxlcdm]{1,12})\s{0,8}$", re.I)
_XREF = re.compile(r"(?:\b(?:see|refer(?:red)?\s+to|cross[- ]reference|provided\s+in|described\s+in|as\s+per)\b|참조|참고|에\s*(?:기재|수록|제시|기술|따름))", re.I)
_IDENTITY_LABELS = {
    "product": r"drug product name|product name|제품명|품목명|제제명",
    "ingredient": r"drug substance name|drug substance|active ingredients?|ingredient name|API name|INN|원료의약품명|성분명|주성분|유효성분",
    "strength": r"label claim|strength|content per (?:dosage )?unit|표시량|단위당\s*함량|제제함량|함량",
    "dosage_form": r"pharmaceutical form|dosage form|제형",
    "manufacturer": r"manufacturing site|manufacturer|제조소|제조업체|제조원",
    "route": r"route of administration|administration route|route|투여경로",
}
_IDENTITY = {field: re.compile(r"(?:^|[|;\t])\s*(?:" + labels + r")\s*(?:[:：=]|\t)\s*([^\n\r;|\t]{1,300})", re.I)
             for field, labels in _IDENTITY_LABELS.items()}
_IDENTITY_HEADER_ATOMS = {"시험물질","성분명","원료명","batchno","batchnumber","lotno","purity","순도","함량","단위","규격","성분","ingredient","component","testarticle","testsubstance","amount","function","role"}
_IMPORTANT = re.compile(r"specification|criteri|limit|assay|purity|result|validation|batch|manufactur|process|stability|storage|retest|shelf.life|not (?:submitted|provided|available|performed)|no data|temperature|\bpH\b|column|flow|\d\s*(?:%|mg|mL|°C)|조건|규격|기준|함량|결과|밸리데이션|안정성|제조|불순물|미제출|미기재|제출되지|확인되지|자료.*없|공정|배치", re.I)
_GAP = re.compile(r"\bnot\s+(?:yet\s+)?(?:been\s+)?(?:submitted|provided|available|performed|completed|included)\b|\b(?:pending|to be (?:submitted|provided))\b|\bno\s+[^.!?\n]{0,45}(?:data|evidence|reports?|results?)\b[^.!?\n]{0,45}\b(?:available|provided|submitted)\b|미제출|미제공|미수행|미완료|(?:자료|데이터)\s*(?:가|는)?\s*없|추후\s*제출|제출\s*예정|제출되지\s*않|제공되지\s*않", re.I)


def _digest(*parts: Any) -> str:
    return sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:20]


def _normal(value: str) -> str:
    return " ".join(normalize("NFC", value).split()).casefold()


def _reference(value: Any) -> dict:
    if not isinstance(value, dict):
        return {}
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
        if len(encoded) > 8000:
            if value.get('text_mode') == 'ocr_figure' and isinstance(value.get('ocr_words'), list):
                # Raw geometry remains in the extraction/inventory. A large
                # diagram must still keep its page, figure and verification
                # coordinates in section summaries and linked source evidence.
                compact = {key: item for key, item in value.items() if key != 'ocr_words'}
                compact.update(reference_compacted=True, omitted_reference_fields=['ocr_words'],
                               raw_geometry_location='document_data.items[].units[].source_ref.ocr_words')
                compact_encoded = json.dumps(compact, ensure_ascii=False, allow_nan=False)
                if len(compact_encoded) <= 8000:
                    return json.loads(compact_encoded)
            return {"reference_limited": True}
        return json.loads(encoded)
    except (ValueError, TypeError, RecursionError):
        return {"reference_limited": True}


def _heading(line: str) -> tuple[str, str] | None:
    match = _HEADING.match(line)
    if match:
        code = re.sub(r"\s+", "", match["code"]).upper()
        if re.match(r"[1245]\.", code) and (not match["title"] or re.match(r"(?:mg|mL|g|[µμu]g|ng|IU|%)\b", match["title"], re.I)):
            return None
        if re.match(r"[1245]\.", code) and not re.search(r"[A-Za-z가-힣]", match["title"]):
            # Decimal measurements such as "1.17\t0.750" are not module 1
            # headings, even when OCR puts the cells on a standalone line.
            return None
        return code, match["title"]
    match = _MODULE.match(line)
    if match:
        return match[1], match[2]
    match = _BARE_MODULE.match(line)
    if match:
        expected = {"1": r"administrative|regional|행정|지역별", "2": r"CTD summaries|CTD 요약", "3": r"quality|품질",
                    "4": r"nonclinical|비임상", "5": r"clinical|임상"}
        if re.match(expected[match[1]], match[2], re.I):
            return match[1], match[2] + match[3]
    return None


def _xref_only(text: str) -> bool:
    """A sentence containing a reference may still report substantive results."""
    if not _XREF.search(text):
        return False
    if re.search(r"\d(?:[.,]\d+)?\s*(?:%|mg|[µμu]g|mL|EU/|°C)", text, re.I):
        return False
    return bool(re.match(r"\s*(?:see\b|refer\b|cross[- ]reference\b|참조\s*[:：]|참고\s*[:：])", text, re.I)
                or (_heading(text) and re.search(r"provided\s+in|described\s+in|에\s*(?:기재|수록|제시|기술)|참조", text, re.I))
                or re.fullmatch(r"\s*[^.!?\n]{0,160}(?:참조|참고)\s*[.!]?\s*", text))


def _toc_row(line: str) -> bool:
    return bool(_TOC_LEADER.search(line) or re.fullmatch(r"\s*[A-Za-z가-힣][^:：;.%=\n]{2,130}\s+\d+\s*", line))


def _body_line(line: str) -> bool:
    if not line.strip() or _toc_row(line) or _xref_only(line) or _TOC_TITLE.match(line):
        return False
    if re.match(r"\s*(?:page\s+\d|confidential\s*$|\d+\s*/\s*\d+\s*$)", line, re.I):
        return False
    return bool(re.search(r"[A-Za-z가-힣]", line))


def _noise_line(line: str) -> bool:
    return bool(re.match(r"^\s*(?:page\s+\d|confidential(?:\s*[-·|].*)?$|Table\s+\d+\s*[:.])", line, re.I)) and not re.search(r"\d\s*(?:%|mg|mL|°C)", line, re.I)


def _source_title(line: str) -> bool:
    numbered = _NUMBERED_SOURCE_TITLE.fullmatch(line.strip())
    if numbered and not _TOC_LEADER.search(line) and _EN_SOURCE_TITLE.fullmatch(numbered["title"].strip()):
        return True
    value = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", line).strip()
    return bool(len(value) <= 200 and "\t" not in value and not _TOC_LEADER.search(line)
                and (_SOURCE_TITLE.search(value) or re.fullmatch(r"(?:표|Table)\s*\d+[.:]?\s*.{1,120}(?:시험기준|specifications?)", value, re.I)))


def _quality_scope(text: str, location: str, reference: dict) -> dict | None:
    """Explicit source roles only; never invent a CTD code for legacy headings."""
    value = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s*", "", text).strip()
    substance = bool(re.fullmatch(r"원료(?:의약품)?|drug substance|active substance|API", value, re.I)
                     or re.search(r"(?:원료(?:의약품)?의?\s*(?:시험기준|규격)|\(원료\)|drug substance.{0,35}specifications?)", value, re.I))
    product = bool(re.fullmatch(r"완제(?:의약품)?|완제품|drug product|finished medicinal product", value, re.I)
                   or re.search(r"원료약품\s*(?:및\s*그\s*)?분량|완제(?:의약품)?\s*(?:시험기준|규격)|drug product.{0,35}specifications?", value, re.I)
                   or (len(value) <= 150 and re.search(r"[A-Z]{2,10}[- ]\d{2,10}\s*(?:주|정|캡슐|tablets?|injection)(?:\s|\d|$)", value, re.I)))
    if substance == product:
        return None
    return {"entity": "substance" if substance else "product", "status": "explicit_heading",
            "evidence": {"text": text, "location": location, "source_ref": deepcopy(reference)}}


def _split_unit(text: str, toc_context: bool = False, *, structural_heading: bool = False,
                structured_table: bool = False, profile: dict | None = None) -> tuple[list[dict], bool]:
    lines = text.splitlines(keepends=True)
    pieces = []
    current = None
    offset = 0
    for line in lines:
        plain = line.rstrip("\r\n")
        heading = None if structured_table else _heading(plain)
        local_heading = None if structured_table else source_heading(plain, profile or {})
        if profile and not profile.get("ctd_numbering", True) and heading and not re.match(r"^(?:3\.2|2\.3)\.[SP](?:\.|$)", heading[0]) and not _MODULE.match(plain):
            # IB/CTA local chapter 2.3, 4.2 and 5.1 are not CTD modules.
            heading = None
        source_title = not structured_table and (local_heading or _source_title(plain) or (structural_heading and len(plain) <= 240 and "\t" not in plain))
        # A legacy chapter such as "4.1 Stability" must keep its source title;
        # numeric resemblance alone does not establish an ICH module.
        if local_heading or _source_title(plain):
            heading = None
        toc = bool(_TOC_TITLE.match(plain) or (heading and _TOC_LEADER.search(plain)))
        reference = bool(heading and _xref_only(plain))
        if (not structured_table and _TOC_TITLE.match(plain)) or heading or source_title:
            if current:
                pieces.append(current)
            code, title = heading if heading else ("", local_heading["title"] if local_heading else plain.strip())
            current = {"offset": offset, "text": line, "code": code if not reference else "", "title": title,
                       "kind": "toc" if toc else "unclassified" if reference else "content",
                       "heading_text": plain, "heading_only": bool(heading and not reference),
                       "heading_scheme": "ctd" if heading else "source_heading",
                       "source_number": local_heading.get("source_number", "") if local_heading else ""}
        elif current:
            current["text"] += line
        else:
            current = {"offset": offset, "text": line, "code": "", "title": "", "kind": "unclassified",
                       "heading_text": "", "heading_only": False}
        offset += len(line)
    if current:
        pieces.append(current)
    for piece in pieces:
        if _TOC_TITLE.match(piece.get("heading_text", "")):
            toc_context = True
        elif piece["kind"] == "content" and toc_context:
            body = piece["text"].splitlines()[1:]
            if any(_body_line(line) for line in body):
                toc_context = False
            else:
                piece["kind"] = "toc"
                piece["toc_candidate"] = not body and not _TOC_LEADER.search(piece["heading_text"])
        elif piece["kind"] == "unclassified" and toc_context:
            if any(_body_line(line) for line in piece["text"].splitlines()):
                toc_context = False
            else:
                piece["kind"] = "toc"
    return pieces, toc_context


def _body_lines(section: dict) -> list[dict]:
    rows = []
    skipped_heading = False
    for source in section["source_units"]:
        lines = source["text"].splitlines()
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            if not skipped_heading and section.get("heading_text") and line == section["heading_text"]:
                skipped_heading = True
                continue
            complete = not (source.get("truncated") and index == len(lines) - 1 and not source["text"].endswith(("\n", "\r")))
            rows.append({"text": line, "location": source["location"], "source_ref": deepcopy(source["source_ref"]), "complete": complete})
    return rows


def _finalize(section: dict, document_limited: bool) -> dict:
    rows = _body_lines(section)
    substantive = [row for row in rows if row["complete"] and _body_line(row["text"])]
    if section["kind"] == "content":
        section["evidence_status"] = "body_located" if substantive else "cross_reference_only" if any(_xref_only(row["text"]) for row in rows) else "heading_only"
    else:
        section["evidence_status"] = "toc_only" if section["kind"] == "toc" else "unclassified"
    section["limited"] = bool(document_limited or section.get("limited"))
    evidence = []
    # Exact complete source lines are selected in source order. Long lines are
    # omitted, not clipped into a changed negation, number or acceptance rule.
    eligible = [(index, row) for index, row in enumerate(rows) if row["complete"] and len(row["text"]) <= MAX_SUMMARY_CHARS and not _noise_line(row["text"])]
    priority = [item for item in eligible if _IMPORTANT.search(item[1]["text"]) or _GAP.search(item[1]["text"]) or re.search(r"no significant change|유의.*변화.*없", item[1]["text"], re.I)]
    chosen = priority[:MAX_SUMMARY_LINES]
    chosen_indices = {index for index, _ in chosen}
    chosen += [item for item in eligible if item[0] not in chosen_indices][:MAX_SUMMARY_LINES - len(chosen)]
    if section["kind"] != "toc":
        evidence = [{key: value for key, value in row.items() if key != "complete"} for _, row in sorted(chosen)]
    section["summary"] = [row["text"] for row in evidence]
    section["summary_evidence"] = evidence
    section["summary_selection"] = {"method": "extractive_keyword_priority_then_source_order", "maximum_lines": MAX_SUMMARY_LINES,
                                    "long_lines_omitted": sum(len(row["text"]) > MAX_SUMMARY_CHARS for row in rows),
                                    "incomplete_lines_omitted": sum(not row["complete"] for row in rows),
                                    "limitation": "Selected exact source lines; not a completeness or compliance conclusion"}
    section.pop("heading_text", None)
    section.pop("toc_candidate", None)
    return section


def _sections(doc: dict, units: list[dict], budget: dict) -> list[dict]:
    sections = []
    current = None
    toc_context = False
    quality_scope = None
    quality_level = None
    for unit_index, unit in enumerate(units):
        if budget["units"] >= MAX_UNITS or budget["chars"] >= MAX_TOTAL_CHARS or len(sections) + budget["sections"] >= MAX_SECTIONS:
            doc["limitations"].append("review_bound_reached")
            break
        if not isinstance(unit, dict) or not isinstance(unit.get("text"), str):
            doc["limitations"].append("invalid_extracted_unit")
            continue
        budget["units"] += 1
        raw = unit["text"]
        cap = min(MAX_UNIT_CHARS, MAX_TOTAL_CHARS - budget["chars"])
        text = raw[:cap]
        if len(text) != len(raw):
            doc["limitations"].append("text_bound_reached")
        budget["chars"] += len(text)
        location = str(unit.get("location") or "")[:1000]
        reference = _reference(unit.get("source_ref", {}))
        if reference.get("reference_limited"):
            doc["limitations"].append("source_reference_limited")
        doc["characters"] += len(text)
        doc["units_read"] += 1
        pieces, toc_context = _split_unit(
            text, toc_context,
            structural_heading=type(reference.get("heading_level")) is int and 0 <= reference["heading_level"] <= 8,
            structured_table=type(reference.get("table")) is int and (reference.get("format") == "pdf" or not doc.get("profile", {}).get("ctd_numbering", True)),
            profile=doc.get("profile"))
        for piece_index, piece in enumerate(pieces):
            if not piece["text"].strip():
                continue
            is_heading = bool(piece.get("heading_text"))
            if is_heading and piece["kind"] != "toc":
                level = reference.get("heading_level")
                if type(level) is int and (quality_level is None or level <= quality_level):
                    quality_scope = None
                    quality_level = None
                declared = _quality_scope(piece["heading_text"], location, reference)
                if declared:
                    quality_scope = declared
                    if type(level) is int:
                        quality_level = level
                elif re.search(r"(?:비임상|전임상|독성|임상시험|non[- ]?clinical|preclinical|toxicolog\w*|clinical\s+(?:stud|aspects|safety|efficacy))", piece["heading_text"], re.I):
                    quality_scope = None
                elif piece.get("code", "").startswith(("3.2.S", "2.3.S")):
                    quality_scope = {"entity": "substance", "status": "explicit_heading", "evidence": {"text": piece["heading_text"], "location": location, "source_ref": deepcopy(reference)}}
                elif piece.get("code", "").startswith(("3.2.P", "2.3.P")):
                    quality_scope = {"entity": "product", "status": "explicit_heading", "evidence": {"text": piece["heading_text"], "location": location, "source_ref": deepcopy(reference)}}
            if current and current["kind"] == "toc" and current.get("toc_candidate") and not is_heading and piece["kind"] == "unclassified" and any(_body_line(line) for line in piece["text"].splitlines()):
                current["kind"] = "content"
                current["toc_candidate"] = False
            same_kind = current and piece["kind"] == current["kind"]
            continuation = current and not is_heading and (current["kind"] == "content" or same_kind)
            split_continuation = bool(continuation and current["text"] and len(current["text"]) + 1 + len(piece["text"]) > MAX_SECTION_CHARS)
            previous = current if split_continuation else None
            if split_continuation:
                continuation = False
            if not continuation:
                if current:
                    sections.append(current)
                if len(sections) + budget["sections"] >= MAX_SECTIONS:
                    current = None
                    doc["limitations"].append("section_bound_reached")
                    break
                code = previous["code"] if previous else piece["code"]
                current = {"id": "section_" + _digest(doc["id"], unit_index, piece_index, code, location, piece["text"][:200]),
                           "code": code, "title": previous["title"] if previous else piece["title"] or _TITLES.get(code, ""),
                           "document_id": doc["id"], "document_name": doc["name"], "location": location, "text": "", "summary": [],
                           "source_ref": deepcopy(reference), "kind": previous["kind"] if previous else piece["kind"], "heading_text": piece.get("heading_text", ""),
                           "source_units": [], "line_sources": [], "limited": False, "toc_candidate": piece.get("toc_candidate", False)}
                if piece.get("source_number") or (previous and previous.get("source_number")):
                    current["source_number"] = piece.get("source_number") or previous["source_number"]
                current["document_family"] = doc.get("profile", {}).get("family", "unknown")
                if previous:
                    current["continuation_of"] = previous.get("continuation_of", previous["id"])
                if piece.get("heading_scheme") == "source_heading" or (previous and previous.get("heading_scheme") == "source_heading"):
                    current["heading_scheme"] = "source_heading"
                if quality_scope and current["kind"] != "toc":
                    current["quality_scope"] = deepcopy(quality_scope)
            elif current.get("toc_candidate"):
                current["toc_candidate"] = False
            separator = "\n" if current["text"] and not current["text"].endswith("\n") else ""
            remaining = max(0, MAX_SECTION_CHARS - len(current["text"]) - len(separator))
            fragment = piece["text"][:remaining]
            if len(fragment) != len(piece["text"]):
                current["limited"] = True
                doc["limitations"].append("section_text_bound_reached")
            if not fragment:
                continue
            start = len(current["text"]) + len(separator)
            current["text"] += separator + fragment
            last_input_unit = unit_index == len(units) - 1
            upstream_partial = doc["truncated"] and last_input_unit and piece["offset"] + len(piece["text"]) == len(text)
            clipped = len(fragment) != len(piece["text"]) or ((len(text) != len(raw) or upstream_partial) and piece["offset"] + len(piece["text"]) == len(text))
            trailing_incomplete = clipped and not fragment.endswith(("\n", "\r"))
            source = {"offset": start, "length": len(fragment), "text": fragment, "location": location, "source_ref": deepcopy(reference), "truncated": clipped,
                      "trailing_line_incomplete": trailing_incomplete}
            current["source_units"].append(source)
            line_offset = start
            fragment_lines = fragment.splitlines(keepends=True)
            for line_index, line in enumerate(fragment_lines):
                incomplete = trailing_incomplete and line_index == len(fragment_lines) - 1
                current["line_sources"].append({"offset": line_offset, "length": len(line), "text": line.rstrip("\r\n"),
                                                "location": location, "source_ref": deepcopy(reference), "truncated": incomplete,
                                                "trailing_line_incomplete": incomplete, "complete": not incomplete})
                line_offset += len(line)
    if current:
        sections.append(current)
    doc["limitations"] = list(dict.fromkeys(doc["limitations"]))
    doc["limited"] = bool(doc["limitations"])
    budget["sections"] += len(sections)
    return [_finalize(section, doc["limited"]) for section in sections]


def _composition(sections: list[dict]) -> tuple[list[dict], bool]:
    result = []
    limited = False
    for section in sections:
        if section["kind"] == "toc" or (section["code"] and not re.match(r"(?:3\.2|2\.3)\.P\.1(?:\.|$)", section["code"])):
            continue
        columns = None
        header_source = None
        column_count = None
        header_mode = None
        for line in section["line_sources"]:
            if not line.get("complete", True):
                continue
            mode = "explicit" if re.search(r"\t|\|", line["text"]) else "spaces"
            cells = [value.strip() for value in (re.split(r"\t|\|", line["text"].strip("\t|")) if mode == "explicit" else re.split(r" {2,}", line["text"].strip()))]
            if len(cells) < 3:
                continue
            headers = {}
            for index, value in enumerate(cells):
                token = _normal(value)
                if re.fullmatch(r"ingredients?|components?|성분(?:명)?|원료명|배합성분", token):
                    headers["component"] = index
                elif re.search(r"amount|quantity|strength|분량|함량|배합량", token):
                    headers["amount"] = index
                elif re.fullmatch(r"function|role|purpose|기능|용도|배합목적", token):
                    headers["function"] = index
            if len(headers) == 3:
                columns = headers
                column_count, header_mode = len(cells), mode
                header_source = {"text": line["text"], "location": line["location"], "source_ref": deepcopy(line["source_ref"])}
                continue
            if not columns or max(columns.values()) >= len(cells):
                continue
            if header_mode == "spaces" and (mode != header_mode or len(cells) != column_count):
                continue
            values = {field: cells[index] for field, index in columns.items()}
            if not values["component"]:
                continue
            if len(result) >= MAX_COMPOSITION_ROWS or any(len(value) > 1000 for value in values.values()):
                limited = True
                continue
            result.append({**values, "document_id": section["document_id"], "document_name": section["document_name"],
                           "location": line["location"], "excerpt": line["text"], "source_ref": deepcopy(line["source_ref"]),
                           "section_code": section["code"], "section_id": section["id"], "header_evidence": deepcopy(header_source)})
    return result, limited


def _identity(sections: list[dict], composition: list[dict]) -> tuple[dict, list[dict]]:
    identity = {field: [] for field in _IDENTITY}
    seen = set()
    for section in sections:
        if section["kind"] == "toc":
            continue
        for line in section["line_sources"]:
            if _xref_only(line["text"]) or not line.get("complete", True):
                continue
            for field, pattern in _IDENTITY.items():
                for match in pattern.finditer(line["text"]):
                    value = match[1].strip()
                    cells = re.split(r"\t|\|| {2,}", line["text"])
                    atom = lambda text: re.sub(r"[\s.:_-]+", "", text).casefold()
                    if atom(value) in _IDENTITY_HEADER_ATOMS and sum(atom(cell) in _IDENTITY_HEADER_ATOMS for cell in cells) >= 3:
                        continue
                    if field == "strength" and ("%" in value or not re.search(r"\d\s*(?:[µμu]g|mcg|ng|mg|g|mL|IU|units?)\b", value, re.I)):
                        continue
                    if not value or len(value) > 240 or len(identity[field]) >= MAX_IDENTITY_VALUES:
                        continue
                    token = (field, value, section["document_id"], line["location"])
                    if token in seen:
                        continue
                    seen.add(token)
                    code = section["code"]
                    entity_scope = "drug_substance" if re.match(r"(?:3\.2|2\.3)\.S(?:\.|$)", code) else "drug_product" if re.match(r"(?:3\.2|2\.3)\.P(?:\.|$)", code) else "unspecified"
                    identity[field].append({"value": value, "document_id": section["document_id"], "document_name": section["document_name"],
                                            "location": line["location"], "excerpt": line["text"][:1000], "source_ref": deepcopy(line["source_ref"]),
                                            "section_code": code, "entity_scope": entity_scope})
    for row in composition:
        role = row["function"]
        active = not re.search(r"\binactive\b|\bexcipient\b|첨가제", role, re.I) and re.search(r"\bactive\s+(?:ingredient|substance)\b|\bAPI\b|주성분|유효성분|약효성분", role, re.I)
        if not active:
            continue
        for field, value in (("ingredient", row["component"]), ("strength", row["amount"])):
            if len(identity[field]) >= MAX_IDENTITY_VALUES:
                continue
            if field == "strength" and not re.search(r"\d\s*(?:mg|[µμu]g|mcg|ng|g|mL|IU|units?)\b", value, re.I):
                continue
            token = (field, value, row["document_id"], row["location"])
            if token not in seen:
                seen.add(token)
                identity[field].append({"value": value, **{key: deepcopy(row[key]) for key in ("document_id", "document_name", "location", "excerpt", "source_ref", "section_code")},
                                        "entity_scope": "drug_product", "entity_context": row["component"] if field == "strength" else ""})
    conflicts = []
    for field, candidates in identity.items():
        def scope_key(item):
            return item["entity_scope"] + ("|" + _normal(item.get("entity_context", "")) if field == "strength" else "") if field in {"manufacturer", "ingredient", "strength"} else "reported_identity"
        scopes = list(dict.fromkeys(scope_key(item) for item in candidates))
        for entity_scope in scopes:
            scoped = [item for item in candidates if scope_key(item) == entity_scope]
            values = list(dict.fromkeys(item["value"] for item in scoped))
            # Multiple sites/components stated in one document are not by
            # themselves competing assertions. Across documents, preserve the
            # reported sets as an unresolved textual discrepancy only.
            per_document = {doc: {_normal(item["value"]) for item in scoped if item["document_id"] == doc} for doc in {item["document_id"] for item in scoped}}
            differing_sets = len({tuple(sorted(value)) for value in per_document.values()}) > 1
            if len({_normal(value) for value in values}) > 1 and (field not in {"manufacturer", "ingredient"} or differing_sets):
                related = [section["id"] for section in sections if any(item["document_id"] == section["document_id"] and any(row["location"] == item["location"] for row in section["source_units"]) for item in scoped)]
                conflicts.append({"id": "identity_" + _digest(field, entity_scope, values), "field": field, "entity_scope": entity_scope,
                                  "values": values, "evidence": deepcopy(scoped), "status": "unresolved", "section_ids": related})
    return identity, conflicts


def _gap_risks(sections: list[dict], scope: str) -> list[dict]:
    risks = []
    for section in sections:
        code = section["code"]
        relevant = scope == "full" or not code or (scope == "quality" and (code == "3" or code.startswith(("3.2.S", "3.2.P", "2.3")))) or (scope == "substance" and code.startswith("3.2.S")) or (scope == "product" and code.startswith("3.2.P"))
        if not relevant or section["kind"] == "toc":
            continue
        for line in section["line_sources"]:
            if not line.get("complete", True) or not _GAP.search(line["text"]):
                continue
            for offset, statement in statements(line["text"]):
                if not _GAP.search(statement) or denied(statement):
                    continue
                if len(risks) >= MAX_GAP_RISKS:
                    return risks
                risks.append({"id": "reported_gap_" + _digest(section["id"], line["offset"] + offset, statement),
                              "severity": "priority", "title": (code + " · " if code else "") + "문서상 미제출·후속 제출 언급",
                              "reason": statement, "excerpt": statement, "location": line["location"],
                              "source_ref": deepcopy(line["source_ref"]), "document_id": section["document_id"],
                              "document_name": section["document_name"],
                              "action": "이 문장의 적용 범위·미확보 자료·후속 제출 계획을 원문과 대조하고 일정 및 검토 영향을 확인하세요. 규제상 누락 여부는 별도 판단하세요.",
                              "section_ids": [section["id"]]})
    return risks


def _in_scope(code: str, scope: str) -> bool:
    return scope == "full" or (scope == "quality" and code == "2.3") or (scope in {"quality", "substance"} and code.startswith("3.2.S.")) or (scope in {"quality", "product"} and code.startswith("3.2.P."))


def _belongs(code: str, target: str) -> bool:
    return bool(code) and (code == target or code.startswith(target + "."))


def build_ctd_review(documents: list[dict], scope: str = "quality") -> dict:
    """Build a bounded CTD evidence index from ``extract_document`` results.

    ``section.source_ref`` identifies the heading/navigation anchor. Consumers
    extracting a number must use ``source_units`` or ``line_sources`` to retain
    its actual paragraph, row or page. Summary evidence carries that same source.
    No missing-section or source-text discrepancy is a regulatory conclusion.
    """
    if scope not in SCOPES or not isinstance(documents, list) or any(not isinstance(item, dict) for item in documents):
        raise ValueError("Use document records and a supported CTD review scope")
    output = {"scope": scope, "documents": [], "identity": {}, "composition": [], "conflicts": [], "sections": [], "checklist": [], "risks": [],
              "limited": len(documents) > MAX_DOCUMENTS, "references": deepcopy(list(REFERENCES) + list(DOCUMENT_REFERENCES)),
              "review_status": "source_review_only; applicability_and_regulatory_completeness_not_determined"}
    ids = set()
    budget = {"units": 0, "chars": 0, "sections": 0}
    for index, item in enumerate(documents[:MAX_DOCUMENTS]):
        name = str(item.get("name") or f"Document {index + 1}")[:500]
        document_id = str(item.get("file_id") or "document_" + _digest(index, name))[:200]
        if document_id in ids:
            raise ValueError("Document IDs must be unique")
        ids.add(document_id)
        result = item.get("result") if isinstance(item.get("result"), dict) else {}
        status = str(result.get("status", "error"))[:100]
        units = result.get("units", [])
        doc = {"id": document_id, "file_id": document_id, "name": name, "status": status, "truncated": bool(result.get("truncated")),
               "units_read": 0, "characters": 0, "limitations": [], "limited": False}
        doc["profile"] = classify_document(name, result)
        doc["pdf_pages"] = result.get("pdf_pages") if type(result.get("pdf_pages")) is int and result["pdf_pages"] >= 0 else None
        doc["textless_pages"] = [page for page in result.get("textless_pages", []) if type(page) is int and page > 0][:1000] if isinstance(result.get("textless_pages", []), list) else []
        doc["ocr_pages"] = [page for page in result.get("ocr_pages", []) if type(page) is int and page > 0][:1000] if isinstance(result.get("ocr_pages", []), list) else []
        for key in ('figure_ocr_pages','figure_ocr_regions','figure_ocr_failed_regions','figure_ocr_unavailable_regions','figure_ocr_pending_regions'):
            doc[key]=deepcopy(result.get(key,[])) if isinstance(result.get(key,[]),list) else []
        if any(doc[key] for key in ('figure_ocr_failed_regions','figure_ocr_unavailable_regions','figure_ocr_pending_regions')):
            doc['limitations'].append('embedded_figure_text_incomplete')
        # Native text absence is not a failed page after successful OCR, nor is
        # a genuinely blank page missing evidence. Retain legacy metadata support.
        unreadable = result.get("unreadable_pages", doc["textless_pages"])
        doc["unreadable_pages"] = [page for page in unreadable if type(page) is int and page > 0][:1000] if isinstance(unreadable, list) else []
        if doc["unreadable_pages"]:
            doc["limitations"].append("textless_pdf_pages")
        if status != "ok":
            doc["limitations"].append("extraction_" + status)
        if doc["truncated"]:
            doc["limitations"].append("extraction_truncated")
        if not isinstance(units, list):
            units = []
            doc["limitations"].append("invalid_extracted_units")
        if not units:
            doc["limitations"].append("no_extracted_text")
        output["sections"].extend(_sections(doc, units, budget))
        output["documents"].append(doc)
        output["limited"] |= doc["limited"]
    output["composition"], composition_limited = _composition(output["sections"])
    output["limited"] |= composition_limited
    output["identity"], output["conflicts"] = _identity(output["sections"], output["composition"])
    output["risks"].extend(_gap_risks(output["sections"], scope))
    # Only CTD/unknown input participates in legacy CTD coverage navigation.
    # Confirmed IB/quality dossiers/forms get their own topic inventory.
    ctd_documents = {doc["id"] for doc in output["documents"] if doc["profile"]["ctd_numbering"] or doc["profile"].get("explicit_ctd_anchors")}
    output["ctd_checklist_applicable"] = bool(ctd_documents) or not output["documents"]
    for item in CHECKLIST:
        related = [section for section in output["sections"] if section["document_id"] in ctd_documents and _belongs(section["code"], item["code"])]
        body = [section for section in related if section["kind"] == "content" and section["evidence_status"] == "body_located"]
        headers = [section for section in related if section["kind"] == "content"]
        status = "out_of_scope" if not output["ctd_checklist_applicable"] or not _in_scope(item["code"], scope) else "located" if any(not section["limited"] for section in body) else "partial" if body or headers else "not_identified"
        row = {**item, "status": status, "section_ids": [section["id"] for section in related]}
        row["evidence_status"] = "body_located" if body else "heading_or_reference_only" if headers else "toc_only" if related else "not_identified"
        output["checklist"].append(row)
        if status in {"not_identified", "partial"}:
            output["risks"].append({"id": "coverage_" + item["code"], "severity": "review", "title": f"{item['code']} 원문 확인 필요",
                                    "reason": "현재 추출 범위에서 본문을 식별하지 못했거나 일부 근거만 확인했습니다. 규제상 자료 누락을 확정한 결과가 아닙니다.",
                                    "action": "원문·적용 범위·목차 및 참조 대상 자료를 확인하고 필요하면 재추출하거나 관련 자료를 요청하세요.", "section_ids": row["section_ids"]})
    for doc in output["documents"]:
        if doc["limited"]:
            output["risks"].append({"id": "extraction_" + _digest(doc["id"]), "severity": "priority", "title": "문서 추출 범위 확인 필요",
                                    "reason": f"{doc['name']}: {', '.join(doc['limitations'])}", "action": "읽을 수 있는 원본·OCR 텍스트 또는 추출 범위를 확인하세요. 추출 실패를 자료 부재로 간주하지 마세요.",
                                    "section_ids": [section["id"] for section in output["sections"] if section["document_id"] == doc["id"]]})
    for conflict in output["conflicts"]:
        output["risks"].append({"id": conflict["id"], "severity": "priority", "title": "문서 간 명시 식별 정보 대조 필요",
                                "reason": f"{conflict['field']}: 서로 다른 원문 표기가 있습니다. 동일성 또는 어느 문서가 현행인지 확정하지 않았습니다.",
                                "action": "각 원문의 제품·성분·함량·제형·제조소·적용 판본을 대조하고 차이의 적용 범위를 확인하세요.", "section_ids": conflict["section_ids"]})
    if len(documents) > MAX_DOCUMENTS:
        output["risks"].append({"id": "document_count_limit", "severity": "priority", "title": "검토 문서 수 제한", "reason": "입력 문서 일부가 검토 범위를 초과했습니다.",
                                "action": "문서를 나누어 검토하고 미처리 원본을 확인하세요.", "section_ids": []})
    if composition_limited:
        output["risks"].append({"id": "composition_limit", "severity": "priority", "title": "조성표 식별 범위 확인", "reason": "일부 조성표 행이 검토 크기 제한을 초과했습니다.", "action": "원문 표와 미처리 행을 확인하세요.", "section_ids": []})
    output["risks"].sort(key=lambda risk: (0 if risk["id"].startswith("reported_gap_") else 1 if risk["severity"] == "priority" else 2))
    return output
