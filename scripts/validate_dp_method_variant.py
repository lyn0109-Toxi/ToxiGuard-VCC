"""Pure regressions for selected DP source branches and workspace preservation."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import dp_method_settings as settings
from dp_method_sources import ADDITIONAL_DP_REFERENCES, FDA_COMBINATION_ID, USP_TELMISARTAN_2017_ID
from method_reference_defaults import profile_from_reference
from who_dp_source import (
    CONTENT_URL, DISINTEGRATION_URL, EDITION13, GENERAL_ID, MASS_URL,
    MONOGRAPH_ID, TABLETS_URL, WHO_DP_REFERENCES,
)


RECORDS = {r.key: r for r in (*ADDITIONAL_DP_REFERENCES, *WHO_DP_REFERENCES)}


def reference(source_id):
    return profile_from_reference(RECORDS[source_id], "en")


def branch(source_id, test, key):
    return next(v for v in settings.conditions(source_id, test) if v["key"] == key)


def workspace(source_id, test, *, key=None):
    target = {"input_sources": [], "specification": "", "procedure": ""}
    if key:
        target["documentary_variant_key"] = f"{source_id}:{test}:{key}"
    return {"product": {"reference_key": source_id}, "tests": {test: target},
            "selected": [test], "compendial_setup": {}}


class SelectedDPVariantChecks(unittest.TestCase):
    def test_telmisartan_test_two_owns_q80_45min_not_test_one(self):
        v = branch(USP_TELMISARTAN_2017_ID, "dissolution", "test_2")
        view = settings.variant_reference(reference(USP_TELMISARTAN_2017_ID), "dissolution", v, multiple=True)
        method = view["tests"]["dissolution"]
        self.assertEqual(method["criteria"], [v["criterion"]])
        self.assertEqual((method["criteria"][0]["lower"], method["criteria"][0]["time_min"]), (80, 45))
        self.assertIn("Q = 80%", method["fields"]["specification"])
        self.assertNotIn("75", method["fields"]["specification"])

    def test_telmisartan_test_two_owns_298nm_and_25cm_lc(self):
        v = branch(USP_TELMISARTAN_2017_ID, "dissolution", "test_2")
        procedure = settings.variant_reference(reference(USP_TELMISARTAN_2017_ID), "dissolution", v, multiple=True)["tests"]["dissolution"]["fields"]["procedure"]
        self.assertIn("LC–UV", procedure)
        self.assertIn("298 nm", procedure)
        self.assertIn("25 cm", procedure)
        self.assertNotIn("296 nm", procedure)
        self.assertNotIn("4 cm", procedure)

    def test_fda_analytes_keep_900_500ml_and_have_no_invented_q(self):
        for key, volume in (("telmisartan", "900 mL"), ("amlodipine", "500 mL")):
            v = branch(FDA_COMBINATION_ID, "dissolution", key)
            method = settings.variant_reference(reference(FDA_COMBINATION_ID), "dissolution", v, multiple=True)["tests"]["dissolution"]
            self.assertIn(volume, method["fields"]["procedure"])
            self.assertEqual(method["fields"]["specification"], "")
            self.assertEqual(method["criteria"], [])
            self.assertEqual(method["basis"], "unknown")
            self.assertNotIn("q", {p["key"] for p in v["parameters"]})

    def test_who_four_aminophenol_owns_mgg_not_percent(self):
        v = branch(MONOGRAPH_ID, "related_substances", "four_aminophenol")
        method = settings.variant_reference(reference(MONOGRAPH_ID), "related_substances", v, multiple=True)["tests"]["related_substances"]
        self.assertEqual(method["unit"], "mg/g")
        self.assertEqual(method["criteria"][0]["analyte"], "4-aminophenol")
        self.assertEqual(method["criteria"][0]["upper"], 0.05)
        self.assertIn("mg/g", method["fields"]["specification"])
        self.assertNotEqual(method["unit"], "%")

    def test_who_tlc_does_not_inherit_four_aminophenol_numeric_criterion(self):
        v = branch(MONOGRAPH_ID, "related_substances", "tlc_impurities")
        method = settings.variant_reference(reference(MONOGRAPH_ID), "related_substances", v, multiple=True)["tests"]["related_substances"]
        self.assertEqual(method["criteria"], [])
        self.assertEqual(method["unit"], "")
        self.assertNotIn("0.05", method["fields"]["specification"])
        self.assertIn("F", method["fields"]["specification"])

    def test_who_content_branch_replaces_mass_chapter_with_exact_51_source(self):
        v = branch(GENERAL_ID, "uniformity", "content")
        view = settings.variant_reference(reference(GENERAL_ID), "uniformity", v, multiple=True)
        method = view["tests"]["uniformity"]
        self.assertEqual(method["provenance"][0]["source_url"], CONTENT_URL)
        self.assertNotEqual(method["provenance"][0]["source_url"], MASS_URL)
        self.assertIn("5.1", method["fields"]["source"])
        self.assertIn(CONTENT_URL, method["fields"]["source"])
        self.assertEqual(view["provenance"][0]["source_url"], CONTENT_URL)

    def test_unselected_multiple_branch_has_blank_criterion(self):
        # The render layer also tests its unselected branch; the pure helper
        # must clear every criterion when it is given no selected variant.
        method = settings.variant_reference(reference(USP_TELMISARTAN_2017_ID), "dissolution", {}, multiple=True)["tests"]["dissolution"]
        self.assertEqual(method["fields"]["specification"], "")
        self.assertEqual((method["criteria"], method["unit"], method["basis"]), ([], "", "unknown"))

    def test_parameter_units_are_appended_once_and_source_survives(self):
        v = {"source_url": "https://example.org/source", "version": "v1", "location": "p.1", "parameters": [
            {"label": "속도", "label_en": "Speed", "value": "75 rpm", "unit": "rpm"},
            {"label": "부피", "label_en": "Volume", "value": "500", "unit": "mL"},
            {"label": "파장", "label_en": "Wavelength", "value": "298 NM", "unit": "nm"}]}
        rows = settings.parameter_rows(v, "en")
        self.assertEqual([r["value"] for r in rows], ["75 rpm", "500 mL", "298 NM"])
        self.assertEqual(rows[0]["label"], "Speed")
        self.assertTrue(all(r["source_url"] == v["source_url"] for r in rows))

    def test_conditions_returns_deep_copy_of_shared_source_data(self):
        before = settings.conditions(USP_TELMISARTAN_2017_ID, "dissolution")
        changed = settings.conditions(USP_TELMISARTAN_2017_ID, "dissolution")
        changed[1]["parameters"][0]["value"] = "changed"
        self.assertEqual(settings.conditions(USP_TELMISARTAN_2017_ID, "dissolution"), before)

    def test_variant_reference_never_mutates_profile_or_branch(self):
        ref = reference(MONOGRAPH_ID)
        v = branch(MONOGRAPH_ID, "related_substances", "four_aminophenol")
        before_ref, before_variant = deepcopy(ref), deepcopy(v)
        result = settings.variant_reference(ref, "related_substances", v, multiple=True)
        result["tests"]["related_substances"]["criteria"][0]["upper"] = 999
        self.assertEqual(ref, before_ref)
        self.assertEqual(v, before_variant)

    def test_open_different_variant_archives_reviewed_workspace_before_prepare(self):
        rid, test = USP_TELMISARTAN_2017_ID, "dissolution"
        old = workspace(rid, test, key="test_1")
        old["tests"][test].update({"specification": "user reviewed", "evidence_review": {"approved": True}})
        old_copy = deepcopy(old)
        state = {settings.STATE_KEY: old}
        def prepare(*_):
            self.assertNotIn(settings.STATE_KEY, state)
            return workspace(rid, test)
        with patch.object(settings, "st", SimpleNamespace(session_state=state)), patch("method_reference_ui._prepare_lookup_reference", side_effect=prepare), patch.object(settings, "refresh_reviews"):
            settings._open_variant(RECORDS[rid], test, branch(rid, test, "test_2"), "en", lambda _: None)
        self.assertEqual(state["analytical_method_archives"], [old_copy])
        self.assertIn("Q = 80%", state[settings.STATE_KEY]["tests"][test]["specification"])

    def test_open_same_variant_preserves_user_edits_and_review(self):
        rid, test = USP_TELMISARTAN_2017_ID, "dissolution"
        current = workspace(rid, test, key="test_2")
        target = current["tests"][test]
        target.update({"specification": "user edited", "evidence_review": {"reviewed": True}, "input_sources": [{"field": "specification", "value_kind": "user"}]})
        before = deepcopy(target)
        state = {settings.STATE_KEY: current}
        with patch.object(settings, "st", SimpleNamespace(session_state=state)), patch("method_reference_ui._prepare_lookup_reference", return_value=current), patch.object(settings, "refresh_reviews"):
            settings._open_variant(RECORDS[rid], test, branch(rid, test, "test_2"), "en", lambda _: None)
        self.assertEqual(state[settings.STATE_KEY]["tests"][test], before)
        self.assertNotIn("analytical_method_archives", state)

    def test_open_selected_variant_seeds_pending_provenance_and_metrics(self):
        rid, test = USP_TELMISARTAN_2017_ID, "dissolution"
        current = workspace(rid, test)
        state, navigation = {}, []
        v = branch(rid, test, "test_2")
        with patch.object(settings, "st", SimpleNamespace(session_state=state)), patch("method_reference_ui._prepare_lookup_reference", return_value=current), patch.object(settings, "refresh_reviews") as reviews:
            settings._open_variant(RECORDS[rid], test, v, "en", navigation.append)
        saved = state[settings.STATE_KEY]
        target = saved["tests"][test]
        self.assertEqual(target["documentary_variant_key"], f"{rid}:{test}:test_2")
        self.assertEqual(target["applicability"], "pending")
        self.assertIsNone(target["evidence_review"])
        self.assertIsNone(target["experiment_review"])
        self.assertFalse(target["planning_only"])
        self.assertFalse(target["source_variant_pending"])
        self.assertEqual(saved["compendial_setup"]["metrics"][test], settings.parameter_rows(v, "en"))
        self.assertTrue(all(s["applicability"] == "pending" for s in target["input_sources"]))
        self.assertEqual(navigation, ["method"])
        reviews.assert_called_once_with(saved)

    def test_open_rejects_tampered_q_invalid_key_or_none_before_state_mutation(self):
        rid, test = USP_TELMISARTAN_2017_ID, "dissolution"
        tampered = branch(rid, test, "test_2")
        tampered["criterion"]["lower"] = 99
        bad_key = branch(rid, test, "test_2")
        bad_key["key"] = "not_a_source_test"
        for invalid in (tampered, bad_key, None):
            with self.subTest(invalid=invalid):
                state = {settings.STATE_KEY: workspace(rid, test, key="test_1")}
                before = deepcopy(state)
                with patch.object(settings, "st", SimpleNamespace(session_state=state)), patch("method_reference_ui._prepare_lookup_reference") as prepare, patch.object(settings, "refresh_reviews") as reviews:
                    with self.assertRaises(ValueError):
                        settings._open_variant(RECORDS[rid], test, invalid, "en", lambda _: self.fail("Invalid branch navigated"))
                self.assertEqual(state, before)
                prepare.assert_not_called()
                reviews.assert_not_called()

    def test_open_rejects_applicability_only_check_before_any_numeric_application(self):
        rid, test = GENERAL_ID, "uniformity"
        v = branch(rid, test, "applicability_check")
        state = {settings.STATE_KEY: workspace(rid, test)}
        before = deepcopy(state)
        with patch.object(settings, "st", SimpleNamespace(session_state=state)), patch("method_reference_ui._prepare_lookup_reference") as prepare, patch.object(settings, "refresh_reviews") as reviews:
            with self.assertRaises(ValueError):
                settings._open_variant(RECORDS[rid], test, v, "en", lambda _: self.fail("Applicability check navigated"))
        self.assertEqual(state, before)
        prepare.assert_not_called()
        reviews.assert_not_called()

    def test_who_disintegration_keeps_primary_and_form_specific_supporting_source(self):
        for key in ("uncoated", "film_coated"):
            with self.subTest(key=key):
                v = branch(GENERAL_ID, "disintegration", key)
                view = settings.variant_reference(reference(GENERAL_ID), "disintegration", v, multiple=True)
                method = view["tests"]["disintegration"]
                self.assertEqual(method["provenance"][0]["source_url"], DISINTEGRATION_URL)
                self.assertEqual({s["source_url"] for s in method["provenance"]}, {DISINTEGRATION_URL, TABLETS_URL})
                self.assertEqual(view["provenance"], method["provenance"])
                self.assertIn(TABLETS_URL, method["fields"]["source"])
                self.assertTrue(all(s["applicability"] == "pending" for s in method["provenance"]))

    def test_who_15_30min_time_parameters_point_to_exact_tablet_pages(self):
        for key, minutes, location in (("uncoated", "15 min", "PDF p.3 · Uncoated tablets"),
                                       ("film_coated", "30 min", "PDF p.5 · Film-coated tablets")):
            with self.subTest(key=key):
                v = branch(GENERAL_ID, "disintegration", key)
                rows = settings.parameter_rows(v)
                time = next(r for r in rows if r["label"] == "시험 시간")
                self.assertEqual((time["value"], time["source_url"], time["version"], time["location"]),
                                 (minutes, TABLETS_URL, EDITION13, location))
                apparatus = next(r for r in rows if r["label"] == "장치 왕복")
                self.assertEqual(apparatus["source_url"], DISINTEGRATION_URL)

    def test_open_disintegration_preserves_supporting_sources_in_cards_and_origins(self):
        rid, test = GENERAL_ID, "disintegration"
        v = branch(rid, test, "uncoated")
        state = {}
        with patch.object(settings, "st", SimpleNamespace(session_state=state)), patch("method_reference_ui._prepare_lookup_reference", return_value=workspace(rid, test)), patch.object(settings, "refresh_reviews"):
            settings._open_variant(RECORDS[rid], test, v, "en", lambda _: None)
        saved = state[settings.STATE_KEY]
        card = saved["compendial_setup"]["condition_cards"][test][0]
        self.assertEqual(card["source_url"], DISINTEGRATION_URL)
        self.assertEqual(card["supporting_sources"], v["supporting_sources"])
        origins = saved["tests"][test]["input_sources"]
        self.assertEqual({s["source_url"] for s in origins if s["field"] == "specification"}, {DISINTEGRATION_URL, TABLETS_URL})

    def test_reinitialize_selected_disintegration_preserves_supporting_card(self):
        from analytical_compendial_setup import initialize_identified_case
        from analytical_workspace import new_workspace
        profile = reference(GENERAL_ID)
        current = initialize_identified_case(new_workspace(), profile, "en")
        v = branch(GENERAL_ID, "disintegration", "film_coated")
        current["tests"]["disintegration"].update({"documentary_variant": deepcopy(v),
            "documentary_variant_key": f"{GENERAL_ID}:disintegration:film_coated", "source_variant_pending": False})
        saved = initialize_identified_case(current, profile, "en")
        card = saved["compendial_setup"]["condition_cards"]["disintegration"][0]
        self.assertEqual(card["supporting_sources"], v["supporting_sources"])
        self.assertEqual(saved["compendial_setup"]["metrics"]["disintegration"][0]["source_url"], TABLETS_URL)


if __name__ == "__main__":
    unittest.main(verbosity=2)
