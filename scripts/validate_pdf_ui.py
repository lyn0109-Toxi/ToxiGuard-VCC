"""PDF reader upgrades, page coverage and OCR presentation; synthetic inputs only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from document_insights import EXTRACTION_BUILD, analyse_units
from document_insights_ui import pdf_needs_refresh, pdf_reading_summary, refresh_pdf_record
from ctd_visuals import observation_timeline


class PDFReaderPresentation(unittest.TestCase):
    def test_supplemental_figure_status_does_not_call_native_page_unreadable(self):
        page=AppTest.from_string('''
from document_insights_ui import render_pdf_reading_status
render_pdf_reading_status({'pdf_pages':1,'units':[{'text':'Native text','source_ref':{'page':1}}],
 'figure_ocr_regions':[{'page':1,'figure':1}],
 'figure_ocr_unavailable_regions':[{'page':1,'figure':2}]},'ko')
''').run()
        self.assertFalse(page.exception)
        captions=' '.join(item.value for item in page.caption)
        self.assertIn('1쪽 중 1쪽',captions)
        self.assertIn('그림 1개 영역의 문자를 읽었습니다',captions)
        self.assertIn('그림 1개 영역의 자동 읽기를 완료하지 못했습니다',captions)
        self.assertFalse(page.warning)

    def test_stale_empty_pdf_refreshes_once_without_changing_source(self):
        source = {"file_id": "fixture", "name": "scan.PDF", "content": b"synthetic-pdf",
                  "result": {"status": "empty", "units": []}}
        before = deepcopy(source)
        recovered = {"status": "ok", "units": [{"text": "Product name: Synthetic", "source_ref": {"format": "pdf", "page": 1}}],
                     "pdf_pages": 1, "ocr_pages": [1], "extraction_version": EXTRACTION_BUILD}
        with patch("document_insights_ui.extract_document", return_value=recovered) as extract:
            updated = refresh_pdf_record(source)
            self.assertEqual(extract.call_count, 1)
            self.assertIs(refresh_pdf_record(updated), updated)
            self.assertEqual(extract.call_count, 1)
        self.assertEqual(source, before)
        self.assertEqual(updated["content"], source["content"])
        self.assertEqual(updated["file_id"], source["file_id"])
        self.assertEqual(updated["result"], recovered)
        self.assertFalse(pdf_needs_refresh(updated))

    def test_current_result_and_word_never_force_another_import(self):
        records = [{"name": "text.pdf", "content": b"synthetic", "result": {"extraction_version": EXTRACTION_BUILD}},
                   {"name": "table.docx", "content": b"synthetic", "result": {"status": "ok"}},
                   {"name": "scan.pdf", "result": {"status": "empty"}}]
        with patch("document_insights_ui.extract_document") as extract:
            for record in records:
                self.assertIs(refresh_pdf_record(record), record)
            extract.assert_not_called()

    def test_failed_refresh_keeps_readable_original_and_does_not_retry_on_every_render(self):
        original = {"name": "old.pdf", "content": b"synthetic", "result": {"status": "ok", "units": [{"text": "Earlier text"}]}}
        with patch("document_insights_ui.extract_document", return_value={"status": "timeout"}):
            updated = refresh_pdf_record(original)
        self.assertEqual(updated["result"]["units"], original["result"]["units"])
        self.assertEqual(updated["result"]["pdf_refresh_error"], "timeout")
        self.assertFalse(pdf_needs_refresh(updated))
        self.assertNotIn("pdf_refresh_error", original["result"])

    def test_coverage_counts_recovered_pages_once_not_ocr_attempts_or_blank_units(self):
        result = {"pdf_pages": 5, "processed_pages": [1, 2, 3, 4], "table_count": 2,
                  "textless_pages": [2, 3, 4], "ocr_pages": [2], "ocr_failed_pages": [4], "pending_pages": [5],
                  "units": [{"text": "Native", "source_ref": {"page": 1}},
                            {"text": "Row one", "source_ref": {"page": 2}},
                            {"text": "Row two", "source_ref": {"page": 2}},
                            {"text": " ", "source_ref": {"page": 3}},
                            {"text": "Invalid metadata", "source_ref": {"page": 999}}]}
        summary, missing = pdf_reading_summary(result, "ko")
        self.assertIn("5쪽 중 2쪽", summary)
        self.assertIn("표 2개", summary)
        self.assertIn("자동 인식 1쪽", summary)
        self.assertEqual(missing, [3, 4, 5])
        self.assertEqual(pdf_reading_summary({}, "ko"), ("", []))

    def test_timeline_never_joins_repeated_table_numbers_on_other_pdf_pages(self):
        def row(page, time, value):
            return {"record_kind": "timepoint_observation", "document_id": "fixture", "test": "Assay", "batch": "A",
                    "timepoint": time, "result": f"{value}%", "value": value, "unit": "%", "basis": "as_is",
                    "source_ref": {"format": "pdf", "page": page, "table": 1}}
        rows = [row(1, "Initial", 99), row(1, "3M", 98), row(2, "6M", 65)]
        html = observation_timeline(rows, rows[0])
        self.assertIn("99%", html)
        self.assertIn("98%", html)
        self.assertNotIn("65%", html)
        self.assertNotIn("6M", html)

    def test_ocr_timeline_keeps_values_but_labels_source_verification(self):
        rows = [{"record_kind": "timepoint_observation", "document_id": "fixture", "test": "Assay", "batch": "A",
                 "timepoint": time, "result": value, "value": numeric, "unit": "%" if numeric else "", "basis": "as_is",
                 "comparison": "unassessed", "verification_required": True,
                 "source_ref": {"format": "pdf", "page": 3, "table": 2, "ocr": True}}
                for time, value, numeric in [("Initial", "99%", 99), ("12M", "", None)]]
        html = observation_timeline(rows, rows[0])
        self.assertIn("스캔 인식값", html)
        self.assertIn("원문 대조 필요", html)
        self.assertIn("미기재", html)
        self.assertNotIn("<b>0%</b>", html)

    def test_existing_standalone_scan_recovers_in_place_and_keeps_ctd_link(self):
        page = AppTest.from_string('from document_extraction_ui import render\nrender("ko")', default_timeout=40)
        page.session_state["standalone_document_extraction"] = {
            "file_id": "synthetic-scan", "name": "scan.pdf", "content": b"synthetic-pdf",
            "result": {"status": "empty", "units": [], "pdf_pages": 1, "textless_pages": [1]}}
        recovered = analyse_units([{"location": "Page 1", "text": "Product name: OCR Demo\n3.2.P.1 Composition\nActive ingredient: Example active",
                                    "source_ref": {"format": "pdf", "page": 1, "ocr": True}}])
        recovered.update(pdf_pages=1, ocr_pages=[1], textless_pages=[1], table_count=0,
                         extraction_version=EXTRACTION_BUILD)
        with patch("document_insights_ui.extract_document", return_value=recovered) as extract:
            page.run()
            self.assertFalse(page.exception, [e.message for e in page.exception])
            self.assertEqual(extract.call_count, 1)
            self.assertFalse(page.button(key="doc_extraction_ctd").disabled)
            self.assertTrue(any("자동 인식 1쪽" in item.value for item in page.caption))
            self.assertFalse(any("아직 읽지 못한" in item.value for item in page.warning))
            page.run()
            self.assertEqual(extract.call_count, 1)

    def test_failed_recognition_shows_unread_pages_without_requesting_manual_ocr_step(self):
        page = AppTest.from_string('''
from document_insights_ui import render_insight_result
render_insight_result("fixture", "scan.pdf", {
    "status": "empty", "units": [], "pdf_pages": 2,
    "textless_pages": [1, 2], "ocr_failed_pages": [1, 2]}, "ko")
''', default_timeout=20).run()
        self.assertFalse(page.exception)
        warnings = " ".join(item.value for item in page.warning)
        self.assertIn("1, 2", warnings)
        self.assertIn("자동 인식 후", warnings)
        self.assertNotIn("OCR로 텍스트를 추가한 사본", warnings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
