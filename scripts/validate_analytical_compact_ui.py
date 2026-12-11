"""Exercise the compact analytical setup with public KP facts and user edits.

Run: python scripts/validate_analytical_compact_ui.py
No source upload, network lookup, private case or batch-test result is used.
"""
from __future__ import annotations

from copy import deepcopy
from html import unescape
import json
from pathlib import Path
import re
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

STATE_KEY = "analytical_method_workspace"
EXPECTED_TESTS = {"identity", "assay", "related_substances", "water"}


def clean(page: AppTest) -> AppTest:
    page.run(timeout=30)
    if page.exception:
        raise AssertionError([(error.message, error.stack_trace) for error in page.exception])
    return page


def current(page: AppTest) -> dict:
    return page.session_state[STATE_KEY]


def visible(page: AppTest) -> str:
    parts = []
    for collection in ("markdown", "caption", "info", "warning", "success", "text", "text_input", "text_area", "number_input", "button"):
        for element in getattr(page, collection, []):
            parts.extend([str(getattr(element, "label", "")), str(getattr(element, "value", ""))])
    for element in page.get("html"):
        parts.append(unescape(re.sub(r"<[^>]*>", " ", element.proto.body)))
    for frame in page.dataframe:
        parts.append(frame.value.to_string(index=False))
    return "\n".join(parts)


def start(lang: str = "ko", *, integrated: bool = False) -> AppTest:
    module = "analytical_workspace_ui" if integrated else "analytical_compact_ui"
    source = (
        f"import sys\nsys.path.insert(0, {str(ROOT)!r})\n"
        f"from {module} import render\nrender({lang!r})\n"
    )
    return clean(AppTest.from_string(source, default_timeout=30))


def quick_start(page: AppTest) -> AppTest:
    page.button(key="am_simple_telmisartan").click()
    return clean(page)


def load_form(page: AppTest, name: str = "Telmisartan", market: str = "KR", material_type: str = "api") -> AppTest:
    page.radio(key="am_simple_material_type").set_value(material_type)
    clean(page)
    page.text_input(key="am_simple_name").set_value(name)
    page.selectbox(key="am_simple_market").set_value(market)
    next(button for button in page.button if button.label == "약전 기본 설정 불러오기").click()
    return clean(page)


def choose_test(page: AppTest, key: str) -> AppTest:
    page.pills(key="am_simple_test").set_value(key)
    return clean(page)


