"""Conservative, same-row CTD table evidence; no release/approval decisions.

Only explicit tab/pipe or aligned-space tables are recognized. Numeric comparison requires an
explicit matching unit and reporting basis on both sides (or a shared column /
test declaration). Censored, missing and qualitative results stay unassessed.
"""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
import math
import re
import unicodedata

MAX_ENTRIES = 1000
MAX_SECTIONS = 2000
MAX_SECTION_CHARS = 300000
MAX_CELL_CHARS = 4000
_NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"
_BASIS_PATTERNS = {
    "dry": r"\b(?:on\s+(?:a\s+|the\s+)?)?(?:dry|dried)(?:\s+substance)?(?:\s+basis)?\b|건조물(?:\s*기준)?",
    "as_is": r"\b(?:on\s+(?:an?\s+|the\s+)?)?as[ -]?(?:is|received)(?:\s+basis)?\b|현물(?:\s*기준)?",
    "label": r"\b(?:(?:of|relative\s+to|on\s+the)\s+)?label\s*claim(?:\s*basis)?\b|표시량\s*(?:대비|기준|에\s*대하여|에\s*대한)?",
    "anhydrous": r"\b(?:on\s+(?:an?\s+|the\s+)?)?anhydrous(?:\s+basis)?\b|무수물(?:\s*기준)?",
}
_BASIS = {key: re.compile(value, re.I) for key, value in _BASIS_PATTERNS.items()}
_UNIT = re.compile(r"%\s*(?:w\s*/\s*w|w\s*/\s*v|v\s*/\s*v)|%|(?<![\w])(?:[numµμ]?g\s*/\s*(?:mL|L|g)|ppm|ppb|mL|mg|µg|μg|ug|ng|pH)(?![\w])", re.I)
_ALIASES = {
    "test": {"test", "testitem", "parameter", "parameters", "parameterstested", "testparameter", "시험항목", "시험", "항목"},
    "criterion": {"acceptancecriteria", "acceptancecriterion", "specification", "specifications", "기준", "규격", "허용기준"},
    "result": {"result", "results", "testresult", "testresults", "결과", "시험결과", "측정결과"},
    "batch": {"batch", "batchno", "batchnumber", "lot", "lotno", "제조번호", "배치", "배치번호", "로트번호"},
    "unit": {"unit", "units", "단위"},
    "basis": {"basis", "reportingbasis", "보고기준", "환산기준", "산출기준"},
}
_BATCH = re.compile(r"(?:\bbatch|\blot|배치|로트)\s*(?:number|no\.?|번호)?\s*[:#-]?\s*([\w][\w./-]*)", re.I)


def _text(value) -> str:
    return "" if value is None else str(value)


def _norm(value) -> str:
    return re.sub(r"[\s.:_-]+", "", unicodedata.normalize("NFC", _text(value)).casefold())


def _units(text: str) -> set[str]:
    return {re.sub(r"\s+", "", match.group()).replace("µ", "u").replace("μ", "u").casefold()
            for match in _UNIT.finditer(text)}


def _bases(text: str) -> set[str]:
    return {key for key, expression in _BASIS.items() if expression.search(text)}


def _without_declarations(text: str) -> str:
    text = _UNIT.sub("", text)
    for expression in _BASIS.values():
        text = expression.sub("", text)
    return re.sub(r"[()\[\]{}]", "", text).strip()


def _split(line: str):
    separator = "\t" if "\t" in line else "|" if "|" in line else None
    if separator is None:
        # Layout-mode PDF text retains column alignment as ASCII spaces. A
        # single space remains prose; missing cells are never filled by width.
        cells = re.split(r" {2,}", line.strip())
        return cells if len(cells) >= 2 else None
    cells = line.split(separator)
    if separator == "|":
        outer = not cells[0].strip()
        if outer:
            cells.pop(0)
        if outer and cells and not cells[-1].strip():
            cells.pop()
    return [cell.strip() for cell in cells]


def _batch_label(text: str) -> str:
    found = _BATCH.search(text)
    return found.group(1).strip() if found else ""


def _separator(line: str) -> str:
    return "tab" if "\t" in line else "pipe" if "|" in line else "space"


def _layout_continuation(lines: list[str], index: int, column_count: int) -> bool:
    """Do not promote a numeric prefix followed by an indented wrapped cell."""
    if index + 1 >= len(lines):
        return False
    following = lines[index + 1].rstrip("\r\n")
    if not following.strip() or not re.match(r" {2,}\S", following):
        return False
    cells = _split(following)
    return not cells or len(cells) != column_count


def _header(cells: list[str]):
    roles = {key: [] for key in _ALIASES}
    result_batches = {}
    for index, raw in enumerate(cells):
        clean = _without_declarations(raw)
        key = _norm(clean)
        matched = next((role for role, aliases in _ALIASES.items() if key in aliases), None)
        if matched is None and re.match(r"^(?:test\s+results?|results?|시험결과|측정결과|결과)\s*[([]", clean, re.I):
            matched = "result"
        if matched is None and re.match(r"^(?:test\s+results?|results?|시험결과|측정결과|결과)\s+(?:batch|lot|배치|로트)\b", clean, re.I):
            matched = "result"
        if matched:
            roles[matched].append(index)
            if matched == "result":
                result_batches[index] = _batch_label(raw)
    if len(roles["test"]) != 1 or len(roles["criterion"]) != 1 or not roles["result"]:
        return None
    if any(len(roles[key]) > 1 for key in ("batch", "unit", "basis")):
        return None
    if len(roles["result"]) > 1:
        labels = [result_batches[index] for index in roles["result"]]
        if not all(labels) or len({_norm(label) for label in labels}) != len(labels):
            return None
    return {"roles": roles, "cells": cells, "result_batches": result_batches}


def _number(text: str):
    if not re.fullmatch(_NUM, text.strip()):
        return None
    try:
        value = Decimal(text.strip())
        magnitude = value.copy_abs()
        if not value.is_finite() or magnitude >= Decimal("1e300") or 0 < magnitude < Decimal("1e-300"):
            return None
        return value
    except InvalidOperation:
        return None


