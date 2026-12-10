"""Synthetic local Excel reader/mapping regressions; no business source files."""
from __future__ import annotations
from copy import deepcopy
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import struct
import sys
import unittest
import warnings
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as ET

import pandas as pd
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import validation_excel_import as x

CONTEXT = {"product": "Synthetic product", "batch": "Fixture batch", "active_substance": "Fixture API", "route": "Fixture route"}
MAPPING = {"Item": "A", "Result": "B", "Unit": "C", "Rule": "D", "Lower": "E", "Upper": "F", "Note": "G"}


def xlsx(rows=None, *, result_format=None, extra_sheet=False) -> bytes:
    wb = Workbook();sheet = wb.active;sheet.title = "Fixture results"
    for row in rows or [["Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note"],
                        ["Fixture accuracy", 99.5, "%", "between", 98, 102, "Synthetic summary only"]]:
        sheet.append(row)
    if result_format:
        sheet["B2"].number_format = result_format
    if extra_sheet:
        wb.create_sheet("Fixture second")
    out = BytesIO();wb.save(out);return out.getvalue()


def modify_zip(blob, path, transform):
    result = BytesIO()
    with ZipFile(BytesIO(blob)) as original, ZipFile(result, "w", ZIP_DEFLATED) as changed:
        for item in original.infolist():
            data = original.read(item)
            changed.writestr(item.filename, transform(data) if item.filename == path else data)
    return result.getvalue()


def cached_formula(value="2") -> bytes:
    blob = xlsx([["Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note"],
                 ["Fixture formula", "=1+1", "%", "between", 1, 3, "Formula source"]])
    def cache(xml):
        root = ET.fromstring(xml);ns = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
        cell = root.find('.//s:c[@r="B2"]', ns)
        cell.find("s:v", ns).text = value
        return ET.tostring(root)
    return modify_zip(blob, "xl/worksheets/sheet1.xml", cache)


