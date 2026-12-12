"""Synthetic outcome regressions: source identity, missing data and conclusion scope."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_metrics import extract_ctd_metrics
from ctd_outcomes import build_ctd_outcomes, outcomes_memo
from ctd_review import build_ctd_review


def section(text, *, code="3.2.P.8.1", title="Stability", document_id="synthetic", **kwargs):
    return {"id": document_id + "-" + code, "document_id": document_id, "document_name": "generated.txt", "code": code,
            "title": title, "text": text, "kind": "content", "evidence_status": "body_located",
            "location": "Page 3", "source_ref": {"format": "pdf", "page": 3}, **kwargs}


def report(*sections):
    return {"documents": [], "sections": list(sections), "identity": {}, "composition": []}


def metric(value, time, *, batch="LOT-X", condition="Long-term stability at 25°C / 60% RH", test="Assay", unit="%", document_id="synthetic", **kwargs):
    return {"id": "m-" + str(time) + "-" + str(value) + "-" + str(kwargs), "document_id": document_id,
            "document_name": "generated.txt", "section_id": document_id + "-3.2.P.8.1", "section_code": "3.2.P.8.1",
            "test": test, "batch": batch, "unit": unit, "basis": "unspecified", "timepoint": time,
            "record_kind": "timepoint_observation", "result": value, "value": float(value) if value not in ("", "-", "ND") else None,
            "comparison": "unassessed", "criterion": "", "location": "Page 3, table 1, row 2",
            "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": 2},
            "context_evidence": {"text": condition, "location": "Page 3", "source_ref": {"format": "pdf", "page": 3}}, **kwargs}


class CTDOutcomeChecks(unittest.TestCase):
    def test_empty_report_has_no_invented_results_or_period(self):
        result = build_ctd_outcomes(report())
        self.assertEqual(result["quality"]["summary"]["total"], 0)
        self.assertIsNone(result["stability"]["observed_months"])
        self.assertEqual(result["shelf_life"]["claims"], [])
        self.assertEqual(len(result["gaps"]), 4)

    def test_real_source_quality_numeric_states_and_scope_remain_separate(self):
        source = section("Test|Specification|Result\nAssay (label claim, %)|95-105|99.0\nWater (as is, %)|≤1|2.0", code="3.2.P.5.1", title="Specification")
        result = build_ctd_outcomes(report(source))
        rows = result["quality"]["records"]
        self.assertEqual([r["comparison"] for r in rows], ["within", "outside"])
        self.assertTrue(all(r["entity"] == "product" for r in rows))
        self.assertEqual(result["quality"]["summary"]["outside"], 1)
        self.assertEqual(rows[0]["source_ref"]["page"], 3)

    def test_criterion_only_stays_distinct_from_failure(self):
        source = section("Test|Specification|Method\nAssay|95-105%|HPLC", code="3.2.S.4.1")
        result = build_ctd_outcomes(report(source))["quality"]
        self.assertEqual(result["summary"]["criterion_only"], 1)
        self.assertEqual(result["summary"]["outside"], 0)
        self.assertEqual(result["records"][0]["entity"], "substance")

    def test_ocr_never_promotes_quality_conformity(self):
        source = section("Test|Specification|Result\nAssay (label claim, %)|95-105|99.0", code="3.2.P.5.1",
                         source_ref={"format": "pdf", "page": 3, "ocr": True, "verification": "ocr_unverified"})
        rows = build_ctd_outcomes(report(source))["quality"]["records"]
        self.assertEqual(rows[0]["comparison"], "unassessed")
        self.assertEqual(rows[0]["verification_status"], "ocr_unverified")

    def test_stability_planned_blanks_are_not_observed_duration_or_zeroes(self):
        source = section("Stability results")
        metrics = [metric("99.0", "Initial"), metric("98.0", "12 months"), metric("", "24 months", unit="")]
        result = build_ctd_outcomes(report(source), metrics=metrics)
        self.assertEqual(result["stability"]["observed_months"], 12)
        self.assertEqual(len(result["stability"]["series"]), 1)
        points = result["stability"]["series"][0]["points"]
        self.assertEqual(points[-1]["result"], "")
        self.assertIsNone(points[-1]["value"])
        self.assertEqual(points[-1]["unit"], "")
        self.assertEqual(result["quality"]["summary"]["total"], 0)

    def test_zero_is_observed_and_dash_is_not(self):
        result = build_ctd_outcomes(report(section("Data")), metrics=[metric("0", "6M"), metric("-", "12M", unit="")])
        self.assertEqual(result["stability"]["observed_months"], 6)
        self.assertEqual(result["stability"]["observations"][0]["value"], 0)

    def test_baseline_with_printed_date_is_not_dropped(self):
        result = build_ctd_outcomes(report(section("Data")), metrics=[metric("99", "Initial (2024.01.01)")])
        self.assertEqual(result["stability"]["observations"][0]["time_months"], 0)

    def test_long_term_and_accelerated_series_are_separate(self):
        values = [metric("99", "12M"), metric("95", "6M", condition="Accelerated stability at 40°C / 75% RH")]
        result = build_ctd_outcomes(report(section("Data")), metrics=values)["stability"]
        self.assertEqual(len(result["series"]), 2)
        self.assertEqual({s["study_type"] for s in result["series"]}, {"long_term", "accelerated"})
        self.assertEqual(sorted(s["observed_months"] for s in result["series"]), [6, 12])

    def test_batches_documents_entities_and_units_do_not_mix(self):
        values = [metric("99", "12M"), metric("98", "12M", batch="LOT-Y"),
                  metric("97", "12M", document_id="other"), metric("2", "12M", unit="mg")]
        result = build_ctd_outcomes(report(section("Data"), section("Data", document_id="other")), metrics=values)
        self.assertEqual(len(result["stability"]["series"]), 4)

    def test_ocr_stability_duration_is_still_an_unverified_source_candidate(self):
        original = metric("98", "12M", source_ref={"format": "pdf", "page": 3, "table": 1, "row": 2, "ocr": True})
        result = build_ctd_outcomes(report(section("Data")), metrics=[original])["stability"]
        self.assertTrue(result["series"][0]["verification_required"])
        self.assertEqual(result["observations"][0]["comparison"], "unassessed")
        self.assertEqual(result["observed_months"], 12)

    def test_observation_duration_never_becomes_a_shelf_claim(self):
        result = build_ctd_outcomes(report(section("The product was stable for 12 months.")), metrics=[metric("98", "12M")])
        self.assertEqual(result["shelf_life"]["claims"], [])
        self.assertEqual(result["stability"]["statements"][0]["reported_conclusion"], "positive")

    def test_proposed_period_is_separate_from_maximum_observed_time(self):
        result = build_ctd_outcomes(report(section("Proposed shelf life: 24 months.")), metrics=[metric("98", "12M")])
        self.assertEqual(result["shelf_life"]["claims"][0]["months"], 24)
        self.assertEqual(result["shelf_life"]["claims"][0]["claim_status"], "proposed")
        self.assertEqual(result["shelf_life"]["observed_months"], 12)

    def test_korean_manufacture_relative_duration_and_reversed_english_are_explicit(self):
        for text, months in (("사용기간: 제조일로부터 24개월", 24), ("유효기간은 제조일로부터 36개월", 36),
                             ("A 24-month shelf life is proposed.", 24), ("Shelf life: 2 years.", 24)):
            claims = build_ctd_outcomes(report(section(text)))["shelf_life"]["claims"]
            self.assertEqual([r["months"] for r in claims], [months], text)

    def test_api_retest_is_not_finished_product_shelf_life(self):
        source = section("API retest period: 24 months.")
        claim = build_ctd_outcomes(report(source))["shelf_life"]["claims"][0]
        self.assertEqual(claim["claim_kind"], "retest_period")
        self.assertEqual(claim["entity"], "substance")

    def test_standard_and_printing_expiry_dates_are_not_product_claims(self):
        for text in ("Reference standard expiry date: 2027-01-01.", "Packaging print expiry date: 2027-01-01.", "시약 유효기한:2027-01-01"):
            self.assertEqual(build_ctd_outcomes(report(section(text)))["shelf_life"]["claims"], [])

    def test_explicit_batch_expiry_is_a_date_not_an_invented_period(self):
        claim = build_ctd_outcomes(report(section("Expiry date: 2027-01-01.")))["shelf_life"]["claims"][0]
        self.assertEqual(claim["claim_kind"], "expiry_date")
        self.assertIsNone(claim["months"])

    def test_approved_and_proposed_qualifiers_do_not_cross_clauses(self):
        claims = build_ctd_outcomes(report(section("Approved shelf life: 24 months; proposed shelf life: 36 months.")))["shelf_life"]["claims"]
        self.assertEqual([r["claim_status"] for r in claims], ["approved_as_stated", "proposed"])

    def test_shelf_criteria_headers_and_not_established_are_not_claims(self):
        for text in ("Specifications at release / at shelf life", "Shelf life has not been established.", "The expiry date must be legible."):
            self.assertEqual(build_ctd_outcomes(report(section(text)))["shelf_life"]["claims"], [])

    def test_different_periods_do_not_silently_select_the_longer_claim(self):
        result = build_ctd_outcomes(report(section("Shelf life: 24 months. Shelf life: 36 months.")))
        self.assertEqual(len(result["shelf_life"]["claims"]), 2)
        self.assertEqual(len(result["shelf_life"]["conflicts"]), 1)

    def test_actual_both_be_endpoints_in_one_paragraph_keep_both_sources(self):
        source = section("Bioequivalence study. The 90% confidence interval for Cmax was 92.0-108.0%. The 90% confidence interval for AUC was 94.0-106.0%.", code="5.3.1.2", title="Bioequivalence")
        rows = build_ctd_outcomes(report(source))["equivalence"]["bioequivalence"]
        self.assertEqual([(r["endpoint"], r["ci_lower"], r["ci_upper"], r["unit"]) for r in rows], [("Cmax", 92, 108, "%"), ("AUC", 94, 106, "%")])
        self.assertTrue(all(r["assessment"] == "unassessed" for r in rows))
        self.assertNotEqual(rows[0]["source_ref"], rows[1]["source_ref"])

    def test_be_ratio_units_are_not_turned_into_percent(self):
        source = section("Bioequivalence: Cmax 90% CI was 0.92-1.08.", code="5.3.1.2", title="Bioequivalence")
        row = build_ctd_outcomes(report(source))["equivalence"]["bioequivalence"][0]
        self.assertEqual((row["ci_lower"], row["ci_upper"], row["unit"]), (0.92, 1.08, ""))

    def test_be_guidance_and_planned_intervals_are_not_observed_records(self):
        for text in ("For bioequivalence, Cmax 90% CI should lie within 80.00–125.00%.",
                     "Bioequivalence study planned: Cmax 90% CI 95%–105%.",
                     "Bioequivalence acceptance criteria: Cmax 90% CI 80.00–125.00%."):
            self.assertEqual(build_ctd_outcomes(report(section(text, code="5.3.1.2", title="Bioequivalence")))["equivalence"]["bioequivalence"], [], text)

    def test_be_table_retains_header_provenance(self):
        source = section("Parameter\t90% CI (%)\nCmax\t92.0-108.0\nAUC\t94.0-106.0", code="5.3.1.2", title="Bioequivalence")
        rows = build_ctd_outcomes(report(source))["equivalence"]["bioequivalence"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r.get("header_source_ref", {}).get("page") == 3 for r in rows))
        self.assertTrue(all(r["unit"] == "%" for r in rows))

    def test_positive_and_negative_reported_be_conclusions_are_only_statements(self):
        for text, outcome in (("Bioequivalence was demonstrated.", "positive"), ("Bioequivalence was not demonstrated.", "negative")):
            equivalence = build_ctd_outcomes(report(section(text, code="5.3.1.2", title="Bioequivalence")))["equivalence"]
            self.assertEqual(equivalence["statements"][0]["reported_conclusion"], outcome)
            self.assertEqual(equivalence["bioequivalence"], [])

    def test_reported_f2_is_not_be_or_automatic_similarity_approval(self):
        source = section("Dissolution factor 2 was 67.", code="3.2.P.2", title="Comparative dissolution")
        equivalence = build_ctd_outcomes(report(source))["equivalence"]
        self.assertEqual(equivalence["similarity_factors"][0]["value"], 67)
        self.assertEqual(equivalence["similarity_factors"][0]["comparison"], "unassessed")
        self.assertEqual(equivalence["bioequivalence"], [])

    def test_toc_truncation_and_reference_only_do_not_create_results(self):
        for extra in ({"kind": "toc"}, {"evidence_status": "cross_reference_only"},
                      {"source_units": [{"text": "Shelf life:24 months", "truncated": True}]}):
            self.assertEqual(build_ctd_outcomes(report(section("Shelf life:24 months", **extra)))["shelf_life"]["claims"], [])

    def test_source_metadata_and_inputs_are_preserved_without_mutation(self):
        source = section("Proposed shelf life:24 months.")
        source["source_ref"].update(ocr=True, verification="ocr_unverified", bbox=[1, 2, 3, 4])
        original = report(source)
        saved = deepcopy(original)
        result = build_ctd_outcomes(original)
        claim = result["shelf_life"]["claims"][0]
        self.assertEqual(claim["source_ref"]["bbox"], [1, 2, 3, 4])
        self.assertTrue(claim["verification_required"])
        claim["source_ref"]["bbox"][0] = 999
        self.assertEqual(original, saved)

    def test_document_limits_are_not_regulatory_missing_data(self):
        original = report()
        original["limited"] = True
        result = build_ctd_outcomes(original)
        self.assertTrue(result["limited"])
        self.assertIn("자료 부재", result["limitations"][-1])

    def test_physical_quality_cell_aliases_and_newlines_do_not_double_count(self):
        original = {"id": "quality-native", "document_id": "synthetic", "entity": "product", "test": "Identity",
                    "criterion": "Conforms", "result": "Meets the requirements", "batch": "LOT-X", "comparison": "unassessed",
                    "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": 8, "result_cell": 3}}
        leaf = {**original, "id": "pdf-leaf", "result": "Meets\nthe requirements",
                "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": 8, "cell": 3, "column": 3, "subrow": "Identity"}}
        result = build_ctd_outcomes(report(), metrics=[], intelligence={"quality": {"controls": [original]}},
                                    document_data={"structured_data": {"dissolution": {"quality_controls": [leaf]}}})
        self.assertEqual(result["quality"]["summary"]["total"], 1)

    def test_source_row_budget_and_dissolution_projection_budget_are_visible(self):
        rows = [{"text": "Source line " + str(index), "source_ref": {"format": "pdf", "page": 3}} for index in range(2001)]
        self.assertTrue(build_ctd_outcomes(report(section("Source", source_units=rows)))["limited"])
        points = [{"id": str(index), "raw": "", "numeric_value": None} for index in range(4001)]
        result = build_ctd_outcomes(report(), document_data={"structured_data": {"dissolution": {"dissolution_points": points}}})
        self.assertTrue(result["limited"])
        self.assertEqual(len(result["equivalence"]["dissolution_points"]), 4000)

    def test_stability_document_conclusion_is_linked_without_approving_expiry(self):
        data = section("Data")
        conclusion = section("The product was stable for 12 months. All results comply with specifications.", code="", title="12 - CONCLUSION", id="conclusion")
        result = build_ctd_outcomes(report(data, conclusion), metrics=[metric("98", "12M")])
        self.assertTrue(result["stability"]["statements"])
        self.assertEqual(result["shelf_life"]["claims"], [])
        other = {**conclusion, "document_id": "unrelated"}
        result = build_ctd_outcomes(report(data, other), metrics=[metric("98", "12M")])
        self.assertEqual(result["stability"]["statements"], [])

    def test_memo_reports_observation_and_claim_separately(self):
        result = build_ctd_outcomes(report(section("Proposed shelf life:24 months")), metrics=[metric("98", "12M")])
        memo = outcomes_memo(result)
        self.assertIn("12 개월", memo)
        self.assertIn("shelf life:24 months", memo)
        self.assertIn("proposed", memo)
        self.assertIn("최종 판정은 포함하지", memo)

    def test_definition_and_required_stability_are_not_observed_conclusions(self):
        for text in ("The product must be stable for 24 months.",
                     "Stable means that the product has adequate quality."):
            with self.subTest(text=text):
                found = build_ctd_outcomes(report(section(text)))["stability"]["statements"]
                self.assertTrue(found)
                self.assertTrue(all(row["reported_conclusion"] == "unclear" for row in found))
        positive = build_ctd_outcomes(report(section("The product remained stable with no significant change.")))["stability"]["statements"]
        self.assertEqual(positive[0]["reported_conclusion"], "positive")

    def test_negation_uncertainty_questions_and_contractions_never_become_positive(self):
        stability = ("Not all results comply with specifications.", "The product wasn’t stable for 12 months.",
                     "There is no evidence that the product is stable for 24 months.", "제품은 장기 조건에서 불안정하였다.")
        bioequivalence = ("It cannot be concluded that the products are bioequivalent.", "The products weren't bioequivalent.",
                          "There is no evidence that the products are bioequivalent.", "Were the products bioequivalent?",
                          "If the products are bioequivalent, the application may be submitted.")
        for text in stability:
            with self.subTest(text=text):
                found = build_ctd_outcomes(report(section(text)))["stability"]["statements"]
                self.assertTrue(all(r["reported_conclusion"] != "positive" for r in found))
        for text in bioequivalence:
            with self.subTest(text=text):
                found = build_ctd_outcomes(report(section(text, code="5.3.1.2", title="Bioequivalence")))["equivalence"]["statements"]
                self.assertTrue(all(r["reported_conclusion"] != "positive" for r in found))

    def test_bioequivalence_and_dissolution_conclusions_are_not_stability_results(self):
        for text in ("Bioequivalence was demonstrated.", "The dissolution profiles were similar."):
            with self.subTest(text=text):
                found = build_ctd_outcomes(report(section(text)))
                self.assertFalse(found["stability"]["statements"])
                self.assertTrue(found["equivalence"]["statements"])

    def test_unsupported_rejected_withdrawn_and_unestablished_periods_are_held(self):
        texts = ("A 24-month shelf life has not been established.", "Shelf life:24 months is not supported by the data.",
                 "The previously approved shelf life:24 months was withdrawn.", "A 24-month shelf life was rejected.",
                 "A 24-month shelf life cannot be established.", "사용기간 24개월은 설정할 수 없다.",
                 "사용기간 24개월은 승인되지 않았다.", "A 24-month shelf life isn't established.")
        for text in texts:
            with self.subTest(text=text):
                claims = build_ctd_outcomes(report(section(text)))["shelf_life"]["claims"]
                self.assertEqual(len(claims), 1)
                self.assertEqual(claims[0]["claim_status"], "not_established_as_stated")
                self.assertEqual(claims[0]["months"], 24)
                self.assertTrue(claims[0]["value_raw"])

    def test_ancillary_material_periods_are_not_relabelled_by_product_ctd_code(self):
        for name, role in (("Reference standard", "reference_standard"), ("Reagent", "reagent"), ("Excipient", "excipient"), ("Packaging material", "packaging")):
            with self.subTest(role=role):
                claim = build_ctd_outcomes(report(section(name + " shelf life:24 months.")))["shelf_life"]["claims"][0]
                self.assertEqual(claim["entity"], "unassigned")
                self.assertEqual(claim["entity_role"], role)

    def test_incorrect_or_invalid_expiry_date_does_not_become_an_active_claim(self):
        for text in ("Expiry date:2027-01-01 is incorrect; do not use this date.", "Expiry date:2027-99-01."):
            with self.subTest(text=text):
                claim = build_ctd_outcomes(report(section(text)))["shelf_life"]["claims"][0]
                self.assertEqual(claim["claim_status"], "not_established_as_stated")
                self.assertEqual(claim["claim_kind"], "expiry_date")

    def test_ci_criteria_corrections_examples_and_contractions_are_source_bound_unresolved(self):
        texts = ("Acceptance interval: Cmax 90% CI 80-125%.", "Protocol requires Cmax 90% CI 80-125%.",
                 "The actual Cmax 90% CI was not 90-110%; the correct result was 70-140%.",
                 "Correction: Cmax 90% CI 90-110% is an erroneous value.", "Illustrative example: Cmax 90% CI 90-110%.",
                 "Cmax 90% CI wasn't 90-110%.")
        for text in texts:
            with self.subTest(text=text):
                source = section(text, code="5.3.1.2", title="Bioequivalence")
                equiv = build_ctd_outcomes(report(source))["equivalence"]
                self.assertEqual(equiv["bioequivalence"], [])
                self.assertEqual(len(equiv["unresolved"]), 1)
                self.assertEqual(equiv["unresolved"][0]["statement"], text)
                self.assertEqual(equiv["unresolved"][0]["source_ref"]["page"], 3)

    def test_prospective_paragraph_context_survives_endpoint_sentence_split(self):
        source = section("A bioequivalence study is planned. The 90% CI for Cmax is 92-108%. The 90% CI for AUC is 94-106%.", code="5.3.1.2", title="Bioequivalence")
        equiv = build_ctd_outcomes(report(source))["equivalence"]
        self.assertFalse(equiv["bioequivalence"])
        self.assertEqual(equiv["unresolved"][0]["reason"], "prospective_statement")

    def test_unclear_bioequivalence_document_conclusion_remains_visible(self):
        for text in ("Bioequivalence cannot be concluded: Cmax 90% CI 95-105%.", "Bioequivalence can’t be concluded."):
            with self.subTest(text=text):
                equiv = build_ctd_outcomes(report(section(text, code="5.3.1.2", title="Bioequivalence")))["equivalence"]
                self.assertTrue(equiv["statements"])
                self.assertEqual(equiv["statements"][0]["reported_conclusion"], "unclear")
                self.assertFalse(equiv["bioequivalence"])

    def test_ci_ocr_header_propagates_after_it_is_added_to_the_record(self):
        source = section("Parameter\t90% CI (%)\nCmax\t92-108", code="5.3.1.2", title="Bioequivalence", source_units=[
            {"text": "Parameter\t90% CI (%)", "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": 1, "ocr": True}},
            {"text": "Cmax\t92-108", "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": 2}}])
        row = build_ctd_outcomes(report(source))["equivalence"]["bioequivalence"][0]
        self.assertTrue(row["verification_required"])
        self.assertEqual(row["verification_status"], "ocr_unverified")

    def test_composite_ocr_result_and_batch_references_hold_quality_comparison(self):
        for field in ("result_source_ref", "batch_source_ref", "criterion_source_ref"):
            with self.subTest(field=field):
                row = {"id": "generated", "test": "Assay", "criterion": "95-105%", "result": "99%", "value": 99,
                       "comparison": "within", "source_ref": {"format": "pdf", "page": 3},
                       field: {"format": "pdf", "page": 3, "ocr": True, "verification": "ocr_unverified"}}
                found = build_ctd_outcomes(report(), intelligence={"quality": {"controls": [row]}})["quality"]["records"][0]
                self.assertEqual(found["comparison"], "unassessed")
                self.assertTrue(found["verification_required"])

    def test_composite_ocr_timepoint_batch_and_condition_references_hold_series_scope(self):
        extras = ({"timepoint_source_ref": {"format": "pdf", "page": 3, "ocr": True}},
                  {"batch_source_ref": {"format": "pdf", "page": 3, "ocr": True}},
                  {"context_evidence": {"text": "Long-term stability at 25°C / 60% RH", "source_ref": {"format": "pdf", "page": 3, "ocr": True}}})
        for extra in extras:
            with self.subTest(extra=extra):
                found = build_ctd_outcomes(report(section("Data")), metrics=[metric("98", "12M", **extra)])["stability"]
                self.assertTrue(found["observations"][0]["verification_required"])
                self.assertEqual(found["observations"][0]["verification_status"], "ocr_unverified")
                self.assertTrue(found["series"][0]["verification_required"])

    def test_explicit_no_significant_change_statement_remains_a_positive_source_conclusion(self):
        found = build_ctd_outcomes(report(section("No significant change was observed during the stability study.")))["stability"]["statements"]
        self.assertEqual(found[0]["reported_conclusion"], "positive")

    def test_unrecognized_negation_syntax_is_held_without_losing_explicit_positive_exception(self):
        for text in ("The product was not found to be stable.", "Neither product was stable for 12 months.",
                     "The product was stable without evidence supporting the statement."):
            with self.subTest(text=text):
                row = build_ctd_outcomes(report(section(text)))["stability"]["statements"][0]
                self.assertEqual(row["reported_conclusion"], "unclear")
        text = "The product remained stable with no significant change."
        row = build_ctd_outcomes(report(section(text)))["stability"]["statements"][0]
        self.assertEqual(row["reported_conclusion"], "positive")


if __name__ == "__main__":
    unittest.main()
