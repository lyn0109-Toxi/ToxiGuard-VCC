"""Synthetic document-role regressions; no confidential business files needed."""
from copy import deepcopy
from pathlib import Path
import sys
import unicodedata
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from document_profile import classify_document, source_heading


def extracted(*lines):
    return {"status": "ok", "units": [
        {"text": line, "location": f"Paragraph {index + 1}",
         "source_ref": {"format": "docx", "paragraph": index + 1}}
        for index, line in enumerate(lines)]}


class DocumentProfileChecks(unittest.TestCase):
    def test_filename_is_only_a_hint(self):
        for filename in ("Drug IB.docx", "Drug CTA.pdf", "Drug CTD.pdf", "protocol.docx"):
            with self.subTest(filename=filename):
                profile = classify_document(filename, extracted("Product Name: Synthetic"))
                self.assertEqual(profile["family"], "unknown")
                self.assertEqual(profile["filename_hint"]["basis"], "filename_only")
                self.assertFalse(profile["checklist_applicable"])

    def test_ib_cover_can_cross_adjacent_word_paragraphs(self):
        profile = classify_document("arbitrary.docx", extracted("INVESTIGATOR’S", "BROCHURE", "5. Toxicology"))
        self.assertEqual(profile["family"], "ib")
        self.assertFalse(profile["ctd_numbering"])
        self.assertEqual([e["source_ref"]["paragraph"] for e in profile["evidence"][:2]], [1, 2])

    def test_mention_reference_or_negation_is_not_an_ib_cover(self):
        for text in ("Please review the Investigator’s Brochure.", "See Investigator's Brochure",
                     "This is not an Investigator’s Brochure.", "The Investigator's Brochure is provided separately."):
            with self.subTest(text=text):
                self.assertEqual(classify_document("IB.docx", extracted(text))["family"], "unknown")

    def test_a_quality_cta_is_not_assumed_to_be_a_protocol(self):
        profile = classify_document("Synthetic CTA.pdf", extracted(
            "Product Name: Synthetic", "Document ID: Synthetic 기준 및 시험방법",
            "1. 제조 방법", "2. 기준 및 시험방법", "4. 안정성에 관한 자료"))
        self.assertEqual(profile["family"], "quality_document")
        self.assertFalse(profile["ctd_numbering"])
        self.assertFalse(profile["checklist_applicable"])

    def test_protocol_is_identified_from_body_scope(self):
        profile = classify_document("CTA.pdf", extracted("Clinical Trial Protocol", "Product Name: Synthetic",
                                                         "1. Trial design", "2. Inclusion criteria"))
        self.assertEqual(profile["family"], "protocol")
        self.assertFalse(profile["ctd_numbering"])

    def test_protocol_reference_alone_does_not_change_ctd(self):
        profile = classify_document("file.txt", extracted("3.2.P.1 Description and composition",
                                                         "See clinical trial protocol for eligibility."))
        self.assertEqual(profile["family"], "ctd")
        self.assertTrue(profile["checklist_applicable"])

    def test_true_ctd_anchor_does_not_require_filename(self):
        for line in ("3.2.S.4.1 Specification", "2.3.P.1 Composition", "Module 3 Quality"):
            with self.subTest(line=line):
                self.assertEqual(classify_document("file.txt", extracted(line))["family"], "ctd")

    def test_ib_chapter_numbers_are_not_ctd_anchors(self):
        profile = classify_document("file.txt", extracted("4.2 in vitro efficacy", "5.1 Human pharmacokinetics"))
        self.assertEqual(profile["family"], "unknown")
        self.assertEqual(profile["explicit_ctd_anchors"], 0)

    def test_toc_reference_or_table_does_not_establish_family(self):
        for record in (extracted("3.2.P.1 Composition ........ 15"), extracted("See 3.2.P.1 Composition")):
            self.assertEqual(classify_document("file.txt", record)["family"], "unknown")
        table = extracted("Investigator's Brochure")
        table["units"][0]["source_ref"]["table"] = 1
        self.assertEqual(classify_document("file.txt", table)["family"], "unknown")

    def test_change_comparison_is_supporting_material_not_a_full_ib(self):
        profile = classify_document("file.docx", extracted("Investigator's Brochure", "Summary of Changes"))
        self.assertEqual(profile["family"], "amendment")
        self.assertFalse(profile["checklist_applicable"])

    def test_approval_form_is_not_a_full_ib(self):
        profile = classify_document("IB.docx", extracted("Investigator's Brochure", "IB 승인서 양식"))
        self.assertEqual(profile["family"], "template")

    def test_native_word_table_can_identify_a_change_form_title(self):
        result = extracted("IB 변경대비표 (Ver 2 → 3)\t작성자:",
                           "항목\tPage\t변경 전\tPage\t변경 후\t변경사유")
        for unit in result["units"]:
            unit["source_ref"]["table"] = 1
        self.assertEqual(classify_document("arbitrary.docx", result)["family"], "amendment")

    def test_a_change_document_mention_is_not_a_form_title(self):
        result = extracted("The summary of changes is provided separately.")
        self.assertEqual(classify_document("IB.docx", result)["family"], "unknown")

    def test_source_clinical_heading_retains_native_number(self):
        heading = source_heading("4.2. in vitro 효력 시험 자료", {"family": "ib"})
        self.assertEqual(heading["source_number"], "4.2")
        self.assertEqual(heading["code"], "")
        self.assertEqual(heading["title"], "in vitro 효력 시험 자료")
        self.assertEqual(source_heading("1.요약", {"family": "ib"})["title"], "요약")

    def test_toc_data_and_prose_are_not_source_headings(self):
        for line in ("4.2 in vitro 효력 시험 자료\t72", "1.25 mg", "5.1 Assay\t95\t105",
                     "See 5.1 Toxicology", "5.1 Toxicology was assessed in animals."):
            with self.subTest(line=line):
                self.assertIsNone(source_heading(line, {"family": "ib"}))

    def test_source_heading_hook_does_not_rewrite_ctd(self):
        self.assertIsNone(source_heading("1. Summary", {"family": "ctd"}))

    def test_korean_ib_safety_and_formulation_headings_remain_distinct(self):
        for text in ("4.3. 독성학", "3.3.2. 약품분량", "6.2. 임상시험자를 위한 고찰 및 지침",
                     "6.2.1. 금기", "6.1.4. 임상 안전성 결과", "4.2. in vitro 효력 시험 자료"):
            with self.subTest(text=text):
                heading = source_heading(text, {"family": "ib"})
                self.assertIsNotNone(heading)
                self.assertEqual(heading["code"], "")

    def test_local_cta_stability_substance_and_product_headings_keep_entity_boundaries(self):
        for line in ("4.1.1. Survivin siRNA (원료)", "4.1.2. CKD-830 주 5 mg",
                     "4.2.1. Survivin siRNA (원료)", "4.2.2. CKD-830 주 5 mg"):
            with self.subTest(line=line):
                heading = source_heading(line, {"family": "quality_document"})
                self.assertIsNotNone(heading)
                self.assertEqual(heading["code"], "")
                self.assertTrue(heading["source_number"].startswith("4."))

    def test_short_numbered_development_plan_title_remains_a_source_heading(self):
        self.assertIsNotNone(source_heading("2.3. Synthetic Acetate 서방주사제 개발 계획", {"family": "ib"}))
        self.assertIsNone(source_heading("2.3. Synthetic Acetate 서방주사제 개발 계획을 검토하였다.", {"family": "ib"}))

    def test_english_development_plan_is_a_heading_but_prose_and_toc_are_not(self):
        self.assertEqual(source_heading("2.3 Development plan", {"family": "ib"})["source_number"], "2.3")
        self.assertIsNone(source_heading("2.3 Development plan ........ 15", {"family": "ib"}))
        self.assertIsNone(source_heading("2.3 The development plan is being reviewed.", {"family": "ib"}))

    def test_unicode_normalization_keeps_cjk_profile_working(self):
        text = unicodedata.normalize("NFD", "임상시험자 자료집")
        self.assertEqual(classify_document("file.txt", extracted(text))["family"], "ib")

    def test_clipped_cover_is_not_promoted(self):
        record = extracted("Investigator's Brochure")
        record["units"][0]["trailing_line_incomplete"] = True
        self.assertEqual(classify_document("IB.docx", record)["family"], "unknown")

    def test_input_and_evidence_do_not_alias(self):
        record = extracted("Investigator's Brochure")
        before = deepcopy(record)
        profile = classify_document("file.txt", record)
        self.assertEqual(record, before)
        profile["evidence"][0]["source_ref"]["paragraph"] = 99
        self.assertEqual(record, before)

    def test_extraction_bounds_remain_visible(self):
        profile = classify_document("IB.txt", {"status": "ok", "units": [], "truncated": True})
        self.assertTrue(profile["limited"])
        self.assertEqual(profile["family"], "unknown")


if __name__ == "__main__":
    unittest.main(verbosity=2)
