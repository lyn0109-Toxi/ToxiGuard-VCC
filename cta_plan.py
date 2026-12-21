"""Source-bound projections of trial protocols for the CTA review.

Preserve sequence, period and visit axes separately. The only derived counts
come from confirmed plan labels and directly linked rows of one source table.
No observed treatment outcomes, power, effect estimates or limits are imputed.
"""
from __future__ import annotations

from math import gcd
from functools import reduce
import re
import unicodedata

from clinical_document import _PLAN_BACKGROUND, _PLAN_RESULTS, _TOC_SECTION
from ctd_outcomes import _ocr

BUILD = "cta-plan-2026-12-20.1"
# Only exact, explicitly prospective columns qualify. A plain N in an
# outcomes table, or an actual enrolment column, must never become a target.
_GROUP = re.compile(r"순서군|투여순서|배정군|시험군|군|코호트|sequence(?:group)?|arm|treatmentarm|group|cohort")
_COUNT = re.compile(r"(?:계획|목표|예정)(?:인원|대상자수|등록수|인원수|수|n)|(?:planned|target)(?:n|size|participants|numberofparticipants|subjects|patients|enrol{1,2}ment)")
_PERIOD = re.compile(r"(?:제?(\d+)기|period(\d+))")
_VISIT = re.compile(r"예정방문|계획방문|방문명|방문|plannedvisit|visit(?:name)?")
_CHECK = re.compile(r"확인내용|평가항목|주요평가|방문내용|assessments?|activities|procedures?|checks?")
_ANALYSIS = re.compile(r"예정분석표|분석항목|평가변수|plannedanalysis|endpoint|outcome")
_METHOD = re.compile(r"요약방법|분석방법|통계방법|summarymethod|statisticalmethod|analysismethod|method")
_STATUS = re.compile(r"(?:현재)?상태|(?:current)?status")
_OBSERVED = re.compile(r"실제|실측|관찰값|등록완료|등록되었|분석완료|결과보고|무작위배정된|"
                       r"actual|observed|were(?:enrolled|recruited|randomi[sz]ed)|completed|previous|historical|prior(?:study|trial)|(?:기존|이전|과거|선행)(?:연구|시험|임상)")
_REVIEW = (
    ("size_basis", r"표본\s*수\s*(?:산출|산정|근거)|대상자\s*수\s*(?:산출|산정|근거)|검정력|sample size (?:calculation|justification|rationale)|statistical power|power of"),
    ("population_set", r"분석\s*(?:대상군|집단|대상자\s*선정)|analysis (?:population|set)|intention.to.treat|per.protocol (?:set|population)"),
    ("missing_data", r"(?:결측|누락)\s*(?:값|치|자료|데이터|기록)?\s*(?:의\s*)?(?:처리|대체)|imputation|handling (?:of )?missing|missing data (?:handling|will be)"),
    ("decision", r"동등성\s*(?:인정|판정|허용|한계|범위)|성공\s*기준|판정\s*기준|유의\s*수준|equivalence (?:limits|margin|bounds|criteria)|decision (?:rule|criterion)|success criteri|significance level"),
    ("reporting", r"(?:이상사례|이상반응|중대한\s*이상사례).{0,18}보고|adverse event.{0,24}report|report.{0,20}adverse event|SAE reporting"),
    ("followup", r"(?:이상사례|이상반응).{0,24}추적|adverse event.{0,30}follow.up|follow.up.{0,24}adverse event"),
    ("washout", r"휴약(?:기|기간)|세척\s*기간|wash.?out"),
    ("batch", r"시험제\s*(?:후보|배치|로트)|investigational (?:product|drug).{0,20}(?:batch|lot)|(?:batch|lot) (?:selection|candidate)"),
)


def _norm(v):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(v))).lower()


def _unsafe(r):
    ref = r.get("source_ref") or {}
    return bool(r.get("truncated") or r.get("trailing_line_incomplete") or r.get("complete") is False
                or r.get("ocr_unverified") or r.get("verification_required") or r.get("formula") or _ocr(r)
                or any(x.get("span", 1) != 1 or x.get("vertical_merge") for x in ref.get("grid_cells", []) if isinstance(x, dict)))


def _ref(row):
    ref = row.get("source_ref") or {}
    return {"location": row.get("location", ""), "ref": {
        k: ref[k] for k in ("page", "table", "row", "line", "sheet", "paragraph", "format") if k in ref}}


