"""Compact navigation keeps every source version, value and evidence scope."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_comparison_board import (build_comparison_board, is_planned, lookup_cell,
                                   test_family, usable_source, verification_required)
from ctd_test_catalog import build_test_catalog


def control(index=1, **values):
    return {"id": "record_" + str(index), "test": "Assay", "criterion": "95–105%", "result": "99%",
            "entity": "product", "unit": "%", "basis": "label claim", "method": "Fictional HPLC",
            "document_id": "synthetic", "document_name": "synthetic.pdf", "location": f"Page 1, table 1, row {index}",
            "source_ref": {"format": "pdf", "page": 1, "table": 1, "row": index}, **values}


def model(*controls):
    return build_comparison_board(build_test_catalog(list(controls)))


class ComparisonBoard(unittest.TestCase):
    def test_navigation_topics_never_join_api_and_product_records(self):
        board = model(control(1, entity="substance", criterion="96–104%", basis="dry basis"), control(2))
        row = board["rows"][0]
        self.assertEqual(row["id"], "assay")
        self.assertEqual(row["present_entities"], ["substance", "product"])
        self.assertEqual(row["cells"]["substance"]["entries"][0]["criterion"], "96–104%")
        self.assertEqual(row["cells"]["product"]["entries"][0]["criterion"], "95–105%")
        self.assertNotEqual(row["cells"]["substance"]["entry_ids"], row["cells"]["product"]["entry_ids"])
        self.assertNotIn("comparison", row)

    def test_every_catalogue_entry_is_reachable_exactly_once(self):
        original = build_test_catalog([control(1, entity="substance"), control(2), control(3, entity=""),
                                       control(4, entity="reference_standard"), control(5, test="Unknown X")])
        board = build_comparison_board(original)
        cells = [c for row in board["rows"] for c in row["cells"].values()] + [board["unassigned"]]
        ids = [value for cell in cells for value in cell["entry_ids"]]
        self.assertCountEqual(ids, [entry["id"] for entry in original])
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(board["entries"], original)

    def test_unknown_entity_is_not_inferred_from_its_test_or_filename(self):
        board = model(control(1, entity="unassigned", document_name="API product assay.pdf"))
        self.assertEqual(board["rows"], [])
        self.assertEqual(board["unassigned"]["entry_count"], 1)
        self.assertEqual(board["counts"]["substance_entries"], 0)
        self.assertEqual(board["counts"]["product_entries"], 0)

    def test_unknown_labels_remain_distinct_under_bounded_other_topic(self):
        board = model(*[control(i + 1, test=f"Unmapped special test {i}") for i in range(80)])
        self.assertEqual(len(board["rows"]), 1)
        cell = lookup_cell(board, "other|product")
        self.assertEqual(cell["entry_count"], 80)
        self.assertEqual(len(cell["groups"]), 80)
        self.assertEqual(len({g["id"] for g in cell["groups"]}), 80)

    def test_overview_has_at_most_ten_present_rows(self):
        names = ["Identification", "Assay", "Related substances", "Water", "Dissolution", "Content uniformity",
                 "Sterility", "Appearance", "Potency", "Unmapped specialised test"]
        board = model(*[control(i + 1, test=label) for i, label in enumerate(names)])
        self.assertEqual(len(board["rows"]), 10)
        self.assertEqual(board["counts"]["entry_count"], 10)
        self.assertTrue(all(set(row["cells"]) == {"substance", "product"} for row in board["rows"]))

    def test_narrow_known_aliases_do_not_classify_prose_or_unknown_tests(self):
        self.assertEqual(test_family("함량균일성시험")["family"], "uniformity")
        self.assertEqual(test_family("Assay (% dry basis)")["family"], "assay")
        self.assertEqual(test_family("AS 함량시험")["family"], "assay")
        self.assertEqual(test_family("The assay procedure was revised")["family"], "other")
        self.assertEqual(test_family("Unknown content requirement")["family"], "other")

    def test_source_list_prefix_and_explicit_child_label_keep_the_parent_topic(self):
        for label, expected in (("B.\t함량시험 · Antisense", "assay"), ("성상시험 · 색깔", "physical"),
                                ("C.\t유연물질 확인시험 · 유연 A", "impurities"), ("pH측정시험", "physical"),
                                ("개개 유연물질의 합", "impurities"), ("유연 B", "impurities")):
            with self.subTest(label=label):
                self.assertEqual(test_family(label)["family"], expected)

    def test_display_hierarchy_never_promotes_a_standalone_limit_or_unknown_parent(self):
        for label in ("B.\t≤3.0%", "5.0% · Assay", "Unknown parent · Assay", "A.\t5 mg/kg/day", "5.0"):
            with self.subTest(label=label):
                self.assertEqual(test_family(label)["family"], "other")

    def test_parent_navigation_does_not_remove_child_analyte_from_retained_data(self):
        originals = [control(1, test="B.\t함량시험 · Antisense", analyte="Antisense", strand="AS"),
                     control(2, test="B.\t함량시험 · Sense", analyte="Sense", strand="S", method="Different method")]
        entries = build_test_catalog(originals)
        cell = lookup_cell(build_comparison_board(entries), "assay|product")
        self.assertEqual(cell["entries"], entries)
        self.assertEqual(cell["test_labels"], [row["test"] for row in originals])
        self.assertEqual(len(cell["groups"]), 2)
        self.assertEqual([v["analyte"] for v in cell["criterion_variants"]], ["Antisense", "Sense"])

    def test_same_limits_in_different_versions_and_methods_stay_separate(self):
        a = control(1, document_id="v1", document_name="v1.pdf", method="Method A")
        b = control(1, id="r2", document_id="v2", document_name="v2.pdf", method="Method B")
        board = model(a, b)
        cell = lookup_cell(board, "assay|product")
        self.assertEqual(cell["criterion_count"], 2)
        self.assertEqual(cell["variant_count"], 2)
        self.assertEqual([v["method"] for v in cell["criterion_variants"]], ["Method A", "Method B"])
        self.assertEqual([v["document_id"] for v in cell["criterion_variants"]], ["v1", "v2"])

    def test_units_basis_and_long_criteria_are_never_normalised_or_clipped(self):
        criterion = "Match the complete fictional approved qualitative description; " + "detail " * 100
        board = model(control(1, criterion=criterion, unit="mg/g", basis="as is"), control(2, criterion="95–105%", unit="%", basis="dry basis"))
        cell = lookup_cell(board, "assay|product")
        self.assertEqual(cell["criterion_variants"][0]["criterion"], criterion)
        self.assertEqual([(v["unit"], v["basis"]) for v in cell["criterion_variants"]], [("mg/g", "as is"), ("%", "dry basis")])

    def test_zero_nd_and_qualitative_results_are_reported_records_without_pass(self):
        board = model(control(1, result=0), control(2, result="ND"), control(3, result="Conforms"), control(4, result=""), control(5, result=None))
        cell = lookup_cell(board, "assay|product")
        self.assertEqual(cell["record_count"], 5)
        self.assertEqual(cell["result_count"], 3)
        self.assertNotIn("pass", cell)
        self.assertNotIn("within", cell)

    def test_planned_values_are_not_counted_as_observed_results(self):
        board = model(control(1, status="planned"), control(2, status="planned_as_stated"), control(3, status="reported"))
        cell = lookup_cell(board, "assay|product")
        self.assertEqual(cell["planned_count"], 2)
        self.assertEqual(cell["result_count"], 1)
        self.assertEqual(cell["record_count"], 3)

    def test_unrecognized_narrative_does_not_implicitly_change_record_status(self):
        record = control(1, note="A planned later study is discussed separately.")
        self.assertFalse(is_planned(record))
        self.assertEqual(model(record)["counts"]["result_count"], 1)

    def test_ocr_in_nested_header_or_context_is_carried_to_cell(self):
        a = control(1, header_evidence={"source_ref": {"format": "pdf", "page": 1, "ocr": True}})
        b = control(2, result_source_ref={"format": "pdf", "page": 1, "verification": "ocr_unverified"})
        board = model(a, b, control(3))
        self.assertEqual(lookup_cell(board, "assay|product")["unverified_count"], 2)
        self.assertTrue(verification_required(a))
        self.assertEqual(board["counts"]["evidence_count"], 3)

    def test_filenames_and_free_locations_do_not_create_evidence_links(self):
        self.assertFalse(usable_source({"document_name": "something.pdf", "location": "Page 9"}))
        self.assertFalse(usable_source({"document_name": "something.pdf", "source_ref": {"format": "pdf", "page": 9, "reference_limited": True}}))
        self.assertFalse(usable_source({"document_name": "something.pdf", "source_ref": {"format": "pdf", "page": True}}))
        self.assertFalse(usable_source({"source_ref": {"format": "pdf", "page": 9}}))

    def test_supported_exact_source_locations_are_usable_but_not_verified(self):
        references = [{"format": "pdf", "page": 2, "ocr": True}, {"format": "docx", "paragraph": 3},
                      {"format": "docx", "table": 2, "row": 4}, {"format": "xlsx", "sheet": "A", "row": 2},
                      {"format": "txt", "line": 8}]
        for ref in references:
            with self.subTest(ref=ref):
                self.assertTrue(usable_source({"document_id": "d", "source_ref": ref}))

    def test_incomplete_source_is_retained_and_counted_as_unlocated(self):
        board = model(control(1, source_ref={}), control(2))
        cell = lookup_cell(board, "assay|product")
        self.assertEqual(cell["entry_count"], 2)
        self.assertEqual(cell["evidence_count"], 1)
        self.assertEqual(cell["unlocated_count"], 1)

    def test_lookup_rejects_unknown_or_partial_cell_ids(self):
        board = model(control(1), control(2, entity="unassigned"))
        self.assertIsNotNone(lookup_cell(board, "assay|product"))
        self.assertIsNotNone(lookup_cell(board, "assay|substance"))
        self.assertIsNotNone(lookup_cell(board, "unassigned|unassigned"))
        for key in ("assay", "product", "assay|product|extra", "missing|product", None):
            self.assertIsNone(lookup_cell(board, key))

    def test_no_input_mutation_and_detached_record_copies(self):
        entries = build_test_catalog([control(1, future_context={"review": ["unconfirmed"]})])
        saved = deepcopy(entries)
        board = build_comparison_board(entries)
        self.assertEqual(entries, saved)
        board["entries"][0]["records"][0]["future_context"]["review"].append("changed")
        self.assertEqual(entries, saved)

    def test_source_member_order_and_repeated_batches_remain_preserved(self):
        rows = [control(1, batch="B"), control(1, id="different-record", batch="A", result="101%")]
        entries = build_test_catalog(rows)
        board = build_comparison_board(entries)
        cell = lookup_cell(board, "assay|product")
        self.assertEqual(cell["entry_count"], 1)
        self.assertEqual([r["batch"] for r in cell["entries"][0]["records"]], ["B", "A"])
        self.assertEqual(cell["record_count"], 2)

    def test_empty_and_json_roundtrip_are_explicit(self):
        board = build_comparison_board([])
        self.assertEqual(board["rows"], [])
        self.assertEqual(board["unassigned"]["entry_count"], 0)
        self.assertEqual(board["counts"]["entry_count"], 0)
        self.assertEqual(json.loads(json.dumps(board, ensure_ascii=False)), board)

    def test_invalid_entries_or_duplicate_ids_are_not_silently_joined(self):
        for entries in (None, [{"id": "x", "records": [1]}], [{"id": "x"}]):
            with self.assertRaises(TypeError):
                build_comparison_board(entries)
        entries = build_test_catalog([control(1)])
        with self.assertRaises(ValueError):
            build_comparison_board(entries + entries)


if __name__ == "__main__":
    unittest.main(verbosity=2)
