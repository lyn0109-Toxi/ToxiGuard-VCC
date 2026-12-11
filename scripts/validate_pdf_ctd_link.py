"""PDF row provenance, CTD linking and OCR comparison hold regressions.

Synthetic fixtures model the extraction protocol. Real PDF parsing and OCR
engine behavior are checked separately by the extractor integration suite.
"""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics
from ctd_quality_insights import extract_quality_insights


def pdf_row(values, row, *, page=4, table=9, ocr=False):
    reference = {"format": "pdf", "page": page, "table": table, "row": row,
                 "cells": list(range(1, len(values) + 1)),
                 "grid_cells": [{"column": n, "span": 1, "vertical_merge": ""}
                                for n in range(1, len(values) + 1)],
                 "bbox": [20, 100 + 20 * row, 560, 120 + 20 * row],
                 "text_mode": "ocr_table" if ocr else "table",
                 "extraction_method": "tesseract" if ocr else "pdfplumber"}
    if ocr:
        reference.update(ocr=True, verification="ocr_unverified", ocr_confidence=99.9)
    return {"text": "\t".join(values), "location": f"Page {page}, table {table}, row {row}",
            "source_ref": reference}


def review(rows, *, code="3.2.P.5.1", title="Drug product specification"):
    heading = {"text": code + " " + title, "location": "Page 4, heading",
               "source_ref": {"format": "pdf", "page": 4, "text_mode": "text"}}
    return build_ctd_review([{"file_id": "synthetic-pdf", "name": "synthetic.pdf", "result": {
        "status": "ok", "units": [heading, *rows], "pdf_pages": max([4, *[r["source_ref"]["page"] for r in rows]])}}])


def analyse(rows, **kwargs):
    report = review(rows, **kwargs)
    metrics = extract_ctd_metrics(report["sections"])
    return report, metrics, extract_quality_insights(report, metrics)