def _header(row):
    if not 2 <= len(row) <= 12:
        return None
    a,b,*more = [_norm(c).strip("()") for c in row]
    if _GROUP.fullmatch(a) and _COUNT.fullmatch(b.replace("(", "").replace(")", "")):
        if len(more) == 1 and more[0] in {"투여제제","treatment","intervention","중재","제제"}:
            return "allocation"
        for i, column in enumerate(more, 1):
            match = _PERIOD.fullmatch(column)
            if not match or (match[1] or match[2]) != str(i):
                return None
        return "allocation"
    if _VISIT.fullmatch(a) and _CHECK.fullmatch(b) and (not more or more in (["연결기록"],["record"],["recordid"],["reference"])):
        return "visits"
    if _ANALYSIS.fullmatch(a) and _METHOD.fullmatch(b) and (not more or len(more) == 1 and _STATUS.fullmatch(more[0])):
        return "analysis"
    return None


def _table_scope(line):
    ref = line.get("source_ref") or {}
    return [ref.get(k) for k in ("format","page","part","table","sheet")]


def _tables(section):
    """A header never carries into a different table, section or page."""
    active = None
    for line in section.get("line_sources", []):
        text = str(line.get("text") or "").strip(" \r\n")
        if text.startswith("|") and text.endswith("|"):
            text = text[1:-1]
        cells = [c.strip() for c in re.split(r"\t|\|", text)]
        kind = _header(cells) if len(text) <= 1024 else None
        scope = _table_scope(line)
        if active and (kind or scope != active["scope"] or len(cells) < 2):
            if not kind and ((scope == active["scope"] and (scope[3] is not None or _unsafe(line)))
                             or (len(cells) > 1 and scope[1] != active["scope"][1])):
                active["invalid"] = True
            yield active
            active = None
        if kind:
            active = {"kind":kind, "scope":scope, "section_id":section["id"], "header":cells,
                      "source":_ref(line), "rows":[], "invalid":_unsafe(line)}
        elif active:
            ref = line.get("source_ref") or {}
            last = (active["rows"][-1] if active["rows"] else active)["source"]["ref"]
            row = ref.get("row")
            bad_order = isinstance(row,int) and isinstance(last.get("row"),int) and row != last["row"]+1
            if (_unsafe(line) or bad_order or len(cells) != len(active["header"]) or not all(cells)
                    or max(map(len,cells)) > 400 or len(active["rows"]) >= 100):
                active["invalid"] = True
                continue
            active["rows"].append({"cells":cells, "source":_ref(line)})
    if active:
        yield active


def _number(s):
    match = re.fullmatch(r"([1-9]\d{0,6}|[1-9]\d{0,2}(?:,\d{3}){1,2})(?:명|participants|patients|subjects)?", _norm(s))
    return int(match[1].replace(",", "")) if match else None


def _target(s):
    # An explicit total may be followed by a separate, named per-group clause.
    val = _norm(s).rstrip(".")
    if _OBSERVED.search(val):
        return None
    val = re.split(r"[,;](?=(?:투여|순서|군별|각|그룹별|perarm|pergroup))", val)[0]
    val = re.sub(r"^(?:총|전체|목표|예정|totalof|total|planned|target|n=)", "", val)
    return _number(re.sub(r"(?:예정|계획|planned)$", "", val))


def _unique(items):
    return items[0] if items and all(x == items[0] for x in items) else None


