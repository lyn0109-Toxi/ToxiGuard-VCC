"""Bounded local Excel receipt and explicit validation-summary mapping.

No formulas, macros, external links, units or statistical summaries are executed
or inferred. Raw cells and any formula cache remain separate source evidence.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, time
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import PurePosixPath
import re
import struct
import unicodedata
import xml.etree.ElementTree as ET
from zipfile import BadZipFile, ZipFile

MAX_BYTES = 10 * 1024 * 1024
MAX_UNCOMPRESSED = 40 * 1024 * 1024
MAX_PART_BYTES = 16 * 1024 * 1024
MAX_FILES, MAX_SHEETS, MAX_ROWS, MAX_COLS, MAX_CELLS = 512, 20, 2000, 64, 60000
MAX_TEXT = 8000
FIELDS = ("Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note")
NUMERIC_FIELDS = {"Result", "Lower", "Upper"}
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$")


class ExcelImportError(ValueError):
    """Workbook or explicitly mapped data cannot be safely interpreted."""


def _canonical(value) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")


def context_fingerprint(profile_key: str, context: dict) -> str:
    if not isinstance(profile_key, str) or not profile_key or not isinstance(context, dict):
        raise ExcelImportError("A current validation profile and context are required")
    try:
        return sha256(_canonical({"profile_key": profile_key, "context": context})).hexdigest()
    except (TypeError, ValueError, UnicodeError) as exc:
        raise ExcelImportError("Invalid validation context") from exc


def _norm(value) -> str:
    return unicodedata.normalize("NFC", str(value)).strip().casefold()


def column_letter(number: int) -> str:
    text = ""
    while number:
        number, rem = divmod(number - 1, 26)
        text = chr(65 + rem) + text
    return text


def _scalar(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, str) and len(value) > MAX_TEXT:
        raise ExcelImportError("A cell exceeds the text limit")
    if isinstance(value, float) and not math.isfinite(value):
        raise ExcelImportError("Nonfinite cell values are not supported")
    return value


def _cell(value, kind: str, coordinate: str, number_format="", *, formula=None, cached=None, cache_status="") -> dict:
    value, cached = _scalar(value), _scalar(cached)
    if kind == "text":
        kind = "blank_text" if value == "" else "dash" if value in {"-", "--", "–", "—"} else "text"
    return {"coordinate": coordinate, "kind": kind, "raw": value, "number_format": number_format,
            "formula": formula, "cached": cached, "cache_status": cache_status}


def _zip_preflight(blob: bytes) -> dict:
    merged, extents = {}, {}
    try:
        with ZipFile(BytesIO(blob)) as archive:
            members = archive.infolist()
            if len(members) > MAX_FILES:
                raise ExcelImportError("Too many workbook package parts")
            names, total, xml_cells = set(), 0, 0
            for item in members:
                name = item.filename
                if name in names or name.startswith(("/", "\\")) or ".." in PurePosixPath(name).parts or "\\" in name:
                    raise ExcelImportError("Duplicate or ambiguous package parts")
                names.add(name)
                total += item.file_size
                if item.flag_bits & 1 or item.file_size > MAX_PART_BYTES or total > MAX_UNCOMPRESSED:
                    raise ExcelImportError("Encrypted or oversized workbook package")
                if item.file_size and (not item.compress_size or item.file_size / item.compress_size > 250):
                    raise ExcelImportError("Workbook package compression exceeds the limit")
                if "vbaproject" in name.lower() or "/macrosheets/" in name.lower():
                    raise ExcelImportError("Macro workbook parts are not supported")
                if name.endswith((".xml", ".rels")):
                    content = archive.read(item)
                    if b"<!DOCTYPE" in content.upper() or b"<!ENTITY" in content.upper():
                        raise ExcelImportError("XML entities are not supported")
                    if name.startswith("xl/worksheets/") and name.endswith(".xml"):
                        seen_cells, ranges = set(), []
                        max_row, max_col = 0, 0
                        for _, element in ET.iterparse(BytesIO(content), events=("end",)):
                            tag = element.tag.rsplit("}", 1)[-1]
                            if tag == "c":
                                address = element.attrib.get("r", "")
                                if address in seen_cells:
                                    raise ExcelImportError("Duplicate worksheet cell coordinates")
                                seen_cells.add(address)
                                coordinate = re.fullmatch(r"([A-Z]{1,3})([1-9]\d*)", element.attrib.get("r", ""))
                                if coordinate is None:
                                    raise ExcelImportError("Ambiguous worksheet cell coordinates")
                                col = 0
                                for letter in coordinate[1]:
                                    col = col * 26 + ord(letter) - 64
                                _bounds(int(coordinate[2]), col, 0)
                                max_row = max(max_row, int(coordinate[2]))
                                max_col = max(max_col, col)
                                xml_cells += 1
                                if xml_cells > MAX_CELLS:
                                    raise ExcelImportError("Workbook cell count exceeds the import limit")
                            elif tag == "mergeCell":
                                if len(ranges) >= 1000:
                                    raise ExcelImportError("Too many merged cell ranges")
                                ranges.append(element.attrib.get("ref", ""))
                            element.clear()
                        merged[name] = ranges
                        extents[name] = (max_row, max_col)
            if "xl/workbook.xml" not in names or "[Content_Types].xml" not in names:
                raise ExcelImportError("The file is not an XLSX workbook")
        return {"merged": merged, "extents": extents}
    except ExcelImportError:
        raise
    except (BadZipFile, OSError, RuntimeError, ValueError, ET.ParseError) as exc:
        raise ExcelImportError("The workbook package cannot be read") from exc


def _bounds(rows: int, cols: int, total: int) -> int:
    if rows > MAX_ROWS or cols > MAX_COLS or rows < 0 or cols < 0:
        raise ExcelImportError("Sheet dimensions exceed the import limit")
    total += rows * cols
    if total > MAX_CELLS:
        raise ExcelImportError("Workbook cell count exceeds the import limit")
    return total


def _read_xlsx(blob: bytes) -> list[dict]:
    from openpyxl import load_workbook
    from openpyxl.utils.cell import range_boundaries
    preflight = _zip_preflight(blob)
    merged, extents = preflight["merged"], preflight["extents"]
    formulas = values = None
    try:
        formulas = load_workbook(BytesIO(blob), read_only=True, data_only=False, keep_links=False)
        values = load_workbook(BytesIO(blob), read_only=True, data_only=True, keep_links=False)
        if len(formulas.worksheets) > MAX_SHEETS:
            raise ExcelImportError("Too many workbook sheets")
        result, total = [], 0
        for sheet in formulas.worksheets:
            _bounds(sheet.max_row or 0, sheet.max_column or 0, 0)
            path = sheet._worksheet_path.lstrip("/")
            actual_rows, actual_cols = extents.get(path, (0, 0))
            total = _bounds(actual_rows, actual_cols, total)
            ranges = [(ref, range_boundaries(ref)) for ref in merged.get(path, [])]
            rows = []
            cached_sheet = values[sheet.title]
            # Explicit XML extents prevent a missing/underdeclared optional
            # dimension from truncating cells or yielding ragged input rows.
            formula_rows = sheet.iter_rows(max_row=actual_rows, max_col=actual_cols) if actual_rows and actual_cols else []
            cached_rows = cached_sheet.iter_rows(max_row=actual_rows, max_col=actual_cols) if actual_rows and actual_cols else []
            for row_index, (raw_row, cache_row) in enumerate(zip(formula_rows, cached_rows), 1):
                if row_index > MAX_ROWS or len(raw_row) > MAX_COLS:
                    raise ExcelImportError("Actual sheet dimensions exceed the import limit")
                cells = []
                for col, (cell, cache) in enumerate(zip(raw_row, cache_row), 1):
                    raw, formula, cached, status = cell.value, None, None, ""
                    if cell.data_type == "f":
                        kind, formula, cached = "formula", raw, cache.value
                        status = "cached_error" if cache.data_type == "e" else "no_cache" if cached is None else "cache_snapshot_unverified"
                    elif cell.data_type == "e":
                        kind = "error"
                    elif raw is None:
                        kind = "text" if cell.data_type == "inlineStr" else "blank"
                        raw = "" if kind == "text" else None
                    elif isinstance(raw, bool):
                        kind = "boolean"
                    elif cell.is_date:
                        kind = "date"
                    elif isinstance(raw, (float, int)):
                        kind = "number"
                    else:
                        kind = "text"
                    item = _cell(raw, kind, f"{column_letter(col)}{row_index}", cell.number_format,
                                 formula=formula, cached=cached, cache_status=status)
                    for ref, (c1, r1, c2, r2) in ranges:
                        if r1 <= row_index <= r2 and c1 <= col <= c2:
                            item["merged_range"] = ref
                    cells.append(item)
                rows.append(cells)
            # Some valid producers omit the optional worksheet dimension. In
            # read-only mode openpyxl then returns None even after yielding
            # every typed row. The actual bounded cells own the usable extent.
            actual_rows = len(rows)
            actual_cols = max((len(row) for row in rows), default=0)
            _bounds(actual_rows, actual_cols, 0)
            result.append({"name": sheet.title, "max_row": actual_rows, "max_column": actual_cols, "rows": rows})
        return result
    finally:
        if formulas is not None:
            formulas.close()
        if values is not None:
            values.close()


def _xls_formulas(book, index: int) -> dict:
    """Preflight bounded BIFF records and identify formulas before loading cells.

    xlrd exposes cached values, not formula expressions. We retain BIFF token
    bytes as provenance rather than pretending the cached result is a literal.
    """
    memory, positions = getattr(book, "mem", None), getattr(book, "_sh_abs_posn", None)
    if memory is None or not positions or book.biff_version < 50:
        raise ExcelImportError("This legacy Excel format cannot preserve formula provenance")
    pos, found, records = positions[index], {}, 0
    while pos + 4 <= len(memory):
        code, length = struct.unpack_from("<HH", memory, pos)
        pos += 4
        records += 1
        if records > 100000 or pos + length > len(memory):
            raise ExcelImportError("Invalid legacy workbook record bounds")
        payload = memory[pos:pos + length]
        pos += length
        if code == 0x0200:
            if book.biff_version >= 80 and length >= 12:
                _, last_row, _, last_col = struct.unpack_from("<IIHH", payload)
            elif length >= 8:
                _, last_row, _, last_col = struct.unpack_from("<HHHH", payload)
            else:
                raise ExcelImportError("Invalid legacy sheet dimensions")
            _bounds(last_row, last_col, 0)
        if code == 0x0208 and length >= 2 and struct.unpack_from("<H", payload)[0] >= MAX_ROWS:
            raise ExcelImportError("Legacy sheet row count exceeds the limit")
        if code == 0x0006:
            if length < 22:
                raise ExcelImportError("Invalid legacy formula record")
            row, col = struct.unpack_from("<HH", payload)
            if row >= MAX_ROWS or col >= MAX_COLS:
                raise ExcelImportError("Legacy formula coordinates exceed the limit")
            found[(row, col)] = bytes(payload[20:]).hex()
        if code == 0x000A:
            return found
    raise ExcelImportError("Legacy sheet has no bounded end record")


def _read_xls(blob: bytes) -> list[dict]:
    import xlrd
    book = xlrd.open_workbook(file_contents=blob, on_demand=True, formatting_info=True)
    try:
        if book.nsheets > MAX_SHEETS:
            raise ExcelImportError("Too many workbook sheets")
        result, total = [], 0
        for index in range(book.nsheets):
            formulas = _xls_formulas(book, index)
            sheet = book.sheet_by_index(index)
            total = _bounds(sheet.nrows, sheet.ncols, total)
            rows = []
            for row in range(sheet.nrows):
                cells = []
                for col in range(sheet.ncols):
                    cell = sheet.cell(row, col)
                    raw = cell.value
                    kind = {0: "blank", 1: "text", 2: "number", 3: "date", 4: "boolean", 5: "error", 6: "blank"}[cell.ctype]
                    if kind == "blank":
                        raw = None
                    elif kind == "date":
                        raw = xlrd.xldate_as_datetime(raw, book.datemode).isoformat()
                    elif kind == "boolean":
                        raw = bool(raw)
                    elif kind == "error":
                        raw = xlrd.error_text_from_code.get(raw, "Excel error")
                    fmt = book.format_map[book.xf_list[cell.xf_index].format_key].format_str
                    if (row, col) in formulas:
                        status = "cached_error" if kind == "error" else "cached_empty_or_unavailable" if raw in (None, "") else "cache_snapshot_unverified"
                        item = _cell(None, "formula", f"{column_letter(col + 1)}{row + 1}", fmt,
                                     formula="BIFF formula tokens (not evaluated)", cached=raw, cache_status=status)
                        item["formula_tokens_hex"] = formulas[(row, col)]
                    else:
                        item = _cell(raw, kind, f"{column_letter(col + 1)}{row + 1}", fmt)
                    for r1, r2, c1, c2 in sheet.merged_cells:
                        if r1 <= row < r2 and c1 <= col < c2:
                            item["merged_range"] = f"{column_letter(c1 + 1)}{r1 + 1}:{column_letter(c2)}{r2}"
                    cells.append(item)
                rows.append(cells)
            result.append({"name": sheet.name, "max_row": sheet.nrows, "max_column": sheet.ncols, "rows": rows})
            book.unload_sheet(index)
        return result
    finally:
        book.release_resources()


def read_workbook(blob: bytes, filename: str) -> dict:
    if not isinstance(blob, bytes) or not blob or len(blob) > MAX_BYTES:
        raise ExcelImportError("Select a nonempty Excel file of at most 10 MB")
    extension = filename.rsplit(".", 1)[-1].lower() if isinstance(filename, str) else ""
    try:
        if extension == "xlsx" and blob.startswith(b"PK"):
            sheets = _read_xlsx(blob)
        elif extension == "xls" and blob.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            sheets = _read_xls(blob)
        else:
            raise ExcelImportError("The extension and Excel file signature must match")
    except ExcelImportError:
        raise
    except Exception as exc:
        raise ExcelImportError("The Excel file is invalid, encrypted, or unsupported") from exc
    names = [_norm(sheet["name"]) for sheet in sheets]
    if not names or len(set(names)) != len(names):
        raise ExcelImportError("Duplicate or ambiguous sheet names")
    return {"schema": 1, "filename": filename.replace("\\", "/").rsplit("/", 1)[-1],
            "sha256": sha256(blob).hexdigest(), "format": extension, "sheets": sheets,
            "formula_policy": "Never executed; cached values are source snapshots, not recalculated or verified results"}


def sheet_headers(workbook: dict, sheet_name: str, header_row: int) -> list[dict]:
    sheet = next((s for s in workbook["sheets"] if s["name"] == sheet_name), None)
    if sheet is None or type(header_row) is not int or not 1 <= header_row <= len(sheet["rows"]):
        raise ExcelImportError("Select a sheet and a valid 1-based header row")
    result, seen = [], set()
    for index, cell in enumerate(sheet["rows"][header_row - 1], 1):
        if cell["kind"] in {"error", "formula", "boolean", "date"} or cell.get("merged_range"):
            raise ExcelImportError("A header contains an error or ambiguous cell type")
        header = "" if cell["raw"] is None else str(cell["raw"])
        key = _norm(header)
        if key and key in seen:
            raise ExcelImportError("Duplicate or ambiguous header names")
        if key:
            seen.add(key)
        result.append({"column": column_letter(index), "index": index - 1, "header": header})
    return result


def suggest_mapping(headers: list[dict]) -> dict[str, str]:
    """Suggest only exact, unique header aliases; never infer missing fields."""
    aliases = {
        "Item": {"item", "test", "항목", "시험항목", "시험 항목"},
        "Result": {"result", "결과", "결과값", "결과 값"},
        "Unit": {"unit", "units", "단위"},
        "Rule": {"rule", "규칙", "비교 규칙", "비교규칙"},
        "Lower": {"lower", "lower limit", "하한"},
        "Upper": {"upper", "upper limit", "상한"},
        "Note": {"note", "comment", "비고"},
    }
    result = {}
    for field, names in aliases.items():
        matches = [h["column"] for h in headers if _norm(h["header"]) in names]
        result[field] = matches[0] if len(matches) == 1 else ""
    return result


def _numeric(cell: dict, *, numeric_text: bool, cached_formulas: bool, percent_mode: str):
    kind = cell["kind"]
    if kind == "error" or cell.get("cache_status") == "cached_error":
        raise ExcelImportError("A mapped cell contains an Excel error")
    if kind in {"blank", "blank_text", "dash"}:
        return cell["raw"], False
    value = cell["raw"]
    if kind == "formula":
        if not cached_formulas or cell.get("cache_status") != "cache_snapshot_unverified":
            return None, False
        value = cell["cached"]
    if isinstance(value, bool) or kind == "date":
        raise ExcelImportError("Boolean/date cells cannot be mapped as numbers")
    if isinstance(value, str):
        if value.strip().casefold() in {"nan", "+nan", "-nan", "inf", "+inf", "-inf", "infinity", "+infinity", "-infinity"}:
            raise ExcelImportError("Nonfinite numeric text is not supported")
        if not _NUMBER.fullmatch(value.strip()):
            if any(c.isdigit() for c in value) and not re.fullmatch(r"[<>≤≥]\s*[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?", value.strip()):
                raise ExcelImportError("Ambiguous numeric text or embedded unit; map a plain number and an explicit unit")
            return value, False
        if not numeric_text:
            raise ExcelImportError("Numeric text requires explicit conversion approval")
        value = float(value.strip())
    if not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ExcelImportError("A mapped numeric value is invalid or nonfinite")
    fmt = re.sub(r'"[^"]*"|\\.', "", cell.get("number_format", ""))
    if "%" in fmt:
        if percent_mode not in {"stored", "display"}:
            raise ExcelImportError("Choose stored fraction or displayed percent for percent-formatted cells")
        if percent_mode == "display":
            value *= 100
    if not math.isfinite(value):
        raise ExcelImportError("Numeric conversion overflow")
    return value, True


def map_sheet(workbook: dict, sheet_name: str, header_row: int | None, mapping: dict,
              *, profile_key: str, context: dict, unit_mode: str = "column", unit_constant: str = "",
              unitless_blanks: bool = False, numeric_text: bool = False,
              cached_formulas: bool = False, percent_mode: str = "reject", end_row: int | None = None,
              start_row: int | None = None, item_mode: str = "column") -> dict:
    """Map an explicit table or headerless cell block, without filling merges.

    ``header_row=None`` requires a deliberate start row. Coordinate identifiers
    are opt-in source locators; they do not assert sample or independent-run IDs.
    """
    sheet = next((s for s in workbook["sheets"] if s["name"] == sheet_name), None)
    if sheet is None:
        raise ExcelImportError("Select a sheet")
    if header_row is None:
        if type(start_row) is not int or not 1 <= start_row <= len(sheet["rows"]):
            raise ExcelImportError("A headerless block requires an explicit first data row")
        headers = [{"column": column_letter(i + 1), "index": i, "header": ""} for i in range(sheet["max_column"])]
    else:
        headers = sheet_headers(workbook, sheet_name, header_row)
        if start_row is None:
            start_row = header_row + 1
        if type(start_row) is not int or not header_row < start_row <= len(sheet["rows"]):
            raise ExcelImportError("Select a first data row after the header")
    if item_mode not in {"column", "coordinate"}:
        raise ExcelImportError("Choose a mapped item identifier or an explicit source-coordinate identifier")
    columns = {h["column"]: h["index"] for h in headers}
    if not isinstance(mapping, dict) or set(mapping) - set(FIELDS):
        raise ExcelImportError("Unknown target mapping fields")
    chosen = {field: col for field, col in mapping.items() if col}
    required = {"Item", "Result"} if item_mode == "column" else {"Result"}
    if not required.issubset(chosen) or any(col not in columns for col in chosen.values()):
        raise ExcelImportError("Explicit Item and Result column mappings are required")
    if item_mode == "coordinate" and "Item" in chosen:
        raise ExcelImportError("Do not map an Item column when source-coordinate identifiers are selected")
    if len(set(chosen.values())) != len(chosen):
        raise ExcelImportError("One source column cannot ambiguously fill multiple target fields")
    if unit_mode not in {"column", "constant", "unitless"} or unit_mode == "column" and "Unit" not in chosen:
        raise ExcelImportError("Explicit unit mapping or a declared constant/unitless basis is required")
    if unit_mode == "constant" and not unit_constant.strip():
        raise ExcelImportError("Enter the declared unit")
    scope = context_fingerprint(profile_key, context)
    if end_row is None:
        end_row = len(sheet["rows"])
    if type(end_row) is not int or not start_row <= end_row <= len(sheet["rows"]):
        raise ExcelImportError("Select a valid last data row at or after the first data row")
    rows, provenance, seen = [], [], set()
    for row_number, source_row in enumerate(sheet["rows"][start_row - 1:end_row], start_row):
        selected = {field: deepcopy(source_row[columns[col]]) for field, col in chosen.items()}
        if any(cell.get("merged_range") for cell in selected.values()):
            raise ExcelImportError("Mapped merged cells are ambiguous; select explicit unmerged row identifiers and values")
        if item_mode == "column" and all(cell["kind"] in {"blank", "blank_text"} for cell in selected.values()):
            continue
        if any(cell["kind"] == "error" or cell.get("cache_status") == "cached_error" for cell in selected.values()):
            raise ExcelImportError(f"A mapped cell contains an Excel error at row {row_number}")
        if item_mode == "coordinate":
            item = f"{sheet_name}!{selected['Result']['coordinate']}"
        else:
            item_cell = selected["Item"]
            if item_cell["kind"] not in {"text", "number"} or item_cell["raw"] is None or not str(item_cell["raw"]).strip():
                raise ExcelImportError(f"A row needs an unambiguous item identifier at row {row_number}")
            item = str(item_cell["raw"])
        if _norm(item) in seen:
            raise ExcelImportError("Duplicate item labels need explicit row identifiers before summary import")
        seen.add(_norm(item))
        out = {"Item": item, "Result": None, "Unit": "", "Rule": "info", "Lower": None, "Upper": None, "Note": ""}
        result_numeric = False
        for field, cell in selected.items():
            if field in NUMERIC_FIELDS:
                value, is_numeric = _numeric(cell, numeric_text=numeric_text, cached_formulas=cached_formulas, percent_mode=percent_mode)
                if field != "Result" and value not in (None, "") and not is_numeric:
                    raise ExcelImportError("Mapped limits must be numbers or blank")
                out[field] = value
                if field == "Result":
                    result_numeric = is_numeric
            elif field != "Item":
                if cell["kind"] not in {"text", "blank_text", "blank", "dash"}:
                    raise ExcelImportError(f"{field} requires literal text, not formulas or numbers")
                out[field] = cell["raw"] or ""
        if unit_mode != "column":
            out["Unit"] = unit_constant if unit_mode == "constant" else ""
        elif not out["Unit"].strip() and not unitless_blanks:
            raise ExcelImportError("A unit is blank; explicitly declare blank units dimensionless")
        rule = str(out["Rule"]).strip().lower() or "info"
        if rule not in {"info", "between", "gte", "lte"}:
            raise ExcelImportError("Rule must explicitly be info, between, gte or lte")
        lower, upper = out["Lower"], out["Upper"]
        if rule == "between" and (lower is None or lower == "" or upper is None or upper == "" or lower > upper):
            raise ExcelImportError("A between rule requires explicit ordered lower and upper limits")
        if rule == "gte" and (lower is None or lower == "" or upper not in (None, "")):
            raise ExcelImportError("A gte rule requires an explicit lower limit only")
        if rule == "lte" and (upper is None or upper == "" or lower not in (None, "")):
            raise ExcelImportError("An lte rule requires an explicit upper limit only")
        formula_used = any(cell["kind"] == "formula" for field, cell in selected.items() if field in NUMERIC_FIELDS)
        out["Rule"] = rule if result_numeric and not formula_used else "info"
        coordinates = ", ".join(f"{field}:{cell['coordinate']}" for field, cell in selected.items())
        out.update({"Source file": workbook["filename"], "Source sheet": sheet_name, "Source cells": coordinates,
                    "Source SHA256": workbook["sha256"], "Import context": scope,
                    "Row identifier basis": "Source coordinate only; not a sample/run ID" if item_mode == "coordinate" else "Mapped source Item",
                    "Import status": "Formula cache unverified · Info only" if formula_used else "Source snapshot · review required"})
        for field, cell in selected.items():
            cell.update({"field": field, "sheet": sheet_name, "source_sha256": workbook["sha256"]})
            cell["cell_hash"] = sha256(_canonical(cell)).hexdigest()
        rows.append(out)
        provenance.append({"source_row": row_number, "source_cells": selected, "source_rule": rule,
                           "numeric_text_conversion": numeric_text, "percent_mode": percent_mode,
                           "unit_mode": unit_mode, "unit_constant": unit_constant, "item_mode": item_mode})
    if not rows:
        raise ExcelImportError("The selected mapping contains no data rows")
    packet = {"schema": 1, "profile_key": profile_key, "context": deepcopy(context), "context_fingerprint": scope,
              "source": {"filename": workbook["filename"], "sha256": workbook["sha256"], "format": workbook["format"],
                         "sheet": sheet_name, "header_row": header_row, "end_row": end_row}, "mapping": deepcopy(chosen),
              "rows": rows, "provenance": provenance, "stale": False, "formula_policy": workbook["formula_policy"]}
    packet["source"].update(start_row=start_row, layout="cell_block" if header_row is None else "header_table", item_mode=item_mode)
    packet["import_id"] = sha256(_canonical(packet)).hexdigest()
    return packet


def apply_to_tables(tables: dict, packet: dict, profile_key: str, context: dict) -> dict:
    """Copy-on-apply; replace exactly one active table without inheriting limits."""
    import pandas as pd
    if packet.get("profile_key") != profile_key or packet.get("context_fingerprint") != context_fingerprint(profile_key, context):
        raise ExcelImportError("The preview belongs to a different validation context")
    if profile_key not in tables:
        raise ExcelImportError("Initialize the active validation table before importing")
    changed = {key: value.copy(deep=True) for key, value in tables.items()}
    frame = pd.DataFrame(deepcopy(packet["rows"]))
    if "Comment" in tables[profile_key].columns and "Note" not in tables[profile_key].columns:
        frame = frame.rename(columns={"Note": "Comment"})
    changed[profile_key] = frame
    return changed


REVIEW_BUILD = "validation-workbook-review-2026-12-14.3-coa"
MAX_REVIEW_SERIES = 200
MAX_REVIEW_POINT_SLOTS = 10000
_X_LABELS = {"보정후실제농도", "실제농도", "보정농도", "correctedconcentration", "actualconcentration"}
_Y_LABELS = {"피크면적", "피크넓이", "응답", "peakarea", "response", "instrumentresponse"}
_SUMMARY_LABELS = {
    "직선성/범위": "linearity", "직선성": "linearity", "linearity": "linearity",
    "정확성": "accuracy", "accuracy": "accuracy", "반복정밀성": "repeatability", "repeatability": "repeatability",
    "중간정밀성": "intermediate", "intermediateprecision": "intermediate", "특이성": "specificity", "specificity": "specificity",
    "완건성": "robustness", "robustness": "robustness", "loq확인": "loq", "계산검토": "overall",
}


def _label_key(value) -> str:
    return re.sub(r"\s+", "", _norm(value))


def _source_cell(workbook: dict, sheet: dict, cell: dict) -> dict:
    return {"filename": workbook["filename"], "source_sha256": workbook["sha256"], "sheet": sheet["name"], **deepcopy(cell)}


def _source_value(cell: dict) -> dict:
    """Keep a workbook's cached statement distinct from an independent result."""
    if cell.get("kind") == "formula":
        value = cell.get("cached") if cell.get("cache_status") == "cache_snapshot_unverified" else None
        return {"value": value, "role": "formula_cache_unverified", "available": value not in (None, "")}
    value = cell.get("raw")
    return {"value": value, "role": "source_literal", "available": cell.get("kind") in {"number", "text"} and value not in (None, "")}