def _criterion(text: str):
    clean = _without_declarations(text)
    between = re.fullmatch(rf"({_NUM})\s*(?:~|～|–|—|-|\bto\b)\s*({_NUM})", clean, re.I)
    if between:
        lower, upper = _number(between[1]), _number(between[2])
        if lower is not None and upper is not None and lower <= upper:
            return lower, upper, True, True
        return None
    limit = re.fullmatch(rf"(<=|>=|≤|≥|<|>|NMT\s*|NLT\s*)\s*({_NUM})", clean, re.I)
    if not limit:
        trailing = re.fullmatch(rf"({_NUM})\s*(이하|이상|미만|초과)", clean)
        if trailing:
            operator = {"이하": "<=", "이상": ">=", "미만": "<", "초과": ">"}[trailing[2]]
            limit = (None, operator, trailing[1])
    if limit:
        operator, value = limit[1].strip().upper(), _number(limit[2])
        if value is None:
            return None
        if operator in {"<=", "≤", "NMT", "<"}:
            return None, value, True, operator != "<"
        return value, None, operator != ">", True
    return None


def _compare(test, criterion, result, header, result_index, unit_cell, basis_cell):
    roles = header["roles"]
    shared = test + " " + header["cells"][roles["test"][0]]
    shared_units = _units(shared + " " + unit_cell)
    shared_bases = _bases(shared + " " + basis_cell)
    result_header = _BATCH.sub("", header["cells"][result_index])
    criterion_units = _units(criterion + " " + header["cells"][roles["criterion"][0]]) or shared_units
    result_units = _units(result + " " + result_header) or shared_units
    criterion_bases = _bases(criterion + " " + header["cells"][roles["criterion"][0]]) or shared_bases
    result_bases = _bases(result + " " + result_header) or shared_bases
    info = {"comparison": "unassessed", "lower": None, "upper": None, "value": None,
            "unit": next(iter(result_units)) if len(result_units) == 1 else "",
            "basis": next(iter(result_bases)) if len(result_bases) == 1 else "unspecified" if not result_bases else "ambiguous"}
    bounds = _criterion(criterion)
    value = _number(_without_declarations(result))
    if bounds:
        info.update(lower=float(bounds[0]) if bounds[0] is not None else None, upper=float(bounds[1]) if bounds[1] is not None else None,
                    lower_inclusive=bounds[2], upper_inclusive=bounds[3])
    if value is not None:
        info["value"] = float(value)
    if len(shared_units) > 1 or len(criterion_units) > 1 or len(result_units) > 1:
        info["reason"] = "ambiguous_units"
    elif not criterion_units or not result_units:
        info["reason"] = "unit_not_declared"
    elif criterion_units != result_units or shared_units and (criterion_units != shared_units or result_units != shared_units):
        info["reason"] = "unit_mismatch"
    elif len(shared_bases) > 1 or len(criterion_bases) > 1 or len(result_bases) > 1:
        info["reason"] = "ambiguous_reporting_basis"
    elif not criterion_bases or not result_bases:
        info["reason"] = "basis_not_declared"
    elif criterion_bases != result_bases or shared_bases and (criterion_bases != shared_bases or result_bases != shared_bases):
        info["reason"] = "reporting_basis_mismatch"
    elif bounds is None:
        info["reason"] = "criterion_not_a_simple_numeric_limit"
    elif value is None:
        info["reason"] = "missing_censored_or_qualitative_result"
    else:
        lower, upper, lower_inclusive, upper_inclusive = bounds
        above_lower = lower is None or (value >= lower if lower_inclusive else value > lower)
        below_upper = upper is None or (value <= upper if upper_inclusive else value < upper)
        within = above_lower and below_upper
        info["comparison"] = "within" if within else "outside"
        info["reason"] = "same_row_numeric_comparison_only"
    return info


def _origin(section: dict, start: int, end: int):
    sources = section.get("line_sources") or section.get("source_units", [])
    spans = []
    for source in sources if isinstance(sources, list) else []:
        if not isinstance(source, dict):
            continue
        beginning = source.get("offset", source.get("start"))
        length = source.get("length")
        ending = beginning + length if type(beginning) is int and type(length) is int else source.get("end")
        if type(beginning) is int and type(ending) is int and 0 <= beginning <= ending:
            spans.append((source, beginning, ending))
    matching = [source for source, beginning, ending in spans if beginning <= start and end <= ending]
    if not matching:
        matching = [source for source, beginning, ending in spans if beginning < end and start < ending]
    if len(matching) == 1:
        source = matching[0]
        return _text(source.get("location", section.get("location", ""))), deepcopy(source.get("source_ref", section.get("source_ref", {}))), False
    return _text(section.get("location", "")), deepcopy(section.get("source_ref", {})), bool(sources)


def _table_identity(source_ref):
    if not isinstance(source_ref, dict):
        return None
    if "table" in source_ref:
        # PDF table numbers are normally document-global, but retain the page
        # boundary as well. A malformed/legacy producer must not join a header
        # on one page to a row carrying the same local table number elsewhere.
        if source_ref.get("format") == "pdf":
            return ("pdf", "page", source_ref.get("page"), "table", source_ref["table"])
        return (source_ref.get("format"), "table", source_ref["table"])
    if "page" in source_ref:
        return (source_ref.get("format"), "page", source_ref["page"])
    return None


def _unverified_ocr(*references) -> bool:
    """Recognition confidence never verifies a reported source value."""
    return any(isinstance(ref, dict) and (
        ref.get("verification") == "ocr_unverified"
        or ref.get("source_verification") == "ocr_unverified"
        or ref.get("format") == "pdf" and (
            ref.get("ocr") is True
            or _text(ref.get("text_mode")).startswith("ocr")))
        for ref in references)


def _hold_ocr_comparison(record: dict, *references) -> dict:
    """Keep literal/parsed candidate values while withholding OCR comparison.

    This mutates only a newly assembled output record. Truncation or provenance
    blockers retain their primary reason so downstream completeness guards keep
    working; OCR verification remains an independent explicit requirement.
    """
    if _unverified_ocr(*references):
        record.update(comparison="unassessed", source_verification="ocr_unverified",
                      verification_required=True, verification_reason="ocr_source_unverified",
                      comparison_note="OCR candidate values; inspect the original before numeric conformity comparison")
        if record.get("reason") in {None, "same_row_numeric_comparison_only", "criterion_not_linked_to_observation"}:
            record["reason"] = "ocr_source_unverified"
    return record


