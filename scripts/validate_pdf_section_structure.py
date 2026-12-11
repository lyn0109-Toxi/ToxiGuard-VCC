"""PDF source chapters and table geometry remain distinct from CTD numbering."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_review import build_ctd_review


def unit(text, page=1, **source):
    return {"text": text, "location": f"Page {page}",
            "source_ref": {"format": "pdf", "page": page, "ocr": True,
                           "verification": "ocr_unverified", **source}}


def report(*units):
    return build_ctd_review([{"file_id": "synthetic", "name": "synthetic.pdf",
                              "result": {"status": "ok", "units": list(units)}}], "full")


class PDFSectionStructure(unittest.TestCase):
    def test_numeric_ocr_cells_do_not_create_module_one_sections(self):
        result = report(unit("1.17\t0.750\n1.00\t0.750\n1.1\t%\nReported observations"))
        self.assertTrue(all(not s["code"] for s in result["sections"]))
        self.assertEqual(len(result["sections"]), 1)
        self.assertIn("1.17\t0.750", result["sections"][0]["text"])

    def test_structured_pdf_table_row_stays_whole_and_keeps_ocr_provenance(self):
        header = unit("8 - METHODS AND SPECIFICATIONS\n8.1 - Specifications for 5 mg active formula")
        table = unit("Test\tMethod\nreference\tSpecifications\n1.17\t0.750\t1.1 %", table=4, row=1,
                     grid_cells=[{"column": 1, "span": 1}, {"column": 2, "span": 1}, {"column": 3, "span": 1}])
        original = deepcopy(table)
        result = report(header, table)
        self.assertTrue(all(not s["code"] for s in result["sections"]))
        source = next(source for s in result["sections"] for source in s["source_units"]
                      if source["source_ref"].get("table") == 4)
        self.assertEqual(source["text"], table["text"])
        self.assertEqual(source["source_ref"]["verification"], "ocr_unverified")
        self.assertEqual(source["source_ref"]["row"], 1)
        self.assertEqual(table, original)

    def test_english_report_chapters_keep_source_titles_without_inventing_ctd_codes(self):
        headings = ["1 - OBJECTIVES", "8 - METHODS AND SPECIFICATIONS",
                    "8.1 - Specifications for 5 mg active formula", "9.1 - Stability study",
                    "10 - RESULTS", "10.2 - Batch EXAMPLE-01 - Stored at 25 C 60 % RH",
                    "12 - CONCLUSION", "13 - CHANGE AND DEVIATION"]
        result = report(*[unit(heading + "\nComplete source narrative.", index + 1)
                          for index, heading in enumerate(headings)])
        sections = result["sections"]
        self.assertEqual([s["title"] for s in sections], headings)
        self.assertTrue(all(not s["code"] and s.get("heading_scheme") == "source_heading" for s in sections))
        self.assertTrue(all(s["source_ref"]["verification"] == "ocr_unverified" for s in sections))

    def test_true_ctd_leaf_headings_stay_canonical(self):
        headings = ["3.2.P.5.1 Specifications", "2.7.3 Summary of Clinical Efficacy",
                    "4.2.1 Pharmacology", "5.3.5.1 Study Reports of Controlled Clinical Studies"]
        result = report(*[unit(heading + "\nComplete source narrative.", n + 1) for n, heading in enumerate(headings)])
        self.assertEqual([s["code"] for s in result["sections"]], ["3.2.P.5.1", "2.7.3", "4.2.1", "5.3.5.1"])

    def test_numbered_test_items_and_narrative_are_not_report_chapters(self):
        text = "1- Single unspecified unidentified impurity\t≤0.2%\n2- Total impurities\t≤1.0%\n3 - Add the prepared solution to a flask."
        result = report(unit(text))
        self.assertEqual(len(result["sections"]), 1)
        self.assertEqual(result["sections"][0]["title"], "")
        self.assertEqual(result["sections"][0]["text"], text)

    def test_word_table_heading_behavior_is_unchanged(self):
        source = {"text": "3.2.P.5.4 Batch analyses\nReported table information.", "location": "Table 1",
                  "source_ref": {"format": "docx", "table": 1, "row": 1}}
        result = report(source)
        self.assertEqual(result["sections"][0]["code"], "3.2.P.5.4")


if __name__ == "__main__":
    unittest.main(verbosity=2)