def _raw_number(cell: dict) -> tuple[float | None, str]:
    if cell.get("merged_range"):
        return None, "merged_input"
    if cell.get("kind") != "number" or isinstance(cell.get("raw"), bool):
        return None, "formula_input_not_executed" if cell.get("kind") == "formula" else "missing_or_nonnumeric_input"
    value = cell["raw"]
    try:
        number = float(value) if isinstance(value, (float, int)) else None
    except (OverflowError, ValueError):
        number = None
    if number is None or not math.isfinite(number):
        return None, "nonfinite_input"
    if "%" in re.sub(r'"[^\"]*"|\\.', "", cell.get("number_format", "")):
        return None, "percent_basis_not_selected"
    return number, ""


def _ols_values(points: list[dict]) -> dict:
    """Unweighted ordinary least squares from paired literal cells, never Excel evaluation."""
    available = [p for p in points if p["usable"]]
    if len(available) < 2:
        return {"status": "insufficient_points", "n": len(available), "slope": None, "intercept": None, "r2": None, "predictions": []}
    xs, ys = [p["x"] for p in available], [p["y"] for p in available]
    mx, my = math.fsum(xs) / len(xs), math.fsum(ys) / len(ys)
    sxx = math.fsum((x - mx) ** 2 for x in xs)
    if sxx <= 0:
        return {"status": "constant_x", "n": len(xs), "slope": None, "intercept": None, "r2": None, "predictions": []}
    slope = math.fsum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    intercept = my - slope * mx
    predictions = [{"point_id": p["id"], "x": p["x"], "observed": p["y"], "predicted": slope * p["x"] + intercept,
                    "residual": p["y"] - (slope * p["x"] + intercept)} for p in available]
    sst = math.fsum((y - my) ** 2 for y in ys)
    sse = math.fsum(p["residual"] ** 2 for p in predictions)
    r2 = 1 - sse / sst if sst > 0 else None
    if not all(math.isfinite(v) for v in (slope, intercept, sse, sst)) or r2 is not None and not math.isfinite(r2):
        return {"status": "numeric_range_unavailable", "n": len(xs), "slope": None, "intercept": None, "r2": None, "predictions": []}
    return {"status": "calculated" if sst > 0 else "constant_y_r2_undefined", "n": len(xs), "slope": slope, "intercept": intercept,
            "r2": r2, "predictions": predictions, "method": "Unweighted OLS with intercept over paired literal source cells",
            "review_status": "calculation_only; acceptance_and_independent_preparation_unconfirmed"}


