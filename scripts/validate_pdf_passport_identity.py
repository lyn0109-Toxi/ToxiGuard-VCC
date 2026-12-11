"""Strict PDF product/batch passports; no global Product or study-dose guesses."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_review import build_ctd_review
from ctd_quality_insights import extract_quality_insights


def row(text, number, *, page=1, table=1, **extra):
    return {"text": text, "location": f"Page {page}, table {table}, row {number}",
            "source_ref": {"format": "pdf", "page": page, "table": table, "row": number,
                           "ocr": True, "verification": "ocr_unverified", **extra}}


def document(*units, ident="fixture", name="different-product-99mg.pdf"):
    return {"file_id": ident, "name": name, "result": {"status": "ok", "units": list(units)}}


def inspect(*documents):
    report = build_ctd_review(list(documents), "full")
    return extract_quality_insights(report, [])["identity"]


def passport(product="Orion Tablets", batch="LOT-01", strength="5 mg", **kw):
    return [row(f"Product:\t{product} Batch No.:\t{batch}", 1, **kw),
            row(f"Strength:\t{strength} Packaging:\tHDPE bottles of 30 tablets", 2, **kw)]


class PDFPassportIdentity(unittest.TestCase):
    def test_combined_cells_recover_literal_product_and_strength_with_batch_and_ocr_source(self):
        source = document(*passport())
        before = deepcopy(source)
        identity = inspect(source)
        self.assertEqual([c["value"] for c in identity["product"]], ["Orion Tablets"])
        self.assertEqual([c["value"] for c in identity["strength"]], ["5 mg"])
        for field in ("product", "strength"):
            candidate = identity[field][0]
            self.assertEqual(candidate["batch"], "LOT-01")
            self.assertEqual(candidate["entity_context"], "Orion Tablets")
            self.assertEqual(candidate["source_verification"], "ocr_unverified")
            self.assertTrue(candidate["verification_required"])
            self.assertEqual(candidate["source_ref"]["page"], 1)
            self.assertEqual(len(candidate["passport_evidence"]), 2)
        self.assertEqual(identity["ingredient"], [])
        self.assertEqual(identity["dosage_form"], [])
        self.assertEqual(identity["route"], [])
        self.assertEqual(identity["manufacturer"], [])
        self.assertEqual(source, before)

    def test_separate_product_and_batch_columns_are_supported_without_form_inference(self):
        identity = inspect(document(row("Product:\tLyra Capsules\tBatch No.:\tB-02", 1), row("Strength:\t10 mg", 2)))
        self.assertEqual([c["value"] for c in identity["product"]], ["Lyra Capsules"])
        self.assertEqual([c["value"] for c in identity["strength"]], ["10 mg"])
        self.assertEqual(identity["dosage_form"], [])

    def test_plain_product_label_is_not_relaxed_globally(self):
        for units in [
            [{"text": "Product: Orion Tablets\nStrength: 5 mg", "location": "Page 1", "source_ref": {"format": "pdf", "page": 1}}],
            [row("Product:\tOrion Tablets", 1), row("Strength:\t5 mg", 2)],
            [row("Product:\tOrion Tablets Batch No.:\tB-01", 1)],
        ]:
            identity = inspect(document(*units))
            self.assertEqual(identity["product"], [])
            self.assertEqual(identity["strength"], [])

    def test_page_table_and_document_boundaries_cannot_complete_an_unrelated_passport(self):
        product = row("Product:\tOrion Tablets Batch No.:\tB-01", 1)
        strength = row("Strength:\t5 mg", 2)
        variants = [
            [document(product, row("Strength:\t5 mg", 2, page=2))],
            [document(product, row("Strength:\t5 mg", 2, table=2))],
            [document(product, ident="a"), document(strength, ident="b")],
        ]
        for documents in variants:
            with self.subTest(documents=documents):
                identity = inspect(*documents)
                self.assertEqual(identity["product"], [])
                self.assertEqual(identity["strength"], [])

    def test_study_or_substance_context_does_not_promote_passport_dose(self):
        for heading in ["4.2.3.2 Repeat-dose toxicity", "5.3.5.1 Clinical study", "2.6.6 Nonclinical summary",
                        "3.2.S.1 Drug substance", "1 - Clinical study - stability cohort", "1 - Toxicity study"]:
            with self.subTest(heading=heading):
                identity = inspect(document({"text": heading, "location": "Page 1", "source_ref": {"format": "pdf", "page": 1}}, *passport()))
                self.assertEqual(identity["product"], [])
                self.assertEqual(identity["strength"], [])

    def test_explicit_study_identifier_and_weight_based_dose_are_not_product_strengths(self):
        identity = inspect(document({"text": "Study ID: TOX-01", "location": "Page 1", "source_ref": {"format": "pdf", "page": 1}}, *passport()))
        self.assertEqual(identity["product"], [])
        self.assertEqual(identity["strength"], [])
        for dose in ("5 mg/kg", "5 mg/kg/day", "5 mg/day", "5%", "5"):
            with self.subTest(dose=dose):
                identity = inspect(document(*passport(strength=dose)))
                self.assertEqual(identity["product"], [])
                self.assertEqual(identity["strength"], [])

    def test_strength_is_bound_to_its_batch_and_literal_placebo_name(self):
        identity = inspect(document(*passport("Orion Placebo Tablets", "P-01", "5 mg", table=1),
                                    *passport("Orion Tablets", "A-01", "5 mg", table=2),
                                    *passport("Orion Tablets", "A-02", "20 mg", table=3)))
        self.assertEqual([(c["entity_context"], c["batch"], c["value"]) for c in identity["strength"]],
                         [("Orion Placebo Tablets", "P-01", "5 mg"), ("Orion Tablets", "A-01", "5 mg"), ("Orion Tablets", "A-02", "20 mg")])
        self.assertEqual(identity["ingredient"], [])

    def test_conflicting_or_distant_passport_fields_are_not_paired(self):
        variants = [
            passport() + [row("Strength:\t20 mg", 3)],
            passport() + [row("Product:\tLyra Tablets Batch No.:\tB-02", 3)],
            [row("Product:\tOrion Tablets Batch No.:\tB-01", 1), row("Strength:\t5 mg", 10)],
        ]
        for units in variants:
            with self.subTest(units=units):
                identity = inspect(document(*units))
                self.assertEqual(identity["product"], [])
                self.assertEqual(identity["strength"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
