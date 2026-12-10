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
    "test": {"test", "testitem", "시험항목", "시험", "항목"},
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
        return (source_ref.get("format"), "table", source_ref["table"])
    if "page" in source_ref:
        return (source_ref.get("format"), "page", source_ref["page"])
    return None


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
    """Read exact Word grid positions; spans are structural, never guessed."""
    ref = source.get("source_ref", {})
    geometry = ref.get("grid_cells")
    cells = source.get("text", "").split("\t")
    if not isinstance(geometry, list) or len(geometry) != len(cells) or len(cells) > 64:
        return None
    result, end = [], 0
    for index, (raw, grid) in enumerate(zip(cells, geometry), 1):
        column, span = grid.get("column"), grid.get("span")
        if type(column) is not int or type(span) is not int or column <= end or not 1 <= span <= 64 or column + span > 130:
            return None
        end = column + span - 1
        result.append({"column": column, "span": span, "merge": grid.get("vertical_merge", ""), "text": raw,
                       "cell": index})
    return result


def _timepoint_observations(section):
    """Native Word stability rows, with explicit merged-header provenance.

    Results without a same-row criterion stay unassessed. Context captions are
    retained separately; their limits are never joined to a different analyte.
    """
    sources = section.get("source_units", [])
    output, cursor = [], 0
    while cursor < len(sources):
        source = sources[cursor]
        ref = source.get("source_ref", {})
        if ref.get("format") != "docx" or type(ref.get("table")) is not int:
            cursor += 1
            continue
        table = ref["table"]
        rows = []
        start = cursor
        while cursor < len(sources) and sources[cursor].get("source_ref", {}).get("table") == table:
            rows.append(sources[cursor])
            cursor += 1
        header = _grid_row(rows[0])
        if not header or rows[0].get("truncated"):
            continue
        batches = [cell for cell in header if _norm(cell["text"]) in _ALIASES["batch"]]
        times = [cell for cell in header if _TIMEPOINT.fullmatch(cell["text"].strip())]
        if len(batches) != 1 or len(times) < 2:
            continue
        batch_column = batches[0]["column"]
        batch_span = batches[0]["span"]
        item_headers = [cell for cell in header if _norm(cell["text"]) in _ALIASES["test"]]
        item_column = item_headers[0]["column"] if len(item_headers) == 1 else None
        if batch_span == 2 and not item_column:
            item_column = batch_column + 1
        time_columns = {column: cell for cell in times for column in range(cell["column"], cell["column"]+cell["span"])}
        if item_column is None:
            unnamed = [cell for cell in header if not cell["text"].strip() and cell["span"] == 1
                       and batch_column < cell["column"] < min(time_columns)]
            if len(unnamed) == 1:
                item_column = unnamed[0]["column"]
        if batch_column in time_columns or item_column in time_columns:
            continue
        context = sources[start-1] if start > 0 and not sources[start-1].get("source_ref", {}).get("table") else None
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
            if not batch:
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
                identifier = sha256(json.dumps([section.get("id"), table, row["source_ref"].get("row"), column, test, result], ensure_ascii=False).encode()).hexdigest()[:24]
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
    return output
