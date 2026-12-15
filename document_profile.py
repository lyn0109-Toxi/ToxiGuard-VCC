"""Bounded document-family evidence, independent of CTD numeric interpretation.

File names are hints only. An IB, protocol, quality dossier or supporting form
does not become a complete regulatory submission by being recognised here.
The functions perform no I/O and never mutate extraction records.
"""
from __future__ import annotations

from copy import deepcopy
import json
import re
import unicodedata

SCHEMA_VERSION = "document-profile-2026-12-14.1-regulatory-sources"
MAX_UNITS = 8000
MAX_CHARACTERS = 1_000_000
MAX_LINE = 2000
MAX_EVIDENCE = 16
REFERENCES = (
    {"id": "ICH-E6-R3-IB", "title": "ICH E6(R3), Appendix A: Investigator's Brochure",
     "version": "2025; EMA Principles and Annex 1 effective 2025-07-23",
     "url": "https://www.ema.europa.eu/en/documents/scientific-guideline/ich-e6-r3-guideline-good-clinical-practice-gcp-step-5_en.pdf",
     "location": "Appendix A; Appendix B concerns trial protocols separately"},
    {"id": "FDA-21CFR31223", "title": "21 CFR 312.23: IND content and format",
     "url": "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-D/part-312/subpart-B/section-312.23",
     "location": "(a)(5) IB; (a)(6) protocols; (a)(7) CMC; (a)(8) pharmacology/toxicology"},
    {"id": "EMA-IMPD-QUALITY-REV2", "title": "EMA investigational medicinal product quality documentation, Revision 2",
     "version": "2022-01-27",
     "url": "https://www.ema.europa.eu/en/documents/scientific-guideline/guideline-requirements-chemical-and-pharmaceutical-quality-documentation-concerning-investigational-medicinal-products-clinical-trials-revision-2_en.pdf",
     "location": "1.1: clinical trial dossier and marketing authorisation dossier have different scope"},
)

