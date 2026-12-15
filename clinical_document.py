"""Source-bound CTA/IB reading data, without regulatory or clinical decisions.

Document-local sections and facts stay separate, including literature, plans,
amendments and prior versions. A topic hit is a reading aid, not completeness.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import re
import unicodedata

BUILD = "clinical-documents-2026-12-14.2-study-plan"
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
_TOC_SECTION = re.compile(r"목\s*차|(?:table of contents|list of (?:tables|figures)|(?:tables?|figures?)\s+(?:list|contents))", re.I)

# This is a reading schema, not a required CTA submission checklist. In
# particular, an imported protocol describes intended conduct, not completed
# clinical observations. Every value below retains its source and context.
PLAN_FIELDS = (
    ("study_title", "시험 제목", "Study title", r"study title|trial title|protocol title|시험\s*(?:제목|명칭)|임상시험\s*(?:제목|명칭)"),
    ("study_id", "시험 번호", "Study ID", r"protocol\s*(?:id|no\.?|number)|study\s*(?:id|no\.?|number)|시험\s*번호|계획서\s*번호|임상시험\s*번호"),
    ("phase", "임상 단계", "Study phase", r"study phase|trial phase|phase|임상\s*(?:시험\s*)?단계|시험\s*단계|임상시험의\s*단계"),
    ("indication", "대상 질환", "Indication", r"indication|target disease|disease|적응증|대상\s*질환|대상\s*질병"),
    ("objective", "시험 목적", "Objectives", r"(?:primary |secondary )?objectives?|purpose|시험\s*목적|임상시험(?:의)?\s*목적|일차\s*목적|이차\s*목적"),
    ("design", "시험 설계", "Study design", r"(?:study|trial) design|design|시험\s*설계|임상시험(?:의)?\s*(?:설계|방법)|연구\s*설계"),
    ("population", "시험 대상", "Population", r"study population|target population|population|study subjects|시험\s*대상자|시험\s*대상|연구\s*대상|대상자"),
    ("sample_size", "대상자 수", "Sample size", r"(?:planned |total |target )?(?:sample size|number of (?:subjects|patients|participants))|대상자\s*수|시험\s*대상자\s*수|목표\s*(?:대상자\s*수|예수)|예상\s*(?:대상자\s*수|시험대상자\s*수)|피험자\s*수"),
    ("arms", "시험군·대조군", "Treatment arms", r"(?:treatment|study|trial) (?:arms?|groups?)|arms?|cohorts?|시험군(?:\s*및\s*대조군)?|투여군|시험\s*군|대조군|코호트|군\s*구성"),
    ("dose", "투여량", "Dose", r"doses?|dosage|dose levels?|투여량|투여\s*용량|용량"),
    ("route", "투여경로", "Route", r"route(?: of administration)?|투여\s*경로"),
    ("schedule", "투여 일정", "Dosing schedule", r"dosing (?:schedule|regimen|frequency)|treatment regimen|regimen|frequency|투여\s*(?:일정|계획|방법|간격|횟수)|용법(?:\s*및\s*용량)?"),
    ("duration", "시험·투여 기간", "Duration", r"(?:study|trial|treatment|dosing|follow.up) duration|duration|treatment period|dosing period|시험\s*기간|투여\s*기간|추적\s*(?:관찰\s*)?기간|임상시험(?:의)?\s*기간"),
    ("primary_endpoint", "일차 평가변수", "Primary endpoints", r"primary (?:endpoints?|outcomes?|efficacy (?:endpoints?|variables?))|일차\s*(?:평가변수|평가\s*변수|평가항목|유효성\s*평가변수|유효성\s*평가)|1차\s*평가\s*(?:변수|항목)"),
    ("secondary_endpoint", "이차 평가변수", "Secondary endpoints", r"secondary (?:endpoints?|outcomes?|efficacy (?:endpoints?|variables?))|이차\s*(?:평가변수|평가\s*변수|평가항목|유효성\s*평가변수|유효성\s*평가)|2차\s*평가\s*(?:변수|항목)"),
    ("inclusion", "선정 기준", "Inclusion criteria", r"inclusion criteria|eligibility criteria|선정\s*기준|포함\s*기준|선택\s*기준"),
    ("exclusion", "제외 기준", "Exclusion criteria", r"exclusion criteria|제외\s*기준"),
    ("safety_monitoring", "안전성 평가·모니터링", "Safety monitoring", r"safety (?:monitoring|assessments?|endpoints?|variables?)|adverse event monitoring|안전성\s*(?:평가|평가변수|평가항목|모니터링)|안전성\s*평가\s*(?:변수|항목)|이상반응\s*(?:관찰|모니터링)"),
    ("stopping_rules", "중단·탈락 기준", "Stopping and withdrawal rules", r"stopping (?:rules?|criteria)|discontinuation criteria|withdrawal criteria|중단\s*기준|중지\s*기준|탈락\s*기준|중도\s*(?:탈락|중지|중단)\s*(?:기준|및\s*탈락기준)"),
    ("statistics", "통계·분석 계획", "Statistical analysis", r"statistical (?:analysis(?: plan)?|methods?|considerations)|analysis populations?|통계\s*(?:분석(?:\s*방법)?|방법|분석계획)|통계학적\s*(?:분석|분석방법|고려)|분석\s*(?:대상군|집단)"),
    ("visits", "방문·평가 일정", "Visits and assessments", r"schedule of (?:events|assessments|visits)|visit schedule|study schedule|방문\s*일정|평가\s*일정|시험\s*일정|방문별\s*검사"),
    ("consent", "동의·윤리", "Consent and ethics", r"informed consent|ethical considerations|ethics|시험대상자\s*동의|피험자\s*동의|동의서|윤리적\s*고려"),
)
_PLAN_LABEL = {key: re.compile(r"^(?:"+pattern+r")(?:\s*\([^\n]{0,80}\))?$", re.I)
               for key, _, _, pattern in PLAN_FIELDS}
_PLAN_BACKGROUND = re.compile(r"background|literature|previous studies|prior studies|clinical experience|study results|trial results|임상\s*경험|선행\s*(?:시험|연구)|문헌|시험\s*결과|임상시험\s*결과", re.I)
_PLAN_RESULTS = re.compile(r"^\s*(?:results?|clinical results?|study results?|trial results?|결과|임상시험\s*결과)\s*$", re.I)
MAX_PLAN_FACTS = 400


def _plan_field(label):
    value = re.sub(r"^\s*(?:#{1,6}\s*|\d+(?:\.\d+)*[.)]?\s+)", "", _normal(label)).strip(" :：\t")
    return next((key for key, expression in _PLAN_LABEL.items() if expression.fullmatch(value)), None)


def _plan_lines(section):
    """Use complete imported lines only; a clipped line supplies no field."""
    for line in section.get("line_sources", []):
        if line.get("complete") is False or line.get("trailing_line_incomplete"):
            continue
        text = _normal(line.get("text")).strip()
        if text and not _TOC.search(text) and len(text) <= 8000:
            yield line, text


def _build_study_plan(doc, sections):
    family = doc.get("profile", {}).get("family")
    by_key = {key: {"key": key, "label_ko": ko, "label_en": en, "facts": [], "status": "not_identified_in_import"}
              for key, ko, en, _ in PLAN_FIELDS}
    seen, limited, count = set(), False, 0
    def put(key, value, section, line, context=None, mode="explicit_plan_label", source_label=""):
        nonlocal count, limited
        value = value.strip()
        declared_unit = ""
        unit_match = re.search(r"\(([^()]*)\)\s*$", source_label)
        if unit_match and key in {"dose", "duration"}:
            candidate = unit_match[1].strip()
            if re.fullmatch(r"(?:[µμu]?g|mg|ng|g)(?:\s*/\s*kg)?(?:\s*/\s*(?:day|d))?|days?|weeks?|months?|일|주|개월", candidate, re.I):
                declared_unit = candidate
                if re.fullmatch(r"[<>≤≥]?\s*\d+(?:\.\d+)?(?:\s*(?:,|/|–|-)\s*\d+(?:\.\d+)?)*", value):
                    value += " "+declared_unit
        if not value or len(value) > MAX_FIELD_CHARS or _TOC.search(value):
            if len(value) > MAX_FIELD_CHARS: limited = True
            return
        token = (section.get("id"), line.get("location"), key, value)
        if token in seen: return
        if count >= MAX_PLAN_FACTS:
            limited = True
            return
        seen.add(token); count += 1
        state = "not_reported_as_stated" if _ABSENT.search(value) else "literature_or_citation" if _LITERATURE.search(value) else "planned_as_stated"
        ref = deepcopy(line.get("source_ref", section.get("source_ref", {})))
        fact = {"id": "plan_"+sha256(repr(token).encode()).hexdigest()[:16], "key": key,
                "label_ko": by_key[key]["label_ko"], "label_en": by_key[key]["label_en"],
                "value": value, "summary_ko": value, "summary_en": value,
                "state": state, "document_id": doc.get("id"), "document_name": doc.get("name"),
                "section_id": section.get("id"), "heading": section.get("title", ""),
                "location": line.get("location", section.get("location", "")), "source_ref": ref,
                "source_text": _normal(line.get("text")), "attribution": mode,
                "ocr_unverified": _ocr(ref), "context_refs": [deepcopy(context)] if context else [],
                "source_label": source_label, "declared_unit": declared_unit}
        if context: fact["ocr_unverified"] |= _ocr(context)
        by_key[key]["facts"].append(fact)
        by_key[key]["status"] = "source_statements"
    for section in sections:
        if section.get("kind") == "toc" or _TOC_SECTION.search(_normal(section.get("title"))) or section.get("evidence_status") in {"toc_only", "cross_reference_only"}:
            continue
        heading = _normal(section.get("title"))
        if _PLAN_BACKGROUND.search(heading) or _PLAN_RESULTS.fullmatch(heading):
            continue
        heading_key = _plan_field(heading)
        # IB chapters about completed human studies are not protocol plans.
        eligible = family in {"protocol", "template"} or (family in {"ib", "amendment"} and bool(_TOPIC["development"].search(heading)))
        if not eligible: continue
        lines = list(_plan_lines(section))
        active_key, active_context, table_header, table_scope = heading_key, None, None, None
        if heading_key:
            active_context = {"text": heading, "location": section.get("location", ""), "source_ref": deepcopy(section.get("source_ref", {}))}
        for line, raw in lines:
            without_number = re.sub(r"^\s*\d+(?:\.\d+)*[.)]?\s+", "", raw).strip()
            if without_number == heading: continue
            cells = [v.strip() for v in re.split(r"\t|\|", raw.strip("|"))]
            ref = line.get("source_ref", {})
            scope = (ref.get("format"), ref.get("page"), ref.get("table"), ref.get("sheet"))
            if table_scope != scope: table_header = None
            # Header mapping is used only for a physical source table with the
            # exact number of cells. No merged/empty cell is filled by position.
            keys = [_plan_field(v) for v in cells]
            if ref.get("table") is not None and sum(k is not None for k in keys) >= 2:
                table_header, table_scope = (keys, deepcopy(line)), scope
                continue
            if table_header and len(cells) == len(table_header[0]):
                labels = [v.strip() for v in re.split(r"\t|\|", table_header[1]["text"].strip("|"))]
                for key, value, label in zip(table_header[0], cells, labels):
                    if key and value: put(key, value, section, line, table_header[1], "explicit_plan_table_header", label)
                continue
            if len(cells) == 2 and keys[0] and cells[1]:
                put(keys[0], cells[1], section, line, source_label=cells[0])
                active_key = None
                continue
            pairs = re.split(r"[;；]\s*(?=[^:：=;；]{1,85}[:：=])", raw)
            labelled = False
            for pair in pairs:
                match = re.match(r"^([^:：=]{1,110})\s*[:：=]\s*(.+)$", pair)
                key = _plan_field(match[1]) if match else None
                if key:
                    put(key, match[2], section, line, source_label=match[1]); labelled = True
            if labelled:
                active_key = None
                continue
            local_heading = _plan_field(raw)
            if local_heading:
                active_key = local_heading
                active_context = {"text": raw, "location": line.get("location", ""), "source_ref": deepcopy(ref)}
                continue
            # A different heading must end the preceding field's scope.
            if re.match(r"^\s*(?:#{1,6}\s+|\d+(?:\.\d+)*[.)]\s+)", raw) and not re.search(r"\d\s*(?:mg|명|subjects|patients)\b", raw, re.I):
                active_key = None
            if active_key:
                put(active_key, raw, section, line, active_context, "explicit_plan_heading")
                continue
            # Only complete source statements supply these unlabelled synopsis
            # facts; no sample size, arm allocation or phase is calculated.
            patterns = {
                "sample_size": r"(?:\b(?:total of|enrol\w*|recruit\w*|randomiz\w*)\b.{0,55}\b\d+\s+(?:healthy\s+)?(?:subjects|patients|participants)\b|(?:총|전체|목표)\s*\d+\s*명)",
                "design": r"randomi[sz]ed|double[- ]blind|single[- ]blind|placebo[- ]controlled|open[- ]label|crossover|parallel[- ]group|무작위|이중\s*눈가림|단일\s*눈가림|공개\s*임상|교차\s*설계",
                "safety_monitoring": r"(?:monitor|assess).{0,50}(?:adverse events|vital signs|ECG)|(?:이상반응|활력징후|심전도).{0,30}(?:모니터링|평가|관찰)",
            }
            if len(raw) <= 1000 and not _LITERATURE.search(raw):
                # Extract only explicit spans from a prospective sentence.
                # Subject/phase/purpose remain distinct rather than copying the
                # same long paragraph into several labels or deriving a plan.
                phase = re.search(r"\bphase\s*(?:[1-4](?:[ab]|/[1-4])?|I{1,3}V?|IV)\b|(?:제\s*)?[1-4ⅠⅡⅢⅣ]\s*상(?=\s*(?:임상|시험))", raw, re.I)
                if phase: put("phase", phase[0], section, line, mode="explicit_plan_statement")
                population = re.search(r"((?:건강한\s*)?(?:[가-힣]+\s*){0,4}(?:환자군|환자|남성|여성|성인|자원자|지원자))\s*(?:을|를)\s*대상(?:으로|으로\s*하여)", raw)
                if not population:
                    population = re.search(r"\b(?:in|among|enrol\w*|recruit\w*)\s+(?:\d+\s+)?((?:(?:healthy|adult|postmenopausal|male|female)\s+){0,4}(?:subjects|participants|volunteers|patients)(?:\s+with\s+[^.;]{1,70})?)", raw, re.I)
                if population:
                    population_value = re.split(r"(?:이용|사용)하여\s*|(?:용량\s*)?범위에서\s*", population[1])[-1].strip()
                    put("population", population_value, section, line, mode="explicit_plan_statement")
                objective = re.search(r"((?:안전성|내약성|유효성|약동학|약력학)[^.!?;]{0,100}?(?:평가|비교|확인)(?:\s*등)?)(?=\s*(?:를|을|하고|하는|할|하여|하기|하고자|함))", raw)
                if not objective:
                    objective = re.search(r"\b(?:objective|aim|purpose)\s+(?:is\s+)?(?:to\s+)?([^.;]{8,160})", raw, re.I)
                if objective: put("objective", objective[1], section, line, mode="explicit_plan_statement")
                for key, pattern in patterns.items():
                    if re.search(pattern, raw, re.I): put(key, raw, section, line, mode="explicit_plan_statement")
    fields = list(by_key.values())
    for field in fields:
        values = list(dict.fromkeys(f["value"] for f in field["facts"]))
        for lang in ("ko", "en"):
            field["summary_"+lang] = "; ".join(values[:3])
    summary = {}
    for lang in ("ko", "en"):
        summary["summary_"+lang] = " · ".join(f["label_"+lang]+": "+f["summary_"+lang] for f in fields
                                                   if f["key"] in {"study_id", "phase", "design", "population", "sample_size", "primary_endpoint"} and f["facts"])
    return {"fields": fields, "missing_fields": [f["key"] for f in fields if not f["facts"]], **summary,
            "scope": "planned_document_content", "supporting_document": family in {"amendment", "template"},
            "fact_count": count, "limited": limited,
            "notes": ["미식별은 가져온 범위에서 해당 기재를 구조화하지 못했다는 뜻입니다. 제출요건 누락 판정이 아닙니다.",
                      "시험계획의 평가변수·대상자수·용량은 계획 기재이며 실제 모집·투여·효과·안전성 결과가 아닙니다."]}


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
    # Safety pharmacology is a nonclinical study domain; its animal findings
    # must not appear as human adverse reactions or clinical precautions.
    if re.search(r"safety\s+pharmacolog|안전성\s*약리", title, re.I) or _TOPIC["toxicology"].search(title):
        return "toxicology"
    if _TOPIC["safety"].search(title):
        return "safety"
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


def _reading_state(text, heading, family):
    state = _state(text, heading)
    if state in {"not_reported_as_stated", "literature_or_citation"}:
        return state
    if not _PLAN_BACKGROUND.search(heading) and (family in {"protocol", "template"}
            or family in {"ib", "amendment"} and _TOPIC["development"].search(heading)):
        return "planned_as_stated"
    return state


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
            if section.get("kind") == "toc" or section.get("evidence_status") == "toc_only" or _TOC_SECTION.search(_normal(section.get("title"))):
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
                    if field["key"] in {key for key, *_ in PLAN_FIELDS} | {"endpoint", "source_summary", "table_field", "table_statement"}:
                        fact["state"] = _reading_state(field["value"], heading, profile.get("family"))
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
        study_plan = _build_study_plan(doc, sections)
        existing = {(f.get("section_id"), f.get("location"), f.get("key"), f.get("value"))
                    for topic_data in topics.values() for f in topic_data["facts"]}
        for field in study_plan["fields"]:
            for fact in field["facts"]:
                token = (fact.get("section_id"), fact.get("location"), fact.get("key"), fact.get("value"))
                if token not in existing and total < MAX_FACTS and document_fact_count < MAX_FACTS_PER_DOCUMENT:
                    target = topics["safety" if field["key"] in {"safety_monitoring", "stopping_rules"} else "development"]
                    target["facts"].append(deepcopy(fact))
                    target["status"] = "body_located"
                    if fact["section_id"] not in target["section_ids"]: target["section_ids"].append(fact["section_id"])
                    existing.add(token); total += 1; document_fact_count += 1
        documents.append({"document_id": doc["id"], "document_name": doc["name"], "profile": deepcopy(profile),
                          "metadata": metadata, "topics": list(topics.values()), "sections": order, "study_plan": study_plan,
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
