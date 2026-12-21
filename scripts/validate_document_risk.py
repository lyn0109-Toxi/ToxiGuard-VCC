"""Synthetic, offline tests for the three entry points and risk triage."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_metrics import extract_ctd_metrics
from ctd_review import build_ctd_review
from document_insights import analyse_units
from document_intelligence import build_document_intelligence
from document_risk import MAX_EXAMPLES, screen_documents
from document_risk_ui import alert_memo

ASSAY = """3.2.P.5.4 Batch analyses
Test\tAcceptance criteria (% label claim)\tResult (% label claim)\tBatch
Assay\t95.0–105.0\t94.6\tSYN-02"""
TREND = "보관 중 불순물이 증가하는 경향이 관찰되었습니다."
MISSING = "The validation report is still missing for batch B."


def record(text, name="sample.txt"):
    content = text.encode()
    units = [{"text": line, "location": f"Line {n}", "source_ref": {"format": "txt", "line": n}}
             for n, line in enumerate(text.splitlines(), 1)]
    return {"file_id": sha256(content).hexdigest(), "name": name, "content": content, "result": analyse_units(units)}


def screen(*records):
    records = list(records)
    report = build_ctd_review(records, "product")
    metrics = extract_ctd_metrics(report["sections"])
    return screen_documents(records, report, metrics, build_document_intelligence(report, metrics))


def clean(page):
    page.run(timeout=60)
    assert not page.exception, [e.message for e in page.exception]
    return page


class RiskScreen(unittest.TestCase):
    def test_unrelated_resolution_does_not_cancel_a_finding(self):
        for lead, issue, kind in (
            ("The deviation investigation is closed, but ", "the validation report is missing.", "validation"),
            ("The deviation investigation is closed; ", "the raw data are unavailable.", "evidence"),
            ("일탈 조사는 종결되었지만 ", "안정성 자료가 누락되었다.", "evidence"),
            ("일탈 조사가 종결되었으나 ", "시험법 밸리데이션 자료가 누락되었다.", "validation"),
        ):
            with self.subTest(issue=issue):
                result = screen(record(lead + issue))
                self.assertEqual(result["counts"], {kind: 1})
                signal, = result["signals"]
                source, = signal["sources"]
                self.assertEqual((source["offset"], source["excerpt"]), (len(lead), issue))
                self.assertEqual(signal["status"], "review_required")
                self.assertTrue(signal["cue"] in issue)
                self.assertIn(issue, alert_memo(result, "en"))
                self.assertIn("Nora", alert_memo(result, "ko"))

    def test_negations_and_resolved_subject_are_not_active(self):
        for sentence in ("미제출 자료가 없습니다.", "No validation report is missing.",
                         "The validation report was missing but is now available.",
                         "The deviation investigation is no longer open.",
                         "No data are pending.", "No supporting data are missing."):
            with self.subTest(sentence=sentence):
                doc = record("3.2.P.8.1 Stability summary\n" + sentence)
                self.assertFalse(screen(doc)["signals"])
                self.assertFalse([r for r in build_ctd_review([doc], "product")["risks"]
                                  if r["id"].startswith("reported_gap_")])

    def test_one_unit_keeps_distinct_evidence_and_deduplicates_a_rule_match(self):
        a = "Impurity levels increased during storage."
        b = "Assay decreased over time in the stability study."
        result = screen(record(a + " " + b))
        self.assertEqual(result["counts"], {"stability": 2})
        self.assertEqual([s["sources"][0]["offset"] for s in result["signals"]], [0, len(a)+1])
        doc = record("3.2.P.8.1 Stability summary\nThe deviation investigation is closed, but stability data have not been submitted.")
        self.assertEqual(screen(doc)["counts"], {"evidence": 1})
        risks = [r for r in build_ctd_review([doc], "product")["risks"] if r["id"].startswith("reported_gap_")]
        self.assertEqual([r["excerpt"] for r in risks], ["stability data have not been submitted."])

    def test_scans_text_outside_ctd_scope_and_preserves_exact_source_and_method(self):
        docs = [record(ASSAY), record("5.3.1.2 Appendix\n" + TREND + "\n" + MISSING, "annex.txt")]
        before = deepcopy(docs)
        result = screen(*docs)
        self.assertEqual(result["counts"], {"outside": 1, "stability": 1, "validation": 1})
        self.assertEqual([s["method"] for s in result["signals"]], ["rule", "ml", "ml"])
        self.assertEqual(result["signals"][0]["result"], "94.6")
        self.assertEqual(result["signals"][1]["sources"][0]["source_ref"]["line"], 2)
        self.assertEqual(result["signals"][2]["sources"][0]["excerpt"], MISSING)
        self.assertEqual([row["units"] for row in result["coverage"]], [3, 3])
        self.assertEqual(docs, before)
        for lang in ("ko", "en"):
            memo = alert_memo(result, lang)
            self.assertIn("annex.txt · Line 2", memo)
            self.assertIn("94.6", memo)
            self.assertIn("ML", memo)
            self.assertIn("?", memo)

    def test_negated_resolved_and_neutral_phrases_and_qualified_results(self):
        text = """시험법 변경 후 재밸리데이션을 완료했습니다.