_NUMBER = re.compile(r"^\s*(?P<number>\d{1,2}(?:\s*\.\s*\d{1,2}){0,5})(?:\s*\.\s*|\s+)(?P<title>\S.*)$")
_CTD = re.compile(r"^\s*(?:(?:CTD)\s*[:：-]?\s*)?(?:(?:3\s*\.\s*2|2\s*\.\s*3)\s*\.\s*[SP](?:\s*\.\s*\d{1,2})*|(?:Module|모듈)\s*[1-5])(?=$|[\s:：.)-])\s*[^\n]{0,220}$", re.I)
_IB = re.compile(r"(?:investigator(?:['’]s|s)?\s+brochure|임상\s*시험자\s*(?:자료집|설명서)|연구자\s*자료집)", re.I)
_IB_TITLE = re.compile(r"^(?:[A-Z][A-Z0-9]{1,10}[-_ ]?\d{1,8}\s*[:：-]?\s*)?(?:investigator(?:['’]s|s)?\s+brochure|임상\s*시험자\s*(?:자료집|설명서)|연구자\s*자료집)(?:\s*(?:\((?:IB|[^()]{0,40})\)|(?:for|[:：-])\s*[^.!?]{1,65}|(?:version|edition|ver\.?)\s*[\d.]+))?$", re.I)
_PROTOCOL = re.compile(r"^(?:(?:clinical\s+trial|study)\s+protocol(?:\s*[:：-].{0,90})?|임상\s*시험\s*계획서(?:\s*[:：-].{0,90})?)$", re.I)
_QUALITY = re.compile(r"기준\s*및\s*시험\s*방법|원료\s*약품\s*(?:및\s*그\s*)?분량|(?:원료|완제)(?:의약품)?\s*관리|(?:가속|장기)?\s*안정성에?\s*(?:관한|대한)\s*자료|제조\s*방법|(?:chemistry[,]?\s*manufacturing\s*(?:and|&)\s*controls?|quality\s+(?:documentation|dossier)|manufactur(?:e|ing)|specifications?|stability\s+(?:data|studies|study))", re.I)
_AMENDMENT = re.compile(r"변경\s*대비\s*표|개정\s*대비\s*표|(?:summary|table)\s+of\s+(?:changes|amendments)|amendment\s+(?:history|comparison)|change\s+comparison", re.I)
_AMENDMENT_TITLE = re.compile(r"^(?:(?:IB|investigator(?:['’]s|s)?\s+brochure|임상시험자\s*자료집|[A-Z]{2,10}[- ]?\d+)\s*[:：-]?\s*)?(?:변경\s*대비\s*표|개정\s*대비\s*표|(?:summary|table)\s+of\s+(?:changes|amendments)|amendment\s+(?:history|comparison)|change\s+comparison)(?:\s*\([^()]{0,80}\)|\s*[:：-]\s*[^.!?]{0,80})?$", re.I)
_TEMPLATE = re.compile(r"(?:^|[\s_:：-])(?:template|blank\s+form|양식|승인서)(?:$|[\s_:：-])|(?:IB|자료집)\s*승인서", re.I)
_TOC = re.compile(r"^(?:(?:table\s+of\s+)?contents|목\s*차)$|(?:\.{3,80}|…{2,80}|\t| {2,80})\s*\d{1,5}\s*$", re.I)
_REFERENCE = re.compile(r"^(?:see|refer(?:red)?\s+to|provided\s+in|described\s+in|참조|참고)\b|^(?:본\s*문서는?|this\s+document)\s*(?:is\s+)?(?:not|아니)", re.I)
_NEGATED = re.compile(r"\b(?:not|no)\s+(?:an?\s+)?(?:investigator(?:['’]s|s)?\s+brochure|clinical\s+trial\s+protocol)|(?:자료집|계획서)(?:이|가)?\s*아니", re.I)
_IDENTITY = re.compile(r"(?:product\s*name|drug\s*substance|sponsor(?:['’]s)?\s*name|제품명|품목명|주성분|의뢰자)\s*[:：]", re.I)
_IB_TOPICS = (
    re.compile(r"non[- ]?clinical|toxicolog|독성|비임상|전임상", re.I),
    re.compile(r"pharmacokinetic|pharmacolog|약리|약동|약물\s*동태", re.I),
    re.compile(r"effects?\s+in\s+humans?|clinical\s+experience|임상\s*경험|사람에서의|인체에서의", re.I),
    re.compile(r"physical[,]?\s*chemical|formulation|물리\s*화학|제제|구조\s*결정", re.I),
    re.compile(r"summary\s+of\s+data\s+and\s+guidance|reference\s+safety|연구자를?\s*위한|자료\s*요약.*지침", re.I),
)
_PROTOCOL_TOPICS = (
    re.compile(r"(?:inclusion|exclusion)\s+criteria|선정\s*기준|제외\s*기준", re.I),
    re.compile(r"trial\s+design|study\s+design|임상\s*시험\s*설계|시험\s*설계", re.I),
    re.compile(r"primary\s+(?:end\s*point|objective)|일차\s*(?:평가|목적)|주요\s*평가", re.I),
    re.compile(r"randomi[sz]ation|무작위\s*배정|통계\s*분석", re.I),
)
_CLINICAL_HEADING = re.compile(
    r"^(?:summary|introduction|background|(?:physical[,]?\s*chemical\s*(?:and\s*)?pharmaceutical\s*)?properties(?:\s+and\s+formulation)?|"
    r"physical[,]?\s*chemical.{0,80}|formulation|non[- ]?clinical\s+(?:studies|pharmacology|pharmacokinetics|toxicology)|"
    r"(?:non[- ]?clinical\s+)?(?:pharmacolog\w*|pharmacokinetic\w*|toxicolog\w*)(?:\s+.{0,100})?|"
    r"effects?\s+in\s+humans?(?:\s+.{0,80})?|human\s+(?:pharmacokinetics|experience)|clinical\s+(?:experience|studies|data)|"
    r"summary\s+of\s+data\s+and\s+guidance|reference\s+safety\s+information|risk[- ]benefit\s+assessment|"
    r"(?:trial|study)\s+(?:design|objectives?|population)|development\s+(?:plan|strategy|background|status)|(?:inclusion|exclusion)\s+criteria|safety\s+(?:assessment|monitoring)|"
    r"(?:dose|dosing|treatment)\s+(?:regimen|schedule|plan)|statistical\s+(?:analysis|considerations)|"
    r"요약|서론|개요|구조\s*결정.{0,90}|물리\s*화학적?\s*성질.{0,90}|구조식.{0,80}|분자식|분자량|불순물\s*시험.{0,80}|제제|안정성|"
    r"(?:가속|장기|가혹)\s*안정성\s*(?:시험|자료).{0,80}|약리\s*작용.{0,100}|작용\s*기전.{0,80}|"
    r"(?:in\s+vitro|in\s+vivo)\s*효력\s*시험.{0,90}|안전성\s*약리\s*시험.{0,90}|"
    r"(?:비임상|전임상|독성|약동학|약물\s*동태|임상\s*경험|임상\s*시험)\s*(?:에\s*관한\s*)?(?:자료|시험|요약|설계|결과|계획|정보)?|"
    r"(?:단회|반복)\s*투여\s*독성.{0,90}|유전\s*독성.{0,90}|생식.{0,60}독성.{0,50}|"
    r"(?:사람|인체)에서의.{0,100}|자료\s*요약.{0,80}|연구자를?\s*위한.{0,80}|"
    r"(?:선정|제외)\s*기준|시험\s*설계|투여\s*(?:계획|방법|용량)|유효성\s*평가|안전성\s*평가|통계\s*분석|"
    r"기준\s*및\s*시험\s*방법|시험\s*기준|시험\s*방법|원료|완제(?:의약품)?|합성|제조\s*방법.{0,90}|"
    r"원료\s*약품\s*(?:및\s*그\s*)?분량|주요\s*공정.{0,90}|안정성에?\s*(?:관한|대한)\s*자료)$", re.I)
