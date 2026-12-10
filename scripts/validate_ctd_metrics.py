"""Synthetic same-row CTD table evidence and conservative comparison tests."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_metrics import MAX_ENTRIES, extract_ctd_metrics


def section(text, **overrides):
    return {"id": "fixture-section", "code": "3.2.P.5.1", "title": "Synthetic specification",
            "document_id": "fixture-document", "document_name": "Synthetic source.txt", "location": "Fixture p7",
            "text": text, "source_ref": {"format": "pdf", "page": 7}, "kind": "content", **overrides}


def one(criterion, result, test="Assay (dry basis, %)", **overrides):
    records = extract_ctd_metrics([section(f"Test\tAcceptance criteria\tResult\n{test}\t{criterion}\t{result}", **overrides)])
    if len(records) != 1:
        raise AssertionError(records)
    return records[0]


class CTDMetricsChecks(unittest.TestCase):
    def test_ranges_and_inclusive_boundaries(self):
        for result, expected in (("98.0", "within"), ("102", "within"), ("97.99", "outside"), ("102.01", "outside")):
            with self.subTest(result=result):
                row = one("98.0–102.0", result)
                self.assertEqual(row["comparison"], expected)
                self.assertEqual((row["lower"], row["upper"], row["unit"], row["basis"]), (98, 102, "%", "dry"))
        for delimiter in ("~", "～", "-", " to "):
            self.assertEqual(one("98" + delimiter + "102", "99")["comparison"], "within")

    def test_limits_and_zero_are_not_missing(self):
        for criterion, value, expected in (("≤ 1.0", "1", "within"), ("<=1", "1.01", "outside"),
                                            (">=98", "98", "within"), ("≥98", "97", "outside"),
                                            ("NMT 1", "0", "within"), ("NLT 1", "0", "outside"),
                                            ("1 이하", "1", "within"), ("1 이상", "1", "within"),
                                            ("<1", "1", "outside"), (">1", "1", "outside")):
            with self.subTest(criterion=criterion, value=value):
                row = one(criterion, value)
                self.assertEqual(row["comparison"], expected)
                self.assertEqual(row["value"], float(value))
        self.assertEqual(one("-5--1", "-2")["comparison"], "within")

    def test_reporting_basis_must_be_declared_and_comparable(self):
        row = one("98-102%", "99%", test="Assay")
        self.assertEqual((row["comparison"], row["reason"]), ("unassessed", "basis_not_declared"))
        row = one("98-102% (dry basis)", "99% (as-is basis)", test="Assay")
        self.assertEqual(row["comparison"], "unassessed")
        self.assertEqual(row["reason"], "reporting_basis_mismatch")
        row = one("98-102% (dry basis)", "99%", test="Assay")
        self.assertEqual(row["reason"], "basis_not_declared")
        row = one("98-102%", "99%", test="Assay (dry/as-is basis)")
        self.assertEqual(row["reason"], "ambiguous_reporting_basis")
        self.assertEqual(one("98-102% of label claim", "99% of label claim", test="Assay")["comparison"], "within")

    def test_units_not_inferred_from_criterion_or_converted(self):
        row = one("≤ 1 mg/mL (as-is)", "0.9 ug/mL (as-is)", test="Impurity")
        self.assertEqual(row["reason"], "unit_mismatch")
        row = one("≤ 1% (dry basis)", "0.9 (dry basis)", test="Impurity")
        self.assertEqual(row["reason"], "unit_not_declared")
        row = one("≤1 mg/mL", "0.9 mg/mL", test="Impurity (as-is)")
        self.assertEqual(row["comparison"], "within")
        row = one("≤1 %w/w", "0.9 %w/v", test="Impurity (as-is)")
        self.assertEqual(row["reason"], "unit_mismatch")
        self.assertEqual(one("≤1 µg/mL", "1 ug/mL", test="Impurity (as-is)")["comparison"], "within")

    def test_censored_blank_dash_nd_and_qualitative_stay_raw(self):
        for result in ("", "-", "--", "—", "ND", "N/D", "<LOQ", "<0.5%", "적합", "Conforms"):
            with self.subTest(result=result):
                row = one("≤1", result)
                self.assertEqual(row["result"], result)
                self.assertIsNone(row["value"])
                self.assertEqual(row["comparison"], "unassessed")
        row = extract_ctd_metrics([section("Test|Acceptance criteria|Result\nAssay (dry basis, %)|≤1|")])[0]
        self.assertEqual(row["result"], "")

    def test_multiple_batch_result_columns_remain_separate(self):
        text = "|시험항목|기준|결과 (Batch A001)|결과 (Batch B002)|\n|---|---|---|---|\n|함량 (건조물 기준, %)|98~102|99.1|103.0|"
        rows = extract_ctd_metrics([section(text)])
        self.assertEqual([row["batch"] for row in rows], ["A001", "B002"])
        self.assertEqual([row["comparison"] for row in rows], ["within", "outside"])
        self.assertNotEqual(rows[0]["id"], rows[1]["id"])
        self.assertEqual([row["evidence_ref"]["result_column"] for row in rows], [3, 4])

    def test_batch_column_and_ambiguous_batch_identity(self):
        text = "Test\tAcceptance criteria\tBatch\tResult\nAssay (as-is, %)\t98-102\tLOT-1\t100"
        row = extract_ctd_metrics([section(text)])[0]
        self.assertEqual((row["batch"], row["comparison"]), ("LOT-1", "within"))
        text = text.replace("\tResult", "\tResult (Batch OTHER)")
        row = extract_ctd_metrics([section(text)])[0]
        self.assertEqual((row["batch"], row["comparison"], row["reason"]), ("", "unassessed", "ambiguous_batch_identity"))
        ambiguous = "Test|Acceptance criteria|Result|Result\nAssay (as-is, %)|98-102|100|101"
        self.assertEqual(extract_ctd_metrics([section(ambiguous)]), [])

    def test_batch_identifier_is_not_a_reporting_basis_or_unit_declaration(self):
        text = "Test|Acceptance criteria|Result (Batch DRY-001)\nAssay|98-102% (dry basis)|99%"
        row = extract_ctd_metrics([section(text)])[0]
        self.assertEqual(row["batch"], "DRY-001")
        self.assertEqual((row["comparison"], row["reason"]), ("unassessed", "basis_not_declared"))
        text = "Test|Acceptance criteria|Result (Batch MG)\nAssay (as-is)|≤1mg|0.5"
        row = extract_ctd_metrics([section(text)])[0]
        self.assertEqual((row["comparison"], row["reason"]), ("unassessed", "unit_not_declared"))

    def test_header_and_explicit_unit_basis_columns_apply_to_both_sides(self):
        text = "Test (as-is)\tAcceptance criteria (%)\tResult (%)\nAssay\t98-102\t100"
        self.assertEqual(extract_ctd_metrics([section(text)])[0]["comparison"], "within")
        text = "Test|Acceptance criteria|Result|Unit|Basis\nAssay|98-102|100|%|dry basis"
        row = extract_ctd_metrics([section(text)])[0]
        self.assertEqual((row["comparison"], row["unit"], row["basis"]), ("within", "%", "dry"))

    def test_prose_toc_and_unrelated_paragraphs_do_not_create_metrics(self):
        prose = "Assay acceptance criteria 98-102%. The result from another experiment is 99%."
        self.assertEqual(extract_ctd_metrics([section(prose)]), [])
        table = "Test|Acceptance criteria|Result\nAssay (dry basis, %)|98-102|99"
        self.assertEqual(extract_ctd_metrics([section(table, kind="toc")]), [])
        self.assertEqual(len(extract_ctd_metrics([section(table, kind="unclassified")])), 1)
        interrupted = "Test|Acceptance criteria|Result\nUnrelated statement\nAssay (dry basis, %)|98-102|99"
        self.assertEqual(extract_ctd_metrics([section(interrupted)]), [])
        whitespace_only = "Test Acceptance criteria Result\nAssay (dry basis, %) 98-102 99"
        self.assertEqual(extract_ctd_metrics([section(whitespace_only)]), [])

    def test_pdf_space_layout_requires_explicit_headers_and_same_row_columns(self):
        text = "   Test                       Acceptance criteria           Result\n   Assay (dry basis, %)       98-102                         99.5\n   Impurity (dry basis, %)    ≤ 1.0                          1.1"
        rows = extract_ctd_metrics([section(text)])
        self.assertEqual([row["comparison"] for row in rows], ["within", "outside"])
        self.assertEqual([row["value"] for row in rows], [99.5, 1.1])
        self.assertEqual(rows[0]["evidence_ref"]["text_line"], 2)
        prose = "Test method is reviewed  acceptance criteria are discussed  result is unknown\nAssay (dry basis, %)  98-102  99"
        self.assertEqual(extract_ctd_metrics([section(prose)]), [])

    def test_space_layout_multiple_batch_columns_and_missing_cells(self):
        header = "시험항목                   기준         결과 (Batch A)     결과 (Batch B)"
        rows = extract_ctd_metrics([section(header + "\n함량 (건조물 기준, %)      98~102       99.5               103.0")])
        self.assertEqual([row["batch"] for row in rows], ["A", "B"])
        self.assertEqual([row["comparison"] for row in rows], ["within", "outside"])
        missing = header + "\n함량 (건조물 기준, %)      98~102       99.5"
        self.assertEqual(extract_ctd_metrics([section(missing)]), [])

    def test_space_layout_column_wraps_are_not_joined_or_guessed(self):
        header = "Test                     Acceptance criteria       Result"
        missing = header + "\nAssay (dry basis, %)     98-102\n                                                   99.5"
        self.assertEqual(extract_ctd_metrics([section(missing)]), [])
        wrapped = header + "\nAssay (dry basis, %)     98-102                    99.5\n                                                   (as-is; not corrected)"
        row = extract_ctd_metrics([section(wrapped)])[0]
        self.assertEqual(row["result"], "99.5")
        self.assertEqual(row["comparison"], "unassessed")
        self.assertEqual(row["reason"], "possible_wrapped_layout_cell")
        self.assertIsNone(row["value"])

    def test_multi_column_page_tables_and_mixed_layout_do_not_cross_map(self):
        text = "Test  Acceptance criteria  Result       Test  Acceptance criteria  Result\nA (dry basis, %)  ≤1  0.5         B (dry basis, %)  ≤2  1"
        self.assertEqual(extract_ctd_metrics([section(text)]), [])
        mixed = "Test|Acceptance criteria|Result\nAssay (dry basis, %)   98-102   100"
        self.assertEqual(extract_ctd_metrics([section(mixed)]), [])

    def test_line_source_offsets_override_section_location_without_mutation(self):
        header = "Test|Acceptance criteria|Result\n"
        row = "Assay (dry basis, %)|98-102|99"
        sources = [{"offset": 0, "length": len(header.rstrip()), "text": header.rstrip(), "location": "DOCX Table 2 row 1", "source_ref": {"format": "docx", "table": 2, "row": 1}},
                   {"offset": len(header), "length": len(row), "text": row, "location": "DOCX Table 2 row 5", "source_ref": {"format": "docx", "table": 2, "row": 5}}]
        source = section(header + row, line_sources=sources)
        original = deepcopy(source)
        metric = extract_ctd_metrics([source])[0]
        self.assertEqual(metric["location"], "DOCX Table 2 row 5")
        self.assertEqual(metric["source_ref"], sources[1]["source_ref"])
        self.assertEqual(metric["header_source_ref"], sources[0]["source_ref"])
        self.assertEqual(metric["evidence_ref"]["text_start"], len(header))
        self.assertEqual(source, original)
        metric["source_ref"]["row"] = 99
        self.assertEqual(source, original)
        alternative = section(header + row, source_units=sources)
        self.assertEqual(extract_ctd_metrics([alternative])[0]["location"], "DOCX Table 2 row 5")

    def test_foreign_table_headers_and_ambiguous_source_spans_are_not_comparable(self):
        header = "Test|Acceptance criteria|Result\n";row = "Assay (dry basis, %)|98-102|99"
        source = section(header + row, line_sources=[
            {"offset": 0, "length": len(header.rstrip()), "source_ref": {"format": "docx", "table": 1}},
            {"offset": len(header), "length": len(row), "source_ref": {"format": "docx", "table": 2}}])
        self.assertEqual(extract_ctd_metrics([source]), [])
        source["line_sources"] = [{"offset": 0, "length": len(header + row), "location": "A"},
                                  {"offset": 0, "length": len(header + row), "location": "B"}]
        record = extract_ctd_metrics([source])[0]
        self.assertEqual(record["comparison"], "unassessed")
        self.assertEqual(record["reason"], "ambiguous_row_source_location")

    def test_ids_are_stable_results_are_bounded_and_no_approval_is_created(self):
        text = "Test|Acceptance criteria|Result\n" + "\n".join(f"Fixture{i} (dry basis, %)|≤1|0" for i in range(MAX_ENTRIES + 20))
        data = [section(text)]
        first = extract_ctd_metrics(data)
        self.assertEqual(len(first), MAX_ENTRIES)
        self.assertEqual(first, extract_ctd_metrics(data))
        self.assertEqual(len({row["id"] for row in first}), MAX_ENTRIES)
        self.assertTrue(all(row["comparison"] == "within" for row in first))
        self.assertTrue(all("not a release" in row["comparison_note"] for row in first))
        self.assertTrue(all("gate" not in row and "approved" not in row and "run_id" not in row for row in first))
        json.dumps(first, allow_nan=False)

    def test_nonfinite_underflow_complex_or_reversed_limits_are_unassessed(self):
        for criterion, result in (("1-0", "0.5"), ("≤1 or ≤2", "1"), ("≤1", "NaN"), ("≤1", "Inf"), ("≤1", "1e9999"), ("≤1", "1e-9999")):
            with self.subTest(criterion=criterion, result=result):
                row = one(criterion, result)
                self.assertEqual(row["comparison"], "unassessed")
                json.dumps(row, allow_nan=False)

    def test_truncated_source_tail_is_unassessed_even_with_complete_line_sources(self):
        header = "Test|Acceptance criteria|Result\n"
        complete = "Earlier (dry basis, %)|98-102|99\n"
        clipped = "Clipped (dry basis, %)|98-102|100"
        text = header + complete + clipped
        # The line locator does not carry the parent's truncation flag.
        sources, offset = [], 0
        for line in text.splitlines(keepends=True):
            sources.append({"offset": offset, "length": len(line), "text": line.rstrip("\n"),
                            "location": "Fixture row", "source_ref": {"format": "pdf", "page": 7}})
            offset += len(line)
        item = section(text, source_units=[{"offset": 0, "length": len(text), "text": text,
                                            "source_ref": {"format": "pdf", "page": 7}, "truncated": True}], line_sources=sources)
        original = deepcopy(item)
        records = extract_ctd_metrics([item])
        self.assertEqual(records[0]["comparison"], "within")
        self.assertTrue(records[0]["evidence_ref"]["row_complete"])
        self.assertEqual(records[1]["comparison"], "unassessed")
        self.assertEqual(records[1]["reason"], "truncated_source_row")
        self.assertEqual(records[1]["result"], "100")
        self.assertIsNone(records[1]["value"])
        self.assertFalse(records[1]["evidence_ref"]["row_complete"])
        self.assertEqual(item, original)

    def test_truncation_at_newline_keeps_complete_rows_and_explicit_incomplete_lines_block(self):
        text = "Test|Acceptance criteria|Result\nAssay (dry basis, %)|98-102|100\n"
        item = section(text, source_units=[{"offset": 0, "length": len(text), "text": text, "truncated": True}])
        self.assertEqual(extract_ctd_metrics([item])[0]["comparison"], "within")
        start = text.index("Assay")
        item["line_sources"] = [{"offset": start, "length": len(text) - start, "text": text[start:], "complete": False}]
        self.assertEqual(extract_ctd_metrics([item])[0]["reason"], "truncated_source_row")

    def test_truncated_header_cannot_supply_declarations_to_a_complete_later_row(self):
        header = "Test (dry basis)|Acceptance criteria (%)|Result (%)"
        row = "Assay|98-102|100\n"
        item = section(header + "\n" + row, source_units=[
            {"offset": 0, "length": len(header), "text": header, "truncated": True},
            {"offset": len(header) + 1, "length": len(row), "text": row, "truncated": False}])
        record = extract_ctd_metrics([item])[0]
        self.assertEqual(record["reason"], "truncated_table_header")
        self.assertEqual(record["comparison"], "unassessed")
        self.assertTrue(record["evidence_ref"]["row_complete"])
        self.assertFalse(record["evidence_ref"]["header_complete"])
        self.assertIsNone(record["value"])

    def test_real_ctd_section_bound_does_not_promote_a_clipped_result(self):
        from ctd_review import build_ctd_review, MAX_SECTION_CHARS
        heading = "3.2.S.4.4 Batch analyses\n"
        header = "Test\tSpecification\tResult\n"
        row = "Assay\t98-102 % dried basis\t100 % dried basis"
        padding = "x" * (MAX_SECTION_CHARS - len(heading) - 1 - len(header) - len(row)) + "\n"
        text = heading + padding + header + row + " (estimated, not corrected)\n"
        data = build_ctd_review([{"file_id": "fixture-bound", "name": "Synthetic clipped table.txt", "result": {
            "status": "ok", "units": [{"text": text, "location": "Fixture line", "source_ref": {"format": "txt", "line": 1}}]}}])
        self.assertTrue(data["limited"])
        records = extract_ctd_metrics(data["sections"])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["result"], "100 % dried basis")
        self.assertEqual(records[0]["reason"], "truncated_source_row")
        self.assertEqual(records[0]["comparison"], "unassessed")
        self.assertIsNone(records[0]["value"])

    def test_metrics_own_character_bound_discards_the_incomplete_final_row(self):
        header = "Test|Acceptance criteria|Result\n"
        earlier = "Earlier (dry basis, %)|98-102|99\n"
        later = "Later (dry basis, %)|98-102|100 (estimated)\n"
        cutoff = len(header + earlier + later.split(" (estimated)")[0])
        with patch("ctd_metrics.MAX_SECTION_CHARS", cutoff):
            records = extract_ctd_metrics([section(header + earlier + later)])
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["test"], "Earlier (dry basis, %)")
        self.assertEqual(records[0]["comparison"], "within")


if __name__ == "__main__":
    unittest.main(verbosity=2)
