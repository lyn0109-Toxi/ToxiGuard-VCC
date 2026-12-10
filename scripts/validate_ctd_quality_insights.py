"""Synthetic source-row, entity-scope and no-invented-result regression checks."""
from copy import deepcopy
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics
from ctd_quality_insights import extract_quality_insights, MAX_CONTROLS, MAX_IDENTITIES


def section(text, **values):
    return {"id": "fixture-section", "code": "3.2.S.4.1", "title": "Specification", "kind": "content", "evidence_status": "body_located",
            "document_id": "fixture-document", "document_name": "synthetic.txt", "location": "Fixture p4",
            "source_ref": {"format": "pdf", "page": 4}, "text": text, **values}


def inspect_sections(*sections, metrics=None):
    report = {"sections": list(sections), "documents": [], "identity": {}, "composition": []}
    return extract_quality_insights(report, extract_ctd_metrics(list(sections)) if metrics is None else metrics)


def quality_scope(entity):
    return {"entity": entity, "status": "explicit_heading", "evidence": {"text": "Drug " + entity + " specification", "location": "Paragraph 1", "source_ref": {"format": "docx", "paragraph": 1}}}


class QualityInsightsChecks(unittest.TestCase):
    def test_substance_and_product_controls_remain_separate(self):
        ds = section("Test|Specification|Method\nAssay|98–102% dried basis|LC-DS", id="ds")
        dp = section("Test|Specification|Method\nAssay|95–105% label claim|LC-DP", id="dp", code="3.2.P.5.1", document_id="fixture-product")
        rows = inspect_sections(ds, dp)["controls"]
        self.assertEqual([row["entity"] for row in rows], ["substance", "product"])
        self.assertEqual([row["method"] for row in rows], ["LC-DS", "LC-DP"])
        self.assertEqual([row["basis"] for row in rows], ["dry", "label"])
        self.assertNotEqual(rows[0]["section_id"], rows[1]["section_id"])

    def test_source_qualified_legacy_scope_routes_controls_without_rewriting_code(self):
        ds = section("Test|Specification|Method\nAssay|97–103%|LC-DS", id="ds", code="", quality_scope=quality_scope("substance"))
        dp = section("Test|Specification|Method\nAssay|96–104%|LC-DP", id="dp", code="", quality_scope=quality_scope("product"))
        rows = inspect_sections(ds, dp)["controls"]
        self.assertEqual([row["entity"] for row in rows], ["substance", "product"])
        self.assertEqual([row["section_code"] for row in rows], ["", ""])
        self.assertEqual(rows[0]["entity_scope_evidence"], quality_scope("substance"))
        rows[0]["entity_scope_evidence"]["evidence"]["text"] = "Independent copy"
        self.assertEqual(ds["quality_scope"], quality_scope("substance"))

    def test_unconfirmed_or_untraceable_scope_does_not_assign_an_entity(self):
        for scope in ({"entity": "product"}, {"entity": "substance", "status": "explicit_heading", "evidence": {"text": "raw materials"}}, {**quality_scope("product"), "status": "candidate"}):
            row = inspect_sections(section("Test|Specification|Method\nWater|≤1%|KF", code="", quality_scope=scope))["controls"][0]
            self.assertEqual(row["entity"], "unassigned")

    def test_long_explicit_product_name_keeps_its_literal_short_name_and_source(self):
        full = "Aurora-X (" + "Long chemical descriptor " * 25 + ")"
        result = inspect_sections(section("Product Name : " + full, code="", title=""))
        candidate = result["identity"]["product"][0]
        self.assertEqual(candidate["value"], "Aurora-X")
        self.assertEqual(candidate["source_name_detail"], full)
        self.assertIn(full, candidate["excerpt"])

    def test_layout_product_label_preserves_short_name_before_a_wrapped_descriptor(self):
        row = "Product  Name  :    Aurora-X  (A long descriptor starts on this line"
        candidate = inspect_sections(section(row, code="", title=""))["identity"]["product"][0]
        self.assertEqual(candidate["value"], "Aurora-X")
        self.assertIn("descriptor", candidate["source_name_detail"])

    def test_wide_pdf_single_line_specifications_preserve_internal_spaces(self):
        text = "    Test                Acceptance  criteria                        Method\n    Water               NMT 0.8%                                   Karl  Fischer\n    Identity            Conforms                                   IR comparison\n    Related substances  Impurity A: NMT 0.3%                        HPLC"
        source = section(text, code="", quality_scope=quality_scope("substance"), source_ref={"format": "pdf", "page": 4, "text_mode": "layout"})
        rows = inspect_sections(source)["controls"]
        self.assertEqual([row["test"] for row in rows], ["Water", "Identity"])
        self.assertEqual(rows[0]["method"], "Karl  Fischer")
        self.assertTrue(all(row["evidence_status"] == "criterion_only" and row["result"] == "" and row["comparison"] == "unassessed" for row in rows))
        self.assertEqual(rows[0]["source_ref"]["page"], 4)

    def test_layout_pdf_specification_does_not_join_clipped_or_multiline_criteria(self):
        text = "Test                 Specification                       Method\nWater                NMT 0.8%                            KF"
        source = section(text, source_ref={"format": "pdf", "page": 4, "text_mode": "layout"}, source_units=[{"offset": 0, "length": len(text), "text": text, "truncated": True, "location": "p4", "source_ref": {"format": "pdf", "page": 4, "text_mode": "layout"}}])
        self.assertEqual(inspect_sections(source)["controls"], [])

    def test_timepoint_records_keep_actual_nd_dash_blank_and_do_not_acquire_criteria(self):
        source = section("Stability observations", code="", quality_scope=quality_scope("product"))
        metrics = [{"id": "metric-" + str(i), "section_id": source["id"], "document_id": source["document_id"], "location": "Table 1 row 2", "source_ref": {"format": "docx", "table": 1, "row": 2}, "test": "Assay", "criterion": "", "result": value, "comparison": "unassessed", "record_kind": "timepoint_observation", "timepoint": point, "qualifier": qualifier, "batch": "LOT-X", "unit": "%", "basis": "unspecified"} for i, (value, point, qualifier) in enumerate((("99.1", "Initial", "exact"), ("ND", "3M", "not_detected"), ("-", "6M", "not_reported"), ("", "9M", "not_reported")))]
        metrics[0].update(analyte="AS", context_evidence={"text": "Assay heading", "location": "Paragraph 1", "source_ref": {"paragraph": 1}})
        rows = inspect_sections(source, metrics=metrics)["controls"]
        self.assertEqual([row["result"] for row in rows], ["99.1", "ND", "-", ""])
        self.assertEqual([row["timepoint"] for row in rows], ["Initial", "3M", "6M", "9M"])
        self.assertTrue(all(row["comparison"] == "unassessed" and row["criterion"] == "" and row["record_kind"] == "timepoint_observation" for row in rows))
        self.assertEqual(rows[0]["analyte"], "AS")
        self.assertEqual(rows[0]["context_evidence"], metrics[0]["context_evidence"])

    def test_headerless_role_name_standard_amount_recipe_is_product_composition(self):
        text = "주성분\tAlphex\t별규\t7.0 mg\n부형제\tFiller-X\tEP\t92 mg\n항산화제\tStabilizer-X\tUSP\t0.2 mg"
        source = section(text, code="", title="Composition", quality_scope=quality_scope("product"))
        saved = deepcopy(source)
        result = inspect_sections(source)
        self.assertEqual(len(result["composition"]), 3)
        self.assertEqual([(row["component"], row["amount"], row["function"]) for row in result["composition"]], [("Alphex", "7.0 mg", "주성분"), ("Filler-X", "92 mg", "부형제"), ("Stabilizer-X", "0.2 mg", "항산화제")])
        self.assertEqual([row["value"] for row in result["identity"]["ingredient"]], ["Alphex"])
        self.assertEqual([row["value"] for row in result["identity"]["strength"]], ["7.0 mg"])
        self.assertEqual(result["identity"]["strength"][0]["entity_context"], "Alphex")
        self.assertEqual(result["composition"][0]["source_ref"], source["source_ref"])
        self.assertEqual(source, saved)

    def test_recipe_does_not_assign_a_product_from_raw_material_study_or_unknown_roles(self):
        text = "주성분\tAlphex\t별규\t7.0 mg"
        for scope in ({}, quality_scope("substance")):
            result = inspect_sections(section(text, code="", title="Raw material", quality_scope=scope))
            self.assertEqual(result["composition"], [])
        result = inspect_sections(section(text, code="4.2.3.2", title="Toxicity study", quality_scope=quality_scope("product")))
        self.assertEqual(result["composition"], [])
        for row in ("Reference standard\tAlphex\tUSP\t7 mg", "Unknown role\tAlphex\tUSP\t7 mg", "주성분\tAlphex\tUnknown standard\t7 mg"):
            self.assertEqual(inspect_sections(section(row, code="", quality_scope=quality_scope("product")))["composition"], [])

    def test_clipped_recipe_line_is_not_used_and_components_are_not_mixed(self):
        text = "주성분\tAlphex\t별규\t7 mg\n주성분\tBethex\tEP\t2 mg"
        source = section(text, code="", quality_scope=quality_scope("product"), source_units=[{"offset": 0, "length": len(text), "text": text, "truncated": True, "location": "p4", "source_ref": {"page": 4}}])
        result = inspect_sections(source)
        self.assertEqual([row["component"] for row in result["composition"]], ["Alphex"])
        complete = inspect_sections(section(text, code="", quality_scope=quality_scope("product")))
        self.assertEqual([(item["entity_context"], item["value"]) for item in complete["identity"]["strength"]], [("Alphex", "7 mg"), ("Bethex", "2 mg")])

    def test_criterion_only_is_not_zero_result_or_pass(self):
        row = inspect_sections(section("Test\tSpecification\tMethod\nAssay\t98–102% dried basis\tHPLC-001"))["controls"][0]
        self.assertEqual(row["result"], "")
        self.assertIsNone(row["value"])
        self.assertEqual(row["comparison"], "unassessed")
        self.assertEqual(row["evidence_status"], "criterion_only")
        self.assertEqual((row["unit"], row["basis"]), ("%", "dry"))

    def test_actual_metric_comparison_is_reused_with_same_row_method(self):
        source = section("Test|Acceptance criteria|Result|Method\nAssay (dry basis, %)|98–102|99.2|LC-42")
        metrics = extract_ctd_metrics([source])
        row = inspect_sections(source, metrics=metrics)["controls"][0]
        self.assertEqual(row["comparison"], metrics[0]["comparison"])
        self.assertEqual((row["result"], row["value"], row["lower"], row["upper"]), ("99.2", 99.2, 98.0, 102.0))
        self.assertEqual(row["method"], "LC-42")
        self.assertEqual(row["metric_id"], metrics[0]["id"])
        self.assertEqual(row["evidence_status"], "result_reported")
        self.assertEqual(len(inspect_sections(source, metrics=metrics)["controls"]), 1)

    def test_existing_basis_mismatch_is_never_recalculated_as_within(self):
        source = section("Test|Acceptance criteria|Result|Method\nAssay|98–102% dry basis|99% as-is basis|LC-1")
        metric = extract_ctd_metrics([source])[0]
        row = inspect_sections(source)["controls"][0]
        self.assertEqual(metric["comparison"], "unassessed")
        self.assertEqual((row["comparison"], row["reason"]), (metric["comparison"], metric["reason"]))

    def test_no_supplied_metric_does_not_invent_a_numeric_comparison(self):
        source = section("Test|Specification|Result|Method\nAssay (dry basis, %)|98–102|99|LC-1")
        row = inspect_sections(source, metrics=[])["controls"][0]
        self.assertEqual(row["result"], "99")
        self.assertEqual(row["comparison"], "unassessed")
        self.assertIsNone(row["value"])

    def test_zero_nd_blank_and_dash_stay_distinct(self):
        for raw in ("0", "ND", "<0.1", "-", ""):
            with self.subTest(raw=raw):
                source = section("Test|Specification|Result\nImpurity (dry basis, %)|≤1|" + raw)
                row = inspect_sections(source)["controls"][0]
                self.assertEqual(row["result"], raw)
                self.assertEqual(row["evidence_status"], "result_reported" if raw else "criterion_only")
                self.assertEqual(row["comparison"], "within" if raw == "0" else "unassessed")

    def test_named_unclassified_headings_assign_only_their_own_tables(self):
        text = "Drug substance specification\nTest|Specification|Method\nAssay|98–102% dry basis|DS-LC\nDrug product specification\nTest|Specification|Method\nDissolution|≥80% label claim|DP-LC"
        rows = inspect_sections(section(text, code="", title="", kind="unclassified", evidence_status="unclassified"))["controls"]
        self.assertEqual([row["entity"] for row in rows], ["substance", "product"])
        korean = inspect_sections(section("완제기준\n항목\t규격\t시험법\n함량\t95–105% 표시량 기준\tLC-KR", code="", title="", kind="unclassified"))["controls"][0]
        self.assertEqual(korean["entity"], "product")

    def test_generic_raw_material_mentions_do_not_assign_a_substance(self):
        for heading in ("Raw materials are controlled before manufacture.", "Reference standard specification", "Raw material control", "Excipient specification"):
            with self.subTest(heading=heading):
                row = inspect_sections(section(heading + "\nTest|Specification|Method\nIdentity|Conforms to reference|IR", code="", title="", kind="unclassified"))["controls"][0]
                self.assertEqual(row["entity"], "unassigned")

    def test_noncontrol_ctd_scope_is_not_implicitly_an_api_specification(self):
        row = inspect_sections(section("Test|Specification|Method\nResidual solvent|≤10 ppm|GC", code="3.2.S.2.3"))["controls"][0]
        self.assertEqual(row["entity"], "unassigned")

    def test_unrelated_prose_breaks_a_nameless_heading_context(self):
        source = section("Drug substance specification\nTest|Specification|Method\nAssay|98–102%|LC-1\nManufacturing process overview\nTest|Specification|Method\nOther test|Not specified|METHOD-2", code="", title="", kind="unclassified")
        self.assertEqual([row["entity"] for row in inspect_sections(source)["controls"]], ["substance", "unassigned"])

    def test_table_source_boundary_does_not_inherit_a_previous_named_scope(self):
        first = "Drug substance specification\nTest|Specification|Method\nAssay|98–102%|LC-1\n"
        second = "Test|Specification|Method\nOther test|≤1%|LC-2"
        source = section(first + second, code="", title="", kind="unclassified", source_units=[
            {"offset": 0, "length": len(first), "text": first, "location": "Table 1", "source_ref": {"format": "docx", "table": 1}},
            {"offset": len(first), "length": len(second), "text": second, "location": "Table 2", "source_ref": {"format": "docx", "table": 2}},
        ])
        rows = inspect_sections(source)["controls"]
        self.assertEqual([row["entity"] for row in rows], ["substance", "unassigned"])

    def test_row_provenance_and_actual_source_hash_are_retained(self):
        digest = sha256(b"Synthetic original document bytes").hexdigest()
        documents = [{"file_id": digest, "name": "synthetic.docx", "result": {"status": "ok", "units": [
            {"text": "3.2.P.5.1 Specifications", "location": "Paragraph 1", "source_ref": {"format": "docx", "paragraph": 1}},
            {"text": "Test\tSpecification\tMethod", "location": "Table 1 row 1", "source_ref": {"format": "docx", "table": 1, "row": 1}},
            {"text": "Assay\t95–105% label claim\tLC-1", "location": "Table 1 row 2", "source_ref": {"format": "docx", "table": 1, "row": 2}},
        ]}}]
        report = build_ctd_review(documents)
        row = extract_quality_insights(report, [])["controls"][0]
        self.assertEqual(row["location"], "Table 1 row 2")
        self.assertEqual(row["source_ref"], {"format": "docx", "table": 1, "row": 2})
        self.assertEqual(row["header_source_ref"]["row"], 1)
        self.assertEqual(row["source_hash"], digest)

    def test_toc_heading_and_reference_only_never_become_controls(self):
        text = "Test|Specification|Result\nAssay (dry basis, %)|98–102|99"
        for updates in ({"kind": "toc"}, {"evidence_status": "heading_only"}, {"evidence_status": "cross_reference_only"}):
            source = section(text, **updates)
            metric = extract_ctd_metrics([section(text)])[0]
            self.assertEqual(inspect_sections(source, metrics=[metric])["controls"], [])

    def test_reference_only_cells_are_mentions_not_available_criteria(self):
        row = inspect_sections(section("Test|Specification|Method\nAssay|See 3.2.S.4.1|See Appendix A"), metrics=[])["controls"][0]
        self.assertEqual((row["criterion"], row["method"], row["result"]), ("", "", ""))
        self.assertEqual(row["evidence_status"], "mentioned")
        self.assertIn("See 3.2.S.4.1", row["excerpt"])

    def test_clipped_last_row_is_excluded_but_earlier_complete_row_survives(self):
        text = "Test|Specification|Result\nAssay (dry basis, %)|98–102|99\nImpurity (dry basis, %)|≤1|0"
        source = section(text, limited=True, source_units=[{"offset": 0, "length": len(text), "text": text, "truncated": True, "location": "p4", "source_ref": {"page": 4}}])
        result = inspect_sections(source)
        self.assertEqual(len(result["controls"]), 1)
        self.assertEqual(result["controls"][0]["test"], "Assay (dry basis, %)")
        self.assertTrue(result["limitations"])

    def test_multiple_batch_result_cells_stay_separate_with_the_same_method(self):
        source = section("Test|Specification|Result (Batch A)|Result (Batch B)|Method\nAssay (dry basis, %)|98–102|99|103|LC-1")
        rows = inspect_sections(source)["controls"]
        self.assertEqual([row["batch"] for row in rows], ["A", "B"])
        self.assertEqual([row["comparison"] for row in rows], ["within", "outside"])
        self.assertEqual([row["method"] for row in rows], ["LC-1", "LC-1"])

    def test_repeated_result_columns_without_distinct_batches_are_not_guessed(self):
        for headers in ("Result|Result", "Result (Batch A)|Result (Batch A)"):
            source = section("Test|Specification|" + headers + "|Method\nAssay (%)|98–102|99|103|LC-1")
            self.assertEqual(inspect_sections(source)["controls"], [])

    def test_known_specification_labels_are_criterion_only_in_the_specification_leaf(self):
        text = "Assay: 98–102% dried basis\nWater: NMT 0.5%\nIdentification: Conforms to reference standard"
        for code, entity in (("3.2.S.4.1", "substance"), ("3.2.P.5.1", "product")):
            rows = inspect_sections(section(text, code=code))["controls"]
            self.assertEqual([row["test"] for row in rows], ["Assay", "Water", "Identification"])
            self.assertTrue(all(row["entity"] == entity and row["evidence_status"] == "criterion_only" for row in rows))
            self.assertTrue(all(row["result"] == "" and row["value"] is None and row["comparison"] == "unassessed" for row in rows))
            self.assertEqual((rows[0]["criterion"], rows[0]["unit"], rows[0]["basis"]), ("98–102% dried basis", "%", "dry"))
            self.assertEqual(rows[1]["evidence_ref"]["text_line"], 2)
            self.assertEqual(rows[1]["source_ref"], {"format": "pdf", "page": 4})

    def test_known_labels_do_not_promote_preparations_references_or_other_scopes(self):
        text = "Assay: 98–102% dried basis\nWater: NMT 0.5%"
        for code in ("3.2.S.4.2", "3.2.P.5.2", "3.2.S.5", "", "3.2.S.4"):
            self.assertEqual(inspect_sections(section(text, code=code))["controls"], [])
        excluded = "Standard potency: 99.5%\nAssay: See report A\nWater: Sample 100 mg in 10 mL\nAssay preparation: 100 mg\nIdentity: Not provided"
        self.assertEqual(inspect_sections(section(excluded))["controls"], [])

    def test_clipped_specification_label_is_not_completed_or_promoted(self):
        text = "Assay: 98–102% dried basis\nWater: NMT 0.5"
        source = section(text, source_units=[{"offset": 0, "length": len(text), "text": text, "truncated": True, "location": "Fixture p4", "source_ref": {"page": 4}}])
        rows = inspect_sections(source)["controls"]
        self.assertEqual([row["test"] for row in rows], ["Assay"])

    def test_label_tables_extend_identity_without_filename_guessing(self):
        source = section("Product name\tOrion tablets\nActive substance\tAlphex\nLabel claim\t5 mg/tablet\nDosage form\tTablet\nManufacturer\tFixture plant\nRoute\tOral", code="3.2.P.1", document_name="DifferentName99mg.pdf")
        result = inspect_sections(source)
        expected = {"product": "Orion tablets", "ingredient": "Alphex", "strength": "5 mg/tablet", "dosage_form": "Tablet", "manufacturer": "Fixture plant", "route": "Oral"}
        self.assertEqual({key: values[0]["value"] for key, values in result["identity"].items()}, expected)
        empty = inspect_sections(section("General introductory text.", document_name="ImaginedProduct50mg.pdf"))
        self.assertTrue(all(not values for values in empty["identity"].values()))

    def test_multi_column_study_header_never_becomes_an_ingredient(self):
        text = "4.2.3.2 Toxicity study\nTest substance\tIngredient name\tBatch No.\tPurity\nTest article\tAlphex\tLOT-X\t99%"
        report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"text": text, "location": "Table 1"}]}}], "full")
        self.assertFalse(any(item["value"] == "Batch No." for item in report["identity"]["ingredient"]))
        # Older exported candidates still need the downstream defensive guard.
        report["identity"]["ingredient"].append({"value":"Batch No.","document_id":"fixture","document_name":"synthetic.txt",
                                                   "section_code":"4.2.3.2","section_id":report["sections"][0]["id"],
                                                   "location":"Table 1","excerpt":"Test substance\tIngredient name\tBatch No.\tPurity","source_ref":{}})
        saved = deepcopy(report)
        identity = extract_quality_insights(report, [])["identity"]
        self.assertFalse(any(item["value"] == "Batch No." for item in identity["ingredient"]))
        self.assertEqual(report, saved)

    def test_korean_study_header_is_excluded_and_explicit_active_name_is_retained(self):
        text = "시험물질\t성분명\tBatch No.\t순도\n주성분\tAlphex\t별규\t7 mg"
        report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"text": text, "location": "Table 1"}]}}], "full")
        identity = extract_quality_insights(report, [])["identity"]
        self.assertEqual([item["value"] for item in identity["ingredient"]], ["Alphex"])

    def test_header_tokens_are_not_a_blanket_ban_on_explicit_label_values(self):
        identity = inspect_sections(section("Active ingredient: Batch No.", code="3.2.P.1"))["identity"]
        self.assertEqual([item["value"] for item in identity["ingredient"]], ["Batch No."])

    def test_explicit_tablet_content_sentence_is_narrowly_extracted(self):
        result = inspect_sections(section("Orion tablets contain 5 mg of Alphex.", code="3.2.P.1"))
        self.assertEqual(result["identity"]["product"][0]["value"], "Orion tablets")
        self.assertEqual(result["identity"]["ingredient"][0]["value"], "Alphex")
        self.assertEqual(result["identity"]["strength"][0]["value"], "5 mg")

    def test_hypothetical_negative_dose_and_generic_tablet_sentences_are_not_identity(self):
        for text in ("Orion tablets should contain 5 mg of Alphex.", "Orion tablets do not contain 5 mg of Alphex.",
                     "Hypothetical Orion tablets contain 5 mg of Alphex.", "Orion tablets contain 5 mg/kg of Alphex.",
                     "Each tablet contains 5 mg of Alphex."):
            with self.subTest(text=text):
                result = inspect_sections(section(text, code="3.2.P.1"))
                self.assertTrue(all(not values for values in result["identity"].values()))

    def test_products_in_different_documents_remain_separate_candidates(self):
        result = inspect_sections(section("Product name: Orion\nStrength: 5 mg", id="s1", document_id="d1", code="3.2.P.1"),
                                  section("Product name: Nova\nStrength: 10 mg", id="s2", document_id="d2", code="3.2.P.1"))
        self.assertEqual([(item["value"], item["document_id"]) for item in result["identity"]["product"]], [("Orion", "d1"), ("Nova", "d2")])
        self.assertEqual(len(result["identity"]["strength"]), 2)

    def test_study_route_does_not_mix_with_product_passport_or_mutate_source(self):
        text = "3.2.P.1 Product information\nProduct name: Orion\nRoute: Oral\n4.2.3.2 Repeat-dose toxicity\nStudy IDTOX01\nRoute: Intravenous"
        report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"location": "p1", "text": text, "source_ref": {"page": 1}}]}}], scope="full")
        self.assertEqual([item["value"] for item in report["identity"]["route"]], ["Oral", "Intravenous"])
        before = deepcopy(report)
        output = extract_quality_insights(report, [])
        self.assertEqual([item["value"] for item in output["identity"]["route"]], ["Oral"])
        self.assertIn("Route: Intravenous", report["sections"][-1]["text"])
        self.assertEqual(report, before)

    def test_legacy_candidates_without_codes_use_same_document_row_provenance(self):
        text = "3.2.P.1 Product information\nRoute: Oral\n4.2.3.2 Repeat-dose toxicity\nRoute: Intravenous"
        report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"location": "same page", "text": text, "source_ref": {"page": 1}}]}}], scope="full")
        for candidate in report["identity"]["route"]:
            candidate.pop("section_code", None)
        self.assertEqual([item["value"] for item in extract_quality_insights(report, [])["identity"]["route"]], ["Oral"])

    def test_toxicology_and_clinical_generic_metadata_never_becomes_product_passport(self):
        fields = "Route: Intravenous\nStrength: 5 mg\nDosage form: Test solution\nManufacturer: Study laboratory\nProduct name: Orion\nActive ingredient: Alphex"
        for code in ("2.4", "2.5", "2.6.6", "2.7.3", "4.2.3.2", "5.3.5.1"):
            report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"location": "p1", "text": code + " Study summary\n" + fields}]}}], scope="full")
            identity = extract_quality_insights(report, [])["identity"]
            self.assertTrue(all(not identity[field] for field in ("route", "strength", "dosage_form", "manufacturer")), code)
            self.assertEqual([item["value"] for item in identity["product"]], ["Orion"])
            self.assertEqual([item["value"] for item in identity["ingredient"]], ["Alphex"])

    def test_explicit_study_blocks_and_substance_process_route_are_not_product_route(self):
        text = "Product name: Orion\nStudy IDTOX01\nRoute: Intravenous\nStrength: 5 mg\nDosage form: Test solution\nManufacturer: Study laboratory"
        for code, title in (("", "Study information"), ("3.2.P.1", "Product information")):
            identity = inspect_sections(section(text, code=code, title=title))["identity"]
            self.assertTrue(all(not identity[field] for field in ("route", "strength", "dosage_form", "manufacturer")))
        identity = inspect_sections(section("Manufacturer: API plant\nRoute: Intravenous", code="3.2.S.2.1", title="Manufacturers"))["identity"]
        self.assertEqual(identity["route"], [])
        self.assertEqual([item["value"] for item in identity["manufacturer"]], ["API plant"])
        self.assertEqual(identity["manufacturer"][0]["entity_scope"], "drug_substance")

    def test_clear_product_intro_and_explicit_product_labels_remain_supported(self):
        for code in ("", "3.2.P.1", "2.3.P.1"):
            identity = inspect_sections(section("Product name: Orion\nProduct route: Oral\nProduct strength: 5 mg\nProduct dosage form: Tablet\nProduct manufacturer: Product plant", code=code, title="Product information"))["identity"]
            expected = {"route": "Oral", "strength": "5 mg", "dosage_form": "Tablet", "manufacturer": "Product plant"}
            self.assertEqual({field: identity[field][0]["value"] for field in expected}, expected)

    def test_explicit_product_preamble_keeps_all_fields_despite_a_disclaimer(self):
        text = """Synthetic fixture only; no actual product, study or regulatory conclusion.
Product name: Fixture Tablet
Active ingredient: Example active
Strength: 40 mg
Dosage form: Tablet
Manufacturer: Synthetic site
Route: Oral
3.2.S.4.1 Drug substance specifications
Water: NMT 0.5%
4.2.3.2 Repeat-dose toxicity
Study ID: TOX-01
Route: Intravenous
"""
        units = [{"text": line, "location": "Line " + str(i), "source_ref": {"format": "txt", "line": i}} for i, line in enumerate(text.splitlines(), 1)]
        report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": units}}], scope="full")
        identity = extract_quality_insights(report, [])["identity"]
        expected = {"product": "Fixture Tablet", "ingredient": "Example active", "strength": "40 mg", "dosage_form": "Tablet", "manufacturer": "Synthetic site", "route": "Oral"}
        self.assertEqual({field: [item["value"] for item in identity[field]] for field in expected}, {field: [value] for field, value in expected.items()})
        self.assertIn("Route: Intravenous", report["sections"][-1]["text"])

    def test_report_identity_and_composition_are_reused_without_mutation(self):
        report = build_ctd_review([{"file_id": "fixture", "name": "synthetic.txt", "result": {"status": "ok", "units": [{"location": "p1", "text": "3.2.P.1 Composition\nProduct name: Orion\nComponent|Amount per tablet|Function\nAlphex|5 mg|Active ingredient\nFiller|80 mg|Excipient"}]}}])
        before = deepcopy(report)
        result = extract_quality_insights(report, [])
        self.assertEqual(result["composition"], report["composition"])
        self.assertEqual(report, before)
        self.assertEqual([item["value"] for item in result["identity"]["ingredient"]], ["Alphex"])
        result["composition"][0]["component"] = "Independent copy"
        self.assertEqual(report, before)

    def test_plain_html_values_are_inert_data_and_excerpt_is_separate(self):
        source = section("Test|Specification|Method\n<img src=x onerror=alert(1)>|≤1%|LC-1")
        row = inspect_sections(source)["controls"][0]
        self.assertEqual(row["test"], "<img src=x onerror=alert(1)>")
        self.assertIn("&lt;img", escape(row["test"]))
        self.assertEqual(row["evidence_status"], "criterion_only")
        self.assertNotIn("summary", row)

    def test_control_and_identity_limits_are_explicit(self):
        text = "Test|Specification|Method\n" + "\n".join(f"Test-{i}|≤1%|LC-{i}" for i in range(MAX_CONTROLS + 30))
        result = inspect_sections(section(text))
        self.assertEqual(len(result["controls"]), MAX_CONTROLS)
        self.assertTrue(result["limitations"])
        text = "\n".join(f"Product name: Product-{i}" for i in range(100))
        result = inspect_sections(section(text, code="3.2.P.1"))
        self.assertEqual(len(result["identity"]["product"]), MAX_IDENTITIES)

    def test_deterministic_ids_json_and_inputs_remain_unchanged(self):
        source = section("Test|Specification|Result|Method\nAssay (dry basis, %)|98–102|99|LC-1")
        report = {"sections": [source], "identity": {}, "composition": [], "documents": []}
        metrics = extract_ctd_metrics([source])
        before = deepcopy((report, metrics))
        result = extract_quality_insights(report, metrics)
        self.assertEqual((report, metrics), before)
        self.assertEqual(result, extract_quality_insights(report, metrics))
        self.assertEqual(json.loads(json.dumps(result)), result)


if __name__ == "__main__":
    unittest.main(verbosity=2)