def _ols(points: list[dict]) -> dict:
    try:
        return _ols_values(points)
    except (OverflowError, ValueError, ZeroDivisionError):
        return {"status": "numeric_range_unavailable", "n": sum(p["usable"] for p in points), "slope": None, "intercept": None, "r2": None, "predictions": []}


def _vertical_calibrations(workbook, sheet, *, max_series, max_points):
    """Read an explicitly labelled concentration/response column table."""
    found = []
    rows = sheet.get("rows", [])
    for ri, row in enumerate(rows):
        id_columns = [ci for ci, cell in enumerate(row) if cell.get("kind") == "text" and _label_key(cell.get("raw")) in {"표준농도단계", "standardlevel"}]
        x_columns = [ci for ci, cell in enumerate(row) if cell.get("kind") == "text" and re.fullmatch(r"(?:농도|concentration)\s*\(([^()]+)\)", str(cell.get("raw", "")).strip(), re.I)]
        y_columns = [ci for ci, cell in enumerate(row) if cell.get("kind") == "text" and re.fullmatch(r"(?:응답|응답비|response|responseratio)\s*(?:\([^()]+\))?", str(cell.get("raw", "")).strip(), re.I)]
        if len(id_columns) != 1 or len(x_columns) != 1 or len(y_columns) != 1:
            continue
        pid, xc, yc = id_columns[0], x_columns[0], y_columns[0]
        if any(row[ci].get("merged_range") for ci in (pid, xc, yc)):
            continue
        identifier = "vcal_"+sha256(_canonical([workbook["sha256"], sheet["name"], row[xc]["coordinate"], row[yc]["coordinate"]])).hexdigest()[:20]
        points = []
        for rr in range(ri+1, len(rows)):
            if max(pid, xc, yc) >= len(rows[rr]):
                break
            level_cell, x_cell, y_cell = [rows[rr][ci] for ci in (pid, xc, yc)]
            level = str(level_cell.get("raw", "")).strip() if level_cell.get("kind") == "text" else ""
            valid_level = re.fullmatch(r"(?:L|Level\s*)[1-9]\d?", level, re.I)
            if level and not valid_level:
                break
            if sum(len(item["points"]) for item in found)+len(points) >= max_points:
                return None
            x, xr = _raw_number(x_cell); y, yr = _raw_number(y_cell)
            reasons = list(dict.fromkeys(reason for reason in (xr, yr, "missing_standard_level" if not valid_level else "") if reason))
            points.append({"id": identifier+"_"+str(rr+1), "level": level or str(rr+1), "x": x, "y": y,
                           "usable": not reasons, "hold_reasons": reasons,
                           "x_source": _source_cell(workbook, sheet, x_cell), "y_source": _source_cell(workbook, sheet, y_cell),
                           "level_source": _source_cell(workbook, sheet, level_cell)})
        if not points:
            continue
        if len(found) >= max_series:
            return None
        regression = _ols(points)
        unit = re.fullmatch(r"(?:농도|concentration)\s*\(([^()]+)\)", str(row[xc]["raw"]).strip(), re.I)[1]
        cached_metrics = []
        summary_row = ri+1+len(points)
        if summary_row < len(rows) and pid < len(rows[summary_row]) and _label_key(rows[summary_row][pid].get("raw")) in {"r²", "r2"}:
            source = rows[summary_row][xc]
            value = _source_value(source)
            number = value["value"]
            match = math.isclose(regression["r2"], number, rel_tol=1e-8, abs_tol=1e-8) if isinstance(regression.get("r2"), (float, int)) and isinstance(number, (float, int)) and not isinstance(number, bool) else None
            cached_metrics.append({"key": "r2", **value, "source": _source_cell(workbook, sheet, source), "independent_calculation_matches_snapshot": match})
        found.append({"id": identifier, "name": "직선성", "sheet": sheet["name"], "x_label": row[xc]["raw"], "y_label": row[yc]["raw"], "x_unit": unit,
                      "points": points, "expected_points": len(points), "usable_points": sum(point["usable"] for point in points), "regression": regression,
                      "source_metrics": cached_metrics, "x_label_source": _source_cell(workbook, sheet, row[xc]), "y_label_source": _source_cell(workbook, sheet, row[yc]),
                      "orientation": "vertical"})
    return found


