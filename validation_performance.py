"""Source-linked validation characteristics from typed workbook cells.

This is a read-only model. Literal observations are calculated independently;
Excel formulas and their unverified saved values remain separate evidence.
The model reports data and holds, never validation approval.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import math
import re
import unicodedata

PERFORMANCE_BUILD = "validation-performance-2026-12-14.2"
KINDS = ("accuracy", "precision", "robustness", "lod", "loq")
MAX_SHEETS, MAX_BLOCKS, MAX_POINTS = 20, 200, 5000


class _Limit(ValueError):
    pass


def _norm(value):
    return re.sub(r"[\s_\-:()\[\]/·]+", "", unicodedata.normalize("NFKC", str(value or "")).casefold())


def _text(cell):
    return str(cell.get("raw", "") or "").strip() if cell.get("kind") in {"text", "blank_text"} else ""


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _percent_format(cell):
    return "%" in re.sub(r'"[^\"]*"|\\.', "", str(cell.get("number_format", "")))


def _number(cell, *, percent_literal=False):
    if cell.get("merged_range"):
        return None, "merged_measurement"
    if cell.get("kind") != "number":
        return None, "formula_not_measurement" if cell.get("kind") == "formula" else "missing_or_nonliteral_measurement"
    value = cell.get("raw")
    if not _finite(value):
        return None, "nonfinite_or_nonnumeric_measurement"
    if _percent_format(cell) and not percent_literal:
        return None, "percent_basis_not_selected"
    return float(value), None


def _source(book, sheet, cell):
    return {"filename": book.get("filename", ""), "source_sha256": book.get("sha256", ""),
            "sheet": sheet["name"], **deepcopy(cell)}


def _snapshot(book, sheet, cell, label, group_id=None):
    if cell.get("kind") == "formula":
        value, role = cell.get("cached"), "formula_cache_unverified"
    else:
        value, role = cell.get("raw"), "source_literal"
    return {"label": label, "value": deepcopy(value), "role": role,
            "source": _source(book, sheet, cell), "group_id": group_id}


def _blank(cell):
    return cell.get("kind") in {None, "blank", "blank_text"} and cell.get("raw") in {None, ""}


def _at(rows, row, col):
    if 0 <= row < len(rows) and 0 <= col < len(rows[row]):
        cell = rows[row][col]
        if isinstance(cell, dict):
            return cell
    return {"kind": "blank", "raw": None, "coordinate": ""}


def _panel(kind):
    return {"kind": kind, "status": "waiting", "groups": [], "source_values": [], "holds": [], "notes": []}


def _stats(values):
    result = {"n": len(values), "mean": None, "sd": None, "rsd": None}
    if not values:
        return result
    scale = max(abs(value) for value in values)
    norm = [value / scale for value in values] if scale else [0.0] * len(values)
    mean_norm = math.fsum(norm) / len(norm)
    mean = mean_norm * scale
    result["mean"] = mean if math.isfinite(mean) else None
    if len(values) >= 2:
        sd = math.sqrt(math.fsum((value - mean_norm) ** 2 for value in norm) / (len(norm) - 1)) * scale
        result["sd"] = sd if math.isfinite(sd) else None
        if mean > 0 and math.isfinite(sd):
            rsd = (sd / mean) * 100
            result["rsd"] = rsd if math.isfinite(rsd) else None
    if len(values) == 1:
        result["value"] = values[0]
    return result


def _criterion_fields(book, sheet):
    """Only explicit, source-labelled limits; cached formulas never set limits."""
    aliases = {
        "회수율하한": "recovery_lower", "회수율하한%": "recovery_lower",
        "회수율상한": "recovery_upper", "회수율상한%": "recovery_upper",
        "최소r²": "r2_lower", "minimumr²": "r2_lower", "직선성r²하한": "r2_lower",
        "반복정밀성최대rsd%": "repeat_rsd", "중간정밀성최대rsd%": "intermediate_rsd",
        "정밀성rsd상한": "precision_rsd", "농도별독립조제수": "accuracy_n",
        "그룹별최소독립조제수": "precision_n", "완건성상대차최대": "relative_delta",
        "loq회수하한%": "loq_recovery_lower", "loq회수상한%": "loq_recovery_upper",
        "loq최대rsd%": "loq_rsd", "loq최소조제수": "loq_n",
    }
    aliases = {_norm(label): key for label, key in aliases.items()}
    fields = {}
    for row in sheet.get("rows", []):
        for ci, label_cell in enumerate(row[:-1]):
            key = aliases.get(_norm(_text(label_cell)))
            if not key:
                continue
            source_cell = row[ci+1]
            number, reason = _number(source_cell, percent_literal=True)
            if number is not None and _percent_format(source_cell):
                number *= 100
                if not _finite(number):
                    number, reason = None, "nonfinite_source_criterion"
            if number is not None and ((key == "r2_lower" and not 0 <= number <= 1) or
                                       (key.endswith("_n") and (number < 1 or number != int(number))) or
                                       (key in {"repeat_rsd", "intermediate_rsd", "precision_rsd", "loq_rsd", "relative_delta"} and number < 0)):
                reason = "invalid_source_criterion"
            field = {"value": number, "reason": reason, "label": _text(label_cell),
                     "sources": [_source(book, sheet, label_cell), _source(book, sheet, source_cell)]}
            if key in fields:
                previous = fields[key]
                field.update(value=None, reason="ambiguous_source_criterion", sources=previous["sources"]+field["sources"])
            fields[key] = field
    return fields


def _comparison(owner, metric, value, operator, *, lower=None, upper=None, unit="", label="", sources=(), value_sources=(), reason=None, point_id=None):
    """A numerical comparison, separate from review or validation approval."""
    lower = lower if _finite(lower) else None
    upper = upper if _finite(upper) else None
    criteria = owner.setdefault("criteria", [])
    criterion = {"metric": metric, "operator": operator, "lower": lower, "upper": upper,
                 "unit": unit, "label": label, "sources": deepcopy(list(sources))}
    if criterion not in criteria:
        criteria.append(criterion)
    valid_limit = ((operator == "gte" and _finite(lower)) or
                   (operator == "lte" and _finite(upper)) or
                   (operator == "between" and _finite(lower) and _finite(upper) and lower <= upper))
    status = "held"
    if not reason and _finite(value) and valid_limit:
        within = value >= lower if operator == "gte" else value <= upper if operator == "lte" else lower <= value <= upper
        status = "within" if within else "outside"
    check = {**deepcopy(criterion), "value": value if _finite(value) else None, "status": status,
             "sources": deepcopy([*sources, *value_sources]), "reason": reason or (None if status != "held" else "missing_value_or_source_criterion")}
    if point_id is not None:
        check["point_id"] = point_id
    owner.setdefault("checks", []).append(check)


def _field_check(owner, metric, value, field, operator, unit="", *, value_sources=(), point_id=None, reason=None):
    if field is None:
        return
    limit = field["value"]
    _comparison(owner, metric, value, operator, lower=limit if operator == "gte" else None,
                upper=limit if operator == "lte" else None, unit=unit, label=field["label"],
                sources=field["sources"], value_sources=value_sources, reason=field["reason"] or reason, point_id=point_id)


def attach_source_checks(book, sheet, *, panels=None, series=None):
    """Add independently calculated comparisons against this sheet's limits."""
    fields = _criterion_fields(book, sheet)
    for calibration in series or []:
        sources = [source for point in calibration.get("points", []) for source in (point["x_source"], point["y_source"]) if point.get("usable")]
        _field_check(calibration, "r2", calibration.get("regression", {}).get("r2"), fields.get("r2_lower"), "gte", value_sources=sources,
                     reason="incomplete_calibration_observations" if any(not point.get("usable") for point in calibration.get("points", [])) else None)
    for kind, panel in (panels or {}).items():
        for group in panel["groups"]:
            group.setdefault("criteria", []); group.setdefault("checks", [])
            if kind == "accuracy":
                low, high = fields.get("recovery_lower"), fields.get("recovery_upper")
                if low or high:
                    criteria_sources = [source for field in (low, high) if field for source in field["sources"]]
                    reason = (low or {}).get("reason") or (high or {}).get("reason") or ("missing_source_criterion" if not low or not high else None)
                    for point in group["points"]:
                        if point.get("planned_unused"):
                            continue
                        _comparison(group, "recovery", point["value"] if point["usable"] else None, "between",
                                    lower=low["value"] if low else None, upper=high["value"] if high else None, unit="%",
                                    label="회수율 범위", sources=criteria_sources, value_sources=point["sources"],
                                    reason=reason or (None if point["usable"] else "unusable_observation"), point_id=point["id"])
                _field_check(group, "n", group["metrics"]["n"], fields.get("accuracy_n"), "gte", "조제")
            elif kind == "precision":
                field = fields.get("intermediate_rsd" if "중간" in group["label"] else "repeat_rsd") or fields.get("precision_rsd")
                _field_check(group, "rsd", group["metrics"].get("rsd"), field, "lte", "%",
                             value_sources=[source for point in group["points"] if point["usable"] for source in point["sources"]],
                             reason="incomplete_precision_observations" if any(not point["usable"] and not point.get("planned_unused") for point in group["points"]) else None)
                _field_check(group, "n", group["metrics"]["n"], fields.get("precision_n"), "gte", "조제")
            elif kind == "loq" and any("recovery_pct" in point for point in group["points"]):
                low, high = fields.get("loq_recovery_lower"), fields.get("loq_recovery_upper")
                if low or high:
                    for point in group["points"]:
                        if point.get("planned_unused"):
                            continue
                        _comparison(group, "recovery", point.get("recovery_pct") if point["usable"] else None, "between",
                                    lower=low["value"] if low else None, upper=high["value"] if high else None, unit="%", label="LOQ 회수율 범위",
                                    sources=[source for field in (low, high) if field for source in field["sources"]], value_sources=point["sources"],
                                    reason=(low or {}).get("reason") or (high or {}).get("reason") or (None if point["usable"] else "unusable_observation"), point_id=point["id"])
                _field_check(group, "rsd", group["metrics"].get("rsd"), fields.get("loq_rsd"), "lte", "%",
                             value_sources=[source for point in group["points"] if point["usable"] for source in point["sources"]],
                             reason="incomplete_loq_observations" if any(not point["usable"] and not point.get("planned_unused") for point in group["points"]) else None)
                _field_check(group, "n", group["metrics"]["n"], fields.get("loq_n"), "gte", "조제")