_KOREAN_CLINICAL_HEADING = re.compile(
    r"^(?:독성학|약품\s*분량|임상\s*시험자를?\s*위한\s*고찰\s*및\s*지침|금기|경고|신중\s*투여|상호\s*작용|"
    r"임상\s*(?:안전성|유효성)\s*결과|임상\s*및\s*약동학\s*결과|비임상\s*결과|"
    r"데이터\s*요약(?:\s*및\s*임상\s*시험자를?\s*위한\s*지침)?|안전성\s*및\s*유효성|안전성\s*자료|"
    r"시판\s*후\s*조사|문헌\s*자료|사람에\s*대한\s*영향|국소\s*내성\s*시험|약동학\s*특성에\s*관한\s*자료|"
    r"약동학적\s*특성|비임상\s*연구|임상\s*시험용\s*의약품|성상|용해도|흡습성|pH|화학명|유전자\s*구조\s*서열\s*정보|"
    r"임부\s*및\s*수유부에\s*대한\s*투여|소아에\s*대한\s*투여|고령자에\s*대한\s*투여|과량\s*투여\s*시의\s*처치|참고\s*문헌|"
    r"물리적,?\s*화학적,?\s*약제학적\s*성질\s*및\s*조성|"
    r"[가-힣A-Za-z0-9 ()/-]{1,60}(?:개발\s*(?:계획|배경(?:\s*및\s*필요성)?|현황)|독성\s*시험|효력\s*평가|PK\s*평가|약효\s*평가)(?:\s*\([^()]{0,40}\))?)$", re.I)
_QUALITY_ENTITY_HEADING = re.compile(
    r"^(?:[^.!?\n\t|]{1,160}\s*\((?:원료(?:의약품)?|완제(?:의약품)?|API|drug\s*substance|drug\s*product)\)|"
    r"(?:\(종\)\s*)?[A-Z][A-Z0-9]{1,12}[-_ ]?\d+[A-Za-z0-9-]*\s*(?:주|정|캡슐)(?:\s*\d+(?:\.\d+)?\s*(?:mg|g|mL|µg|μg|ug))?|"
    r"(?:drug\s*substance|drug\s*product|원료의약품|완제의약품)(?:\s*[:：]\s*[^.!?\n\t|]{1,140})?)$", re.I)