def _review_scope(workbook, review_sheets):
    """Report linked method characteristics without implying whole-sheet review."""
    by_name = {sheet["name"]: sheet for sheet in review_sheets}
    inventory = []
    for source_sheet in workbook.get("sheets", []):
        analyzed = by_name.get(source_sheet["name"])
        linked = (["linearity"] if analyzed and analyzed.get("series") else [])
        if analyzed:
            linked += [kind for kind, panel in analyzed.get("panels", {}).items() if panel.get("groups") or panel.get("status") == "not_applicable"]
        unreviewed = []
        for row in source_sheet.get("rows", []):
            for cell in row:
                if cell.get("kind") != "text":
                    continue
                text = str(cell.get("raw", ""))
                if any(label in text for label in ("표준액 조제 및 함량 계산", "분해산물 정량 환산", "시간점별 용기 편차", "시간점별 용기편차", "가상 완제 시료", "특이성 / 바탕")):
                    unreviewed.append({"label": text, "source": _source_cell(workbook, source_sheet, cell), "reason": "outside_current_method_calculation_scope"})
        item = {"name": source_sheet["name"], "recognized": bool(analyzed), "rows": source_sheet.get("max_row", len(source_sheet.get("rows", []))),
                "columns": source_sheet.get("max_column", 0), "analyzed_sections": linked, "unreviewed_sections": unreviewed,
                "scope": "method_characteristics_only" if linked else "source_received_only"}
        inventory.append(item)
        if analyzed:
            analyzed["analyzed_sections"], analyzed["unreviewed_sections"] = deepcopy(linked), deepcopy(unreviewed)
    return inventory


