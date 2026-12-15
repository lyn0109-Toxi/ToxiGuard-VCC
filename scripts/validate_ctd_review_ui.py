"""Exercise real CTD imports, source order, navigation and isolation. Synthetic inputs only."""
from copy import deepcopy
from collections import Counter
from hashlib import sha256
from pathlib import Path
import io
import json
import sys
import unittest
from unittest.mock import patch
import zipfile

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_review_ui import STATE_KEY, import_documents, summary_memo
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics
from ctd_visuals import identity_cards, metric_range

FIRST = """Synthetic CTD fixture only; no actual medicinal product.
Product name: CTD Demo 40
Active ingredient: Example active
Strength: 40 mg
Dosage form: Tablet
Manufacturer: Fixture manufacturing site
Route: Oral
3.2.P.8.1 Stability summary
Long-term stability evidence has not been submitted for this synthetic test.
3.2.P.1 Description and composition
The synthetic product is an oral tablet containing 40 mg of Example active.
3.2.P.5.4 Batch analyses
Test\tAcceptance criteria (% label claim)\tResult (% label claim)\tBatch
Assay\t95.0–105.0\t99.2\tFIXTURE-001
""".encode()
SECOND = """Synthetic reference-only fixture.
3.2.P.5.3 Validation
Refer to a separate report not supplied in this test set.
""".encode()


def pdf_fixture():
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    page = writer.add_blank_page(width=595, height=842)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"), NameObject("/BaseFont"): NameObject("/Courier")})
    page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): writer._add_object(font)})})
    fragments = []
    for x, y, text in [(40, 790, "Synthetic CTD fixture only"), (40, 770, "Product name: PDF Demo"),
                       (40, 750, "Active ingredient: Example active"), (40, 730, "3.2.P.5.4 Batch analyses"),
                       (40, 700, "Test"), (285, 700, "Acceptance criteria"), (430, 700, "Result"),
                       (40, 680, "Assay (% label claim)"), (285, 680, "95.0-105.0"), (430, 680, "99.2")]:
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        fragments.append(f"BT /F1 9 Tf 1 0 0 1 {x} {y} Tm ({safe}) Tj ET")
    stream = DecodedStreamObject()
    stream.set_data("\n".join(fragments).encode("ascii"))
    page[NameObject("/Contents")] = writer._add_object(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()


def docx_fixture():
    xml = '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
    for text in ("Product name: DOCX Demo", "3.2.P.5.4 Batch analyses"):
        xml += f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
    xml += '<w:tbl>'
    for row in (("Test", "Acceptance criteria", "Result"), ("Assay (% label claim)", "95-105", "99")):
        xml += '<w:tr>' + ''.join(f'<w:tc><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:tc>' for text in row) + '</w:tr>'
    xml += '</w:tbl></w:body></w:document>'
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", xml)
    return output.getvalue()


def clean(page):
    page.run(timeout=40)
    assert not page.exception, [(item.message, item.stack_trace) for item in page.exception]
    return page


def start():
    page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=40)
    page.query_params.update({"enter": "1", "page": "ctd", "lang": "ko"})
    return clean(page)


def assert_sources_closed(test, page):
    """No source code block may exist outside an initially closed expander."""
    all_codes = Counter(block.value for block in page.code)
    closed_codes = Counter()
    for expander in page.expander:
        if not expander.proto.expanded:
            closed_codes.update(block.value for block in expander.code)
    test.assertFalse(all_codes - closed_codes, "Source blocks leaked into the default view")


