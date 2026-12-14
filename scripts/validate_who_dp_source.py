"""Offline provenance and conditional-scope checks for cited WHO DP methods."""
from pathlib import Path
import sys
import unittest
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from who_dp_source import (
    WHO_DP_REFERENCES, WHO_DP_AUDITS, WHO_DP_CONDITIONS,
    MONOGRAPH_ID, GENERAL_ID, MONOGRAPH_URL, EDITION12, EDITION13,
    TABLETS_URL, MASS_URL, CONTENT_URL, DISINTEGRATION_URL,
)


def variant(source, test, key):
    return next(item for item in WHO_DP_CONDITIONS[source][test] if item["key"] == key)


def parameters(item):
    return {entry["label"]: (entry["value"], entry["unit"]) for entry in item["parameters"]}


class WhoDpSourceChecks(unittest.TestCase):
    def test_references_are_separate_cited_who_products_not_brand_specifications(self):
        self.assertEqual(len(WHO_DP_REFERENCES), 2)
        for record in WHO_DP_REFERENCES:
            self.assertEqual(record.kind, "product")
            self.assertEqual(record.jurisdiction, "WHO")
            self.assertEqual(record.reference_type, "compendial")
            self.assertEqual([item.en for item in record.ingredients], ["Acetaminophen"])
            self.assertEqual(record.strength, "")
            self.assertIn("참고", record.name.ko)
            self.assertNotIn("Tylenol", record.name.en)

    def test_monograph_includes_non_assay_identity_and_impurity_methods(self):
        main = next(record for record in WHO_DP_REFERENCES if record.key == MONOGRAPH_ID)
        self.assertEqual({method.test.en for method in main.methods}, {"Identification", "Related substances", "Assay"})
        self.assertIn("B+C", main.methods[0].criterion.en)
        self.assertIn("4-Aminophenol", main.methods[1].method.en)
        self.assertIn("TLC", main.methods[1].method.en)

    def test_who_assay_keeps_its_own_label_claim_range(self):
        criterion = WHO_DP_AUDITS[MONOGRAPH_ID]["criteria"]["assay"][0]
        self.assertEqual((criterion["lower"], criterion["upper"], criterion["unit"], criterion["basis"]), (95.0, 105.0, "%", "label_claim"))
        self.assertNotEqual((criterion["lower"], criterion["upper"]), (90.0, 110.0))
        item = variant(MONOGRAPH_ID, "assay", "uv_assay")
        self.assertEqual(parameters(item)["파장"], ("약 257", "nm"))
        self.assertEqual(parameters(item)["광로"], ("1", "cm"))

    def test_four_aminophenol_limit_does_not_become_a_total_impurity_percent(self):
        criteria = WHO_DP_AUDITS[MONOGRAPH_ID]["criteria"]["related_substances"]
        self.assertEqual(len(criteria), 1)
        self.assertEqual(criteria[0]["analyte"], "4-aminophenol")
        self.assertEqual((criteria[0]["upper"], criteria[0]["unit"]), (0.05, "mg/g"))
        item = variant(MONOGRAPH_ID, "related_substances", "four_aminophenol")
        self.assertEqual(parameters(item)["한도"], ("0.05", "mg/g"))
        self.assertEqual(parameters(item)["발색 후 대기"], ("30", "min"))

    def test_tlc_has_its_own_system_and_qualitative_comparison(self):
        item = variant(MONOGRAPH_ID, "related_substances", "tlc_impurities")
        fields = parameters(item)
        self.assertEqual(fields["고정상"], ("Silica gel R4", ""))
        self.assertEqual(fields["전개 거리"], ("14", "cm"))
        self.assertEqual(fields["관찰"], ("254", "nm"))
        self.assertIn("65:25:10", fields["이동상"][0])
        self.assertIn("A–F", item["body"])
        self.assertNotIn("mL/min", str(item))
        self.assertNotIn("총불순물", str(WHO_DP_AUDITS[MONOGRAPH_ID]["criteria"]))

    def test_identity_alternatives_preserve_ir_or_tlc_plus_colour(self):
        ir = variant(MONOGRAPH_ID, "identity", "ir_A")
        combined = variant(MONOGRAPH_ID, "identity", "tlc_colour_BC")
        self.assertEqual(parameters(ir)["아세톤"], ("40", "mL"))
        self.assertEqual(parameters(ir)["추출 대상"], ("1", "g API 상당량"))
        self.assertIn("B+C", ir["body"])
        self.assertIn("B만으로", combined["body"])

    def test_no_product_specific_dissolution_is_invented(self):
        for record in WHO_DP_REFERENCES:
            self.assertNotIn("Dissolution", {method.test.en for method in record.methods})
        for tests in WHO_DP_CONDITIONS.values():
            self.assertNotIn("dissolution", tests)
        self.assertIn("no numeric dissolution", WHO_DP_AUDITS[MONOGRAPH_ID]["source_note"])

    def test_twelfth_and_thirteenth_edition_sources_are_not_conflated(self):
        self.assertIn("Twelfth", WHO_DP_AUDITS[MONOGRAPH_ID]["edition"])
        self.assertIn("Thirteenth", WHO_DP_AUDITS[GENERAL_ID]["edition"])
        self.assertEqual(WHO_DP_REFERENCES[0].identity_source.url, MONOGRAPH_URL)
        self.assertTrue(MONOGRAPH_URL.endswith(".html"))
        self.assertEqual(WHO_DP_REFERENCES[1].identity_source.url, TABLETS_URL)
        self.assertTrue(TABLETS_URL.endswith(".pdf"))

    def test_general_tests_start_with_non_numeric_applicability_checks(self):
        self.assertEqual(WHO_DP_AUDITS[GENERAL_ID]["criteria"], {})
        for test in ("uniformity", "disintegration"):
            item = WHO_DP_CONDITIONS[GENERAL_ID][test][0]
            self.assertEqual(item["key"], "applicability_check")
            self.assertTrue(item["conditional"])
            self.assertEqual(item["specification"], "")
            self.assertFalse(any(char.isdigit() for value in item["parameters"] for char in value["value"]))

    def test_mass_and_content_uniformity_stay_distinct_and_conditional(self):
        mass = variant(GENERAL_ID, "uniformity", "mass")
        content = variant(GENERAL_ID, "uniformity", "content")
        self.assertEqual(mass["source_url"], MASS_URL)
        self.assertEqual(content["source_url"], CONTENT_URL)
        self.assertTrue(mass["conditional"] and content["conditional"])
        self.assertEqual(parameters(mass)["검체 수"], ("20", "정"))
        self.assertEqual(parameters(content)["초기 검체 수"], ("10", "개 단위"))
        self.assertIn("500 mg", content["condition"])
        self.assertIn("5 mg", content["body"])

    def test_each_variant_owns_its_criterion_without_cross_method_carryover(self):
        for tests in WHO_DP_CONDITIONS.values():
            for variants in tests.values():
                for item in variants:
                    self.assertIn("specification", item)
                    self.assertEqual(bool(item["specification"]), item["key"] != "applicability_check")
        colour = variant(MONOGRAPH_ID, "related_substances", "four_aminophenol")
        tlc = variant(MONOGRAPH_ID, "related_substances", "tlc_impurities")
        self.assertIn("0.05 mg/g", colour["specification"])
        self.assertNotIn("0.05", tlc["specification"])
        self.assertIn("동일 Rf", tlc["specification"])
        self.assertIn("B+C", variant(MONOGRAPH_ID, "identity", "tlc_colour_BC")["specification"])
        self.assertIn("95.0–105.0%", variant(MONOGRAPH_ID, "assay", "uv_assay")["specification"])

    def test_disintegration_times_require_the_correct_coating_and_dissolution_check(self):
        uncoated = variant(GENERAL_ID, "disintegration", "uncoated")
        film = variant(GENERAL_ID, "disintegration", "film_coated")
        self.assertEqual(parameters(uncoated)["시험 시간"], ("15", "min"))
        self.assertEqual(parameters(film)["시험 시간"], ("30", "min"))
        for item in (uncoated, film):
            self.assertTrue(item["conditional"])
            self.assertEqual(item["source_url"], DISINTEGRATION_URL)
            self.assertEqual(parameters(item)["매질 온도"], ("35–39", "°C"))
            self.assertIn("dissolution", item["condition"])
            self.assertEqual(item["supporting_sources"][0]["source_url"], TABLETS_URL)

    def test_every_condition_retains_source_locator_edition_and_pending_applicability(self):
        for source_id, tests in WHO_DP_CONDITIONS.items():
            for test, variants in tests.items():
                self.assertEqual(len({item["key"] for item in variants}), len(variants), (source_id, test))
                for item in variants:
                    with self.subTest(source=source_id, test=test, variant=item["key"]):
                        self.assertEqual(urlsplit(item["source_url"]).hostname, "digicollections.net")
                        self.assertTrue(item["source"] and item["location"] and item["version"])
                        self.assertEqual(item["applicability"], "pending")
                        self.assertEqual(item["version"], EDITION12 if source_id == MONOGRAPH_ID else EDITION13)


if __name__ == "__main__":
    unittest.main(verbosity=2)
