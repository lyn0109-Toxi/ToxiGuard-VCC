"""Synthetic stability-passport regressions; no customer source data required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_metrics import extract_ctd_metrics
from ctd_review import build_ctd_review
from ctd_quality_insights import extract_quality_insights
from ctd_visuals import observation_timeline


def pdf_row(values, number, *, page=7, table=2, spans=None, ocr=True):
    spans = spans or [(column, 1) for column in range(1, len(values) + 1)]
    reference = {"format": "pdf", "page": page, "table": table, "row": number,
                 "cells": list(range(1, len(values) + 1)),
                 "grid_cells": [{"column": column, "span": span, "vertical_merge": ""}
                                for column, span in spans],
                 "bbox": [20, number * 20, 580, number * 20 + 20]}
    if ocr:
        reference.update(ocr=True, text_mode="ocr_table", verification="ocr_unverified",
                         cell_ocr_confidence=[1.0] * len(values))
    return {"text": "\t".join(values), "source_ref": reference,
            "location": f"Page {page}, table {table}, row {number}"}


def passport(*, results=None, ocr=True):
    rows = [
        pdf_row(["Product: Example tablets Batch No.:", "EXAMPLE-011"], 1,
                spans=[(1, 4), (5, 1)], ocr=ocr),
        pdf_row(["Strength: 10 mg Packaging:", "Example container"], 2,
                spans=[(1, 4), (5, 1)], ocr=ocr),
        pdf_row(["Duration of Stab. (months)", "TO", "12 months", "24 months"], 3,
                spans=[(1, 2), (3, 1), (4, 1), (5, 1)], ocr=ocr),
        pdf_row(["Analysis date", "01/01/2024", "01/01/2025", "01/01/2026"], 4,
                spans=[(1, 2), (3, 1), (4, 1), (5, 1)], ocr=ocr),
        pdf_row(["", "Specifications", ""], 5, spans=[(1, 1), (2, 1), (3, 3)], ocr=ocr),
        pdf_row(["Parameters tested", ""], 6, spans=[(1, 1), (2, 4)], ocr=ocr),
        pdf_row(["Assay", "At release / at shelf life", ""], 7,
                spans=[(1, 1), (2, 1), (3, 3)], ocr=ocr),
        pdf_row(["Assay of Example (%)", "95-105 / 90-110", *(results or ["99.5 %(2)", "99.2 %", "98.7% "])], 8, ocr=ocr),
    ]
    return rows


def review(rows, *, file_id="synthetic-scan", name="Synthetic stability.pdf"):
    return build_ctd_review([{"file_id": file_id, "name": name, "result": {
        "status": "ok", "truncated": False, "units": rows}}], "full")


def metrics(rows):
    report = review(rows)
    return extract_ctd_metrics(report["sections"])


class PDFStabilityPassportChecks(unittest.TestCase):
    def test_later_duration_header_links_batch_results_and_both_provenance_locations(self):
        rows = passport()
        saved = deepcopy(rows)
        result = metrics(rows)
        self.assertEqual(len(result), 3)
        self.assertEqual([row["batch"] for row in result], ["EXAMPLE-011"] * 3)
        self.assertEqual([row["timepoint"] for row in result], ["T0", "12 months", "24 months"])
        self.assertEqual([row["value"] for row in result], [99.5, 99.2, 98.7])
        self.assertEqual(result[0]["timepoint_raw"], "TO")
        self.assertEqual(result[0]["result"], "99.5 %(2)")
        self.assertEqual(result[0]["footnote_markers"], ["(2)"])
        self.assertEqual(result[0]["batch_source_ref"]["row"], 1)
        self.assertEqual(result[0]["batch_source_ref"]["batch_cell"], 2)
        self.assertEqual(result[0]["timepoint_source_ref"]["row"], 3)
        self.assertEqual(result[0]["timepoint_source_ref"]["timepoint_column"], 3)
        self.assertEqual(result[0]["criterion"], "95-105 / 90-110")
        self.assertTrue(all(row["comparison"] == "unassessed" for row in result))
        self.assertTrue(all(row["source_verification"] == "ocr_unverified" for row in result))
        self.assertEqual(rows, saved)

    def test_blank_dash_and_zero_remain_distinct(self):
        result = metrics(passport(results=["0 %", "-", ""]))
        self.assertEqual([row["result"] for row in result], ["0 %", "-", ""])
        self.assertEqual([row["value"] for row in result], [0.0, None, None])
        self.assertEqual(result[-1]["timepoint"], "24 months")
        self.assertEqual(result[-1]["unit"], "")

    def test_timepoint_to_is_never_inferred_without_stability_duration_context(self):
        rows = passport()
        rows[2]["text"] = "Other measurements\tTO\t12 months\t24 months"
        self.assertEqual(metrics(rows), [])
        rows = passport()
        rows[2]["text"] = "Duration of Stab. (months)\tTO range\t12 months\t24 months"
        self.assertEqual(metrics(rows), [])

    def test_missing_or_conflicting_batch_and_parameter_labels_are_not_filled(self):
        self.assertEqual(metrics(passport()[1:]), [])
        rows = passport()
        rows.insert(1, pdf_row(["Batch No.:", "OTHER-012"], 10,
                               spans=[(1, 4), (5, 1)]))
        self.assertEqual(metrics(rows), [])
        rows = passport()
        rows[5]["text"] = "Unlabelled area\t"
        self.assertEqual(metrics(rows), [])

    def test_pages_tables_and_documents_cannot_supply_each_others_passport(self):
        for field in ["page", "table"]:
            rows = passport()
            rows[-1]["source_ref"][field] += 1
            self.assertEqual(metrics(rows), [])
        report = build_ctd_review([
            {"file_id": "source-a", "name": "A.pdf", "result": {"status": "ok", "units": passport()[:-1]}},
            {"file_id": "source-b", "name": "B.pdf", "result": {"status": "ok", "units": passport()[-1:]}}
        ], "full")
        self.assertEqual(extract_ctd_metrics(report["sections"]), [])

    def test_physical_table_can_survive_a_semantic_section_boundary(self):
        rows = passport()
        first = {"id": "first", "document_id": "same-document", "document_name": "source.pdf",
                 "kind": "content", "text": "", "source_units": rows[:-1]}
        second = {**first, "id": "second", "source_units": rows[-1:]}
        result = extract_ctd_metrics([first, second])
        self.assertEqual(len(result), 3)
        self.assertEqual({row["section_id"] for row in result}, {"second"})
        self.assertTrue(all(row["header_source_ref"]["row"] == 3 for row in result))

    def test_multi_measurement_cell_and_ambiguous_column_geometry_are_not_split(self):
        self.assertEqual(metrics(passport(results=["99 % 10 mg", "98 %", "97 %"])), [])
        rows = passport()
        rows[2]["source_ref"]["grid_cells"][2]["column"] = 6
        self.assertEqual(metrics(rows), [])
        rows = passport()
        report = review(rows)
        report["sections"][0]["source_units"][-1]["truncated"] = True
        self.assertEqual(extract_ctd_metrics(report["sections"]), [])

    def test_footnotes_censored_values_and_header_dates_are_preserved(self):
        rows = passport(results=["0.2 %(1)", "<0.1%", "ND"])
        rows[2]["text"] = "Duration of Stab. (months)\tT0\t12 months 01/01/2025\t24 months"
        result = metrics(rows)
        self.assertEqual([row["value"] for row in result], [0.2, None, None])
        self.assertEqual([row["result"] for row in result], ["0.2 %(1)", "<0.1%", "ND"])
        self.assertEqual(result[1]["timepoint"], "12 months")
        self.assertEqual(result[1]["timepoint_raw"], "12 months 01/01/2025")

    def test_quality_controls_and_timeline_keep_ocr_holds_and_passport_provenance(self):
        report = review(passport())
        values = extract_ctd_metrics(report["sections"])
        controls = extract_quality_insights(report, values)["controls"]
        self.assertEqual(len(controls), 3)
        self.assertEqual(controls[0]["batch_source_ref"]["row"], 1)
        self.assertEqual(controls[0]["timepoint_source_ref"]["row"], 3)
        self.assertEqual(controls[0]["footnote_markers"], ["(2)"])
        self.assertTrue(all(row["comparison"] == "unassessed" and row["verification_required"] for row in controls))
        graph = observation_timeline(controls, controls[0])
        self.assertIn("99.5 %(2)", graph)
        self.assertIn("12 months", graph)
        self.assertIn("원문 대조 필요", graph)

    def test_exact_matching_merged_regions_do_not_require_unit_width_columns(self):
        rows = passport(results=["101.3%", "100.8%", ""])
        regions = [(1, 2), (3, 2), (5, 1), (6, 2), (8, 2)]
        rows[0] = pdf_row(["Product:", "Example tablets Batch No.:", "EXAMPLE-011"], 1,
                          spans=[(1, 2), (3, 5), (8, 2)])
        rows[2] = pdf_row(["", "Duration of Stab. (months)", "TO", "12 months", "24 months"], 3,
                          spans=regions)
        rows[4] = pdf_row(["", "Specifications", ""], 5,
                          spans=[(1, 2), (3, 2), (5, 5)])
        rows[5] = pdf_row(["Parameters tested", ""], 6, spans=[(1, 2), (3, 7)])
        rows[6] = pdf_row(["Assay", "At release / at shelf life", ""], 7,
                          spans=[(1, 2), (3, 2), (5, 5)])
        rows[7] = pdf_row(["Assay of Example (%)", "95-105 / 90-110", "101.3%", "100.8%", ""], 8,
                          spans=regions)
        result = metrics(rows)
        self.assertEqual([row["value"] for row in result], [101.3, 100.8, None])
        self.assertEqual([row["result"] for row in result], ["101.3%", "100.8%", ""])
        self.assertEqual([row["timepoint_source_ref"]["timepoint_span"] for row in result], [1, 2, 2])
        self.assertEqual([row["source_ref"]["result_cell"] for row in result], [3, 4, 5])
        self.assertTrue(all(row["comparison"] == "unassessed" for row in result))
        changed = deepcopy(rows)
        changed[-1]["source_ref"]["grid_cells"][3]["span"] = 1
        self.assertEqual(metrics(changed), [])
        changed = deepcopy(rows)
        changed[-1]["source_ref"]["grid_cells"][0]["span"] = 1
        self.assertEqual(metrics(changed), [])

    def test_two_time_labels_in_one_header_region_are_not_numerically_split(self):
        rows = passport()
        rows[2] = pdf_row(["Duration of Stab. (months)", "TO 12 months", "24 months"], 3,
                          spans=[(1, 2), (3, 2), (5, 1)])
        self.assertEqual(metrics(rows), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