def _match_source_snapshots(group, kind):
    """Expose stale saved results without using them as calculated inputs."""
    labels = {"accuracy": {"원문 회수율"}, "precision": {"원문 사용값"},
              "robustness": {"원문 절대 차이"}, "lod": {"원문 추정값"},
              "loq": {"원문 추정값", "원문 LOQ 회수율"}}
    for snapshot in group["source_values"]:
        if snapshot.get("role") != "formula_cache_unverified" or snapshot.get("label") not in labels.get(kind, set()):
            continue
        saved = snapshot.get("value")
        if not _finite(saved):
            continue
        row = re.search(r"\d+$", snapshot["source"].get("coordinate", ""))
        target = next((point for point in group["points"] if point["usable"] and row and
                       any(re.search(r"\d+$", source.get("coordinate", "")) and re.search(r"\d+$", source["coordinate"])[0] == row[0] for source in point["sources"])), None)
        expected = target.get("recovery_pct") if target and snapshot["label"] == "원문 LOQ 회수율" else target["value"] if target else group["metrics"].get("value") if snapshot["label"] == "원문 추정값" else None
        if not _finite(expected):
            continue
        comparison = saved*100 if _percent_format(snapshot["source"]) and snapshot["label"] in {"원문 회수율", "원문 LOQ 회수율"} else saved
        snapshot.update(independent_calculation_matches_snapshot=math.isclose(expected, comparison, rel_tol=1e-8, abs_tol=1e-8),
                        independent_value=expected, comparison_value=comparison)


def _mark_unused_slots(group, kind, fields):
    """Keep optional empty form slots traceable without labelling them missing."""
    if kind not in {"accuracy", "precision", "robustness", "loq"}:
        return
    # Required preparation counts have their own source-linked checks. An
    # entirely empty form row is a slot, while any partial input stays held.
    count = 4 if kind == "accuracy" else 3 if kind == "robustness" else 2
    for point in group["points"]:
        if not point["usable"] and all(_blank(source) for source in point["sources"][:count]):
            point.update(planned_unused=True, role="unused_template_slot", hold_reasons=[])
    group["holds"] = [hold for hold in group["holds"] if not any(point.get("planned_unused") and hold["sources"] == point["sources"] for point in group["points"])]


