"""Synthetic regression checks for derived review work-status helpers."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_investigations as core
import review_workspace as workspace


class WorkspaceChecks(unittest.TestCase):
    def case(self, issue_id="fixture-issue"):
        state = core.new_investigation(issue_id, "Fixture review", "Fixture scope")
        state = core.add_hypothesis(state, "Missing procedure step", "A step may be missing", "Executed worksheet")
        return state, state["last_saved"]["id"]

    def verified(self, outcome="supports"):
        state, hid = self.case()
        return core.record_verification(state, hid, outcome, "Fixture evidence", "Fixture reviewer"), hid

    def assessed(self, outcome="supports"):
        state, hid = self.verified(outcome)
        return core.record_impact(state, "Fixture impact", "Fixture scope", "Fixture reviewer"), hid

    def test_missing_record_and_seeded_candidates_are_not_progress(self):
        empty = workspace.topic_status(None)
        self.assertEqual(empty["status_label_key"], "not_started")
        self.assertEqual(empty["verification_current"], 0)
        self.assertEqual(empty["next_stage"], 2)
        state, _ = self.case()
        seeded = workspace.topic_status(state)
        self.assertEqual(seeded["status_label_key"], "verification_needed")
        self.assertEqual(seeded["next_stage"], 2)
        self.assertEqual(seeded["unknown_count"], 1)
        self.assertEqual(seeded["cause_state"], "candidate_only")

    def test_source_review_and_visits_do_not_become_verification(self):
        state, _ = self.case()
        state = core.update_dependencies(state, {"source_review": "confirmed", "visited_stages": [0, 1, 2, 3, 4]})
        status = workspace.topic_status(state)
        self.assertEqual(status["verification_current"], 0)
        self.assertEqual(status["next_stage"], 2)
        self.assertEqual(status["cause_state"], "candidate_only")
        self.assertNotIn("progress_percent", status)

    def test_value_selection_never_advances_verification(self):
        state, _ = self.case()
        for provisional, expected in ((True, "provisional"), (False, "selected")):
            chosen = core.choose_value(state, 0, "Explicit fixture value", "Fixture reviewer", provisional)
            status = workspace.topic_status(chosen)
            self.assertEqual(status["value_state"], expected)
            self.assertEqual(status["next_stage"], 2)
            self.assertEqual(status["closure_state"], "open")

    def test_current_verification_without_impact_goes_to_impact(self):
        for outcome in ("supports", "refutes", "inconclusive"):
            state, _ = self.verified(outcome)
            status = workspace.topic_status(state)
            self.assertEqual(status["status_label_key"], "impact_needed")
            self.assertEqual(status["verification_current"], 1)
            self.assertEqual(status["impact_state"], "none")
            self.assertEqual(status["next_stage"], 3)
            self.assertEqual(status["next_action_key"], "record_impact")

    def test_fresh_impact_opens_record_stage_without_confirming_cause(self):
        state, _ = self.assessed("inconclusive")
        status = workspace.topic_status(state)
        self.assertEqual(status["next_stage"], 4)
        self.assertEqual(status["status_label_key"], "review_ready")
        self.assertEqual(status["inconclusive_count"], 1)
        self.assertEqual(status["unknown_count"], 1)
        self.assertEqual(status["closure_state"], "open")
        self.assertEqual(status["cause_state"], "candidate_only")

    def test_impact_without_verification_does_not_skip_verification(self):
        state, _ = self.case()
        state = core.record_impact(state, "Fixture early impact note", "Fixture scope", "Fixture reviewer")
        status = workspace.topic_status(state)
        self.assertEqual(status["impact_state"], "current")
        self.assertEqual(status["next_stage"], 2)

    def test_changed_inputs_show_stale_verification_choice_and_impact(self):
        state, _ = self.assessed()
        state = core.choose_value(state, "Fixture selected wording", "Fixture reason", "Fixture reviewer")
        state = core.close_investigation(state, "explained", "Fixture scope explained", "Fixture reviewer")
        changed = core.update_dependencies(state, {"method_revision": "fixture-next"})
        before = deepcopy(changed)
        status = workspace.topic_status(changed)
        self.assertEqual(status["status_label_key"], "verification_stale")
        self.assertEqual(status["next_action_key"], "recheck_verification")
        self.assertEqual(status["verification_current"], 0)
        self.assertEqual(status["verification_stale"], 1)
        self.assertTrue(status["stale_choice"])
        self.assertTrue(status["stale_impact"])
        self.assertEqual(status["closure_state"], "open")
        self.assertEqual(changed, before)
        self.assertEqual(state["status"], "closed")

    def test_new_current_evidence_does_not_get_blocked_by_stale_history(self):
        state, hid = self.assessed()
        state = core.update_dependencies(state, {"method_revision": "fixture-next"})
        state = core.record_verification(state, hid, "refutes", "Fixture current evidence", "Fixture reviewer")
        status = workspace.topic_status(state)
        self.assertEqual(status["verification_current"], 1)
        self.assertEqual(status["verification_stale"], 1)
        self.assertEqual(status["mixed_count"], 0)
        self.assertEqual(status["impact_state"], "stale")
        self.assertEqual(status["next_stage"], 3)
        self.assertEqual(status["next_action_key"], "reassess_impact")

    def test_current_mixed_evidence_returns_to_verification_even_with_impact(self):
        state, hid = self.assessed()
        state = core.record_verification(state, hid, "refutes", "Fixture counter-evidence", "Fixture reviewer")
        for current in (state, core.record_impact(state, "Fixture mixed impact", "Fixture scope", "Fixture reviewer")):
            status = workspace.topic_status(current)
            self.assertEqual(status["status_label_key"], "mixed_evidence")
            self.assertEqual(status["mixed_count"], 1)
            self.assertEqual(status["next_stage"], 2)
            self.assertEqual(status["next_action_key"], "review_mixed_evidence")

    def test_stale_choice_is_distinct_when_verification_and_impact_are_current(self):
        state, hid = self.assessed()
        state = core.choose_value(state, 1.0, "Fixture selection", "Fixture reviewer")
        state = core.update_dependencies(state, {"method_revision": "fixture-next"})
        state = core.record_verification(state, hid, "supports", "Fixture updated evidence", "Fixture reviewer")
        state = core.record_impact(state, "Fixture updated impact", "Fixture scope", "Fixture reviewer")
        status = workspace.topic_status(state)
        self.assertEqual(status["status_label_key"], "value_stale")
        self.assertEqual(status["next_stage"], 4)
        self.assertEqual(status["next_action_key"], "recheck_value_choice")

    def test_scoped_closed_dispositions_stay_distinct(self):
        for disposition in ("explained", "corrected", "limited"):
            state, _ = self.assessed("inconclusive" if disposition == "limited" else "supports")
            state = core.close_investigation(state, disposition, "Fixture conclusion", "Fixture reviewer", "Fixture use limitation" if disposition == "limited" else "")
            status = workspace.topic_status(state)
            self.assertEqual(status["closure_state"], disposition)
            self.assertEqual(status["status_label_key"], "closed_" + disposition)
            self.assertEqual(status["next_stage"], 4)
            self.assertEqual(status["next_action_key"], "review_closed_record")
            self.assertEqual(status["cause_state"], "candidate_only")

    def test_counts_describe_candidate_assessments_not_cause_confirmation(self):
        state, hid = self.verified()
        for title, outcome in (("Untested", None), ("Inconclusive", "inconclusive"), ("Mixed", "supports")):
            state = core.add_hypothesis(state, title, "Fixture mechanism")
            new_id = state["last_saved"]["id"]
            if outcome:
                state = core.record_verification(state, new_id, outcome, "Fixture evidence", "Fixture reviewer")
            if title == "Mixed":
                state = core.record_verification(state, new_id, "refutes", "Fixture counter-evidence", "Fixture reviewer")
        status = workspace.topic_status(state)
        self.assertEqual(status["hypothesis_count"], 4)
        self.assertEqual(status["unknown_count"], 3)
        self.assertEqual(status["untested_count"], 1)
        self.assertEqual(status["inconclusive_count"], 1)
        self.assertEqual(status["mixed_count"], 1)
        self.assertEqual(status["supported_count"], 1)
        self.assertEqual(status["cause_state"], "candidate_only")

    def test_workspace_order_and_missing_records_without_mutation(self):
        investigation, hid = self.case("first")
        investigation = core.record_verification(investigation, hid, "supports", "Fixture evidence", "Fixture reviewer")
        data = {"name": "Synthetic review", "stories": [{"id": "second", "title": "Second topic", "kind": "preparation"}, {"id": "first", "title": "First topic", "kind": "stability"}]}
        state = {"case_name": "Synthetic review", "investigations": {"first": investigation}, "visited_stages": [0, 1, 2, 3, 4]}
        before = deepcopy((data, state))
        rows = workspace.workspace_rows(data, state)
        self.assertEqual([row["id"] for row in rows], ["second", "first"])
        self.assertEqual(rows[0]["status_label_key"], "not_started")
        self.assertEqual(rows[1]["status_label_key"], "impact_needed")
        self.assertEqual((data, state), before)
        self.assertEqual(workspace.workspace_rows(None, None), [])
        self.assertEqual(workspace.workspace_rows({}, {}), [])

    def test_invalid_records_and_cross_case_join_fail_explicitly(self):
        story = {"id": "topic", "title": "Fixture topic", "kind": "formulation"}
        for bad in ({}, [], "not a state"):
            with self.assertRaises(ValueError):
                workspace.topic_status(bad)
        wrong_issue, _ = self.case()
        for data, state in (({"stories": {}}, {}), ({"stories": [story, story]}, {}), ({"stories": [{**story, "kind": "unsupported"}]}, {}), ({"stories": [{**story, "kind": {}}]}, {}), ({"name": "one", "stories": [story]}, {"case_name": "two"}), ({"stories": [story]}, {"investigations": {"topic": {}}}), ({"stories": [story]}, {"investigations": {"topic": wrong_issue}}), ({"stories": [story]}, {"investigations": []})):
            with self.assertRaises(ValueError):
                workspace.workspace_rows(data, state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
