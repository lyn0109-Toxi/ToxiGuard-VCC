#!/usr/bin/env python3
"""Synthetic regression checks for session-only source/measurement records."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import evidence_workbench as ew


class EvidenceWorkbenchTests(unittest.TestCase):
    def setUp(self):
        self.method = dict(name="Synthetic assay", source_system="LIMS", source="Synthetic procedure", version="1", location="Section 2", effective_date="2026-01-01", product="Example material", batch_scope="B-01", stage="Development", site="Laboratory A", issuer="Example author")
        self.state = ew.save_method(ew.new_workbench(), self.method)
        self.mid = self.state["last_saved"]["id"]
        self.run = dict(run_label="Independent run", method_id=self.mid, batch="B-01", product="Example material", stage="Development", site="Laboratory A", issuer="Example author", lab="Laboratory A", analysis_date="2026-02-02", source="Synthetic report", version="1", location="Table 1", observation=dict(value=1.2, qualifier="exact", unit="ug/mL", basis="solution", reported_text="1.2 ug/mL"), calculation_status="pass")

    def add_run(self, state=None, **changes):
        values = deepcopy(self.run)
        values.update(changes)
        result = ew.save_run(self.state if state is None else state, values)
        return result, result["last_saved"]["id"]

    def claim(self, value, **changes):
        result = dict(subject="Example analyte", field="Reported result", scope="B-01 / Development", value=value, unit="ug/mL", basis="solution", source="Synthetic source", version="1", location="Table 1", excerpt="Original synthetic source wording " + value)
        result.update(changes)
        return result

    def conflicting(self):
        state = ew.save_claim(self.state, self.claim("1.2"))
        a = state["last_saved"]["id"]
        state = ew.save_claim(state, self.claim("1.4", source="Independent synthetic source"))
        b = state["last_saved"]["id"]
        cid = next(iter(state["conflicts"]))
        return state, a, b, cid

    def test_save_is_immutable_and_never_confirms(self):
        original = deepcopy(self.state)
        state, rid = self.add_run()
        self.assertEqual(self.state, original)
        self.assertEqual(state["runs"][rid]["calculation_status"], "pass")
        self.assertEqual(state["runs"][rid]["source_status"], "unconfirmed")
        self.assertIsNone(state["methods"][self.mid]["review"])
        malicious = ew.save_method(self.state, {"name": "Saved again", "source_status": "confirmed", "review": {"reviewer": "auto"}})
        self.assertEqual(malicious["methods"][malicious["last_saved"]["id"]]["source_status"], "unconfirmed")

    def test_same_batch_multiple_independent_runs(self):
        state, first = self.add_run()
        state, second = self.add_run(state, run_label="Re-analysis", analysis_date="2026-02-03")
        self.assertNotEqual(first, second)
        self.assertEqual(len(state["runs"]), 2)
        self.assertEqual({r["batch"] for r in state["runs"].values()}, {"B-01"})
        self.assertEqual(ew.summary(state)["confirmed_sources"], 0)

    def test_unknown_basis_preserved_and_not_comparable_pass(self):
        values = deepcopy(self.run)
        values["observation"]["basis"] = "unknown"
        with self.assertRaisesRegex(ValueError, "known basis"):
            ew.save_run(self.state, values)
        values["calculation_status"] = "info"
        state = ew.save_run(self.state, values)
        self.assertEqual(ew.summary(state)["unknown_basis_runs"], 1)
        self.assertEqual(ew.run_rows(state)[0]["basis"], "unknown")

    def test_censored_values_are_never_zero(self):
        for qualifier, expected in (("ND", "not_detected"), ("BDL", "below_lod"), ("BQL", "below_loq")):
            obs = dict(value=None, qualifier=qualifier, unit="ug/g", basis="api_mass", lod=0.1, loq=0.3, reported_text=qualifier)
            state, rid = self.add_run(observation=obs, calculation_status="info")
            saved = state["runs"][rid]["observation"]
            self.assertIsNone(saved["value"])
            self.assertEqual(saved["qualifier"], expected)
            obs["value"] = 0
            with self.assertRaisesRegex(ValueError, "keep value empty"):
                self.add_run(observation=obs, calculation_status="info")
        obs = dict(value=None, qualifier="below_loq", unit="ug/g", basis="api_mass", lod=0.1, loq=0.3, estimated_value=0.2, reported_text="BQL (estimate 0.2)")
        state, rid = self.add_run(observation=obs, calculation_status="info")
        self.assertIsNone(state["runs"][rid]["observation"]["value"])
        self.assertEqual(state["runs"][rid]["observation"]["estimated_value"], 0.2)
        self.assertIn("BQL (estimate 0.2)", ew.report_markdown(state))

    def test_finite_values_and_capability_order(self):
        for bad in (float("nan"), float("inf"), -1, True):
            with self.assertRaises(ValueError):
                self.add_run(observation=dict(value=bad, basis="solution", unit="ug/mL"))
        with self.assertRaisesRegex(ValueError, "LOD must"):
            self.add_run(observation=dict(value=1, basis="solution", unit="ug/mL", lod=2, loq=1))
        state, rid = self.add_run(observation=dict(value=0, basis="solution", unit="ug/mL"))
        self.assertEqual(state["runs"][rid]["observation"]["value"], 0)

    def test_explicit_source_review_requires_metadata(self):
        incomplete = ew.save_method(ew.new_workbench(), {"name": "Incomplete"})
        with self.assertRaisesRegex(ValueError, "missing"):
            ew.record_review(incomplete, "method", incomplete["last_saved"]["id"], "Reviewer", "Checked")
        for reviewer, note in (("", "Checked"), ("Reviewer", "")):
            with self.assertRaises(ValueError):
                ew.record_review(self.state, "method", self.mid, reviewer, note)
        state = ew.record_review(self.state, "method", self.mid, "Reviewer", "Checked source and scope")
        self.assertEqual(state["methods"][self.mid]["source_status"], "confirmed")
        self.assertEqual(ew.summary(self.state)["confirmed_sources"], 0)

    def test_method_change_invalidates_linked_reviews_and_keeps_snapshot(self):
        state = ew.record_review(self.state, "method", self.mid, "Reviewer", "Checked method")
        state, rid = self.add_run(state)
        state = ew.record_review(state, "run", rid, "Reviewer", "Checked original run")
        state = ew.save_claim(state, self.claim("1.2", method_id=self.mid, run_id=rid))
        claim_id = state["last_saved"]["id"]
        state = ew.record_review(state, "claim", claim_id, "Reviewer", "Checked claim")
        state = ew.save_method(state, {"version": "2", "location": "Section 3"}, self.mid)
        for kind, id in (("methods", self.mid), ("runs", rid), ("claims", claim_id)):
            self.assertEqual(state[kind][id]["source_status"], "stale")
            self.assertIsNone(state[kind][id]["review"])
        self.assertEqual(state["runs"][rid]["method_snapshot"]["version"], "1")
        self.assertEqual(state["claims"][claim_id]["method_snapshot"]["version"], "1")
        self.assertTrue(any(h["event"] == "review_invalidated" for h in state["history"]))
        with self.assertRaisesRegex(ValueError, "refresh"):
            ew.record_review(state, "run", rid, "Reviewer", "Check")
        state = ew.refresh_run_method(state, rid)
        self.assertEqual(state["runs"][rid]["method_snapshot"]["version"], "2")
        state = ew.record_review(state, "run", rid, "Reviewer", "Rechecked revised method and run")
        self.assertEqual(state["runs"][rid]["source_status"], "confirmed")
        self.assertEqual(state["runs"][rid]["calculation_status"], "pass")
        with self.assertRaisesRegex(ValueError, "refresh the claim"):
            ew.record_review(state, "claim", claim_id, "Reviewer", "Rechecked source")
        state = ew.refresh_claim_links(state, claim_id)
        state = ew.record_review(state, "claim", claim_id, "Reviewer", "Rechecked revised source links")
        self.assertEqual(state["claims"][claim_id]["source_status"], "confirmed")

    def test_restoring_values_does_not_restore_review(self):
        state = ew.record_review(self.state, "method", self.mid, "Reviewer", "Checked")
        state = ew.save_method(state, {"version": "2"}, self.mid)
        state = ew.save_method(state, {"version": "1"}, self.mid)
        self.assertEqual(state["methods"][self.mid]["source_status"], "stale")
        self.assertIsNone(state["methods"][self.mid]["review"])

    def test_conflict_resolution_requires_cited_original_evidence(self):
        state, a, b, cid = self.conflicting()
        self.assertEqual(state["conflicts"][cid]["status"], "unresolved")
        with self.assertRaises(ValueError):
            ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked")
        with self.assertRaises(ValueError):
            ew.resolve_claim(state, cid, "1.3", "Reviewer", "New guess", [a])
        with self.assertRaises(ValueError):
            ew.resolve_claim(state, cid, "1.2", "", "Checked", [a])
        state = ew.save_claim(state, {"excerpt": ""}, a)
        with self.assertRaisesRegex(ValueError, "original excerpt"):
            ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked", [a])

    def test_resolution_does_not_confirm_candidates_and_edit_invalidates(self):
        state, a, b, cid = self.conflicting()
        state = ew.resolve_claim(state, cid, "1.2", "Reviewer", "Independent source checked", [a])
        self.assertEqual(state["conflicts"][cid]["status"], "resolved")
        self.assertEqual(state["claims"][a]["source_status"], "unconfirmed")
        self.assertEqual(state["claims"][b]["value"], "1.4")
        state = ew.save_claim(state, {"excerpt": "Revised source wording"}, b)
        self.assertEqual(state["conflicts"][cid]["status"], "stale")
        self.assertIsNone(state["conflicts"][cid]["selected_value"])
        historical = next(h for h in state["history"] if h["event"] == "resolution_invalidated")
        self.assertEqual(historical["previous"]["selected_value"], "1.2")
        self.assertEqual(len(historical["previous"]["claim_snapshots"]), 2)

    def test_linked_method_change_invalidates_resolution(self):
        state = ew.save_claim(self.state, self.claim("1.2", method_id=self.mid))
        a = state["last_saved"]["id"]
        state = ew.save_claim(state, self.claim("1.4"))
        cid = next(iter(state["conflicts"]))
        state = ew.resolve_claim(state, cid, "1.2", "Reviewer", "Source checked", [a])
        state = ew.save_method(state, {"site": "Laboratory B"}, self.mid)
        self.assertEqual(state["conflicts"][cid]["status"], "stale")
        self.assertEqual(state["claims"][a]["method_snapshot"]["site"], "Laboratory A")

    def test_scope_and_units_prevent_accidental_merging(self):
        state = ew.save_claim(self.state, self.claim("1.2"))
        state = ew.save_claim(state, self.claim("1.4", scope="B-02 / Development"))
        self.assertFalse(state["conflicts"])
        state = ew.save_claim(state, self.claim("1.2", basis="api_mass"))
        self.assertEqual(ew.summary(state)["unresolved_conflicts"], 1)

    def test_resolution_preserves_selected_unit_and_basis(self):
        state = ew.save_claim(self.state, self.claim("1.2"))
        a = state["last_saved"]["id"]
        state = ew.save_claim(state, self.claim("1.2", basis="api_mass"))
        b = state["last_saved"]["id"]
        cid = next(iter(state["conflicts"]))
        with self.assertRaisesRegex(ValueError, "unit and basis"):
            ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked", [a, b])
        state = ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked solution basis", [a])
        self.assertEqual(state["conflicts"][cid]["resolution"]["selected_basis"], "solution")

    def test_scope_mismatches_remain_visible_separate_from_source_review(self):
        state, rid = self.add_run(product="Different example material")
        self.assertEqual(ew.run_rows(state)[0]["scope_issues"], ["product"])
        self.assertEqual(state["runs"][rid]["source_status"], "unconfirmed")

    def test_exports_are_data_only_and_reports_escape_source_text(self):
        hostile = '<script>alert("example")</script> | candidate\n# heading `code`'
        state = ew.save_claim(self.state, self.claim("candidate", excerpt=hostile))
        original = deepcopy(state)
        payload = ew.export_json(state)
        self.assertIsInstance(payload, bytes)
        decoded = json.loads(payload)
        self.assertEqual(next(iter(decoded["claims"].values()))["excerpt"], hostile)
        report = ew.report_markdown(state, "ko")
        self.assertNotIn("<script>", report)
        self.assertIn("&lt;script&gt;", report)
        self.assertIn("\\|", report)
        self.assertIn("독립 상태", report)
        self.assertEqual(state, original)

    def test_redundant_save_preserves_review(self):
        state = ew.record_review(self.state, "method", self.mid, "Reviewer", "Checked")
        again = ew.save_method(state, {"version": "1"}, self.mid)
        self.assertEqual(again["methods"][self.mid]["review"], state["methods"][self.mid]["review"])
        self.assertEqual(again["methods"][self.mid]["revision"], 1)

    def test_method_lineage_rejects_direct_and_transitive_cycles(self):
        state = ew.save_method(self.state, {**self.method, "version": "2", "previous_method_id": self.mid})
        second = state["last_saved"]["id"]
        state = ew.save_method(state, {**self.method, "version": "3", "previous_method_id": second})
        third = state["last_saved"]["id"]
        original = deepcopy(state)
        for previous in (self.mid, second, third):
            with self.assertRaisesRegex(ValueError, "cycle"):
                ew.save_method(state, {"previous_method_id": previous}, self.mid)
        self.assertEqual(state, original)

    def test_resolution_requires_fresh_indirect_method_snapshot(self):
        state, rid = self.add_run()
        state = ew.save_claim(state, self.claim("1.2", run_id=rid))
        a = state["last_saved"]["id"]
        state = ew.save_claim(state, self.claim("1.4"))
        cid = next(iter(state["conflicts"]))
        state = ew.save_method(state, {"version": "2"}, self.mid)
        with self.assertRaisesRegex(ValueError, "refresh"):
            ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked", [a])
        state = ew.refresh_claim_links(state, a)
        with self.assertRaisesRegex(ValueError, "refresh"):
            ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked", [a])
        state = ew.refresh_run_method(state, rid)
        with self.assertRaisesRegex(ValueError, "refresh"):
            ew.resolve_claim(state, cid, "1.2", "Reviewer", "Checked", [a])
        state = ew.refresh_claim_links(state, a)
        state = ew.resolve_claim(state, cid, "1.2", "Reviewer", "Rechecked current snapshots", [a])
        self.assertEqual(state["conflicts"][cid]["status"], "resolved")
        self.assertEqual(state["claims"][a]["source_status"], "stale")

    def test_report_headers_follow_language_without_translating_source(self):
        state, rid = self.add_run()
        state = ew.save_claim(state, self.claim("candidate", excerpt="Source wording stays original"))
        korean = ew.report_markdown(state, "ko")
        english = ew.report_markdown(state, "en")
        self.assertIn("| 식별자 | 시험법 | 출처 시스템 |", korean)
        self.assertIn("| 대상 / 항목 / 범위 | 상태 |", korean)
        self.assertNotIn("| Method |", korean)
        self.assertIn("| ID | Method | System |", english)
        self.assertIn("Source wording stays original", korean)

    def test_dates_and_unknown_links_are_validated_atomically(self):
        original = deepcopy(self.state)
        for invalid in ("02/02/2026", "20260202", "2026-02-30"):
            with self.assertRaises(ValueError):
                self.add_run(analysis_date=invalid)
        with self.assertRaises(ValueError):
            self.add_run(method_id="missing")
        self.assertEqual(self.state, original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
