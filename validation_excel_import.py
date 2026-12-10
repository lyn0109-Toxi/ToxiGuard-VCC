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
    merged = {}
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
                                xml_cells += 1
                                if xml_cells > MAX_CELLS:
                                    raise ExcelImportError("Workbook cell count exceeds the import limit")
                            elif tag == "mergeCell":
                                if len(ranges) >= 1000:
                                    raise ExcelImportError("Too many merged cell ranges")
                                ranges.append(element.attrib.get("ref", ""))
                            element.clear()
                        merged[name] = ranges
            if "xl/workbook.xml" not in names or "[Content_Types].xml" not in names:
                raise ExcelImportError("The file is not an XLSX workbook")
        return merged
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
    merged = _zip_preflight(blob)
    formulas = values = None
    try:
        formulas = load_workbook(BytesIO(blob), read_only=True, data_only=False, keep_links=False)
        values = load_workbook(BytesIO(blob), read_only=True, data_only=True, keep_links=False)
        if len(formulas.worksheets) > MAX_SHEETS:
            raise ExcelImportError("Too many workbook sheets")
        result, total = [], 0
        for sheet in formulas.worksheets:
            total = _bounds(sheet.max_row or 0, sheet.max_column or 0, total)
            ranges = [(ref, range_boundaries(ref)) for ref in merged.get(sheet._worksheet_path.lstrip("/"), [])]
            rows = []
            cached_sheet = values[sheet.title]
            formula_rows = sheet.iter_rows()
            cached_rows = cached_sheet.iter_rows()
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
            result.append({"name": sheet.title, "max_row": sheet.max_row or 0, "max_column": sheet.max_column or 0, "rows": rows})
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