def _line_complete(section: dict, start: int, end: int) -> bool:
    """Check truncation independently of the preferred row provenance lookup.

    line_sources can locate a row without carrying the parent source unit's
    truncated flag. Only the unterminated final line of a clipped unit is
    blocked; newline-terminated earlier evidence remains usable.
    """
    for key in ("source_units", "line_sources"):
        sources = section.get(key, [])
        for source in sources if isinstance(sources, list) else []:
            if not isinstance(source, dict):
                continue
            beginning = source.get("offset", source.get("start"))
            length = source.get("length")
            text = source.get("text")
            ending = beginning + length if type(beginning) is int and type(length) is int else source.get("end")
            if type(beginning) is not int or type(ending) is not int or not beginning < end or not start < ending:
                continue
            if source.get("complete") is False:
                return False
            if not source.get("truncated") or source.get("complete") is True:
                continue
            if not isinstance(text, str) or len(text) != ending - beginning:
                return False
            if text.endswith(("\n", "\r")):
                continue
            tail_start = beginning + max(text.rfind("\n"), text.rfind("\r")) + 1
            if tail_start < end and start < ending:
                return False
    return True


_TIMEPOINT = re.compile(r"^(?:initial|baseline|t\s*0|0\s*(?:m|개월)|\d+(?:\.\d+)?\s*(?:m|months?|개월))(?:\s*\([^\n]{0,80}\))?$", re.I)


def _grid_row(source):
    """Read supplied Word/PDF table geometry; never infer absent cells."""
    ref = source.get("source_ref", {})
    geometry = ref.get("grid_cells")
    cells = source.get("text", "").split("\t")
    if not isinstance(geometry, list) or len(geometry) != len(cells) or len(cells) > 64:
        return None
    result, end = [], 0
    for index, (raw, grid) in enumerate(zip(cells, geometry), 1):
        if not isinstance(grid, dict):
            return None
        column, span = grid.get("column"), grid.get("span")
        if type(column) is not int or type(span) is not int or column <= end or not 1 <= span <= 64 or column + span > 130:
            return None
        end = column + span - 1
        result.append({"column": column, "span": span, "merge": grid.get("vertical_merge", ""), "text": raw,
                       "cell": index})
    return result


