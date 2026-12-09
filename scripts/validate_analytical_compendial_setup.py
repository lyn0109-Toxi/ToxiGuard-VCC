"""Offline checks for one-step, cited compendial setup and edit preservation."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from analytical_workspace import add_custom_test, calculate_preparation, new_workspace, select_tests
from analytical_compendial_setup import (KP_REAGENT_URL, PREP_MARKER_KEY, SETUP_KEY, SetupScopeConflict,
    initialize_identified_case, prepare_setup, requires_new_workspace)
from method_reference_defaults import profile_from_reference, resolve_catalog
from fda_reference_catalog import STARTER_CATALOG


class CompendialSetupChecks(unittest.TestCase):
    def test_one_identification_prepares_all_four_tests_without_mutating_input(self):
        original = new_workspace()
        before = deepcopy(original)
        result = prepare_setup(original, "텔미사르탄")
        self.assertEqual(original, before)
        self.assertEqual(result["selected"], ["identity", "assay", "related_substances", "water"])
        self.assertEqual(result["active_method_test"], "assay")
        self.assertEqual(result["product"]["reference_key"], "kr-telmisartan-api")
        self.assertEqual(result[SETUP_KEY]["status"], "source_ready")
        for key in result["selected"]:
            self.assertTrue(result["tests"][key]["source"])
            self.assertIn("2026", result["tests"][key]["version"])
            self.assertTrue(result[SETUP_KEY]["condition_cards"][key])

    def test_titration_has_no_invented_stock_or_lc_reference(self):
        result = prepare_setup(new_workspace(), "Telmisartan", lang="en")
        assay = result["tests"]["assay"]
        self.assertEqual(assay["sample"]["amount"], 190.0)
        self.assertIsNone(assay["sample"]["stock_ml"])
        self.assertIsNone(assay["reference"]["amount"])
        self.assertIsNone(assay["reference"]["stock_ml"])
        self.assertIn("potentiometrically", assay["preparation"])
        self.assertIn("0.1 mol/L", assay["preparation"])
        self.assertIn("do not define an 80 mL", assay["preparation"])
        self.assertNotIn("dilute to 40 mL", assay["preparation"])

    def test_related_preparations_are_nominal_and_keep_reference_potency_unknown(self):
        state = prepare_setup(new_workspace(), "Telmisartan", lang="en")
        record = state["tests"]["related_substances"]
        for kind in ("sample", "reference"):
            self.assertEqual(record[kind]["amount"], 100.0)
            self.assertEqual(record[kind]["stock_ml"], 40.0)
            self.assertIsNone(record[kind]["potency"])
            self.assertIsNone(record[kind]["water"])
            self.assertIsNone(record[kind]["review"])
        self.assertEqual(record["sample"]["steps"], [])
        self.assertEqual(record["reference"]["steps"], [{"aliquot_ml": 1.0, "final_ml": 100.0}])
        self.assertEqual(calculate_preparation(record["sample"], state["product"])["final_ug_ml"], 2500.0)
        with self.assertRaises(ValueError):
            calculate_preparation(record["reference"], state["product"], reference=True)
        cards = state[SETUP_KEY]["condition_cards"]["related_substances"]
        nominal = next(card for card in cards if card["value_kind"] == "calculated_nominal")
        self.assertIn("25 µg/mL", nominal["body"])
        self.assertIn("without assigned RS potency", nominal["body"])
        self.assertIn("230 nm", str(cards))
        self.assertIn("2 µL", str(cards))

    def test_loss_on_drying_does_not_invent_duration_or_kf_water(self):
        state = prepare_setup(new_workspace(), "Telmisartan", lang="en")
        sample = state["tests"]["water"]["sample"]
        self.assertEqual((sample["amount"], sample["amount_unit"]), (1000.0, "mg"))
        self.assertIsNone(sample["stock_ml"])
        self.assertIsNone(sample["water"])
        card = state[SETUP_KEY]["condition_cards"]["water"][0]
        self.assertIn("1 g at 105 °C", card["body"])
        self.assertIn("No drying duration is specified", card["body"])
        self.assertNotIn("4 hours", card["body"])

    def test_reagent_identity_cites_compendial_definition(self):
        state = prepare_setup(new_workspace(), "Telmisartan", lang="en")
        card = state[SETUP_KEY]["condition_cards"]["assay"][0]
        self.assertIn("acetic anhydride (아세트산탈수물) 75 mL", card["body"])
        self.assertNotIn("glacial", card["body"])
        self.assertEqual(card["supporting_sources"][0]["source_url"], KP_REAGENT_URL)
        self.assertIn("(CH3CO)2O", card["supporting_sources"][0]["source"])

    def test_user_overrides_and_clears_survive_repeated_setup(self):
        state = prepare_setup(new_workspace(), "Telmisartan")
        state["tests"]["assay"]["specification"] = "Synthetic user criterion"
        state["tests"]["assay"]["preparation"] = ""
        state["tests"]["assay"]["sample"]["amount"] = None
        state["tests"]["related_substances"]["reference"]["steps"] = []
        state["active_method_test"] = "water"
        result = prepare_setup(state, "Telmisartan")
        self.assertEqual(result["tests"]["assay"]["specification"], "Synthetic user criterion")
        self.assertEqual(result["tests"]["assay"]["preparation"], "")
        self.assertIsNone(result["tests"]["assay"]["sample"]["amount"])
        self.assertEqual(result["tests"]["related_substances"]["reference"]["steps"], [])
        self.assertEqual(result["active_method_test"], "water")

    def test_custom_preparation_does_not_receive_a_mixed_recipe(self):
        state = new_workspace()
        select_tests(state, ["related_substances"])
        state["tests"]["related_substances"]["sample"]["amount"] = 41.0
        original = deepcopy(state["tests"]["related_substances"]["sample"])
        result = prepare_setup(state, "Telmisartan")
        sample = result["tests"]["related_substances"]["sample"]
        self.assertEqual(sample["amount"], original["amount"])
        self.assertIsNone(sample["stock_ml"])
        self.assertEqual(sample[PREP_MARKER_KEY]["amount"]["action"], "preserved_existing")
        self.assertFalse(sample.get("input_sources"))

    def test_custom_method_does_not_receive_compendial_sample_quantities(self):
        state = new_workspace()
        select_tests(state, ["assay"])
        state["tests"]["assay"]["procedure"] = "Synthetic alternate assay procedure"
        result = prepare_setup(state, "Telmisartan")
        self.assertEqual(result["tests"]["assay"]["procedure"], "Synthetic alternate assay procedure")
        self.assertIsNone(result["tests"]["assay"]["sample"]["amount"])
        self.assertTrue(result[SETUP_KEY]["condition_cards"]["assay"])

    def test_existing_preparation_source_is_not_relabelled(self):
        state = new_workspace()
        select_tests(state, ["related_substances"])
        state["tests"]["related_substances"]["reference"].update({"source": "Synthetic existing recipe source", "basis_note": "Synthetic existing basis"})
        result = prepare_setup(state, "Telmisartan")
        reference = result["tests"]["related_substances"]["reference"]
        self.assertEqual(reference["source"], "Synthetic existing recipe source")
        self.assertEqual(reference["basis_note"], "Synthetic existing basis")
        self.assertIsNone(reference["amount"])

    def test_first_identity_preserves_custom_tests_and_other_product_fields(self):
        state = new_workspace()
        key = add_custom_test(state, "Synthetic custom test")
        state["tests"][key]["specification"] = "Synthetic retained requirement"
        state["product"].update({"batch": "fixture-batch", "manufacturer": "Fixture maker", "max_daily_api": 0.0})
        result = prepare_setup(state, "Telmisartan")
        self.assertIn(key, result["selected"])
        self.assertEqual(result["tests"][key]["specification"], "Synthetic retained requirement")
        self.assertEqual(result["product"]["batch"], "fixture-batch")
        self.assertEqual(result["product"]["max_daily_api"], 0.0)
        self.assertEqual(result["product"]["manufacturer"], "Fixture maker")

    def test_identified_subject_or_market_switch_requires_archiving(self):
        state = prepare_setup(new_workspace(), "Telmisartan")
        before = deepcopy(state)
        with self.assertRaises(SetupScopeConflict):
            prepare_setup(state, "Acetaminophen", market="US")
        with self.assertRaises(SetupScopeConflict):
            prepare_setup(state, "Telmisartan", market="US")
        self.assertEqual(state, before)
        next_profile = resolve_catalog({"material_type": "api", "name": "Telmisartan", "api_name": "Telmisartan", "market": "US"})
        self.assertTrue(requires_new_workspace(state, next_profile))
        # The UI owns archiving; a retry on a new workspace has no old values.
        next_state = prepare_setup(new_workspace(), "Telmisartan", market="US")
        self.assertIn("102.0", next_state["tests"]["assay"]["specification"])
        self.assertEqual(before, state)

    def test_alias_same_source_does_not_require_new_workspace(self):
        state = prepare_setup(new_workspace(), "Telmisartan")
        result = prepare_setup(state, "텔미사르탄", market="한국")
        self.assertEqual(result["product"]["reference_key"], "kr-telmisartan-api")
        self.assertEqual(result["tests"]["assay"]["sample"]["amount"], 190.0)

    def test_unknown_and_wrong_scope_never_receive_api_numbers(self):
        cases = [("Synthetic unknown material", "api", "KR", ""), ("Telmisartan", "finished_product", "KR", "Tablet"),
                 ("트윈스타정 40/5 mg", "finished_product", "KR", "oral_solid"), ("Telmisartan", "api", "KR", "Synthetic different salt")]
        for name, kind, market, form in cases:
            with self.subTest(name=name, kind=kind, form=form):
                state = prepare_setup(new_workspace(), name, kind, market, form)
                self.assertEqual(state[SETUP_KEY]["status"], "source_pending")
                self.assertEqual(state[SETUP_KEY]["condition_cards"], {})
                self.assertFalse(any("98.0" in record["specification"] for record in state["tests"].values()))

    def test_usp_definition_does_not_receive_kp_titration_or_lc(self):
        state = prepare_setup(new_workspace(), "Telmisartan", market="US", lang="en")
        self.assertEqual(state["selected"], ["assay"])
        self.assertIn("102.0", state["tests"]["assay"]["specification"])
        self.assertIsNone(state["tests"]["assay"]["sample"]["amount"])
        self.assertNotIn("related_substances", state["tests"])
        self.assertNotIn("190", str(state[SETUP_KEY]["condition_cards"]))

    def test_source_setup_does_not_create_reviews_runs_or_assigned_purity(self):
        state = prepare_setup(new_workspace(), "Telmisartan")
        self.assertFalse(state["example"])
        self.assertNotIn("runs", state)
        self.assertEqual(state[SETUP_KEY]["applicability"], "pending")
        for record in state["tests"].values():
            self.assertEqual(record["applicability"], "pending")
            self.assertIsNone(record["evidence_review"])
            self.assertIsNone(record["experiment_review"])
            self.assertIsNone(record["reference"]["potency"])
        self.assertIn("QC", state[SETUP_KEY]["notes"][0])

    def test_mass_unit_conversion_keeps_user_unit_and_nominal_source(self):
        state = new_workspace()
        select_tests(state, ["related_substances"])
        state["tests"]["related_substances"]["sample"]["amount_unit"] = "g"
        result = prepare_setup(state, "Telmisartan")
        sample = result["tests"]["related_substances"]["sample"]
        self.assertEqual((sample["amount"], sample["amount_unit"]), (0.1, "g"))
        origin = next(row for row in sample["input_sources"] if row["field"] == "amount")
        self.assertEqual(origin["source_amount_mg"], 100.0)
        self.assertTrue(origin["approximate"])

    def test_explicit_reference_profile_can_initialize_all_tests(self):
        record = next(record for record in STARTER_CATALOG if record.key == "kr-telmisartan-api")
        state = initialize_identified_case(new_workspace(), profile_from_reference(record))
        self.assertEqual(len(state["selected"]), 4)
        self.assertEqual(state["active_method_test"], "assay")

    def test_empty_subject_and_invalid_type_are_rejected_without_mutation(self):
        state = new_workspace()
        before = deepcopy(state)
        for action in (lambda: prepare_setup(state, ""), lambda: prepare_setup(state, "Telmisartan", material_type="invalid"),
                       lambda: prepare_setup(state, "Telmisartan", name="Other")):
            with self.assertRaises(ValueError):
                action()
        self.assertEqual(state, before)

    def test_display_metrics_preserve_source_scope_bodies_and_unreported_duration(self):
        for lang in ("ko", "en"):
            with self.subTest(lang=lang):
                state = prepare_setup(new_workspace(), "Telmisartan", lang=lang)
                metrics = state[SETUP_KEY]["metrics"]
                self.assertEqual({key: len(rows) for key, rows in metrics.items()}, {"identity": 2, "assay": 5, "related_substances": 6, "water": 4})
                for rows in metrics.values():
                    for item in rows:
                        self.assertIsInstance(item["value"], str)
                        self.assertTrue(item["source_url"].startswith("https://www.mfds.go.kr/"))
                        self.assertIn("2026-44", item["version"])
                        self.assertIn("PDF p.", item["location"])
                        self.assertEqual(item["status"], "source_verified")
                        self.assertEqual(item["applicability"], "pending")
                self.assertIn("190 mg", metrics["assay"][0]["value"])
                self.assertEqual(metrics["assay"][1]["value"], "5 mL + 75 mL")
                self.assertEqual(metrics["assay"][3]["value"], "25.73 mg / mL")
                self.assertEqual(metrics["related_substances"][1]["value"], "100 mg → 40 mL → 1/100")
                self.assertEqual(metrics["related_substances"][2]["value"], "230 nm · 2 µL")
                self.assertIn("4.0 × 125 mm", metrics["related_substances"][3]["value"])
                self.assertEqual(metrics["water"][2]["value"], "≤1.5%")
                self.assertEqual(metrics["water"][3]["value"], "미기재" if lang == "ko" else "Not specified")
                before = deepcopy(state)
                repeated = prepare_setup(state, "Telmisartan", lang=lang)
                self.assertEqual(repeated["tests"], before["tests"])
                self.assertEqual(repeated[SETUP_KEY]["condition_cards"], before[SETUP_KEY]["condition_cards"])
                self.assertIsNone(repeated["tests"]["assay"]["sample"]["stock_ml"])
        foreign = prepare_setup(new_workspace(), "Telmisartan", market="US")
        unknown = prepare_setup(new_workspace(), "Synthetic unknown material")
        self.assertEqual(foreign[SETUP_KEY]["metrics"], {})
        self.assertEqual(unknown[SETUP_KEY]["metrics"], {})


if __name__ == "__main__":
    unittest.main(verbosity=2)