class PDFCTDLinkChecks(unittest.TestCase):
    def test_large_figure_geometry_keeps_compact_section_provenance_and_raw_inventory(self):
        from document_data_inventory import build_document_inventory
        figure={'text':'Kneading condition 220 rpm, 100 sec.\nDrying condition 60 C.',
                'location':'Page 4, figure 1','source_ref':{
                    'format':'pdf','page':4,'figure':1,'text_mode':'ocr_figure','ocr':True,
                    'verification':'ocr_unverified','figure_bbox':[20,30,400,600],
                    'figure_bbox_units':'pdf_points','ocr_words':[{'text':'word','left':index,'top':10} for index in range(400)]}}
        before=deepcopy(figure)
        result={'status':'ok','units':[figure]}
        record={'file_id':'synthetic','name':'Fixture.pdf','result':result}
        report=build_ctd_review([record],'full')
        refs=[u['source_ref'] for section in report['sections'] for u in section['source_units']]
        ref=next(r for r in refs if r.get('figure')==1)
        self.assertTrue(ref['reference_compacted']);self.assertTrue(ref['ocr'])
        self.assertEqual(ref['page'],4);self.assertEqual(ref['verification'],'ocr_unverified')
        self.assertNotIn('ocr_words',ref)
        inventory=build_document_inventory([record])
        self.assertEqual(inventory['items'][0]['units'][0]['source_ref']['ocr_words'],before['source_ref']['ocr_words'])
        self.assertEqual(figure,before)

    def test_unread_figure_limits_coverage_without_discarding_native_page(self):
        result={'status':'ok','pdf_pages':1,'processed_pages':[1],'unreadable_pages':[],
                'units':[{'text':'3.2.P.2 Pharmaceutical Development\nNative process description.',
                          'location':'Page 1','source_ref':{'format':'pdf','page':1}}],
                'figure_ocr_unavailable_regions':[{'page':1,'figure':1,'reason':'ocr_engine_unavailable'}]}
        report=build_ctd_review([{'file_id':'synthetic-native-figure','name':'figure.pdf','result':result}],'full')
        doc=report['documents'][0]
        self.assertTrue(report['limited'])
        self.assertEqual(doc['unreadable_pages'],[])
        self.assertIn('embedded_figure_text_incomplete',doc['limitations'])
        self.assertTrue(any('Native process description' in s['text'] for s in report['sections']))

    def spec(self, *, row_ocr=False, header_ocr=False):
        return [pdf_row(["Test", "Acceptance criteria", "Result", "Method"], 1, ocr=header_ocr),
                pdf_row(["Assay (label claim, %)", "95–105", "99.2", "LC-EXAMPLE"], 2, ocr=row_ocr)]

    def test_text_pdf_table_reaches_controls_with_exact_row_geometry(self):
        rows = self.spec()
        saved = deepcopy(rows)
        _, metrics, quality = analyse(rows)
        self.assertEqual(len(metrics), 1)
        self.assertEqual(metrics[0]["comparison"], "within")
        self.assertEqual(metrics[0]["value"], 99.2)
        self.assertEqual(metrics[0]["source_ref"], rows[1]["source_ref"])
        self.assertEqual(metrics[0]["header_source_ref"], rows[0]["source_ref"])
        self.assertEqual(quality["controls"][0]["method"], "LC-EXAMPLE")
        self.assertEqual(quality["controls"][0]["entity"], "product")
        self.assertEqual(quality["controls"][0]["source_ref"]["bbox"], [20, 140, 560, 160])
        self.assertEqual(rows, saved)

    def test_ocr_values_are_available_but_high_confidence_never_authorises_comparison(self):
        for row_ocr, header_ocr in [(True, True), (True, False), (False, True)]:
            with self.subTest(row_ocr=row_ocr, header_ocr=header_ocr):
                _, metrics, quality = analyse(self.spec(row_ocr=row_ocr, header_ocr=header_ocr))
                for item in [metrics[0], quality["controls"][0]]:
                    self.assertEqual(item["result"], "99.2")
                    self.assertEqual(item["value"], 99.2)
                    self.assertEqual(item["comparison"], "unassessed")
                    self.assertEqual(item["source_verification"], "ocr_unverified")
                    self.assertTrue(item["verification_required"])
                    self.assertEqual(item["verification_reason"], "ocr_source_unverified")
                self.assertTrue(any("OCR" in item for item in quality["limitations"]))

    def test_quality_layer_cannot_promote_a_legacy_within_metric_over_ocr_rows(self):
        rows = self.spec(row_ocr=True, header_ocr=True)
        report, metrics, _ = analyse(rows)
        legacy = deepcopy(metrics[0])
        legacy.update(comparison="within", reason="same_row_numeric_comparison_only")
        for key in ["source_verification", "verification_required", "verification_reason"]:
            legacy.pop(key, None)
        legacy["source_ref"] = self.spec()[1]["source_ref"]
        legacy["header_source_ref"] = self.spec()[0]["source_ref"]
        control = extract_quality_insights(report, [legacy])["controls"][0]
        self.assertEqual(control["comparison"], "unassessed")
        self.assertTrue(control["verification_required"])

    def test_ocr_prose_unit_and_specification_only_rows_keep_their_status(self):
        row = {"text": "Test\tAcceptance criteria\tResult\nAssay (dry basis, %)\t98–102\t99",
               "location": "Page 4, OCR block", "source_ref": {
                   "format": "pdf", "page": 4, "ocr": True, "text_mode": "ocr",
                   "verification": "ocr_unverified"}}
        _, metrics, _ = analyse([row])
        self.assertEqual(metrics[0]["comparison"], "unassessed")
        report = review([pdf_row(["Test", "Specification", "Method"], 1, ocr=True),
                         pdf_row(["Water", "NMT 1%", "KF"], 2, ocr=True)])
        control = extract_quality_insights(report, [])["controls"][0]
        self.assertEqual(control["result"], "")
        self.assertEqual(control["evidence_status"], "criterion_only")
        self.assertEqual(control["comparison"], "unassessed")
        self.assertTrue(control["verification_required"])

    def test_pdf_row_blank_result_is_not_removed_or_replaced_by_zero(self):
        rows = self.spec()
        rows[1]["text"] = "Assay (label claim, %)\t95–105\t\tLC-EXAMPLE"
        _, metrics, quality = analyse(rows)
        self.assertEqual(metrics[0]["result"], "")
        self.assertIsNone(metrics[0]["value"])
        self.assertEqual(metrics[0]["comparison"], "unassessed")
        self.assertEqual(quality["controls"][0]["result"], "")

    def test_page_and_table_boundaries_never_supply_another_rows_header(self):
        for page, table in [(5, 9), (4, 10)]:
            rows = [self.spec()[0], pdf_row(["Assay (label claim, %)", "95–105", "99.2", "LC-EXAMPLE"], 2, page=page, table=table)]
            _, metrics, quality = analyse(rows)
            self.assertEqual(metrics, [])
            self.assertEqual(quality["controls"], [])

    def test_pdf_stability_rows_keep_zero_dash_and_unreported_endpoint(self):
        rows = [pdf_row(["Batch No.", "Item", "Initial", "6M", "12M"], 1),
                pdf_row(["SYN-A", "Impurity A", "0 %", "-", ""], 2)]
        _, metrics, quality = analyse(rows, code="3.2.P.8", title="Drug product stability")
        self.assertEqual([(r["timepoint"], r["result"]) for r in metrics], [("Initial", "0 %"), ("6M", "-"), ("12M", "")])
        self.assertEqual([r["value"] for r in metrics], [0.0, None, None])
        self.assertTrue(all(r["record_kind"] == "timepoint_observation" for r in metrics))
        self.assertTrue(all(r["comparison"] == "unassessed" and r["criterion"] == "" for r in metrics))
        self.assertEqual(metrics[-1]["source_ref"]["result_cell"], 5)
        self.assertEqual([r["result"] for r in quality["controls"]], ["0 %", "-", ""])

    def test_ocr_stability_candidates_stay_unverified_with_source_rows(self):
        rows = [pdf_row(["Batch No.", "Item", "Initial", "12M"], 1, ocr=True),
                pdf_row(["SYN-A", "Assay", "99 %", "98 %"], 2, ocr=True)]
        _, metrics, quality = analyse(rows, code="3.2.P.8", title="Drug product stability")
        self.assertEqual(len(metrics), 2)
        self.assertTrue(all(r["verification_required"] for r in metrics + quality["controls"]))
        self.assertTrue(all(r["source_ref"]["page"] == 4 and r["source_ref"]["row"] == 2 for r in metrics))

    def test_no_stability_header_or_caption_crosses_a_page(self):
        header = pdf_row(["Batch No.", "Item", "Initial", "12M"], 1)
        other_page = pdf_row(["SYN-A", "Assay", "99 %", "98 %"], 2, page=5)
        _, metrics, _ = analyse([header, other_page], code="3.2.P.8", title="Drug product stability")
        self.assertEqual(metrics, [])
        row = pdf_row(["SYN-A", "Assay", "99 %", "98 %"], 2, page=5)
        header = pdf_row(["Batch No.", "Item", "Initial", "12M"], 1, page=5)
        _, metrics, _ = analyse([header, row], code="3.2.P.8", title="Other-page caption")
        self.assertNotIn("Other-page caption", metrics[0]["test"])
        self.assertNotIn("context_evidence", metrics[0])

    def test_reused_local_table_numbers_do_not_collide_between_pages(self):
        rows = []
        for page in [4, 5]:
            rows.extend([pdf_row(["Batch No.", "Item", "Initial", "12M"], 1, page=page, table=1),
                         pdf_row(["SYN-A", "Assay", "99 %", "98 %"], 2, page=page, table=1)])
        _, metrics, _ = analyse(rows, code="3.2.P.8", title="Drug product stability")
        self.assertEqual(len(metrics), 4)
        self.assertEqual(len({r["id"] for r in metrics}), 4)
        self.assertEqual([r["source_ref"]["page"] for r in metrics], [4, 4, 5, 5])

    def test_unmarked_blank_batch_and_ambiguous_flat_parent_headers_are_not_inferred(self):
        rows = [pdf_row(["Batch No.", "Item", "Initial", "12M"], 1),
                pdf_row(["SYN-A", "AS", "99 %", "98 %"], 2),
                pdf_row(["", "S", "99 %", "98 %"], 3)]
        _, metrics, _ = analyse(rows, code="3.2.P.8", title="Drug product stability")
        self.assertEqual(len(metrics), 2)
        duplicate = [pdf_row(["Batch No.", "Item", "Initial", "Initial"], 1), rows[1]]
        _, metrics, _ = analyse(duplicate, code="3.2.P.8", title="Drug product stability")
        self.assertEqual(metrics, [])

    def test_flat_pdf_parent_header_gaps_do_not_silently_drop_analytes(self):
        rows = [pdf_row(["Batch No.", "Initial", "", "6M", ""], 1),
                pdf_row(["Batch No.", "AS", "S", "AS", "S"], 2),
                pdf_row(["SYN-A", "99 %", "98 %", "97 %", "96 %"], 3)]
        _, metrics, _ = analyse(rows, code="3.2.P.8", title="Drug product stability")
        self.assertEqual(metrics, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
