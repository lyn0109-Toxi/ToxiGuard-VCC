"""Offline scope, provenance and user-edit guards for cited method defaults."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytical_intake import build_plan
from analytical_workspace import new_workspace, select_tests
from fda_reference_catalog import Localized, STARTER_CATALOG, related_compendial_references, search_references
import method_reference_defaults as defaults
from who_dp_source import WHO_DP_REFERENCES, MONOGRAPH_ID, GENERAL_ID

CATALOG = {record.key: record for record in STARTER_CATALOG}


def api(market="KR", name="Telmisartan"):
    return {"material_type": "api", "name": name, "api_name": name, "market": market}


class MethodReferenceDefaultChecks(unittest.TestCase):
    def test_besylate_api_and_tablet_defaults_keep_salt_and_label_basis_separate(self):
        for name in ("Amlodipine", "암로디핀", "S-Amlodipine", "Amlodipine maleate"):
            profile = defaults.resolve_catalog(api("US", name))
            self.assertFalse(profile["seed_allowed"])
            self.assertEqual(profile["tests"], {})
        profile = defaults.resolve_catalog(api("US", "Amlodipine Besylate"))
        self.assertTrue(profile["seed_allowed"])
        self.assertEqual(profile["id"], "us-amlodipine-besylate-api-usp")
        assay = profile["tests"]["assay"]
        self.assertEqual(assay["basis"], "anhydrous_basis")
        self.assertEqual(assay["criteria"][0]["analyte"], "amlodipine_besylate")
        self.assertEqual((assay["criteria"][0]["lower"], assay["criteria"][0]["upper"]), (97.0, 102.0))
        self.assertTrue(assay["provenance"][0]["preview_only"])
        self.assertIn("2023", assay["fields"]["version"])
        state = defaults.seed_defaults(new_workspace(), "assay", profile)
        self.assertEqual(state["tests"]["assay"]["procedure"], "")
        self.assertEqual(state["tests"]["assay"]["applicability"], "pending")
        tablet = defaults.profile_from_reference(CATALOG["us-amlodipine-besylate-tablets-usp"])
        self.assertEqual(tablet["tests"]["assay"]["basis"], "amlodipine_free_base_label_claim")
        self.assertEqual(tablet["tests"]["assay"]["criteria"][0]["analyte"], "amlodipine")
        self.assertEqual(set(tablet["tests"]), {"assay"})
        self.assertEqual(tablet["tests"]["assay"]["fields"]["procedure"], "")

    def test_who_impurity_units_and_conditional_general_tests_remain_source_scoped(self):
        records = {record.key: record for record in WHO_DP_REFERENCES}
        profile = defaults.profile_from_reference(records[MONOGRAPH_ID], "en")
        impurity = profile["tests"]["related_substances"]
        self.assertEqual(impurity["unit"], "mg/g (4-aminophenol only)")
        self.assertEqual(impurity["criteria"], [{"analyte": "4-aminophenol", "upper": 0.05, "unit": "mg/g", "basis": "4-aminophenol in the specified paracetamol residue"}])
        self.assertEqual(impurity["basis"], "impurity_specific_and_TLC_reference_comparison")
        self.assertIn("Twelfth", impurity["fields"]["version"])
        self.assertEqual((profile["tests"]["assay"]["criteria"][0]["lower"], profile["tests"]["assay"]["criteria"][0]["upper"]), (95.0, 105.0))
        self.assertNotIn("dissolution", profile["tests"])
        general = defaults.profile_from_reference(records[GENERAL_ID], "en")
        self.assertEqual(set(general["tests"]), {"appearance", "uniformity", "disintegration"})
        for method in general["tests"].values():
            self.assertEqual(method["criteria"], [])
            self.assertEqual(method["unit"], "")
            self.assertEqual(method["applicability"], "pending")
            self.assertIn("Thirteenth", method["fields"]["version"])

    def test_related_finished_sources_keep_the_exact_active_set(self):
        for query in ("Micardis", "텔미사르탄"):
            references = defaults.resolve_catalog(query)["references"]
            ids = {row["id"] for row in references}
            self.assertIn("us-telmisartan-tablets-usp", ids)
            self.assertNotIn("us-telmisartan-amlodipine-tablets-usp", ids)
            self.assertNotIn("kr-twynsta-40-5", ids)
        combination = defaults.resolve_catalog("트윈스타")["references"]
        ids = {row["id"] for row in combination}
        self.assertIn("us-telmisartan-amlodipine-tablets-usp", ids)
        self.assertNotIn("us-telmisartan-tablets-usp", ids)

    def test_tylenol_brand_discovers_separate_api_and_tablet_sources_without_seeding(self):
        for query in ("타이레놀", "Tylenol"):
            with self.subTest(query=query):
                profile = defaults.resolve_catalog(query)
                self.assertFalse(profile["seed_allowed"])
                self.assertEqual(profile["tests"], {})
                references = {row["id"]: row for row in profile["references"]}
                self.assertIn("kr-tylenol-500-202106092", references)
                self.assertIn("us-acetaminophen-api-usp", references)
                self.assertIn("us-acetaminophen-tablets-usp", references)
                self.assertEqual(references["kr-tylenol-500-202106092"]["tests"], {})
                self.assertEqual(references["us-tylenol-extra-strength-50580-937"]["tests"], {})
                self.assertEqual(references["us-acetaminophen-api-usp"]["tests"]["assay"]["basis"], "dried_basis")
                self.assertEqual(references["us-acetaminophen-tablets-usp"]["tests"]["assay"]["basis"], "label_claim")
                self.assertEqual(defaults.seed_defaults(new_workspace(), "assay", profile)["tests"]["assay"]["specification"], "")

    def test_tylenol_exact_spelling_and_modified_forms_do_not_cross_link(self):
        for query in ("타이레놀정 500mg", "타이레놀정500밀리그람", "타이레놀정 500밀리그램"):
            matches = search_references(query)
            self.assertEqual([row.key for row in matches], ["kr-tylenol-500-202106092"])
            self.assertEqual([row.key for row in related_compendial_references(matches, STARTER_CATALOG)], ["us-acetaminophen-tablets-usp"])
        base = CATALOG["kr-tylenol-500-202106092"]
        for form in ("Extended-release tablet", "Oral suspension", "Powder", "Chewable tablet"):
            modified = replace(base, key="fixture-other-form", name=Localized("별도 제형", "Distinct formulation"), dosage_form=Localized("별도 제형", form))
            self.assertEqual(related_compendial_references((modified,), STARTER_CATALOG), ())
        combination = replace(base, key="fixture-combination", ingredients=(*base.ingredients, Localized("합성 비교성분", "Synthetic second active")))
        self.assertEqual(related_compendial_references((combination,), STARTER_CATALOG), ())
        for query in ("Tylenol ER", "어린이 타이레놀", "타이레놀 8시간 이알 서방정"):
            self.assertEqual(search_references(query), ())

    def test_selected_acetaminophen_tablet_monograph_is_not_a_brand_approval(self):
        profile = defaults.profile_from_reference(CATALOG["us-acetaminophen-tablets-usp"])
        self.assertTrue(profile["seed_allowed"])
        state = defaults.seed_defaults(new_workspace(), "assay", profile)
        row = state["tests"]["assay"]
        self.assertIn("90.0–110.0", row["specification"])
        self.assertNotIn("98.0", row["specification"])
        self.assertEqual(row["procedure"], "")
        self.assertIn("USPNF_M200_05_01", row["source"])
        self.assertIn("2021", row["version"])
        self.assertIn("2026-12-10", row["location"])
        self.assertEqual(row["applicability"], "pending")
        self.assertIsNone(row["evidence_review"])
        self.assertIsNone(row["experiment_review"])

    def test_kp_api_keeps_verified_numeric_units_basis_and_edition(self):
        profile = defaults.resolve_catalog(api())
        self.assertTrue(profile["seed_allowed"])
        self.assertEqual(profile["id"], "kr-telmisartan-api")
        assay = profile["tests"]["assay"]
        self.assertIn("98.0–101.0", assay["fields"]["specification"])
        self.assertEqual(assay["unit"], "%")
        self.assertEqual(assay["basis"], "dried_basis")
        self.assertEqual(assay["criteria"][0]["upper"], 101.0)
        self.assertIn("2026-44", assay["fields"]["version"])
        self.assertIn("1166", assay["fields"]["location"])
        self.assertIn("mfds.go.kr", assay["fields"]["source"])
        self.assertEqual(assay["applicability"], "pending")
        self.assertNotIn("dissolution", profile["tests"])

    def test_us_api_definition_is_not_the_korean_criterion(self):
        profile = defaults.resolve_catalog(api("US"), "en")
        method = profile["tests"]["assay"]
        self.assertIn("98.0–102.0", method["fields"]["specification"])
        self.assertNotIn("101.0", method["fields"]["specification"])
        self.assertIn("2020", method["fields"]["version"])
        self.assertTrue(method["provenance"][0]["preview_only"])
        self.assertIn("current complete monograph", method["provenance"][0]["applicability_note"])

    def test_api_and_compendial_tablet_have_distinct_scope_and_basis(self):
        profile = defaults.resolve_catalog({"material_type": "finished_product", "name": "Telmisartan Tablets", "market": "US", "dosage_form": "Tablet"}, "en")
        self.assertTrue(profile["seed_allowed"])
        self.assertEqual(profile["material_type"], "finished_product")
        method = profile["tests"]["assay"]
        self.assertIn("90.0–110.0", method["fields"]["specification"])
        self.assertEqual(method["basis"], "label_claim")
        self.assertNotIn("98.0", method["fields"]["specification"])
        self.assertNotIn("dissolution", profile["tests"])

    def test_korean_finished_product_has_no_imported_api_or_us_release_limit(self):
        plan = build_plan("finished_product", product_name="트윈스타정 40/5 mg", form="oral_solid", market="한국")
        profile = defaults.resolve_catalog(plan)
        self.assertTrue(profile["seed_allowed"])
        self.assertEqual(profile["id"], "kr-twynsta-40-5")
        self.assertEqual(profile["tests"], {})
        state = defaults.seed_defaults(new_workspace(), "assay", profile)
        self.assertEqual(state["tests"]["assay"]["specification"], "")
        self.assertEqual(state["tests"]["assay"]["source"], "")
        self.assertIn("purpose", state["tests"]["assay"][defaults.MARKER_KEY])

    def test_market_subject_strength_and_form_are_not_guessed(self):
        contexts = [api(""), api("JP"), {**api(), "form": "Synthetic different salt"},
                    {"material_type": "finished_product", "name": "Twynsta", "market": "KR", "dosage_form": "Tablet"},
                    {"material_type": "finished_product", "name": "Telmisartan Tablets", "market": "US", "dosage_form": "modified_release"},
                    {"material_type": "finished_product", "name": "Telmisartan Tablets", "market": "US", "dosage_form": ""},
                    {**api(), "reference_key": "us-telmisartan-api-usp"}]
        for context in contexts:
            with self.subTest(context=context):
                profile = defaults.resolve_catalog(context)
                self.assertFalse(profile["seed_allowed"])
                state = defaults.seed_defaults(new_workspace(), "assay", profile)
                self.assertEqual(state["tests"]["assay"]["specification"], "")
        query = defaults.resolve_catalog("텔미사르탄")
        self.assertFalse(query["seed_allowed"])
        self.assertTrue(defaults.comparison_rows(query))

    def test_selected_existing_reference_reuses_acetaminophen_definition(self):
        profile = defaults.profile_from_reference(CATALOG["us-acetaminophen-api-usp"], "en")
        self.assertTrue(profile["seed_allowed"])
        state = defaults.seed_defaults(new_workspace(), "assay", profile, "en")
        record = state["tests"]["assay"]
        self.assertIn("98.0–102.0", record["specification"])
        self.assertIn("dried", record["specification"])
        self.assertIn("2022", record["version"])
        self.assertIn("USPNF_M150_05_01", record["source"])
        finished = defaults.profile_from_reference(CATALOG["us-tylenol-extra-strength-50580-937"], "en")
        self.assertEqual(finished["tests"], {})

    def test_brand_without_strength_has_readonly_comparison_but_no_seed(self):
        for name in ("Twynsta", "트윈스타"):
            with self.subTest(name=name):
                profile = defaults.resolve_catalog(name)
                self.assertFalse(profile["seed_allowed"])
                self.assertTrue(profile["references"])
                self.assertTrue(defaults.comparison_rows(profile))
                keys = {record["id"] for record in profile["references"]}
                self.assertIn("kr-twynsta-40-5", keys)
                state = defaults.seed_defaults(new_workspace(), "assay", profile)
                self.assertEqual(state["tests"]["assay"]["specification"], "")
        profile = defaults.resolve_catalog({"material_type": "finished_product", "name": "Twynsta", "market": "KR", "dosage_form": "Tablet"})
        self.assertFalse(profile["seed_allowed"])
        self.assertTrue(profile["references"])

    def test_seed_is_immutable_and_does_not_create_approval_or_preparation(self):
        state = new_workspace()
        select_tests(state, ["assay"])
        before = deepcopy(state)
        profile = defaults.resolve_catalog(api())
        result = defaults.seed_defaults(state, "assay", profile)
        self.assertEqual(state, before)
        self.assertIsNot(result, state)
        self.assertIn("101.0", result["tests"]["assay"]["specification"])
        record = result["tests"]["assay"]
        self.assertEqual(record["applicability"], "pending")
        self.assertIsNone(record["evidence_review"])
        self.assertIsNone(record["experiment_review"])
        self.assertEqual(record["sample"], before["tests"]["assay"]["sample"])
        self.assertEqual(record["reference"], before["tests"]["assay"]["reference"])
        self.assertEqual(result["product"], before["product"])
        self.assertFalse(result["example"])

    def test_existing_fields_and_provenance_never_overwrite(self):
        state = new_workspace()
        select_tests(state, ["assay"])
        custom = {"specification": "Synthetic user range", "procedure": "Synthetic user method", "source": "Synthetic user source", "version": "fixture-release"}
        state["tests"]["assay"].update(custom)
        origin = {"field": "specification", "value_kind": "entered", "source": "Synthetic source of override"}
        state["tests"]["assay"]["input_sources"] = [origin]
        result = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(api()))
        for field, value in custom.items():
            self.assertEqual(result["tests"]["assay"][field], value)
        self.assertEqual(result["tests"]["assay"]["input_sources"][0], origin)
        self.assertEqual(sum(row["field"] == "specification" for row in result["tests"]["assay"]["input_sources"]), 1)

    def test_user_clear_and_override_stay_after_repeat_seed(self):
        profile = defaults.resolve_catalog(api())
        state = defaults.seed_defaults(new_workspace(), "assay", profile)
        count = len(state["tests"]["assay"]["input_sources"])
        state["tests"]["assay"]["specification"] = ""
        state["tests"]["assay"]["procedure"] = "Synthetic revised method"
        result = defaults.seed_defaults(state, "assay", profile)
        self.assertEqual(result["tests"]["assay"]["specification"], "")
        self.assertEqual(result["tests"]["assay"]["procedure"], "Synthetic revised method")
        self.assertEqual(len(result["tests"]["assay"]["input_sources"]), count)

    def test_blank_field_with_user_provenance_is_user_owned(self):
        state = new_workspace()
        select_tests(state, ["assay"])
        state["tests"]["assay"]["input_sources"] = [{"field": "specification", "value_kind": "entered", "source": "Synthetic pending source"}]
        result = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(api()))
        self.assertEqual(result["tests"]["assay"]["specification"], "")
        self.assertEqual(result["tests"]["assay"][defaults.MARKER_KEY]["specification"]["action"], "preserved_existing")

    def test_mixed_user_criterion_does_not_borrow_global_source_metadata(self):
        state = new_workspace()
        select_tests(state, ["assay"])
        state["tests"]["assay"]["specification"] = "Synthetic unlinked user criterion"
        result = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(api()))
        record = result["tests"]["assay"]
        self.assertEqual(record["source"], "")
        self.assertEqual(record["version"], "")
        self.assertEqual(record["specification"], "Synthetic unlinked user criterion")
        self.assertIn("공시험", record["procedure"])
        self.assertTrue(any(row["field"] == "procedure" and "mfds.go.kr" in row["source_url"] for row in record["input_sources"]))

    def test_changed_scope_preserves_values_and_exposes_warning(self):
        first = defaults.resolve_catalog(api())
        state = defaults.seed_defaults(new_workspace(), "assay", first)
        original_context = deepcopy(state["tests"]["assay"]["reference_default_context"])
        finished = defaults.profile_from_reference(CATALOG["eu-twynsta"], "en")
        result = defaults.seed_defaults(state, "assay", finished, "en")
        record = result["tests"]["assay"]
        self.assertIn("101.0", record["specification"])
        self.assertEqual(record["reference_default_context"], original_context)
        self.assertTrue(record["reference_default_scope_changed"])
        self.assertIn("Recheck", record["reference_default_scope_warning"])
        same = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(api("한국", "텔미사르탄")))
        self.assertFalse(same["tests"]["assay"]["reference_default_scope_changed"])

    def test_paired_comparison_cites_distinct_markets_and_bases(self):
        for lang, api_column, dp_column in (("ko", "원료 API", "완제"), ("en", "Drug substance / API", "Finished drug product")):
            rows = defaults.comparison_rows(defaults.resolve_catalog(api(), lang), lang)
            assay = next(row for row in rows if "101.0" in row[api_column])
            self.assertIn("102.0", assay[api_column])
            self.assertIn("90.0–110.0", assay[dp_column])
            self.assertIn("label_claim", assay[dp_column])
            self.assertIn("dried_basis", assay[api_column])
            text = str(assay)
            self.assertIn("mfds.go.kr", text)
            self.assertIn("doi.usp.org", text)
            self.assertIn("2023", text)

    def test_generic_plan_does_not_create_a_false_prior_source_scope(self):
        state = new_workspace()
        state = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(state["product"]))
        record = state["tests"]["assay"]
        self.assertNotIn("reference_default_context", record)
        self.assertFalse(record["reference_default_scope_changed"])
        state["product"].update(api())
        state = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(state["product"]))
        record = state["tests"]["assay"]
        self.assertIn("101.0", record["specification"])
        self.assertEqual(record["reference_default_context"]["reference_id"], "kr-telmisartan-api")
        self.assertFalse(record["reference_default_scope_changed"])
        self.assertEqual(record["reference_default_scope_warning"], "")

    def test_wrong_profile_cannot_seed_a_populated_workspace_of_another_scope(self):
        state = new_workspace()
        state["product"].update({"material_type": "finished_product", "name": "Telmisartan Tablets", "market": "US", "dosage_form": "Tablet"})
        result = defaults.seed_defaults(state, "assay", defaults.resolve_catalog(api()), "en")
        record = result["tests"]["assay"]
        self.assertEqual(record["specification"], "")
        self.assertTrue(record["reference_default_profile_mismatch"])
        self.assertIn("does not match", record["reference_default_scope_warning"])

    def test_unknown_or_biological_material_gets_no_generic_numeric_limits(self):
        profile = defaults.resolve_catalog(api("KR", "Synthetic biological material"))
        self.assertFalse(profile["seed_allowed"])
        for key in ("assay", "endotoxin", "sterility"):
            state = defaults.seed_defaults(new_workspace(), key, profile, "en")
            record = state["tests"][key]
            self.assertEqual(record["specification"], "")
            self.assertEqual(record["procedure"], "")
            self.assertEqual(record["source"], "")
            self.assertIn("does not replace", record["verification_plan"])
            self.assertTrue(all(origin["value_kind"] == "proposal" for origin in record["input_sources"]))

    def test_arbitrary_caller_method_is_not_promoted_to_verified_default(self):
        base = CATALOG["us-telmisartan-api-usp"]
        fabricated = replace(base, key="fixture-unverified-method", methods=(replace(base.methods[0], criterion=Localized("임의 수치", "Synthetic numeric range 7–9")),))
        profile = defaults.profile_from_reference(fabricated, "en")
        self.assertEqual(profile["tests"], {})
        state = defaults.seed_defaults(new_workspace(), "assay", profile, "en")
        self.assertEqual(state["tests"]["assay"]["specification"], "")

    def test_sst_and_loss_on_drying_do_not_become_experiment_or_water_potency(self):
        profile = defaults.resolve_catalog(api(), "en")
        related = defaults.seed_defaults(new_workspace(), "related_substances", profile, "en")["tests"]["related_substances"]
        self.assertIn("RSD ≤5.0%", related["sst"])
        self.assertIn("Separate from method-precision", related["sst"])
        self.assertIsNone(related["experiment_review"])
        water = defaults.seed_defaults(new_workspace(), "water", profile, "en")["tests"]["water"]
        self.assertIn("1.5", water["specification"])
        self.assertIn("105", water["procedure"])
        self.assertIsNone(water["sample"]["water"])
        self.assertIsNone(water["reference"]["potency"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
