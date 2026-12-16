"""Synthetic, offline tests for CTD review and risk triage."""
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
    def test_replacement_invalidates_alerts_and_exports(self):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=60)
        page.query_params.update({"enter": "1", "page": "ctd", "lang": "ko"})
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
