"""Synthetic, stdlib-only checks for conservative issue/evidence extraction."""
from copy import deepcopy
from pathlib import Path
import io
import json
import sys
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_resolution import MAX_ISSUES, MAX_PHRASE, extract_resolution_insights


def section(text, **updates):
    record = {"id": "s1", "code": "3.2.P.5.4", "document_id": "d1", "document_name": "Synthetic dossier.txt",
              "kind": "content", "evidence_status": "body_located", "location": "p1", "source_ref": {"format": "pdf", "page": 1},
              "text": text, "source_units": [{"text": text, "offset": 0, "location": "p1", "source_ref": {"format": "pdf", "page": 1}}]}
    record.update(updates)
    return record


def issues(text, **updates):
    return extract_resolution_insights([section(text, **updates)])["issues"]


class ResolutionExtraction(unittest.TestCase):
    def test_two_labelled_issues_keep_causes_and_actions_separate(self):
        rows = issues("Issue: impurity variation\nCause: suspected oxidation\nMitigation: proposed oxygen control\n"
                      "Issue: reporting mismatch\nCause: different rounding rules\nAction: compare original worksheets\n")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["cause"], "suspected oxidation")
        self.assertEqual(rows[0]["action"], "proposed oxygen control")
        self.assertEqual(rows[1]["cause"], "different rounding rules")
        self.assertEqual(rows[1]["action"], "compare original worksheets")
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])

    def test_same_line_labels_and_suspected_cause_are_not_confirmed(self):
        row = issues("Issue: assay spread Cause suspected: matrix effect Mitigation: planned dilution check Supporting evidence: not provided Outcome: pending")[0]
        self.assertEqual(row["cause"], "matrix effect")
        self.assertEqual(row["cause_status"], "suspected")
        self.assertEqual(row["status"], "proposed")
        self.assertEqual(row["proof_status"], "unverified")

    def test_planned_and_in_progress_are_distinct_from_completion(self):
        for action, expected in (("proposed repeat study", "proposed"), ("repeat study ongoing", "in_progress"), ("repeat study completed", "unverified")):
            with self.subTest(action=action):
                row = issues(f"Issue: variability\nAction: {action}\nStatus: open")[0]
                self.assertEqual(row["status"], expected)
                self.assertEqual(row["proof_status"], "unverified")

    def test_reference_only_report_never_proves_evidence(self):
        for evidence in ("See Report VAL-001", "VAL-001", "Refer to section 4.2.3.2", "validation-summary.pdf"):
            with self.subTest(evidence=evidence):
                row = issues(f"Issue: missing qualification\nAction: study completed\nSupporting evidence: {evidence}\nOutcome: resolved\nStatus: completed")[0]
                self.assertEqual(row["evidence_type"], "reference_only", row)
                self.assertEqual(row["status"], "unverified", row)
                self.assertEqual(row["proof_status"], "unverified")
                self.assertTrue(row["links"])

    def test_reported_findings_are_not_verified_resolution(self):
        row = issues("Issue: repeatability\nAction: repeat study completed\nSupporting evidence: Report VAL-002; measured RSD 0.7%\nOutcome: results reported within criteria\nStatus: completed")[0]
        self.assertEqual((row["status"], row["evidence_type"], row["proof_status"]), ("evidence_reported", "reported", "unverified"))
        self.assertEqual(row["outcome_status"], "reported")
        self.assertIn({"label": "VAL-002", "target": "VAL-002", "kind": "document"}, row["links"])

    def test_negation_and_no_issue_do_not_become_resolution(self):
        self.assertEqual(issues("Issue: No issues identified\nAction: none"), [])
        row = issues("Issue: missing validation\nAction: not provided\nEvidence: no supporting data available\nOutcome: not resolved\nStatus: not completed")[0]
        self.assertEqual(row["status"], "not_provided")
        self.assertEqual(row["evidence_type"], "not_provided")
        self.assertEqual(row["proof_status"], "unverified")
        self.assertIn("not resolved", row["outcome"])

    def test_toc_heading_and_cross_reference_only_have_no_records(self):
        text = "Issue: repeatability\nAction: completed\nEvidence: measured RSD 0.5%"
        for status in ("toc_only", "heading_only", "cross_reference_only", "heading_or_reference_only"):
            with self.subTest(status=status):
                self.assertEqual(issues(text, evidence_status=status), [])
        self.assertEqual(issues(text, kind="toc"), [])

    def test_clipped_block_and_table_rows_are_not_promoted(self):
        text = "Issue: impurity\nAction: all tests conform"
        s = section(text)
        s["source_units"][0].update(truncated=True, trailing_line_incomplete=True)
        result = extract_resolution_insights([s])
        self.assertEqual(result["issues"], [])
        self.assertIn("incomplete_source_rows_excluded", result["limitations"])
        table = "Issue\tCause\tAction\tEvidence\tOutcome\tStatus\nvariation\tunknown\tcompleted\tmeasured RSD 0.4%\twithin limits\tcompleted"
        s = section(table)
        s["source_units"][0].update(truncated=True, trailing_line_incomplete=True)
        self.assertEqual(extract_resolution_insights([s])["issues"], [])

    def test_complete_earlier_row_survives_partial_later_row(self):
        text = "Issue\tCause\tAction\tEvidence\tOutcome\tStatus\nvariation\tunknown\tplanned study\tnot provided\tpending\tproposed\nlate issue\tunknown\tcompleted\tmeasured 1"
        s = section(text)
        s["source_units"][0].update(truncated=True, trailing_line_incomplete=True)
        rows = extract_resolution_insights([s])["issues"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["issue"], rows[0]["status"]), ("variation", "proposed"))

    def test_actual_table_row_and_header_provenance(self):
        header = "Issue\tCause\tAction\tEvidence\tOutcome\tStatus"
        data = "variation\tsuspected oxidation\tplanned study\tReport TOX-001\tpending\tproposed"
        s = section(header + "\n" + data)
        s["source_units"] = [
            {"offset": 0, "text": header, "location": "table 2 row 1", "source_ref": {"format": "docx", "table": 2, "row": 1}},
            {"offset": len(header) + 1, "text": data, "location": "table 2 row 2", "source_ref": {"format": "docx", "table": 2, "row": 2}},
        ]
        row = extract_resolution_insights([s])["issues"][0]
        self.assertEqual(row["source_ref"]["row"], 2)
        self.assertEqual(row["header_source_ref"]["row"], 1)
        self.assertEqual(row["location"], "table 2 row 2")
        self.assertEqual(row["evidence_ref"]["format"], "table_row")
        self.assertEqual(row["excerpt"], header + "\n" + data)

    def test_foreign_table_is_not_paired_and_issue_anchor_crosses_units(self):
        header = "Issue\tAction\tEvidence"
        data = "variation\tcompleted\tmeasured RSD 0.5%"
        s = section(header + "\n" + data)
        s["source_units"] = [
            {"text": header, "source_ref": {"format": "docx", "table": 1, "row": 1}},
            {"text": data, "source_ref": {"format": "docx", "table": 2, "row": 2}},
        ]
        self.assertEqual(extract_resolution_insights([s])["issues"], [])
        s["source_units"] = [{"text": "Issue: variability", "location": "p1"}, {"text": "Cause: equipment\nAction: replace column", "location": "p2"}]
        row = extract_resolution_insights([s])["issues"][0]
        self.assertEqual(row["action"], "replace column")
        self.assertEqual(row["cause"], "equipment")
        self.assertEqual(row["field_sources"]["issue"][0]["location"], "p1")
        self.assertEqual(row["field_sources"]["action"][0]["location"], "p2")

    def test_unrelated_prose_and_new_issues_break_pairing(self):
        rows = issues("Issue: variability\nThis paragraph discusses an unrelated packaging topic.\nAction: replace closure\nIssue: precision\nCause: suspected matrix\nAction: planned study")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["action"], "")
        self.assertEqual(rows[1]["action"], "planned study")
        result = extract_resolution_insights([section("Issue: variability\nAction: one\nAction: two")])
        self.assertEqual(result["issues"], [])
        self.assertIn("ambiguous_repeated_labels_excluded", result["limitations"])

    def test_korean_labels_and_plain_html_are_inert(self):
        row = issues('문제: 함량 차이\n추정원인: 매트릭스 영향\n보완전략: 추가 시험 예정\n보완근거: 미제공\n결과: 미해결')[0]
        self.assertEqual(row["cause_status"], "suspected")
        self.assertEqual(row["status"], "unverified")
        attack = '<img src="https://example.invalid/pixel" onerror="alert(1)">'
        row = issues(f"Issue: {attack}\nAction: proposed review")[0]
        self.assertEqual(row["issue"], attack)
        self.assertEqual(row["proof_status"], "unverified")
        self.assertIn(attack, row["excerpt"])

    def test_bounds_determinism_and_input_immutability(self):
        text = "\n".join(f"Issue: synthetic item {i}\nAction: planned evidence request" for i in range(70))
        s = section(text)
        original = deepcopy(s)
        a = extract_resolution_insights([s]); b = extract_resolution_insights([s])
        self.assertEqual(len(a["issues"]), MAX_ISSUES)
        self.assertEqual(a, b)
        self.assertEqual(s, original)
        self.assertIn("issue_bound_reached", a["limitations"])
        row = issues("Issue: " + "long issue " * 100 + "\nAction: planned review")[0]
        self.assertLessEqual(len(row["issue"]), MAX_PHRASE)
        self.assertTrue(row["field_values_truncated"])
        json.dumps(a, allow_nan=False)

    def test_empty_invalid_and_no_io(self):
        result = extract_resolution_insights([])
        self.assertEqual(result["issues"], [])
        self.assertTrue(all(item["url"].startswith("https://database.ich.org/") for item in result["references"]))
        with self.assertRaises(ValueError):
            extract_resolution_insights({})
        with patch("builtins.open", side_effect=AssertionError("no I/O")), patch("socket.socket", side_effect=AssertionError("no network")), patch("subprocess.run", side_effect=AssertionError("no execution")):
            rows = issues("Issue: variability\nAction: proposed additional evidence\nEvidence: Report VAL-001")
            self.assertEqual(rows[0]["proof_status"], "unverified")

    def test_numeric_observation_is_not_a_section_citation(self):
        row = issues("Issue: variability\nEvidence: measured RSD 2.4%\nOutcome: reported within range")[0]
        self.assertEqual(row["links"], [])
        self.assertEqual(row["status"], "evidence_reported")

    def test_unverified_reported_data_and_unknown_cause_are_separate(self):
        row = issues("Issue: precision\nCause: root cause not determined after investigation\nAction: repeat study completed\nEvidence: measured RSD 0.7%; not verified\nOutcome: not resolved")[0]
        self.assertEqual(row["cause_status"], "not_provided")
        self.assertEqual(row["evidence_type"], "reported")
        self.assertEqual(row["status"], "unverified")
        self.assertEqual(row["proof_status"], "unverified")

    def test_precise_line_provenance_without_source_units(self):
        text = "Issue: variability\nCause: suspected matrix\nAction: planned dilution check"
        s = section(text)
        del s["source_units"]
        offset = 0
        s["line_sources"] = []
        for number, line in enumerate(text.splitlines(keepends=True), 1):
            s["line_sources"].append({"offset": offset, "text": line.rstrip("\n"), "complete": True,
                                      "location": f"paragraph 12 line {number}", "source_ref": {"format": "docx", "paragraph": 12, "line": number}})
            offset += len(line)
        row = extract_resolution_insights([s])["issues"][0]
        self.assertEqual(row["action"], "planned dilution check")
        self.assertEqual(row["source_ref"]["paragraph"], 12)
        self.assertEqual([span["source_ref"]["line"] for span in row["source_spans"]], [1, 2, 3])
        s["line_sources"][1]["source_ref"]["paragraph"] = 13
        s["line_sources"][2]["source_ref"]["paragraph"] = 14
        row = extract_resolution_insights([s])["issues"][0]
        self.assertEqual(row["action"], "planned dilution check")
        self.assertEqual(row["cause"], "suspected matrix")
        self.assertEqual(row["field_sources"]["cause"][0]["source_ref"]["paragraph"], 13)
        self.assertEqual(row["field_sources"]["action"][0]["source_ref"]["paragraph"], 14)

    def test_actual_txt_import_keeps_issue_anchor_and_field_origins(self):
        from document_insights import analyse_units
        from ctd_review import build_ctd_review
        text = "3.2.P.2 Pharmaceutical development\nIssue: variability\nCause: suspected oxidation\nAction: proposed oxygen control\nSupporting evidence: See validation-summary.pdf\nOutcome: pending\nIssue: precision\nCause: matrix effect\nAction: repeat study completed\nSupporting evidence: measured RSD 0.7%\nOutcome: results within criteria"
        result = analyse_units([{"text": line, "location": f"line {number}", "source_ref": {"format": "txt", "line": number}}
                                for number, line in enumerate(text.splitlines(), 1)])
        report = build_ctd_review([{"file_id": "d", "name": "fixture.txt", "content": b"fixture", "result": result}], "quality")
        rows = extract_resolution_insights(report["sections"])["issues"]
        self.assertEqual(len(rows), 2, rows)
        self.assertEqual(rows[0]["cause"], "suspected oxidation")
        self.assertEqual(rows[0]["action"], "proposed oxygen control")
        self.assertEqual(rows[0]["evidence_type"], "reference_only")
        self.assertEqual(rows[1]["status"], "evidence_reported")
        self.assertEqual(rows[0]["field_sources"]["cause"][0]["source_ref"]["line"], 3)
        self.assertEqual(rows[0]["field_sources"]["evidence"][0]["source_ref"]["line"], 5)
        self.assertIn({"label": "validation-summary.pdf", "target": "validation-summary.pdf", "kind": "document"}, rows[0]["links"])

    def test_cross_section_anchor_does_not_leak(self):
        one = section("Issue: variability")
        two = section("Cause: unrelated material\nAction: replace closure", id="s2", code="3.2.P.7")
        rows = extract_resolution_insights([one, two])["issues"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["cause"], "")
        self.assertEqual(rows[0]["action"], "")

    def test_actual_docx_paragraph_import_preserves_each_field_source(self):
        from document_insights import extract_document
        from ctd_review import build_ctd_review
        paragraphs = ["2.3 Quality Overall Summary", "Issue: repeatability", "Cause: suspected matrix effect",
                      "Action: proposed dilution study", "Supporting evidence: Report VAL-001", "Outcome: pending"]
        xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        xml += ''.join(f'<w:p><w:r><w:t>{text}</w:t></w:r></w:p>' for text in paragraphs)
        xml += '</w:body></w:document>'
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", xml)
        content = buffer.getvalue()
        extracted = extract_document("fixture.docx", content)
        self.assertEqual(extracted["status"], "ok", extracted)
        report = build_ctd_review([{"file_id": "docx-fixture", "name": "fixture.docx", "content": content, "result": extracted}], "quality")
        rows = extract_resolution_insights(report["sections"])["issues"]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0]["status"], "proposed")
        self.assertEqual(rows[0]["cause"], "suspected matrix effect")
        self.assertEqual(rows[0]["action"], "proposed dilution study")
        self.assertEqual(rows[0]["evidence_type"], "reference_only")
        self.assertEqual(rows[0]["field_sources"]["cause"][0]["source_ref"]["paragraph"], 3)
        self.assertEqual(rows[0]["field_sources"]["evidence"][0]["source_ref"]["paragraph"], 5)

    def test_same_paragraph_explicit_attribution_action_and_reference(self):
        text = "The impurity issue was attributed to moisture. This was addressed by protective packaging. Supporting evidence: VAL-01.pdf."
        row = issues(text)[0]
        self.assertEqual(row["issue"], "The impurity issue")
        self.assertEqual(row["cause"], "moisture")
        self.assertEqual(row["cause_status"], "reported")
        self.assertEqual(row["action"], "protective packaging")
        self.assertEqual((row["evidence_type"], row["status"], row["proof_status"]), ("reference_only", "unverified", "unverified"))
        self.assertEqual(row["action_effect"], "unverified")
        self.assertEqual(row["excerpt"], text)
        self.assertEqual(row["evidence_ref"]["format"], "same_block_narrative")
        for key in ("issue", "cause", "action", "evidence"):
            self.assertTrue(row["field_sources"][key])
        span = row["field_sources"]["cause"][0]
        self.assertEqual(text[span["text_start"]:span["text_end"]], "moisture")

    def test_narrative_suspected_cause_and_explicit_reported_result(self):
        text = "The variability problem was suspected due to matrix effects. It was mitigated by dilution. Supporting evidence: measured RSD 0.7%. Outcome: results within criteria."
        row = issues(text)[0]
        self.assertEqual(row["cause_status"], "suspected")
        self.assertEqual(row["status"], "evidence_reported")
        self.assertEqual(row["proof_status"], "unverified")
        self.assertEqual(row["action_effect"], "unverified")

    def test_negative_narrative_never_claims_action_effect_or_resolution(self):
        for action, tail in (("not addressed", ""), ("addressed", "The issue was not resolved."),
                             ("mitigated", "This failed to mitigate the issue.")):
            with self.subTest(action=action, tail=tail):
                text = f"The impurity issue was attributed to moisture. This was {action} by packaging. {tail}"
                row = issues(text)[0]
                self.assertEqual((row["status"], row["action_effect"], row["proof_status"]), ("unverified", "not_demonstrated", "unverified"))
                if action.startswith("not"):
                    self.assertIn("not addressed", row["action"])
                else:
                    self.assertEqual(row["outcome"], tail)

    def test_narrative_does_not_cross_units_paragraphs_or_other_issues(self):
        first = "The impurity issue was attributed to moisture."
        second = "This was addressed by protective packaging. Supporting evidence: VAL-01.pdf."
        s = section(first + "\n" + second)
        s["source_units"] = [{"text": first, "offset": 0, "location": "paragraph 1"},
                             {"text": second, "offset": len(first) + 1, "location": "paragraph 2"}]
        self.assertEqual(extract_resolution_insights([s])["issues"], [])
        self.assertEqual(issues(first + "\n\n" + second), [])
        self.assertEqual(issues(first + " An unrelated packaging problem was observed. " + second), [])
        self.assertEqual(issues(first + " The packaging challenge was addressed by a different strategy."), [])
        self.assertEqual(issues(first + " This was addressed by controls for another toxicity issue."), [])
        self.assertEqual(issues("For example, the impurity issue was attributed to moisture. This was addressed by packaging."), [])

    def test_clipped_narrative_and_incomplete_grammar_are_not_promoted(self):
        text = "The impurity issue was attributed to moisture. This was addressed by packaging. Supporting evidence: measured RSD 0.7"
        s = section(text)
        s["source_units"][0].update(truncated=True, trailing_line_incomplete=True)
        self.assertEqual(extract_resolution_insights([s])["issues"], [])
        for unsupported in ("The impurity issue was attributed to moisture.", "This was addressed by packaging.",
                            "The impurity issue may be caused by moisture. Protective packaging might help."):
            self.assertEqual(issues(unsupported), [])

    def test_reported_narrative_finding_does_not_overrule_negative_effect(self):
        row = issues("The variability problem was attributed to matrix effects. It was mitigated by dilution. Supporting evidence: measured RSD 0.7%; this failed to mitigate the problem.")[0]
        self.assertEqual(row["evidence_type"], "reported")
        self.assertEqual(row["action_effect"], "not_demonstrated")
        self.assertEqual(row["status"], "unverified")
        self.assertEqual(row["proof_status"], "unverified")


if __name__ == "__main__":
    unittest.main()