def _allocation(block, target):
    labels, sizes = [], []
    for row in block["rows"]:
        group,n,*periods = row["cells"]
        label, count = _norm(group), _number(n)
        if (not count or label in labels or re.search(r"합계|전체|소계|총계|total|overall|subtotal",label)
                or any(x in {"-","—","NA","N/A","미정"} for x in periods)):
            return None
        labels.append(label)
        sizes.append(count)
    total = sum(sizes)
    factor = reduce(gcd,sizes)
    columns = block["header"][2:]
    multi = len(columns) >= 2
    # Only describe a two-period switch when the two actual sequences transpose.
    routes = [[_norm(x) for x in r["cells"][2:]] for r in block["rows"]]
    switch = (len(routes) == 2 and len(columns) == 2 and routes[0][0] != routes[0][1]
              and routes[0] == routes[1][::-1])
    return {"sizes":sizes, "total":total, "ratio":[n//factor for n in sizes],
            "shares_pct":[100*n/total for n in sizes], "difference":total-target if target else None,
            "period_count":len(columns) if multi else None, "two_way_switch":switch,
            "planned_period_slots":total*len(columns) if multi and target == total else None}


def _sections(report, uid):
    return [s for s in report.get("sections",[]) if s.get("document_id")==uid and s.get("kind")!="toc"
            and s.get("evidence_status") not in ("toc_only","cross_reference_only")
            and not any(p.search(s.get("title") or "") for p in (_TOC_SECTION,_PLAN_BACKGROUND,_PLAN_RESULTS))
            and not re.search(r"actual (?:results|enrollment)|observed outcomes|실제\s*등록|이전\s*판본|개정\s*이력|revision history",s.get("title") or "",re.I)]


def _document(doc,sections):
    uid=doc["document_id"]
    ids={s["id"] for s in sections}
    plan=doc["study_plan"]
    fields, excluded = {}, []
    for field in plan["fields"]:
        values=[]
        for f in field["facts"]:
            if f.get("document_id")!=uid or f.get("section_id") not in ids:
                continue
            if (f.get("state")!="planned_as_stated" or _unsafe(f) or _OBSERVED.search(_norm(f["value"]))):
                excluded.append(field["key"])
                continue
            if not any(v["text"]==f["value"] for v in values):
                values.append({"text":f["value"],"source":_ref(f),"label":f.get("source_label",""),
                               "id":f["id"],"section_id":f["section_id"]})
        if values:
            fields[field["key"]]={"ko":field["label_ko"],"en":field["label_en"],"values":values}
    for f in doc.get("metadata",[]):
        if f["key"] not in ("version","product") or f.get("document_id")!=uid or _unsafe(f):
            continue
        item=fields.setdefault(f["key"],{"ko":"판본" if f["key"]=="version" else "품목",
                                        "en":f["key"].title(), "values":[]})
        if not any(v["text"]==f["value"] for v in item["values"]):
            item["values"].append({"text":f["value"],"source":_ref(f)})
    candidates={"allocation":[],"visits":[],"analysis":[]}
    excerpts={}
    patterns={k:re.compile(p,re.I) for k,p in _REVIEW}
    demo=False
    for section in sections:
        for t in _tables(section):
            candidates[t["kind"]].append(t)
        for ln in section.get("line_sources",[]):
            s=(ln.get("text") or "").strip()
            if not s or len(s)>1200 or _unsafe(ln):
                continue
            if re.search(r"가상 사례|시연용 가상|fictional (?:example|protocol)|synthetic demo",s,re.I):
                demo=True
            if s == section.get("title") or len(s)<8:
                continue
            for key,pattern in patterns.items():
                if key not in excerpts and pattern.search(s):
                    excerpts[key]={"text":s,"source":_ref(ln)}
    tables, withheld={},[]
    mixed_allocation = []
    for key, blocks in candidates.items():
        if not blocks:
            continue
        block=blocks[0]
        names=[_norm(r["cells"][0]) for r in block["rows"]]
        if key == "allocation":
            mixed_allocation = [row for b in blocks for row in b["rows"]
                                if _OBSERVED.search(_norm(" ".join(row["cells"])))][:10]
        if (len(blocks)!=1 or block["invalid"] or not names or len(names)!=len(set(names))
                or (key == "allocation" and mixed_allocation)
                or (key=="analysis" and any(_OBSERVED.search(_norm(" ".join(r["cells"]))) for r in block["rows"]))):
            withheld.append(key)
        else:
            tables[key]=block
    values=lambda key:fields.get(key,{}).get("values",[])
    ambiguous=any(len(values(k))>1 for k in ("study_id","version"))
    partial=bool(doc.get("limited") or plan.get("limited"))
    target_values=[_target(v["text"]) for v in values("sample_size")]
    target=None if ambiguous or "sample_size" in excluded else _unique(target_values)
    if (target_values or "sample_size" in excluded) and target is None:
        withheld.append("sample_size")
    if ambiguous or partial:
        withheld.extend(tables)
        tables={}
    alloc=None
    if "allocation" in tables:
        alloc=_allocation(tables["allocation"],target)
        if not alloc:
            withheld.append("allocation")
            del tables["allocation"]
    ci=set()
    if not ambiguous:
        for v in values("statistics"):
            if re.search(r"(?:\bCI\b|신뢰구간)\s*(?:은|는|=|:)?\s*[\[(]?\s*\d+\.\d+\s*[,–~-]", v["text"],re.I):
                continue
            for m in re.finditer(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)\s*%\s*(?:신뢰\s*구간|confidence interval|\bCI\b)",v["text"],re.I):
                if 0 < float(m[1]) < 100:
                    ci.add(float(m[1]))
    if len(ci)>1:
        withheld.append("confidence")
    withheld_refs={key:[b["source"] for b in blocks[:10]] for key,blocks in candidates.items() if key in withheld}
    return {"document_id":uid,"name":doc["document_name"],"fields":fields,"tables":tables,"allocation":alloc,
            "withheld_refs":withheld_refs, "mixed_allocation":mixed_allocation,
            "target_n":target, "planned_ci_pct":next(iter(ci)) if len(ci)==1 else None,
            "excerpts":excerpts,"withheld":withheld,"excluded_facts":len(excluded),"multiple_versions":ambiguous,
            "partial":partial,"marked_fictional":demo}


def build_cta(report, clinical):
    """Use existing content-based classification, never a CTA filename alone."""
    docs=[]
    for doc in clinical["documents"]:
        if doc["profile"]["family"]=="protocol" and doc.get("study_plan"):
            docs.append(_document(doc,_sections(report,doc["document_id"])))
    return {"build":BUILD, "scope":"protocol_plan_only", "documents":docs}
