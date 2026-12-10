"""Synthetic, source-scoped nonclinical extraction regressions."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_nonclinical import MAX_STUDIES, extract_nonclinical_insights


def section(text, **extra):
    return {"id": "synthetic-section", "code": "2.6.6", "title": "Toxicology written summary",
            "document_id": "synthetic-doc", "document_name": "synthetic.txt", "location": "Page 1",
            "source_ref": {"format": "pdf", "page": 1}, "text": text, "kind": "content", **extra}


def sourced(chunks, *, document_format="pdf", **extra):
    text, units, lines = "", [], []
    for index, chunk in enumerate(chunks, 1):
        if text and not text.endswith("\n"):
            text += "\n"
        offset = len(text)
        ref = {"format": document_format, "page": index} if document_format == "pdf" else {"format": "docx", "paragraph": index}
        origin = {"location": f"Page {index}" if document_format == "pdf" else f"Paragraph {index}", "source_ref": ref}
        units.append({"offset": offset, "length": len(chunk), "text": chunk, **origin})
        for line in chunk.splitlines(keepends=True):
            lines.append({"offset": offset, "length": len(line), "text": line.rstrip("\r\n"), "complete": True, **origin})
            offset += len(line)
        text += chunk
    return section(text, source_units=units, line_sources=lines, **extra)


def extract(text, **kwargs):
    return extract_nonclinical_insights([section(text, **kwargs)])


class NonclinicalChecks(unittest.TestCase):
    def test_multistudy_noael_and_dose_are_independent(self):
        result = extract("Study ID: TOX-A\nStudy type: Repeat-dose toxicity\nSpecies: Rat\nRoute: Oral\n"
                         "Duration: 28 days\nDose: 0, 10, 30 mg/kg/day\nNOAEL: 10 mg/kg/day\n"
                         "Findings: Liver hypertrophy at 30 mg/kg/day; non-adverse and reversible after recovery.\n"
                         "Study ID: TOX-B\nStudy type: Repeat-dose toxicity\nSpecies: Dog\nRoute: Intravenous\n"
                         "Dose: 0, 2, 6 mg/kg/day\nNOAEL: 2 mg/kg/day\nOutcome: No toxicity observed at tested doses.")
        self.assertEqual(len(result["studies"]), 2)
        first, second = result["studies"]
        self.assertEqual((first["study_id"], first["species"], first["noael"]), ("TOX-A", "Rat", "10 mg/kg/day"))
        self.assertEqual((second["study_id"], second["species"], second["noael"]), ("TOX-B", "Dog", "2 mg/kg/day"))
        self.assertEqual(first["doses"], ["0, 10, 30 mg/kg/day"])
        self.assertEqual(first["status"], "reported")
        self.assertIn("non-adverse and reversible", first["findings"][0])
        self.assertNotEqual(first["id"], second["id"])

    def test_explicit_anchor_continues_across_docx_paragraphs_with_fact_sources(self):
        item = sourced(["Study ID: TOX-01", "Study type: Repeat-dose toxicity", "Species: Rat", "Route: Oral", "NOAEL: 0 mg/kg/day"], document_format="docx")
        row = extract_nonclinical_insights([item])["studies"][0]
        self.assertEqual(row["noael"], "0 mg/kg/day")
        species = next(fact for fact in row["facts"] if fact["label"] == "species")
        noael = next(fact for fact in row["facts"] if fact["label"] == "noael")
        self.assertEqual(species["source_ref"], {"format": "docx", "paragraph": 3})
        self.assertEqual(noael["location"], "Paragraph 5")
        self.assertEqual(row["source_ref"], {"format": "docx", "paragraph": 1})

    def test_unanchored_narrative_does_not_merge_unrelated_next_page(self):
        item = sourced(["A 28-day repeat-dose toxicity study in rats used oral dosing.", "NOAEL: 30 mg/kg/day\nSpecies: Dog"])
        rows = extract_nonclinical_insights([item])["studies"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["species"], "rats")
        self.assertEqual(rows[0]["noael"], "")
        self.assertEqual(rows[0]["status"], "partial")

    def test_explicit_anchor_continues_pages_but_stops_at_next_study(self):
        item = sourced(["Study ID: T-A\nSpecies: Rat", "NOAEL: 5 mg/kg/day\nStudy ID: T-B\nSpecies: Dog\nNOAEL: 2 mg/kg/day"])
        rows = extract_nonclinical_insights([item])["studies"]
        self.assertEqual([row["noael"] for row in rows], ["5 mg/kg/day", "2 mg/kg/day"])
        self.assertEqual(rows[0]["facts"][-1]["source_ref"]["page"], 2)

    def test_new_numbered_heading_stops_prior_study(self):
        rows = extract("Study ID: TOX-A\nSpecies: Rat\nNOAEL: 10 mg/kg/day\n"
                       "2.6.6.8 Other discussion\nSpecies: Dog\nNOAEL: 500 mg/kg/day")["studies"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["noael"], "10 mg/kg/day")

    def test_plain_new_study_heading_isolated_and_other_studies_stop_context(self):
        item = sourced(["Repeat-dose toxicity study", "Species: Rat\nNOAEL: 10 mg/kg/day", "Genotoxicity study", "Species: Mouse\nNOAEL: Not established", "Other studies\nSpecies: Dog\nNOAEL: 999 mg/kg/day"])
        rows = extract_nonclinical_insights([item])["studies"]
        self.assertEqual(len(rows), 2)
        self.assertEqual([row["species"] for row in rows], ["Rat", "Mouse"])
        self.assertEqual(rows[0]["noael"], "10 mg/kg/day")

    def test_planned_and_not_performed_do_not_become_reported(self):
        rows = extract("Study ID: PLAN-A\nStudy type: Repeat-dose toxicity\nSpecies: Rat\nStatus: Planned\nDose: 10 mg/kg/day\nNOAEL: Pending\n"
                       "Study ID: NO-A\nStudy type: Genotoxicity\nSpecies: Mouse\nStatus: Not performed\nOutcome: Not provided")["studies"]
        self.assertEqual([row["status"] for row in rows], ["planned", "not_provided"])
        self.assertEqual(rows[0]["noael"], "Pending")
        self.assertFalse(any(row["status"] == "reported" for row in rows))

    def test_missing_noael_is_not_absent_study(self):
        row = extract("Study ID: A\nSpecies: Rat\nNOAEL: Not provided\nFindings: Liver hypertrophy was reversible.")["studies"][0]
        self.assertNotEqual(row["status"], "not_provided")
        self.assertEqual(row["noael"], "Not provided")

    def test_missing_and_qualifier_strings_preserved_without_zero_substitution(self):
        for value in ("0", "ND", "Not established", "미기재", "-", ""):
            with self.subTest(value=value):
                row = extract("Study ID: A\nSpecies: Rat\nNOAEL: " + value)["studies"][0]
                self.assertEqual(row["noael"], value)
                self.assertEqual(next(fact["value"] for fact in row["facts"] if fact["label"] == "noael"), value)

    def test_no_conversion_from_concentration_or_dose_to_noael(self):
        row = extract("Study ID: A\nSpecies: Rat\nDose: 5 mg/mL\nLOAEL: 20 mg/kg/day\nOutcome: Effects were observed.")["studies"][0]
        self.assertEqual(row["doses"], ["5 mg/mL"])
        self.assertEqual(row["loael"], "20 mg/kg/day")
        self.assertEqual(row["noael"], "")
        self.assertNotIn("human", row["outcome"].lower())

    def test_negation_reversibility_adversity_and_exposure_conditions_remain(self):
        text = "Study ID: A\nSpecies: Rat\nNOAEL: 10 mg/kg/day\nFindings: No renal lesions observed. Liver hypertrophy at 30 mg/kg/day was non-adverse and not reversible.\nExposure basis: Unbound AUC, not total plasma exposure."
        row = extract(text)["studies"][0]
        findings = " ".join(row["findings"])
        for phrase in ("No renal lesions", "non-adverse", "not reversible", "Unbound AUC", "not total"):
            self.assertIn(phrase, findings)
        self.assertEqual(row["status"], "reported")

    def test_explicit_table_rows_are_separate_with_header_units_and_raw_missing(self):
        text = "Study ID\tSpecies\tRoute\tDose (mg/kg/day)\tNOAEL (mg/kg/day)\tFindings\nA\tRat\tOral\t10\t0\tNo toxicity observed\nB\tDog\tIV\t5 mg/mL\tND\t-"
        rows = extract(text)["studies"]
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["noael"], "0 mg/kg/day")
        self.assertEqual(rows[0]["doses"], ["10 mg/kg/day"])
        self.assertEqual(rows[1]["noael"], "ND")
        self.assertEqual(rows[1]["doses"], ["5 mg/mL"])
        self.assertEqual(rows[1]["findings"], ["-"])

    def test_layout_table_and_missing_column_are_conservative(self):
        rows = extract("Study ID     Species     Route     NOAEL\nA     Rat     Oral     10 mg/kg/day\nB     Dog     20 mg/kg/day")["studies"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["study_id"], "A")

    def test_table_header_cannot_collect_a_row_from_another_page(self):
        item = sourced(["Study ID\tSpecies\tNOAEL", "A\tRat\t10 mg/kg/day"])
        self.assertEqual(extract_nonclinical_insights([item])["studies"], [])

    def test_docx_table_header_and_rows_retain_row_provenance(self):
        item = sourced(["Study ID\tSpecies\tNOAEL", "A\tRat\t10 mg/kg/day"], document_format="docx")
        for i, source in enumerate(item["source_units"]):
            source["source_ref"] = {"format": "docx", "table": 2, "row": i + 1}
        for i, source in enumerate(item["line_sources"]):
            source["source_ref"] = {"format": "docx", "table": 2, "row": i + 1}
        row = extract_nonclinical_insights([item])["studies"][0]
        self.assertEqual(row["source_ref"], {"format": "docx", "table": 2, "row": 2})

    def test_truncated_tail_does_not_promote_noael_or_table_result(self):
        item = sourced(["Study ID: A\nSpecies: Rat\nNOAEL: 10 mg/kg/day"])
        item["source_units"][0]["truncated"] = True
        item["line_sources"][-1]["complete"] = False
        item["line_sources"][-1]["truncated"] = True
        result = extract_nonclinical_insights([item])
        self.assertEqual(result["studies"][0]["noael"], "")
        self.assertEqual(result["studies"][0]["status"], "partial")
        self.assertTrue(any("incomplete" in text for text in result["limitations"]))
        table = sourced(["Study ID\tSpecies\tNOAEL\nA\tRat\t10 mg/kg/day"])
        table["source_units"][0]["truncated"] = True
        self.assertEqual(extract_nonclinical_insights([table])["studies"], [])

    def test_crossreference_is_not_a_numeric_noael(self):
        row = extract("Study ID: A\nSpecies: Rat\nOutcome: See study B for NOAEL; values not evaluated here.")["studies"][0]
        self.assertEqual(row["noael"], "")
        self.assertIn("See study B", row["outcome"])
        self.assertEqual(row["status"], "partial")

    def test_limited_section_without_line_provenance_defers_last_value(self):
        row = extract("Study ID: A\nSpecies: Rat\nNOAEL: 10 mg/kg/day", limited=True)["studies"][0]
        self.assertEqual(row["noael"], "")
        self.assertEqual(row["status"], "partial")

    def test_missing_secondary_data_does_not_reclassify_conducted_study(self):
        row = extract("Study ID: A\nSpecies: Rat\nNOAEL: 10 mg/kg/day\nFindings: No renal lesions. Recovery information not provided.")["studies"][0]
        self.assertEqual(row["status"], "reported")
        row = extract("Study ID: A\nSpecies: Rat\nNOAEL: Pending\nStatus: Ongoing")["studies"][0]
        self.assertEqual(row["status"], "partial")

    def test_short_narrative_preserves_dose_unit_and_source_conclusion(self):
        row = extract("A 28-day repeat-dose toxicity study in rats used doses of 0, 10 and 30 mg/kg/day orally. The NOAEL was 10 mg/kg/day. No toxicity observed at the tested exposures.")["studies"][0]
        self.assertEqual(row["species"], "rats")
        self.assertEqual(row["duration"], "28-day")
        self.assertEqual(row["doses"], ["0, 10 and 30 mg/kg/day"])
        self.assertIn("10 mg/kg/day", row["noael"])
        self.assertIn("No toxicity observed", " ".join(row["findings"]))

    def test_decimal_noael_and_censored_result_are_not_truncated_to_zero(self):
        for value in ("0.5 mg/kg/day", "<0.5 mg/kg/day", "0.05 mg/kg/day (unbound exposure basis)"):
            with self.subTest(value=value):
                row = extract("A repeat-dose toxicity study in rats used doses of 0.1 and 0.5 mg/kg/day. The NOAEL was " + value + ".")["studies"][0]
                self.assertEqual(row["noael"], value)
                self.assertEqual(row["doses"], ["0.1 and 0.5 mg/kg/day"])

    def test_explicit_toxicology_heading_in_unclassified_source(self):
        rows = extract("Toxicology\nStudy ID: A\nSpecies: Rat\nNOAEL: 1 mg/kg/day", code="", title="", kind="unclassified")["studies"]
        self.assertEqual(len(rows), 1)

    def test_ctd_review_pipeline_preserves_real_paragraph_locations(self):
        from ctd_review import build_ctd_review
        units = [{"text": text, "location": f"Paragraph {index}", "source_ref": {"format": "docx", "paragraph": index}}
                 for index, text in enumerate(("4.2.3 Toxicology", "Study ID: T-P", "Species: Rat", "NOAEL: 0 mg/kg/day"), 1)]
        review = build_ctd_review([{"file_id": "synthetic", "name": "synthetic.docx", "result": {"status": "ok", "units": units}}])
        rows = extract_nonclinical_insights(review["sections"])["studies"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["section_code"], "4.2.3")
        self.assertEqual(next(fact for fact in rows[0]["facts"] if fact["label"] == "noael")["location"], "Paragraph 4")

    def test_missing_result_only_is_partial_without_fabricated_value(self):
        row = extract("Study ID: A\nSpecies: Rat\nNOAEL: Not provided")["studies"][0]
        self.assertEqual(row["status"], "partial")
        self.assertEqual(row["noael"], "Not provided")

    def test_toc_clinical_and_quality_tables_are_not_toxicology_studies(self):
        table = "Study ID\tSpecies\tNOAEL\nA\tRat\t10 mg/kg/day"
        rows = extract_nonclinical_insights([section(table, kind="toc"),
            section("Clinical adverse event: headache", code="2.7", title="Clinical summary"),
            section(table, code="3.2.S.4", title="Quality controls")])["studies"]
        self.assertEqual(rows, [])

    def test_no_mutation_stable_ids_and_bounded_output(self):
        original = section("Study ID: A\nSpecies: Rat\nNOAEL: 0 mg/kg/day")
        before = deepcopy(original)
        first = extract_nonclinical_insights([original])
        self.assertEqual(original, before)
        self.assertEqual(first, extract_nonclinical_insights([original]))
        text = "\n".join(f"Study ID: T-{i}\nSpecies: Rat\nNOAEL: 0 mg/kg/day" for i in range(MAX_STUDIES + 20))
        bounded = extract(text)
        self.assertEqual(len(bounded["studies"]), MAX_STUDIES)
        self.assertTrue(any("study-count" in value for value in bounded["limitations"]))
        self.assertEqual(extract_nonclinical_insights(None)["studies"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
