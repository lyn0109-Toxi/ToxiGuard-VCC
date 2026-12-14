"""Regressions against visually checked public source tables, not app examples."""
from __future__ import annotations

from copy import deepcopy
import json
import math
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dp_method_sources import (
    ADDITIONAL_DP_AUDITS, ADDITIONAL_DP_REFERENCES, DP_METHOD_CONDITIONS,
    FDA_COMBINATION_ID, FDA_DISSOLUTION_URL, USP_TELMISARTAN_2017_ID,
    USP_TELMISARTAN_2017_URL,
)
from fda_reference_catalog import AMLODIPINE_BESYLATE, TELMISARTAN


def params(variant):
    return {value["key"]: value for value in variant["parameters"]}


class FinishedProductSourceChecks(unittest.TestCase):
    def test_historical_source_has_five_independent_product_tests(self):
        ref = next(r for r in ADDITIONAL_DP_REFERENCES if r.key == USP_TELMISARTAN_2017_ID)
        self.assertEqual(ref.kind, "product")
        self.assertEqual(ref.ingredients, (TELMISARTAN,))
        self.assertEqual(len(ref.methods), 5)
        self.assertEqual(set(DP_METHOD_CONDITIONS[ref.key]), {"identity", "assay", "dissolution", "uniformity", "related_substances"})
        self.assertIn("2017", ref.name.en)
        self.assertTrue(ADDITIONAL_DP_AUDITS[ref.key]["historical"])
        self.assertIn("current complete monograph", ADDITIONAL_DP_AUDITS[ref.key]["source_note_en"])

    def test_telmisartan_dissolution_variants_keep_distinct_time_and_q(self):
        variants = DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["dissolution"]
        self.assertEqual([v["key"] for v in variants], ["test_1", "test_2", "test_3"])
        self.assertEqual([(v["criterion"]["time_min"], v["criterion"]["lower"]) for v in variants], [(30, 75), (45, 80), (20, 80)])
        for variant in variants:
            self.assertTrue(variant["selection_required"])
            self.assertTrue(variant["criterion"]["is_q"])
            self.assertEqual(variant["criterion"]["basis"], "label_claim")
            self.assertEqual(params(variant)["q"]["numeric_value"], variant["criterion"]["lower"])
            self.assertEqual(params(variant)["time"]["numeric_value"], variant["criterion"]["time_min"])

    def test_test_one_is_q75_not_q80_and_uses_uv296(self):
        variant = DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["dissolution"][0]
        p = params(variant)
        self.assertEqual(p["q"]["numeric_value"], 75)
        self.assertEqual(p["time"]["numeric_value"], 30)
        self.assertEqual(p["wavelength"]["numeric_value"], 296)
        self.assertEqual(p["measurement"]["value"], "UV")
        self.assertEqual(p["medium"]["value"], "Phosphate buffer pH 7.5")
        self.assertNotIn("column", p)
        self.assertNotIn("flow", p)

    def test_test_two_lc_is_not_the_assay_lc_or_uv_test_one(self):
        p = params(DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["dissolution"][1])
        self.assertEqual(p["medium"]["value"], "0.1 N hydrochloric acid")
        self.assertEqual(p["measurement"]["value"], "LC–UV")
        self.assertEqual(p["wavelength"]["numeric_value"], 298)
        self.assertEqual(p["flow"]["numeric_value"], 1)
        self.assertEqual(p["injection"]["numeric_value"], 20)
        self.assertIn("25 cm", p["column"]["value"])
        self.assertIn("40:60", p["mobile_phase"]["value"])
        self.assertEqual(p["time"]["numeric_value"], 45)

    def test_test_three_reuses_test_one_conditions_without_reusing_time_or_q(self):
        first, _, third = DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["dissolution"]
        a, b = params(first), params(third)
        for key in ("apparatus", "speed", "volume", "measurement", "wavelength"):
            self.assertEqual(a[key]["value"], b[key]["value"])
        self.assertIn("same as Test 1", b["medium"]["value"])
        self.assertEqual((b["time"]["numeric_value"], b["q"]["numeric_value"]), (20, 80))

    def test_no_global_dissolution_scalar_replaces_variant_specific_q(self):
        audit = ADDITIONAL_DP_AUDITS[USP_TELMISARTAN_2017_ID]
        self.assertNotIn("dissolution", audit["criteria"])
        self.assertEqual(audit["variant_selection_required"], ["dissolution"])
        self.assertNotIn("default_variant", audit)
        self.assertFalse(any(v.get("selected") or v.get("default") for v in DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["dissolution"]))

    def test_uniformity_references_chapter_without_inventing_av_or_sample_count(self):
        v = DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["uniformity"][0]
        self.assertEqual(params(v)["chapter"]["value"], "USP <905>")
        self.assertNotIn("criterion", v)
        self.assertNotIn("uniformity", ADDITIONAL_DP_AUDITS[USP_TELMISARTAN_2017_ID]["criteria"])
        self.assertIn("No universal numerical AV", v["source_note"])

    def test_assay_instrument_conditions_match_the_separate_assay_column(self):
        p = params(DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["assay"][0])
        self.assertEqual(p["flow"]["numeric_value"], 0.7)
        self.assertEqual(p["injection"]["numeric_value"], 5)
        self.assertEqual(p["temperature"]["numeric_value"], 40)
        self.assertEqual(p["wavelength"]["numeric_value"], 298)
        self.assertIn("4 cm", p["column"]["value"])
        self.assertIn("70:30", p["mobile_phase"]["value"])
        self.assertIn("0.11 mg/mL", p["sample"]["value"])

    def test_organic_impurity_limit_has_sample_peak_basis_not_label_claim(self):
        audit = ADDITIONAL_DP_AUDITS[USP_TELMISARTAN_2017_ID]
        c = audit["criteria"]["related_substances"][0]
        self.assertEqual((c["upper"], c["basis"]), (0.2, "sample_main_peak_ratio"))
        self.assertNotEqual(c["basis"], audit["criteria"]["assay"][0]["basis"])
        v = DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["related_substances"][0]
        self.assertEqual(v["criterion"]["basis"], c["basis"])

    def test_fda_combination_retains_exact_salt_and_two_actives(self):
        ref = next(r for r in ADDITIONAL_DP_REFERENCES if r.key == FDA_COMBINATION_ID)
        self.assertEqual(ref.ingredients, (AMLODIPINE_BESYLATE, TELMISARTAN))
        self.assertEqual(len(ref.methods), 1)
        self.assertIsNone(ref.methods[0].criterion)
        self.assertIn("2010-08-05", ref.identity_source.version)
        self.assertEqual(ref.identity_source.url, FDA_DISSOLUTION_URL)

    def test_fda_components_do_not_borrow_each_others_medium_volume(self):
        variants = DP_METHOD_CONDITIONS[FDA_COMBINATION_ID]["dissolution"]
        self.assertEqual([v["analyte"] for v in variants], ["telmisartan", "amlodipine"])
        telmi, amlo = map(params, variants)
        self.assertEqual(telmi["volume"]["numeric_value"], 900)
        self.assertEqual(amlo["volume"]["numeric_value"], 500)
        self.assertIn("7.5", telmi["medium"]["value"])
        self.assertEqual(amlo["medium"]["value"], "0.01 N HCl, pH 2")
        for p in (telmi, amlo):
            self.assertEqual(p["speed"]["numeric_value"], 75)
            self.assertEqual(p["sampling"]["value"], "10, 15, 20, 30, 45 min")

    def test_fda_absent_q_detector_and_temperature_are_not_filled_from_general_guidance(self):
        self.assertEqual(ADDITIONAL_DP_AUDITS[FDA_COMBINATION_ID]["criteria"], {})
        for v in DP_METHOD_CONDITIONS[FDA_COMBINATION_ID]["dissolution"]:
            self.assertNotIn("criterion", v)
            self.assertTrue(v["selection_required"])
            self.assertFalse(set(params(v)).intersection({"q", "wavelength", "temperature", "detector"}))
            self.assertIn("No Q", v["source_note"])

    def test_each_display_parameter_retains_individual_source_locator_and_pending_applicability(self):
        for source_id, tests in DP_METHOD_CONDITIONS.items():
            self.assertIn(source_id, ADDITIONAL_DP_AUDITS)
            for variants in tests.values():
                for variant in variants:
                    self.assertTrue(variant["location"])
                    self.assertTrue(variant["version"])
                    self.assertTrue(variant["historical"])
                    self.assertEqual(variant["applicability"], "pending")
                    for p in variant["parameters"]:
                        self.assertEqual(urlsplit(p["source_url"]).scheme, "https")
                        self.assertTrue(p["location"])
                        self.assertTrue(p["version"])
                        self.assertEqual(p["applicability"], "pending")
                        if "numeric_value" in p:
                            self.assertTrue(math.isfinite(p["numeric_value"]))

    def test_referenced_second_page_has_correct_pdf_page_three_anchor(self):
        for key in ("uniformity", "related_substances"):
            variant = DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID][key][0]
            self.assertEqual(variant["source_url"], USP_TELMISARTAN_2017_URL + "#page=3")
        limit = params(DP_METHOD_CONDITIONS[USP_TELMISARTAN_2017_ID]["related_substances"][0])["limit"]
        self.assertTrue(limit["source_url"].endswith("#page=3"))

    def test_condition_payload_is_serializable_and_each_variant_has_unique_parameters(self):
        encoded = json.dumps(DP_METHOD_CONDITIONS, allow_nan=False)
        self.assertIn("test_3", encoded)
        for tests in DP_METHOD_CONDITIONS.values():
            for variants in tests.values():
                self.assertEqual(len({v["key"] for v in variants}), len(variants))
                for v in variants:
                    self.assertEqual(len(params(v)), len(v["parameters"]))
        clone = deepcopy(DP_METHOD_CONDITIONS)
        clone[USP_TELMISARTAN_2017_ID]["dissolution"][0]["parameters"][0]["value"] = "synthetic edit"
        self.assertNotEqual(clone, DP_METHOD_CONDITIONS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
