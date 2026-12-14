"""Verify CTD provenance, scope separation and current projection exports."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_outcomes import build_ctd_outcomes, outcomes_memo


def section(text, **extra):
    return {"id": "p8", "document_id": "fixture", "document_name": "Synthetic CTD", "code": "3.2.P.8.1",
            "title": "Long-term stability", "kind": "content", "text": text,
            "source_ref": {"format": "pdf", "page": 2}, "location": "Page 2", **extra}


def metric(month, **extra):
    return {"id": f"point-{month}", "section_id": "p8", "document_id": "fixture", "document_name": "Synthetic CTD",
            "entity": "product", "record_kind": "timepoint_observation", "test": "Assay", "batch": "B1",
            "timepoint": f"{month}M", "result": "100%", "value": 100, "unit": "%", "basis": "label_claim",
            "criterion": "95-105%", "lower": 95, "upper": 105, "comparison": "within",
            "context_evidence": {"text": "Long-term 25°C/60% RH", "source_ref": {"format": "pdf", "page": 2}},
            "source_ref": {"format": "pdf", "page": 2, "table": 1, "row": 2, "result_cell": month + 1}, **extra}


def build(sections=None, metrics=None, **report_values):
    report = {"sections": sections if sections is not None else [section("Long-term 25°C/60% RH")], **report_values}
    return build_ctd_outcomes(report, metrics=metrics if metrics is not None else [metric(0), metric(6), metric(12)],
                              intelligence={"quality": {"controls": []}})


class StabilityCTDLinks(unittest.TestCase):
    def test_source_rows_keep_original_location_and_do_not_mutate(self):
        source = section("Long-term 25°C/60% RH\nResults were measured at 12 months.")
        before = deepcopy(source)
        data = build([source])
        self.assertEqual(source, before)
        rows = data["stability"]["records"]
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["source_ref"]["page"] == 2 for r in rows))
        self.assertTrue(all(r["record_kind"] == "stability_source_row" for r in rows))
        self.assertTrue(data["stability_assessment"]["scopes"])

    def test_stress_development_results_are_collected_without_month_conversion(self):
        source = section("Forced degradation at 60°C for 7 days showed 4% degradation.", id="p2",
                         code="3.2.P.2", title="Stress testing")
        data = build([source], [])
        rows = data["stability"]["records"]
        self.assertEqual(rows[0]["study_type"], "stress")
        self.assertEqual(rows[0]["section_code"], "3.2.P.2")
        self.assertIsNone(data["stability"]["observed_months"])
        self.assertFalse(any(s["assessment"]["candidate_months"] is not None for s in data["stability_assessment"]["scopes"]))

    def test_explicit_pack_and_strength_partition_identical_table_results(self):
        rows = [metric(12, id="a", packaging="Blister", strength="40 mg", formulation="F1"),
                metric(12, id="b", packaging="Bottle", strength="40 mg", formulation="F1"),
                metric(12, id="c", packaging="Blister", strength="80 mg", formulation="F1")]
        data = build(metrics=rows)
        self.assertEqual(len(data["stability"]["series"]), 3)
        self.assertEqual({s["packaging"] for s in data["stability"]["series"]}, {"Blister", "Bottle"})
        self.assertEqual(len([s for s in data["stability_assessment"]["scopes"] if s["studies"]["long_term"]["series_ids"]]), 3)

    def test_toc_and_truncated_rows_do_not_supply_stability_evidence(self):
        toc = section("Accelerated 40°C/75% RH 6 months", kind="toc")
        cut = section("Stress testing was completed.", source_units=[{"text": "Stress testing was completed.", "truncated": True}])
        data = build([toc, cut], [])
        self.assertEqual(data["stability"]["records"], [])

    def test_no_default_prediction_from_a_12_month_observation(self):
        data = build()
        self.assertEqual(data["stability"]["observed_months"], 12)
        for scope in data["stability_assessment"]["scopes"]:
            self.assertIsNone(scope["assessment"]["candidate_months"])
            self.assertIsNone(scope["assessment"]["scenario_months"])

    def test_default_assessment_signature_is_stable_with_attached_projection(self):
        from stability_shelf_life import build_stability_assessment
        data = build()
        self.assertEqual(data["stability_assessment"]["signature"], build_stability_assessment(data)["signature"])
        json.dumps(data, allow_nan=False)

    def test_memo_uses_current_review_separately_from_source_stated_periods(self):
        data = build([section("Proposed shelf life: 36 months. Long-term 25°C/60% RH")])
        current = deepcopy(data["stability_assessment"])
        scope = current["scopes"][0]
        scope["assessment"].update(observed_months=12, scenario_months=24, candidate_months=None, status="scenario_only")
        scope["review"].update(reviewer_source="Page 2, table 1", reviewer_note="Synthetic review for test only")
        before = deepcopy(data)
        memo = outcomes_memo(data, stability_assessment=current)
        self.assertIn("36 months", memo)
        self.assertIn("조건 충족을 가정한 상한 · 미확정: 24", memo)
        self.assertIn("Page 2, table 1", memo)
        self.assertNotIn("검토 조건을 반영한 제안 상한 · 승인 아님: 24", memo)
        self.assertEqual(data, before)

    def test_nine_month_hypothesis_exports_its_basis_without_qualifying_missing_tests(self):
        from scripts.validate_stability_shelf_life import fixture
        from stability_shelf_life import build_stability_assessment
        data = fixture(9)
        point = deepcopy(data["stability"]["series"][0]["points"][0])
        future = deepcopy(point)
        future.update(id="future-12", time_months=12, timepoint="12 months", result="", value=None)
        data["stability"]["series"][0]["points"] = [point, future]
        scope_id = build_stability_assessment(data)["scopes"][0]["id"]
        current = build_stability_assessment(data, {"scope_id": scope_id, "product_type": "synthetic", "storage": "room"})
        prediction = current["scopes"][0]["assessment"]
        self.assertEqual(prediction["scenario_basis_months"], 9)
        self.assertEqual(prediction["scenario_months"], 18)
        self.assertIsNone(prediction["candidate_months"])
        memo = outcomes_memo(data, stability_assessment=current)
        self.assertIn("가정 상한 계산에 사용한 장기 최대시점: 9", memo)
        self.assertIn("조건 충족을 가정한 상한 · 미확정: 18", memo)
        self.assertNotIn("검토 조건을 반영한 제안 상한 · 승인 아님: 18", memo)

    def test_source_proposal_does_not_become_nine_month_extrapolation_approval(self):
        from scripts.validate_stability_shelf_life import fixture
        from stability_shelf_life import build_stability_assessment
        data = fixture(9)
        reference = deepcopy(data["stability"]["series"][0])
        data["shelf_life"]["claims"] = [{k: reference[k] for k in ("document_id", "entity", "product_name", "strength", "packaging", "formulation")} | {
            "id": "proposal18", "claim_kind": "shelf_life", "claim_status": "proposed", "months": 18,
            "value_raw": "Proposed shelf life:18 months", "regulatory_verification": "not_performed"}]
        assessment = build_stability_assessment(data)
        prediction = assessment["scopes"][0]["assessment"]
        self.assertIsNone(prediction["candidate_months"])
        self.assertEqual(assessment["scopes"][0]["claims"][0]["claim_status"], "proposed")
        self.assertEqual(prediction["approval_status"], "not_assessed")

    def test_ctd_downloads_refresh_after_review_and_discard_stale_source_review(self):
        from streamlit.testing.v1 import AppTest
        from ctd_review_ui import import_documents, STATE_KEY
        from scripts.validate_stability_shelf_life import fixture
        app = AppTest.from_string("from ctd_review_ui import render\nrender('ko')", default_timeout=30)
        content = b"Product name: Synthetic export test\n3.2.P.8.1 Stability\nLong-term stability evidence not submitted."
        app.session_state[STATE_KEY] = import_documents([{"name": "synthetic.txt", "content": content}])
        app.run()
        self.assertFalse(app.exception)
        cache = deepcopy(app.session_state["_ctd_analysis_cache"])
        cache["outcomes"] = fixture()
        app.session_state["_ctd_analysis_cache"] = cache
        app.radio(key="ctd_outcomes_domain").set_value("stability").run()
        self.assertFalse(app.exception)
        next(w for w in app.selectbox if w.key.endswith("_product_type")).set_value("synthetic")
        next(w for w in app.selectbox if w.key.endswith("_storage")).set_value("room")
        app.run()
        self.assertFalse(app.exception)
        exported = app.session_state["_ctd_analysis_cache"]["exports"]["ko"]
        snapshot = json.loads(exported["json"])
        self.assertEqual(snapshot["stability_assessment"]["scopes"][0]["assessment"]["scenario_months"], 24)
        self.assertIn("조건 충족을 가정한 상한 · 미확정: 24", exported["memo"])
        before_signature = exported["projection_signature"]
        app.radio(key="ctd_outcomes_domain").set_value("quality").run()
        self.assertEqual(app.session_state["_ctd_analysis_cache"]["exports"]["ko"]["projection_signature"], before_signature)
        cache = deepcopy(app.session_state["_ctd_analysis_cache"])
        cache["outcomes"]["stability"]["series"][0]["points"][0]["result"] = "99.9"
        app.session_state["_ctd_analysis_cache"] = cache
        app.run()
        self.assertFalse(app.exception)
        fresh = app.session_state["_ctd_analysis_cache"]["exports"]["ko"]
        self.assertNotEqual(fresh["projection_signature"], before_signature)
        self.assertIsNone(json.loads(fresh["json"])["stability_assessment"]["scopes"][0]["assessment"]["scenario_months"])
        app.button(key="ctd_clear").click().run()
        self.assertNotIn("_ctd_analysis_cache", app.session_state)
        self.assertNotIn("ctd_outcomes_projection_result", app.session_state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
