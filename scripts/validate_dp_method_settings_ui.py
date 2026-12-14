"""Exercise per-test finished-product sources, variants and planning gaps.

The full application and its method workspace run unchanged. Only external
lookups are stubbed by the shared synthetic UI harness.
"""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.validate_method_search_ui import (
    API, PREFIX, STATE_KEY, TABLET, TELMI, TELMI_TABLET,
    graphic, html, run, search, start, summary, widget_key, workspace,
)
from who_dp_source import CONTENT_URL, MASS_URL, DISINTEGRATION_URL, TABLETS_URL

WHO = "who-paracetamol-tablets-phint12"
WHO_GENERAL = "who-paracetamol-tablets-general-phint13"
USP_2017 = "usp-telmisartan-tablets-2017-reference"
FDA_COMBO = "fda-amlodipine-besylate-telmisartan-dissolution-2010-reference"
DP_KEYS = {"appearance", "identity", "assay", "related_substances", "dissolution", "uniformity", "disintegration", "water", "microbiology"}


def choose_dp(page):
    preferred = page.selectbox(key=widget_key(page, "product")).value
    page.pills(key=widget_key(page, "source")).set_value(preferred)
    return run(page)


def choose_test(page, key):
    page.selectbox(key=widget_key(page, "test")).set_value(key)
    return run(page)


def choose_source(page, source):
    if summary(page).get("active_method_reference_id") != source:
        page.selectbox(key=widget_key(page, "test_source")).set_value(source)
        run(page)
    if summary(page).get("active_method_reference_id") != source:
        raise AssertionError(f"Expected selected source {source}, got {summary(page)}")
    return page


def choose_variant(page, key):
    page.selectbox(key=widget_key(page, "variant")).set_value(key)
    return run(page)


def open_button(page):
    info = summary(page)
    source = info.get("active_method_reference_id")
    key = PREFIX + "_open_" + source if source else PREFIX + "_open_plan_" + info["active_test_key"]
    return next((button for button in page.button if button.key == key), None)


def can_open(page):
    button = open_button(page)
    return button is not None and not button.disabled


def parameters(page):
    found = [element.proto.body for element in page.get("html") if 'class="dp-condition-parameters"' in element.proto.body]
    if len(found) != 1:
        raise AssertionError(f"Expected one selected-condition graphic, found {len(found)}")
    return found[0]