class CTDReadingUI(unittest.TestCase):
    def test_summary_version_change_rebuilds_summary_and_download_from_current_sources(self):
        records=import_documents([{'name':'summary-version.txt','content':FIRST}])
        page=start();page.session_state[STATE_KEY]=deepcopy(records);clean(page)
        stale=deepcopy(page.session_state['_ctd_analysis_cache']);old=stale['signature']
        stale['overviews']['ko']['categories'][0]['summary']='STALE_SUMMARY_FROM_PRIOR_ENGINE'
        stale['exports']['ko']['memo']='STALE_SUMMARY_FROM_PRIOR_ENGINE'
        page.session_state['_ctd_analysis_cache']=stale
        with patch('ctd_review_ui.SUMMARY_BUILD','synthetic-summary-release'):
            clean(page)
            fresh=page.session_state['_ctd_analysis_cache']
            self.assertNotEqual(fresh['signature'],old)
            self.assertNotIn('STALE_SUMMARY_FROM_PRIOR_ENGINE',fresh['exports']['ko']['memo'])
            self.assertNotEqual(fresh['overviews']['ko']['categories'][0]['summary'],'STALE_SUMMARY_FROM_PRIOR_ENGINE')
            self.assertEqual(page.session_state[STATE_KEY],records)

    def test_outcome_version_change_rebuilds_cached_values_and_exports(self):
        records = import_documents([{"name": "versioned.txt", "content": FIRST}])
        page = start(); page.session_state[STATE_KEY] = deepcopy(records); clean(page)
        stale = deepcopy(page.session_state["_ctd_analysis_cache"])
        old_signature = stale["signature"]
        stale["outcomes"]["shelf_life"]["claims"] = [{"months": 99, "value_raw": "99 months", "claim_status": "document_stated"}]
        page.session_state["_ctd_analysis_cache"] = stale
        with patch("ctd_review_ui.OUTCOMES_BUILD", "synthetic-new-outcome-version"):
            clean(page)
            refreshed = page.session_state["_ctd_analysis_cache"]
            self.assertNotEqual(refreshed["signature"], old_signature)
            self.assertEqual(refreshed["outcomes"]["shelf_life"]["claims"], [])
            self.assertEqual(json.loads(refreshed["exports"]["ko"]["json"])["outcomes"], refreshed["outcomes"])
            self.assertNotIn("99 months", refreshed["exports"]["ko"]["memo"])
            self.assertEqual(page.session_state[STATE_KEY], records)

    def test_outcome_summary_export_navigation_and_clear_use_the_imported_session(self):
        content = FIRST + b"\n3.2.P.8.1 Stability summary\nProposed shelf life: 24 months.\n5.3.1.2 Bioequivalence study\nThe 90% confidence interval for Cmax was 92.0-108.0%.\n"
        records = import_documents([{"name": "synthetic-outcomes.txt", "content": content}])
        page = start()
        page.session_state[STATE_KEY] = deepcopy(records)
        clean(page)
        cache = page.session_state["_ctd_analysis_cache"]
        outcomes = deepcopy(cache["outcomes"])
        self.assertEqual(outcomes["quality"]["summary"]["within"], 1)
        self.assertEqual(outcomes["shelf_life"]["claims"][0]["months"], 24)
        self.assertEqual(outcomes["shelf_life"]["claims"][0]["claim_status"], "proposed")
        self.assertIsNone(outcomes["stability"]["observed_months"])
        self.assertEqual(len(outcomes["equivalence"]["bioequivalence"]), 1)
        self.assertEqual(json.loads(cache["exports"]["ko"]["json"])["outcomes"], outcomes)
        self.assertEqual(page.tabs[0].label, "시험항목·기준")
        for domain in ("equivalence", "quality", "stability", "shelf_life"):
            page.radio(key="ctd_outcomes_domain").set_value(domain)
            clean(page)
            self.assertEqual(page.session_state[STATE_KEY], records)
            self.assertEqual(page.session_state["_ctd_analysis_cache"]["outcomes"], outcomes)
            assert_sources_closed(self, page)
        page.button(key="ctd_clear").click()
        clean(page)
        self.assertNotIn("_ctd_analysis_cache", page.session_state)
        self.assertNotIn("ctd_outcomes_domain", page.session_state)
        page.session_state[STATE_KEY] = import_documents([{"name": "fresh-session.txt", "content": FIRST}])
        clean(page)
        self.assertEqual(page.radio(key="ctd_outcomes_domain").value, "quality")
        self.assertEqual(page.session_state["_ctd_analysis_cache"]["outcomes"]["shelf_life"]["claims"], [])

    def test_summary_graphics_replace_default_excerpts_without_losing_sources(self):
        page = start()
        records = import_documents([{"name": "visual-summary.txt", "content": FIRST}])
        page.session_state[STATE_KEY] = deepcopy(records)
        clean(page)
        original_sentence = "Long-term stability evidence has not been submitted for this synthetic test."
        html = "\n".join(element.proto.body for element in page.get("html"))
        self.assertIn('class="ctd-digest"', html)
        self.assertIn('class="ctd-lane"', html)
        self.assertNotIn(original_sentence, html)
        self.assertTrue(any(original_sentence in block.value for block in page.code))
        assert_sources_closed(self, page)
        report = build_ctd_review(records, "quality")
        batch_section = next(section for section in report["sections"] if section["code"] == "3.2.P.5.4")
        page.selectbox(key=f"ctd_section_{records[0]['file_id']}").set_value(batch_section["id"])
        clean(page)
        html = "\n".join(element.proto.body for element in page.get("html"))
        self.assertIn('class="ctd-data-board"', html)
        self.assertIn('class="ctd-range"', html)
        self.assertIn("99.2", html)
        self.assertNotIn("Test\tAcceptance criteria", html)
        assert_sources_closed(self, page)
        self.assertEqual(page.session_state[STATE_KEY], records)

    def test_real_pdf_layout_and_docx_rows_keep_result_sources(self):
        for name, content, expected_value in (("layout.pdf", pdf_fixture(), 99.2), ("table.docx", docx_fixture(), 99)):
            with self.subTest(name=name):
                records = import_documents([{"name": name, "content": content}])
                self.assertEqual(records[0]["result"]["status"], "ok", records[0]["result"])
                report = build_ctd_review(records, "product")
                rows = extract_ctd_metrics(report["sections"])
                self.assertEqual(len(rows), 1, [unit["text"][:800] for unit in records[0]["result"].get("units", [])])
                self.assertEqual((rows[0]["comparison"], rows[0]["value"]), ("within", expected_value))
                self.assertEqual(rows[0]["document_name"], name)
                if name.endswith("pdf"):
                    self.assertEqual(rows[0]["source_ref"]["page"], 1)
                    self.assertEqual(rows[0]["source_ref"]["text_mode"], "layout")
                else:
                    self.assertEqual(rows[0]["source_ref"]["row"], 2)

    def test_existing_extraction_opens_ctd_without_reimport(self):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=40)
        page.query_params.update({"enter": "1", "page": "extract", "lang": "ko"})
        clean(page)
        page.file_uploader(key="doc_extraction_upload").set_value(("bridge.txt", FIRST, "text/plain"))
        clean(page)
        page.button(key="doc_extraction_submit").click()
        clean(page)
        original = deepcopy(page.session_state["standalone_document_extraction"])
        self.assertEqual(original["result"]["status"], "ok")
        page.button(key="doc_extraction_ctd").click()
        clean(page)
        self.assertEqual(page.session_state["active_page"], "ctd")
        self.assertEqual(page.session_state[STATE_KEY], [original])

    def test_import_read_select_compare_and_navigation(self):
        page = start()
        self.assertFalse(page.exception)
        self.assertNotIn(STATE_KEY, page.session_state)
        saved_profile = deepcopy(page.session_state["profile_values"]) if "profile_values" in page.session_state else None
        page.file_uploader(key="ctd_upload_0").set_value([
            ("fixture-product.txt", FIRST, "text/plain"), ("fixture-reference.txt", SECOND, "text/plain")])
        clean(page)
        page.button(key="ctd_import").click()
        clean(page)
        records = page.session_state[STATE_KEY]
        self.assertEqual([record["name"] for record in records], ["fixture-product.txt", "fixture-reference.txt"])
        self.assertTrue(all(record["result"]["status"] == "ok" for record in records), records)
        report = build_ctd_review(records, "product")
        self.assertTrue(report["risks"][0]["id"].startswith("reported_gap_"))
        memo = summary_memo(report, extract_ctd_metrics(report["sections"]))
        self.assertIn("미제출", memo)
        self.assertNotIn("Long-term stability evidence has not been submitted for this synthetic test.", memo)
        self.assertIn("fixture-product.txt", memo)
        headings = next(item for item in page.selectbox if item.label == "섹션을 선택해 내용 불러오기")
        self.assertLess(next(i for i, label in enumerate(headings.options) if "3.2.P.8.1" in label),
                        next(i for i, label in enumerate(headings.options) if "3.2.P.1 " in label))
        self.assertTrue(any("99.2" in frame.value.to_string() for frame in page.dataframe))
        page.selectbox(key="ctd_scope").set_value("product")
        clean(page)
        self.assertEqual(page.session_state["profile_values"] if "profile_values" in page.session_state else None, saved_profile)
        page.selectbox(key="detail_page_widget").set_value("method")
        clean(page)
        page.selectbox(key="detail_page_widget").set_value("ctd")
        clean(page)
        self.assertEqual(page.session_state[STATE_KEY], records)
        page.button(key="ctd_clear").click()
        clean(page)
        self.assertNotIn(STATE_KEY, page.session_state)
        self.assertEqual(len(page.file_uploader(key="ctd_upload_1").value), 0)

    def test_receipt_reuse_and_error_not_a_missing_dossier(self):
        from document_intake import add_file, new_intake
        page = start()
        registry = add_file(new_intake(), "registered.txt", FIRST, ["CTD.3.2.P.1"], "text/plain")
        page.session_state["customer_document_intake"] = registry
        clean(page)
        page.multiselect(key="ctd_registered").set_value(list(registry["files"]))
        clean(page)
        page.button(key="ctd_import_registered").click()
        clean(page)
        self.assertEqual(page.session_state["customer_document_intake"], registry)
        page.session_state[STATE_KEY] = [{"file_id": "unreadable", "name": "image-only.pdf", "content": b"synthetic",
                                         "result": {"status": "empty", "units": []}}]
        clean(page)
        self.assertTrue(any("원본" in warning.value for warning in page.warning))

    def test_bounds_duplicate_and_source_escaping(self):
        with self.assertRaises(ValueError):
            import_documents([{"name": "empty.txt", "content": b""}])
        with self.assertRaises(ValueError):
            import_documents([{"name": "a.txt", "content": b"x"}] * 11)
        records = import_documents([{"name": "a.txt", "content": FIRST}, {"name": "b.txt", "content": FIRST}])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["file_id"], sha256(FIRST).hexdigest())
        html = identity_cards({"product": [{"value": '<img src=x onerror="alert(1)">'}]})
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)
        self.assertEqual(metric_range({"comparison": "unassessed", "value": 0}), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