def _timepoint_observations(section):
    """Structured Word/PDF stability rows with row and header provenance.

    Results without a same-row criterion stay unassessed. Context captions are
    retained separately; their limits are never joined to a different analyte.
    """
    sources = section.get("source_units", [])
    output, cursor = [], 0
    while cursor < len(sources):
        source = sources[cursor]
        ref = source.get("source_ref", {})
        if ref.get("format") not in {"docx", "pdf"} or type(ref.get("table")) is not int:
            cursor += 1
            continue
        if ref.get("format") == "pdf" and (type(ref.get("page")) is not int or ref["page"] < 1):
            cursor += 1
            continue
        table = ref["table"]
        identity = _table_identity(ref)
        rows = []
        start = cursor
        while cursor < len(sources) and _table_identity(sources[cursor].get("source_ref", {})) == identity:
            rows.append(sources[cursor])
            cursor += 1
        header = _grid_row(rows[0])
        if not header or rows[0].get("truncated"):
            continue
        batches = [cell for cell in header if _norm(cell["text"]) in _ALIASES["batch"]]
        times = [cell for cell in header if _TIMEPOINT.fullmatch(cell["text"].strip())]
        if len(batches) != 1 or len(times) < 2:
            continue
        if ref.get("format") == "pdf" and len({_norm(cell["text"]) for cell in times}) != len(times):
            # Repeated parent headings need actual span/subheader geometry.
            # Flat OCR/PDF columns cannot establish which AS/S result belongs
            # to a repeated time point, so leave that table for source review.
            continue
        if ref.get("format") == "pdf" and any(
                not cell["text"].strip() and cell["column"] >= min(time["column"] for time in times)
                for cell in header):
            # A flat extracted row such as Initial/blank/6M/blank may hide
            # AS/S leaves. Empty headings are not permission to drop columns.
            continue
        batch_column = batches[0]["column"]
        batch_span = batches[0]["span"]
        item_aliases = _ALIASES["test"] | {"item", "items", "testitems", "testparameters"}
        item_headers = [cell for cell in header if _norm(cell["text"]) in item_aliases]
        if len(item_headers) > 1:
            continue
        item_column = item_headers[0]["column"] if len(item_headers) == 1 else None
        if batch_span == 2 and not item_column:
            item_column = batch_column + 1
        time_columns = {column: cell for cell in times for column in range(cell["column"], cell["column"]+cell["span"])}
        if item_column is None:
            unnamed = [cell for cell in header if not cell["text"].strip() and cell["span"] == 1
                       and batch_column < cell["column"] < min(time_columns)]
            if len(unnamed) == 1:
                item_column = unnamed[0]["column"]
        if item_column is None and any(
                cell["text"].strip() and cell["column"] != batch_column
                and cell["column"] < min(time_columns) for cell in header):
            # An unrecognised populated column may label different analytes.
            # Discarding it would merge unrelated measurements into a series.
            continue
        if batch_column in time_columns or item_column in time_columns:
            continue
        context = sources[start-1] if start > 0 and not sources[start-1].get("source_ref", {}).get("table") else None
        if ref.get("format") == "pdf" and context and context.get("source_ref", {}).get("page") != ref["page"]:
            context = None
        context_text = context.get("text", "") if context else ""
        caption = context_text.split("(",1)[0].strip()
        if len(caption) > 160:
            caption = ""
        subheaders, first_data = {}, 1
        if any(cell["span"] > 1 for cell in times):
            second = _grid_row(rows[1]) if len(rows) > 1 else None
            if not second or any(cell["span"] != 1 for cell in second):
                continue
            subheaders = {cell["column"]:cell["text"].strip() for cell in second if cell["column"] in time_columns}
            if set(subheaders) != set(time_columns) or not all(subheaders.values()) or any(re.search(r"\d\s*%", value) for value in subheaders.values()):
                continue
            # Every spanned parent must have distinct explicitly named leaves.
            if any(len({subheaders[c] for c in range(cell["column"],cell["column"]+cell["span"])}) != cell["span"] for cell in times):
                continue
            first_data = 2
        active_batch = None
        for row in rows[first_data:]:
            grid = _grid_row(row)
            if not grid or row.get("truncated"):
                active_batch = None
                continue
            cells = {cell["column"]:cell for cell in grid}
            required = {batch_column, *time_columns}
            if item_column:
                required.add(item_column)
            if not required.issubset(cells) or any(cells[column]["span"] != 1 for column in required):
                active_batch = None
                continue
            batch_cell = cells[batch_column]
            raw_batch = batch_cell["text"].strip()
            merge_source = None
            if batch_cell["merge"] == "continue":
                if raw_batch or not active_batch:
                    active_batch = None
                    continue
                batch, merge_source = active_batch
            else:
                batch = raw_batch
                active_batch = (batch, deepcopy(row["source_ref"])) if batch and batch_cell["merge"] == "restart" else None
            if not batch or _norm(batch) in _ALIASES["batch"]:
                active_batch = None
                continue
            row_test = cells[item_column]["text"].strip() if item_column else ""
            if item_column and not row_test:
                continue
            for column, time_header in time_columns.items():
                subheader = subheaders.get(column, "")
                analyte = subheader or (row_test if re.fullmatch(r"AS|S|Antisense|Sense", row_test, re.I) else "")
                test = " · ".join(value for value in (caption, row_test, subheader) if value) or "Stability observation"
                result = cells[column]["text"].strip()
                value = _number(_without_declarations(result))
                units = _units(result)
                record_table = identity if ref.get("format") == "pdf" else table
                identifier = sha256(json.dumps([section.get("id"), record_table, row["source_ref"].get("row"), column, test, result], ensure_ascii=False).encode()).hexdigest()[:24]
                row_ref = deepcopy(row["source_ref"])
                row_ref["result_cell"] = cells[column]["cell"]
                record = {"id":"ctdm_"+identifier, "section_id":section.get("id"), "section_code":section.get("code", ""),
                          "document_id":section.get("document_id"), "document_name":section.get("document_name", ""),
                          "test":test, "criterion":"", "result":result, "batch":batch,
                          "timepoint":time_header["text"].strip(), "analyte":analyte, "record_kind":"timepoint_observation",
                          "location":row.get("location", ""), "source_ref":row_ref,
                          "header_source_ref":deepcopy(rows[0]["source_ref"]),
                          "excerpt":rows[0]["text"]+'\n'+row["text"], "status":"source_table_observation",
                          "comparison":"unassessed", "reason":"criterion_not_linked_to_observation",
                          "lower":None, "upper":None, "value":float(value) if value is not None else None,
                          "unit":next(iter(units)) if len(units)==1 else "", "basis":"unspecified",
                          "comparison_note":"Source observation only; no criterion link, release decision or unreported-value imputation"}
                if merge_source:
                    record["batch_merge_source_ref"] = merge_source
                if subheaders:
                    record["subheader_source_ref"] = deepcopy(rows[1]["source_ref"])
                if context:
                    record["context_evidence"] = {"text":context_text, "location":context.get("location", ""), "source_ref":deepcopy(context.get("source_ref", {}))}
                _hold_ocr_comparison(record, row_ref, rows[0]["source_ref"],
                                     rows[1]["source_ref"] if subheaders else {})
                output.append(record)
                if len(output) >= MAX_ENTRIES:
                    return output
    return output


_PASSPORT_DURATION = re.compile(
    r"\bduration\s+of\s+stab(?:ility)?\.?\s*\(\s*months?\s*\)"
    r"|\b(?:stability|storage)\s+(?:duration|time|period)\s*\(\s*months?\s*\)"
    r"|(?:안정성|보관)\s*(?:기간|시점)\s*\(\s*개월\s*\)", re.I)
_PASSPORT_BATCH = re.compile(
    r"\b(?:batch|lot)\s*(?:no\.?|number|id)?\s*[:#]\s*([\w][\w./-]{1,79})"
    r"|(?:제조번호|배치번호|로트번호)\s*[:：]\s*([\w][\w./-]{1,79})", re.I)
_PASSPORT_QUALITATIVE = re.compile(
    r"^(?:[-–—]|N\.?\s*D\.?|N\.?\s*P\.?|I\.?\s*P\.?|N/?A|not\s+performed|"
    r"in\s+progress|complies?|pass(?:ed)?|fail(?:ed)?|적합|부적합|불검출|미실시)$", re.I)


def _passport_batch(row, grid):
    """A passport label supplies the batch, never a product or study title."""
    candidates = []
    for match in _PASSPORT_BATCH.finditer(row.get("text", "")):
        candidates.append(next(value for value in match.groups() if value))
    for index, cell in enumerate(grid[:-1]):
        if _norm(cell["text"]) in _ALIASES["batch"]:
            candidates.append(grid[index + 1]["text"].strip())
    forbidden = set().union(*_ALIASES.values()) | {"item", "analyte", "initial", "baseline", "to", "t0", "date"}
    valid = {value for value in candidates if re.fullmatch(r"[\w][\w./-]{1,79}", value)
             and _norm(value) not in forbidden and not _TIMEPOINT.fullmatch(value)}
    if len(valid) != 1:
        return None
    batch = next(iter(valid))
    cells = [cell["cell"] for cell in grid if batch in cell["text"]]
    reference = deepcopy(row["source_ref"])
    if len(cells) == 1:
        reference["batch_cell"] = cells[0]
    return batch, reference


