"""Synthetic clinical reading checks: subject, context, units and source scope."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from clinical_document import build_clinical_documents
from ctd_review import build_ctd_review
from ctd_digest import build_section_digest


def record(lines, name="synthetic-ib.txt", doc_id="synthetic-ib"):
    return {"name": name, "file_id": doc_id, "content": "\n".join(lines).encode(), "result": {"status": "ok", "units": [
        {"text": text, "location": f"Line {i}", "source_ref": {"format": "txt", "line": i}} for i, text in enumerate(lines, 1)]}}


def bundle(lines, **kwargs):
    return build_clinical_documents(build_ctd_review([record(lines, **kwargs)], "full"))


def facts(result):
    return [f for doc in result["documents"] for topic in doc["topics"] for f in topic["facts"]]


COVER = ["Investigator's Brochure", "Product name: Fictional research product", "Sponsor's Name: Synthetic sponsor", "Version No.: 2 (Written date: 2025/01/01)"]


class ClinicalReading(unittest.TestCase):
    def test_ib_local_numbers_and_ctd_gaps_are_not_regulatory_modules(self):
        report = build_ctd_review([record(COVER + ["2.3 Development plan", "A phase 1 clinical study is planned in healthy subjects.", "4.2 Pharmacokinetics", "Dose: 1 mg/kg/day", "5.1 Human pharmacokinetics", "The reported mean was 21.83±4.36 ng/mL."])], "full")
        self.assertEqual(report["documents"][0]["profile"]["family"], "ib")
        self.assertFalse(any(s["code"] for s in report["sections"]))
        self.assertFalse(any(r["id"].startswith("coverage_") for r in report["risks"]))
        self.assertTrue(all(r["status"] == "out_of_scope" for r in report["checklist"]))

    def test_mixed_upload_keeps_ctd_evidence_separate_from_ib_numbering(self):
        report = build_ctd_review([record(COVER + ["4.2 Pharmacokinetics", "Dose: 1 mg/kg/day"]), record(["3.2.P.5.1 Specifications", "Assay specification is 95–105% label claim."], "ctd.txt", "ctd")], "full")
        self.assertEqual([d["profile"]["family"] for d in report["documents"]], ["ib", "ctd"])
        target = next(r for r in report["checklist"] if r["code"] == "3.2.P.5.1")
        self.assertEqual(target["status"], "located")
        self.assertFalse(any(s["code"] for s in report["sections"] if s["document_id"] == "synthetic-ib"))

    def test_compound_units_mean_variability_and_percentages_are_not_stripped(self):
        statements = ["The reported mean was 21.83±4.36 ng/mL after 0.625 mg/kg/month dosing.", "Published adverse reactions affected 86/160 subjects (53.8%), with 199 events."]
        result = bundle(COVER + ["5.1 Human pharmacokinetics"] + statements)
        values = [f["value"] for f in facts(result)]
        for statement in statements:
            self.assertIn(statement, values)
        self.assertFalse(any(f["key"] == "reported_values" for f in facts(result)))

    def test_plan_and_published_comparator_are_separate_statements(self):
        result = bundle(COVER + ["5.1 Clinical experience", "A phase 1 clinical study will be performed in 20 healthy subjects. Published comparator results were reported in 160 patients."])
        planned = next(f for f in facts(result) if "20 healthy" in f["value"])
        literature = next(f for f in facts(result) if "160 patients" in f["value"])
        self.assertEqual(planned["state"], "planned_as_stated")
        self.assertEqual(literature["state"], "literature_or_citation")
        self.assertEqual(literature["attribution"], "source_context_only")

    def test_noael_and_adverse_late_conclusions_are_retained(self):
        lines = COVER + ["4.3 Toxicology"] + [f"The reported dose in study {i} was {i} mg/kg/day." for i in range(1, 9)]
        conclusion = "The male NOAEL was 1.5 mg/kg/day; renal necrosis was observed at 5 mg/kg/day."
        result = bundle(lines + [conclusion])
        self.assertIn(conclusion, [f["value"] for f in facts(result)])

    def test_generic_child_summary_inherits_the_pharmacokinetic_topic(self):
        result = bundle(COVER + ["4.2 Pharmacokinetics", "4.2.1 Summary", "The reported dose was 0.625 mg/kg/month."])
        pk = next(t for t in result["documents"][0]["topics"] if t["key"] == "pk")
        self.assertTrue(any("0.625" in f["value"] for f in pk["facts"]))

    def test_english_development_plan_is_not_mixed_into_product_summary(self):
        value = "A phase 1 clinical trial is planned in 24 healthy subjects."
        result = bundle(COVER + ["1. Summary", "2.3 Development plan", value, "3. Formulation", "Dosage form: Injection"])
        topics = {t["key"]: t for t in result["documents"][0]["topics"]}
        self.assertEqual(topics["development"]["status"], "body_located")
        self.assertTrue(any(f["value"] == value and f["state"] == "planned_as_stated" for f in topics["development"]["facts"]))
        self.assertFalse(any(f["value"] == value for f in topics["overview"]["facts"]))

    def test_heading_only_is_not_a_data_or_absence_claim(self):
        result = bundle(COVER + ["4.2 Pharmacokinetics", "5.1 Clinical experience"])
        topics = {t["key"]: t for t in result["documents"][0]["topics"]}
        self.assertEqual(topics["pk"]["status"], "heading_only")
        self.assertEqual(topics["clinical"]["facts"], [])

    def test_absence_and_negation_survive_the_reading_view(self):
        value = "A clinical study has not yet been conducted; no clinical data are available."
        result = bundle(COVER + ["5.1 Clinical experience", value])
        fact = next(f for f in facts(result) if f["value"] == value)
        self.assertEqual(fact["state"], "not_reported_as_stated")

    def test_each_value_preserves_its_actual_document_line(self):
        result = bundle(COVER + ["4.3 Toxicology", "Dose: 7.5 mg/kg/day"])
        fact = next(f for f in facts(result) if f["key"] == "dose")
        self.assertEqual(fact["source_ref"], {"format": "txt", "line": 6})
        self.assertEqual(fact["location"], "Line 6")
        self.assertEqual(fact["value"], "7.5 mg/kg/day")

    def test_document_local_values_do_not_mix(self):
        a = record(COVER + ["4.3 Toxicology", "Dose: 7.5 mg/kg/day"])
        b = record(["Investigator's Brochure", "Product name: Other fictional product", "4.3 Toxicology", "Dose: 2 mg/kg/day"], "other.txt", "other")
        result = build_clinical_documents(build_ctd_review([a, b], "full"))
        self.assertFalse(any("2 mg/kg" in f["value"] for t in result["documents"][0]["topics"] for f in t["facts"]))

    def test_large_product_name_is_preserved_without_becoming_an_ingredient(self):
        product = "Fictional long chemical designation " + "A" * 700
        result = bundle(["Investigator's Brochure", "Product name: " + product])
        self.assertEqual(result["documents"][0]["metadata"][0]["value"], product)
        self.assertFalse(any(f["key"] == "ingredient" for f in result["documents"][0]["metadata"]))

    def test_supporting_change_table_retains_placeholder_and_both_versions(self):
        rows = ["IB 변경대비표", "의약품명(Product Name)\tFictional injection", "버전, 날짜\tVersion 2 (2025.01.01)\tVersion 3 (2027.MM.DD)"]
        rec = record(rows)
        for unit in rec["result"]["units"]:
            unit["source_ref"].update(format="docx", table=1)
        result = build_clinical_documents(build_ctd_review([rec], "full"))
        self.assertEqual(result["documents"][0]["profile"]["family"], "amendment")
        self.assertTrue(any("2027.MM.DD" in f["value"] and "Version 2" in f["value"] for f in facts(result)))
        self.assertFalse(any(f["key"] == "version" for f in result["documents"][0]["metadata"]))

    def test_ocr_figure_rows_keep_unmapped_columns_and_review_flag(self):
        rec = record(COVER + ["5.1 Clinical experience", "Pain 12(7.5) - 1(0.6) 13(8.1)"])
        rec["result"]["units"][-1]["source_ref"] = {"format": "pdf", "page": 7, "figure": 3, "text_mode": "ocr_figure", "verification": "ocr_unverified"}
        result = build_clinical_documents(build_ctd_review([rec], "full"))
        fact = next(f for f in facts(result) if f["key"] == "table_statement")
        self.assertEqual(fact["value"], "Pain 12(7.5) - 1(0.6) 13(8.1)")
        self.assertTrue(fact["ocr_unverified"])
        self.assertEqual(fact["source_ref"]["figure"], 3)

    def test_ocr_header_dependency_and_physical_page_tables_remain_separate(self):
        rec = record(COVER + ["4.3 Toxicology", "Species\tDose", "Rat\t5 mg/kg/day", "Dog\t2 mg/kg/day"])
        for unit in rec["result"]["units"][-3:]:
            unit["source_ref"].update(format="pdf", page=4, table=1)
        rec["result"]["units"][-3]["source_ref"]["ocr"] = True
        rec["result"]["units"][-1]["source_ref"]["page"] = 5
        result = build_clinical_documents(build_ctd_review([rec], "full"))
        rat = [f for f in facts(result) if f["key"] == "table_field" and "5 mg" in f["value"]]
        self.assertEqual(len(rat), 1)
        self.assertTrue(rat[0]["ocr_unverified"])
        self.assertEqual(rat[0]["header_evidence"]["source_ref"]["page"], 4)
        self.assertFalse(any(f["key"] == "table_field" and "2 mg" in f["value"] for f in facts(result)))

    def test_incomplete_source_lines_do_not_become_facts(self):
        report = build_ctd_review([record(COVER + ["4.3 Toxicology", "Dose: 7.5 mg/kg/day"])], "full")
        report["sections"][-1]["line_sources"][-1]["complete"] = False
        result = build_clinical_documents(report)
        self.assertFalse(any(f["key"] == "dose" for f in facts(result)))

    def test_no_input_mutation_and_json_serialisation(self):
        report = build_ctd_review([record(COVER + ["4.3 Toxicology", "Dose: 7.5 mg/kg/day"])], "full")
        saved = deepcopy(report)
        result = build_clinical_documents(report)
        self.assertEqual(report, saved)
        self.assertEqual(json.loads(json.dumps(result, ensure_ascii=False)), result)

    def test_ib_digest_uses_source_title_without_claiming_ich_code(self):
        report = build_ctd_review([record(COVER + ["4.3 Toxicology", "Dose: 7.5 mg/kg/day"])], "full")
        section = next(s for s in report["sections"] if s["title"] == "Toxicology")
        digest = build_section_digest(section, [], "en")
        self.assertIn("Toxicology", digest["title"])
        self.assertEqual(section["code"], "")


class ClinicalStudyPlan(unittest.TestCase):
    def report(self, lines, *, family="protocol", heading="Study design", doc_id="plan-a", **extra):
        section = {"id": doc_id+"-section", "document_id": doc_id, "document_name": doc_id+".txt",
                   "title": heading, "kind": "content", "evidence_status": "body_located", "location": "Page 1",
                   "source_ref": {"format": "pdf", "page": 1},
                   "line_sources": [{"text": value, "complete": True, "location": f"Page 1 line {i}",
                                     "source_ref": {"format": "pdf", "page": 1, "line": i}} for i,value in enumerate(lines,1)], **extra}
        return {"documents": [{"id":doc_id,"name":doc_id+".txt","profile":{"family":family}}], "sections":[section]}

    def plan(self, report):
        document=build_clinical_documents(report)["documents"][0]
        return {field["key"]:field for field in document["study_plan"]["fields"]},document["study_plan"]

    def test_protocol_synopsis_retains_specific_fields_sources_and_planned_state(self):
        report=self.report(["Protocol number: SYN-P1", "Phase: 1", "Indication: Fictional condition", "Design: Randomized double-blind parallel-group",
                            "Number of subjects: 72 planned", "Treatment arms: Test / placebo, 2:1", "Dose: 12 mg", "Route: Oral",
                            "Dosing schedule: Once daily for 14 days", "Primary endpoint: Change from baseline at day 14",
                            "Safety monitoring: Adverse events, vital signs and ECG", "Stopping rules: ALT >5 times ULN",
                            "Statistical analysis: ANCOVA with two-sided alpha 0.05"])
        fields,plan=self.plan(report)
        self.assertEqual(fields["study_id"]["facts"][0]["value"],"SYN-P1")
        self.assertEqual(fields["phase"]["facts"][0]["value"],"1")
        self.assertEqual(fields["sample_size"]["facts"][0]["value"],"72 planned")
        self.assertEqual(fields["dose"]["facts"][0]["source_ref"]["line"],7)
        self.assertTrue(all(f["state"]=="planned_as_stated" for field in fields.values() for f in field["facts"]))
        self.assertIn("ANCOVA",fields["statistics"]["summary_en"])
        self.assertEqual(plan["scope"],"planned_document_content")
        self.assertIn("exclusion",plan["missing_fields"])
        self.assertNotIn("review_pass",plan)

    def test_korean_heading_short_answers_and_criteria_remain_source_scoped(self):
        fields,plan=self.plan(self.report(["임상 단계","1상","목표 대상자 수","0명", "선정 기준","18–65세 성인", "제외 기준","중증 간장애 환자 제외", "안전성 평가","혈액검사 및 심전도"],heading="임상시험 설계"))
        self.assertEqual(fields["phase"]["facts"][0]["value"],"1상")
        self.assertEqual(fields["sample_size"]["facts"][0]["value"],"0명")
        self.assertIn("제외",fields["exclusion"]["facts"][0]["value"])
        self.assertEqual(fields["inclusion"]["facts"][0]["context_refs"][0]["text"],"선정 기준")

    def test_quality_cta_filename_does_not_create_clinical_plan(self):
        fields,plan=self.plan(self.report(["Phase: 2", "Number of subjects: 100", "Dose: 50 mg"],family="quality_document",heading="Development plan"))
        self.assertEqual(plan["fact_count"],0)
        self.assertTrue(all(not field["facts"] for field in fields.values()))

    def test_ib_human_results_and_prior_background_do_not_supply_plan(self):
        for family,heading in [("ib","Human experience"),("protocol","Prior studies"),("protocol","Study results")]:
            with self.subTest(family=family,heading=heading):
                _,plan=self.plan(self.report(["Dose: 80 mg", "Number of subjects: 100", "Primary endpoint: Improvement observed"],family=family,heading=heading))
                self.assertEqual(plan["fact_count"],0)

    def test_ib_explicit_development_and_amendment_remain_supporting_plans(self):
        for family in ("ib","amendment"):
            fields,plan=self.plan(self.report(["Dose: 15 mg", "Primary endpoint: Reported response will be assessed at week 2"],family=family,heading="Development plan"))
            self.assertEqual(fields["primary_endpoint"]["facts"][0]["state"],"planned_as_stated")
            self.assertEqual(plan["supporting_document"],family=="amendment")

    def test_protocol_result_wording_is_still_planned_and_background_keeps_context(self):
        report=self.report(["Primary endpoint: Reported response will be assessed at day 14", "The observed adverse events will be recorded prospectively."],heading="Study design")
        result=build_clinical_documents(report)
        self.assertTrue(facts(result))
        self.assertTrue(all(f["state"]=="planned_as_stated" for f in facts(result)))

    def test_ib_development_sentence_has_separate_explicit_phase_population_and_objective(self):
        fields,plan=self.plan(self.report(["건강한 폐경기 여성을 대상으로 1상 임상시험을 실시하여 안전성 및 약동학/약력학적 평가를 실시하고자 한다."],family="ib",heading="Development plan"))
        self.assertEqual(fields["phase"]["facts"][0]["value"],"1상")
        self.assertEqual(fields["population"]["facts"][0]["value"],"건강한 폐경기 여성")
        self.assertEqual(fields["objective"]["facts"][0]["value"],"안전성 및 약동학/약력학적 평가")
        self.assertEqual(fields["sample_size"]["facts"],[])
        self.assertEqual(fields["design"]["facts"],[])
        self.assertTrue(all(f["state"]=="planned_as_stated" for f in fields["phase"]["facts"]+fields["population"]["facts"]+fields["objective"]["facts"]))

    def test_safety_pharmacology_is_nonclinical_and_does_not_enter_human_safety(self):
        report=self.report(["Species: Rat", "Dose: 1 mg/kg/day", "Observed effects were reversible after 4 weeks."],family="ib",heading="안전성약리 시험")
        result=build_clinical_documents(report)
        topics={t["key"]:t for t in result["documents"][0]["topics"]}
        self.assertTrue(topics["toxicology"]["facts"])
        self.assertEqual(topics["safety"]["facts"],[])

    def test_no_calculated_sample_size_or_invented_endpoint_from_arms(self):
        fields,plan=self.plan(self.report(["Treatment arms: A: 10; B: 20", "Dose: 1 mg/kg", "Route: Intravenous"]))
        self.assertEqual(fields["sample_size"]["facts"],[])
        self.assertEqual(fields["primary_endpoint"]["facts"],[])
        self.assertEqual(fields["dose"]["facts"][0]["value"],"1 mg/kg")

    def test_physical_table_headers_do_not_cross_pages_and_ocr_dependency_survives(self):
        report=self.report(["Dose\tRoute", "15 mg\tOral", "99 mg\tIntravenous"])
        lines=report["sections"][0]["line_sources"]
        for line in lines:line["source_ref"]["table"]=1
        lines[0]["source_ref"]["ocr"]=True
        lines[2]["source_ref"]["page"]=2
        fields,plan=self.plan(report)
        self.assertEqual([f["value"] for f in fields["dose"]["facts"]],["15 mg"])
        self.assertTrue(fields["dose"]["facts"][0]["ocr_unverified"])
        self.assertEqual(fields["dose"]["facts"][0]["context_refs"][0]["source_ref"]["page"],1)

    def test_source_declared_plan_header_units_are_retained_without_conversion(self):
        report=self.report(["Dose (mg/kg/day)\tDuration (weeks)","2/1\t4"])
        for line in report["sections"][0]["line_sources"]:line["source_ref"]["table"]=1
        fields,plan=self.plan(report)
        self.assertEqual(fields["dose"]["facts"][0]["value"],"2/1 mg/kg/day")
        self.assertEqual(fields["duration"]["facts"][0]["value"],"4 weeks")
        self.assertEqual(fields["dose"]["facts"][0]["declared_unit"],"mg/kg/day")
        self.assertEqual(fields["dose"]["facts"][0]["source_text"],"2/1\t4")

    def test_incomplete_and_oversized_plan_values_are_not_clipped_into_facts(self):
        report=self.report(["Dose: 20 mg", "Primary endpoint: "+"x"*2100])
        report["sections"][0]["line_sources"][0]["complete"]=False
        fields,plan=self.plan(report)
        self.assertFalse(fields["dose"]["facts"])
        self.assertFalse(fields["primary_endpoint"]["facts"])
        self.assertTrue(plan["limited"])

    def test_explicit_toc_titles_are_not_clinical_or_plan_facts(self):
        result=build_clinical_documents(self.report(["2.1. Mechanism of action\t11", "5.1. Clinical safety in 300 patients\t40"],family="ib",heading="임상시험자자료집 목차"))
        self.assertEqual(facts(result),[])
        self.assertEqual(result["documents"][0]["study_plan"]["fact_count"],0)

    def test_production_protocol_detection_and_no_source_mutation(self):
        report=build_ctd_review([record(["Clinical Trial Protocol","Product name: Fictional investigational tablet","1. Study design","Design: Randomized double-blind trial","2. Inclusion criteria","Inclusion criteria: Adults aged 18–60","Dose: 15 mg"] )],"full")
        self.assertEqual(report["documents"][0]["profile"]["family"],"protocol")
        saved=deepcopy(report)
        fields,plan=self.plan(report)
        self.assertEqual(report,saved)
        self.assertTrue(fields["design"]["facts"])
        self.assertEqual(json.loads(json.dumps(plan)),plan)


class ClinicalUI(unittest.TestCase):
    def page(self, records):
        script = "from ctd_review_ui import render, STATE_KEY\nimport streamlit as st\nif not st.session_state.get('_fixture_seeded'):\n st.session_state[STATE_KEY] = " + repr(records) + "\n st.session_state['_fixture_seeded'] = True\nrender('ko')"
        page = AppTest.from_string(script, default_timeout=40).run()
        self.assertFalse(page.exception, [e.message for e in page.exception])
        return page

    def test_ui_navigation_sources_and_export_are_session_bound(self):
        page = self.page([record(COVER + ["4.3 Toxicology", "Dose: 7.5 mg/kg/day", "5.1 Clinical experience", "A phase 1 clinical trial is planned in 20 subjects."])])
        page.selectbox(key="ctd_clinical_topic").set_value("toxicology").run()
        self.assertFalse(page.exception)
        self.assertTrue(any("7.5 mg/kg/day" in str(df.value) for df in page.dataframe))
        cache = page.session_state["_ctd_analysis_cache"]
        exported = json.loads(cache["exports"]["ko"]["json"])
        self.assertEqual(exported["clinical_documents"], cache["clinical_documents"])
        evidence = next(e for e in page.expander if e.label == "선택 데이터의 원문 근거")
        self.assertFalse(evidence.proto.expanded)
        page.button(key="ctd_clear").click().run()
        self.assertNotIn("_ctd_analysis_cache", page.session_state)

    def test_amendment_results_stay_in_inventory_but_out_of_outcome_comparison(self):
        rec = record(["IB 변경대비표", "4.3 Toxicology", "Test\tAcceptance criteria (% label claim)\tResult (% label claim)", "Assay\t95–105\t99"], "synthetic-IB-change.txt", "change")
        page = self.page([rec])
        cache = page.session_state["_ctd_analysis_cache"]
        self.assertEqual(cache["supporting_document_ids"], ["change"])
        self.assertEqual(cache["metrics"], [])
        self.assertEqual(cache["outcomes"]["quality"]["records"], [])
        self.assertEqual(len(cache["report"]["documents"]), 1)
        self.assertTrue(cache["clinical_documents"]["documents"])

    def test_hostile_product_title_is_escaped_in_visual_header(self):
        page = self.page([record(["Investigator's Brochure", "Product name: <script>alert(1)</script>", "4.3 Toxicology", "Dose: 1 mg/kg/day"])])
        markup = "\n".join(e.proto.body for e in page.get("html"))
        self.assertNotIn("<script>alert(1)</script>", markup)
        self.assertIn("&lt;script&gt;", markup)


if __name__ == "__main__":
    unittest.main(verbosity=2)