class _Review:
    def __init__(self, book):
        self.book, self.blocks, self.points = book, 0, 0

    def reserve(self, *, blocks=0, points=0):
        self.blocks += blocks
        self.points += points
        if self.blocks > MAX_BLOCKS or self.points > MAX_POINTS:
            raise _Limit("performance_resource_limit")

    def group(self, sheet, panel, anchor, label, unit, analyte, *, role="calculated"):
        self.reserve(blocks=1)
        identifier = sha256("\x1f".join(map(str, [sheet["name"], anchor, panel["kind"], label, unit, analyte, role])).encode()).hexdigest()[:20]
        group = {"id": identifier, "label": label, "analyte": analyte, "unit": unit,
                 "section": anchor, "role": role, "points": [], "metrics": _stats([]),
                 "source_values": [], "holds": [], "notes": [], "signals": []}
        panel["groups"].append(group)
        return group

    def snap(self, sheet, panel, cell, label, group=None):
        if _blank(cell):
            return
        value = _snapshot(self.book, sheet, cell, label, group["id"] if group else None)
        panel["source_values"].append(value)
        if group is not None:
            group["source_values"].append(deepcopy(value))

    def point(self, sheet, group, label, cells, value=None, *, role="calculated", reasons=(), **extra):
        self.reserve(points=1)
        reasons = list(dict.fromkeys(reason for reason in reasons if reason))
        usable = _finite(value) and not reasons
        point = {"id": f'{group["id"]}:{len(group["points"])+1}', "label": str(label)[:200],
                 "value": float(value) if _finite(value) else None, "role": role, "usable": usable,
                 "hold_reasons": reasons, "sources": [_source(self.book, sheet, cell) for cell in cells], **extra}
        group["points"].append(point)
        if reasons:
            group["holds"].append({"reason": ", ".join(reasons), "sources": deepcopy(point["sources"])})
        return point


def _find_metadata(rows):
    units, analytes, basis = [], [], None
    for row in rows:
        for col, cell in enumerate(row[:-1]):
            label = _norm(_text(cell))
            nxt = row[col + 1]
            if label in {"농도단위공통표", "농도단위", "concentrationunit", "commonconcentrationunit"}:
                units.append((_text(nxt), nxt))
            elif label in {"분석대상", "성분명", "analyte"} and _text(nxt):
                analytes.append(_text(nxt))
            if "같은응답농도단위" in label:
                basis = cell
            if "sameresponse" in label and "concentration" in label:
                basis = cell
    unit_values = {_norm(value) for value, _ in units}
    analyte_values = {_norm(value) for value in analytes}
    ambiguous = len(unit_values) > 1 or len(analyte_values) > 1
    unit, unit_cell = units[0] if len(unit_values) == 1 and units else ("", None)
    analyte = analytes[0] if len(analyte_values) == 1 and analytes else ""
    return {"unit": unit[:80] if not ambiguous else "", "unit_cell": unit_cell,
            "analyte": analyte[:200], "basis": basis, "ambiguous": ambiguous}


def _headers(row):
    headers = {}
    for col, cell in enumerate(row):
        text = _text(cell)
        unit_suffix = re.search(r"\s*[\[(]([^\])]+)[\])]\s*$", text)
        if unit_suffix and re.fullmatch(r"(?:[%％](?:p)?|(?:[µμunmk]?g|mol|mmol)\s*/\s*(?:m?l|L))", unit_suffix[1].strip(), re.IGNORECASE):
            text = text[:unit_suffix.start()]
        label = _norm(text)
        if label:
            headers.setdefault(label, []).append(col)
    return headers


def _column(headers, aliases):
    matches = [col for label, columns in headers.items() if label in aliases for col in columns]
    return matches[0] if len(matches) == 1 else None


def _is_new_section(row):
    return any(re.match(r"^\s*\d{2}\s+", _text(cell)) for cell in row)


def _is_table_header(row):
    """An explicit next table ends the preceding observation block."""
    headers = _headers(row)
    patterns = [
        ({"독립조제id", "preparationid", "independentpreparationid"}, {"첨가량", "addedamount", "added"}),
        ({"반복조제id", "repeatpreparationid", "repeatabilityid"}, {"반복정량값", "repeatresult", "repeatabilityresult"}),
        ({"중간조제id", "intermediatepreparationid"}, {"중간정량값", "intermediateresult"}),
        ({"변경조건", "changedcondition", "condition"}, {"기준결과", "baselineresult"}),
        ({"조제id", "preparationid"}, {"loq실측농도", "loqmeasuredconcentration"}),
    ]
    return any(any(label in headers for label in left) and any(label in headers for label in right) for left, right in patterns)


def _table_rows(rows, start, columns, formula_columns=()):
    """Retain planned blank slots with output formulas, stop at the next block."""
    found, formula_template = False, False
    for index in range(start + 1, len(rows)):
        row = rows[index]
        if _is_new_section(row) or _is_table_header(row):
            break
        if any(_at(rows, index, col).get("merged_range") and _text(_at(rows, index, col)) for col in columns) and not any(_at(rows, index, col).get("kind") in {"number", "formula"} for col in [*columns, *formula_columns]):
            break
        active = any(not _blank(_at(rows, index, col)) for col in columns)
        planned = any(_at(rows, index, col).get("kind") == "formula" for col in formula_columns)
        if formula_template and active and not planned and not any(_at(rows, index, col).get("kind") in {"number", "formula"} for col in columns):
            break
        if not active and not planned:
            if found:
                break
            continue
        found = True
        formula_template = formula_template or planned
        yield index


def _source_unit(header, fallback):
    text = _text(header)
    match = re.search(r"[\[(]([^\])]+)[\])]", text)
    if match and match[1].strip() not in {"공통표", "common"}:
        return match[1].strip()
    return fallback


def _hold_duplicates(groups):
    identifiers = Counter(point.get("preparation_id") for group in groups for point in group["points"] if point.get("preparation_id"))
    for group in groups:
        for point in group["points"]:
            if identifiers[point.get("preparation_id")] > 1:
                point["usable"] = False
                point["hold_reasons"].append("duplicate_preparation_id")
                group["holds"].append({"reason": "duplicate_preparation_id", "sources": deepcopy(point["sources"])})


def _finish_group(group, kind):
    values = [point["value"] for point in group["points"] if point["usable"]]
    group["metrics"] = _stats(values)
    if kind == "accuracy":
        group["metrics"]["recovery_mean"] = group["metrics"]["mean"]
    if kind == "robustness":
        group["metrics"] = {"n": len(values), "mean": None,
                            "max_abs_delta": max(values) if values else None}
    if kind in {"accuracy", "precision"} and values and (len(values) < 2 or group["metrics"]["mean"] <= 0):
        group["notes"].append("rsd_requires_two_results_and_positive_mean")
    attempted = any(source.get("kind") in {"number", "formula"} for p in group["points"] for source in p["sources"])
    group["status"] = "calculated" if values else "held" if attempted else "waiting"