def build_validation_review(workbook: dict) -> dict:
    """Find labelled calibration blocks, with no guessed X/Y or executed formulas.

    Corrected/actual concentration rows are paired only with a nearby response
    row in the same sheet and label column. Theoretical/planned concentrations
    never substitute for actual concentrations. Every expected level, including
    blanks and held formula cells, remains traceable.
    """
    sheets, detection_holds = [], []
    series_total = point_slots_total = 0
    limit_exceeded = False
    for sheet in workbook.get("sheets", []):
        rows = sheet.get("rows", [])
        series, statements, metadata = [], [], []
        ambiguous_rows = set()
        for ri, row in enumerate(rows):
            for labels, reason in ((_X_LABELS, "multiple_concentration_labels_in_row"), (_Y_LABELS, "multiple_response_labels_in_row")):
                matches = [c for c in row if c.get("kind") == "text" and not c.get("merged_range") and _label_key(c.get("raw")) in labels]
                if len(matches) > 1:
                    ambiguous_rows.add(ri)
                    detection_holds.append({"reason": reason, "source": _source_cell(workbook, sheet, matches[0]),
                                            "label_cells": [_source_cell(workbook, sheet, c) for c in matches]})
        for ri, row in enumerate(rows):
            for ci, cell in enumerate(row):
                if cell.get("kind") != "text" or cell.get("merged_range"):
                    continue
                label = _label_key(cell.get("raw"))
                if label in _SUMMARY_LABELS and ci + 1 < len(row):
                    other = row[ci + 1]
                    if other.get("kind") not in {"blank", "blank_text"}:
                        statements.append({"key": _SUMMARY_LABELS[label], "label": cell["raw"], **_source_value(other),
                                           "source": _source_cell(workbook, sheet, other), "label_source": _source_cell(workbook, sheet, cell)})
                if label in {"농도단위(공통표)", "농도단위", "concentrationunit", "최소r²", "minimumr²", "제품/함량/배치", "시험법id/버전"} and ci + 1 < len(row):
                    metadata.append({"label": cell["raw"], **_source_value(row[ci + 1]), "source": _source_cell(workbook, sheet, row[ci + 1])})
                if label not in _X_LABELS or ri in ambiguous_rows:
                    continue
                candidates = [index for index in range(ri + 1, min(ri + 3, len(rows)))
                              if ci < len(rows[index]) and rows[index][ci].get("kind") == "text" and _label_key(rows[index][ci].get("raw")) in _Y_LABELS]
                if not candidates:
                    continue
                intervening_x = any(ci < len(rows[index]) and rows[index][ci].get("kind") == "text" and _label_key(rows[index][ci].get("raw")) in _X_LABELS
                                    for index in range(ri + 1, candidates[-1]))
                if len(candidates) != 1 or intervening_x:
                    detection_holds.append({"reason": "intervening_concentration_row" if intervening_x else "ambiguous_response_rows",
                                            "source": _source_cell(workbook, sheet, cell),
                                            "response_candidates": [_source_cell(workbook, sheet, rows[index][ci]) for index in candidates]})
                    continue
                yri = candidates[0]
                if yri in ambiguous_rows:
                    continue
                headers = []
                for prior in range(max(0, ri - 20), ri):
                    found = [(j, c) for j, c in enumerate(rows[prior]) if j > ci and c.get("kind") == "text" and re.fullmatch(r"(?:L|Level\s*)[1-9]\d?", str(c.get("raw", "")).strip(), re.I)]
                    if len(found) >= 2:
                        headers = found
                if headers:
                    columns = [j for j, _ in headers]
                else:
                    columns = [j for j in range(ci + 1, min(len(row), len(rows[yri])))
                               if row[j].get("kind") not in {"blank", "blank_text"} or rows[yri][j].get("kind") not in {"blank", "blank_text"}]
                if not columns:
                    continue
                if series_total + 1 > MAX_REVIEW_SERIES or point_slots_total + len(columns) > MAX_REVIEW_POINT_SLOTS:
                    detection_holds.append({"reason": "review_resource_limit_exceeded", "source": _source_cell(workbook, sheet, cell),
                                            "max_series": MAX_REVIEW_SERIES, "max_point_slots": MAX_REVIEW_POINT_SLOTS,
                                            "next_block_point_slots": len(columns), "discarded_series": series_total,
                                            "discarded_point_slots": point_slots_total, "partial_results_discarded": True})
                    limit_exceeded = True
                    break
                series_total += 1
                point_slots_total += len(columns)
                title_cells = [c for c in rows[ri - 1][:ci] if c.get("kind") == "text"] if ri else []
                title = str(title_cells[-1]["raw"]) if title_cells else f"Calibration {len(series) + 1}"
                sid = "vcal_" + sha256(_canonical([workbook["sha256"], sheet["name"], cell["coordinate"], rows[yri][ci]["coordinate"]])).hexdigest()[:20]
                points = []
                for j in columns:
                    xc, yc = row[j], rows[yri][j]
                    x, xr = _raw_number(xc); y, yr = _raw_number(yc)
                    reasons = list(dict.fromkeys(reason for reason in (xr, yr) if reason))
                    points.append({"id": sid + "_" + column_letter(j + 1), "level": next((c["raw"] for index, c in headers if index == j), column_letter(j + 1)),
                                   "x": x, "y": y, "usable": not reasons, "hold_reasons": reasons,
                                   "x_source": _source_cell(workbook, sheet, xc), "y_source": _source_cell(workbook, sheet, yc)})
                regression = _ols(points)
                cached_metrics = []
                if ri:
                    for prior in range(max(0, ri - 20), ri):
                        for j, header in enumerate(rows[prior]):
                            key = {"기울기": "slope", "slope": "slope", "절편": "intercept", "intercept": "intercept", "r²": "r2", "r2": "r2"}.get(_label_key(header.get("raw"))) if header.get("kind") == "text" else None
                            if key and j < len(rows[ri - 1]):
                                source = rows[ri - 1][j];value = _source_value(source)
                                calculated = regression.get(key)
                                source_number = value["value"]
                                match = math.isclose(calculated, source_number, rel_tol=1e-8, abs_tol=1e-8) if isinstance(calculated,(int,float)) and isinstance(source_number,(int,float)) and not isinstance(source_number,bool) else None
                                cached_metrics.append({"key": key, **value, "source": _source_cell(workbook, sheet, source), "independent_calculation_matches_snapshot": match})
                units = list(dict.fromkeys(str(m["value"]) for m in metadata if _label_key(m["label"]) in {"농도단위(공통표)", "농도단위", "concentrationunit"} and m["role"] == "source_literal" and m["available"]))
                series.append({"id": sid, "name": title, "sheet": sheet["name"], "x_label": cell["raw"], "y_label": rows[yri][ci]["raw"], "x_unit": units[0] if len(units) == 1 else "",
                               "points": points, "expected_points": len(points), "usable_points": sum(p["usable"] for p in points), "regression": regression,
                               "source_metrics": cached_metrics, "x_label_source": _source_cell(workbook, sheet, cell), "y_label_source": _source_cell(workbook, sheet, rows[yri][ci])})
            if limit_exceeded:
                break
        if limit_exceeded:
            sheets = []
            break
        vertical = _vertical_calibrations(workbook, sheet, max_series=MAX_REVIEW_SERIES-series_total, max_points=MAX_REVIEW_POINT_SLOTS-point_slots_total)
        if vertical is None:
            detection_holds.append({"reason": "review_resource_limit_exceeded", "partial_results_discarded": True})
            limit_exceeded = True
            sheets = []
            break
        vertical_points = sum(len(item["points"]) for item in vertical)
        if series_total+len(vertical) > MAX_REVIEW_SERIES or point_slots_total+vertical_points > MAX_REVIEW_POINT_SLOTS:
            detection_holds.append({"reason": "review_resource_limit_exceeded", "partial_results_discarded": True})
            limit_exceeded = True
            sheets = []
            break
        series_total += len(vertical)
        point_slots_total += vertical_points
        series += vertical
        if series:
            sheets.append({"name": sheet["name"], "series": series, "statements": statements, "metadata": metadata,
                           "usable_points": sum(s["usable_points"] for s in series), "expected_points": sum(s["expected_points"] for s in series)})
    result = {"build": REVIEW_BUILD, "source": {"filename": workbook.get("filename", ""), "sha256": workbook.get("sha256", "")}, "sheets": sheets,
            "sheet_count": len(sheets), "series_count": sum(len(s["series"]) for s in sheets),
            "usable_points": sum(s["usable_points"] for s in sheets), "expected_points": sum(s["expected_points"] for s in sheets),
            "formula_count": sum(c.get("kind") == "formula" for s in workbook.get("sheets", []) for row in s.get("rows", []) for c in row),
            "detection_holds": detection_holds,
            "coverage_status": "resource_limit_exceeded" if limit_exceeded else "held_blocks" if detection_holds else "all_detected_blocks",
            "review_limits": {"max_series": MAX_REVIEW_SERIES, "max_point_slots": MAX_REVIEW_POINT_SLOTS},
            "formula_policy": "Workbook formulas are not executed. Regression is independently calculated from paired literal cells. Cached workbook statements remain unverified source snapshots.",
            "review_status": "source_preview_only; no_validation_acceptance_or_table_application"}
    if not limit_exceeded:
        from validation_performance import attach_source_checks, build_performance_review
        performance = build_performance_review(workbook)
        by_name = {sheet["name"]: sheet for sheet in sheets}
        for detail in performance.get("sheets", []):
            name = detail["name"]
            if name not in by_name:
                added = {"name": name, "series": [], "statements": [], "metadata": [], "usable_points": 0, "expected_points": 0}
                sheets.append(added)
                by_name[name] = added
            by_name[name]["panels"] = detail["panels"]
        result["performance"] = {key: value for key, value in performance.items() if key not in {"sheets", "source"}}
        result["sheet_count"] = len(sheets)
        for source_sheet in workbook.get("sheets", []):
            if source_sheet["name"] in by_name:
                attach_source_checks(workbook, source_sheet, series=by_name[source_sheet["name"]]["series"])
    result["source_sheets"] = _review_scope(workbook, sheets)
    from validation_coa import build_coa_review
    result["coa"] = build_coa_review(workbook)
    return result
