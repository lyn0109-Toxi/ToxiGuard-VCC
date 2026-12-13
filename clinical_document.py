"""Source-bound CTA/IB reading data, without regulatory or clinical decisions.

Document-local sections and facts stay separate, including literature, plans,
amendments and prior versions. A topic hit is a reading aid, not completeness.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import re
import unicodedata

BUILD = "clinical-documents-2026-12-12.1"
MAX_FACTS_PER_DOCUMENT = 1600
MAX_FACTS = 16000
MAX_FIELD_CHARS = 2000
TOPICS = (
    ("overview", "제품·조성", "Product and composition", r"제품|조성|약품분량|화학|물리|제형|성분|개요|서론|서문|introduction|description|composition|formulation|physical|chemical|summary|요약"),
    ("quality", "품질·제조", "Quality and manufacture", r"기준|시험방법|규격|제조|합성|품질|specification|manufactur|quality|synthesis|analytical"),
    ("pharmacology", "약리·작용기전", "Pharmacology and mechanism", r"약리|작용기전|pharmacology|pharmacodynamic|mechanism"),
    ("pk", "약동학·ADME", "Pharmacokinetics and ADME", r"약동|약력학|흡수|분포|대사|배설|pharmacokinetic|absorption|distribution|metabolism|excretion|ADME|\bPK\b|\bPD\b"),
    ("toxicology", "비임상·독성", "Nonclinical and toxicology", r"독성|비임상|전임상|toxicolog|toxicity|nonclinical|non-clinical|preclinical|genotoxic|carcinogenic"),
    ("clinical", "임상 경험", "Human experience", r"임상|사람|human|clinical|efficacy|유효성"),
    ("safety", "안전성·주의사항", "Safety and precautions", r"안전성|이상반응|부작용|금기|경고|주의|상호작용|과량|임부|수유|safety|adverse|precaution|contraindication|warning|interaction|overdose|reference safety|\bRSI\b"),
    ("handling", "보관·안정성", "Storage and stability", r"안정성|보관|취급|유효기간|사용기간|storage|stability|handling|shelf.life"),
    ("development", "개발·시험 계획", "Development and study plans", r"개발.*계획|시험.*계획|임상.*설계|development plan|study design|trial design|protocol|objectives?|평가변수|선정기준|제외기준"),
)
_TOPIC = {key: re.compile(pattern, re.I) for key, _, _, pattern in TOPICS}
_LABELS = {
    "product": ("제품명", "Product", r"product name|제품명|품목명|제제명|의약품명\s*(?:\(\s*Product Name\s*\))?"),
    "product_code": ("제품 코드", "Product code", r"product code|의약품코드\s*(?:\(\s*Product Code\s*\))?"),
    "ingredient": ("주성분", "Active ingredient", r"active (?:ingredient|substance)|주성분|유효성분|성분명"),
    "sponsor": ("의뢰자", "Sponsor", r"sponsor[’']?s? name|sponsor|의뢰자"),
    "version": ("문서 판본", "Version", r"version no\.?|version number|version|판본|버전"),
    "document_id": ("문서 번호", "Document ID", r"document id|문서번호"),
    "chemical": ("화학명", "Chemical name", r"chemical name|화학명"),
    "species": ("시험대상·동물", "Study population / species", r"species|test system|시험동물|동물종|시험대상|대상자"),
    "dose": ("투여량", "Dose", r"dose|dosage|투여량|용량"),
    "route": ("투여경로", "Route", r"route(?: of administration)?|투여경로"),
    "duration": ("시험·투여 기간", "Study / dosing duration", r"duration|treatment period|dosing period|시험기간|투여기간"),
    "study_id": ("시험 번호", "Study ID", r"study (?:id|no\.?|number)|시험번호"),
    "noael": ("NOAEL 기재값", "Stated NOAEL", r"NOAEL|무독성량"),
    "endpoint": ("평가변수", "Endpoint", r"(?:primary |secondary )?endpoints?|평가변수"),
}
_LABEL = {key: re.compile(r"^\s*(?:" + expression + r")\s*[:：=]\s*(.{1,2000})\s*$", re.I)
          for key, (_, _, expression) in _LABELS.items()}
_LABEL_EXACT = {key: re.compile(r"^(?:" + expression + r")$", re.I) for key, (_, _, expression) in _LABELS.items()}
_HEADER = re.compile(r"^(?:항목|구분|시험항목|시험명|시험번호|시험종류|시험동물|동물종|투여량|용량|투여경로|투여기간|기간|결과|시험결과|시험물질|물질명|성분명|배합목적|규격|분량|함량|주성분|첨가제|study(?: id| no\.?)?|test|species|dose|route|duration|result|parameter|ingredient|component|function|amount|specification)(?:\s*\([^\n]{0,60}\))?$", re.I)
_PLAN = re.compile(r"예정|계획|계획하고|실시하고자|수행하고자|평가하고자|향후|will be|will evaluate|planned|proposed|to be (?:conducted|performed)|study design", re.I)
_ABSENT = re.compile(r"미실시|미수행|미완료|자료.{0,10}없|수행하지 않|실시하지 않|not (?:yet )?(?:conducted|performed|available|completed)|no (?:clinical )?data", re.I)
_LITERATURE = re.compile(r"문헌|다른 (?:약|약물|제품)|보고된|보고되었|literature|published|reference\s*\[|\[\d+(?:[-, ]\d+)*\]|[.!?。]?[가-힣a-zA-Z][. ]*\d{1,3}\)\s*$", re.I)
_DATA = re.compile(r"\d\s*(?:mg|µg|μg|ng|mL|%|명|마리|건|일|개월|years?|days?|weeks?|months?)(?![A-Za-z])|\bNOAEL\b|(?:임상\s*[1-4ⅠⅡⅢⅣ]\s*상|[1-4ⅠⅡⅢⅣ]\s*상\s*임상)|phase\s*[1-4IV]+", re.I)
_RESULT = re.compile(r"결과|관찰|나타|확인되|보고되|증가|감소|유의|result|observed|reported|demonstrated|showed|found", re.I)
_MEANINGFUL = re.compile(r"작용|억제|효력|독성|괴사|표적장기|이상반응|부작용|금기|내약|발암|유전독성|기전|안전성|pharmacolog|mechanism|inhibit|necrosis|target organ|adverse|contraindicat|tolerabil|toxicity", re.I)
_TOC = re.compile(r"\.{3,}\s*\d+\s*$|^\s*(?:Table of contents|Contents|목\s*차)\s*$", re.I)


def _normal(text):
    return unicodedata.normalize("NFC", str(text or ""))


def _ocr(value, depth=0):
    if depth > 8:
        return True
    if isinstance(value, dict):
        if value.get("ocr") is True or str(value.get("text_mode", "")).startswith("ocr") or value.get("verification") == "ocr_unverified":
            return True
        return any(_ocr(v, depth + 1) for k, v in value.items() if k != "ocr_words" and isinstance(v, (dict, list)))
    if isinstance(value, list):
        return any(_ocr(v, depth + 1) for v in value[:1000] if isinstance(v, (dict, list)))
    return False


def _topic(title):
    # These overlaps have different meanings in Korean: 안전성 / 안정성.
    if _TOPIC["development"].search(title):
        return "development"
    if _TOPIC["handling"].search(title):
        return "handling"
    if _TOPIC["safety"].search(title):
        return "safety"
    if _TOPIC["toxicology"].search(title):
        return "toxicology"
    # Human PK remains human experience, not animal ADME.
    if re.search(r"사람|인체|환자|human|임상", title, re.I):
        return "clinical"
    for key in ("quality", "pk", "pharmacology", "clinical", "overview"):
        if _TOPIC[key].search(title):
            return key
    return None


def _state(text, heading):
    if _ABSENT.search(text):
        return "not_reported_as_stated"
    if _PLAN.search(text):
        return "planned_as_stated"
    if _LITERATURE.search(heading + "\n" + text):
        return "literature_or_citation"
    if _PLAN.search(heading) and not _RESULT.search(text):
        return "planned_as_stated"
    return "reported_statement" if _RESULT.search(text) else "document_statement"


def build_clinical_documents(report: dict, intelligence: dict | None = None) -> dict:
    """Create per-document reading cards over the *existing* source sections.

    All fields are source statements. No drug receives another drug's result;
    no study, current version, RSI or clinical readiness is inferred.
    Full raw data remain in the document inventory, not only in this selection.
    """
    documents, total = [], 0
    for doc in report.get("documents", [])[:50]:
        profile = doc.get("profile", {})
        if profile.get("family") not in {"ib", "protocol", "amendment", "template", "quality_document"}:
            continue
        sections = [s for s in report.get("sections", []) if s.get("document_id") == doc.get("id")]
        topics = {key: {"key": key, "label_ko": ko, "label_en": en, "section_ids": [], "facts": [], "headings": [],
                        "status": "not_identified_in_import"} for key, ko, en, _ in TOPICS}
        metadata, order, limited, seen = [], [], False, set()
        document_fact_count = 0
        inherited = None
        table_headers = {}
        for section in sections:
            if section.get("kind") == "toc" or section.get("evidence_status") == "toc_only":
                continue
            heading = _normal(section.get("title", ""))
            topic = _topic(heading)
            if inherited and re.fullmatch(r"요약|개요|summary|overview", heading, re.I):
                topic = inherited
            if topic:
                inherited = topic
            topic = topic or inherited or "overview"
            target = topics[topic]
            target["section_ids"].append(section["id"])
            if heading:
                target["headings"].append(heading)
            section_facts = []
            for line in section.get("line_sources", []):
                if not line.get("complete", True) or line.get("trailing_line_incomplete"):
                    continue
                raw = _normal(line.get("text", "")).strip()
                without_number = re.sub(r"^\s*\d+(?:\.\d+)*\.?\s+", "", raw).strip()
                if not raw or len(raw) > 8000 or without_number == heading or _TOC.search(raw):
                    continue
                ref = line.get("source_ref", {})
                origin = {"document_id": doc["id"], "document_name": doc["name"], "section_id": section["id"],
                          "heading": heading, "location": line.get("location", ""), "source_ref": deepcopy(ref),
                          "source_text": raw, "state": _state(raw, heading),
                          "attribution": "source_context_only", "ocr_unverified": _ocr(ref)}
                fields = []
                for key, expression in _LABEL.items():
                    match = expression.fullmatch(raw)
                    if match:
                        fields.append({"key": key, "label_ko": _LABELS[key][0], "label_en": _LABELS[key][1], "value": match[1].strip()})
                cells = [s.strip() for s in re.split(r"\t|\|", raw)]
                if len(cells) == 2 and not fields:
                    for key, expression in _LABEL_EXACT.items():
                        if expression.fullmatch(cells[0]) and 0 < len(cells[1]) <= MAX_FIELD_CHARS:
                            fields.append({"key": key, "label_ko": _LABELS[key][0], "label_en": _LABELS[key][1], "value": cells[1]})
                physical = (ref.get("format"), ref.get("page"), ref.get("table"), ref.get("sheet"))
                if len(cells) > 1 and ref.get("table") is not None:
                    header_count = sum(bool(_HEADER.fullmatch(c)) for c in cells if c)
                    if header_count >= 2:
                        table_headers[physical] = {"cells": cells, "evidence": deepcopy(origin)}
                        continue
                    header_entry = table_headers.get(physical, {})
                    header = header_entry.get("cells")
                    if header and len(header) == len(cells):
                        fields += [{"key": "table_field", "label_ko": label, "label_en": label, "value": value,
                                    "header_evidence": deepcopy(header_entry["evidence"])}
                                   for label, value in zip(header, cells) if label and value and len(value) <= MAX_FIELD_CHARS]
                    elif len(cells) == 2 and _HEADER.fullmatch(cells[0]) and len(cells[1]) <= MAX_FIELD_CHARS:
                        fields.append({"key": "table_field", "label_ko": cells[0], "label_en": cells[0], "value": cells[1]})
                # Keep complete statements, rather than stripping numbers out of
                # 7.5 mg/kg/day, mean±SD, percentages or a product code. Selecting
                # a sentence never changes its negation or assigns its subject.
                if not fields and (ref.get("text_mode") == "ocr_figure" or (ref.get("table") is not None and len(cells) > 1)) and re.search(r"\d", raw) and len(raw) <= MAX_FIELD_CHARS:
                    fields = [{"key": "table_statement", "label_ko": "표·그림 기재값", "label_en": "Source table / figure row", "value": raw}]
                if not fields and len(raw) >= 25 and any(p.search(raw) for p in (_DATA, _PLAN, _MEANINGFUL, _ABSENT, _LITERATURE, _RESULT)):
                    sentences = re.split(r"(?<=[.!?。])\s+(?=[A-Z가-힣])", raw)
                    for sentence in sentences:
                        if 25 <= len(sentence) <= 1200 and any(p.search(sentence) for p in (_DATA, _PLAN, _MEANINGFUL, _ABSENT, _LITERATURE, _RESULT)):
                            fields.append({"key": "source_summary", "label_ko": "핵심 기재내용", "label_en": "Key source statement", "value": sentence})
                for field in fields:
                    token = (section["id"], line.get("location"), field["key"], field["label_ko"], field["value"])
                    if token in seen:
                        continue
                    if total >= MAX_FACTS or document_fact_count >= MAX_FACTS_PER_DOCUMENT:
                        limited = True
                        break
                    seen.add(token)
                    total += 1
                    document_fact_count += 1
                    fact = {**field, **deepcopy(origin), "id": "clinical_" + sha256(repr(token).encode()).hexdigest()[:16]}
                    fact["ocr_unverified"] = fact["ocr_unverified"] or _ocr(field.get("header_evidence", {}))
                    if field["key"] == "source_summary":
                        fact["state"] = _state(field["value"], heading)
                    target["facts"].append(fact)
                    section_facts.append(fact["id"])
                    if field["key"] in {"product", "product_code", "ingredient", "sponsor", "version", "document_id", "chemical"}:
                        metadata.append(deepcopy(fact))
            body = section.get("evidence_status") == "body_located"
            if body or section_facts:
                target["status"] = "body_located"
            elif target["status"] == "not_identified_in_import":
                target["status"] = "heading_only"
            order.append({"section_id": section["id"], "title": heading or section.get("code", ""), "source_number": section.get("source_number", ""),
                          "topic": topic, "status": section.get("evidence_status", "unclassified"), "fact_ids": section_facts,
                          "location": section.get("location", ""), "source_ref": deepcopy(section.get("source_ref", {}))})
        # Composition roles come from the existing explicit quality table parser,
        # not from a chemical name or a drug mentioned in literature.
        composition = (intelligence or {}).get("quality", {}).get("composition", [])
        for row in composition:
            if row.get("document_id") != doc["id"] or not re.fullmatch(r"주성분|유효성분|약효성분|active (?:ingredient|substance)|API", str(row.get("function", "")).strip(), re.I):
                continue
            field = {"key": "ingredient", "label_ko": "주성분", "label_en": "Active ingredient", "value": str(row.get("component", "")),
                     "document_id": doc["id"], "document_name": doc["name"], "location": row.get("location", ""), "source_ref": deepcopy(row.get("source_ref", {})),
                     "state": "document_statement", "source_text": row.get("excerpt", ""), "attribution": "explicit_composition_role", "ocr_unverified": _ocr(row)}
            if row.get("header_evidence"):
                field["header_evidence"] = deepcopy(row["header_evidence"])
            if field["value"] and not any(f["key"] == "ingredient" and f["value"] == field["value"] for f in metadata):
                metadata.append(field)
        for candidate in (intelligence or {}).get("quality", {}).get("identity", {}).get("ingredient", []):
            if candidate.get("document_id") != doc["id"] or not candidate.get("value"):
                continue
            if any(f["key"] == "ingredient" and f["value"] == candidate["value"] for f in metadata):
                continue
            metadata.append({"key": "ingredient", "label_ko": "주성분 기재 후보", "label_en": "Stated ingredient candidate", "value": candidate["value"],
                             "document_id": doc["id"], "document_name": doc["name"], "location": candidate.get("location", ""),
                             "source_ref": deepcopy(candidate.get("source_ref", {})), "state": "document_statement", "source_text": candidate.get("excerpt", ""),
                             "attribution": "explicit_source_identity; product_applicability_unconfirmed", "ocr_unverified": _ocr(candidate)})
        documents.append({"document_id": doc["id"], "document_name": doc["name"], "profile": deepcopy(profile),
                          "metadata": metadata, "topics": list(topics.values()), "sections": order,
                          "fact_count": sum(len(t["facts"]) for t in topics.values()), "limited": bool(limited or doc.get("limited")),
                          "notes": ["주제 분포는 읽은 자료의 범위입니다. 제출 완결성이나 임상 안전성 판정이 아닙니다.",
                                    "개발약·비교약·문헌의 수치와 계획은 원문 구간별로 분리되어 있습니다. 현행 판본·대상 약물의 적용 여부는 별도 확인하세요."]})
    return {"build": BUILD, "documents": documents, "fact_count": total, "review_status": "source_review_only"}


def clinical_memo(bundle: dict, lang="ko") -> str:
    lines = ["VCC · CTA / IB", "Source-linked document statements; applicability unconfirmed."]
    for doc in bundle.get("documents", []):
        lines += ["", doc["document_name"], doc["profile"].get("label_ko" if lang == "ko" else "label_en", "")]
        for topic in doc["topics"]:
            lines.append(f"{topic['label_ko' if lang == 'ko' else 'label_en']}: {topic['status']}")
            for fact in topic["facts"]:
                lines.append(f"- {fact['label_ko' if lang == 'ko' else 'label_en']}: {fact['value']} [{fact['state']}; {fact['heading']}; {fact['location']}]")
    return "\n".join(lines)