def _accuracy(review, sheet, panels, rows, index, headers, meta):
    added = _column(headers, {"첨가량", "첨가", "addedamount", "added"})
    baseline = _column(headers, {"기저량", "원검액", "baselineamount", "baseline"})
    measured = _column(headers, {"측정총량", "첨가검액", "measuredtotal", "measuredamount"})
    prep = _column(headers, {"독립조제id", "첨가수준조제", "preparationid", "independentpreparationid"})
    level = _column(headers, {"농도그룹", "level", "concentrationgroup"})
    recovery = _column(headers, {"회수율%", "회수율", "recovery%", "recovery"})
    if None in {added, baseline, measured, prep}:
        return False
    panel, groups = panels["accuracy"], {}
    units = [_source_unit(rows[index][col], meta["unit"]) for col in (added, baseline, measured)]
    unit_ok = bool(units[0]) and len({_norm(unit) for unit in units}) == 1
    for row_index in _table_rows(rows, index, [prep, added, baseline, measured], [recovery] if recovery is not None else []):
        cells = [_at(rows, row_index, col) for col in (prep, added, baseline, measured)]
        label = _text(_at(rows, row_index, level)) if level is not None else _text(cells[0]).split(" / ", 1)[0] if "첨가수준조제" in headers else "정확성"
        label = label or "농도 그룹 미기재"
        if label not in groups:
            groups[label] = review.group(sheet, panel, f'accuracy:{index+1}', label, "%", meta["analyte"] or sheet["name"])
        group = groups[label]
        values, reasons = zip(*[_number(cell) for cell in cells[1:]])
        reasons = list(reasons)
        if meta["ambiguous"]:
            reasons.append("ambiguous_unit_or_analyte_context")
        if not unit_ok:
            reasons.append("missing_or_incompatible_units")
        prep_id = _text(cells[0])
        if not prep_id:
            reasons.append("missing_preparation_id")
        value = None
        if all(value is not None for value in values):
            a, b, m = values
            if a <= 0 or b < 0 or m < 0:
                reasons.append("invalid_recovery_inputs")
            else:
                value = 100 * ((m - b) / a)
                if not math.isfinite(value):
                    reasons.append("nonfinite_calculation")
                    value = None
        if meta["unit_cell"] is not None:
            cells.append(meta["unit_cell"])
        review.point(sheet, group, prep_id or str(row_index+1), cells, value, reasons=reasons, preparation_id=prep_id)
        if recovery is not None:
            review.snap(sheet, panel, _at(rows, row_index, recovery), "원문 회수율", group)
    _hold_duplicates(list(groups.values()))
    for group in groups.values():
        _finish_group(group, "accuracy")
    return True


def _vertical_rows(rows, index, prep, measurements):
    """An explicit ID column bounds a vertical table before its summary rows."""
    candidates = []
    for ri in range(index+1, len(rows)):
        if _is_new_section(rows[ri]):
            break
        identifier = _text(_at(rows, ri, prep))
        if any(token in _norm(identifier) for token in ("rsd", "실측", "종합", "평균", "판정", "기울기", "하한", "상한")):
            break
        candidates.append(ri)
    # Empty interior observations cannot truncate the later preparations.
    # Only entirely empty trailing form space before the next block is omitted.
    while candidates and all(_blank(_at(rows, candidates[-1], ci)) for ci in [prep, *measurements]):
        candidates.pop()
    yield from candidates


def _day_precision(review, sheet, panels, rows, index, headers, meta):
    prep = _column(headers, {"독립조제", "independentpreparation"})
    unit_col = _column(headers, {"단위", "unit"})
    days = [(cols[0], _text(rows[index][cols[0]])) for label, cols in headers.items()
            if re.fullmatch(r"일자\d+담당.+", label) and len(cols) == 1]
    if prep is None or unit_col is None or len(days) < 2:
        return False
    panel = panels["precision"]
    records = list(_vertical_rows(rows, index, prep, [ci for ci, _ in days]))
    day_groups, pool_groups = {}, {}
    for ri in records:
        id_cell, unit_cell = _at(rows, ri, prep), _at(rows, ri, unit_col)
        unit = _text(unit_cell)
        for ci, condition in days:
            key = (condition, unit)
            if key not in day_groups:
                day_groups[key] = review.group(sheet, panel, f'precision-days:{index+1}', "반복정밀성 "+condition, unit, meta["analyte"] or sheet["name"])
            value_cell = _at(rows, ri, ci)
            value, reason = _number(value_cell)
            reasons = [reason] + (["missing_unit"] if not unit else [])
            if meta["ambiguous"]:
                reasons.append("ambiguous_unit_or_analyte_context")
            if not _text(id_cell):
                reasons.append("missing_preparation_id")
            prep_id = condition+" / "+_text(id_cell)
            review.point(sheet, day_groups[key], _text(id_cell), [id_cell, value_cell, unit_cell, rows[index][ci]], value,
                         role="source_literal", reasons=reasons, preparation_id=prep_id, condition=condition)
            if unit not in pool_groups:
                pool_groups[unit] = review.group(sheet, panel, f'precision-days-pooled:{index+1}', "실험실 내 정밀성 통합", unit, meta["analyte"] or sheet["name"])
                pool_groups[unit]["notes"].append("pooled_day_results_are_not_independent_new_preparations")
            review.point(sheet, pool_groups[unit], prep_id, [id_cell, value_cell, unit_cell, rows[index][ci]], value,
                         role="source_literal", reasons=reasons, preparation_id=prep_id, condition=condition)
    for group in [*day_groups.values(), *pool_groups.values()]:
        _hold_duplicates([group]); _finish_group(group, "precision")
    created = [*day_groups.values(), *pool_groups.values()]
    created_ids = {group["id"] for group in created}
    panel["groups"] = [group for group in panel["groups"] if group["id"] not in created_ids]+created
    return True


