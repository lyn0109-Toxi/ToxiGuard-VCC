"""Synthetic final-development-formula tests; no customer documents required."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_development_composition import extract_development_compositions


def row(values, page, table, number, *, bounds=(20, 180, 280, 380, 460), top=None):
    top = 80 + number * 20 if top is None else top
    count = len(values)
    return {"text": "\t".join(values), "location": f"Page {page}, table {table}, row {number}",
            "source_ref": {"format": "pdf", "page": page, "table": table, "row": number,
                           "cells": list(range(1, count + 1)),
                           "grid_cells": [{"column": col, "span": 1, "vertical_merge": ""}
                                          for col in range(1, count + 1)],
                           "bbox": [20, top, 460, top + 20],
                           "cell_bboxes": [[bounds[i], top, bounds[i + 1], top + 20]
                                           for i in range(count)]}}


def identity(page, *, product="Example 25 mg Tablet", version="3.2.P.2_1.0"):
    first = row([product, version], page, page * 10, 1, top=20)
    second = row(["3.2.P.2 Pharmaceutical Development", "May 2020"], page, page * 10, 2, top=40)
    return [first, second]


def body(page=4, table=41):
    return [row(["Example substance", "25.0", "50.0", "Drug substance"], page, table, 1),
            row(["Example binder", "24.0", "48.0", "Binder"], page, table, 2),
            row(["Example coating", "1.0", "2.0", "Coating agent"], page, table, 3),
            row(["Total", "50.0", "100", ""], page, table, 4)]


def section(units, *, document="example", code="3.2.P.2.3.1"):
    return {"id": "section-" + document, "document_id": document,
            "document_name": "Synthetic development.pdf", "kind": "content", "code": code,
            "source_units": units}


def fixture():
    header = {"text": "Table 3.2.P.2.3.1-8. The final formulation of Example tablet\n"
                      "Amount (mg)/Tablet Content Ratio (%) Function\n"
                      "CTD-Module 3 - Body of Data / Drug Product",
              "location": "Page 3", "source_ref": {"format": "pdf", "page": 3, "text_mode": "layout"}}
    return [section(identity(3) + [header] + identity(4) + body())]


class DevelopmentCompositionChecks(unittest.TestCase):
    def test_cross_page_formula_retains_amount_role_context_and_both_sources(self):
        sections = fixture()
        saved = deepcopy(sections)
        result = extract_development_compositions(sections)
        self.assertEqual(len(result), 3)
        self.assertEqual([item["amount"] for item in result], ["25.0 mg/Tablet", "24.0 mg/Tablet", "1.0 mg/Tablet"])
        self.assertEqual([item["function"] for item in result], ["Drug substance", "Binder", "Coating agent"])
        self.assertEqual(result[0]["content_ratio_raw"], "50.0")
        self.assertEqual(result[0]["composition_context"], "development_final_formula")
        self.assertEqual(result[0]["source_ref"]["page"], 4)
        self.assertEqual(result[0]["source_ref"]["amount_cell"], 2)
        self.assertEqual(result[0]["header_evidence"]["source_ref"]["page"], 3)
        self.assertIn("final formulation", result[0]["development_context_evidence"]["text"])
        self.assertEqual(result[0]["formula_total_evidence"]["text"], "Total\t50.0\t100\t")
        self.assertEqual(result[0]["page_continuation_evidence"]["header_geometry"], "unavailable_for_layout_text_header")
        self.assertEqual(sections, saved)

    def test_different_products_versions_and_development_dates_do_not_bridge(self):
        for old, new in [("Example 25 mg Tablet", "Other 25 mg Tablet"),
                         ("3.2.P.2_1.0", "3.2.P.2_2.0"), ("May 2020", "May 2021")]:
            sections = fixture()
            for source in sections[0]["source_units"]:
                if source["source_ref"]["page"] == 4:
                    source["text"] = source["text"].replace(old, new)
            self.assertEqual(extract_development_compositions(sections), [])

    def test_document_or_page_gaps_and_missing_development_header_are_rejected(self):
        sections = fixture()
        units = sections[0]["source_units"]
        self.assertEqual(extract_development_compositions([section(units[:3], document="first"), section(units[3:], document="other")]), [])
        sections = fixture()
        for source in sections[0]["source_units"][3:]:
            source["source_ref"]["page"] = 5
        self.assertEqual(extract_development_compositions(sections), [])
        sections = fixture()
        del sections[0]["source_units"][4]
        self.assertEqual(extract_development_compositions(sections), [])

    def test_final_caption_terminal_unit_header_and_complete_sources_are_required(self):
        for old, new in [("final formulation", "initial formulation"), ("(mg)/Tablet", "(kg)/Batch"),
                         ("Function", "Reference drug")]:
            sections = fixture()
            sections[0]["source_units"][2]["text"] = sections[0]["source_units"][2]["text"].replace(old, new)
            self.assertEqual(extract_development_compositions(sections), [])
        for field in ["truncated", "trailing_line_incomplete"]:
            sections = fixture()
            sections[0]["source_units"][2][field] = True
            self.assertEqual(extract_development_compositions(sections), [])
        sections = fixture()
        sections[0]["source_units"][2]["text"] += "\nAdditional unrelated section"
        self.assertEqual(extract_development_compositions(sections), [])

    def test_initial_comparative_and_batch_tables_cannot_supply_the_final_formula(self):
        for replacements in [("25.0", "25.0 kg"), ("Drug substance", "Reference"),
                             ("Example substance", "Formula #1"), ("50.0", "50.0 / 45.0")]:
            sections = fixture()
            source = sections[0]["source_units"][5]
            source["text"] = source["text"].replace(*replacements)
            self.assertEqual(extract_development_compositions(sections), [])

    def test_intervening_table_or_body_text_prevents_headerless_continuation(self):
        sections = fixture()
        sections[0]["source_units"].insert(5, row(["Other", "2", "4", "Binder"], 4, 40, 1))
        self.assertEqual(extract_development_compositions(sections), [])
        sections = fixture()
        sections[0]["source_units"].insert(5, {"text": "A different experiment follows.", "location": "Page 4",
                                             "source_ref": {"format": "pdf", "page": 4}})
        self.assertEqual(extract_development_compositions(sections), [])

    def test_missing_total_invalid_row_and_ambiguous_column_positions_are_rejected(self):
        sections = fixture()
        sections[0]["source_units"].pop()
        self.assertEqual(extract_development_compositions(sections), [])
        for mutation in ["gap", "geometry", "blank", "multiple", "merged", "partial"]:
            sections = fixture()
            source = sections[0]["source_units"][6]
            if mutation == "gap":
                source["source_ref"]["row"] = 8
            elif mutation == "geometry":
                source["source_ref"]["cell_bboxes"][1][0] += 10
            elif mutation == "blank":
                source["text"] = source["text"].replace("24.0", "")
            elif mutation == "multiple":
                source["text"] = source["text"].replace("24.0", "24.0 23.0")
            elif mutation == "merged":
                source["source_ref"]["grid_cells"][1]["span"] = 2
            else:
                source["truncated"] = True
            self.assertEqual(extract_development_compositions(sections), [], mutation)

    def test_raw_zeroes_ratios_and_ocr_verification_are_preserved_without_recalculation(self):
        sections = fixture()
        source = sections[0]["source_units"][6]
        source["text"] = "Example binder\t0.0\t0.0\tBinder"
        source["source_ref"].update(ocr=True, verification="ocr_unverified")
        result = extract_development_compositions(sections)
        self.assertEqual(result[1]["amount_raw"], "0.0")
        self.assertEqual(result[1]["content_ratio_raw"], "0.0")
        self.assertTrue(result[1]["verification_required"])
        self.assertEqual(result[1]["source_verification"], "ocr_unverified")
        self.assertNotIn("comparison", result[1])

    def test_same_page_structured_header_uses_its_own_final_caption(self):
        units = identity(3)
        units.append({"text": "Table 3.2.P.2.3.1-8. The final formulation of Example tablet",
                      "location": "Page 3", "source_ref": {"format": "pdf", "page": 3}})
        units.append(row(["Component", "Amount (mg)/Tablet", "Content Ratio (%)", "Function"], 3, 31, 1))
        rows = body(3, 31)
        for source in rows:
            source["source_ref"]["row"] += 1
        units += rows
        result = extract_development_compositions([section(units)])
        self.assertEqual(len(result), 3)
        self.assertNotIn("page_continuation_evidence", result[0])
        units[2]["text"] = "Table 3.2.P.2.3.1-8. Comparative formulation of Example tablet"
        self.assertEqual(extract_development_compositions([section(units)]), [])

    def test_semantic_section_splits_preserve_the_physical_table(self):
        units = fixture()[0]["source_units"]
        result = extract_development_compositions([section(units[:6]), section(units[6:])])
        self.assertEqual(len(result), 3)
        self.assertEqual(result[1]["source_ref"]["row"], 2)
        self.assertEqual(extract_development_compositions([section(units), section(deepcopy(units))]), result)


if __name__ == "__main__":
    unittest.main()
