"""Exercise cited reference defaults through real Streamlit widgets.

Run: python scripts/validate_method_reference_ui.py
Uses only the public reference catalog and synthetic user-entered records.
No network lookup, business document, analytical result or source approval is
created. UI/core implementation files are intentionally not patched.
"""
from __future__ import annotations

from copy import deepcopy
from html import unescape
from pathlib import Path
import re
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from analytical_workspace import add_custom_test, new_workspace, select_tests

STATE_KEY = "analytical_method_workspace"
KP = "kr-telmisartan-api"
USP = "us-telmisartan-api-usp"
ACETAMINOPHEN = "us-acetaminophen-api-usp"
FINISHED = "eu-twynsta"
UNKNOWN_FINISHED = "us-tylenol-extra-strength-50580-937"


def clean(page: AppTest) -> AppTest:
    page.run(timeout=30)
    if page.exception:
        raise AssertionError([(error.message, error.stack_trace) for error in page.exception])
    return page


def visible(page: AppTest) -> str:
    parts = []
    for collection in ("markdown", "caption", "info", "warning", "text", "text_input", "text_area"):
        for element in getattr(page, collection, []):
            parts.extend([str(getattr(element, "label", "")), str(getattr(element, "value", ""))])
    for frame in page.dataframe:
        parts.append(frame.value.to_string(index=False))
    for element in page.get("html"):
        parts.append(unescape(re.sub(r"<[^>]*>", " ", element.proto.body)))
    return "\n".join(parts)


def current(page: AppTest) -> dict:
    return page.session_state[STATE_KEY]


def harness(initial: dict | None = None, *, lang: str = "ko", comparison_only: bool = False) -> AppTest:
    initial = new_workspace() if initial is None else deepcopy(initial)
    source = (
        "import sys\nimport streamlit as st\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from method_reference_ui import render_archives, render_comparison, start_reference\n"
        "from fda_reference_catalog import STARTER_CATALOG\n"
        "import analytical_workspace_ui as workspace_ui\n"
        "records = {record.key: record for record in STARTER_CATALOG}\n"
        "if '_fixture_initialized' not in st.session_state:\n"
        f"    st.session_state[{STATE_KEY!r}] = {initial!r}\n"
        "    st.session_state['_fixture_initialized'] = True\n"
        f"for key in {(KP, USP, ACETAMINOPHEN, FINISHED, UNKNOWN_FINISHED)!r}:\n"
        "    if st.button(key, key='_fixture_start_' + key):\n"
        f"        start_reference(records[key], {lang!r})\n"
        f"render_archives({lang!r})\n"
        f"workspace = st.session_state[{STATE_KEY!r}]\n"
        f"render_comparison(workspace['product'], {lang!r})\n"
    )
    if not comparison_only:
        source += (
            "if workspace['selected']:\n"
            "    selected = 'assay' if 'assay' in workspace['selected'] else workspace.get('active_method_test') or workspace['selected'][0]\n"
            f"    workspace_ui._test_record(selected, {lang!r})\n"
        )
    return clean(AppTest.from_string(source, default_timeout=30))


def open_reference(page: AppTest, key: str) -> AppTest:
    page.button(key="_fixture_start_" + key).click()
    return clean(page)


def api_workspace(name: str = "Telmisartan", market: str = "KR") -> dict:
    workspace = new_workspace()
    workspace["product"].update({"material_type": "api", "name": name, "api_name": name, "market": market})
    select_tests(workspace, ["assay"])
    return workspace