def _relative_robustness(review, sheet, panels, rows, index, headers, meta):
    condition = _column(headers, {"조건", "condition"})
    result = _column(headers, {"정량값", "quantifiedresult"})
    if condition is None or result is None or not any("기준대비절대편차" == label for label in headers):
        return False
    records = list(_vertical_rows(rows, index, condition, [result]))
    baselines = [ri for ri in records if _norm(_text(_at(rows, ri, condition))) in {"기준조건", "baselinecondition"}]
    if len(baselines) != 1:
        return False
    baseline_cell = _at(rows, baselines[0], result)
    baseline, baseline_reason = _number(baseline_cell)
    unit = _source_unit(rows[index][result], "")
    group = review.group(sheet, panels["robustness"], f'robustness-relative:{index+1}', "기준 대비 상대 변화", "%", meta["analyte"] or sheet["name"])
    group["notes"].append("relative_change_percent_not_absolute_concentration_difference")
    field = _criterion_fields(review.book, sheet).get("relative_delta")
    for ri in records:
        if ri == baselines[0]:
            continue
        changed_cell = _at(rows, ri, result)
        changed, reason = _number(changed_cell)
        reasons = [baseline_reason, reason]
        if meta["ambiguous"]:
            reasons.append("ambiguous_unit_or_analyte_context")
        if not unit:
            reasons.append("missing_unit")
        if baseline is not None and baseline <= 0:
            reasons.append("positive_baseline_required")
        delta = 100 * (changed / baseline - 1) if changed is not None and baseline is not None and baseline > 0 else None
        if delta is not None and not _finite(delta):
            reasons.append("nonfinite_calculation")
        point = review.point(sheet, group, _text(_at(rows, ri, condition)), [_at(rows, ri, condition), baseline_cell, changed_cell, rows[index][result]],
                             abs(delta) if _finite(delta) else None, reasons=reasons, baseline=baseline, modified=changed,
                             delta=delta if _finite(delta) else None, absolute_delta=abs(delta) if _finite(delta) else None)
        _field_check(group, "absolute_relative_delta", point["value"] if point["usable"] else None, field, "lte", "%", value_sources=point["sources"], point_id=point["id"])
    _finish_group(group, "robustness")
    return True


def _labelled_value(book, sheet, aliases):
    found = []
    for row in sheet.get("rows", []):
        for ci, label_cell in enumerate(row[:-1]):
            label = _norm(_text(label_cell))
            if label in aliases:
                value_cell = row[ci+1]
                value, reason = _number(value_cell, percent_literal=True)
                found.append({"value": value, "reason": reason, "cell": value_cell, "label_cell": label_cell,
                              "sources": [_source(book, sheet, label_cell), _source(book, sheet, value_cell)]})
    if len(found) != 1:
        return None
    return found[0]


