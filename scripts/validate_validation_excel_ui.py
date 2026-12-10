"""Exercise real local Excel upload/map/apply widgets with synthetic fixtures."""
from __future__ import annotations

from copy import deepcopy
from io import BytesIO
from pathlib import Path
import sys
import unittest

import pandas as pd
from openpyxl import Workbook
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
from validate_validation_excel_import import CONTEXT, xlsx, cached_formula, legacy_xls
import validation_excel_ui as ui


def clean(page):
    page.run(timeout=25)
    if page.exception:
        raise AssertionError([(exc.message, exc.stack_trace) for exc in page.exception])
    return page


def start(lang="ko"):
    source = f'''import sys
import pandas as pd
import streamlit as st
sys.path.insert(0,{str(ROOT)!r})
from validation_excel_ui import render,refresh_import_context
st.session_state.setdefault("fixture_context",{CONTEXT!r})
st.session_state.setdefault("validation_ext_tables",{{
 "assay":pd.DataFrame([{{"Item":"Old assay example","Result":99.0,"Unit":"%","Rule":"between","Lower":98.0,"Upper":102.0,"Note":"Old criterion must not be inherited"}}]),
 "related_substances":pd.DataFrame([{{"Item":"Other untouched example","Result":.1,"Unit":"%","Rule":"lte","Lower":None,"Upper":.5,"Note":"Other profile"}}])}})
st.session_state.setdefault("fixture_profile_values",{{"product":"Unrelated sentinel"}})
st.selectbox("Fixture active test",["assay","related_substances"],key="validation_test_item")
show=st.checkbox("Fixture show import",value=True,key="fixture_show_import")
if show:render({lang!r},st.session_state.validation_test_item,st.session_state.fixture_context)
else:refresh_import_context(st.session_state.fixture_context)
'''
    return clean(AppTest.from_string(source, default_timeout=25))


def control(page, kind, suffix):
    found = [item for item in getattr(page, kind) if item.key and item.key.endswith(suffix)]
    if len(found) != 1:
        raise AssertionError((kind, suffix, [item.key for item in getattr(page, kind)]))
    return found[0]


def upload(page, blob=None, name="fixture.xlsx"):
    if blob is None:
        blob = xlsx([["Item", "Result", "Unit"], ["Fixture value", 99.5, "%"], ["Fixture blank", None, "%"], ["Fixture dash", "-", "%"]])
    uploader = page.file_uploader[0]
    mime = "application/vnd.ms-excel" if name.endswith(".xls") else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    uploader.set_value((name, blob, mime))
    return clean(page)


def apply(page):
    control(page, "checkbox", "_confirm").set_value(True)
    clean(page)
    control(page, "button", "_apply").click()
    return clean(page)


