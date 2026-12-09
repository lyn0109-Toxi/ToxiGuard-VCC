"""Synthetic, standard-library checks for human-readable review memos."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import review_investigations as ri
from review_report import review_text


def fixture():
    data = {"name": "Synthetic review case", "stories": []}
    state = {"case_name": data["name"], "case_fingerprint": "internal-case-token", "investigations": {}}
    for kind in ("formulation", "impurities", "preparation", "stability"):
        sid = "fixture_" + kind
        story = {"id": sid, "title": "Fixture " + kind, "subtitle": "Synthetic scope only",
                 "facts": [{"label": "Source wording", "value": "  ND · 원문 표기\n<0.70 fixture-unit  ", "source_id": "F01", "location": "Fixture section A"}],
                 "hypotheses": [{"title": "Copied wording", "mechanism": "A retained fragment may differ from execution.", "expected_evidence": "Executed worksheet"}],
                 "impact": {"next_action": "Request the executed fixture record."}}
        row = ri.new_investigation(sid, story["title"], "private issue identity")
        row = ri.add_hypothesis(row, **story["hypotheses"][0])
        data["stories"].append(story)
        state["investigations"][sid] = row
    return data, state


class ReviewReportChecks(unittest.TestCase):
    def test_all_topics_readable_and_internal_fields_excluded(self):
        data, state = fixture()
        memo = review_text(data, state)
        for story in data["stories"]:
            self.assertIn(story["title"], memo)
        self.assertIn("검토 범위: 전체 4개 주제", memo)
        self.assertIn("원문 사실", memo)
        self.assertIn("현재 검증 기록 없음 · 원인 미확정", memo)
        for secret in ("internal-case-token", "private issue identity", "dependency_fingerprint", "cause_status", "history", "build", "last_saved"):
            self.assertNotIn(secret, memo)
        for row in state["investigations"].values():
            for secret in (row["id"], row["dependency_fingerprint"], *row["hypotheses"]):
                self.assertNotIn(secret, memo)
        self.assertNotIn("{'", memo)

    def test_selected_topic_and_unknown_selection(self):
        data, state = fixture()
        memo = review_text(data, state, story_id="fixture_impurities")
        self.assertIn("Fixture impurities", memo)
        self.assertNotIn("Fixture formulation", memo)
        self.assertNotIn("Fixture preparation", memo)
        self.assertIn("검토 범위: 선택한 1개 주제", memo)
        with self.assertRaises(ValueError):
            review_text(data, state, story_id="foreign-topic")

    def test_original_unicode_blank_dash_and_zero_are_preserved(self):
        data, state = fixture()
        data["stories"][0]["facts"] += [
            {"label": "Blank", "value": "", "source_id": None, "location": None},
            {"label": "Dash", "value": "-", "source_id": "F02", "location": "Fixture row B"},
            {"label": "Explicit numeric zero", "value": 0, "source_id": "F02", "location": "Fixture row C"},
            {"label": "Qualitative", "value": "Conforms (qualitative only)", "source_id": "F02", "location": "Fixture row D"},
        ]
        memo = review_text(data, state, "en", "fixture_formulation")
        self.assertIn(data["stories"][0]["facts"][0]["value"], memo)
        self.assertIn("Original wording: Blank · no reported value", memo)
        self.assertIn("Original wording: -\n", memo)
        self.assertIn("Original wording: 0\n", memo)
        self.assertIn("Conforms (qualitative only)", memo)
        self.assertIn("F01 · Fixture section A", memo)
        self.assertEqual(memo.encode("utf-8").decode("utf-8"), memo)

    def test_generated_labels_are_bilingual_and_original_text_is_not_translated(self):
        data, state = fixture()
        for lang, title, status, next_action in (("ko", "ToxiGuard VCC 검토 메모", "열린 조사", "다음 조치"),
                                                 ("en", "ToxiGuard VCC review memo", "Open investigation", "Next action")):
            memo = review_text(data, state, lang)
            self.assertIn(title, memo)
            self.assertIn(status, memo)
            self.assertIn(next_action, memo)
            self.assertIn("ND · 원문 표기", memo)
        with self.assertRaises(ValueError):
            review_text(data, state, "unknown-language")

    def test_verification_outcomes_and_metadata_do_not_confirm_a_cause(self):
        data, state = fixture()
        sid = "fixture_formulation"
        row = state["investigations"][sid]
        hid = next(iter(row["hypotheses"]))
        for outcome in ("supports", "refutes", "inconclusive"):
            row = ri.record_verification(row, hid, outcome, "Fixture evidence " + outcome, "Fixture reviewer")
        state["investigations"][sid] = row
        memo = review_text(data, state, "en", sid)
        self.assertIn("Supporting and refuting evidence coexist · cause unconfirmed", memo)
        self.assertIn("Supports the hypothesis", memo)
        self.assertIn("Refutes the hypothesis", memo)
        self.assertIn("Inconclusive · further checking needed", memo)
        self.assertIn("3 current / 0 requiring recheck", memo)
        for record in row["verifications"]:
            self.assertIn(record["evidence"], memo)
            self.assertIn(record["reviewer"], memo)
            self.assertIn(record["at"], memo)
            self.assertNotIn(record["id"], memo)
        self.assertIn("No current closure recorded", memo)
        self.assertEqual(row["hypotheses"][hid]["cause_status"], "candidate")

    def test_stale_verification_choice_and_impact_are_explicit(self):
        data, state = fixture()
        sid = "fixture_formulation"
        row = state["investigations"][sid]
        hid = next(iter(row["hypotheses"]))
        row = ri.record_verification(row, hid, "supports", "Fixture old evidence", "Fixture reviewer")
        row = ri.record_impact(row, "Fixture old impact", "Fixture batch scope", "Fixture reviewer")
        row = ri.choose_value(row, "Fixture temporary value", "Fixture source basis", "Fixture reviewer")
        row = ri.close_investigation(row, "explained", "Fixture scoped explanation", "Fixture reviewer")
        row = ri.update_dependencies(row, {"source_version": "fixture-next"})
        state["investigations"][sid] = row
        memo = review_text(data, state, "en", sid)
        self.assertIn("Investigation status: Open investigation", memo)
        self.assertIn("0 current / 1 requiring recheck", memo)
        self.assertEqual(memo.count("Recheck required · previous evidence"), 3)
        self.assertIn("No current verification · cause unconfirmed", memo)
        self.assertIn("Reopened after a previous closure · no current closure", memo)
        self.assertIn("Fixture old evidence", memo)
        self.assertIn("Fixture old impact", memo)
        self.assertNotIn("Disposition: Closed", memo)

    def test_same_title_hypotheses_keep_verification_links_without_ids(self):
        data, state = fixture()
        sid = "fixture_formulation"
        row = state["investigations"][sid]
        row = ri.add_hypothesis(row, "Copied wording", "A different synthetic mechanism", "A separate fixture record")
        hid = row["last_saved"]["id"]
        row = ri.record_verification(row, hid, "refutes", "Fixture evidence for the second candidate", "Fixture reviewer")
        state["investigations"][sid] = row
        memo = review_text(data, state, "en", sid)
        self.assertIn("Hypothesis checked: 2) Copied wording", memo)
        self.assertIn("A different synthetic mechanism", memo)
        self.assertNotIn(hid, memo)

    def test_nonprovisional_zero_is_a_value_record_not_closure(self):
        data, state = fixture()
        sid = "fixture_formulation"
        state["investigations"][sid] = ri.choose_value(state["investigations"][sid], 0, "Explicit fixture zero", "Fixture reviewer", provisional=False)
        memo = review_text(data, state, "en", sid)
        self.assertIn("Final selection recorded · non-provisional", memo)
        self.assertIn("Selected value: 0\n", memo)
        self.assertIn("Investigation status: Open investigation", memo)
        self.assertIn("No current closure recorded", memo)
        self.assertIn("does not determine a confirmed cause, QA approval or release suitability", memo)

    def test_limited_closure_shows_scope_reason_and_restrictions(self):
        data, state = fixture()
        sid = "fixture_formulation"
        row = state["investigations"][sid]
        hid = next(iter(row["hypotheses"]))
        row = ri.record_verification(row, hid, "inconclusive", "Fixture execution evidence is unavailable", "Fixture reviewer")
        row = ri.record_impact(row, "Fixture impact cannot be resolved", "Synthetic document scope only", "Fixture reviewer")
        row = ri.close_investigation(row, "limited", "Fixture evidence remains incomplete", "Fixture reviewer", limitations="Do not use for any fixture batch disposition.")
        state["investigations"][sid] = row
        memo = review_text(data, state, "en", sid)
        self.assertIn("Investigation status: Closure recorded", memo)
        self.assertIn("Closed with limitations and use restrictions", memo)
        self.assertIn(row["closure"]["reason"], memo)
        self.assertIn(row["closure"]["limitations"], memo)
        self.assertIn(row["impact"]["scope"], memo)
        self.assertIn("Inconclusive evidence · cause unconfirmed", memo)

    def test_empty_or_unrecorded_content_is_not_filled_with_claims(self):
        self.assertIn("연결된 검토 주제가 없습니다.", review_text({}, {}))
        data, _ = fixture()
        data["stories"][0]["impact"] = {}
        memo = review_text(data, {}, story_id="fixture_formulation")
        self.assertIn("조사 상태: 미기록", memo)
        self.assertIn("검증 기록 미기록", memo)
        self.assertIn("영향평가 미기록", memo)
        self.assertIn("자료에 제시된 조치: 미기록", memo)
        self.assertIn("값 선택 미기록", memo)

    def test_invalid_core_record_or_identity_is_rejected(self):
        data, state = fixture()
        sid = "fixture_formulation"
        state["investigations"][sid]["status"] = "closed"
        with self.assertRaises(ValueError):
            review_text(data, state)
        data, state = fixture()
        state["investigations"][sid]["issue_id"] = "foreign-topic"
        with self.assertRaises(ValueError):
            review_text(data, state)

    def test_different_case_or_version_cannot_mix_facts_and_records(self):
        data, state = fixture()
        wrong_case = deepcopy(data)
        wrong_case["name"] = "Another synthetic case with matching topic keys"
        with self.assertRaises(ValueError):
            review_text(wrong_case, state)
        data["case_fingerprint"] = state["case_fingerprint"]
        self.assertIn(data["name"], review_text(data, state))
        data["case_fingerprint"] = "different-case-version"
        with self.assertRaises(ValueError):
            review_text(data, state)

    def test_generation_does_not_mutate_case_or_investigations(self):
        data, state = fixture()
        before = deepcopy((data, state))
        review_text(data, state)
        review_text(data, state, "en", "fixture_stability")
        self.assertEqual((data, state), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