class CompactAnalyticalUIChecks(unittest.TestCase):
    def assert_unreviewed(self, workspace: dict) -> None:
        self.assertFalse(workspace["example"])
        for key in EXPECTED_TESTS.intersection(workspace["tests"]):
            record = workspace["tests"][key]
            self.assertEqual(record["applicability"], "pending")
            self.assertIsNone(record["evidence_review"])
            self.assertIsNone(record["experiment_review"])
            self.assertIsNone(record["sample"]["review"])
            self.assertIsNone(record["reference"]["review"])
            self.assertEqual(record["experimental_data"], "")

    def test_one_name_input_loads_four_tests_and_defaults_to_assay(self):
        page = load_form(start(), "  Telmisartan  ")
        workspace = current(page)
        self.assertEqual(set(workspace["selected"]), EXPECTED_TESTS)
        self.assertEqual(workspace["product"]["material_type"], "api")
        self.assertEqual(workspace["product"]["market"], "KR")
        self.assertEqual(page.pills(key="am_simple_test").value, "assay")
        self.assertIn("98.0", workspace["tests"]["assay"]["specification"])
        self.assertIn("101.0", workspace["tests"]["assay"]["specification"])
        self.assert_unreviewed(workspace)

    def test_quick_start_has_the_same_canonical_setup_and_is_not_a_demo(self):
        typed = load_form(start())
        quick = quick_start(start())
        for key in EXPECTED_TESTS:
            for field in ("specification", "procedure", "preparation", "sst"):
                self.assertEqual(current(quick)["tests"][key][field], current(typed)["tests"][key][field])
        self.assert_unreviewed(current(quick))
        self.assertIn("mfds.go.kr", current(quick)["tests"]["assay"]["source"])

    def test_assay_is_titration_and_does_not_receive_a_fake_lc_standard(self):
        page = quick_start(start())
        record = current(page)["tests"]["assay"]
        text = visible(page).lower()
        self.assertIn("190", text)
        self.assertIn("0.1", text)
        self.assertTrue("과염소산" in text or "perchloric" in text)
        self.assertTrue("적정" in text or "titration" in text)
        self.assertEqual(record["sample"]["amount"], 190)
        self.assertEqual(record["sample"]["amount_unit"], "mg")
        self.assertIsNone(record["sample"]["stock_ml"])
        self.assertIsNone(record["reference"]["amount"])
        self.assertIsNone(record["reference"]["stock_ml"])
        self.assertFalse(record["reference"]["steps"])

    def test_related_lc_keeps_sample_and_reference_preparations_separate(self):
        page = choose_test(quick_start(start()), "related_substances")
        record = current(page)["tests"]["related_substances"]
        text = visible(page)
        self.assertIn("230", text)
        self.assertTrue(any(term in text for term in ("2 µL", "2 μL", "2 uL", "2µL", "2μL")))
        self.assertEqual(record["sample"]["amount"], 100)
        self.assertEqual(record["sample"]["stock_ml"], 40)
        self.assertFalse(record["sample"]["steps"])
        self.assertEqual(record["reference"]["amount"], 100)
        self.assertEqual(record["reference"]["stock_ml"], 40)
        self.assertEqual(record["reference"]["steps"], [{"aliquot_ml": 1, "final_ml": 100}])
        self.assertIsNone(record["reference"]["potency"])
        self.assertIsNone(record["reference"]["water"])
        self.assert_unreviewed(current(page))

    def test_edit_and_deletion_survive_test_switches_and_reloading(self):
        page = quick_start(start())
        original_source = current(page)["tests"]["assay"]["source"]
        original_origin = deepcopy(next(origin for origin in current(page)["tests"]["assay"]["input_sources"] if origin["field"] == "specification"))
        custom = "Synthetic user criterion · preserve this wording"
        page.text_area(key="am_tests_assay_specification").set_value(custom)
        clean(page)
        changed = current(page)["tests"]["assay"]
        origin = next(origin for origin in changed["input_sources"] if origin["field"] == "specification")
        self.assertEqual(origin["status"], "user_modified")
        self.assertEqual(origin["value_kind"], "entered")
        self.assertEqual(origin["source_url"], original_origin["source_url"])
        self.assertEqual(changed["source"], original_source)
        choose_test(page, "related_substances")
        choose_test(page, "assay")
        self.assertEqual(page.text_area(key="am_tests_assay_specification").value, custom)
        load_form(page)
        self.assertEqual(current(page)["tests"]["assay"]["specification"], custom)
        page.text_area(key="am_tests_assay_specification").set_value("")
        clean(page)
        choose_test(page, "identity")
        choose_test(page, "assay")
        load_form(page)
        self.assertEqual(page.text_area(key="am_tests_assay_specification").value, "")

    def test_identity_and_loss_on_drying_do_not_inherit_lc_quantities_or_duration(self):
        page = choose_test(quick_start(start()), "water")
        record = current(page)["tests"]["water"]
        text = visible(page)
        self.assertIn("105", text)
        self.assertIn("1.5", text)
        self.assertNotIn("4 시간", text)
        self.assertNotIn("4 hours", text)
        self.assertEqual(record["sample"]["amount"], 1000)
        self.assertEqual(record["sample"]["amount_unit"], "mg")
        self.assertIsNone(record["sample"]["stock_ml"])
        self.assertIsNone(record["reference"]["amount"])
        choose_test(page, "identity")
        record = current(page)["tests"]["identity"]
        text = visible(page)
        self.assertTrue("IR" in text or "적외" in text)
        self.assertTrue("유지시간" in text or "retention" in text.lower())
        self.assertIsNone(record["sample"]["amount"])
        self.assertIsNone(record["reference"]["amount"])
        self.assert_unreviewed(current(page))

    def test_scope_change_archives_the_previous_api_and_avoids_transferring_its_settings(self):
        page = quick_start(start())
        previous = deepcopy(current(page))
        load_form(page, "Twynsta", material_type="finished_product")
        workspace = current(page)
        self.assertEqual(workspace["product"]["material_type"], "finished_product")
        self.assertEqual(page.session_state["analytical_method_archives"], [previous])
        for record in workspace["tests"].values():
            self.assertNotIn("98.0", record["specification"])
            self.assertNotIn("101.0", record["specification"])
            self.assertNotIn("MFDS 2026-44", record["source"])
            self.assertIsNone(record["sample"]["amount"])
        self.assert_unreviewed(workspace)

    def test_us_preview_does_not_inherit_kp_detailed_preparations(self):
        page = quick_start(start())
        previous = deepcopy(current(page))
        load_form(page, market="US")
        workspace = current(page)
        record = workspace["tests"]["assay"]
        self.assertIn("102.0", record["specification"])
        self.assertNotIn("101.0", record["specification"])
        self.assertIsNone(record["sample"]["amount"])
        self.assertIsNone(record["sample"]["stock_ml"])
        self.assertEqual(page.session_state["analytical_method_archives"], [previous])
        self.assert_unreviewed(workspace)

    def test_korean_and_english_show_the_same_public_settings(self):
        for lang in ("ko", "en"):
            page = quick_start(start(lang))
            text = visible(page)
            for fragment in ("98.0", "101.0", "190", "75", "25.73"):
                self.assertIn(fragment, text)
            self.assert_unreviewed(current(page))

    def test_json_export_retains_sources_nominal_inputs_and_unreviewed_status(self):
        page = quick_start(start())
        export = next(item for item in page.get("download_button") if item.proto.id.endswith("-am_simple_json"))
        self.assertTrue(export.proto.url, "The compact UI must register its JSON download")
        restored = json.loads(json.dumps(current(page), ensure_ascii=False, allow_nan=False))
        self.assertEqual(restored, current(page))
        self.assertIn("mfds.go.kr", restored["tests"]["assay"]["source"])
        self.assertEqual(restored["tests"]["related_substances"]["sample"]["amount"], 100)
        self.assert_unreviewed(restored)

    def test_simple_is_default_and_advanced_mode_roundtrip_preserves_edits(self):
        page = quick_start(start(integrated=True))
        self.assertFalse(page.toggle(key="am_advanced_mode").value)
        custom = "Synthetic criterion retained across modes"
        page.text_area(key="am_tests_assay_specification").set_value(custom)
        clean(page)
        page.toggle(key="am_advanced_mode").set_value(True)
        clean(page)
        self.assertEqual(current(page)["tests"]["assay"]["specification"], custom)
        page.toggle(key="am_advanced_mode").set_value(False)
        clean(page)
        self.assertEqual(page.text_area(key="am_tests_assay_specification").value, custom)
        self.assert_unreviewed(current(page))

    def test_real_app_method_route_loads_compact_setup_without_widget_errors(self):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        page.query_params.update({"enter": "1", "page": "method", "lang": "ko"})
        clean(page)
        self.assertEqual(page.session_state["active_page"], "method")
        self.assertEqual(page.selectbox(key="detail_page_widget").value, "method")
        self.assertFalse(page.toggle(key="am_advanced_mode").value)
        quick_start(page)
        self.assertEqual(set(current(page)["selected"]), EXPECTED_TESTS)
        self.assertEqual(page.pills(key="am_simple_test").value, "assay")
        self.assertIn("190", visible(page))
        self.assert_unreviewed(current(page))


if __name__ == "__main__":
    unittest.main(verbosity=2)