def legacy_xls() -> bytes:
    """Tiny synthetic BIFF8/OLE workbook, generated without a writer dependency."""
    def rec(code, data=b""):
        return struct.pack("<HH", code, len(data)) + data
    def bof(kind):
        return rec(0x0809, struct.pack("<HHHHII", 0x0600, kind, 0x0DBB, 0x07CC, 0x41, 0x06))
    def label(row, col, text):
        return rec(0x0204, struct.pack("<HHHHB", row, col, 0, len(text), 0) + text.encode("ascii"))
    name = b"Fixture"
    bounds = lambda offset: rec(0x0085, struct.pack("<IBBBB", offset, 0, 0, len(name), 0) + name)
    globals_prefix = bof(5) + rec(0x0042, struct.pack("<H", 1200)) + rec(0x00E0, bytes(20))
    offset = len(globals_prefix) + len(bounds(0)) + 4
    globals_ = globals_prefix + bounds(offset) + rec(0x000A)
    sheet = bof(0x0010) + rec(0x0200, struct.pack("<IIHHH", 0, 3, 0, 3, 0))
    sheet += b"".join(label(0, col, text) for col, text in enumerate(("Item", "Result", "Unit")))
    sheet += label(1, 0, "Legacy literal") + rec(0x0203, struct.pack("<HHHd", 1, 1, 0, 0)) + label(1, 2, "%")
    tokens = b"\x1e\x02\x00\x1e\x06\x00\x03"
    formula = struct.pack("<HHHdHIH", 2, 1, 0, 8.0, 0, 0, len(tokens)) + tokens
    sheet += label(2, 0, "Legacy formula") + rec(0x0006, formula) + label(2, 2, "%") + rec(0x000A)
    stream = (globals_ + sheet).ljust(4096, b"\x00")
    FREE, END, FAT = 0xFFFFFFFF, 0xFFFFFFFE, 0xFFFFFFFD
    header = bytearray(512);header[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
    struct.pack_into("<HHHHH", header, 24, 0x003E, 3, 0xFFFE, 9, 6)
    struct.pack_into("<IIIIIIIII", header, 40, 0, 1, 8, 0, 4096, END, 0, END, 0)
    struct.pack_into("<109I", header, 76, 9, *([FREE] * 108))
    def directory(name, kind, child, sector, size):
        result = bytearray(128);encoded = (name + "\x00").encode("utf-16-le");result[:len(encoded)] = encoded
        struct.pack_into("<HBBIII", result, 64, len(encoded), kind, 1, FREE, FREE, child)
        struct.pack_into("<IQ", result, 116, sector, size)
        return bytes(result)
    entries = directory("Root Entry", 5, 1, END, 0) + directory("Workbook", 2, FREE, 0, 4096) + bytes(256)
    fat = struct.pack("<128I", *list(range(1, 8)), END, END, FAT, *([FREE] * 118))
    return bytes(header) + stream + entries + fat


def mapped(blob=None, mapping=None, **options):
    workbook = x.read_workbook(blob or xlsx(), "fixture.xlsx")
    return x.map_sheet(workbook, workbook["sheets"][0]["name"], 1, MAPPING if mapping is None else mapping,
                       profile_key="assay", context=CONTEXT, **options)


class ExcelImportChecks(unittest.TestCase):
    def test_literal_values_provenance_hash_and_no_source_mutation(self):
        blob = xlsx();workbook = x.read_workbook(blob, "fixture.xlsx");original = deepcopy(workbook)
        packet = x.map_sheet(workbook, "Fixture results", 1, MAPPING, profile_key="assay", context=CONTEXT)
        self.assertEqual(workbook, original)
        self.assertEqual(packet["rows"][0]["Result"], 99.5)
        self.assertEqual(packet["rows"][0]["Rule"], "between")
        self.assertEqual(packet["source"]["sha256"], sha256(blob).hexdigest())
        cell = packet["provenance"][0]["source_cells"]["Result"]
        self.assertEqual((cell["sheet"], cell["coordinate"], cell["kind"], cell["raw"]), ("Fixture results", "B2", "number", 99.5))
        self.assertEqual(len(cell["cell_hash"]), 64)
        self.assertEqual(mapped(blob)["import_id"], packet["import_id"])

    def test_zero_blank_dash_qualitative_types_and_zero_identifier(self):
        blob = xlsx([["Item", "Result", "Unit"], [0, 0, "%"], ["Blank", None, "%"], ["Dash", "-", "%"], ["Qualified", "<0.5", "%"]])
        packet = mapped(blob, {"Item": "A", "Result": "B", "Unit": "C"})
        self.assertEqual([row["Result"] for row in packet["rows"]], [0, None, "-", "<0.5"])
        self.assertEqual(packet["rows"][0]["Item"], "0")
        self.assertEqual([p["source_cells"]["Result"]["kind"] for p in packet["provenance"]], ["number", "blank", "dash", "text"])
        self.assertTrue(all(row["Rule"] == "info" for row in packet["rows"]))

    def test_no_inherited_limits_and_active_context_only(self):
        packet = mapped(mapping={"Item": "A", "Result": "B", "Unit": "C"})
        tables = {"assay": pd.DataFrame([{"Item": "Old", "Result": 1, "Unit": "%", "Rule": "between", "Lower": 0, "Upper": 2, "Comment": "old"}]),
                  "related": pd.DataFrame([{"Item": "Other", "Result": 7}])}
        original = deepcopy(tables)
        changed = x.apply_to_tables(tables, packet, "assay", CONTEXT)
        self.assertEqual(changed["assay"].iloc[0]["Rule"], "info")
        self.assertIsNone(changed["assay"].iloc[0]["Lower"])
        self.assertIn("Comment", changed["assay"])
        pd.testing.assert_frame_equal(tables["assay"], original["assay"])
        pd.testing.assert_frame_equal(changed["related"], original["related"])
        for profile, context in (("related", CONTEXT), ("assay", {**CONTEXT, "batch": "Other"})):
            with self.assertRaises(x.ExcelImportError):x.apply_to_tables(tables, packet, profile, context)

    def test_explicit_numeric_text_conversion_and_ambiguous_text_rejected(self):
        blob = xlsx([["Item", "Result", "Unit"], ["Text number", "1.25e2", "ug/mL"]])
        with self.assertRaises(x.ExcelImportError):mapped(blob, {"Item": "A", "Result": "B", "Unit": "C"})
        packet = mapped(blob, {"Item": "A", "Result": "B", "Unit": "C"}, numeric_text=True)
        self.assertEqual(packet["rows"][0]["Result"], 125)
        self.assertEqual(packet["provenance"][0]["source_cells"]["Result"]["raw"], "1.25e2")
        for value in ("1,000", "3 %", "1.2 mg/mL", "NaN", "Inf", "1e9999"):
            with self.subTest(value=value), self.assertRaises(x.ExcelImportError):
                mapped(xlsx([["Item", "Result", "Unit"], ["Ambiguous", value, "%"]]), {"Item": "A", "Result": "B", "Unit": "C"}, numeric_text=True)

    def test_formula_cached_snapshot_and_no_cache_never_create_pass_rule(self):
        for blob, enabled, expected in ((cached_formula(), False, None), (cached_formula(), True, 2),
                                        (cached_formula("0"), True, 0),
                                        (xlsx([["Item", "Result", "Unit"], ["No cache", "=1+1", "%"]]), True, None)):
            packet = mapped(blob, MAPPING if len(x.read_workbook(blob, "fixture.xlsx")["sheets"][0]["rows"][0]) == 7 else {"Item": "A", "Result": "B", "Unit": "C"}, cached_formulas=enabled)
            self.assertEqual(packet["rows"][0]["Result"], expected)
            self.assertEqual(packet["rows"][0]["Rule"], "info")
            cell = packet["provenance"][0]["source_cells"]["Result"]
            self.assertEqual(cell["kind"], "formula")
            self.assertEqual(cell["formula"], "=1+1")
            self.assertIn(cell["cache_status"], {"cache_snapshot_unverified", "no_cache"})

    def test_percent_format_requires_explicit_fraction_or_display_basis(self):
        blob = xlsx([["Item", "Result", "Unit"], ["Percent", .985, "%"]], result_format="0.0%")
        mapping = {"Item": "A", "Result": "B", "Unit": "C"}
        with self.assertRaises(x.ExcelImportError):mapped(blob, mapping)
        self.assertEqual(mapped(blob, mapping, percent_mode="stored")["rows"][0]["Result"], .985)
        packet = mapped(blob, mapping, percent_mode="display")
        self.assertEqual(packet["rows"][0]["Result"], 98.5)
        self.assertEqual(packet["provenance"][0]["source_cells"]["Result"]["raw"], .985)

    def test_units_are_explicit_and_never_converted(self):
        mapping = {"Item": "A", "Result": "B"}
        with self.assertRaises(x.ExcelImportError):mapped(mapping=mapping)
        packet = mapped(mapping=mapping, unit_mode="constant", unit_constant="ppm (basis unconfirmed)")
        self.assertEqual(packet["rows"][0]["Unit"], "ppm (basis unconfirmed)")
        self.assertEqual(packet["rows"][0]["Result"], 99.5)
        blank_unit = xlsx([["Item", "Result", "Unit"], ["Unitless", .999, None]])
        with self.assertRaises(x.ExcelImportError):mapped(blank_unit, {"Item": "A", "Result": "B", "Unit": "C"})
        self.assertEqual(mapped(blank_unit, {"Item": "A", "Result": "B", "Unit": "C"}, unitless_blanks=True)["rows"][0]["Unit"], "")

    def test_duplicate_headers_items_and_column_mappings_rejected(self):
        for rows in ([["Result", " result ", "Unit"], ["A", 1, "%"]], [["Item", "Result", "Unit"], ["Repeated", 1, "%"], [" repeated ", 2, "%"]]):
            with self.assertRaises(x.ExcelImportError):mapped(xlsx(rows), {"Item": "A", "Result": "B", "Unit": "C"})
        with self.assertRaises(x.ExcelImportError):mapped(mapping={"Item": "A", "Result": "A", "Unit": "C"})

    def test_exact_header_suggestions_are_unique_and_do_not_infer_units(self):
        headers = [{"column": "A", "header": "시험 항목"}, {"column": "B", "header": "Result"}, {"column": "C", "header": "단위"},
                   {"column": "D", "header": "Result (%)"}]
        self.assertEqual(x.suggest_mapping(headers), {"Item": "A", "Result": "B", "Unit": "C", "Rule": "", "Lower": "", "Upper": "", "Note": ""})
        headers.append({"column": "E", "header": "결과"})
        self.assertEqual(x.suggest_mapping(headers)["Result"], "")

    def test_header_and_last_row_explicitly_exclude_notes(self):
        blob = xlsx([["Synthetic export"], ["Item", "Result", "Unit"], ["Measurement", 5, "mg"], ["Signed by fixture reviewer"]])
        wb = x.read_workbook(blob, "fixture.xlsx")
        with self.assertRaises(x.ExcelImportError):x.map_sheet(wb, "Fixture results", 2, {"Item": "A", "Result": "B", "Unit": "C"}, profile_key="assay", context=CONTEXT)
        packet = x.map_sheet(wb, "Fixture results", 2, {"Item": "A", "Result": "B", "Unit": "C"}, profile_key="assay", context=CONTEXT, end_row=3)
        self.assertEqual(len(packet["rows"]), 1)
        self.assertEqual(packet["source"]["end_row"], 3)
        self.assertEqual(packet["provenance"][0]["source_row"], 3)

    def test_mapped_errors_dates_booleans_and_incomplete_rules_rejected(self):
        from datetime import datetime
        for value in ("#DIV/0!", True, datetime(2030, 1, 1)):
            with self.subTest(value=str(value)), self.assertRaises(x.ExcelImportError):
                mapped(xlsx([["Item", "Result", "Unit"], ["Bad result", value, "%"]]), {"Item": "A", "Result": "B", "Unit": "C"})
        for rule, lower, upper in (("between", None, 3), ("between", 4, 3), ("gte", 1, 3), ("lte", None, None), ("unknown", None, None)):
            with self.subTest(rule=rule), self.assertRaises(x.ExcelImportError):
                mapped(xlsx([["Item", "Result", "Unit", "Rule", "Lower", "Upper", "Note"], ["Bad rule", 2, "%", rule, lower, upper, ""]]))

    def test_zip_file_signature_dimensions_entities_and_duplicate_parts(self):
        for blob, name in ((b"not excel", "fixture.xlsx"), (xlsx(), "fixture.xls"), (b"x" * (x.MAX_BYTES + 1), "fixture.xlsx")):
            with self.subTest(name=name), self.assertRaises(x.ExcelImportError):x.read_workbook(blob, name)
        too_tall = Workbook();too_tall.active.cell(x.MAX_ROWS + 1, 1, "bounded");out = BytesIO();too_tall.save(out)
        with self.assertRaises(x.ExcelImportError):x.read_workbook(out.getvalue(), "fixture.xlsx")
        entity = modify_zip(xlsx(), "xl/worksheets/sheet1.xml", lambda xml: b'<!DOCTYPE x [<!ENTITY a "x">]>' + xml)
        with self.assertRaises(x.ExcelImportError):x.read_workbook(entity, "fixture.xlsx")
        duplicate = BytesIO(xlsx())
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            with ZipFile(duplicate, "a") as archive:archive.writestr("xl/workbook.xml", b"duplicate")
        with self.assertRaises(x.ExcelImportError):x.read_workbook(duplicate.getvalue(), "fixture.xlsx")

    def test_duplicate_coordinates_and_mapped_merged_values_are_rejected(self):
        duplicate = modify_zip(xlsx(), "xl/worksheets/sheet1.xml", lambda xml: xml.replace(b'</row>', b'<c r="A1" t="inlineStr"><is><t>Duplicate</t></is></c></row>', 1))
        with self.assertRaises(x.ExcelImportError):x.read_workbook(duplicate, "fixture.xlsx")
        book = Workbook();sheet = book.active
        sheet.append(["Item", "Result", "Unit"]);sheet.append(["Merged", 1, "%"]);sheet.append([None, 2, "%"])
        sheet.merge_cells("A2:A3");out = BytesIO();book.save(out)
        workbook = x.read_workbook(out.getvalue(), "fixture.xlsx")
        with self.assertRaises(x.ExcelImportError):
            x.map_sheet(workbook, "Sheet", 1, {"Item": "A", "Result": "B", "Unit": "C"}, profile_key="assay", context=CONTEXT)

    def test_compression_and_package_member_resource_limits(self):
        compressed = BytesIO(xlsx())
        with ZipFile(compressed, "a", ZIP_DEFLATED) as archive:
            archive.writestr("xl/media/fixture-padding.bin", b"0" * 1_000_000)
        with self.assertRaises(x.ExcelImportError):
            x.read_workbook(compressed.getvalue(), "fixture.xlsx")
        many_parts = BytesIO(xlsx())
        with ZipFile(many_parts, "a", ZIP_DEFLATED) as archive:
            for index in range(x.MAX_FILES):
                archive.writestr(f"fixture/part-{index}.bin", b"")
        with self.assertRaises(x.ExcelImportError):
            x.read_workbook(many_parts.getvalue(), "fixture.xlsx")

    def test_headerless_block_ignores_unselected_header_merges_only(self):
        book = Workbook();sheet = book.active
        sheet.append(["Synthetic merged title"]);sheet.merge_cells("A1:C1")
        sheet.append(["Synthetic explanation"])
        sheet.append(["Observed source value", 12.5, "ug/mL"])
        output = BytesIO();book.save(output)
        workbook = x.read_workbook(output.getvalue(), "fixture.xlsx")
        with self.assertRaises(x.ExcelImportError):
            x.map_sheet(workbook, "Sheet", 1, {"Item": "A", "Result": "B", "Unit": "C"}, profile_key="assay", context=CONTEXT)
        before = deepcopy(workbook)
        packet = x.map_sheet(workbook, "Sheet", None, {"Item": "A", "Result": "B", "Unit": "C"},
                             profile_key="assay", context=CONTEXT, start_row=3, end_row=3)
        self.assertEqual(packet["rows"][0]["Result"], 12.5)
        self.assertEqual(packet["source"]["start_row"], 3)
        self.assertEqual(packet["source"]["layout"], "cell_block")
        self.assertEqual(workbook, before)
        with self.assertRaises(x.ExcelImportError):
            x.map_sheet(workbook, "Sheet", None, {"Item": "A", "Result": "B"}, profile_key="assay", context=CONTEXT,
                        start_row=1, end_row=1, unit_mode="unitless")

    def test_coordinate_identifiers_preserve_explicit_blank_zero_dash_and_sources(self):
        workbook = x.read_workbook(xlsx([["Title", "Values"], ["Merged sample", 0], [None, None], [None, "-"]]), "fixture.xlsx")
        packet = x.map_sheet(workbook, "Fixture results", None, {"Result": "B"}, profile_key="assay", context=CONTEXT,
                             start_row=2, end_row=4, item_mode="coordinate", unit_mode="unitless")
        self.assertEqual([row["Item"] for row in packet["rows"]], ["Fixture results!B2", "Fixture results!B3", "Fixture results!B4"])
        self.assertEqual([row["Result"] for row in packet["rows"]], [0, None, "-"])
        self.assertEqual([row["Rule"] for row in packet["rows"]], ["info"] * 3)
        self.assertEqual(packet["provenance"][1]["source_cells"]["Result"]["kind"], "blank")
        self.assertNotIn("Item", packet["provenance"][0]["source_cells"])
        self.assertIn("not a sample/run ID", packet["rows"][0]["Row identifier basis"])
        with self.assertRaises(x.ExcelImportError):
            x.map_sheet(workbook, "Fixture results", None, {"Item": "A", "Result": "B"}, profile_key="assay", context=CONTEXT,
                        start_row=2, end_row=4, item_mode="coordinate", unit_mode="unitless")

    def test_block_formula_cache_remains_opt_in_info_and_bounds_are_explicit(self):
        workbook = x.read_workbook(cached_formula(), "fixture.xlsx")
        args = dict(profile_key="assay", context=CONTEXT, start_row=2, end_row=2, item_mode="coordinate", unit_mode="unitless")
        off = x.map_sheet(workbook, "Fixture results", None, {"Result": "B"}, **args)
        on = x.map_sheet(workbook, "Fixture results", None, {"Result": "B"}, cached_formulas=True, **args)
        self.assertIsNone(off["rows"][0]["Result"])
        self.assertEqual(on["rows"][0]["Result"], 2)
        self.assertEqual(on["rows"][0]["Rule"], "info")
        self.assertEqual(on["provenance"][0]["source_cells"]["Result"]["formula"], "=1+1")
        for overrides in ({"start_row": None}, {"start_row": 0}, {"end_row": 1}):
            with self.subTest(overrides=overrides), self.assertRaises(x.ExcelImportError):
                x.map_sheet(workbook, "Fixture results", None, {"Result": "B"}, **{**args, **overrides})

    def test_legacy_xls_numeric_zero_and_formula_identity(self):
        workbook = x.read_workbook(legacy_xls(), "fixture.xls")
        packet = x.map_sheet(workbook, "Fixture", 1, {"Item": "A", "Result": "B", "Unit": "C"},
                             profile_key="assay", context=CONTEXT, cached_formulas=True)
        self.assertEqual([row["Result"] for row in packet["rows"]], [0, 8])
        self.assertEqual(packet["provenance"][0]["source_cells"]["Result"]["kind"], "number")
        formula = packet["provenance"][1]["source_cells"]["Result"]
        self.assertEqual(formula["kind"], "formula")
        self.assertTrue(formula["formula_tokens_hex"])
        self.assertEqual(formula["cache_status"], "cache_snapshot_unverified")
        self.assertEqual(packet["rows"][1]["Rule"], "info")


if __name__ == "__main__":
    unittest.main(verbosity=2)