def _passport_time(raw):
    """Read a duration-column label, retaining the OCR TO/T0 ambiguity."""
    clean = " ".join(raw.split())
    if clean.casefold() == "to":
        return {"raw": raw, "label": "T0", "months": 0.0,
                "interpretation": "TO_as_baseline_candidate"}
    match = re.match(r"^(initial|baseline|t\s*0|\d+(?:\.\d+)?\s*(?:months?|m|개월))(?=$|[\s(])", clean, re.I)
    if not match:
        return None
    tail = clean[match.end():].strip()
    # A date may share a header cell. Other prose is not a timepoint label.
    if tail and not re.fullmatch(r"\(?\d{1,4}[./-]\d{1,2}[./-]\d{1,4}\)?", tail):
        return None
    label = match[1]
    month = 0.0 if re.fullmatch(r"initial|baseline|t\s*0", label, re.I) else float(re.search(r"\d+(?:\.\d+)?", label)[0])
    return {"raw": raw, "label": label, "months": month, "interpretation": "explicit_duration_header"}


def _passport_scalar(raw):
    """Accept a single reported cell; never split a bundle of measurements."""
    clean = raw.strip()
    if not clean:
        return {"value": None, "unit": "", "footnotes": []}
    footnotes = re.findall(r"\(\s*\d{1,3}\s*\)|\[\s*\d{1,3}\s*\]|\*+", clean)
    numeric = re.sub(r"(?:\s*(?:\(\s*\d{1,3}\s*\)|\[\s*\d{1,3}\s*\]|\*+))+$", "", clean)
    value = _number(_without_declarations(numeric))
    units = _units(numeric)
    if value is not None and len(units) <= 1:
        return {"value": float(value), "unit": next(iter(units)) if units else "", "footnotes": footnotes}
    if _PASSPORT_QUALITATIVE.fullmatch(clean) or re.fullmatch(rf"(?:<|>|≤|≥)\s*{_NUM}\s*(?:%|ppm|ppb|mg|mL|ug|µg|μg)?", clean, re.I):
        return {"value": None, "unit": next(iter(units)) if len(units) == 1 else "", "footnotes": []}
    return None


def _pdf_passport_observations(sections):
    """Link physical PDF passport tables without assuming the first row is a header.

    The same document, page and table must explicitly supply a unique batch,
    a stability-duration header and a parameter label. OCR values remain
    candidates. A result cell's footnote and an ambiguous TO label are retained
    as source evidence instead of silently correcting the source text.
    """
    groups, seen, budget = {}, set(), 0
    for section in sections[:MAX_SECTIONS]:
        if not isinstance(section, dict) or section.get("kind") not in {"content", "unclassified"}:
            continue
        document = section.get("document_id") or section.get("document_name") or section.get("id")
        for row in section.get("source_units", []):
            if not isinstance(row, dict):
                continue
            ref = row.get("source_ref", {})
            if (ref.get("format") != "pdf" or type(ref.get("page")) is not int
                    or ref["page"] < 1 or type(ref.get("table")) is not int or row.get("truncated")):
                continue
            grid = _grid_row(row)
            if not grid:
                continue
            key = (document, _table_identity(ref))
            row_key = (key, ref.get("row"), row.get("text"))
            if row_key in seen:
                continue
            seen.add(row_key)
            groups.setdefault(key, []).append((section, row, grid))
            budget += 1
            if budget >= 16000:
                break
        if budget >= 16000:
            break
    output = []
    for identity, rows in groups.items():
        headers = []
        for index, (_, row, grid) in enumerate(rows):
            duration_labels = [cell for cell in grid if _PASSPORT_DURATION.search(cell["text"])]
            if len(duration_labels) != 1:
                continue
            times = [(cell, _passport_time(cell["text"])) for cell in grid]
            times = [(cell, point) for cell, point in times if point is not None]
            if len(times) < 2:
                continue
            columns = [cell["column"] for cell, _ in times]
            duration = duration_labels[0]
            expected_column = duration["column"] + duration["span"]
            exact_cover = True
            for cell, _ in times:
                if cell["column"] != expected_column:
                    exact_cover = False
                    break
                expected_column += cell["span"]
            if (not exact_cover or expected_column != max(cell["column"] + cell["span"] for cell in grid)):
                # An unread/ambiguous baseline header is not another criterion
                # column. Explicitly spanned timepoint cells must cover every
                # column after the duration label without a gap or overlap.
                continue
            if len({point["months"] for _, point in times}) != len(times):
                continue
            headers.append((index, row, times))
        if len(headers) != 1:
            continue
        header_index, header_row, times = headers[0]
        time_columns = {cell["column"] for cell, _ in times}
        time_spans = {cell["column"]: cell["span"] for cell, _ in times}
        first_time_column = min(time_columns)
        last_time_column = max(cell["column"] + cell["span"] - 1 for cell, _ in times)
        passports = [_passport_batch(row, grid) for _, row, grid in rows[:header_index]]
        passports = [passport for passport in passports if passport is not None]
        if not passports or len({batch for batch, _ in passports}) != 1:
            continue
        batch, batch_ref = passports[0]
        markers = [(index, row, cell) for index, (_, row, grid) in enumerate(rows)
                   for cell in grid if index > header_index
                   and _norm(cell["text"]) in _ALIASES["test"]
                   and cell["column"] + cell["span"] <= first_time_column]
        if len(markers) != 1:
            continue
        marker_index, marker_row, test_header = markers[0]
        item_column = test_header["column"]
        group_label, group_ref = "", None
        for section, row, grid in rows[marker_index + 1:]:
            cells = {cell["column"]: cell for cell in grid}
            item = cells.get(item_column)
            if not item or item["span"] != test_header["span"]:
                continue
            test = " ".join(item["text"].split())
            if not test or len(test) > 160 or not re.search(r"[A-Za-z가-힣]", test):
                continue
            if not time_columns.issubset(cells) or any(cells[column]["span"] != time_spans[column] for column in time_columns):
                spanning = [cell for cell in grid if cell["column"] <= first_time_column
                            and cell["column"] + cell["span"] > last_time_column and not cell["text"].strip()]
                if spanning:
                    group_label, group_ref = test, deepcopy(row["source_ref"])
                continue
            scalars = {column: _passport_scalar(cells[column]["text"]) for column in time_columns}
            if any(value is None for value in scalars.values()) or not any(cells[c]["text"].strip() for c in time_columns):
                continue
            group_key = _norm(_without_declarations(group_label))
            generic_leaf = re.match(r"^(?:minimum|maximum|(?:relative\s+)?standard\s+deviation|total\b|unk(?:nown)?\b|released\b|최소|최대|총\s*)", test, re.I)
            caption = group_label if group_key and generic_leaf and group_key not in _norm(test) else ""
            test_label = " · ".join(value for value in (caption, test) if value)
            criterion_cells = [cell for cell in grid if item_column < cell["column"] < first_time_column
                               and cell["column"] + cell["span"] <= first_time_column]
            criterion = " | ".join(cell["text"].strip() for cell in criterion_cells if cell["text"].strip())
            for time_cell, point in times:
                column = time_cell["column"]
                scalar = scalars[column]
                result = cells[column]["text"].strip()
                row_ref = deepcopy(row["source_ref"])
                row_ref["result_cell"] = cells[column]["cell"]
                time_ref = deepcopy(header_row["source_ref"])
                time_ref.update(timepoint_cell=time_cell["cell"], timepoint_column=column,
                                timepoint_span=time_cell["span"])
                declared_units = _units(test_label) if result else set()
                unit = scalar["unit"] or (next(iter(declared_units)) if len(declared_units) == 1 else "")
                identifier = sha256(json.dumps([identity, row_ref.get("row"), column, test_label, result], ensure_ascii=False, default=str).encode()).hexdigest()[:24]
                record = {"id": "ctdm_" + identifier, "section_id": section.get("id"), "section_code": section.get("code", ""),
                          "document_id": section.get("document_id"), "document_name": section.get("document_name", ""),
                          "test": test_label, "criterion": criterion, "result": result, "batch": batch,
                          "timepoint": point["label"], "timepoint_raw": point["raw"],
                          "timepoint_months_candidate": point["months"], "timepoint_interpretation": point["interpretation"],
                          "analyte": "", "record_kind": "timepoint_observation", "table_layout": "pdf_stability_passport",
                          "location": row.get("location", ""), "source_ref": row_ref,
                          "header_source_ref": deepcopy(header_row["source_ref"]), "timepoint_source_ref": time_ref,
                          "batch_source_ref": deepcopy(batch_ref), "parameter_header_source_ref": deepcopy(marker_row["source_ref"]),
                          "footnote_markers": scalar["footnotes"],
                          "excerpt": "\n".join([header_row["text"], row["text"]]),
                          "status": "source_table_observation", "comparison": "unassessed",
                          "reason": "criterion_not_linked_to_observation", "lower": None, "upper": None,
                          "value": scalar["value"], "unit": unit, "basis": "unspecified",
                          "comparison_note": "Source stability observation only; release/shelf-life criteria are not automatically selected"}
                if criterion_cells:
                    record["criterion_source_ref"] = {**deepcopy(row["source_ref"]),
                                                     "criterion_cells": [cell["cell"] for cell in criterion_cells]}
                if group_ref and (caption or group_key and group_key in _norm(test)):
                    record["test_group_source_ref"] = deepcopy(group_ref)
                _hold_ocr_comparison(record, row_ref, header_row["source_ref"], batch_ref, marker_row["source_ref"])
                if point["interpretation"] == "TO_as_baseline_candidate":
                    record["verification_required"] = True
                    record["timepoint_verification_required"] = True
                output.append(record)
                if len(output) >= MAX_ENTRIES:
                    return output
    return output


