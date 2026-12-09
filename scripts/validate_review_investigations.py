"""Synthetic, standard-library regression checks for investigation state guards."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_investigations as ri


class InvestigationChecks(unittest.TestCase):
    def case(self):
        state = ri.new_investigation("fixture-issue", "Fixture preparation discrepancy", "Fixture review only")
        state = ri.add_hypothesis(state, "Missing step", "An intermediate step may be absent", "Executed worksheet")
        hid = state["last_saved"]["id"]
        return state, hid

    def supported(self):
        state, hid = self.case()
        state = ri.record_verification(state, hid, "supports", "Fixture worksheet records the missing step", "Fixture reviewer")
        state = ri.record_impact(state, "Fixture execution differs from the reported procedure", "Fixture run only", "Fixture reviewer")
        return state, hid

    def test_seeded_hypotheses_and_value_selection_never_close(self):
        state, hid = self.case()
        original = deepcopy(state)
        chosen = ri.choose_value(state, "Fixture selected wording", "Temporary review basis", "Fixture reviewer")
        self.assertEqual(state, original)
        self.assertEqual(chosen["status"], "open")
        self.assertIsNone(chosen["closure"])
        self.assertEqual(chosen["hypotheses"], state["hypotheses"])
        self.assertEqual(ri.hypothesis_assessment(chosen, hid), "untested")
        with self.assertRaises(ValueError):
            ri.close_investigation(chosen, "explained", "Value chosen", "Fixture reviewer")
        nonprovisional = ri.choose_value(chosen, "Fixture final wording", "Reviewed source", "Fixture reviewer", provisional=False)
        self.assertEqual(nonprovisional["status"], "open")
        self.assertIsNone(nonprovisional["closure"])

    def test_actual_storage_and_json_roundtrip(self):
        state, hid = self.supported()
        self.assertEqual(state["verifications"][0]["evidence"], "Fixture worksheet records the missing step")
        self.assertEqual(state["impact"]["scope"], "Fixture run only")
        loaded = ri.import_json(ri.export_json(state))
        self.assertEqual(loaded, state)
        loaded["hypotheses"][hid]["title"] = "Independent copy"
        self.assertNotEqual(loaded["hypotheses"][hid]["title"], state["hypotheses"][hid]["title"])

    def test_support_refute_and_inconclusive_are_not_cause_confirmation(self):
        state, hid = self.case()
        state = ri.record_verification(state, hid, "supports", "Fixture evidence one", "Fixture reviewer")
        state = ri.record_verification(state, hid, "refutes", "Fixture evidence two", "Fixture reviewer")
        self.assertEqual(ri.hypothesis_assessment(state, hid), "mixed")
        self.assertEqual(state["hypotheses"][hid]["cause_status"], "candidate")
        self.assertEqual(state["status"], "open")
        other = ri.add_hypothesis(state, "Another explanation", "A scope difference may apply")
        oid = other["last_saved"]["id"]
        other = ri.record_verification(other, oid, "inconclusive", "Fixture source cannot distinguish alternatives", "Fixture reviewer")
        self.assertEqual(ri.hypothesis_assessment(other, oid), "inconclusive")

    def test_closure_requires_verification_and_impact(self):
        state, hid = self.case()
        with self.assertRaises(ValueError):
            ri.close_investigation(state, "explained", "Fixture reason", "Fixture reviewer")
        state = ri.record_verification(state, hid, "supports", "Fixture evidence", "Fixture reviewer")
        with self.assertRaises(ValueError):
            ri.close_investigation(state, "explained", "Fixture reason", "Fixture reviewer")
        state = ri.record_impact(state, "Fixture limited impact", "Fixture scope", "Fixture reviewer")
        closed = ri.close_investigation(state, "explained", "Fixture evidence explains this scope", "Fixture reviewer")
        self.assertEqual(closed["status"], "closed")
        self.assertEqual(state["status"], "open")
        self.assertEqual(closed["hypotheses"][hid]["cause_status"], "candidate")

    def test_limited_closure_needs_explicit_limitations(self):
        state, hid = self.case()
        state = ri.record_verification(state, hid, "inconclusive", "Fixture original remains unavailable", "Fixture reviewer")
        state = ri.record_impact(state, "Impact cannot be determined beyond fixture scope", "Fixture scope", "Fixture reviewer")
        with self.assertRaises(ValueError):
            ri.close_investigation(state, "limited", "Fixture reason", "Fixture reviewer")
        with self.assertRaises(ValueError):
            ri.close_investigation(state, "explained", "Fixture reason", "Fixture reviewer")
        with self.assertRaises(ValueError):
            ri.close_investigation(state, "corrected", "Fixture reason", "Fixture reviewer")
        closed = ri.close_investigation(state, "limited", "Missing evidence remains", "Fixture reviewer", limitations="Do not use for fixture release")
        self.assertEqual(closed["closure"]["limitations"], "Do not use for fixture release")

    def test_changed_dependencies_reopen_and_do_not_revive_on_restore(self):
        state, hid = self.supported()
        state = ri.choose_value(state, 0, "Explicit fixture zero", "Fixture reviewer")
        closed = ri.close_investigation(state, "explained", "Fixture conclusion", "Fixture reviewer")
        snapshot = deepcopy(closed)
        changed = ri.update_dependencies(closed, {"method": {"revision": "fixture-next"}}, "Fixture method changed")
        self.assertEqual(closed, snapshot)
        self.assertEqual(changed["status"], "open")
        self.assertTrue(changed["value_choice"]["stale"])
        self.assertTrue(changed["impact"]["stale"])
        self.assertTrue(all(v["stale"] for v in changed["verifications"]))
        self.assertEqual(len(changed["closure_history"]), 1)
        restored = ri.update_dependencies(changed, {}, "Restore fixture inputs")
        self.assertEqual(ri.hypothesis_assessment(restored, hid), "untested")
        with self.assertRaises(ValueError):
            ri.close_investigation(restored, "explained", "Fixture reason", "Fixture reviewer")

    def test_new_verification_reopens_and_requires_impact_reassessment(self):
        state, hid = self.supported()
        state = ri.close_investigation(state, "corrected", "Fixture correction verified", "Fixture reviewer")
        reopened = ri.record_verification(state, hid, "refutes", "New fixture evidence challenges the explanation", "Fixture reviewer")
        self.assertEqual(reopened["status"], "open")
        self.assertTrue(reopened["impact"]["stale"])
        with self.assertRaises(ValueError):
            ri.close_investigation(reopened, "corrected", "Fixture reason", "Fixture reviewer")

    def test_value_selection_leaves_closed_disposition_unchanged(self):
        state, _ = self.supported()
        state = ri.close_investigation(state, "explained", "Fixture conclusion", "Fixture reviewer")
        closure = deepcopy(state["closure"])
        chosen = ri.choose_value(state, "Another fixture candidate", "Independent value decision", "Fixture reviewer")
        self.assertEqual(chosen["status"], "closed")
        self.assertEqual(chosen["closure"], closure)

    def test_required_fields_and_foreign_hypothesis_are_rejected(self):
        state, hid = self.case()
        bad_calls = [lambda: ri.record_verification(state, hid, "supports", "", "Fixture reviewer"),
                     lambda: ri.record_verification(state, hid, "supports", "Fixture evidence", ""),
                     lambda: ri.record_verification(state, "foreign", "supports", "Fixture evidence", "Fixture reviewer"),
                     lambda: ri.record_impact(state, "Fixture assessment", "", "Fixture reviewer"),
                     lambda: ri.choose_value(state, float("nan"), "Fixture reason", "Fixture reviewer"),
                     lambda: ri.choose_value(state, "", "Fixture reason", "Fixture reviewer")]
        for call in bad_calls:
            with self.assertRaises(ValueError):call()

    def test_import_rejects_invalid_or_inconsistent_closure(self):
        state, _ = self.supported()
        invalid = deepcopy(state)
        invalid["status"] = "closed"
        with self.assertRaises(ValueError):ri.import_json(json.dumps(invalid))
        closed = ri.close_investigation(state, "explained", "Fixture conclusion", "Fixture reviewer")
        closed["dependencies"] = {"untracked": "edit"}
        with self.assertRaises(ValueError):ri.import_json(json.dumps(closed))
        for payload in ['{"schema":1,"schema":1}', '{"value":NaN}', '[]']:
            with self.assertRaises(ValueError):ri.import_json(payload)

    def test_json_roundtrip_rejects_non_json_dependency_shapes(self):
        state, _ = self.case()
        for inputs in ({1: "not a JSON text key"}, {"nested": ("tuple",)}, {"nested": {"number": float("inf")}}):
            with self.assertRaises(ValueError):ri.update_dependencies(state, inputs)
        state = ri.update_dependencies(state, {"fixture": {"labels": ["one", "two"], "flag": True, "missing": None}})
        self.assertEqual(ri.import_json(ri.export_json(state)), state)

    def test_import_requires_complete_schema(self):
        state, _ = self.case()
        for field in ("impact", "value_choice", "closure", "last_saved"):
            invalid = deepcopy(state)
            del invalid[field]
            with self.assertRaises(ValueError):ri.import_json(json.dumps(invalid))
        invalid = deepcopy(state)
        invalid["schema"] = True
        with self.assertRaises(ValueError):ri.validate_state(invalid)


if __name__ == "__main__":
    unittest.main(verbosity=2)
