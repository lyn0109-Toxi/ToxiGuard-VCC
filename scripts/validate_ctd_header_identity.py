"""Repeated CTD product headers identify literal fields without study guesses."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_review import build_ctd_review
from ctd_quality_insights import extract_quality_insights


HEADER = "Noverine citrate (Nova) 500 mg Tablet 3.2.P.2_2.0"


def unit(text, page=1, **ref):
    return {"text": text, "location": f"Page {page}", "source_ref": {"format": "pdf", "page": page, **ref}}


def document(*units, ident="fixture", name="other-product-20mg.pdf"):
    return {"file_id": ident, "name": name, "result": {"status": "ok", "units": list(units)}}


def inspect(*documents):
    return extract_quality_insights(build_ctd_review(list(documents), "full"), [])["identity"]


class CTDHeaderIdentity(unittest.TestCase):
    def test_explicit_repeat_header_separates_name_ingredient_strength_form_and_code(self):
        source = document(unit(HEADER, 1), unit(HEADER, 2))
        before = deepcopy(source)
        result = inspect(source)
        for field, value in (("product", "Nova"), ("ingredient", "Noverine citrate"), ("strength", "500 mg"), ("dosage_form", "Tablet")):
            self.assertEqual([r["value"] for r in result[field]], [value])
            candidate = result[field][0]
            self.assertEqual(candidate["source_header_code"], "3.2.P.2")
            self.assertEqual(candidate["header_page"], 1)
            self.assertEqual(candidate["source_ref"]["page"], 1)
            self.assertEqual([r["page_as_stated"] for r in candidate["header_repetition_evidence"]], [1, 2])
        self.assertEqual(result["route"], [])
        self.assertEqual(result["manufacturer"], [])
        self.assertEqual(source, before)

    def test_pasted_page_markers_are_evidence_and_do_not_replace_line_locations(self):
        units = []
        for page in (1, 2):
            for line, text in ((page * 2 - 1, f"Company Confidential Page:{page} / 2"), (page * 2, HEADER)):
                units.append({"text": text, "location": f"Line {line}", "source_ref": {"format": "txt", "line": line}})
        result = inspect(document(*units))
        candidate = result["product"][0]
        self.assertEqual(candidate["value"], "Nova")
        self.assertEqual(candidate["source_ref"], {"format": "txt", "line": 2})
        self.assertEqual(candidate["header_repetition_evidence"][1]["page_marker_evidence"]["source_ref"]["line"], 3)

    def test_one_page_duplicate_and_missing_pages_do_not_establish_repeat_header(self):
        for units in ([unit(HEADER)], [unit(HEADER), unit(HEADER)],
                      [{"text": HEADER, "source_ref": {"format": "txt", "line": 1}},
                       {"text": HEADER, "source_ref": {"format": "txt", "line": 2}}]):
            with self.subTest(units=units):
                self.assertTrue(all(not values for values in inspect(document(*units)).values()))

    def test_different_documents_and_different_strengths_do_not_supply_repeat_evidence(self):
        self.assertTrue(all(not values for values in inspect(document(unit(HEADER), ident="a"), document(unit(HEADER, 2), ident="b")).values()))
        result = inspect(document(unit(HEADER), unit(HEADER.replace("500 mg", "250 mg"), 2)))
        self.assertTrue(all(not values for values in result.values()))

    def test_study_or_substance_context_cannot_promote_header_or_dose_to_product(self):
        for title in ("4.2.3.2 Repeat-dose toxicity", "5.3.5.1 Clinical study", "3.2.S.1 Drug substance", "1 - Clinical study", "1 - Toxicity study"):
            with self.subTest(title=title):
                source = document(unit(title), unit(HEADER), unit(HEADER, 2))
                self.assertTrue(all(not values for values in inspect(source).values()))
        for value in (HEADER.replace("500 mg", "500 mg/kg"), HEADER.replace("500 mg", "500 mg/day"),
                      HEADER + " was administered to rats.", "Dose: " + HEADER):
            with self.subTest(value=value):
                self.assertTrue(all(not values for values in inspect(document(unit(value), unit(value, 2))).values()))

    def test_ocr_header_stays_unverified_with_page_specific_evidence(self):
        result = inspect(document(unit(HEADER, 1, ocr=True, verification="ocr_unverified"), unit(HEADER, 2, ocr=True, verification="ocr_unverified")))
        for field in ("product", "ingredient", "strength", "dosage_form"):
            self.assertEqual(result[field][0]["source_verification"], "ocr_unverified")
            self.assertTrue(result[field][0]["verification_required"])
            self.assertEqual(result[field][0]["comparison"], "unassessed")

    def test_other_literal_presentations_remain_separate_candidates(self):
        second = "Anotherin (Lyra) 10 mg Capsules 3.2.P.1"
        result = inspect(document(unit(HEADER), unit(HEADER, 2), unit(second, 3), unit(second, 4)))
        self.assertEqual([c["value"] for c in result["product"]], ["Nova", "Lyra"])
        self.assertEqual([c["value"] for c in result["strength"]], ["500 mg", "10 mg"])


class DevelopmentQualityScope(unittest.TestCase):
    def fixture(self):
        source = {"format": "pdf", "page": 28, "table": 19, "row": 8, "column": 3}
        header = {**source, "row": 1}
        section = {"id": "development", "code": "3.2.P.2.4", "text": "Assay comparison", "kind": "content", "document_id": "fixture"}
        metric = {"id": "batch-result", "section_id": "development", "document_id": "fixture", "test": "Assay", "criterion": "95–105%", "result": "97.9%",
                  "value": 97.9, "comparison": "unassessed", "source_ref": source, "location": "Page 28, table 19, row 8",
                  "record_scope": "development_batch_comparison", "record_kind": "batch_comparison_observation",
                  "status": "source_table_observation", "table_layout": "pdf_development_multirow_batches", "entity": "product",
                  "batch": "QQ001", "batch_label_as_stated": "Batch No. QQ001", "batch_product_as_stated": "Nova tablet 500 mg",
                  "source_scope_note": "Development comparison; release specification not established",
                  "product_header_source_ref": header, "batch_source_ref": {**header, "row": 2},
                  "criterion_header_source_ref": {**header, "column": 2}, "result_header_source_ref": {**header, "row": 3},
                  "entity_scope_evidence": {"entity": "product", "status": "source_development_header", "evidence": {"text": "Nova tablet 500 mg", "location": "Page 28, table 19, row 1", "source_ref": header}}}
        return section, metric

    def inspect_metric(self, section, metric):
        report = {"sections": [section], "documents": []}
        return extract_quality_insights(report, [metric])["controls"][0]

    def test_physically_linked_development_product_scope_and_provenance_survive_quality_layer(self):
        section, metric = self.fixture()
        original = deepcopy(metric)
        result = self.inspect_metric(section, metric)
        self.assertEqual(result["entity"], "product")
        for field in ("record_scope", "record_kind", "status", "table_layout", "batch_label_as_stated", "batch_product_as_stated", "source_scope_note", "product_header_source_ref", "batch_source_ref", "criterion_header_source_ref", "result_header_source_ref", "entity_scope_evidence"):
            self.assertEqual(result[field], metric[field])
        self.assertEqual(result["comparison"], "unassessed")
        self.assertEqual(result["reason"], "development_comparison_not_release_specification")
        result["entity_scope_evidence"]["evidence"]["text"] = "changed"
        self.assertEqual(metric, original)

    def test_scope_is_not_promoted_from_unlinked_other_page_or_generic_assertion(self):
        for field in ("wrong_page", "wrong_table", "wrong_scope", "wrong_section"):
            section, metric = self.fixture()
            if field == "wrong_page":
                metric["entity_scope_evidence"]["evidence"]["source_ref"]["page"] = 29
            elif field == "wrong_table":
                metric["entity_scope_evidence"]["evidence"]["source_ref"]["table"] = 20
            elif field == "wrong_scope":
                metric["record_scope"] = "product_specification"
            else:
                section["code"] = "3.2.P.3.3"
            with self.subTest(field=field):
                self.assertEqual(self.inspect_metric(section, metric)["entity"], "unassigned")


if __name__ == "__main__":
    unittest.main(verbosity=2)