_SMPC_TITLE = re.compile(r"^SUMMARY OF PRODUCT CHARACTERISTICS$", re.I)
_SMPC_HEADING = re.compile(
    r"^(?:NAME OF THE MEDICINAL PRODUCT|QUALITATIVE AND QUANTITATIVE COMPOSITION|PHARMACEUTICAL FORM|"
    r"CLINICAL PARTICULARS|Therapeutic indications|Posology and method of administration|Contraindications|"
    r"Special warnings and precautions for use|Interaction with other medicinal products and other forms of interaction|"
    r"Fertility, pregnancy and lactation|Effects on ability to drive and use machines|Undesirable effects|Overdose|"
    r"PHARMACOLOGICAL PROPERTIES|Pharmacodynamic properties|Pharmacokinetic properties|Preclinical safety data|"
    r"PHARMACEUTICAL PARTICULARS|List of excipients|Incompatibilities|Shelf life|Special precautions for storage|"
    r"Nature and contents of container|Special precautions for disposal and other handling|"
    r"MARKETING AUTHORISATION HOLDER|MARKETING AUTHORISATION NUMBERS?|"
    r"DATE OF FIRST AUTHORISATION/RENEWAL OF THE AUTHORISATION|DATE OF REVISION OF THE TEXT)$", re.I)
_ASSESSMENT_TITLE = re.compile(r"^(?:(?:CHMP|public)\s+)?assessment report(?:\s+as adopted by the CHMP)?$", re.I)
_ASSESSMENT_HEADING = re.compile(
    r"^(?:Quality aspects|Active substance|Finished Medicinal Product|Non[- ]clinical aspects|Clinical aspects|"
    r"Pharmacology|Pharmacokinetics|Toxicology|Clinical efficacy|Clinical safety|Benefit.risk assessment|"
    r"Introduction|Discussion on .{1,140}|Conclusions? on .{1,140}|Recommendation)$", re.I)


def _normal(value: str) -> str:
    return unicodedata.normalize("NFC", value).strip()


def _ref(value) -> dict:
    if not isinstance(value, dict):
        return {}
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
        return json.loads(encoded) if len(encoded) <= 8000 else {"reference_limited": True}
    except (TypeError, ValueError, RecursionError):
        return {"reference_limited": True}


def _rows(result: dict) -> tuple[list[dict], bool]:
    units = result.get("units", [])
    if not isinstance(units, list):
        return [], True
    rows, characters = [], 0
    limited = bool(result.get("truncated")) or result.get("status") not in {None, "ok"} or len(units) > MAX_UNITS
    for index, unit in enumerate(units[:MAX_UNITS]):
        if not isinstance(unit, dict) or not isinstance(unit.get("text"), str):
            limited = True
            continue
        raw = unit["text"]
        room = MAX_CHARACTERS - characters
        text = raw[:max(0, room)]
        characters += len(text)
        if len(text) != len(raw):
            limited = True
        reference = _ref(unit.get("source_ref"))
        for line in text.splitlines():
            clean = _normal(line)
            if not clean:
                continue
            if len(clean) > MAX_LINE:
                limited = True
                continue
            # A clipped source line cannot establish a document family.
            if unit.get("truncated") or unit.get("trailing_line_incomplete") or unit.get("complete") is False:
                continue
            rows.append({"text": clean, "location": str(unit.get("location", ""))[:1000],
                         "source_ref": deepcopy(reference), "unit_index": index})
        if characters >= MAX_CHARACTERS:
            limited |= index < len(units) - 1
            break
    return rows, limited


def source_heading(line: str, profile: dict) -> dict | None:
    """Recognise a clinical/source title without translating its number to CTD.

    Returns ``{code: '', title, source_number, heading_scheme}`` or ``None``.
    TOC rows, table-like text, source references and prose are not promoted.
    Caller must retain the original line and locator as its evidence.
    """
    if not isinstance(line, str) or not isinstance(profile, dict):
        return None
    family = profile.get("family")
    if family not in {"ib", "quality_document", "protocol", "amendment", "template", "regulatory_label", "assessment_report"}:
        return None
    text = _normal(line)
    if not text or len(text) > 240 or _TOC.search(text) or _REFERENCE.search(text) or "|" in text:
        return None
    match = _NUMBER.match(text)
    title = match["title"].strip() if match else text
    regulatory_heading = bool(match and ((family == "regulatory_label" and _SMPC_HEADING.fullmatch(title))
                                         or (family == "assessment_report" and _ASSESSMENT_HEADING.fullmatch(title))))
    if family in {"regulatory_label", "assessment_report"} and not regulatory_heading:
        return None
    # Tabs between a chapter number and title are allowed, not cell rows.
    if "\t" in title or title.endswith((".", ";", "。")):
        return None
    if not (regulatory_heading or _CLINICAL_HEADING.fullmatch(title) or _KOREAN_CLINICAL_HEADING.fullmatch(title)
            or (match and _QUALITY_ENTITY_HEADING.fullmatch(title))):
        return None
    return {"code": "", "title": title, "source_number": re.sub(r"\s+", "", match["number"]) if match else "",
            "heading_scheme": "source_heading"}