class FinishedProductMethodUI(unittest.TestCase):
    def test_dp_selector_exposes_complete_review_categories_in_both_languages(self):
        for lang in ("ko", "en"):
            with self.subTest(lang=lang):
                page = choose_dp(start("타이레놀", lang=lang))
                self.assertTrue(DP_KEYS <= set(summary(page)["dp_test_keys"]))
                self.assertEqual(summary(page)["active_test_key"], "assay")
                self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_matrix_keeps_api_usp_and_who_assay_limits_as_separate_source_records(self):
        page = start("타이레놀")
        matrix = graphic(page, "matrix")
        for source in (API, TABLET, WHO):
            self.assertIn('data-reference="' + source + '"', matrix)
        for criterion in ("98.0–102.0", "90.0–110.0", "95.0–105.0"):
            self.assertIn(criterion, matrix)
        for key in ("appearance", "identity", "assay", "related_substances", "uniformity", "disintegration"):
            self.assertIn('data-test="' + key + '"', matrix)
        self.assertIn("건조물 기준", matrix)
        self.assertIn("표시량 기준", matrix)

    def test_identity_uses_its_finished_product_source_and_requires_explicit_alternative(self):
        page = choose_test(choose_dp(start("타이레놀")), "identity")
        choose_source(page, WHO)
        self.assertFalse(summary(page)["planning_only"])
        self.assertIsNone(summary(page)["variant_key"])
        self.assertFalse(can_open(page))
        choose_variant(page, "ir_A")
        self.assertEqual(summary(page)["variant_key"], "ir_A")
        self.assertTrue(can_open(page))
        self.assertIn('data-reference="' + WHO + '"', graphic(page, "settings"))
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_related_substances_retains_four_aminophenol_mass_basis(self):
        page = choose_test(choose_dp(start("타이레놀")), "related_substances")
        choose_source(page, WHO)
        choose_variant(page, "four_aminophenol")
        self.assertIn("0.05", graphic(page, "settings"))
        self.assertIn("mg/g", graphic(page, "settings"))
        self.assertNotIn("total_related_substances", graphic(page, "settings"))
        self.assertEqual(summary(page)["active_method_reference_id"], WHO)
        choose_variant(page, "tlc_impurities")
        self.assertNotIn("0.05", graphic(page, "settings"))
        self.assertNotIn("mg/g", graphic(page, "settings"))
        self.assertNotIn("0.05", parameters(page))

    def test_uniformity_has_conditional_mass_and_content_alternatives_with_own_source(self):
        page = choose_test(choose_dp(start("타이레놀")), "uniformity")
        choose_source(page, WHO_GENERAL)
        self.assertFalse(can_open(page))
        choose_variant(page, "applicability_check")
        self.assertFalse(can_open(page), "An applicability placeholder is not a concrete analytical method")
        choose_variant(page, "content")
        self.assertEqual(summary(page)["variant_key"], "content")
        self.assertIn('data-reference="' + WHO_GENERAL + '"', graphic(page, "settings"))
        self.assertIn("10", parameters(page))
        self.assertEqual(page.session_state[STATE_KEY], workspace())
        open_button(page).click()
        run(page)
        record = page.session_state[STATE_KEY]["tests"]["uniformity"]
        self.assertIn(CONTENT_URL, record["source"])
        self.assertNotIn(MASS_URL, record["source"])
        self.assertTrue(any(origin.get("field") == "procedure" and origin.get("source_url") == CONTENT_URL for origin in record["input_sources"]))
        self.assertEqual(record["applicability"], "pending")

    def test_disintegration_requires_coating_scope_instead_of_assuming_fifteen_minutes(self):
        page = choose_test(choose_dp(start("타이레놀")), "disintegration")
        choose_source(page, WHO_GENERAL)
        self.assertFalse(can_open(page))
        choose_variant(page, "film_coated")
        self.assertEqual(summary(page)["variant_key"], "film_coated")
        self.assertIn("30", parameters(page))
        self.assertIn('data-test="disintegration"', graphic(page, "settings"))
        self.assertEqual(page.session_state[STATE_KEY], workspace())
        open_button(page).click()
        run(page)
        actual = page.session_state[STATE_KEY]
        record = actual["tests"]["disintegration"]
        self.assertIn(DISINTEGRATION_URL, record["source"])
        self.assertIn(TABLETS_URL, record["source"])
        variant = record["documentary_variant"]
        self.assertEqual(variant["source_url"], DISINTEGRATION_URL)
        time_parameter = next(value for value in variant["parameters"] if value["label"] == "시험 시간")
        self.assertEqual(time_parameter["source_url"], TABLETS_URL)
        saved_urls = {value["source_url"] for value in actual["compendial_setup"]["provenance"]}
        self.assertTrue({DISINTEGRATION_URL, TABLETS_URL} <= saved_urls)
        rendered_urls = {element.proto.url for element in page.get("link_button")}
        self.assertTrue({DISINTEGRATION_URL, TABLETS_URL} <= rendered_urls)

    def test_missing_product_tests_are_visible_as_planning_without_borrowing_api_settings(self):
        page = choose_dp(start("타이레놀"))
        for key in ("dissolution", "water", "microbiology"):
            with self.subTest(key=key):
                choose_test(page, key)
                self.assertEqual(summary(page)["active_test_key"], key)
                self.assertTrue(summary(page)["planning_only"])
                self.assertIsNone(summary(page)["active_method_reference_id"])
                self.assertNotIn("230 nm", graphic(page, "settings"))
                self.assertNotIn("1.5%", graphic(page, "settings"))
                self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_opening_a_planning_gap_keeps_actual_criteria_and_method_fields_blank(self):
        page = choose_test(choose_dp(start("타이레놀")), "microbiology")
        before = deepcopy(page.session_state[STATE_KEY])
        self.assertTrue(summary(page)["planning_only"])
        open_button(page).click()
        run(page)
        actual = page.session_state[STATE_KEY]
        self.assertEqual(page.session_state["active_page"], "method")
        self.assertEqual(actual["product"]["material_type"], "finished_product")
        self.assertEqual(actual["active_method_test"], "microbiology")
        record = actual["tests"]["microbiology"]
        for field in ("specification", "procedure", "preparation", "sst", "source"):
            self.assertEqual(record[field], "")
        self.assertEqual(record["applicability"], "pending")
        self.assertIsNone(record["evidence_review"])
        self.assertEqual(page.session_state["analytical_method_archives"][-1], before)

    def test_telmisartan_dissolution_has_no_implicit_compendial_test_selection(self):
        page = choose_test(choose_dp(start("텔미사르탄")), "dissolution")
        choose_source(page, USP_2017)
        self.assertFalse(summary(page)["planning_only"])
        self.assertIsNone(summary(page)["variant_key"])
        self.assertFalse(can_open(page))
        self.assertIn('data-test="dissolution"', graphic(page, "settings"))

    def test_telmisartan_dissolution_transfers_only_the_selected_test_two(self):
        page = choose_test(choose_dp(start("텔미사르탄")), "dissolution")
        choose_source(page, USP_2017)
        choose_variant(page, "test_2")
        self.assertTrue(can_open(page))
        self.assertEqual(summary(page)["variant_key"], "test_2")
        self.assertIn("80", graphic(page, "settings"))
        self.assertIn("45", graphic(page, "settings"))
        open_button(page).click()
        run(page)
        record = page.session_state[STATE_KEY]["tests"]["dissolution"]
        self.assertIn("80", record["specification"])
        self.assertIn("45", record["specification"])
        self.assertNotIn("75", record["specification"])
        self.assertEqual(record["applicability"], "pending")

    def test_historical_telmisartan_source_keeps_its_edition_and_unconfirmed_applicability(self):
        page = choose_test(choose_dp(start("텔미사르탄")), "assay")
        choose_source(page, USP_2017)
        self.assertIn("2017", graphic(page, "settings"))
        self.assertEqual(summary(page)["active_method_reference_id"], USP_2017)
        self.assertEqual(page.session_state[STATE_KEY], workspace())

    def test_opening_who_assay_does_not_preselect_other_conditional_methods(self):
        page = choose_test(choose_dp(start("타이레놀")), "assay")
        choose_source(page, WHO)
        open_button(page).click()
        run(page)
        actual = page.session_state[STATE_KEY]
        self.assertEqual(actual["active_method_test"], "assay")
        for key in ("identity", "related_substances"):
            record = actual["tests"][key]
            self.assertTrue(record["source_variant_pending"])
            self.assertNotIn("documentary_variant_key", record)
            self.assertTrue(record["documentary_source_overview"]["procedure"])
            for field in ("specification", "procedure", "preparation", "sst"):
                self.assertEqual(record[field], "")
        page.pills(key="am_simple_test").set_value("identity")
        run(page)
        selector = next(control for control in page.selectbox if control.key.startswith("am_dp_variant_"))
        self.assertIsNone(selector.value)
        self.assertTrue(page.button(key=selector.key + "_load").disabled)
        self.assertEqual(page.session_state[STATE_KEY]["tests"]["identity"]["procedure"], "")

    def test_same_variant_preserves_user_edits_and_changed_variant_archives_them(self):
        page = choose_test(choose_dp(start("텔미사르탄")), "dissolution")
        choose_source(page, USP_2017)
        choose_variant(page, "test_2")
        open_button(page).click()
        run(page)
        custom = "Synthetic user-edited dissolution procedure"
        page.text_area(key="am_tests_dissolution_procedure").set_value(custom)
        run(page)
        before_archives = len(page.session_state["analytical_method_archives"])

        def reopen(variant):
            page.selectbox(key="detail_page_widget").set_value("reference_review")
            run(page)
            choose_test(choose_dp(page), "dissolution")
            choose_source(page, USP_2017)
            choose_variant(page, variant)
            open_button(page).click()
            run(page)

        reopen("test_2")
        self.assertEqual(page.session_state[STATE_KEY]["tests"]["dissolution"]["procedure"], custom)
        self.assertEqual(len(page.session_state["analytical_method_archives"]), before_archives)
        reopen("test_3")
        archives = page.session_state["analytical_method_archives"]
        self.assertEqual(len(archives), before_archives + 1)
        self.assertEqual(archives[-1]["tests"]["dissolution"]["procedure"], custom)
        self.assertTrue(archives[-1]["tests"]["dissolution"]["documentary_variant_key"].endswith(":test_2"))
        record = page.session_state[STATE_KEY]["tests"]["dissolution"]
        self.assertTrue(record["documentary_variant_key"].endswith(":test_3"))
        self.assertNotEqual(record["procedure"], custom)
        self.assertIn("20", record["specification"])
        self.assertNotIn("45", record["specification"])
        self.assertEqual(record["applicability"], "pending")

    def test_api_branch_retains_its_own_loss_on_drying_method(self):
        page = start("텔미사르탄")
        page.pills(key=widget_key(page, "source")).set_value(TELMI)
        run(page)
        choose_test(page, "water")
        self.assertEqual(summary(page)["active_method_reference_id"], TELMI)
        self.assertFalse(summary(page)["planning_only"])
        self.assertIn("1.5", graphic(page, "settings"))
        self.assertIn('data-reference="' + TELMI + '"', graphic(page, "settings"))

    def test_query_change_remounts_dp_test_source_and_variant_controls(self):
        page = choose_test(choose_dp(start("타이레놀")), "identity")
        choose_source(page, WHO)
        choose_variant(page, "ir_A")
        old_variant = page.selectbox(key=widget_key(page, "variant")).proto.id
        old_test = page.selectbox(key=widget_key(page, "test")).proto.id
        search(page, "텔미사르탄")
        choose_test(choose_dp(page), "dissolution")
        choose_source(page, USP_2017)
        self.assertNotEqual(page.selectbox(key=widget_key(page, "variant")).proto.id, old_variant)
        self.assertNotEqual(page.selectbox(key=widget_key(page, "test")).proto.id, old_test)
        self.assertIsNone(summary(page)["variant_key"])
        self.assertFalse(can_open(page))

    def test_fda_combination_variants_do_not_merge_analyte_volumes_or_invent_q(self):
        query = "Amlodipine Besylate/Telmisartan FDA dissolution"
        page = choose_test(choose_dp(start(query)), "dissolution")
        choose_source(page, FDA_COMBO)
        self.assertFalse(can_open(page))
        choose_variant(page, "telmisartan")
        self.assertIn("900", parameters(page))
        self.assertNotIn("500", parameters(page))
        self.assertEqual(summary(page)["variant_key"], "telmisartan")
        choose_variant(page, "amlodipine")
        self.assertIn("500", parameters(page))
        self.assertNotIn("900", parameters(page))
        open_button(page).click()
        run(page)
        record = page.session_state[STATE_KEY]["tests"]["dissolution"]
        self.assertEqual(record["specification"], "")
        self.assertIn("500", record["procedure"])
        self.assertNotIn("900", record["procedure"])
        self.assertEqual(record["applicability"], "pending")


if __name__ == "__main__":
    unittest.main(verbosity=2)