def _pdf_development_batch_observations(sections):
    """Link explicit multirow development comparisons within one PDF table.

    A merged Result parent must be exactly covered by distinct batch leaves.
    Supplied physical x bounds independently confirm parent/leaf/data columns.
    Development limits and observations are retained without treating them as
    approved specifications or issuing a numeric conformity judgement.
    """
    groups, seen, budget = {}, set(), 0
    for section in sections[:MAX_SECTIONS]:
        if (not isinstance(section, dict) or section.get("kind") not in {"content", "unclassified"}
                or not re.match(r"^(?:3\.2|2\.3)\.P\.2(?:\.|$)", _text(section.get("code")))):
            continue
        document = section.get("document_id") or section.get("document_name") or section.get("id")
        if not document:
            continue
        for row in section.get("source_units", []):
            if not isinstance(row, dict):
                continue
            ref = row.get("source_ref", {})
            if (ref.get("format") != "pdf" or type(ref.get("page")) is not int or ref["page"] < 1
                    or type(ref.get("table")) is not int or type(ref.get("row")) is not int
                    or row.get("truncated") or row.get("complete") is False):
                continue
            grid = _grid_row(row)
            if not grid:
                continue
            identity = (document, _table_identity(ref))
            token = (identity, ref["row"], row.get("text"))
            if token in seen:
                continue
            seen.add(token)
            groups.setdefault(identity, []).append((section, row, grid))
            budget += 1
            if budget >= 16000:
                break
        if budget >= 16000:
            break

    def x_bounds(row, cell):
        boxes = row.get("source_ref", {}).get("cell_bboxes", [])
        index = cell["cell"] - 1
        box = boxes[index] if isinstance(boxes, list) and index < len(boxes) else None
        if (not isinstance(box, (list, tuple)) or len(box) != 4
                or any(not isinstance(v, (int, float)) or not math.isfinite(v) for v in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            return None
        return box[0], box[2]

    def batch_label(text):
        # Parenthesised alphanumeric leaf labels are kept literally. Neither a
        # product strength nor a bare result number is interpreted as a batch.
        match = re.fullmatch(r"\(\s*([A-Za-z][A-Za-z0-9./-]{1,39})\s*\)", text.strip())
        return match[1] if match and re.search(r"\d", match[1]) else ""

    def selected_ref(row, cell, role):
        return {**deepcopy(row["source_ref"]), role + "_cell": cell["cell"],
                role + "_column": cell["column"], role + "_span": cell["span"]}

    output = []
    for identity, rows in groups.items():
        rows.sort(key=lambda item: item[1]["source_ref"]["row"])
        # Conflicting duplicated row numbers are not an ordered physical table.
        if len({row["source_ref"]["row"] for _, row, _ in rows}) != len(rows):
            continue
        headings = rows[:8]
        roles = {"test": [], "criterion": [], "result": []}
        for index, (_, row, grid) in enumerate(headings):
            for cell in grid:
                key = _norm(cell["text"])
                for role in roles:
                    aliases = _ALIASES[role] | ({"testitems"} if role == "test" else set())
                    if key in aliases:
                        roles[role].append((index, row, cell))
        if any(len(roles[role]) != 1 for role in roles):
            continue
        test_index, test_row, test_header = roles["test"][0]
        criterion_index, criterion_row, criterion_header = roles["criterion"][0]
        result_index, result_row, result_header = roles["result"][0]
        first = result_header["column"]
        end = first + result_header["span"]
        parent_x = x_bounds(result_row, result_header)
        test_x, criterion_x = x_bounds(test_row, test_header), x_bounds(criterion_row, criterion_header)
        if (not 2 <= result_header["span"] <= 8 or parent_x is None
                or test_x is None or criterion_x is None
                or test_header["span"] != 1 or criterion_header["span"] != 1
                or test_header["column"] + test_header["span"] != criterion_header["column"]
                or criterion_header["column"] + criterion_header["span"] != first):
            continue
        candidates = []
        for index, (_, row, grid) in enumerate(headings):
            if index <= max(test_index, criterion_index, result_index):
                continue
            children = [cell for cell in grid if first <= cell["column"] < end]
            if (any(cell["text"].strip() for cell in grid if cell["column"] < first)
                    or any(cell["column"] >= end for cell in grid)
                    or [cell["column"] for cell in children] != list(range(first, end))
                    or any(cell["span"] != 1 or not batch_label(cell["text"]) for cell in children)):
                continue
            labels = [batch_label(cell["text"]) for cell in children]
            bounds = [x_bounds(row, cell) for cell in children]
            if len({_norm(label) for label in labels}) != len(labels) or any(box is None for box in bounds):
                continue
            if (abs(bounds[0][0] - parent_x[0]) > .75 or abs(bounds[-1][1] - parent_x[1]) > .75
                    or any(abs(a[1] - b[0]) > .75 for a, b in zip(bounds, bounds[1:]))):
                continue
            candidates.append((index, row, children, bounds))
        if len(candidates) != 1:
            continue
        batch_index, batch_row, children, child_bounds = candidates[0]
        products = {}
        for _, row, grid in rows[max(test_index, criterion_index, result_index) + 1:batch_index]:
            cells = {cell["column"]: cell for cell in grid}
            if any(cell["text"].strip() for cell in grid if cell["column"] < first):
                continue
            for child, bounds in zip(children, child_bounds):
                cell = cells.get(child["column"])
                box = x_bounds(row, cell) if cell else None
                if (cell and cell["span"] == 1 and cell["text"].strip() and box
                        and all(abs(a - b) <= .75 for a, b in zip(box, bounds))):
                    products[child["column"]] = (row, cell)
        for section, row, grid in rows[batch_index + 1:]:
            cells = {cell["column"]: cell for cell in grid}
            test_cell, criterion_cell = cells.get(test_header["column"]), cells.get(criterion_header["column"])
            if (not test_cell or not criterion_cell or test_cell["span"] != 1 or criterion_cell["span"] != 1
                    or not test_cell["text"].strip() or not criterion_cell["text"].strip()
                    or any(cell["column"] >= end for cell in grid)):
                continue
            if _norm(test_cell["text"]) in (_ALIASES["test"] | {"testitems"}):
                break
            if any(box is None or any(abs(a - b) > .75 for a, b in zip(box, expected))
                   for box, expected in [(x_bounds(row, test_cell), test_x),
                                         (x_bounds(row, criterion_cell), criterion_x)]):
                continue
            values = [cells.get(child["column"]) for child in children]
            if any(cell is None or cell["span"] != 1 for cell in values):
                continue
            bounds = [x_bounds(row, cell) for cell in values]
            if any(box is None or any(abs(a - b) > .75 for a, b in zip(box, expected))
                   for box, expected in zip(bounds, child_bounds)):
                continue
            test, criterion = test_cell["text"].strip(), criterion_cell["text"].strip()
            if len(test) > 240 or len(criterion) > MAX_CELL_CHARS:
                continue
            for child, value_cell in zip(children, values):
                result = value_cell["text"].strip()
                if len(result) > MAX_CELL_CHARS:
                    continue
                scalar = _passport_scalar(result)
                value = scalar["value"] if scalar is not None else None
                unit = scalar["unit"] if scalar is not None else ""
                batch = batch_label(child["text"])
                identifier = sha256(repr((identity, row["source_ref"]["row"], child["column"], test, criterion, result)).encode()).hexdigest()[:24]
                record = {"id": "ctdm_" + identifier, "section_id": section.get("id"), "section_code": section.get("code", ""),
                          "document_id": section.get("document_id"), "document_name": section.get("document_name", ""),
                          "test": test, "criterion": criterion, "result": result, "batch": batch,
                          "batch_label_as_stated": child["text"], "record_scope": "development_batch_comparison",
                          "record_kind": "batch_comparison_observation", "table_layout": "pdf_development_multirow_batches",
                          "location": row.get("location", ""), "source_ref": selected_ref(row, value_cell, "result"),
                          "header_source_ref": deepcopy(result_row["source_ref"]),
                          "batch_source_ref": selected_ref(batch_row, child, "batch"),
                          "parameter_header_source_ref": selected_ref(test_row, test_header, "parameter"),
                          "criterion_header_source_ref": selected_ref(criterion_row, criterion_header, "criterion"),
                          "result_header_source_ref": selected_ref(result_row, result_header, "result"),
                          "criterion_source_ref": selected_ref(row, criterion_cell, "criterion"),
                          "excerpt": "\n".join([result_row["text"], test_row["text"], batch_row["text"], row["text"]]),
                          "status": "source_table_observation", "comparison": "unassessed",
                          "reason": "development_comparison_not_release_specification", "lower": None, "upper": None,
                          "value": value, "unit": unit, "basis": "unspecified",
                          "source_scope_note": "Development batch comparison as stated; no approved release or shelf-life specification inferred",
                          "comparison_note": "Source development observations only; no release, validation or approval judgement"}
                product = products.get(child["column"])
                if product:
                    record["batch_product_as_stated"] = product[1]["text"].strip()
                    record["product_header_source_ref"] = selected_ref(product[0], product[1], "product")
                    record["entity"] = "product"
                    record["entity_scope_evidence"] = {"entity": "product", "status": "source_development_header",
                        "section_code": section.get("code", ""),
                        "evidence": {"text": product[1]["text"].strip(), "location": product[0].get("location", ""),
                                     "source_ref": deepcopy(record["product_header_source_ref"])}}
                _hold_ocr_comparison(record, row["source_ref"], result_row["source_ref"], batch_row["source_ref"], test_row["source_ref"], criterion_row["source_ref"])
                output.append(record)
                if len(output) >= MAX_ENTRIES:
                    return output
    return output


def extract_ctd_metrics(sections: list[dict]) -> list[dict]:
    """Return bounded evidence records; inputs and source refs stay unchanged."""
    if not isinstance(sections, list):
        return []
    output = []
    for section in sections[:MAX_SECTIONS]:
        if not isinstance(section, dict) or section.get("kind") not in {"content", "unclassified"}:
            continue
        text = _text(section.get("text"))
        if len(text) > MAX_SECTION_CHARS:
            prefix = text[:MAX_SECTION_CHARS]
            boundary = max(prefix.rfind("\n"), prefix.rfind("\r"))
            text = prefix[:boundary + 1] if boundary >= 0 else ""
        header, offset = None, 0
        lines = text.splitlines(keepends=True)
        for line_number, original in enumerate(lines, 1):
            line = original.rstrip("\r\n")
            start, end = offset, offset + len(line)
            offset += len(original)
            cells = _split(line)
            if not cells:
                header = None
                continue
            if all(re.fullmatch(r":?-{2,}:?", cell.replace(" ", "")) for cell in cells):
                continue
            detected = _header(cells)
            if detected:
                header = detected
                header.update(line=line, line_number=line_number, origin=_origin(section, start, end),
                              complete=_line_complete(section, start, end), separator=_separator(line))
                continue
            if header is not None and (header["separator"] == "space" or _separator(line) == "space") and header["separator"] != _separator(line):
                header = None
                continue
            if header is None or len(cells) != len(header["cells"]) or any(len(cell) > MAX_CELL_CHARS for cell in cells):
                header = None
                continue
            location, source_ref, ambiguous_origin = _origin(section, start, end)
            header_identity = _table_identity(header["origin"][1])
            row_identity = _table_identity(source_ref)
            if header_identity is not None and row_identity is not None and header_identity != row_identity:
                header = None
                continue
            roles = header["roles"]
            test, criterion = cells[roles["test"][0]], cells[roles["criterion"][0]]
            if not test or not criterion:
                continue
            unit_cell = cells[roles["unit"][0]] if roles["unit"] else ""
            basis_cell = cells[roles["basis"][0]] if roles["basis"] else ""
            row_batch = cells[roles["batch"][0]] if roles["batch"] else ""
            row_complete = _line_complete(section, start, end)
            layout_wrapped = header["separator"] == "space" and _layout_continuation(lines, line_number - 1, len(cells))
            for result_index in roles["result"]:
                result = cells[result_index]
                header_batch = header["result_batches"].get(result_index, "")
                batch_conflict = bool(row_batch and header_batch and _norm(row_batch) != _norm(header_batch))
                batch = "" if batch_conflict else row_batch or header_batch
                comparison = _compare(test, criterion, result, header, result_index, unit_cell, basis_cell)
                if ambiguous_origin or header["origin"][2]:
                    comparison.update(comparison="unassessed", reason="ambiguous_row_source_location")
                if batch_conflict:
                    comparison.update(comparison="unassessed", reason="ambiguous_batch_identity")
                if not row_complete or not header["complete"]:
                    comparison.update(comparison="unassessed", reason="truncated_source_row" if not row_complete else "truncated_table_header",
                                      value=None, lower=None, upper=None)
                elif layout_wrapped:
                    comparison.update(comparison="unassessed", reason="possible_wrapped_layout_cell", value=None, lower=None, upper=None)
                _hold_ocr_comparison(comparison, source_ref, header["origin"][1])
                identity = [section.get("id"), section.get("document_id"), line_number, result_index, test, criterion, result, batch]
                identifier = sha256(json.dumps(identity, ensure_ascii=False, default=str).encode()).hexdigest()[:24]
                output.append({"id": "ctdm_" + identifier, "section_id": section.get("id"), "section_code": section.get("code", ""),
                               "test": test, "criterion": criterion, "result": result, "batch": batch, "location": location,
                               "document_id": section.get("document_id"), "document_name": section.get("document_name", ""),
                               "excerpt": (header["line"] + "\n" + line)[:2 * MAX_CELL_CHARS], "source_ref": source_ref,
                               "header_source_ref": deepcopy(header["origin"][1]),
                               "evidence_ref": {"text_line": line_number, "text_start": start, "text_end": end, "result_column": result_index + 1,
                                                "row_complete": row_complete, "header_complete": header["complete"]},
                               "status": "source_table_evidence" if row_complete and header["complete"] else "truncated_source_table_evidence",
                               "comparison_note": "Computation only; not a release, validation or approval judgement", **comparison})
                if len(output) >= MAX_ENTRIES:
                    return output
    for section in sections[:MAX_SECTIONS]:
        if isinstance(section, dict) and section.get("kind") in {"content", "unclassified"}:
            for row in _timepoint_observations(section):
                output.append(row)
                if len(output) >= MAX_ENTRIES:
                    return output
    for row in _pdf_passport_observations(sections):
        output.append(row)
        if len(output) >= MAX_ENTRIES:
            return output
    for row in _pdf_development_batch_observations(sections):
        output.append(row)
        if len(output) >= MAX_ENTRIES:
            return output
    return output