def classify_document(name: str, result: dict) -> dict:
    """Return a source-bound family profile; filename hints never confirm it.

    ``ctd_numbering`` is false for confirmed non-CTD families so local chapter
    numbers such as IB 4.2 or 5.1 are not read as ICH module numbers. Unknown
    input retains the legacy numbering path; only a CTD profile enables the
    CTD completeness navigation checklist by default.
    """
    result = result if isinstance(result, dict) else {}
    rows, limited = _rows(result)
    clean_name = _normal(name) if isinstance(name, str) else ""
    hints = [("ib", r"(?:^|[\s_\-\[(])IB(?:$|[\s_\-\]).])|investigator.*brochure|자료집"),
             ("quality_document", r"(?:^|[\s_\-])CTA(?:$|[\s_\-.])|기준.*시험|IMPD"),
             ("protocol", r"protocol|임상.*계획서"), ("ctd", r"CTD|3\.2\.[SP]")]
    filename_hint = next(({"family": family, "basis": "filename_only"} for family, pattern in hints if re.search(pattern, clean_name, re.I)), None)
    candidates = [row for row in rows if not _TOC.search(row["text"]) and not _REFERENCE.search(row["text"])
                  and not _NEGATED.search(row["text"]) and not row["source_ref"].get("table")]
    early = candidates[:160]
    evidence = []

    def retain(kind: str, matches: list[dict], maximum: int = 4):
        for row in matches[:maximum]:
            if len(evidence) >= MAX_EVIDENCE:
                break
            candidate = {"kind": kind, **deepcopy(row)}
            if candidate not in evidence:
                evidence.append(candidate)

    ctd = [row for row in candidates if _CTD.fullmatch(row["text"]) and len(row["text"]) < 240]
    quality = [row for row in candidates if len(row["text"]) < 200 and _QUALITY.search(row["text"])
               and (source_heading(row["text"], {"family": "quality_document"}) or re.search(r"document\s*ID\s*[:：]", row["text"], re.I))]
    ib_titles = [row for row in early if len(row["text"]) < 180 and _IB_TITLE.fullmatch(row["text"])]
    # Word cover titles can be separate paragraphs: INVESTIGATOR'S / BROCHURE.
    for left, right in zip(early, early[1:]):
        joined = left["text"] + " " + right["text"]
        if len(joined) <= 100 and _IB.fullmatch(joined):
            ib_titles.extend([left, right])
    protocol = [row for row in early if _PROTOCOL.fullmatch(row["text"])]
    # Supporting forms often place their own title in the first table cell.
    # Recognise that explicit role without interpreting the table's old/new
    # quoted dossier content as a new full IB or CTD document.
    role_rows = [row for row in rows[:160] if not _REFERENCE.search(row["text"]) and not _NEGATED.search(row["text"])]
    amendment = [row for row in role_rows[:45] if len(row["text"].split("\t", 1)[0]) < 180
                 and _AMENDMENT_TITLE.fullmatch(row["text"].split("\t", 1)[0].strip())]
    templates = [row for row in role_rows[:45] if len(row["text"]) < 180 and _TEMPLATE.search(row["text"])]
    identity = [row for row in early if _IDENTITY.search(row["text"])]
    smpc = [row for row in early if _SMPC_TITLE.fullmatch(row["text"])]
    smpc_headings = [row for row in candidates if (match := _NUMBER.match(row["text"])) and _SMPC_HEADING.fullmatch(match["title"].strip())]
    assessment = [row for row in early if _ASSESSMENT_TITLE.fullmatch(row["text"])]
    assessment_headings = [row for row in candidates if (match := _NUMBER.match(row["text"])) and _ASSESSMENT_HEADING.fullmatch(match["title"].strip())]
    ib_topics = [row for row in candidates if len(row["text"]) < 200 and source_heading(row["text"], {"family": "ib"})
                 and any(pattern.search(row["text"]) for pattern in _IB_TOPICS)]
    protocol_topics = [row for row in candidates if len(row["text"]) < 180
                       and any(pattern.search(row["text"]) for pattern in _PROTOCOL_TOPICS)]
    notes = ["문서 유형 식별은 업로드한 근거 범위에 한정되며 제출자료의 완전성·현행판·규제 적합성을 확정하지 않습니다."]
    if templates and (ib_titles or protocol or any(re.search(r"\bIB\b|자료집|계획서", row["text"], re.I) for row in templates)):
        family = "template"; retain("supporting_form_title", templates)
        notes.append("양식·승인서 역할을 식별했습니다. 이를 전체 IB나 임상시험계획서 본문으로 간주하지 않습니다.")
    elif amendment:
        family = "amendment"; retain("change_comparison_title", amendment)
        notes.append("변경·개정 대비자료입니다. 이전·이후 판본의 본문 및 적용일을 별도로 대조하세요.")
    elif ib_titles:
        family = "ib"; retain("ib_title", ib_titles); retain("ib_topic_heading", ib_topics)
    elif smpc and len(smpc_headings) >= 2:
        family = "regulatory_label"; retain("smpc_title", smpc); retain("smpc_heading", smpc_headings)
        notes.append("제품특성요약·SmPC 문서입니다. CTD 원자료·개별 배치 결과와 구분합니다.")
    elif assessment and len(assessment_headings) >= 2:
        family = "assessment_report"; retain("assessment_title", assessment); retain("assessment_heading", assessment_headings)
        notes.append("규제기관 평가보고서입니다. 제출된 CTD 원자료·배치 결과표를 대신하지 않습니다.")
    elif ctd:
        family = "ctd"; retain("explicit_ctd_anchor", ctd)
    elif protocol and (identity or len(protocol_topics) >= 2):
        family = "protocol"; retain("protocol_title", protocol); retain("protocol_topic", protocol_topics)
    elif len({re.sub(r"\s+", "", _NUMBER.sub(r"\g<title>", row["text"])) for row in quality}) >= 2 and identity:
        family = "quality_document"; retain("quality_source_heading", quality)
        notes.append("품질·제조·기시법 자료를 식별했습니다. CTA라는 파일명만으로 임상시험계획서라고 해석하지 않습니다.")
    else:
        family = "unknown"
        if filename_hint:
            notes.append("파일명에 문서 유형 후보가 있지만 본문 근거로 확정하지 못했습니다.")
    labels = {"ib": ("임상시험자 자료집 · IB", "Investigator's Brochure · IB"),
              "quality_document": ("품질·제조·기시법 자료", "Quality, manufacturing and analytical dossier"),
              "protocol": ("임상시험계획서", "Clinical trial protocol"),
              "amendment": ("변경·개정 대비자료", "Amendment/change comparison"),
              "template": ("양식·승인서", "Template/approval form"),
              "ctd": ("CTD 구조 문서", "CTD-structured document"),
              "regulatory_label": ("제품특성요약 · SmPC", "Summary of product characteristics · SmPC"),
              "assessment_report": ("규제기관 평가보고서", "Regulatory assessment report"),
              "unknown": ("문서 유형 확인 필요", "Document family unconfirmed")}
    profile = {"schema_version": SCHEMA_VERSION, "family": family, "label_ko": labels[family][0], "label_en": labels[family][1],
               "ctd_numbering": family in {"ctd", "unknown"}, "checklist_applicable": family == "ctd",
               "evidence": evidence, "notes": notes, "limited": limited,
               "explicit_ctd_anchors": len(ctd)}
    if filename_hint:
        profile["filename_hint"] = filename_hint
    return profile
