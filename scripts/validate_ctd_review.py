"""Synthetic CTD body, source-line, identity, scope and limitation checks."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import ctd_review as core


def unit(text, location="page 1", **source):
    return {"text": text, "location": location, "source_ref": source or {"page": 1}}


def doc(*units, id="fixture-a", name="synthetic.txt", status="ok", truncated=False):
    return {"file_id": id, "name": name, "result": {"status": status, "truncated": truncated, "units": list(units)}}


def check(result, code):
    return next(item for item in result["checklist"] if item["code"] == code)


class CTDReviewChecks(unittest.TestCase):
    def test_word_outline_headings_keep_legacy_roles_without_inventing_ctd_codes(self):
        source = doc(unit("원료", "paragraph 1", format="docx", paragraph=1, heading_level=1),
                     unit("시험기준", "paragraph 2", format="docx", paragraph=2, heading_level=2),
                     unit("Test\tSpecification\tMethod\nAssay\t98–102%\tHPLC", "table 1", format="docx", table=1, row=1),
                     unit("완제의약품", "paragraph 3", format="docx", paragraph=3, heading_level=1),
                     unit("Drug product reported controls.", "paragraph 4", format="docx", paragraph=4),
                     unit("제조", "paragraph 5", format="docx", paragraph=5, heading_level=0),
                     unit("Independent manufacturing narrative.", "paragraph 6", format="docx", paragraph=6))
        report = core.build_ctd_review([source])
        scoped = [section for section in report["sections"] if section.get("quality_scope")]
        self.assertEqual([section["quality_scope"]["entity"] for section in scoped], ["substance", "substance", "product"])
        self.assertTrue(all(not section["code"] for section in report["sections"]))
        self.assertNotIn("quality_scope", report["sections"][-1])
        self.assertEqual(check(report, "3.2.S.4.1")["status"], "not_identified")

    def test_ordinary_source_units_continue_past_section_size_without_losing_later_evidence(self):
        source = doc(unit("Unnumbered source introduction."),
                     *[unit("Complete source narrative " + str(i) + ".", "paragraph " + str(i), paragraph=i) for i in range(30)],
                     unit("Study ID: SYN-LAST\nSpecies: Rat\nNOAEL: Not established", "paragraph 31", paragraph=31))
        with patch.object(core, "MAX_SECTION_CHARS", 180):
            report = core.build_ctd_review([source], "full")
        self.assertFalse(report["limited"])
        self.assertIn("SYN-LAST", "\n".join(section["text"] for section in report["sections"]))
        self.assertTrue(any(section.get("continuation_of") for section in report["sections"]))
        self.assertTrue(all(len(section["text"]) <= 180 for section in report["sections"]))
        self.assertEqual(sum(len(section["source_units"]) for section in report["sections"]), 32)

    def test_empty_review_is_not_a_regulatory_missing_finding(self):
        result = core.build_ctd_review([])
        self.assertEqual(len(result["checklist"]), 38)
        self.assertEqual(set(result["identity"]), {"product", "ingredient", "strength", "dosage_form", "manufacturer", "route"})
        self.assertEqual(result["sections"], [])
        self.assertEqual(check(result, "3.2.S.4.3")["status"], "not_identified")
        self.assertEqual(check(result, "4")["status"], "out_of_scope")
        self.assertTrue(all("확정" in risk["reason"] for risk in result["risks"]))
        self.assertTrue(all(risk["severity"] == "review" for risk in result["risks"]))

    def test_toc_and_actual_body_in_same_unit_are_distinguished(self):
        result = core.build_ctd_review([doc(unit("Table of contents\n3.2.S.4 Control .... 4\n3.2.S.7 Stability .... 9\n3.2.S.4.1 Specification\nAssay criterion: 98.0–102.0% on the dried basis."))])
        self.assertEqual(check(result, "3.2.S.4.1")["status"], "located")
        self.assertEqual(check(result, "3.2.S.7")["status"], "not_identified")
        self.assertTrue(any(section["kind"] == "toc" for section in result["sections"]))

    def test_split_toc_units_do_not_fill_body_checklist(self):
        result = core.build_ctd_review([doc(unit("Table of Contents"), unit("3.2.S.4 Control of Drug Substance\nSpecification 10\nAnalytical Procedures 11", "page ii"))])
        self.assertEqual(check(result, "3.2.S.4")["status"], "not_identified")
        self.assertTrue(all(section["kind"] == "toc" for section in result["sections"]))

    def test_heading_only_and_reference_only_are_partial_not_located(self):
        result = core.build_ctd_review([doc(unit("3.2.S.4.1 Specification"), unit("3.2.P.6 Reference standards\nSee 3.2.S.5 for details."))])
        self.assertEqual(check(result, "3.2.S.4.1")["status"], "partial")
        self.assertEqual(check(result, "3.2.P.6")["status"], "partial")
        self.assertEqual(check(result, "3.2.S.5")["status"], "not_identified")

    def test_cross_reference_in_a_result_sentence_does_not_erase_the_result(self):
        original = "Batch A assay was 99.2% on the dried basis. See Appendix A for the chromatogram."
        result = core.build_ctd_review([doc(unit("3.2.S.4.4 Batch analyses\n" + original))])
        self.assertEqual(check(result, "3.2.S.4.4")["status"], "located")
        self.assertIn(original, result["sections"][0]["summary"])

    def test_reference_mention_without_heading_does_not_fill_target(self):
        result = core.build_ctd_review([doc(unit("See 3.2.S.4.3 for validation.\nThe analytical procedure is described in section 3.2.P.5.2."))])
        self.assertEqual(check(result, "3.2.S.4.3")["status"], "not_identified")
        self.assertEqual(check(result, "3.2.P.5.2")["status"], "not_identified")

    def test_group_location_does_not_hide_unlocated_critical_leaves(self):
        result = core.build_ctd_review([doc(unit("3.2.P.5.1 Specifications\nAssay: 95.0–105.0% of label claim."))])
        self.assertEqual(check(result, "3.2.P.5")["status"], "located")
        self.assertEqual(check(result, "3.2.P.5.1")["status"], "located")
        for code in ("3.2.P.5.2", "3.2.P.5.3", "3.2.P.5.4", "3.2.P.5.5", "3.2.P.5.6"):
            self.assertEqual(check(result, code)["status"], "not_identified")

    def test_qos_is_separate_from_module_three_body(self):
        result = core.build_ctd_review([doc(unit("2.3.S.4 Control of Drug Substance\nAssay range is summarised here."))])
        self.assertEqual(check(result, "2.3")["status"], "located")
        self.assertEqual(check(result, "3.2.S.4")["status"], "not_identified")

    def test_multiple_files_and_repeated_sections_keep_input_order_and_stable_ids(self):
        first = doc(unit("3.2.S.4.1 Specification\nFirst reported criterion."), unit("3.2.S.4.1 Specification\nSecond reported criterion.", "page 2"), id="z", name="z.txt")
        second = doc(unit("3.2.S.4.1 Specification\nThird reported criterion."), id="a", name="a.txt")
        result = core.build_ctd_review([first, second])
        self.assertEqual([section["document_id"] for section in result["sections"]], ["z", "z", "a"])
        self.assertEqual(len({section["id"] for section in result["sections"]}), 3)
        repeated = core.build_ctd_review([first, second])
        self.assertEqual([section["id"] for section in result["sections"]], [section["id"] for section in repeated["sections"]])

    def test_merged_paragraph_and_table_rows_keep_actual_line_sources(self):
        result = core.build_ctd_review([doc(unit("3.2.S.4.4 Batch analyses", "paragraph 1", paragraph=1),
                                               unit("No impurity above 0.10% was observed.", "page 4 row 2", page=4, cells=["B2", "C2"]))])
        section = result["sections"][0]
        self.assertEqual(section["source_ref"], {"paragraph": 1})
        self.assertEqual(section["summary_evidence"][0]["source_ref"], {"page": 4, "cells": ["B2", "C2"]})
        self.assertEqual(section["summary_evidence"][0]["location"], "page 4 row 2")
        for source in section["source_units"]:
            self.assertEqual(section["text"][source["offset"]:source["offset"] + source["length"]], source["text"])
        for source in section["line_sources"]:
            self.assertEqual(section["text"][source["offset"]:source["offset"] + source["length"]].rstrip("\r\n"), source["text"])

    def test_summary_prioritises_real_conditions_and_preserves_negation_and_numbers(self):
        text = "3.2.P.8.1 Stability summary\nConfidential\nPage 8 of 20\nGeneral introduction\nSynthetic dossier heading\nStorage: 25 °C / 60% RH.\nNo significant change was observed at 6 months.\nLong-term data have not been submitted."
        result = core.build_ctd_review([doc(unit(text))])
        summary = result["sections"][0]["summary"]
        self.assertIn("Storage: 25 °C / 60% RH.", summary)
        self.assertIn("Long-term data have not been submitted.", summary)
        # Every summary entry is a whole original line, including negations.
        self.assertTrue(all(line in text.splitlines() for line in summary))
        self.assertNotIn("Confidential", summary)
        self.assertEqual(result["sections"][0]["summary_selection"]["method"], "extractive_keyword_priority_then_source_order")

    def test_full_scope_recognises_leaf_modules_without_module_banner(self):
        inputs = [doc(unit(code + " " + title + "\nStudy findings were described."), id=code) for code, title in (
            ("2.7.3", "Summary of Clinical Efficacy"), ("4.2.1", "Pharmacology"), ("5.3.5.1", "Study Reports of Controlled Clinical Studies"))]
        result = core.build_ctd_review(inputs, "full")
        self.assertTrue(all(check(result, module)["status"] == "located" for module in ("2", "4", "5")))
        false_module = core.build_ctd_review([doc(unit("1 Clinical examples\nA numbered list entry."))], "full")
        self.assertEqual(check(false_module, "1")["status"], "not_identified")

    def test_scope_exclusions_are_declared_scope_not_inferred_nonapplicability(self):
        result = core.build_ctd_review([doc(unit("3.2.P.8.3 Stability data\nReported stability observations."))], "substance")
        self.assertEqual(check(result, "3.2.P.8.3")["status"], "out_of_scope")
        self.assertEqual(result["sections"][0]["code"], "3.2.P.8.3")
        self.assertFalse(any(risk["id"] == "coverage_3.2.P.8.3" for risk in result["risks"]))

    def test_identity_label_inside_a_table_header_does_not_name_its_next_header(self):
        source=doc(unit("시험물질\t성분명\tBatch No.\t순도", "table 1 row 1",format="docx",table=1,row=1),
                   unit("Active ingredient: Synthetic active", "paragraph 2",paragraph=2))
        report=core.build_ctd_review([source])
        self.assertEqual([row["value"] for row in report["identity"]["ingredient"]],["Synthetic active"])

    def test_identity_is_explicit_and_never_derived_from_filename(self):
        result = core.build_ctd_review([doc(unit("Product name\tFixture tablet\nActive ingredient: Fixture active\nStrength: 5 mg/tablet\nDosage form: Tablet\nManufacturer: Fixture plant\nRoute: Oral\nAssay: 99.2%"), name="DifferentProduct99mg.pdf")])
        expected = {"product": "Fixture tablet", "ingredient": "Fixture active", "strength": "5 mg/tablet", "dosage_form": "Tablet", "manufacturer": "Fixture plant", "route": "Oral"}
        for field, value in expected.items():
            self.assertEqual(result["identity"][field][0]["value"], value)
        self.assertTrue(all("DifferentProduct" not in candidate["value"] for candidates in result["identity"].values() for candidate in candidates))

    def test_identity_conflicts_retain_both_sources_without_choosing_one(self):
        result = core.build_ctd_review([doc(unit("Product name: Fixture A\nStrength: 5 mg"), id="one"), doc(unit("Product name: Fixture B\nStrength: 10 mg"), id="two")])
        self.assertEqual({conflict["field"] for conflict in result["conflicts"]}, {"product", "strength"})
        self.assertTrue(all(conflict["status"] == "unresolved" and len(conflict["evidence"]) == 2 for conflict in result["conflicts"]))

    def test_api_and_dp_manufacturer_roles_are_not_conflicted(self):
        result = core.build_ctd_review([doc(unit("3.2.S.2.1 Manufacturer\nManufacturer: Fixture API maker"), unit("3.2.P.3.1 Manufacturer\nManufacturer: Fixture DP maker", "page 2"))])
        self.assertEqual({item["entity_scope"] for item in result["identity"]["manufacturer"]}, {"drug_substance", "drug_product"})
        self.assertFalse(any(conflict["field"] == "manufacturer" for conflict in result["conflicts"]))

    def test_composition_active_role_only_and_same_row_provenance(self):
        result = core.build_ctd_review([doc(unit("3.2.P.1 Description and composition\nIngredient\tAmount per tablet\tFunction", "row 1", row=1),
                                               unit("Fixture active A\t40 mg\tActive ingredient", "row 2", row=2),
                                               unit("Fixture active B\t5 mg\tActive ingredient", "row 3", row=3),
                                               unit("Fixture filler\t80 mg\tExcipient", "row 4", row=4))])
        self.assertEqual(len(result["composition"]), 3)
        self.assertEqual([item["value"] for item in result["identity"]["ingredient"]], ["Fixture active A", "Fixture active B"])
        self.assertEqual([item["value"] for item in result["identity"]["strength"]], ["40 mg", "5 mg"])
        self.assertEqual(result["identity"]["strength"][0]["source_ref"], {"row": 2})
        self.assertFalse(result["conflicts"])

    def test_reported_gap_is_priority_first_but_negated_need_and_no_change_are_not_gaps(self):
        positive = "Long-term stability evidence has not been submitted for this synthetic test."
        result = core.build_ctd_review([doc(unit("3.2.P.8.1 Stability summary\nNo significant change was observed.\nAdditional testing is not required.\n" + positive))])
        gaps = [risk for risk in result["risks"] if risk["id"].startswith("reported_gap_")]
        self.assertEqual(len(gaps), 1)
        self.assertEqual(gaps[0]["reason"], positive)
        self.assertEqual(result["risks"][0], gaps[0])
        self.assertEqual(check(result, "3.2.P.8.1")["status"], "located")

    def test_upstream_truncated_last_line_is_flagged_and_not_a_numeric_summary(self):
        result = core.build_ctd_review([doc(unit("3.2.S.4.4 Batch analyses\nBatch A result was 99.2%.\nBatch B result was 9"), truncated=True)])
        section = result["sections"][0]
        self.assertTrue(result["limited"])
        self.assertTrue(section["source_units"][-1]["truncated"])
        self.assertFalse(section["line_sources"][-1]["complete"])
        self.assertTrue(section["line_sources"][-2]["complete"])
        self.assertIn("Batch A result was 99.2%.", section["summary"])
        self.assertNotIn("Batch B result was 9", section["summary"])
        self.assertEqual(check(result, "3.2.S.4.4")["status"], "partial")

    def test_scans_errors_and_bounded_extraction_remain_limited(self):
        result = core.build_ctd_review([doc(id="scan", status="empty"), doc(id="encrypted", status="encrypted")])
        self.assertTrue(result["limited"])
        self.assertEqual(check(result, "3.2.S.1")["status"], "not_identified")
        self.assertTrue(any(risk["id"].startswith("extraction_") for risk in result["risks"]))
        with patch.object(core, "MAX_UNIT_CHARS", 75), patch.object(core, "MAX_SECTION_CHARS", 65):
            limited = core.build_ctd_review([doc(unit("3.2.S.4.1 Specification\n" + "A very long source condition " * 20))])
        self.assertTrue(limited["limited"])
        self.assertTrue(all(len(section["text"]) <= 65 for section in limited["sections"]))
        self.assertFalse(limited["sections"][0]["summary"])

    def test_count_limits_and_duplicate_document_identity_are_explicit(self):
        with patch.object(core, "MAX_DOCUMENTS", 1):
            result = core.build_ctd_review([doc(id="one"), doc(id="two")])
        self.assertTrue(result["limited"])
        self.assertEqual(len(result["documents"]), 1)
        self.assertTrue(any(risk["id"] == "document_count_limit" for risk in result["risks"]))
        with self.assertRaises(ValueError):
            core.build_ctd_review([doc(), doc()])
        with self.assertRaises(ValueError):
            core.build_ctd_review([], "unknown")

    def test_long_leader_suffix_is_bounded_and_still_recognises_page_numbers(self):
        self.assertIsNone(core._TOC_LEADER.search("." * 8000 + " z"))
        self.assertIsNotNone(core._TOC_LEADER.search("." * 8000 + " 24"))

    def test_no_mutation_and_json_roundtrip(self):
        documents = [doc(unit("3.2.S.4.1 Specification\nAssay: 98.0–102.0%."))]
        before = deepcopy(documents)
        result = core.build_ctd_review(documents)
        self.assertEqual(documents, before)
        self.assertEqual(json.loads(json.dumps(result, ensure_ascii=False)), result)
        self.assertEqual(result["references"][0]["url"], "https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf")

    def test_textless_pdf_pages_are_limited_without_claiming_scanned_or_missing(self):
        source = doc(unit("3.2.S.4.1 Specification\nAssay: 98–102%."))
        source["result"].update({"pdf_pages": 3, "textless_pages": [2]})
        result = core.build_ctd_review([source])
        self.assertTrue(result["limited"])
        self.assertEqual(result["documents"][0]["textless_pages"], [2])
        self.assertIn("textless_pdf_pages", result["documents"][0]["limitations"])
        self.assertEqual(check(result, "3.2.S.4.1")["status"], "partial")

    def test_space_layout_composition_needs_an_explicit_matching_header(self):
        result = core.build_ctd_review([doc(unit("3.2.P.1 Composition\nIngredient  Amount per tablet  Function\nFixture active  40 mg  Active ingredient\nMalformed  50 mg  Extra  Excipient"))])
        self.assertEqual(len(result["composition"]), 1)
        self.assertEqual(result["composition"][0]["component"], "Fixture active")
        unrelated = core.build_ctd_review([doc(unit("Fixture active  40 mg  Active ingredient"))])
        self.assertEqual(unrelated["composition"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