def _signal_limits(review, sheet, panels, rows, index, headers, meta):
    prep = _column(headers, {"독립조제", "independentpreparation"})
    lod_sn = _column(headers, {"lod에서sn"})
    loq_sn = _column(headers, {"loq에서sn"})
    quantified = _column(headers, {"loq역산"})
    if None in {prep, lod_sn, loq_sn, quantified}:
        return False
    unit = _source_unit(rows[index][quantified], "")
    records = list(_vertical_rows(rows, index, prep, [lod_sn, loq_sn, quantified]))
    fields = _criterion_fields(review.book, sheet)
    targets = {kind: _labelled_value(review.book, sheet, {_norm(f"실측 {kind.upper()} 시험 농도 ({unit})")}) for kind in ("lod", "loq")}
    for kind, sn_column in (("lod", lod_sn), ("loq", loq_sn)):
        target = targets[kind]
        group = review.group(sheet, panels[kind], f'{kind}-sn:{index+1}', "실측 시험 농도와 S/N", unit, meta["analyte"] or sheet["name"], role="confirmed")
        signals, sources, reasons = [], [], []
        if meta["ambiguous"]:
            reasons.append("ambiguous_unit_or_analyte_context")
        identifiers = []
        for ri in records:
            sn_cell, id_cell = _at(rows, ri, sn_column), _at(rows, ri, prep)
            value, reason = _number(sn_cell)
            identifiers.append(_text(id_cell))
            sources += [_source(review.book, sheet, id_cell), _source(review.book, sheet, sn_cell)]
            if reason:
                reasons.append(reason)
            elif value < 0:
                reasons.append("negative_signal_to_noise")
            else:
                signals.append(value)
            if not _text(id_cell):
                reasons.append("missing_preparation_id")
        if len(set(identifiers)) != len(identifiers):
            reasons.append("duplicate_preparation_id")
        if not records:
            reasons.append("missing_signal_to_noise_records")
        if not unit:
            reasons.append("missing_unit")
        if not target or target["reason"] or target["value"] is None or target["value"] <= 0:
            reasons.append("missing_positive_test_concentration")
        target_cells = [target["label_cell"], target["cell"]] if target else [rows[index][sn_column]]
        point = review.point(sheet, group, kind.upper()+" 시험 농도", target_cells,
                             target["value"] if target else None, role="confirmed", reasons=reasons)
        point["sources"] += deepcopy(sources)
        group["signal_to_noise"] = [{"value": _number(_at(rows, ri, sn_column))[0],
                                     "source": _source(review.book, sheet, _at(rows, ri, sn_column)),
                                     "preparation_id": _text(_at(rows, ri, prep))} for ri in records]
        _finish_group(group, kind)
        group["metrics"]["min_signal_to_noise"] = min(signals) if signals else None
        group["notes"].append("source_test_concentration_and_signal_to_noise_not_validation_approval")
        limits = []
        for row in rows:
            for cell in row:
                text = _text(cell)
                match = re.search(r"\b"+kind+r"\s*확인.*?S\s*/\s*N\s*(?:≥|>=)\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE)
                if match:
                    limits.append((float(match[1]), cell))
        if len(limits) == 1:
            _comparison(group, "min_signal_to_noise", min(signals) if signals and not reasons else None, "gte",
                        lower=limits[0][0], unit="S/N", label=kind.upper()+" S/N 하한",
                        sources=[_source(review.book, sheet, limits[0][1])], value_sources=sources,
                        reason=", ".join(dict.fromkeys(reasons)) or None)
    loq_target = targets["loq"]
    group = review.group(sheet, panels["loq"], f'loq-sn-preparations:{index+1}', "LOQ 확인 조제", unit, meta["analyte"] or sheet["name"], role="confirmed")
    low, high = fields.get("recovery_lower"), fields.get("recovery_upper")
    for ri in records:
        id_cell, value_cell = _at(rows, ri, prep), _at(rows, ri, quantified)
        value, reason = _number(value_cell)
        reasons = [reason]
        if meta["ambiguous"]:
            reasons.append("ambiguous_unit_or_analyte_context")
        if value is not None and value < 0:
            reasons.append("negative_concentration")
        if not _text(id_cell):
            reasons.append("missing_preparation_id")
        if not unit:
            reasons.append("missing_unit")
        recovery = 100*value/loq_target["value"] if loq_target and loq_target["value"] is not None and loq_target["value"] > 0 and value is not None else None
        if recovery is not None and not _finite(recovery):
            recovery = None
            reasons.append("nonfinite_calculation")
        point = review.point(sheet, group, _text(id_cell), [id_cell, value_cell, rows[index][quantified]], value,
                             role="confirmed", reasons=reasons, preparation_id=_text(id_cell), recovery_pct=recovery)
        if low and high:
            _comparison(group, "recovery", recovery if point["usable"] else None, "between", lower=low["value"], upper=high["value"], unit="%", label="LOQ 회수율 범위",
                        sources=[*low["sources"], *high["sources"]], value_sources=point["sources"]+(loq_target["sources"] if loq_target else []),
                        reason=low["reason"] or high["reason"] or (None if loq_target and not loq_target["reason"] else "missing_loq_target"), point_id=point["id"])
    _hold_duplicates([group]); _finish_group(group, "loq")
    recoveries = [point["recovery_pct"] for point in group["points"] if point["usable"] and _finite(point.get("recovery_pct"))]
    group["metrics"]["recovery_mean"] = _stats(recoveries)["mean"]
    _field_check(group, "rsd", group["metrics"].get("rsd"), fields.get("precision_rsd"), "lte", "%",
                 value_sources=[source for point in group["points"] if point["usable"] for source in point["sources"]])
    return True


def _precision(review, sheet, panels, rows, index, headers, meta):
    lanes = []
    for label, id_alias, value_alias in [
        ("반복정밀성", {"반복조제id", "repeatpreparationid", "repeatabilityid"}, {"반복정량값", "repeatresult", "repeatabilityresult"}),
        ("중간정밀성", {"중간조제id", "intermediatepreparationid"}, {"중간정량값", "intermediateresult"})]:
        pid, value = _column(headers, id_alias), _column(headers, value_alias)
        if pid is not None and value is not None:
            lanes.append((label, pid, value))
    if not lanes:
        return False
    condition = _column(headers, {"시험자·일자·장비id", "시험자일자장비id", "analystdayinstrumentid", "condition"})
    groups, panel = {}, panels["precision"]
    for row_index in _table_rows(rows, index, [col for _, pid, val in lanes for col in (pid, val)], [val+1 for _, _, val in lanes]):
        for label, pid, val in lanes:
            condition_cell = _at(rows, row_index, condition) if condition is not None else None
            detail = _text(condition_cell) if label == "중간정밀성" and condition_cell else ""
            subgroup = label
            if subgroup not in groups:
                groups[subgroup] = review.group(sheet, panel, f'precision:{index+1}', subgroup, _source_unit(rows[index][val], meta["unit"]), meta["analyte"] or sheet["name"])
            group = groups[subgroup]
            id_cell, value_cell = _at(rows, row_index, pid), _at(rows, row_index, val)
            value, reason = _number(value_cell)
            prep_id = _text(id_cell)
            reasons = [reason]
            if meta["ambiguous"]:
                reasons.append("ambiguous_unit_or_analyte_context")
            if not prep_id:
                reasons.append("missing_preparation_id")
            if not group["unit"]:
                reasons.append("missing_unit")
            if label == "중간정밀성" and condition is not None and not detail:
                reasons.append("missing_intermediate_condition")
            cells = [id_cell, value_cell]
            if condition_cell:
                cells.append(condition_cell)
            if meta["unit_cell"] is not None:
                cells.append(meta["unit_cell"])
            review.point(sheet, group, prep_id or str(row_index+1), cells, value, role="source_literal", reasons=reasons, preparation_id=prep_id, condition=detail)
            review.snap(sheet, panel, _at(rows, row_index, val+1), "원문 사용값", group)
    _hold_duplicates(list(groups.values()))
    for group in groups.values():
        _finish_group(group, "precision")
    return True


def _robustness(review, sheet, panels, rows, index, headers, meta):
    condition = _column(headers, {"변경조건", "changedcondition", "condition"})
    baseline = _column(headers, {"기준결과", "baselineresult"})
    modified = _column(headers, {"변경결과", "modifiedresult"})
    delta = _column(headers, {"절대차이", "absolutedifference"})
    unit_col = _column(headers, {"단위원자료id", "unitsourceid", "unit"})
    if None in {condition, baseline, modified}:
        return False
    panel, groups = panels["robustness"], {}
    for row_index in _table_rows(rows, index, [condition, baseline, modified], [delta] if delta is not None else []):
        cells = [_at(rows, row_index, col) for col in (condition, baseline, modified)]
        unit_cell = _at(rows, row_index, unit_col) if unit_col is not None else None
        unit = _text(unit_cell).split(" / ", 1)[0].strip() if unit_cell else ""
        if not unit and unit_col is None:
            units = [_source_unit(rows[index][col], "") for col in (baseline, modified)]
            unit = units[0] if units[0] and _norm(units[0]) == _norm(units[1]) else ""
        if unit not in groups:
            groups[unit] = review.group(sheet, panel, f'robustness:{index+1}', "방법 조건별 완건성", unit, meta["analyte"] or sheet["name"])
        group = groups[unit]
        b, br = _number(cells[1]); m, mr = _number(cells[2])
        reasons = [br, mr]
        if meta["ambiguous"]:
            reasons.append("ambiguous_unit_or_analyte_context")
        label = _text(cells[0])
        if not label:
            reasons.append("missing_condition_label")
        if not unit:
            reasons.append("missing_or_incompatible_units")
        difference = m-b if b is not None and m is not None else None
        absolute = abs(difference) if _finite(difference) else None
        if difference is not None and absolute is None:
            reasons.append("nonfinite_calculation")
        if unit_cell:
            cells.append(unit_cell)
        point = review.point(sheet, group, label or str(row_index+1), cells, absolute, reasons=reasons,
                     baseline=b, modified=m, delta=difference if _finite(difference) else None, absolute_delta=absolute)
        if delta is not None:
            review.snap(sheet, panel, _at(rows, row_index, delta), "원문 절대 차이", group)
            review.snap(sheet, panel, _at(rows, row_index, delta+1), "원문 허용 차이", group)
            review.snap(sheet, panel, _at(rows, row_index, delta+2), "원문 차이 확인", group)
            limit_cell = _at(rows, row_index, delta+1)
            upper, limit_reason = _number(limit_cell)
            if not _blank(limit_cell):
                _comparison(group, "absolute_delta", absolute if point["usable"] else None, "lte", upper=upper, unit=unit,
                            label="허용 차이", sources=[_source(review.book, sheet, rows[index][delta+1]), _source(review.book, sheet, limit_cell)],
                            value_sources=point["sources"], reason=limit_reason or ("negative_source_criterion" if upper is not None and upper < 0 else None), point_id=point["id"])
    for group in groups.values():
        _finish_group(group, "robustness")
        group["notes"].append("absolute_change_from_explicit_baseline")
    return True


def _limits(review, sheet, panels, rows, meta):
    fields, derivations, na, duplicates = {}, {}, [], []
    aliases = {"σ응답단위": "sigma", "sigma응답단위": "sigma", "sigmaresponseunit": "sigma",
               "σ근거출처": "sigma_source", "sigma근거출처": "sigma_source", "sigmasource": "sigma_source",
               "한계평가기울기s": "slope", "limitslope": "slope", "lod추정": "lod_estimate", "loq추정": "loq_estimate",
               "실험확인lod": "lod_confirmed", "실험확인loq": "loq_confirmed",
               "보고수준최소요구농도": "reporting",
               "reportinglevel": "reporting", "보고기준농도": "reporting", "최저요구정량농도": "reporting"}
    # Recognize a labelled vertical limit block. Its values are never taken from
    # generic regression summary cells or formula caches.
    for ri, row in enumerate(rows):
        for ci, cell in enumerate(row):
            text, label = _text(cell), _norm(_text(cell))
            if label in {"lodloq비대상", "lodloqnotapplicable"}:
                na.append(cell)
            name = aliases.get(label)
            if name:
                if name in fields:
                    duplicates += [fields[name][3], cell]
                fields[name] = (ri, ci, _at(rows, ri, ci+1), cell)
                if name.endswith("estimate"):
                    derivations[name] = next((candidate for candidate in row[ci+2:] if "σ" in _text(candidate) or "sigma" in _text(candidate).casefold()), None)
            if ("보고수준" in label or "reportingthreshold" in label) and "검토" not in label:
                fields["reporting"] = (ri, ci, _at(rows, ri, ci+1), cell)
    if not fields and not na:
        return False
    if duplicates or meta["ambiguous"]:
        reason = "ambiguous_limit_blocks" if duplicates else "ambiguous_unit_or_analyte_context"
        for key in ("lod", "loq"):
            panel = panels[key]
            panel["status"] = "held"
            for cell in duplicates:
                review.snap(sheet, panel, cell, "중복 한계 항목")
            panel["holds"].append({"reason": reason, "sources": [_source(review.book, sheet, cell) for cell in duplicates]})
        return True
    unit, analyte = meta["unit"], meta["analyte"] or sheet["name"]
    if na:
        contradictory = any(_number(fields[name][2])[0] is not None for name in ("lod_confirmed", "loq_confirmed", "lod_estimate", "loq_estimate") if name in fields)
        for key in ("lod", "loq"):
            panel = panels[key]
            for cell in na:
                review.snap(sheet, panel, cell, "원문 적용 범위")
            panel["status"] = "held" if contradictory else "not_applicable"
            if contradictory:
                panel["holds"].append({"reason": "conflicting_limit_applicability", "sources": [_source(review.book, sheet, cell) for cell in na]})
        return True
    for kind, coefficient in (("lod", 3.3), ("loq", 10.0)):
        panel = panels[kind]
        estimate = fields.get(kind+"_estimate")
        confirmed = fields.get(kind+"_confirmed")
        reporting = fields.get("reporting")
        if estimate:
            group = review.group(sheet, panel, f'{kind}:{estimate[0]+1}', "σ / S 추정", unit, analyte, role="estimated")
            sigma = fields.get("sigma"); slope = fields.get("slope"); sigma_source = fields.get("sigma_source")
            value, reasons, cells = None, [], [estimate[3]]
            if sigma and slope:
                sig, sr = _number(sigma[2]); sl, lr = _number(slope[2]); reasons += [sr, lr]
                cells += [sigma[2], slope[2]]
                if sig is not None and sig <= 0:
                    reasons.append("positive_sigma_required")
                if sl is not None and sl <= 0:
                    reasons.append("positive_slope_required")
                if sig is not None and sl is not None and sig > 0 and sl > 0:
                    value = coefficient * (sig / sl)
                    if not math.isfinite(value):
                        value = None; reasons.append("nonfinite_calculation")
            else:
                reasons.append("missing_explicit_sigma_or_limit_slope")
            if sigma_source and _text(sigma_source[2]):
                cells.append(sigma_source[2])
            else:
                reasons.append("missing_sigma_source")
            derivation = derivations.get(kind+"_estimate")
            expression = _norm(_text(derivation)) if derivation else ""
            if not (format(coefficient, "g") in expression and ("σ" in expression or "sigma" in expression) and "s" in expression):
                reasons.append("missing_explicit_limit_derivation")
            elif derivation:
                cells.append(derivation)
            if not meta["basis"]:
                reasons.append("response_concentration_basis_not_confirmed")
            else:
                cells.append(meta["basis"])
            if not unit:
                reasons.append("missing_unit")
            elif meta["unit_cell"]:
                cells.append(meta["unit_cell"])
            review.point(sheet, group, "3.3σ/S" if kind == "lod" else "10σ/S", cells, value, role="estimated", reasons=reasons)
            review.snap(sheet, panel, estimate[2], "원문 추정값", group)
            group["notes"].append("estimated_limit_requires_experimental_confirmation")
            _finish_group(group, kind)
        if confirmed:
            group = review.group(sheet, panel, f'{kind}:{confirmed[0]+1}', "원문 실험 확인", unit, analyte, role="confirmed")
            value, reason = _number(confirmed[2])
            evidence = _at(rows, confirmed[0], confirmed[1]+2)
            reasons = [reason]
            if value is not None and value < 0:
                reasons.append("negative_limit")
            if not unit:
                reasons.append("missing_unit")
            if not _text(evidence):
                reasons.append("missing_confirmation_record")
            cells = [confirmed[2], evidence, confirmed[3]]
            if meta["unit_cell"]:
                cells.append(meta["unit_cell"])
            review.point(sheet, group, "원문 실험 확인 "+kind.upper(), cells, value, role="confirmed", reasons=reasons)
            review.snap(sheet, panel, confirmed[2], "원문 실험 확인값", group)
            _finish_group(group, kind)
            group["notes"].append("source_reported_confirmation_not_approval")
        if reporting:
            threshold, reason = _number(reporting[2])
            if threshold is not None and threshold >= 0 and unit and not reason:
                for group in panel["groups"]:
                    group["metrics"]["reporting_level"] = threshold
                    reference_label = _text(reporting[3])
                    reference_kind = "minimum_quantitation_concentration" if _norm(reference_label) == "최저요구정량농도" else "reporting_level"
                    group["metrics"]["reference_label"] = reference_label
                    group["metrics"]["reference_kind"] = reference_kind
                    group["reporting_source"] = _source(review.book, sheet, reporting[2])
                    group["reference_label_source"] = _source(review.book, sheet, reporting[3])
                    review.snap(sheet, panel, reporting[2], reference_label, group)
                    if kind == "loq" and group["role"] == "confirmed":
                        _comparison(group, "loq", group["metrics"].get("value"), "lte", upper=threshold, unit=unit, label=reference_label,
                                    sources=[_source(review.book, sheet, reporting[3]), _source(review.book, sheet, reporting[2])],
                                    value_sources=[source for point in group["points"] if point["usable"] for source in point["sources"]])
                    if kind == "loq" and group["role"] == "confirmed" and group["metrics"].get("value") is not None and group["metrics"]["value"] > threshold:
                        group["signals"].append({"code": "confirmed_loq_above_quantitation_requirement" if reference_kind == "minimum_quantitation_concentration" else "confirmed_loq_above_reporting", "value": group["metrics"]["value"], "reference": threshold,
                                                 "unit": unit, "sources": [deepcopy(group["points"][0]["sources"][0]), _source(review.book, sheet, reporting[2])]})
    # Explicit LOQ confirmation preparations are their own group, not a pool
    # with the estimate or the source-reported target concentration.
    target = fields.get("loq_confirmed")
    target_value, target_reason = _number(target[2]) if target else (None, "missing_confirmed_loq_target")
    for ri, row in enumerate(rows):
        h = _headers(row)
        prep = _column(h, {"조제id", "preparationid"})
        value_col = _column(h, {"loq실측농도", "loqmeasuredconcentration"})
        if prep is None or value_col is None:
            continue
        panel = panels["loq"]
        group = review.group(sheet, panel, f'loq-confirmation:{ri+1}', "LOQ 확인 조제", unit, analyte, role="confirmed")
        recovery = _column(h, {"회수율%", "회수율", "recovery%"})
        evidence_col = _column(h, {"검토근거기록id", "evidenceid", "recordid"})
        for rr in _table_rows(rows, ri, [prep, value_col], [recovery] if recovery is not None else []):
            id_cell, value_cell = _at(rows, rr, prep), _at(rows, rr, value_col)
            value, reason = _number(value_cell)
            prep_id = _text(id_cell)
            reasons = [reason]
            if not prep_id:
                reasons.append("missing_preparation_id")
            if not unit:
                reasons.append("missing_unit")
            if value is not None and value < 0:
                reasons.append("negative_concentration")
            cells = [id_cell, value_cell]
            if meta["unit_cell"]:
                cells.append(meta["unit_cell"])
            if evidence_col is not None:
                evidence = _at(rows, rr, evidence_col); cells.append(evidence)
                if not _text(evidence):
                    reasons.append("missing_confirmation_record")
            recovery_pct = None
            if target_value is not None and target_value > 0 and not target_reason and value is not None:
                recovery_pct = 100 * (value / target_value)
                if not math.isfinite(recovery_pct):
                    recovery_pct = None
                cells.append(target[2])
            review.point(sheet, group, prep_id or str(rr+1), cells, value, role="confirmed", reasons=reasons,
                         preparation_id=prep_id, recovery_pct=recovery_pct)
            if recovery is not None:
                review.snap(sheet, panel, _at(rows, rr, recovery), "원문 LOQ 회수율", group)
        _hold_duplicates([group]); _finish_group(group, "loq")
        recoveries = [p["recovery_pct"] for p in group["points"] if p["usable"] and _finite(p.get("recovery_pct"))]
        group["metrics"]["recovery_mean"] = _stats(recoveries)["mean"]
        group["notes"].append("loq_confirmation_preparations_separate_from_limit_estimate")
    return True


def build_performance_review(workbook):
    """Build bounded, nonmutating quantitative panels from a typed workbook.

    Recognizes explicit validation table headers rather than worksheet position.
    Missing inputs, units, preparation IDs and formulas stay visible as holds.
    """
    result = {"build": PERFORMANCE_BUILD, "status": "ready", "source": {"filename": workbook.get("filename", ""), "sha256": workbook.get("sha256", "")}, "sheets": []}
    review = _Review(workbook)
    try:
        sheets = workbook.get("sheets", [])
        if not isinstance(sheets, list) or len(sheets) > MAX_SHEETS:
            raise _Limit("performance_resource_limit")
        total = 0
        for sheet in sheets:
            rows = sheet.get("rows", [])
            if not isinstance(rows, list) or len(rows) > 2000 or any(not isinstance(row, list) or len(row) > 64 for row in rows):
                raise _Limit("performance_resource_limit")
            total += sum(len(row) for row in rows)
            if total > 60000:
                raise _Limit("performance_resource_limit")
            panels = {key: _panel(key) for key in KINDS}
            meta, recognized = _find_metadata(rows), False
            for ri, row in enumerate(rows):
                headers = _headers(row)
                recognized = _accuracy(review, sheet, panels, rows, ri, headers, meta) or recognized
                recognized = _precision(review, sheet, panels, rows, ri, headers, meta) or recognized
                recognized = _robustness(review, sheet, panels, rows, ri, headers, meta) or recognized
                recognized = _day_precision(review, sheet, panels, rows, ri, headers, meta) or recognized
                recognized = _relative_robustness(review, sheet, panels, rows, ri, headers, meta) or recognized
                recognized = _signal_limits(review, sheet, panels, rows, ri, headers, meta) or recognized
                for ci, cell in enumerate(row[:-1]):
                    if _norm(_text(cell)) in {"완건성", "robustness"}:
                        for source in row[ci+1:ci+4]:
                            review.snap(sheet, panels["robustness"], source, "원문 완건성 기록")
            recognized = _limits(review, sheet, panels, rows, meta) or recognized
            if not recognized:
                continue
            fields = _criterion_fields(workbook, sheet)
            for kind, panel in panels.items():
                for group in panel["groups"]:
                    _mark_unused_slots(group, kind, fields)
                    _match_source_snapshots(group, kind)
            attach_source_checks(workbook, sheet, panels=panels)
            for panel in panels.values():
                if panel["status"] in {"not_applicable", "held"}:
                    continue
                usable = any(point["usable"] for group in panel["groups"] for point in group["points"])
                if usable:
                    panel["status"] = "calculated"
                elif any(group.get("status") == "held" for group in panel["groups"]):
                    panel["status"] = "held"
                elif any(value.get("value") not in {None, ""} for value in panel["source_values"]):
                    panel["status"] = "source_only"
                panel["holds"] += [deepcopy(hold) for group in panel["groups"] for hold in group["holds"]]
            result["sheets"].append({"name": sheet["name"], "panels": panels})
    except _Limit:
        result.update(status="resource_limit_exceeded", sheets=[])
    return result
