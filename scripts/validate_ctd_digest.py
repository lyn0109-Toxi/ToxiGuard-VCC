"""Synthetic display-digest checks; unchanged source evidence stays separate."""
from copy import deepcopy
from html import escape
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_digest import build_section_digest, MAX_FACTS
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics


def section(text, **overrides):
    return {"id": "fixture-section", "code": "3.2.P.5.1", "title": "Specification", "kind": "content", "evidence_status": "body_located",
            "text": text, "location": "Fixture page 4", "source_ref": {"format": "pdf", "page": 4}, **overrides}


def metric(result, comparison="unassessed", **overrides):
    return {"section_id": "fixture-section", "test": "Assay", "result": result, "comparison": comparison, "unit": "%", "basis": "dry",
            "batch": "SYN-001", "location": "Fixture table row 2", "source_ref": {"table": 1, "row": 2}, **overrides}


class CTDDigestChecks(unittest.TestCase):
    def test_whole_source_sentences_and_extracts_are_not_default_copy(self):
        secret = "A uniquely worded source sentence must remain solely inside the original evidence drawer."
        source = section("3.2.P.5.1 Specification\n" + secret + "\nAssay acceptance criteria are discussed in the original dossier.", summary=[secret], summary_evidence=[{"text": secret, "location": "p4"}])
        digest = build_section_digest(source, [])
        encoded = json.dumps(digest, ensure_ascii=False)
        self.assertNotIn(secret, encoded)
        self.assertNotIn(source["summary_evidence"][0]["text"], encoded)
        self.assertIn("규격", digest["title"])
        self.assertTrue(digest["overview"])
        self.assertTrue(digest["points"])
        self.assertNotIn("summary", digest)

    def test_labelled_atomic_conditions_and_identifiers_have_sources(self):
        source = section("Storage conditions: 25 °C / 60% RH\nShelf life: 24 months\nRetest period: 12 months\nBatch no: SYN-001\nMethod ID: HPLC-001\nMethod version: 1.2")
        digest = build_section_digest(source, [])
        facts = {fact["kind"]: fact for fact in digest["facts"]}
        for key, value in {"storage": "25 °C / 60% RH", "shelf_life": "24 months", "retest": "12 months", "batch": "SYN-001", "method_id": "HPLC-001", "method_version": "1.2"}.items():
            self.assertEqual(facts[key]["value"], value)
            self.assertEqual(facts[key]["source_ref"], {"format": "pdf", "page": 4})
        self.assertEqual(digest["signals"]["results"], 0)

    def test_method_version_preparation_and_rs_value_do_not_become_results(self):
        source = section("Method version: 1.2\nSample amount: 100 mg\nStandard potency: 99.5%\nAcceptance criterion: 98–102%")
        digest = build_section_digest(source, [])
        self.assertEqual({key: digest["signals"][key] for key in ("results", "within", "outside", "unassessed")}, {"results": 0, "within": 0, "outside": 0, "unassessed": 0})
        kinds = {fact["kind"] for fact in digest["facts"]}
        self.assertIn("method_version", kinds)
        self.assertIn("reference_potency", kinds)
        self.assertNotIn("reported_result", kinds)

    def test_comparison_counts_come_only_from_same_section_metrics(self):
        source = section("The result and criterion are discussed without a machine-readable numeric table.")
        rows = [metric("99.2", "within"), metric("103.0", "outside"), metric("ND"), metric("50", "outside", section_id="another-section")]
        digest = build_section_digest(source, rows)
        self.assertEqual(digest["signals"]["results"], 3)
        self.assertEqual(digest["signals"]["within"], 1)
        self.assertEqual(digest["signals"]["outside"], 1)
        self.assertEqual(digest["signals"]["unassessed"], 1)
        self.assertNotIn("50", [fact["value"] for fact in digest["facts"]])

    def test_zero_nd_dash_blank_and_censored_results_stay_distinct(self):
        for raw, kind in (("0", "reported_result"), ("ND", "censored_result"), ("BDL", "censored_result"), ("<0.1%", "censored_result"),
                          ("≤0.1%", "censored_result"), (">0.1%", "censored_result"), ("-", "unspecified_result"), ("", "missing_result")):
            with self.subTest(raw=raw):
                digest = build_section_digest(section("Reported test results are listed in the source table."), [metric(raw)])
                fact = digest["facts"][0]
                self.assertEqual(fact["kind"], kind)
                self.assertEqual(fact["value"], raw if raw else "공란")
                self.assertEqual(digest["signals"]["within"], 0)
                self.assertEqual(digest["signals"]["unassessed"], 1)

    def test_result_labels_keep_short_test_batch_unit_and_basis_context(self):
        digest = build_section_digest(section("Impurity test results are reported."), [metric("0.08", "within", test="Impurity A"), metric("ND", test="Impurity B")])
        labels = [fact["label"] for fact in digest["facts"]]
        self.assertNotEqual(labels[0], labels[1])
        self.assertIn("Impurity A", labels[0])
        self.assertIn("Impurity B", labels[1])
        self.assertTrue(all("SYN-001" in label and "%" in label and "건조물 기준" in label for label in labels))
        self.assertEqual([fact["value"] for fact in digest["facts"]], ["0.08", "ND"])

    def test_negations_and_missing_mentions_do_not_become_absence_or_pass(self):
        source = section("No significant change was observed.\nAdditional testing is not required.\nNo stability data are missing.")
        self.assertEqual(build_section_digest(source, [])["signals"]["missing_mentions"], 0)
        historical = section("Long-term data were not submitted initially but were provided in the updated dossier.")
        digest = build_section_digest(historical, [])
        self.assertEqual(digest["signals"]["missing_mentions"], 1)
        self.assertTrue(any("현재 보완 상태" in point for point in digest["points"]))
        self.assertNotIn(historical["text"], str(digest))
        self.assertEqual(digest["signals"]["outside"], 0)

    def test_qualitative_negative_result_is_preserved_without_numeric_comparison(self):
        digest = build_section_digest(section("Microbiological test results are reported."), [metric("No growth")])
        self.assertEqual(digest["facts"][0]["value"], "No growth")
        self.assertEqual(digest["facts"][0]["kind"], "qualitative_result")
        self.assertEqual(digest["signals"]["within"], 0)

    def test_toc_heading_and_cross_reference_do_not_promote_metrics(self):
        for changes, expected in (({"kind": "toc", "evidence_status": "toc_only"}, "목차"),
                                  ({"evidence_status": "heading_only"}, "제목"), ({"evidence_status": "cross_reference_only"}, "참조")):
            with self.subTest(changes=changes):
                digest = build_section_digest(section("Storage: 25 °C\nAssay result 99.2%", **changes), [metric("99.2", "within")])
                self.assertIn(expected, digest["status_label"])
                self.assertEqual(digest["facts"], [])
                self.assertEqual(digest["signals"]["results"], 0)
                self.assertEqual(digest["topics"], [])

    def test_unclassified_body_has_a_useful_digest_without_a_completion_claim(self):
        digest = build_section_digest(section("Manufacturing process controls and stability storage are described.", code="", kind="unclassified", evidence_status="unclassified"), [])
        self.assertIn("미분류", digest["status_label"])
        self.assertIn("분류 미확정", digest["coverage_label"])
        self.assertTrue(digest["topics"])
        self.assertTrue(digest["overview"])
        self.assertTrue(digest["points"])

    def test_empty_body_has_an_explicit_summary_limit(self):
        digest = build_section_digest(section("", title="Analytical method validation"), [])
        self.assertIn("근거 부족", digest["status_label"])
        self.assertIn("근거가 부족", digest["overview"])
        self.assertEqual(digest["facts"], [])

    def test_partial_row_is_not_displayed_as_a_complete_result(self):
        source = section("3.2.P.5.1 Specification\nResult incomplete", limited=True,
                         line_sources=[{"text": "Method ID: SYN-LC", "location": "row 1", "complete": True}, {"text": "Storage: 9", "location": "row 2", "complete": False, "trailing_line_incomplete": True}])
        digest = build_section_digest(source, [metric("9", reason="truncated_source_row", evidence_ref={"row_complete": False})])
        self.assertIn("부분", digest["status_label"])
        self.assertNotIn("9", [fact["value"] for fact in digest["facts"]])
        self.assertIn("불완전한 표기", [fact["value"] for fact in digest["facts"]])
        self.assertEqual(digest["signals"]["unassessed"], 1)

    def test_summary_evidence_can_inform_topics_but_is_not_repeated_as_copy(self):
        sentence = "Storage conditions and stability testing are discussed in this selected source line."
        digest = build_section_digest(section("", summary_evidence=[{"text": sentence, "location": "p8", "source_ref": {"page": 8}}]), [])
        self.assertTrue(digest["topics"])
        self.assertIn("부분", digest["status_label"])
        self.assertNotIn(sentence, str(digest))

    def test_html_markdown_and_free_sentences_are_not_display_facts(self):
        source = section("Method ID: <script>alert(1)</script>\nBatch: ![image](https://example.invalid/a.png)\nStorage: A complete free-text sentence that must remain hidden.",
                         title="<img src=x onerror=alert(1)>", code="<script>")
        digest = build_section_digest(source, [metric("99", test="![link](https://example.invalid/x)", unit="<script>")])
        self.assertFalse(digest["facts"] and any(fact["kind"] in {"method_id", "batch", "storage"} for fact in digest["facts"]))
        encoded = json.dumps(digest, ensure_ascii=False)
        for fragment in ("<script>", "<img", "![", "https://example.invalid", "complete free-text sentence"):
            self.assertNotIn(fragment, encoded)
        # Plain numeric qualifiers stay literal in the model and are escaped by
        # the final renderer, rather than being changed to numeric zero.
        fact = build_section_digest(section("Reported result."), [metric("<0.1%")])["facts"][0]
        self.assertEqual(fact["value"], "<0.1%")
        self.assertEqual(escape(fact["value"]), "&lt;0.1%")

    def test_source_unit_count_is_blocks_not_independent_runs(self):
        source = section("Batch evidence.", source_units=[{"text": "Batch SYN-001", "source_ref": {"page": 1}}, {"text": "Results table", "source_ref": {"page": 2}}])
        digest = build_section_digest(source, [metric("99.1", "within"), metric("99.2", "within")])
        self.assertEqual(digest["signals"]["source_units"], 2)
        self.assertNotIn("runs", digest["signals"])

    def test_bilingual_generated_labels_and_bounds(self):
        for lang, word in (("ko", "본문"), ("en", "Body")):
            digest = build_section_digest(section("Storage: 25 °C\nShelf life: 24 months"), [metric(str(index)) for index in range(30)], lang)
            self.assertIn(word, digest["status_label"])
            self.assertLessEqual(len(digest["facts"]), MAX_FACTS)
            self.assertLessEqual(len(digest["points"]), 4)
            self.assertEqual(digest["signals"]["results"], 30)

    def test_real_core_and_metric_integration_preserves_original_evidence(self):
        documents = [{"file_id": "fixture-document", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"location": "page 3", "source_ref": {"page": 3},
                     "text": "3.2.P.5.1 Specifications\nTest|Acceptance criteria|Result\nAssay (dry basis, %)|98–102|99.4\nImpurity (dry basis, %)|≤1|ND"}]}}]
        report = build_ctd_review(documents)
        metrics = extract_ctd_metrics(report["sections"])
        before = deepcopy((report, metrics))
        digest = build_section_digest(report["sections"][0], metrics)
        self.assertEqual((report, metrics), before)
        self.assertEqual((digest["signals"]["within"], digest["signals"]["unassessed"]), (1, 1))
        self.assertEqual(json.loads(json.dumps(digest, ensure_ascii=False)), digest)
        self.assertNotIn("Test|Acceptance criteria|Result", str(digest))

    def test_invalid_inputs_are_rejected(self):
        for action in (lambda: build_section_digest([], []), lambda: build_section_digest({}, {}), lambda: build_section_digest({}, [], "invalid")):
            with self.assertRaises(ValueError):
                action()

    def test_digest_own_bounds_are_not_presented_as_full_input_coverage(self):
        digest = build_section_digest(section("Storage: 25 °C\n" + "Synthetic prose.\n" * 4000), [])
        self.assertIn("표시 범위 제한", digest["status_label"])
        self.assertIn("일부", digest["coverage_label"])
        self.assertLessEqual(len(digest["facts"]), MAX_FACTS)


if __name__ == "__main__":
    unittest.main(verbosity=2)