불순물 함량은 증가하지 않았습니다.
Assay has not decreased over time in the stability study.
The impurity levels never increased during storage.
The deviation investigation was completed in July.
All impurities comply with the specified limit.
No further action is pending.
Revalidation is not required after this method change.
No OOS investigation is open.
시험방법 변경 후 재밸리데이션이 필요하지 않았다.
시정 및 예방조치 미완료 사항은 없습니다.
Method validation protocol
"""
        self.assertFalse(screen(record(text + ASSAY.replace("94.6", "ND")))["signals"])

    def test_negated_probability_estimate_is_not_missing_material(self):
        result = screen(record("Their probabilities have not been estimated."))
        self.assertFalse(result["signals"])
        found = screen(record("Impurity A increased during long-term stability testing in both batches."))
        self.assertEqual(found["signals"][0]["cue"], "increased")

    def test_open_investigation_and_delayed_evidence(self):
        result = screen(record("The deviation investigation is still ongoing.\nThe raw data are currently unavailable."))
        self.assertEqual(result["counts"], {"investigation": 1, "evidence": 1})

    def test_ocr_and_partially_extracted_files_are_not_silently_cleared(self):
        doc = record(TREND)
        doc["result"]["truncated"] = True
        doc["result"]["units"][0]["source_ref"] = {"format": "pdf", "page": 6, "ocr": True}
        result = screen(doc)
        self.assertTrue(result["signals"][0]["ocr_unverified"])
        self.assertTrue(result["limited"])
        self.assertEqual(result["coverage"][0]["ocr_units"], 1)
        self.assertIn("OCR", alert_memo(result, "ko"))
        doc["result"] = {"status": "error"}
        empty = screen(doc)
        self.assertFalse(empty["signals"])
        self.assertTrue(empty["limited"])
        self.assertIn("ML 미실행", alert_memo(empty, "ko"))

    def test_long_paragraph_and_display_cap_do_not_stop_late_screening(self):
        doc = record("A" * 12000 + ". " + TREND)
        result = screen(doc)
        source = result["signals"][0]["sources"][0]
        self.assertEqual(source["offset"], 12002)
        self.assertEqual(source["excerpt"], TREND)
        result = screen(record((TREND + "\n") * (MAX_EXAMPLES + 4) + MISSING))
        self.assertEqual(result["counts"], {"stability": MAX_EXAMPLES + 4, "validation": 1})
        self.assertEqual(len(result["signals"]), MAX_EXAMPLES + 1)
        self.assertIn("유형별", alert_memo(result, "ko"))

    def test_model_unavailable_still_has_explicit_table_checks(self):
        with patch("document_risk._model", side_effect=ImportError("offline")):
            result = screen(record(ASSAY + "\n" + TREND))
        self.assertFalse(result["ml_available"])
        self.assertEqual(result["counts"], {"outside": 1})
        self.assertIn("규칙 대조만", alert_memo(result, "ko"))

    def test_unsupported_identity_assignment_and_different_strengths(self):
        result = screen(record("Product name: Fictional A\nStrength: 50 mg"),
                        record("Product name: Fictional A\nStrength: 75 mg", "b.txt"))
        conflict = next(s for s in result["signals"] if s["category"] == "identity")
        self.assertEqual(set(conflict["values"]), {"50 mg", "75 mg"})
        self.assertEqual({s["document_name"] for s in conflict["sources"]}, {"sample.txt", "b.txt"})


class RiskScreenApp(unittest.TestCase):
    def home(self, lang):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
        page.query_params["lang"] = lang
        return clean(page)

    def test_focus_only_changes_which_findings_are_visible(self):
        page = AppTest.from_string(
            "from scripts.validate_document_risk import screen, record, ASSAY, MISSING\n"
            "from document_risk_ui import render_alerts\n"
            "render_alerts(screen(record(ASSAY+'\\n'+MISSING)), 'en', 'inspect')", default_timeout=60)
        clean(page)
        self.assertEqual(len(page.selectbox(key="inspect").options), 2)
        page.radio(key="inspect_mode").set_value("ml")
        clean(page)
        self.assertEqual(len(page.selectbox(key="inspect_ml").options), 1)
        self.assertIn(MISSING,[item.value for item in page.code])
        self.assertTrue(any("Obtain validation records" in item.value for item in page.markdown))
        page.radio(key="inspect_mode").set_value("rule")
        clean(page)
        self.assertNotIn(MISSING,[item.value for item in page.code])
        self.assertTrue(any("94.6" in item.value for item in page.text))

    def test_demo_and_separate_routes_in_both_languages(self):
        for lang in ("ko", "en"):
            page = self.home(lang)
            page.toggle(key="vcc_alert_demo").set_value(True)
            clean(page)
            self.assertEqual(len(page.selectbox(key="vcc_example_signal_first").options), 3)
            self.assertIn("ML", page.selectbox(key="vcc_example_signal_first").options[page.selectbox(key="vcc_example_signal_first").value])
            page.radio(key="vcc_demo_version").set_value("revised")
            clean(page)
            self.assertEqual(len(page.selectbox(key="vcc_example_signal_revised").options), 2)
            self.assertNotIn("ctd_reading_documents", page.session_state)
            self.assertNotIn("_ctd_analysis_cache", page.session_state)
            page.text_input(key="landing_reference_query").set_value("telmisartan")
            next(b for b in page.button if "vcc_reference_lookup_form" in b.key).click()
            clean(page)
            self.assertEqual(page.session_state["active_page"], "reference")
            page.button(key="reference_to_validation").click()
            clean(page)
            self.assertEqual(page.session_state["active_page"], "validation")
            page.button(key="validation_to_ctd").click()
            clean(page)
            self.assertEqual(page.session_state["active_page"], "ctd")
            self.assertNotIn("ctd_reading_documents", page.session_state)

    def test_private_specification_path_and_replacement_invalidate_alerts_and_exports(self):
        page = self.home("ko")
        page.text_input(key="landing_reference_query").set_value("가상미등록성분")
        next(b for b in page.button if "vcc_reference_lookup_form" in b.key).click()
        with patch("fda_reference_ui._catalog_for_query", side_effect=lambda q, c, *a, **kw: c):
            clean(page)
        page.button(key="reference_lookup_own_documents").click()
        clean(page)
        text = "3.2.S.4.1 Drug substance specifications\nTest|Specification|Method\nAssay|98–102% dry basis|SYN-LC\n"
        page.session_state["ctd_reading_documents"] = [record(text + MISSING)]
        clean(page)
        cache = page.session_state["_ctd_analysis_cache"]
        controls = cache["intelligence"]["quality"]["controls"]
        self.assertTrue(any(r["method"] == "SYN-LC" and "98" in r["criterion"] for r in controls))
        self.assertEqual(cache["risk_screen"]["counts"], {"validation": 1})
        self.assertIn("밸리데이션 근거 확인", cache["exports"]["ko"]["memo"])
        self.assertEqual(json.loads(cache["exports"]["ko"]["json"])["risk_screen"], cache["risk_screen"])
        self.assertIn(MISSING, [item.value for item in page.code])
        page.session_state["ctd_reading_documents"] = [record(text + "Method validation completed.")]
        clean(page)
        replacement = page.session_state["_ctd_analysis_cache"]
        self.assertNotEqual(cache["signature"], replacement["signature"])
        self.assertFalse(replacement["risk_screen"]["signals"])
        self.assertNotIn(MISSING, replacement["exports"]["ko"]["json"])
        self.assertNotIn("밸리데이션 근거 확인", replacement["exports"]["ko"]["memo"])
        page.button(key="ctd_clear").click()
        clean(page)
        self.assertNotIn("_ctd_analysis_cache", page.session_state)


if __name__ == "__main__":
    unittest.main(verbosity=2)
