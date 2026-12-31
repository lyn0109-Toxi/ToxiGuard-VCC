"""Conditional stability coverage, scope and evidence gate regression checks."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from stability_shelf_life import build_stability_assessment


def fixture(months=12, *, document="synthetic-ctd", storage="room"):
    series = []
    for kind, times, condition in (("long_term", sorted(set([0, 3, 6, 9, 12, months])), "Long-term 25°C/60% RH" if storage == "room" else "Long-term 5°C"),
                                   ("accelerated", [0, 3, 6], "Accelerated 40°C/75% RH" if storage == "room" else "Accelerated 25°C/60% RH")):
        times = [t for t in times if t <= months] if kind == "long_term" else times
        for batch in ("A", "B", "C"):
            key = kind + batch
            points = [{"id": key + str(t), "document_id": document, "entity": "product", "batch": batch,
                       "test": "Assay", "value": 100 - .02 * t, "result": str(100 - .02 * t),
                       "time_months": t, "timepoint": str(t) + " months", "unit": "%", "basis": "label",
                       "criterion": "95–105%", "lower": 95, "upper": 105, "comparison": "within",
                       "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": len(series) + 2, "column": t + 1}}
                      for t in times]
            series.append({"id": key, "document_id": document, "document_name": "Synthetic CTD.pdf", "entity": "product",
                           "section_id": kind, "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle",
                           "formulation": "tablet", "batch": batch, "test": "Assay", "unit": "%", "basis": "label",
                           "study_type": kind, "condition": condition, "points": points})
    return {"stability": {"series": series, "records": [], "conditions": [], "statements": []}, "shelf_life": {"claims": []}, "limited": False}


def complete_review(scope_id, **updates):
    review = {"scope_id": scope_id, "product_type": "synthetic", "storage": "room", "region": "ich",
              "scope_confirmed": True, "packaging_confirmed": True, "all_attributes_confirmed": True,
              "conditions_confirmed": True, "accelerated_no_change": True, "trend_support": "little_change",
              "supporting_data_confirmed": True, "commitment_confirmed": True,
              "reviewer_source": "Synthetic CTD 3.2.P.8, tables 1–2", "reviewer_note": "Synthetic fixture: all attributes and representative packs reviewed."}
    review.update(updates)
    return review


def assess(data, **review_updates):
    base = build_stability_assessment(data)
    selected = base["scopes"][0]
    result = build_stability_assessment(data, complete_review(selected["id"], **review_updates))
    return next(s for s in result["scopes"] if s["id"] == selected["id"])


def add_qualitative_attribute(data, criterion="Conforms", result="Conforms"):
    additional = []
    for original in data["stability"]["series"]:
        series = deepcopy(original)
        series.update(id=series["id"] + "-appearance", test="Appearance", unit="", basis="")
        for point in series["points"]:
            point.update(id=point["id"] + "-appearance", test="Appearance", result=result, value=None,
                         criterion=criterion, lower=None, upper=None, unit="", basis="", comparison="unassessed")
        additional.append(series)
    data["stability"]["series"].extend(additional)
    return data


class StabilityShelfLifeChecks(unittest.TestCase):
    def test_nine_month_long_term_six_month_accelerated_supports_eighteen(self):
        result = assess(fixture(9))["assessment"]
        self.assertEqual(result["status"], "conditional_candidate")
        self.assertEqual(result["scenario_basis_months"], 9)
        self.assertEqual(result["scenario_months"], 18)
        self.assertEqual(result["candidate_basis_months"], 9)
        self.assertEqual(result["candidate_months"], 18)
        self.assertEqual(result["approval_status"], "not_assessed")

    def test_initial_only_and_scheduled_blank_keep_nine_to_eighteen_scenario(self):
        data = fixture(9)
        first = data["stability"]["series"][0]
        planned = deepcopy(first["points"][-1])
        planned.update(id="planned-twelve", time_months=12, timepoint="12 months", result="", value=None)
        first["points"] = [first["points"][0], planned]
        scope = assess(data)
        result = scope["assessment"]
        self.assertEqual(scope["observed_months"], 9)
        self.assertEqual(scope["common_months"], 0)
        self.assertEqual(result["status"], "scenario_only")
        self.assertEqual(result["scenario_basis_months"], 9)
        self.assertEqual(result["scenario_months"], 18)
        self.assertIsNone(result["candidate_months"])
        self.assertIsNone(result["candidate_basis_months"])
        self.assertIn("long_term_schedule_review", [issue["code"] for issue in scope["issues"]])

    def test_common_six_candidate_twelve_does_not_absorb_nine_eighteen_scenario(self):
        data = fixture(9)
        data["stability"]["series"][0]["points"] = data["stability"]["series"][0]["points"][:3]
        result = assess(data)["assessment"]
        self.assertEqual(result["status"], "conditional_candidate")
        self.assertEqual(result["scenario_basis_months"], 9)
        self.assertEqual(result["scenario_months"], 18)
        self.assertEqual(result["candidate_basis_months"], 6)
        self.assertEqual(result["candidate_months"], 12)

    def test_missing_criteria_and_units_hold_candidate_without_hiding_scenario(self):
        data = fixture(9)
        for series in data["stability"]["series"]:
            series["unit"] = ""
            for point in series["points"]:
                point.update(unit="", criterion="", lower=None, upper=None, comparison="unassessed")
        result = assess(data)["assessment"]
        self.assertEqual(result["status"], "scenario_only")
        self.assertEqual(result["scenario_months"], 18)
        self.assertIsNone(result["candidate_months"])

    def test_nine_month_scenario_never_assumes_product_or_storage(self):
        for updates in ({"product_type": "unknown"}, {"storage": "unknown"}):
            result = assess(fixture(9), **updates)["assessment"]
            self.assertIsNone(result["scenario_months"])
            self.assertIsNone(result["candidate_months"])

    def test_qualitative_source_criterion_can_pass_without_numeric_unit(self):
        for criterion, result in (("Conforms", "Conforms"), ("적합", "적합"),
                                  ("White to off-white powder", "Conforms"),
                                  ("White powder", "White powder")):
            data = add_qualitative_attribute(fixture(9), criterion, result)
            calculated = assess(data)["assessment"]
            self.assertEqual(calculated["status"], "conditional_candidate", calculated["reason_codes"])
            self.assertEqual(calculated["candidate_months"], 18)

    def test_qualitative_response_does_not_replace_missing_or_numeric_criterion(self):
        for criterion, result in (("", "Conforms"), ("NMT 2%", "Conforms"),
                                  ("100", "100"), ("The product was stable", "The product was stable")):
            data = add_qualitative_attribute(fixture(9), criterion, result)
            calculated = assess(data)["assessment"]
            self.assertIsNone(calculated["candidate_months"])
            self.assertEqual(calculated["scenario_months"], 18)

    def test_qualitative_failure_suppresses_nine_month_hypothesis(self):
        for raw in ("Failed", "부적합", "does not conform"):
            data = add_qualitative_attribute(fixture(9))
            data["stability"]["series"][-1]["points"][-1]["result"] = raw
            calculated = assess(data)["assessment"]
            self.assertEqual(calculated["status"], "held")
            self.assertIsNone(calculated["scenario_months"])
            self.assertIsNone(calculated["scenario_basis_months"])

    def test_ocr_and_oos_still_suppress_a_partial_coverage_scenario(self):
        for changes in ({"source_ref": {"page": 3, "ocr": True}},
                        {"value": 94, "result": "94%", "comparison": "outside"}):
            data = fixture(9)
            data["stability"]["series"][0]["points"] = [data["stability"]["series"][0]["points"][0]]
            data["stability"]["series"][0]["points"][0].update(changes)
            calculated = assess(data)["assessment"]
            self.assertEqual(calculated["status"], "held")
            self.assertIsNone(calculated["scenario_months"])
            self.assertIsNone(calculated["candidate_months"])

    def test_nine_month_mfds_new_drug_is_scenario_only_pending_submission_data(self):
        data = fixture(9)
        data["stability"]["records"] = [{"document_id": "synthetic-ctd", "entity": "product", "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle", "formulation": "tablet", "study_type": "stress", "statement": "Oxidation stress showed 8% degradation.", "source_ref": {"page": 8}}]
        calculated = assess(data, region="mfds_new_drug")["assessment"]
        self.assertEqual(calculated["scenario_months"], 18)
        self.assertIsNone(calculated["candidate_months"])
        self.assertIn("mfds_long_term", calculated["reason_codes"])

    def test_refrigerated_nine_month_hypothesis_uses_restricted_envelope(self):
        calculated = assess(fixture(9, storage="refrigerated"), storage="refrigerated")["assessment"]
        self.assertEqual(calculated["scenario_months"], 13.5)
        self.assertEqual(calculated["candidate_months"], 13.5)

    def test_empty_data_has_no_example_or_approved_value(self):
        result = build_stability_assessment({})
        self.assertEqual(result["scopes"], [])
        self.assertEqual(result["regulatory_decision"], "not_performed")

    def test_invalid_root_is_rejected(self):
        for value in (None, [], "CTD"):
            with self.assertRaises(ValueError):
                build_stability_assessment(value)

    def test_no_assumed_product_or_storage_or_two_times_candidate(self):
        scope = build_stability_assessment(fixture())["scopes"][0]
        self.assertEqual(scope["assessment"]["status"], "insufficient")
        self.assertIsNone(scope["assessment"]["scenario_months"])
        self.assertIsNone(scope["assessment"]["candidate_months"])
        self.assertEqual(scope["observed_months"], 12)

    def test_room_temperature_formula_uses_both_limits(self):
        for months, expected in ((12, 24), (18, 30), (24, 36)):
            scope = assess(fixture(months))
            self.assertEqual(scope["assessment"]["status"], "conditional_candidate", scope["assessment"]["reason_codes"])
            self.assertEqual(scope["assessment"]["candidate_months"], expected)
            self.assertEqual(scope["assessment"]["approval_status"], "not_assessed")

    def test_scenario_visible_without_source_review_but_not_candidate(self):
        scope = assess(fixture(), reviewer_note="")
        self.assertEqual(scope["assessment"]["status"], "scenario_only")
        self.assertEqual(scope["assessment"]["scenario_months"], 24)
        self.assertIsNone(scope["assessment"]["candidate_months"])

    def test_missing_review_source_and_rationale_both_hold_candidate(self):
        for key in ("reviewer_source", "reviewer_note"):
            self.assertIsNone(assess(fixture(), **{key: ""})["assessment"]["candidate_months"])

    def test_other_scope_review_cannot_leak(self):
        result = build_stability_assessment(fixture(), complete_review("unrelated"))["scopes"][0]
        self.assertEqual(result["review"]["product_type"], "unknown")

    def test_string_yes_is_not_boolean_confirmation(self):
        self.assertIsNone(assess(fixture(), scope_confirmed="yes")["assessment"]["candidate_months"])

    def test_refrigerated_uses_restricted_cap(self):
        scope = assess(fixture(12, storage="refrigerated"), storage="refrigerated")
        self.assertEqual(scope["assessment"]["candidate_months"], 18)
        self.assertIn("1.5", scope["assessment"]["formula"])

    def test_no_general_cap_for_biological_or_frozen_or_mfds_other(self):
        for review in ({"product_type": "biological"}, {"storage": "frozen"}, {"region": "mfds_other"}):
            scope = assess(fixture(), **review)
            self.assertEqual(scope["assessment"]["status"], "not_applicable")
            self.assertIsNone(scope["assessment"]["scenario_months"])

    def test_reviewer_cannot_override_known_frozen_source(self):
        data = fixture()
        for series in data["stability"]["series"][:3]:
            series["condition"] = "Long-term −20°C"
        scope = assess(data)
        self.assertEqual(scope["assessment"]["status"], "held")
        self.assertIn("source_storage", scope["assessment"]["reason_codes"])

    def test_reviewer_cannot_override_wrong_accelerated_temperature_or_humidity(self):
        for condition in ("Accelerated 25°C/60% RH", "Accelerated 40°C/95% RH"):
            data = fixture()
            data["stability"]["series"][3]["condition"] = condition
            self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_unanalysed_change_uses_reduced_envelope(self):
        scope = assess(fixture(18), trend_support="unanalysed_change")
        self.assertEqual(scope["assessment"]["candidate_months"], 24)

    def test_q1e_refrigerated_variable_without_analysis(self):
        # FDA Q1E 2.5.1.1, distinct from both room temperature and low variation.
        for months in (9, 12, 18):
            result = assess(fixture(months, storage="refrigerated"), storage="refrigerated",
                            trend_support="unanalysed_change")["assessment"]
            self.assertEqual(result["scenario_months"], months + 3)
            self.assertEqual(result["candidate_months"], months + 3)
            self.assertIn("+ 3", result["formula"])
        held = assess(fixture(12, storage="refrigerated"), storage="refrigerated",
                      trend_support="unanalysed_change", supporting_data_confirmed=False)
        self.assertIsNone(held["assessment"]["candidate_months"])

    def test_statistical_support_requires_explicit_support_review(self):
        scope = assess(fixture(), trend_support="statistical_support", supporting_data_confirmed=False)
        self.assertIsNone(scope["assessment"]["candidate_months"])

    def test_common_horizon_is_minimum_not_latest_observation(self):
        data = fixture()
        data["stability"]["series"][0]["points"].pop()
        scope = assess(data)
        self.assertEqual(scope["observed_months"], 12)
        self.assertEqual(scope["common_months"], 9)
        self.assertEqual(scope["assessment"]["candidate_months"], 18)

    def test_missing_result_is_not_zero_and_planned_endpoint_is_not_observed(self):
        for updates in ({"result": "", "value": None}, {"result": "Not tested", "value": None}, {"result": "will be 99.7", "value": 99.7}):
            data = fixture()
            data["stability"]["series"][0]["points"][-1].update(updates)
            self.assertEqual(assess(data)["common_months"], 9)

    def test_outside_observation_holds_even_when_every_checkbox_is_checked(self):
        data = fixture()
        data["stability"]["series"][0]["points"][-1].update(value=94, result="94", comparison="outside")
        scope = assess(data)
        self.assertEqual(scope["assessment"]["status"], "held")
        self.assertIsNone(scope["assessment"]["candidate_months"])

    def test_hidden_numeric_outside_is_detected_even_if_comparison_claims_within(self):
        data = fixture()
        data["stability"]["series"][0]["points"][-1].update(value=94, result="94", comparison="within")
        self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_qualitative_fail_is_not_promoted(self):
        for result in ("Failed", "부적합", "does not meet criteria"):
            data = fixture()
            data["stability"]["series"][0]["points"][-1].update(result=result, value=None, comparison="unassessed")
            self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_accelerated_five_percent_assay_change_holds_within_release_limits(self):
        data = fixture()
        for s in data["stability"]["series"]:
            for p in s["points"]:
                p.update(criterion="90–110%", lower=90, upper=110)
        data["stability"]["series"][3]["points"][-1].update(value=95, result="95", comparison="within")
        scope = assess(data)
        self.assertEqual(scope["assessment"]["status"], "held")
        self.assertIn("intermediate_review", [i["code"] for i in scope["issues"]])

    def test_missing_criteria_or_unassessed_text_does_not_pass(self):
        for updates in ({"criterion": "", "lower": None, "upper": None},
                        {"criterion": "NMT 2%", "lower": None, "upper": None, "comparison": "unassessed", "value": 3}):
            data = fixture()
            data["stability"]["series"][0]["points"][-1].update(updates)
            self.assertIsNone(assess(data)["assessment"]["candidate_months"])

    def test_ocr_in_deep_header_or_series_holds(self):
        data = fixture()
        data["stability"]["series"][0]["points"][0]["header_source_ref"] = {"nested": [{"ocr": True}]}
        self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_units_and_basis_do_not_mix(self):
        for updates in ({"unit": "mg"}, {"basis": "dried"}):
            data = fixture()
            data["stability"]["series"][0]["points"][-1].update(updates)
            self.assertIsNone(assess(data)["assessment"]["candidate_months"])

    def test_source_provenance_is_required(self):
        data = fixture()
        data["stability"]["series"][0]["points"][0]["source_ref"] = {}
        self.assertIsNone(assess(data)["assessment"]["candidate_months"])

    def test_two_batches_or_disjoint_batch_tests_are_insufficient(self):
        for mutate in (lambda d: d["stability"]["series"].__setitem__(slice(None), [s for s in d["stability"]["series"] if s["batch"] != "C"]),
                       lambda d: d["stability"]["series"][0].update(test="Impurity")):
            data = fixture(); mutate(data)
            self.assertIsNone(assess(data)["assessment"]["candidate_months"])

    def test_different_accelerated_batches_are_not_matched_by_count(self):
        data = fixture()
        data["stability"]["series"][3]["batch"] = "Other"
        self.assertIn("paired_batches", assess(data)["assessment"]["reason_codes"])

    def test_duplicate_time_points_require_resolution(self):
        data = fixture()
        p = deepcopy(data["stability"]["series"][0]["points"][-1]); p["id"] += "duplicate"
        data["stability"]["series"][0]["points"].append(p)
        self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_limited_extraction_cannot_be_checkbox_overridden(self):
        data = fixture(); data["limited"] = True
        self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_roles_require_review_when_only_temperature_is_known(self):
        data = fixture()
        for s in data["stability"]["series"]:
            s["study_type"] = "unassigned"; s["condition"] = s["condition"].split(" ", 1)[1]
        base = build_stability_assessment(data)["scopes"][0]
        self.assertEqual(len(base["studies"]["unassigned"]["series_ids"]), 6)
        self.assertIsNone(base["observed_months"])
        self.assertEqual(base["max_observed_months"], 12)
        self.assertEqual(base["study_suggestions"][0]["suggested_study_type"], "long_term")
        mappings = {s["id"]: "long_term" if s["id"].startswith("long") else "accelerated" for s in data["stability"]["series"]}
        self.assertEqual(assess(data, study_mappings=mappings)["assessment"]["candidate_months"], 24)

    def test_same_section_explicit_role_link_preserves_condition_source(self):
        data = fixture()
        for s in data["stability"]["series"]:
            s["study_type"] = "unassigned"; s["condition"] = "Assay result table"
        data["stability"]["conditions"] = [{"id": kind, "document_id": "synthetic-ctd", "entity": "product", "section_id": kind,
            "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle", "formulation": "tablet",
            "study_type": kind, "statement": text, "source_ref": {"page": 2}} for kind, text in
            (("long_term", "Long-term 25°C/60% RH"), ("accelerated", "Accelerated 40°C/75% RH"))]
        scope = assess(data)
        self.assertEqual(scope["assessment"]["candidate_months"], 24)
        self.assertEqual(scope["studies"]["long_term"]["series"][0]["type_source_refs"][0]["source_ref"], {"page": 2})

    def test_other_section_role_cannot_be_borrowed(self):
        data = fixture()
        data["stability"]["series"][0].update(study_type="unassigned", condition="Assay")
        data["stability"]["conditions"] = [{"document_id": "synthetic-ctd", "entity": "product", "section_id": "unrelated", "statement": "Long-term 25°C/60% RH"}]
        self.assertIn("study_roles", assess(data)["assessment"]["reason_codes"])

    def test_explicit_source_role_cannot_be_silently_remapped(self):
        scope = assess(fixture(), study_mappings={"long_termA": "accelerated"})
        self.assertEqual(scope["assessment"]["status"], "held")

    def test_mfds_new_drug_requires_long_twelve_and_real_stress_results(self):
        data = fixture()
        scope = assess(data, region="mfds_new_drug")
        self.assertIn("mfds_stress", scope["assessment"]["reason_codes"])
        common = {"document_id": "synthetic-ctd", "entity": "product", "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle", "formulation": "tablet", "study_type": "stress", "source_ref": {"page": 8}}
        data["stability"]["records"] = [{**common, "id": "stress-heading", "statement": "Stress testing results and degradation pathways"}]
        self.assertIn("mfds_stress", assess(data, region="mfds_new_drug")["assessment"]["reason_codes"])
        data["stability"]["records"] = [{**common, "id": "stress-result", "statement": "Oxidation stress showed 8.2% degradation."}]
        self.assertEqual(assess(data, region="mfds_new_drug")["assessment"]["candidate_months"], 24)
        data["stability"]["series"][0]["points"].pop()
        self.assertIn("mfds_long_term", assess(data, region="mfds_new_drug")["assessment"]["reason_codes"])

    def test_mfds_new_drug_initial_proposal_stays_within_twenty_four(self):
        data = fixture(24)
        data["stability"]["records"] = [{"document_id": "synthetic-ctd", "entity": "product", "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle", "formulation": "tablet", "study_type": "stress", "statement": "Oxidation stress showed 8% degradation.", "source_ref": {"page": 8}}]
        self.assertEqual(assess(data, region="mfds_new_drug")["assessment"]["candidate_months"], 24)

    def test_cross_document_data_never_auto_merge(self):
        data = fixture()
        other = fixture(document="another-ctd")
        data["stability"]["series"] += other["stability"]["series"]
        self.assertEqual(len(build_stability_assessment(data)["scopes"]), 2)

    def test_explicit_link_merges_selected_scope_only_and_keeps_provenance(self):
        data = fixture()
        accelerated = deepcopy(data["stability"]["series"][3:])
        data["stability"]["series"] = data["stability"]["series"][:3]
        for s in accelerated:
            s["document_id"] = "acc-document"
            for p in s["points"]: p["document_id"] = "acc-document"
        data["stability"]["series"] += accelerated
        base = build_stability_assessment(data)
        main, other = base["scopes"]
        linked = assess(data, linked_scope_ids=[other["id"]])
        self.assertEqual(linked["assessment"]["candidate_months"], 24)
        self.assertEqual(linked["document_ids"], ["synthetic-ctd", "acc-document"])
        self.assertEqual(other["studies"]["long_term"]["series_ids"], [])
        self.assertTrue(any(p["document_id"] == "acc-document" for p in linked["sources"]))

    def test_linked_different_entity_or_pack_is_blocked(self):
        for change in ({"entity": "substance"}, {"packaging": "Glass ampoule"}):
            data = fixture(); additional = fixture(document="other")
            for s in additional["stability"]["series"]: s.update(change)
            data["stability"]["series"] += additional["stability"]["series"]
            other = build_stability_assessment(data)["scopes"][1]
            scope = assess(data, linked_scope_ids=[other["id"]])
            self.assertEqual(scope["assessment"]["status"], "held")
            self.assertTrue(scope["link_conflicts"])

    def test_source_approved_claim_is_never_verified_approval(self):
        data = fixture()
        data["shelf_life"]["claims"] = [{"document_id": "synthetic-ctd", "entity": "product", "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle", "formulation": "tablet", "months": 36, "claim_status": "approved_as_stated"}]
        scope = assess(data)
        self.assertEqual(scope["claims"][0]["months"], 36)
        self.assertEqual(scope["assessment"]["candidate_months"], 24)
        self.assertEqual(scope["assessment"]["approval_status"], "not_assessed")

    def test_model_is_immutable_json_safe_and_signature_tracks_values(self):
        data = fixture(); before = deepcopy(data)
        result = build_stability_assessment(data)
        json.dumps(result, allow_nan=False)
        self.assertEqual(data, before)
        data["stability"]["series"][0]["points"][0]["value"] += .01
        self.assertNotEqual(result["signature"], build_stability_assessment(data)["signature"])
        data["stability_assessment"] = result
        self.assertEqual(build_stability_assessment(data)["signature"], build_stability_assessment({k: v for k, v in data.items() if k != "stability_assessment"})["signature"])

    def test_nonfinite_values_are_not_observation_or_candidate(self):
        data = fixture()
        p = data["stability"]["series"][0]["points"][-1]
        p.update(value=float("nan"), result="", comparison="unassessed")
        result = assess(data)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["common_months"], 9)

    def test_hard_block_has_no_dashed_extrapolated_end_point(self):
        data = fixture()
        data["stability"]["series"][0]["points"][-1].update(value=90, result="90", comparison="outside")
        result = assess(data)["assessment"]
        self.assertEqual(result["status"], "held")
        self.assertIsNone(result["scenario_months"])

    def test_negative_accelerated_narrative_cannot_be_checkbox_overridden(self):
        data = fixture()
        data["stability"]["records"] = [{"document_id": "synthetic-ctd", "entity": "product", "product_name": "Synthetic product", "strength": "10 mg", "packaging": "HDPE bottle", "formulation": "tablet", "study_type": "accelerated", "statement": "Significant change was observed at 6 months.", "source_ref": {"page": 8}}]
        self.assertEqual(assess(data)["assessment"]["status"], "held")

    def test_point_resource_cap_blocks_incomplete_projection(self):
        data = fixture()
        data["stability"]["series"][0]["points"] = [deepcopy(data["stability"]["series"][0]["points"][0]) for _ in range(4001)]
        result = assess(data)
        self.assertTrue(result["extraction_limited"])
        self.assertEqual(result["assessment"]["status"], "held")

    def test_mappings_apply_to_explicitly_linked_unknown_role_document(self):
        data = fixture()
        other = deepcopy(data["stability"]["series"][3:])
        data["stability"]["series"] = data["stability"]["series"][:3]
        for s in other:
            s.update(document_id="acc-document", study_type="unassigned", condition="40°C/75% RH")
            for p in s["points"]: p["document_id"] = "acc-document"
        data["stability"]["series"] += other
        other_scope = build_stability_assessment(data)["scopes"][1]
        result = assess(data, linked_scope_ids=[other_scope["id"]], study_mappings={s["id"]: "accelerated" for s in other})
        self.assertEqual(result["assessment"]["candidate_months"], 24)

    def test_nonfinite_raw_tokens_do_not_extend_observed_coverage(self):
        for raw in ("NaN", "Infinity", "-inf"):
            data = fixture()
            data["stability"]["series"][0]["points"][-1].update(value=float("nan"), result=raw, comparison="within")
            self.assertEqual(assess(data)["common_months"], 9)

    def test_stale_within_flag_cannot_validate_nonfinite_numeric_value(self):
        data = fixture()
        data["stability"]["series"][0]["points"][-1].update(value=float("inf"), result="100%", comparison="within")
        self.assertIsNone(assess(data)["assessment"]["candidate_months"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