class ValidationExcelUIChecks(unittest.TestCase):
    def test_empty_panel_and_language_have_no_table_mutations(self):
        for lang in ("ko", "en"):
            with self.subTest(lang=lang):
                page = start(lang)
                self.assertEqual(len(page.file_uploader), 1)
                self.assertNotIn(ui.IMPORTS_KEY, page.session_state)
                self.assertEqual(page.session_state.validation_ext_tables["assay"].iloc[0]["Item"], "Old assay example")
                self.assertFalse(page.error)

    def test_exact_suggestions_preview_explicit_apply_and_active_profile_isolation(self):
        page = start()
        original = deepcopy(page.session_state.validation_ext_tables)
        upload(page)
        for field, col in (("Item", "A"), ("Result", "B"), ("Unit", "C")):
            self.assertEqual(control(page, "selectbox", "_map_" + field).value, col)
        self.assertTrue(control(page, "button", "_apply").disabled)
        pd.testing.assert_frame_equal(page.session_state.validation_ext_tables["assay"], original["assay"])
        self.assertNotIn(ui.IMPORTS_KEY, page.session_state)
        page.session_state["vcc_ext_editor_assay"] = {"fixture_old_widget_delta": True}
        apply(page)
        frame = page.session_state.validation_ext_tables["assay"]
        self.assertEqual(frame["Item"].tolist(), ["Fixture value", "Fixture blank", "Fixture dash"])
        self.assertEqual(frame["Result"].tolist(), [99.5, None, "-"])
        self.assertEqual(frame["Rule"].tolist(), ["info"] * 3)
        self.assertTrue(frame["Lower"].isna().all())
        self.assertTrue(frame["Upper"].isna().all())
        self.assertNotIn("vcc_ext_editor_assay", page.session_state)
        pd.testing.assert_frame_equal(page.session_state.validation_ext_tables["related_substances"], original["related_substances"])
        self.assertEqual(page.session_state.fixture_profile_values, {"product": "Unrelated sentinel"})
        record = page.session_state[ui.IMPORTS_KEY]["assay"]
        self.assertFalse(record["stale"])
        self.assertEqual(record["packet"]["provenance"][0]["source_cells"]["Result"]["coordinate"], "B2")
        self.assertEqual(len(record["packet"]["source"]["sha256"]), 64)
        clean(page)
        self.assertTrue(control(page, "button", "_apply").disabled)
        self.assertEqual(len(page.get("download_button")), 1)

    def test_user_mapping_is_not_overwritten_by_suggestions(self):
        page = start();upload(page)
        control(page, "selectbox", "_map_Result").set_value("")
        clean(page)
        self.assertEqual(control(page, "selectbox", "_map_Result").value, "")
        clean(page)
        self.assertEqual(control(page, "selectbox", "_map_Result").value, "")
        self.assertFalse(any(item.key and item.key.endswith("_apply") for item in page.button))
        self.assertNotIn(ui.IMPORTS_KEY, page.session_state)

    def test_percent_basis_and_numeric_text_need_explicit_choices(self):
        page = start()
        upload(page, xlsx([["Item", "Result", "Unit"], ["Percent", .985, "%"]], result_format="0.0%"))
        self.assertFalse(any(item.key and item.key.endswith("_apply") for item in page.button))
        control(page, "selectbox", "_percent").set_value("display")
        clean(page);apply(page)
        self.assertEqual(page.session_state.validation_ext_tables["assay"].iloc[0]["Result"], 98.5)
        self.assertEqual(page.session_state[ui.IMPORTS_KEY]["assay"]["packet"]["provenance"][0]["source_cells"]["Result"]["raw"], .985)
        upload(page, xlsx([["Item", "Result", "Unit"], ["Text", "12.5", "mg/mL"]]), "next.xlsx")
        self.assertFalse(any(item.key and item.key.endswith("_apply") for item in page.button))
        control(page, "checkbox", "_numeric_text").set_value(True)
        clean(page);apply(page)
        self.assertEqual(page.session_state.validation_ext_tables["assay"].iloc[0]["Result"], 12.5)
        self.assertEqual(page.session_state.validation_ext_tables["assay"].iloc[0]["Unit"], "mg/mL")

    def test_formula_cache_is_opt_in_unverified_and_keeps_info(self):
        page = start();upload(page, cached_formula())
        preview = page.dataframe[-2].value
        self.assertIsNone(preview.iloc[0]["Result"])
        control(page, "checkbox", "_cached").set_value(True)
        clean(page);apply(page)
        frame = page.session_state.validation_ext_tables["assay"]
        self.assertEqual(frame.iloc[0]["Result"], 2)
        self.assertEqual(frame.iloc[0]["Rule"], "info")
        cell = page.session_state[ui.IMPORTS_KEY]["assay"]["packet"]["provenance"][0]["source_cells"]["Result"]
        self.assertEqual(cell["formula"], "=1+1")
        self.assertEqual(cell["cached"], 2)
        self.assertEqual(cell["cache_status"], "cache_snapshot_unverified")

    def test_sheet_header_and_last_row_selection(self):
        wb = Workbook();first = wb.active;first.title = "With footer"
        for row in [["Fixture export"], ["Item", "Result", "Unit"], ["Measurement", 5, "mg"], ["Fixture signature"]]:first.append(row)
        second = wb.create_sheet("Other sheet")
        for row in [["Item", "Result", "Unit"], ["Other measurement", 7, "ug"]]:second.append(row)
        blob = BytesIO();wb.save(blob)
        page = start();upload(page, blob.getvalue())
        control(page, "number_input", "_header").set_value(2)
        clean(page)
        self.assertFalse(any(item.key and item.key.endswith("_apply") for item in page.button))
        control(page, "number_input", "_end").set_value(3)
        clean(page);apply(page)
        self.assertEqual(page.session_state.validation_ext_tables["assay"]["Item"].tolist(), ["Measurement"])
        self.assertEqual(page.session_state[ui.IMPORTS_KEY]["assay"]["packet"]["source"]["header_row"], 2)
        control(page, "selectbox", "_sheet").set_value("Other sheet")
        clean(page)
        self.assertEqual(control(page, "number_input", "_header").value, 1)
        apply(page)
        self.assertEqual(page.session_state.validation_ext_tables["assay"]["Item"].tolist(), ["Other measurement"])

    def test_profile_switch_and_report_refresh_invalidate_all_import_contexts(self):
        page = start();upload(page, xlsx());apply(page)
        original_assay_value = page.session_state.validation_ext_tables["assay"].iloc[0]["Result"]
        page.selectbox(key="validation_test_item").set_value("related_substances")
        clean(page);upload(page, xlsx());apply(page)
        self.assertEqual(page.session_state.validation_ext_tables["assay"].iloc[0]["Rule"], "between")
        self.assertEqual(page.session_state.validation_ext_tables["related_substances"].iloc[0]["Rule"], "between")
        page.checkbox(key="fixture_show_import").set_value(False)
        clean(page)
        page.session_state["fixture_context"] = {**CONTEXT, "batch": "Different fixture batch"}
        clean(page)
        for profile in ("assay", "related_substances"):
            record = page.session_state[ui.IMPORTS_KEY][profile]
            self.assertTrue(record["stale"])
            self.assertTrue((page.session_state.validation_ext_tables[profile]["Rule"] == "info").all())
            self.assertEqual(record["packet"]["rows"][0]["Rule"], "between")
        self.assertEqual(page.session_state.validation_ext_tables["assay"].iloc[0]["Result"], original_assay_value)
        page.checkbox(key="fixture_show_import").set_value(True)
        clean(page)
        self.assertTrue(page.warning)
        self.assertNotIn("runs", page.session_state[ui.IMPORTS_KEY]["assay"]["packet"])

    def test_explicit_block_bypasses_unselected_merged_heading_and_applies(self):
        book = Workbook();sheet = book.active
        sheet.append(["Synthetic heading"]);sheet.merge_cells("A1:C1")
        sheet.append(["Source label", 5, "ug/mL"])
        output = BytesIO();book.save(output)
        page = start();upload(page, output.getvalue())
        self.assertFalse(any(item.key and item.key.endswith("_apply") for item in page.button))
        control(page, "selectbox", "_layout").set_value("block");clean(page)
        control(page, "number_input", "_start").set_value(2);clean(page)
        for field, column in (("Item", "A"), ("Result", "B"), ("Unit", "C")):
            control(page, "selectbox", "_map_" + field).set_value(column)
        clean(page);apply(page)
        record = page.session_state[ui.IMPORTS_KEY]["assay"]
        self.assertEqual(record["packet"]["source"]["layout"], "cell_block")
        self.assertEqual(record["packet"]["rows"][0]["Result"], 5)
        self.assertEqual(record["packet"]["provenance"][0]["source_cells"]["Result"]["coordinate"], "B2")

    def test_coordinate_block_cache_is_explicit_and_not_sample_identity(self):
        page = start();upload(page, cached_formula())
        control(page, "selectbox", "_layout").set_value("block");clean(page)
        control(page, "number_input", "_start").set_value(2);clean(page)
        control(page, "selectbox", "_item_mode").set_value("coordinate");clean(page)
        control(page, "selectbox", "_map_Result").set_value("B")
        control(page, "selectbox", "_unit_mode").set_value("unitless");clean(page)
        control(page, "checkbox", "_cached").set_value(True);clean(page);apply(page)
        row = page.session_state.validation_ext_tables["assay"].iloc[0]
        self.assertEqual(row["Item"], "Fixture results!B2")
        self.assertEqual(row["Result"], 2)
        self.assertEqual(row["Rule"], "info")
        self.assertIn("not a sample/run ID", row["Row identifier basis"])

    def test_xls_upload_preserves_formula_identity(self):
        page = start();upload(page, legacy_xls(), "fixture.xls")
        control(page, "checkbox", "_cached").set_value(True)
        clean(page);apply(page)
        frame = page.session_state.validation_ext_tables["assay"]
        self.assertEqual(frame["Result"].tolist(), [0, 8])
        cell = page.session_state[ui.IMPORTS_KEY]["assay"]["packet"]["provenance"][1]["source_cells"]["Result"]
        self.assertEqual(cell["kind"], "formula")
        self.assertTrue(cell["formula_tokens_hex"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
