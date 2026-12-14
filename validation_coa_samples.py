"""Bounded source-literal calculations for product-result COA previews.

Only labelled, supported assay, impurity and dissolution layouts are interpreted.
Workbook formulas and cached verdicts are retained as evidence and never run.
Numerical comparisons do not create a release approval or a new specification.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import math
import re
from statistics import mean, stdev
import unicodedata

BUILD = "coa-sample-results-2026-12-14.1"


def _norm(value):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", str(value or ""))).casefold()


def _text(cell):
    return str(cell.get("raw") or "").strip() if cell.get("kind") == "text" and not cell.get("merged_range") else ""


def _percent_format(fmt):
    fmt = re.sub(r'"(?:[^"\\]|\\.)*"', "", str(fmt or ""))
    return "%" in re.sub(r"\\.", "", fmt)


def _number(cell, *, percent=False):
    value = cell.get("raw")
    if cell.get("kind") != "number" or cell.get("merged_range") or isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    if _percent_format(cell.get("number_format")):
        if not percent:
            return None
        value *= 100
    return float(value) if math.isfinite(value) else None


def _stats(values):
    try:
        avg = mean(values) if values else None
        sd = stdev(values) if len(values) >= 2 else None
        rsd = (sd/avg)*100 if avg is not None and avg > 0 and sd is not None else None
        return tuple(value if value is not None and math.isfinite(value) else None for value in (avg,sd,rsd))
    except (OverflowError, ValueError):
        return None,None,None


def _blank(cell):
    return cell.get("kind") in {"blank", "blank_text"} and cell.get("raw") in {None, ""}


def _at(rows, row, col):
    if 0 <= row < len(rows) and 0 <= col < len(rows[row]):
        return rows[row][col]
    return {"kind":"blank", "raw":None, "coordinate":""}


def _right(sheet, cell):
    if cell:
        for ri,row in enumerate(sheet["rows"]):
            for ci,other in enumerate(row):
                if other.get("coordinate") == cell.get("coordinate"):
                    return _at(sheet["rows"],ri,ci+1)
    return {"kind":"blank","raw":None,"coordinate":""}


def _source(book, sheet, cell):
    return {"filename":book.get("filename", ""), "source_sha256":book.get("sha256", ""), "sheet":sheet["name"], **deepcopy(cell)}


def _sources(book, sheet, cells):
    found, seen = [], set()
    for cell in cells:
        if cell and cell.get("coordinate") and cell["coordinate"] not in seen:
            seen.add(cell["coordinate"])
            found.append(_source(book, sheet, cell))
    return found


def _pair(sheet, aliases):
    keys = {_norm(label) for label in aliases}
    found = [(cell, _at(sheet["rows"], ri, ci+1)) for ri,row in enumerate(sheet["rows"]) for ci,cell in enumerate(row) if _norm(_text(cell)) in keys]
    return found[0] if len(found) == 1 else (None, None)


def _headers(sheet, definitions):
    matches = []
    for ri,row in enumerate(sheet["rows"]):
        columns = {}
        for key, aliases in definitions.items():
            found = [ci for ci,cell in enumerate(row) if _norm(_text(cell)) in {_norm(s) for s in aliases}]
            if len(found) == 1:
                columns[key] = found[0]
        if len(columns) == len(definitions):
            matches.append((ri, columns))
    return matches[0] if len(matches) == 1 else (None, {})


def _records(sheet, header, input_cols, output_cols=()):
    rows, candidates, template = sheet["rows"], [], False
    for ri in range(header+1, len(rows)):
        row = rows[ri]
        if any(re.match(r"^\d{2}\s+", _text(cell)) for cell in row):
            break
        active = any(not _blank(_at(rows, ri, ci)) for ci in input_cols)
        formulas = any(_at(rows, ri, ci).get("kind") == "formula" for ci in output_cols)
        if template and not formulas and not any(_number(_at(rows, ri, ci)) is not None for ci in input_cols):
            break
        if not active and not formulas:
            if candidates:
                break
            continue
        template = template or formulas
        candidates.append(ri)
    while candidates and all(_blank(_at(rows, candidates[-1], ci)) for ci in input_cols):
        candidates.pop()
    return candidates


def _identity(sheet):
    _, context = _pair(sheet, ["제품 / 함량 / 배치", "Product / strength / batch"])
    _, batch = _pair(sheet, ["배치 ID", "제조번호", "Batch ID", "Batch number"])
    return {"product_context": _text(context or {}), "batch": _text(batch or {}) or None}


def _item(book, sheet, category, sample_id, anchor, **values):
    key = "|".join(str(x) for x in (book.get("sha256"),sheet["name"],category,sample_id,anchor))
    item = {"id":"vcoa_"+sha256(key.encode()).hexdigest()[:20], "category":category,
            "name":sheet["name"], "analyte":sheet["name"], "sheet":sheet["name"], "sample_id":sample_id or None,
            **_identity(sheet), "result":None, "result_text":"", "unit":"", "status":"held", "release_status":"unconfirmed",
            "criterion":{}, "sources":[], "calculation":{}, "limitations":[], "diagnostics":[], "source_snapshots":[], **values}
    identity_cells = [c for labels in (["제품 / 함량 / 배치", "Product / strength / batch"],["배치 ID", "제조번호", "Batch ID", "Batch number"]) for c in _pair(sheet,labels) if c]
    identity_sources = _sources(book,sheet,identity_cells)
    seen = {source.get("coordinate") for source in item["sources"]}
    item["sources"].extend(source for source in identity_sources if source.get("coordinate") not in seen)
    return item


def _snapshot(book, sheet, cell, calculated=None):
    if not cell or cell.get("kind") not in {"formula", "number", "text"}:
        return None
    value = cell.get("cached") if cell.get("kind") == "formula" else cell.get("raw")
    matches = math.isclose(value, calculated, rel_tol=1e-8, abs_tol=1e-8) if isinstance(value,(int,float)) and not isinstance(value,bool) and isinstance(calculated,(int,float)) and math.isfinite(value) and math.isfinite(calculated) else None
    return {"value":value, "role":"formula_cache_unverified" if cell.get("kind")=="formula" else "source_literal", "independent_calculation_matches_snapshot":matches, "source":_source(book,sheet,cell)}


def _criterion(book, sheet, label, *, lower=None, upper=None, cells=(), origin="source_product_specification", unit="%"):
    return {"label":label,"operator":"between" if lower is not None and upper is not None else "lte" if upper is not None else "gte", "lower":lower,"upper":upper,"unit":unit,"origin":origin,"sources":_sources(book,sheet,cells)}


def _compare(value, criterion):
    low, high = criterion.get("lower"), criterion.get("upper")
    if value is None or not criterion.get("sources") or (low is None and high is None) or (low is not None and high is not None and low > high):
        return "held"
    return "outside" if (low is not None and value < low) or (high is not None and value > high) else "within"


def _assay(book, sheet):
    definitions = {"id":["검액 ID","Sample ID"],"standard":["표준 응답","Standard response"], "response":["검액 응답","Sample response"],
                   "nominal":["표시량 검액농도 (µg/mL)","Label-claim sample concentration (ug/mL)"], "evidence":["조제·희석 근거","Preparation/dilution evidence"]}
    header, columns = _headers(sheet, definitions)
    if header is None:
        return []
    aliases = {"standard_id":["표준품 ID / CoA","Reference standard ID / CoA"], "basis":["CoA 기준","CoA basis"],
               "mass":["실측 표준품 칭량 (mg)","Reference standard mass (mg)"], "potency":["CoA 역가 (%)","CoA potency (%)"],
               "water":["수분 (%)","Water (%)"], "volume":["1차 정용 (mL)","Initial volume (mL)"],
               "dilution":["누적 희석 배수 (≥1)","Cumulative dilution factor (>=1)"], "calculated":["최종 유효 표준농도 (µg/mL)","Effective standard concentration (ug/mL)"]}
    pairs = {key:_pair(sheet, labels) for key,labels in aliases.items()}
    cells = [c for pair in pairs.values() for c in pair if c]+[_at(sheet["rows"],header,ci) for ci in columns.values()]
    values = {key:_number(pair[1] or {}, percent=key in {"potency","water"}) for key,pair in pairs.items()}
    basis, standard_id = _text(pairs["basis"][1] or {}), _text(pairs["standard_id"][1] or {})
    reasons = []
    if not standard_id:
        reasons.append("missing_standard_coa_identifier")
    if not all(values[k] is not None and values[k] > 0 for k in ("mass","potency","volume")) or values["dilution"] is None or values["dilution"] < 1:
        reasons.append("invalid_standard_preparation")
    correction = None
    if basis in {"as-is","지정 처리 후 그대로"}:
        correction = 1 if _blank(pairs["water"][1] or {}) else None
    elif basis == "건조/무수 기준-미건조" and values["water"] is not None and 0 <= values["water"] < 100:
        correction = 1-values["water"]/100
    if correction is None:
        reasons.append("coa_basis_or_water_correction_unresolved")
    standard = None if reasons else 1000*values["mass"]*values["potency"]/100*correction/values["volume"]/values["dilution"]
    if standard is not None and not math.isfinite(standard):
        standard, reasons = None, reasons+["nonfinite_standard_calculation"]
    lower_pair = _pair(sheet,["제품 함량 하한 (%)","함량 규격 하한 (%)","Assay specification lower (%)"])
    upper_pair = _pair(sheet,["제품 함량 상한 (%)","함량 규격 상한 (%)","Assay specification upper (%)"])
    low, high = _number(lower_pair[1] or {},percent=True), _number(upper_pair[1] or {},percent=True)
    criterion = _criterion(book,sheet,"Assay product specification",lower=low,upper=high,cells=[c for p in (lower_pair,upper_pair) for c in p if c]) if low is not None or high is not None else {}
    records = _records(sheet,header,list(columns.values()), [columns["nominal"]+1,columns["nominal"]+2])
    ids = Counter(_text(_at(sheet["rows"],ri,columns["id"])) for ri in records)
    result = []
    for ri in records:
        row = {key:_at(sheet["rows"],ri,col) for key,col in columns.items()}
        sid, evidence = _text(row["id"]), _text(row["evidence"])
        rr = list(reasons)
        if not sid or ids[sid] > 1 or not evidence:
            rr.append("missing_or_duplicate_sample_or_preparation_identifier")
        sr, response, nominal = (_number(row[key]) for key in ("standard","response","nominal"))
        if sr is None or sr <= 0 or response is None or response < 0 or nominal is None or nominal <= 0:
            rr.append("incomplete_sample_response_or_nominal_concentration")
        measured = None if rr or standard is None else response/sr*standard
        percent = None if measured is None else 100*measured/nominal
        if percent is not None and not math.isfinite(percent):
            percent, measured = None, None
            rr.append("nonfinite_sample_calculation")
        if not criterion:
            rr.append("product_assay_specification_missing")
        result.append(_item(book,sheet,"assay",sid,row["id"].get("coordinate"),unit="%",result=percent,status="held" if rr else _compare(percent,criterion),
            criterion=deepcopy(criterion), sources=_sources(book,sheet,[*cells,*row.values(),*[c for p in (lower_pair,upper_pair) for c in p if c]]),
            calculation={"method":"single_point_response_ratio", "standard_concentration":standard,"sample_concentration":measured,"candidate_value":percent,"unit":"%", "formula":"sample_response / standard_response × effective_standard_concentration / label_claim_concentration × 100"},
            limitations=list(dict.fromkeys(rr+["single_point_method_applicability_unconfirmed"])),
            source_snapshots=[s for s in [_snapshot(book,sheet,pairs["calculated"][1],standard),_snapshot(book,sheet,_at(sheet["rows"],ri,columns["nominal"]+1),measured),_snapshot(book,sheet,_at(sheet["rows"],ri,columns["nominal"]+2),percent)] if s]))
    return result


def _loq_gate(book, sheet):
    aliases = {"lod":["실험 확인 LOD","Confirmed LOD"], "loq":["실험 확인 LOQ","Confirmed LOQ"], "reporting":["보고기준 (농도)","Reporting concentration"],
               "lower":["LOQ 회수 하한 (%)","LOQ recovery lower (%)"], "upper":["LOQ 회수 상한 (%)","LOQ recovery upper (%)"],
               "rsd":["LOQ 최대 RSD (%)","LOQ maximum RSD (%)"], "minimum":["LOQ 최소 조제 수","LOQ minimum preparations"],
               "range_lower":["검증 하한","보고 범위 하한","보고범위 하한","Reporting range lower"], "range_upper":["검증 상한","보고 범위 상한","보고범위 상한","Reporting range upper"]}
    pairs = {key:_pair(sheet,labels) for key,labels in aliases.items()}
    values = {key:_number(pair[1] or {},percent=key in {"lower","upper","rsd"}) for key,pair in pairs.items()}
    reasons, cells = [], [c for p in pairs.values() for c in p if c]
    for key in ("lod","loq"):
        evidence = _right(sheet,pairs[key][1])
        cells.append(evidence)
        if not _text(evidence):
            reasons.append("confirmed_limit_evidence_identifier_missing")
    if values["lod"] is None or values["lod"] <= 0 or values["loq"] is None or values["loq"] < values["lod"] or values["reporting"] is None or values["reporting"] <= 0:
        reasons.append("confirmed_detection_quantitation_limits_unresolved")
    if values["loq"] is not None and values["reporting"] is not None and values["loq"] > values["reporting"]:
        reasons.append("confirmed_loq_above_reporting_concentration")
    if any(values[key] is None for key in ("lower","upper","rsd","minimum")) or values["lower"] is not None and values["upper"] is not None and values["lower"] > values["upper"] or values["rsd"] is not None and values["rsd"] < 0 or values["minimum"] is not None and (not values["minimum"].is_integer() or not 2 <= values["minimum"] <= 5):
        reasons.append("loq_confirmation_criteria_unresolved")
    header, cols = _headers(sheet,{"id":["조제 ID","Preparation ID"], "measured":["LOQ 실측 농도","Observed LOQ concentration"], "evidence":["검토 근거 / 기록 ID","Review evidence / record ID"]})
    recoveries, observations = [], []
    if header is None:
        reasons.append("loq_confirmation_observations_missing")
    else:
        rows = _records(sheet,header,list(cols.values()),[cols["measured"]+1])
        ids = Counter(_text(_at(sheet["rows"],ri,cols["id"])) for ri in rows)
        for ri in rows:
            record = {key:_at(sheet["rows"],ri,col) for key,col in cols.items()}
            cells += list(record.values())
            measured, sid = _number(record["measured"]), _text(record["id"])
            if not sid or ids[sid] > 1 or not _text(record["evidence"]) or measured is None or measured < 0:
                reasons.append("incomplete_loq_confirmation_observation")
            elif values["loq"] is not None and values["loq"] > 0:
                observations.append(measured)
                recoveries.append(100*measured/values["loq"])
    n = len(observations)
    _, _, rsd = _stats(observations)
    if not all(math.isfinite(value) for value in recoveries):
        reasons.append("nonfinite_loq_confirmation_calculation")
    if values["minimum"] is not None and n < values["minimum"]:
        reasons.append("insufficient_loq_confirmation_preparations")
    if recoveries and values["lower"] is not None and values["upper"] is not None and (min(recoveries)<values["lower"] or max(recoveries)>values["upper"]):
        reasons.append("loq_confirmation_recovery_outside_limits")
    if rsd is None or values["rsd"] is None or rsd > values["rsd"]:
        reasons.append("loq_confirmation_precision_unresolved_or_outside_limits")
    return values, list(dict.fromkeys(reasons)), cells, {"n":n,"recoveries":recoveries,"rsd":rsd}


def _impurities(book, sheet):
    definitions = {"id":["시료 ID","Sample ID"],"concentration":["검량 환산 농도","Calibration-equivalent concentration"], "evidence":["원자료 ID","Raw data ID"]}
    header, cols = _headers(sheet,definitions)
    if header is None:
        return []
    aliases = {"path":["농도 산출 경로","Concentration calculation path"], "factor_basis":["계수 표기 방식","Factor convention"],
               "factor":["승인 계수","Approved factor"], "factor_id":["계수 근거 ID","Factor evidence ID"],
               "main":["최종 주성분 농도","Final main-component concentration"], "reporting_pct":["보고기준 (%), 선택","Reporting level (%), optional"],
               "spec":["개별 제품 규격 (%), 선택","Individual product specification (%), optional"], "unit":["농도 단위 (공통표)","농도 단위","Concentration unit"]}
    pairs = {key:_pair(sheet,labels) for key,labels in aliases.items()}
    base_cells = [c for pair in pairs.values() for c in pair if c]+[_at(sheet["rows"],header,ci) for ci in cols.values()]
    path, basis = _text(pairs["path"][1] or {}), _text(pairs["factor_basis"][1] or {})
    factor, main, reporting_pct, spec = (_number(pairs[key][1] or {},percent=key in {"reporting_pct","spec"}) for key in ("factor","main","reporting_pct","spec"))
    unit = _text(pairs["unit"][1] or {})
    rr, applied_factor = [], None
    if path == "개별표준 검량":
        applied_factor = 1.0
    elif path == "주성분 환산" and factor is not None and factor > 0 and _text(pairs["factor_id"][1] or {}):
        applied_factor = factor if basis == "RRF(유연/주성분)" else 1/factor if basis == "CF(주성분/유연)" else None
    if applied_factor is None or not math.isfinite(applied_factor) or applied_factor <= 0:
        applied_factor = None
        rr.append("impurity_factor_path_unresolved")
    if main is None or main <= 0 or _norm(unit).replace("μ","u").replace("µ","u") != "ug/ml":
        rr.append("main_component_concentration_or_units_unresolved")
    limits, gate_reasons, gate_cells, confirmation = _loq_gate(book,sheet)
    rr += gate_reasons
    if reporting_pct is not None and reporting_pct > 0 and main is not None and limits["reporting"] is not None and not math.isclose(main*reporting_pct/100,limits["reporting"],rel_tol=1e-9,abs_tol=1e-9):
        rr.append("reporting_percentage_concentration_mismatch")
    criterion = _criterion(book,sheet,"Individual product impurity specification",upper=spec,cells=[c for c in pairs["spec"] if c]) if spec is not None and spec > 0 else {}
    result = []
    rows = _records(sheet,header,list(cols.values()),[cols["concentration"]+i for i in (1,2,3,4)])
    ids = Counter(_text(_at(sheet["rows"],ri,cols["id"])) for ri in rows)
    for ri in rows:
        record = {key:_at(sheet["rows"],ri,col) for key,col in cols.items()}
        sid, raw = _text(record["id"]), _number(record["concentration"])
        reasons = list(rr)
        if not sid or ids[sid] > 1 or not _text(record["evidence"]):
            reasons.append("missing_or_duplicate_sample_or_raw_record_identifier")
        if raw is None or raw < 0:
            reasons.append("invalid_or_missing_calibration_concentration")
        actual = raw/applied_factor if raw is not None and raw >= 0 and applied_factor is not None else None
        candidate = 100*actual/main if actual is not None and main is not None and main > 0 else None
        if candidate is not None and not math.isfinite(candidate):
            actual, candidate = None, None
            reasons.append("nonfinite_impurity_calculation")
        reporting_class = "unresolved"
        if actual is not None and not gate_reasons:
            if actual < limits["lod"]:
                reporting_class = "below_lod"
            elif actual < limits["loq"]:
                reporting_class = "below_loq"
            elif limits["range_lower"] is None or limits["range_upper"] is None or limits["range_lower"] > limits["range_upper"]:
                reasons.append("reporting_range_unresolved")
            elif not limits["range_lower"] <= actual <= limits["range_upper"]:
                reporting_class = "outside_reporting_range"
            else:
                reporting_class = "quantifiable"
        if reporting_class != "quantifiable":
            reasons.append(reporting_class)
        if not criterion:
            reasons.append("product_impurity_specification_missing")
        reportable = candidate if not reasons and reporting_class == "quantifiable" else None
        snapshots = [_snapshot(book,sheet,_at(sheet["rows"],ri,cols["concentration"]+1),actual),_snapshot(book,sheet,_at(sheet["rows"],ri,cols["concentration"]+2),reportable)]
        result.append(_item(book,sheet,"related_substances",sid,record["id"].get("coordinate"),unit="%",result=reportable,
            result_text={"below_lod":"<LOD","below_loq":"<LOQ","outside_reporting_range":"Outside reporting range"}.get(reporting_class,""),
            status=_compare(reportable,criterion) if reportable is not None else "held",criterion=deepcopy(criterion),
            sources=_sources(book,sheet,[*base_cells,*gate_cells,*record.values()]),
            calculation={"method":"individual_calibration" if path=="개별표준 검량" else "main_component_equivalent_rrf", "factor_basis":basis,"applied_rrf":applied_factor,
                         "review_concentration":actual,"candidate_value":candidate,"reporting_class":reporting_class,"loq_confirmation":confirmation,"unit":"%"},
            limitations=list(dict.fromkeys(reasons)),source_snapshots=[s for s in snapshots if s]))
    return result


def _dissolution(book, sheet):
    header, cols = _headers(sheet,{"time":["시간 (분)","Time (min)"],"first_vessel":["용기 1","Vessel 1"],"rsd_limit":["RSD 한도 (%)","RSD limit (%)"]})
    if header is None:
        return []
    aliases = {"mode":["프로파일 입력 방식","Profile input basis"], "replacement":["채취 조건","Sampling condition"],
               "volume":["초기 매질 (mL)","Initial medium (mL)"], "sample_volume":["고정 채취량 (mL)","Fixed sample volume (mL)"],
               "dose":["표시량 (mg/단위)","Label claim (mg/unit)"], "n":["계획 용기 수 (2–12)","Planned vessels (2-12)"],
               "condition_id":["매질 / 시험조건 기록 ID","Medium / test condition record ID"]}
    pairs = {key:_pair(sheet, labels) for key,labels in aliases.items()}
    cells = [c for pair in pairs.values() for c in pair if c]+[_at(sheet["rows"],header,ci) for ci in cols.values()]
    mode, replacement, condition_id = (_text(pairs[key][1] or {}) for key in ("mode","replacement","condition_id"))
    volume, sample_volume, dose, n = (_number(pairs[key][1] or {}) for key in ("volume","sample_volume","dose","n"))
    base_reasons = []
    if n is None or not n.is_integer() or not 2 <= n <= 12:
        base_reasons.append("planned_vessel_count_unresolved")
    if not condition_id:
        base_reasons.append("test_condition_record_missing")
    direct = mode == "용출률(%) 직접"
    if not direct and (mode != "농도(µg/mL)" or replacement not in {"보충","미보충"} or volume is None or volume <= 0 or sample_volume is None or not 0 <= sample_volume < volume or dose is None or dose <= 0):
        base_reasons.append("unsupported_or_incomplete_dissolution_conversion")
    vessel_cols = list(range(cols["first_vessel"],cols["rsd_limit"]))
    rows = _records(sheet,header,[cols["time"],*vessel_cols,cols["rsd_limit"]],[cols["rsd_limit"]+1])
    prior = {ci:[] for ci in vessel_cols}
    prior_complete, previous_time, prior_cells = True, None, []
    result = []
    for index,ri in enumerate(rows):
        tc, lc = _at(sheet["rows"],ri,cols["time"]),_at(sheet["rows"],ri,cols["rsd_limit"])
        t, limit = _number(tc),_number(lc,percent=True)
        vessels = [_at(sheet["rows"],ri,ci) for ci in vessel_cols]
        raw = [_number(cell,percent=direct) for cell in vessels]
        reasons = list(base_reasons)
        if t is None or t < 0 or (index and (previous_time is None or t <= previous_time)):
            reasons.append("timepoint_order_unresolved")
        previous_time = t
        expected = int(n) if n is not None and n.is_integer() and 2 <= n <= 12 else 0
        values = raw[:expected]
        if not expected or len(values)!=expected or any(value is None or value < 0 for value in values) or any(not _blank(cell) for cell in vessels[expected:]):
            reasons.append("missing_or_extra_vessel_observations")
        if not direct and not prior_complete:
            reasons.append("previous_concentration_timepoint_incomplete")
        converted = None
        if not reasons:
            if direct:
                converted = list(values)
            else:
                remaining = volume if replacement == "보충" else volume-index*sample_volume
                if remaining <= 0:
                    reasons.append("nonpositive_remaining_medium")
                else:
                    converted = [(value*remaining+sum(prior[ci])*sample_volume)/(10*dose) for ci,value in zip(vessel_cols,values)]
            if converted is not None and not all(math.isfinite(value) for value in converted):
                converted = None
                reasons.append("nonfinite_dissolution_calculation")
        # Concentration accumulation follows complete, source-identified rows.
        prior_complete = prior_complete and not reasons
        if not reasons:
            for ci,value in zip(vessel_cols,values):
                prior[ci].append(value)
        avg, sd, rsd = _stats(converted or [])
        if converted is not None and avg is None:
            reasons.append("nonfinite_dissolution_summary")
        diagnostic_criterion = _criterion(book,sheet,"Source vessel-variability RSD limit",upper=limit,cells=[_at(sheet["rows"],header,cols["rsd_limit"]),lc],origin="source_variability_limit") if limit is not None and limit >= 0 else {}
        diag_status = _compare(rsd,diagnostic_criterion) if not reasons else "held"
        evidence_cells = [*cells,tc,lc,*vessels,*(prior_cells if not direct else [])]
        evidence = _sources(book,sheet,evidence_cells)
        result.append(_item(book,sheet,"dissolution",None,tc.get("coordinate"),unit="%",result=avg,status="held",timepoint=t,time_unit="min",condition_id=condition_id,
            sources=evidence, calculation={"method":"direct_dissolution_percent" if direct else "fixed_volume_sampling_correction", "replacement":replacement,"mean":avg,"sd":sd,"rsd":rsd,"n":len(converted) if converted else sum(value is not None for value in values),"expected_n":expected,"vessel_values":converted,"raw_vessel_values":raw,"candidate_value":avg,"unit":"%"},
            diagnostics=[{"metric":"rsd","value":rsd,"status":diag_status,**diagnostic_criterion,"sources":_sources(book,sheet,[_at(sheet["rows"],header,cols["rsd_limit"]),*evidence_cells])}],
            limitations=list(dict.fromkeys(reasons+["product_dissolution_release_criterion_missing","vessel_variability_is_not_release_or_equivalence_acceptance"]))))
        prior_cells += [tc,*vessels]
    return result


def build_sample_coa(workbook):
    """Return traceable product-result candidates, never a release certificate."""
    items = []
    for sheet in workbook.get("sheets", []):
        items.extend(_assay(workbook,sheet))
        items.extend(_impurities(workbook,sheet))
        items.extend(_dissolution(workbook,sheet))
    return {"build":BUILD,"items":items,"unreviewed":[],"release_status":"unconfirmed",
            "formula_policy":"Supported labelled calculations use literal source cells only. Excel formulas and caches are not executed."}


__all__ = ["BUILD", "build_sample_coa"]
