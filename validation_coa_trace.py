"""Draft COA trace-impurity comparisons from labelled literal sample inputs.

This model does not execute Excel formulas or inherit a worksheet's saved
method verdict. Exposure thresholds are the supplied workbook's values, not
an independently established product specification or release authorisation.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import math
import re
import unicodedata

BUILD = "validation-coa-trace-2026-12-14.1"
MAX_ITEMS = 1000


def _norm(value):
    return re.sub(r"[\s_\-:()\[\]/·]+", "", unicodedata.normalize("NFKC", str(value or "")).casefold())


def _text(cell):
    return str(cell.get("raw", "") or "").strip() if cell.get("kind") == "text" else ""


def _finite(value):
    return isinstance(value, (float, int)) and not isinstance(value, bool) and math.isfinite(value)


def _number(cell):
    if cell.get("merged_range"):
        return None, "merged_numeric_input"
    if cell.get("kind") != "number":
        return None, "formula_not_measurement" if cell.get("kind") == "formula" else "missing_or_nonliteral_input"
    value = cell.get("raw")
    if not _finite(value):
        return None, "nonfinite_or_nonnumeric_input"
    number_format = re.sub(r'"[^\"]*"|\\.', "", str(cell.get("number_format", "")))
    if "%" in number_format:
        return None, "unexpected_percent_quantity"
    return float(value), None


def _at(rows, row, col):
    if 0 <= row < len(rows) and 0 <= col < len(rows[row]):
        return rows[row][col]
    return {"kind": "blank", "raw": None, "coordinate": ""}


def _source(book, sheet, cell):
    return {"filename": book.get("filename", ""), "source_sha256": book.get("sha256", ""),
            "sheet": sheet["name"], **deepcopy(cell)}


def _dedupe(sources):
    seen, result = set(), []
    for source in sources:
        key = (source.get("source_sha256"), source.get("sheet"), source.get("coordinate"))
        if source.get("coordinate") and key not in seen:
            result.append(source); seen.add(key)
    return result


def _fields(book, sheet):
    aliases = {
        "경구 PDE (µg/day)": ("daily_limit", "µg/day"), "Oral PDE (ug/day)": ("daily_limit", "µg/day"),
        "미국 FDA AI (ng/day)": ("daily_limit", "ng/day"), "AI (ng/day)": ("daily_limit", "ng/day"),
        "정제 총질량 (g/정)": ("tablet_mass", "g/tablet"), "Tablet mass (g/tablet)": ("tablet_mass", "g/tablet"),
        "가상 최대 투여량 (정/day)": ("daily_tablets", "tablets/day"), "최대 투여량 (정/day)": ("daily_tablets", "tablets/day"),
        "Maximum dose (tablets/day)": ("daily_tablets", "tablets/day"),
        "검체 칭량량 (g)": ("sample_mass", "g"), "Sample mass (g)": ("sample_mass", "g"),
        "최종 조제부피 (mL)": ("volume", "mL"), "Final volume (mL)": ("volume", "mL"),
        "추가 희석배수 (배)": ("dilution", "fold"), "Additional dilution factor": ("dilution", "fold"),
        "실측 LOQ 시험 농도 (ng/mL)": ("loq", "ng/mL"), "Measured LOQ concentration (ng/mL)": ("loq", "ng/mL"),
        "실측 LOD 시험 농도 (ng/mL)": ("lod", "ng/mL"), "Measured LOD concentration (ng/mL)": ("lod", "ng/mL"),
    }
    aliases = {_norm(label): spec for label, spec in aliases.items()}
    fields = {}
    for row in sheet.get("rows", []):
        for col, label in enumerate(row):
            spec = aliases.get(_norm(_text(label)))
            if spec is None:
                continue
            key, unit = spec
            cell = row[col+1] if col+1 < len(row) else {}
            value, reason = _number(cell)
            if value is not None and (value <= 0 or (key == "dilution" and value < 1)):
                value, reason = None, "nonpositive_or_invalid_"+key
            record = {"value": value, "unit": unit, "label": _text(label), "reason": reason,
                      "sources": [_source(book, sheet, label), _source(book, sheet, cell)]}
            if key in fields:
                record.update(value=None, reason="ambiguous_"+key,
                              sources=fields[key]["sources"]+record["sources"])
            fields[key] = record
    return fields


def _calibration_range(book, sheet, before):
    """Find the explicitly labelled vertical standard concentrations."""
    rows = sheet.get("rows", [])
    matches = []
    for ri, row in enumerate(rows[:before]):
        labels = {_norm(_text(cell)): ci for ci, cell in enumerate(row) if _text(cell)}
        xc = next((ci for key, ci in labels.items() if key in {_norm("농도 (ng/mL)"), _norm("Concentration (ng/mL)")}), None)
        level = next((ci for key, ci in labels.items() if key in {_norm("표준 농도 단계"), _norm("Standard level")}), None)
        if xc is None or level is None:
            continue
        values, sources, holds = [], [], []
        for rr in range(ri+1, before):
            identifier = _text(_at(rows, rr, level))
            if not re.fullmatch(r"(?:L|Level\s*)[1-9]\d*", identifier, re.I):
                break
            cell = _at(rows, rr, xc)
            value, reason = _number(cell)
            sources += [_source(book, sheet, _at(rows, rr, level)), _source(book, sheet, cell)]
            if reason or value is None or value <= 0:
                holds.append(reason or "nonpositive_standard_concentration")
            else:
                values.append(value)
        if len(values) < 2:
            holds.append("insufficient_calibration_range")
        if any(a >= b for a, b in zip(values, values[1:])):
            holds.append("unordered_or_duplicate_standard_concentration")
        matches.append({"lower": min(values) if values else None, "upper": max(values) if values else None,
                        "sources": sources, "reasons": list(dict.fromkeys(holds)), "unit": "ng/mL"})
    if len(matches) != 1:
        return {"lower": None, "upper": None, "sources": [s for item in matches for s in item["sources"]],
                "reasons": ["ambiguous_calibration_range" if matches else "missing_calibration_range"], "unit": "ng/mL"}
    return matches[0]


def _batch(book, sheet):
    aliases = {_norm(value) for value in ("배치", "제조번호", "Batch", "Batch No.")}
    values = []
    sources = []
    for row in sheet.get("rows", []):
        for col, cell in enumerate(row[:-1]):
            if _norm(_text(cell)) in aliases:
                other = row[col+1]
                value = _text(other)
                if value:
                    values.append(value)
                    sources += [_source(book, sheet, cell), _source(book, sheet, other)]
    unique = list(dict.fromkeys(values))
    return (unique[0] if len(unique) == 1 else None), sources, len(unique) > 1


def _arithmetic(function):
    try:
        value = function()
        return value if _finite(value) else None
    except (OverflowError, ZeroDivisionError, ValueError):
        return None


def _sample_header(row):
    labels = {_norm(_text(cell)): ci for ci, cell in enumerate(row) if _text(cell)}
    aliases = {
        "sample": ("시료", "Sample"), "solution": ("검액 (ng/mL)", "Test solution (ng/mL)"),
        "product": ("완제 (ng/g)", "Drug product (ng/g)"), "tablet": ("함량 (ng/정)", "Amount (ng/tablet)"),
        "exposure_ug": ("노출 (µg/day)", "Exposure (ug/day)"), "exposure_ng": ("노출 (ng/day)", "Exposure (ng/day)"),
        "ratio": ("허용량 대비", "Ratio to limit"), "verdict": ("판정", "Assessment"),
    }
    columns = {key: next((labels[_norm(label)] for label in names if _norm(label) in labels), None) for key, names in aliases.items()}
    return columns if all(columns[key] is not None for key in ("sample", "solution", "product")) else None


def build_trace_coa(workbook):
    """Build source-comparison drafts; do not infer a batch release or approval.

    Primary result and limit use the source sample table's ``ng/g`` basis.
    Daily exposure retains the source's µg/day or ng/day basis independently.
    An observed concentration below LOD/LOQ or above the source calibration
    range never becomes a numerical product result or an invented zero.
    """
    items, retained_sheets = [], []
    for sheet in workbook.get("sheets", []):
        rows = sheet.get("rows", [])
        fields = _fields(workbook, sheet)
        if "daily_limit" not in fields:
            continue
        name = str(sheet.get("name", ""))
        category = "nitrosamines" if any(word in name.casefold() for word in ("니트로", "nitros")) else "elemental_impurities" if any(word in name.casefold() for word in ("금속", "원소", "element")) else "trace_impurities"
        analyte = re.sub(r"^(?:금속불순물|원소불순물|니트로사민|elemental\s+impurities|nitrosamines?)\s*[:/\-]?\s*", "", name, flags=re.I) or name
        batch, batch_sources, ambiguous_batch = _batch(workbook, sheet)
        for ri, row in enumerate(rows):
            columns = _sample_header(row)
            if columns is None:
                continue
            retained_sheets.append(name)
            calibration = _calibration_range(workbook, sheet, ri)
            def field_value(key):
                return fields.get(key, {}).get("value")
            limit = field_value("daily_limit")
            daily_unit = fields["daily_limit"]["unit"]
            ng_per_unit = 1000.0 if daily_unit == "µg/day" else 1.0
            mass, dose = field_value("tablet_mass"), field_value("daily_tablets")
            weighed, volume, dilution = field_value("sample_mass"), field_value("volume"), field_value("dilution")
            lod, loq = field_value("lod"), field_value("loq")
            criterion_sources = [s for key in ("daily_limit", "tablet_mass", "daily_tablets") for s in fields.get(key, {}).get("sources", [])]
            product_limit = _arithmetic(lambda: limit*ng_per_unit/(mass*dose)) if all(v is not None for v in (limit, mass, dose)) else None
            if product_limit is not None and product_limit <= 0:
                product_limit = None
            criterion = {"operator": "lte", "upper": product_limit, "lower": None, "unit": "ng/g",
                         "label": "원문 일일 비교값의 완제 환산 (승인 규격 미확인)",
                         "origin": "derived_exposure_limit", "sources": _dedupe(criterion_sources),
                         "original_limit": {"value": limit, "unit": daily_unit, "label": fields["daily_limit"]["label"],
                                            "sources": deepcopy(fields["daily_limit"]["sources"])}}
            parameter_sources = [s for field in fields.values() for s in field.get("sources", [])]
            header_sources = [_source(workbook, sheet, cell) for cell in row if _text(cell)]
            for rr in range(ri+1, len(rows)):
                current = rows[rr]
                if _text(_at(rows, rr, 0)).casefold() == "x" and re.match(r"^\d{1,2}\s+\S", _text(_at(rows, rr, 1))):
                    break
                if _sample_header(current) is not None:
                    break
                id_cell, concentration_cell = _at(rows, rr, columns["sample"]), _at(rows, rr, columns["solution"])
                sample_id = _text(id_cell)
                output_cells = [_at(rows, rr, col) for key, col in columns.items() if col is not None and key not in {"sample", "solution"}]
                has_data = concentration_cell.get("kind") not in {None, "blank", "blank_text"}
                has_output = any(cell.get("kind") in {"formula", "number"} for cell in output_cells)
                if not (has_data or has_output):
                    continue
                observed, observed_reason = _number(concentration_cell)
                reasons = []
                qualifier = "quantified"
                if not sample_id:
                    reasons.append("missing_sample_identifier")
                for key in ("sample_mass", "volume", "dilution", "lod", "loq"):
                    if field_value(key) is None:
                        reasons.append(fields.get(key, {}).get("reason") or "missing_"+key)
                reasons += calibration["reasons"]
                if lod is not None and loq is not None and not (0 < lod < loq):
                    reasons.append("invalid_lod_loq_order")
                if loq is not None and calibration["lower"] is not None and calibration["upper"] is not None and not calibration["lower"] <= loq <= calibration["upper"]:
                    reasons.append("loq_outside_calibration_range")
                if observed_reason:
                    qualifier = "missing" if concentration_cell.get("kind") in {None, "blank", "blank_text"} else "invalid"
                    reasons.append(observed_reason)
                elif observed < 0:
                    qualifier = "invalid"; reasons.append("negative_observed_concentration")
                elif not reasons:
                    if observed < lod:
                        qualifier = "below_lod"; reasons.append("below_lod")
                    elif observed < loq:
                        qualifier = "below_loq"; reasons.append("below_loq")
                    elif observed > calibration["upper"]:
                        qualifier = "above_range"; reasons.append("above_calibration_range")
                if reasons and qualifier == "quantified":
                    qualifier = "invalid"
                product = _arithmetic(lambda: observed*volume*dilution/weighed) if not reasons else None
                if product is not None and product <= 0:
                    product = None
                if not reasons and product is None:
                    reasons.append("numeric_range_unavailable"); qualifier = "invalid"
                tablet = _arithmetic(lambda: product*mass) if product is not None and mass is not None else None
                exposure = _arithmetic(lambda: tablet*dose/ng_per_unit) if tablet is not None and dose is not None else None
                ratio = _arithmetic(lambda: exposure/limit) if exposure is not None and limit is not None else None
                comparison_reasons = list(reasons)
                if product_limit is None:
                    comparison_reasons.append("exposure_limit_conversion_unavailable")
                if ambiguous_batch:
                    comparison_reasons.append("ambiguous_batch_identifier")
                status = "held" if comparison_reasons or product is None else "outside" if product > product_limit else "within"
                output_metrics = {"product": product, "tablet": tablet, "exposure_ug": exposure if daily_unit == "µg/day" else None,
                                  "exposure_ng": exposure if daily_unit == "ng/day" else None, "ratio": ratio}
                snapshots = []
                for key, col in columns.items():
                    if col is None or key in {"sample", "solution"}:
                        continue
                    cell = _at(rows, rr, col)
                    saved = cell.get("cached") if cell.get("kind") == "formula" else cell.get("raw")
                    expected = output_metrics.get(key)
                    if cell.get("kind") not in {"blank", "blank_text", None}:
                        snapshots.append({"metric": key, "value": deepcopy(saved), "role": "formula_cache_unverified" if cell.get("kind") == "formula" else "source_reported_output",
                                          "source": _source(workbook, sheet, cell), "independent_value": expected,
                                          "independent_calculation_matches_snapshot": math.isclose(saved, expected, rel_tol=1e-8, abs_tol=1e-8) if _finite(saved) and _finite(expected) else None})
                input_sources = [_source(workbook, sheet, id_cell), _source(workbook, sheet, concentration_cell)]
                identity = [workbook.get("sha256"), name, id_cell.get("coordinate"), concentration_cell.get("coordinate")]
                item = {"id": "vcoa_trace_"+sha256(json.dumps(identity, ensure_ascii=False).encode()).hexdigest()[:20],
                        "category": category, "label": analyte, "analyte": analyte, "sample_id": sample_id or None,
                        "sample_key": sample_id.split()[0] if sample_id else None, "batch": batch,
                        "source": {"filename": workbook.get("filename", ""), "sha256": workbook.get("sha256", ""), "sheet": name},
                        "status": status, "qualifier": qualifier, "criterion": deepcopy(criterion),
                        "result": product, "unit": "ng/g", "calculation_status": "calculated" if product is not None else "held",
                        "release_status": "unconfirmed", "coa_status": "draft",
                        "sources": _dedupe([*header_sources, *input_sources, *parameter_sources, *calibration["sources"], *batch_sources]),
                        "calculation": {"basis": "source_literal_inputs; no_formula_execution", "solution_concentration": observed,
                                        "solution_unit": "ng/mL", "product_concentration": product, "product_unit": "ng/g",
                                        "amount_per_tablet": tablet, "tablet_unit": "ng/tablet", "daily_exposure": exposure,
                                        "daily_unit": daily_unit, "ratio": ratio, "calibration_range": deepcopy(calibration),
                                        "lod": lod, "loq": loq,
                                        "formula": "product_ng_g = solution_ng_mL × final_volume_mL × additional_dilution / sample_mass_g; daily_exposure = product_ng_g × tablet_mass_g × tablets_day / ng_per_daily_unit",
                                        "inputs": {key: deepcopy(field) for key, field in fields.items()}},
                        "source_snapshots": snapshots, "reasons": list(dict.fromkeys(comparison_reasons)),
                        "limitations": ["source_exposure_comparison_not_approved_specification", "method_applicability_and_release_unconfirmed"] + (["batch_not_identified"] if batch is None else [])}
                items.append(item)
                if len(items) > MAX_ITEMS:
                    return {"build": BUILD, "items": [], "source_sheets": list(dict.fromkeys(retained_sheets)),
                            "status": "resource_limit_exceeded", "scope": "trace_sample_comparison_only; no_release_approval", "partial_results_discarded": True}
    identities = {}
    for item in items:
        if item["sample_id"]:
            key = (item["source"]["sha256"], item["source"]["sheet"], item["analyte"], item["sample_id"])
            identities.setdefault(key, []).append(item)
    for group in identities.values():
        if len(group) > 1:
            for item in group:
                item["status"] = "held"
                item["reasons"] = list(dict.fromkeys([*item["reasons"], "duplicate_sample_identifier"]))
    return {"build": BUILD, "items": items, "source_sheets": list(dict.fromkeys(retained_sheets)),
            "status": "calculated" if items else "not_recognized", "scope": "trace_sample_comparison_only; no_release_approval"}


__all__ = ["BUILD", "build_trace_coa"]