class MethodReferenceUIChecks(unittest.TestCase):
    def test_product_choice_restricts_monographs_when_other_candidates_have_different_forms(self):
        source = (
            "import sys\nimport streamlit as st\nfrom dataclasses import replace\n"
            f"sys.path.insert(0, {str(ROOT)!r})\n"
            "from fda_reference_catalog import STARTER_CATALOG, Localized, related_compendial_references\n"
            "from fda_reference_ui import _render_product_method_bridge\n"
            "base = next(row for row in STARTER_CATALOG if row.key == 'kr-tylenol-500-202106092')\n"
            "modified = replace(base, key='synthetic-er', name=Localized('별도 서방정 후보', 'Synthetic ER candidate'), dosage_form=Localized('서방정', 'Extended-release tablet'))\n"
            "products = (base, modified)\n"
            "refs = related_compendial_references(products, STARTER_CATALOG)\n"
            "_render_product_method_bridge(products, refs, 'ko', lambda page: None, prefix='fixture_product')\n"
        )
        page = clean(AppTest.from_string(source, default_timeout=30))
        key = "fixture_product_start_us-acetaminophen-tablets-usp"
        self.assertTrue(any(row.key == key for row in page.button))
        page.selectbox(key="fixture_product_linked_product").set_value("synthetic-er")
        clean(page)
        self.assertFalse(any(row.key == key for row in page.button))
        self.assertNotIn("90.0–110.0", visible(page))
        self.assertIn("선택한 제품의 제형·성분에 연결할 일반 각조가 없습니다", visible(page))
        page.selectbox(key="fixture_product_linked_product").set_value("kr-tylenol-500-202106092")
        clean(page)
        self.assertTrue(any(row.key == key for row in page.button))
        self.assertIn("90.0–110.0", visible(page))

    def test_tylenol_search_connects_identity_to_a_separate_monograph_review(self):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        page.query_params.update({"enter": "1", "page": "reference", "lang": "ko"})
        page.session_state["reference_query"] = "타이레놀"
        page.session_state[STATE_KEY] = api_workspace("Synthetic prior target")
        clean(page)
        text = visible(page)
        self.assertIn("제품명 → 성분 → 기시법 근거", text)
        self.assertIn("브랜드명만으로 함량·제형을 확정하지 않습니다", text)
        picker = page.selectbox(key="reference_linked_product")
        self.assertIsNone(picker.value)
        self.assertEqual(len(picker.options), 2)
        self.assertIn("90.0–110.0%", text)
        self.assertIn("98.0–102.0%", text)
        self.assertIn("브랜드의 승인 기시법·출하규격은 별도 확인", text)
        before = deepcopy(current(page))
        picker.set_value("kr-tylenol-500-202106092")
        clean(page)
        self.assertEqual(current(page), before, "Choosing a product identity must not seed a method")
        self.assertIn("아세트아미노펜", visible(page))
        page.button(key="reference_start_us-acetaminophen-tablets-usp").click()
        clean(page)
        self.assertEqual(page.session_state["active_page"], "method")
        workspace = current(page)
        self.assertEqual(workspace["product"]["reference_key"], "us-acetaminophen-tablets-usp")
        self.assertNotIn("Tylenol", workspace["product"]["name"])
        self.assertIn("90.0–110.0%", workspace["tests"]["assay"]["specification"])
        self.assertEqual(workspace["tests"]["assay"]["procedure"], "")
        self.assertEqual(workspace["tests"]["assay"]["applicability"], "pending")
        self.assertIsNone(workspace["tests"]["assay"]["evidence_review"])
        self.assertEqual(page.session_state["analytical_method_archives"][-1]["product"]["name"], "Synthetic prior target")

    def test_full_app_reference_shortcut_starts_method_without_sidebar_widget_error(self):
        # Preserve the real app/sidebar and its navigation callbacks. A minimal
        # component harness cannot reproduce a late detail_page_widget mutation.
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=30)
        page.query_params.update({"enter": "1", "page": "reference_review", "lang": "ko"})
        clean(page)
        self.assertEqual(page.session_state["active_page"], "reference_review")
        self.assertEqual(page.selectbox(key="detail_page_widget").value, "reference_review")
        page.button(key="reference_review_example_api").click()
        clean(page)
        self.assertEqual(page.text_input(key="reference_review_query_input").value, "텔미사르탄")
        page.button(key="method_reference_start_" + KP).click()
        clean(page)
        self.assertEqual(page.session_state["active_page"], "method")
        self.assertEqual(page.selectbox(key="detail_page_widget").value, "method")
        query_page = page.query_params.get("page")
        self.assertEqual(query_page[0] if isinstance(query_page, list) else query_page, "method")
        workspace = current(page)
        self.assertEqual(workspace["product"]["reference_key"], KP)
        self.assertEqual(workspace["product"]["material_type"], "api")
        self.assertIn("assay", workspace["selected"])
        record = workspace["tests"]["assay"]
        self.assertIn("98.0", record["specification"])
        self.assertIn("101.0", record["specification"])
        self.assertNotIn("102.0", record["specification"])
        self.assertIn("mfds.go.kr", record["source"])
        self.assertEqual(record["applicability"], "pending")
        self.assertIsNone(record["evidence_review"])
        self.assertIsNone(record["experiment_review"])

    def test_comparison_displays_cited_numeric_values_and_scope_in_both_languages(self):
        for lang in ("ko", "en"):
            page = harness(api_workspace(), lang=lang, comparison_only=True)
            self.assertTrue(page.dataframe, "Matched references must be visible in the comparison")
            text = visible(page)
            for fragment in ("98.0", "101.0", "90.0", "110.0", "mfds.go.kr", "doi.usp.org"):
                self.assertIn(fragment, text)
            test_picker = next(element for element in page.selectbox if element.key.startswith("mr_") and element.key.endswith("_test"))
            self.assertIn("함량" if lang == "ko" else "Assay", test_picker.options[test_picker.value])
            frame = page.dataframe[0].value
            api_col, dp_col = ("원료 API", "완제") if lang == "ko" else ("Drug substance / API", "Finished drug product")
            assay = next(row for row in frame.to_dict("records") if "98.0" in row[api_col])
            self.assertIn("101.0", assay[api_col])
            self.assertIn("dried_basis", assay[api_col])
            self.assertIn("90.0", assay[dp_col])
            self.assertIn("110.0", assay[dp_col])
            self.assertIn("label_claim", assay[dp_col])
            self.assertNotIn("98.0", assay[dp_col])
            if lang == "ko":
                for fragment in ("원료", "완제", "건조", "표시량"):
                    self.assertIn(fragment, text)
            else:
                lowered = text.lower()
                for fragment in ("drug substance", "finished drug product", "dried", "label"):
                    self.assertIn(fragment, lowered)
            api_picker = next(element for element in page.selectbox if element.key.startswith("mr_") and element.key.endswith("_api"))
            workspace_before = deepcopy(current(page))
            api_picker.set_value(USP)
            clean(page)
            frame = page.dataframe[0].value
            assay = next(row for row in frame.to_dict("records") if "98.0" in row[api_col])
            self.assertIn("102.0", assay[api_col])
            self.assertNotIn("101.0", assay[api_col])
            self.assertIn("label_claim", assay[dp_col])
            self.assertEqual(current(page), workspace_before, "Comparison selection must not replace workspace data")

    def test_selected_kp_reference_seeds_widgets_and_retains_independent_reviews(self):
        page = open_reference(harness(), KP)
        record = current(page)["tests"]["assay"]
        specification = page.text_area(key="am_tests_assay_specification").value
        self.assertIn("98.0", specification)
        self.assertIn("101.0", specification)
        self.assertNotIn("102.0", specification)
        self.assertIn("mfds.go.kr", page.text_area(key="am_tests_assay_source").value)
        self.assertIn("2026", page.text_input(key="am_tests_assay_version").value)
        self.assertIn("1166", page.text_input(key="am_tests_assay_location").value)
        self.assertEqual(record["applicability"], "pending")
        self.assertIsNone(record["evidence_review"])
        self.assertIsNone(record["experiment_review"])
        self.assertIsNone(record["sample"]["amount"])
        self.assertIsNone(record["reference"]["amount"])
        self.assertFalse(current(page)["example"])
        clean(page)
        self.assertEqual(current(page)["tests"]["assay"]["specification"], specification)

    def test_selected_usp_reference_keeps_its_own_api_criterion(self):
        page = open_reference(harness(), USP)
        specification = page.text_area(key="am_tests_assay_specification").value
        self.assertIn("98.0", specification)
        self.assertIn("102.0", specification)
        self.assertNotIn("101.0", specification)
        self.assertIn("USPNF_M80812_05_01", current(page)["tests"]["assay"]["source"])
        self.assertEqual(current(page)["product"]["material_type"], "api")
        self.assertEqual(current(page)["product"]["market"], "US")

    def test_direct_test_record_render_seeds_without_start_reference(self):
        page = harness(api_workspace())
        specification = page.text_area(key="am_tests_assay_specification").value
        self.assertIn("101.0", specification)
        self.assertTrue(current(page)["tests"]["assay"].get("reference_default_markers"))
        self.assertEqual(page.selectbox(key="am_tests_assay_applicability").value, "pending")
        clean(page)

    def test_existing_user_values_and_widget_overrides_are_retained(self):
        workspace = api_workspace()
        record = workspace["tests"]["assay"]
        original = {"specification": "Synthetic user criterion 99.2–100.8%", "procedure": "Synthetic user procedure", "source": "Synthetic user source", "version": "fixture-v2"}
        record.update(original)
        page = harness(workspace)
        for field, expected in original.items():
            self.assertEqual(current(page)["tests"]["assay"][field], expected)
        override = "Synthetic reviewer override 99.4–100.6%"
        page.text_area(key="am_tests_assay_specification").set_value(override)
        clean(page)
        clean(page)
        self.assertEqual(current(page)["tests"]["assay"]["specification"], override)
        self.assertEqual(page.text_area(key="am_tests_assay_specification").value, override)

    def test_deleted_seeded_value_is_not_refilled_on_rerun_or_same_reference(self):
        page = open_reference(harness(), KP)
        self.assertIn("101.0", page.text_area(key="am_tests_assay_specification").value)
        page.text_area(key="am_tests_assay_specification").set_value("")
        clean(page)
        clean(page)
        self.assertEqual(current(page)["tests"]["assay"]["specification"], "")
        open_reference(page, KP)
        self.assertEqual(page.text_area(key="am_tests_assay_specification").value, "")
        self.assertNotIn("analytical_method_archives", page.session_state)

    def test_ds_to_dp_archives_prior_scope_without_transferring_api_values(self):
        page = open_reference(harness(), KP)
        prior = deepcopy(current(page))
        open_reference(page, FINISHED)
        workspace = current(page)
        self.assertEqual(workspace["product"]["material_type"], "finished_product")
        self.assertEqual(workspace["product"]["reference_key"], FINISHED)
        for record in workspace["tests"].values():
            self.assertNotIn("98.0", record["specification"])
            self.assertNotIn("101.0", record["specification"])
            self.assertNotIn("2026-44", record["source"])
            self.assertEqual(record["applicability"], "pending")
        self.assertEqual(page.session_state["analytical_method_archives"], [prior])

    def test_editing_material_scope_retains_history_and_shows_recheck_warning(self):
        page = open_reference(harness(), KP)
        workspace = deepcopy(current(page))
        prior = deepcopy(workspace["tests"]["assay"])
        workspace["product"].update({"material_type": "finished_product", "name": "Twynsta", "market": "EU", "dosage_form": "Tablet", "reference_key": FINISHED})
        page.session_state[STATE_KEY] = workspace
        clean(page)
        record = current(page)["tests"]["assay"]
        self.assertTrue(record["reference_default_scope_changed"])
        self.assertEqual(record["specification"], prior["specification"])
        self.assertEqual(record["source"], prior["source"])
        self.assertEqual(record["applicability"], "pending")
        self.assertTrue(any(element.value == record["reference_default_scope_warning"] for element in page.warning))
        self.assertIsNone(record["evidence_review"])
        self.assertIsNone(record["experiment_review"])

    def test_new_reference_preserves_deep_archives_and_same_reference_does_not_duplicate(self):
        original = api_workspace("Synthetic preceding material")
        original["product"]["batch"] = "fixture-batch"
        original["tests"]["assay"].update({"specification": "Synthetic earlier criterion", "experimental_data": "Synthetic earlier evidence"})
        original_before = deepcopy(original)
        page = harness(original)
        before = deepcopy(current(page))
        self.assertEqual(before["tests"]["assay"]["specification"], original_before["tests"]["assay"]["specification"])
        page = open_reference(page, KP)
        self.assertEqual(page.session_state["analytical_method_archives"], [before])
        override = "Synthetic KP-context override"
        page.text_area(key="am_tests_assay_specification").set_value(override)
        clean(page)
        kp_before = deepcopy(current(page))
        open_reference(page, KP)
        self.assertEqual(len(page.session_state["analytical_method_archives"]), 1)
        self.assertEqual(current(page)["tests"]["assay"]["specification"], override)
        open_reference(page, USP)
        archives = page.session_state["analytical_method_archives"]
        self.assertEqual(archives, [before, kp_before])
        page.text_area(key="am_tests_assay_specification").set_value("Synthetic new US value")
        clean(page)
        self.assertEqual(page.session_state["analytical_method_archives"], [before, kp_before])
        self.assertEqual(original, original_before)

    def test_acetaminophen_api_is_seeded_but_finished_product_has_no_api_default(self):
        page = open_reference(harness(lang="en"), ACETAMINOPHEN)
        record = current(page)["tests"]["assay"]
        self.assertIn("98.0", record["specification"])
        self.assertIn("102.0", record["specification"])
        self.assertIn("dried", record["specification"].lower())
        self.assertIn("USPNF_M150_05_01", record["source"])
        self.assertIn("2022", record["version"])
        open_reference(page, UNKNOWN_FINISHED)
        self.assertEqual(current(page)["product"]["material_type"], "finished_product")
        for record in current(page)["tests"].values():
            self.assertNotIn("98.0", record["specification"])
            self.assertNotIn("102.0", record["specification"])
            self.assertNotIn("USPNF_M150_05_01", record["source"])

    def test_resume_archive_swaps_targets_without_losing_the_current_review(self):
        page = open_reference(harness(), KP)
        page.text_area(key="am_tests_assay_specification").set_value("Synthetic saved KP review")
        clean(page)
        kp_before = deepcopy(current(page))
        open_reference(page, USP)
        us_before = deepcopy(current(page))
        page.button(key="am_archive_resume").click()
        clean(page)
        self.assertEqual(current(page), kp_before)
        self.assertEqual(page.session_state["analytical_method_archives"], [us_before])
        self.assertEqual(page.text_area(key="am_tests_assay_specification").value, "Synthetic saved KP review")
        page.button(key="am_archive_resume").click()
        clean(page)
        self.assertEqual(current(page), us_before)
        self.assertEqual(page.session_state["analytical_method_archives"], [kp_before])

    def test_custom_test_renders_without_catalog_seeding_or_exception(self):
        workspace = new_workspace()
        workspace["product"]["name"] = "Synthetic custom target"
        key = add_custom_test(workspace, "Synthetic custom check")
        workspace["tests"][key].update({"specification": "Synthetic custom criterion", "procedure": "Synthetic custom procedure"})
        page = harness(workspace)
        record = current(page)["tests"][key]
        self.assertEqual(page.text_area(key=f"am_tests_{key}_specification").value, "Synthetic custom criterion")
        self.assertEqual(record["procedure"], "Synthetic custom procedure")
        self.assertNotIn("reference_default_markers", record)
        self.assertEqual(record["applicability"], "pending")
        clean(page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
