"""Synthetic cross-domain extraction and real app workflow checks."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ctd_review import build_ctd_review
from ctd_metrics import extract_ctd_metrics
from document_insights import analyse_units
from document_intelligence import build_document_intelligence
from document_intelligence_ui import dose_graph, quality_groups


SOURCE = """Synthetic fixture only; no actual product, study or regulatory conclusion.
Product name: Fixture Tablet
Active ingredient: Example active
Strength: 40 mg
Dosage form: Tablet
Manufacturer: Synthetic site
Route: Oral
3.2.S.4.1 Drug substance specifications
Test\tSpecification\tMethod
Assay\t98.0–102.0% dried basis\tHPLC Q-101
Water\tNMT 0.5%\tKF Q-102
3.2.P.5.4 Drug product batch analyses
Test\tAcceptance criteria (% label claim)\tResult (% label claim)\tBatch
Assay\t95.0–105.0\t99.2\tSYN-001
Assay\t95.0–105.0\t108.1\tSYN-002
4.2.3.2 Repeat-dose toxicity
Study ID: TOX-01
Study type: Repeat-dose toxicity
Species: Rat
Route: Oral
Duration: 28 days
Dose: 0, 10, 100 mg/kg/day
NOAEL: 10 mg/kg/day
Findings: Reversible liver enzyme increase at 100 mg/kg/day.
Outcome: No treatment-related mortality was observed.
RAW ONLY narrative must remain in the closed source panel.
Study ID: TOX-PLAN
Study type: Repeat-dose toxicity
Species: Dog
Route: Oral
Duration: 28 days
Dose: 0, 5, 20 mg/kg/day
Status: Planned
NOAEL: Pending
2.3 Quality overall summary
Issue: Elevated degradation impurity
Cause: Suspected moisture exposure
Action: Proposed protective packaging
Evidence: VAL-01.pdf
Outcome: Not yet evaluated
Status: Proposed
"""


def record(name="fixture.txt", text=SOURCE):
    content = text.encode()
    units = [{"text": line, "location": f"Line {i}", "source_ref": {"format": "txt", "line": i}}
             for i, line in enumerate(text.splitlines(), 1) if line.strip()]
    return {"file_id": sha256(content).hexdigest(), "name": name, "content": content, "result": analyse_units(units)}


def model(records=None):
    report = build_ctd_review(records or [record()], "full")
    metrics = extract_ctd_metrics(report["sections"])
    return report, metrics, build_document_intelligence(report, metrics)


def clean(page):
    page.run(timeout=40)
    assert not page.exception, [(item.message, item.stack_trace) for item in page.exception]
    return page


def source_panels_are_closed(test, page):
    codes = Counter(block.value for block in page.code)
    hidden = Counter()
    for expander in page.expander:
        if not expander.proto.expanded:
            hidden.update(block.value for block in expander.code)
    test.assertFalse(codes-hidden, "Raw source leaked outside closed evidence panels")


def quality_fixture():
    base = {"document_id": "source-a", "document_name": "source-a.docx", "entity": "substance", "test": "Assay", "criterion": "", "result": "", "unit": "%", "basis": "dry", "batch": "LOT-A", "method": "LC-A", "comparison": "unassessed", "evidence_status": "result_reported", "record_kind": "timepoint_observation", "location": "Table 1 row 2", "excerpt": "CLOSED SOURCE ONLY", "source_ref": {"format": "docx", "table": 1, "row": 2}}
    controls = [{**base, "id": "ds-criterion", "criterion": "97–103%", "result": "", "record_kind": "", "evidence_status": "criterion_only"},
                {**base, "id": "dp-criterion", "entity": "product", "test": "Water", "criterion": "NMT 1%", "result": "", "record_kind": "", "evidence_status": "criterion_only"}]
    for analyte, values in (("AS", (("Initial", "99.4%"), ("9M", "ND"), ("12M", ""))), ("S", (("Initial", "99.2%"), ("9M", "98.8%")))):
        for index, (point, value) in enumerate(values):
            controls.append({**base, "id": f"{analyte}-{index}", "test": "Assay · " + analyte, "analyte": analyte, "timepoint": point, "result": value,
                             "unit": "%" if value else "",
                             "source_ref": {"format": "docx", "table": 1, "row": 2 if analyte == "AS" else 3, "result_cell": index + 3}, "header_source_ref": {"table": 1, "row": 1}})
    for index, (point, value) in enumerate((("Initial", "0.5%"), ("12M", "-"))):
        controls.append({**base, "id": "water-" + str(index), "entity": "product", "test": "Water", "timepoint": point, "result": value})
    return {"quality": {"identity": {}, "composition": [], "controls": controls}, "nonclinical": {"studies": []}, "resolution": {"issues": []},
            "counts": {"substance_controls": 6, "product_controls": 3, "studies": 0, "issues": 0}, "limited": False, "limitations": [], "notes": []}


def render_quality_fixture(data, root_path, alternate=None):
    import sys, json
    from copy import deepcopy
    from unittest.mock import patch
    import streamlit as st
    sys.path.insert(0, root_path)
    import document_intelligence_ui as ui
    if alternate is not None:
        use_alternate = st.checkbox("Alternate source model", key="qa_alternate")
        data = alternate if use_alternate else data
    snapshot = json.dumps(data, sort_keys=True)
    original = ui._control_record
    def inspect_row(row, series, lang):
        st.session_state["qa_selected_" + row["entity"]] = deepcopy(row)
        original(row, series, lang)
    with patch.object(ui, "_control_record", inspect_row):
        ui.render({"documents": []}, [], "ko", prefix="qa_i", intelligence=data)
    st.session_state["qa_model_unchanged"] = snapshot == json.dumps(data, sort_keys=True)


def start_quality_fixture(data=None, alternate=None):
    return clean(AppTest.from_function(render_quality_fixture, args=(data or quality_fixture(), str(ROOT), alternate), default_timeout=40))


def quality_radio(page):
    return next(item for item in page.radio if item.key.startswith("qa_i_quality_view_"))


def item_picker(page, entity):
    return next(item for item in page.selectbox if item.key.startswith("qa_i_" + entity + "_item_"))


def point_picker(page, entity):
    return next(item for item in page.selectbox if item.key.startswith("qa_i_" + entity + "_timepoint_"))


class IntelligenceChecks(unittest.TestCase):
    def test_quality_default_is_short_criteria_view_and_full_rows_remain_available(self):
        page = start_quality_fixture()
        self.assertEqual(quality_radio(page).value, "criteria")
        self.assertEqual(len(item_picker(page, "substance").options), 1)
        self.assertEqual(len(item_picker(page, "product").options), 1)
        self.assertEqual(sorted(len(frame.value) for frame in page.dataframe), [3, 6])
        for frame in page.dataframe:
            self.assertTrue({"배치", "시점", "출처 문서", "원문 위치", "단위", "환산 기준"} <= set(frame.value.columns))
        self.assertTrue(page.session_state["qa_model_unchanged"])
        source_panels_are_closed(self, page)

    def test_quality_series_keeps_blank_point_and_its_own_source(self):
        data = quality_fixture()
        saved = deepcopy(data)
        page = start_quality_fixture(data)
        quality_radio(page).set_value("results")
        clean(page)
        self.assertEqual(len(item_picker(page, "substance").options), 2)
        point_picker(page, "substance").set_value(2)
        clean(page)
        row = page.session_state["qa_selected_substance"]
        self.assertEqual((row["id"], row["timepoint"], row["result"]), ("AS-2", "12M", ""))
        self.assertEqual(row["source_ref"]["result_cell"], 5)
        self.assertEqual(row["unit"], "")
        self.assertEqual(row["header_source_ref"], {"table": 1, "row": 1})
        html = "\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("12M", html)
        self.assertIn("ND", html)
        self.assertIn("미기재", html)
        self.assertTrue(page.session_state["qa_model_unchanged"])
        self.assertEqual(data, saved)
        source_panels_are_closed(self, page)

    def test_quality_view_group_and_blank_point_survive_domain_round_trip(self):
        page = start_quality_fixture()
        quality_radio(page).set_value("results")
        clean(page)
        point_picker(page, "substance").set_value(2)
        clean(page)
        selected = item_picker(page, "substance").value
        page.radio(key="qa_i_domain").set_value("nonclinical")
        clean(page)
        page.radio(key="qa_i_domain").set_value("quality")
        clean(page)
        self.assertEqual(quality_radio(page).value, "results")
        self.assertEqual(item_picker(page, "substance").value, selected)
        self.assertEqual(point_picker(page, "substance").value, 2)
        self.assertEqual(page.session_state["qa_selected_substance"]["id"], "AS-2")
        quality_radio(page).set_value("criteria")
        clean(page)
        quality_radio(page).set_value("results")
        clean(page)
        self.assertEqual(point_picker(page, "substance").value, 2)

    def test_quality_group_identity_never_merges_source_basis_analyte_or_method(self):
        rows = [row for row in quality_fixture()["quality"]["controls"] if row.get("analyte") == "AS"]
        self.assertEqual(len(quality_groups(rows, "results")), 1)
        variants = []
        for index, (key, value) in enumerate((("document_id", "b"), ("basis", "label"), ("unit", "mg"), ("analyte", "S"), ("method", "LC-B"), ("batch", "LOT-B"), ("test", "Water"))):
            variants.append({**rows[0], "id": "different-" + str(index), key: value})
        variants.append({**rows[0], "source_ref": {"table": 2}})
        grouped = quality_groups(rows + variants, "results")
        self.assertEqual(len(grouped), 10)  # conflicting measured units keep the blank point separate
        self.assertEqual(sum(len(group["rows"]) for group in grouped), 11)
        for table in (None, ""):
            unknown = [{**row, "source_ref": {"table": table}} for row in rows]
            self.assertEqual(len(quality_groups(unknown, "results")), 3)
        for field in ("format", "part", "sheet"):
            different = {**rows[0], "source_ref": {**rows[0]["source_ref"], field: "different-namespace"}}
            self.assertEqual(len(quality_groups(rows + [different], "results")), 2)

    def test_blank_point_unit_is_not_guessed_when_measured_units_conflict(self):
        rows = [row for row in quality_fixture()["quality"]["controls"] if row.get("analyte") == "AS"]
        grouped = quality_groups(rows, "results")
        self.assertEqual(len(grouped), 1)
        self.assertEqual(grouped[0]["missing_unit_navigation"], 1)
        self.assertEqual(grouped[0]["rows"][-1]["unit"], "")
        different = {**rows[0], "id": "mass-result", "unit": "mg"}
        grouped = quality_groups(rows + [different], "results")
        self.assertEqual(len(grouped), 3)
        self.assertTrue(any(len(group["rows"]) == 1 and group["rows"][0]["id"] == "AS-2" for group in grouped))

    def test_results_default_without_criteria_preserves_all_rows_and_escapes_values(self):
        data = quality_fixture()
        data["quality"]["controls"] = [row for row in data["quality"]["controls"] if row.get("record_kind") == "timepoint_observation"]
        data["quality"]["controls"][0]["result"] = "<img src=x onerror=bad()>"
        data["counts"].update(substance_controls=5, product_controls=2)
        page = start_quality_fixture(data)
        self.assertEqual(quality_radio(page).value, "results")
        html = "\n".join(item.proto.body for item in page.get("html"))
        self.assertNotIn("<img", html)
        self.assertIn("&lt;img", html)
        quality_radio(page).set_value("all")
        clean(page)
        self.assertEqual(sum(len(frame.value) for frame in page.dataframe), 7)
        self.assertEqual(len(item_picker(page, "substance").options), 2)
        self.assertTrue(page.session_state["qa_model_unchanged"])
        source_panels_are_closed(self, page)

    def test_same_named_series_in_different_tables_have_unique_selectable_labels(self):
        data = quality_fixture()
        original = [row for row in data["quality"]["controls"] if row.get("analyte") == "AS"]
        duplicate = [{**deepcopy(row), "id": "other-" + row["id"], "source_ref": {**row["source_ref"], "table": 2}} for row in original]
        data["quality"]["controls"].extend(duplicate)
        data["counts"]["substance_controls"] += len(duplicate)
        page = start_quality_fixture(data)
        quality_radio(page).set_value("results")
        clean(page)
        picker = item_picker(page, "substance")
        self.assertEqual(len(picker.options), len(set(picker.options)))
        groups = quality_groups([row for row in data["quality"]["controls"] if row["entity"] == "substance"], "results")
        for table in (1, 2):
            target = next(group for group in groups if group["rows"][0].get("analyte") == "AS" and group["rows"][0]["source_ref"]["table"] == table)
            item_picker(page, "substance").set_value(target["key"])
            clean(page)
            point_picker(page, "substance").set_value(2)
            clean(page)
            self.assertEqual(page.session_state["qa_selected_substance"]["source_ref"]["table"], table)
            self.assertEqual(page.session_state["qa_selected_substance"]["timepoint"], "12M")

    def test_quality_source_model_switch_does_not_reuse_a_previous_row_index(self):
        data = quality_fixture()
        alternate = deepcopy(data)
        for row in alternate["quality"]["controls"]:
            row["document_id"] = "different-source"
            if row.get("record_kind") == "timepoint_observation" and row["result"]:
                row["result"] = "Different source value"
        page = start_quality_fixture(data, alternate)
        quality_radio(page).set_value("results")
        clean(page)
        point_picker(page, "substance").set_value(2)
        clean(page)
        page.checkbox(key="qa_alternate").set_value(True)
        clean(page)
        self.assertEqual(quality_radio(page).value, "criteria")
        quality_radio(page).set_value("results")
        clean(page)
        self.assertEqual(point_picker(page, "substance").value, 0)
        self.assertEqual(page.session_state["qa_selected_substance"]["document_id"], "different-source")
        page.checkbox(key="qa_alternate").set_value(False)
        clean(page)
        self.assertEqual(quality_radio(page).value, "results")
        self.assertEqual(point_picker(page, "substance").value, 2)
    def test_composition_more_than_eight_rows_remains_available_in_closed_full_table(self):
        script=f"""import sys
import streamlit as st
from copy import deepcopy
sys.path.insert(0,{str(ROOT)!r})
from scripts.validate_document_intelligence import model
from document_intelligence_ui import render
report,metrics,data=model()
data['quality']['composition']=[{{'component':f'Synthetic component {{i}}','amount':f'{{i}} mg','function':'Excipient','document_name':'Synthetic source','document_id':'fixture','location':f'Row {{i}}'}} for i in range(13)]
st.session_state['before']=deepcopy(data)
render(report,metrics,'ko',intelligence=data)
st.session_state['after']=data
"""
        page=clean(AppTest.from_string(script,default_timeout=40))
        panel=next(item for item in page.expander if item.label.startswith('조성 전체'))
        self.assertFalse(panel.proto.expanded)
        self.assertEqual(len(panel.dataframe[0].value),13)
        self.assertIn('Synthetic component 12',panel.dataframe[0].value.to_string())
        self.assertEqual(page.session_state['before'],page.session_state['after'])
        html='\n'.join(item.proto.body for item in page.get('html'))
        self.assertNotIn('Synthetic component 12',html)

    def test_quality_toxicology_and_resolution_stay_distinct(self):
        report, metrics, data = model()
        self.assertEqual(data["quality"]["identity"]["product"][0]["value"], "Fixture Tablet")
        self.assertEqual(data["quality"]["identity"]["strength"][0]["value"], "40 mg")
        self.assertEqual(data["quality"]["identity"]["dosage_form"][0]["value"], "Tablet")
        self.assertEqual(data["quality"]["identity"]["route"][0]["value"], "Oral")
        substance = [row for row in data["quality"]["controls"] if row["entity"] == "substance"]
        product = [row for row in data["quality"]["controls"] if row["entity"] == "product"]
        self.assertEqual(len(substance), 2)
        self.assertTrue(all(row["result"] == "" and row["comparison"] == "unassessed" for row in substance))
        self.assertEqual([row["comparison"] for row in product], ["within", "outside"])
        studies = data["nonclinical"]["studies"]
        self.assertEqual(len(studies), 2)
        self.assertEqual(studies[0]["noael"], "10 mg/kg/day")
        self.assertEqual(studies[1]["status"], "planned")
        self.assertIn("Reversible", " ".join(studies[0]["findings"]))
        self.assertEqual(data["resolution"]["issues"][0]["cause_status"], "suspected")
        self.assertEqual(data["resolution"]["issues"][0]["status"], "proposed")

    def test_uploaded_reference_name_never_verifies_the_issue(self):
        _, _, data = model([record(), record("VAL-01.pdf", "Synthetic reference document; no validation result established.")])
        issue = data["resolution"]["issues"][0]
        self.assertEqual(issue["proof_status"], "unverified")
        matches = [link for link in issue["links"] if link.get("matching_upload_ids")]
        self.assertTrue(matches, issue)
        self.assertTrue(all(link["verification"] == "unverified" and link["match_basis"] == "filename_only" for link in matches))

    def test_study_route_never_becomes_product_route_or_a_product_conflict(self):
        altered = SOURCE.replace("Study ID: TOX-01\nStudy type: Repeat-dose toxicity\nSpecies: Rat\nRoute: Oral",
                                 "Study ID: TOX-01\nStudy type: Repeat-dose toxicity\nSpecies: Rat\nRoute: Intravenous")
        report, _, data = model([record(text=altered)])
        self.assertEqual({item["value"] for item in data["quality"]["identity"]["route"]}, {"Oral"})
        self.assertEqual(data["nonclinical"]["studies"][0]["route"], "Intravenous")
        self.assertFalse([conflict for conflict in data["profile_conflicts"] if conflict["field"] == "route"])
        self.assertTrue(any(conflict["field"] == "route" for conflict in report["conflicts"]))

    def test_inputs_are_not_mutated_and_empty_is_not_complete(self):
        report, metrics, complete = model()
        self.assertFalse(complete["limited"], complete["limitations"])
        saved = deepcopy((report, metrics))
        build_document_intelligence(report, metrics)
        self.assertEqual((report, metrics), saved)
        _, _, data = model([record(text="Synthetic document with no control or study fields.")])
        self.assertEqual((data["counts"]["studies"], data["counts"]["issues"]), (0, 0))
        self.assertEqual(data["review_status"], "unconfirmed")

    def test_dose_plot_never_mixes_or_converts_units(self):
        study = {"doses": ["0 mg/kg/day", "10 mg/kg/day", "100 mg/kg/day"], "noael": "0 mg/kg/day", "status": "reported"}
        self.assertIn("NOAEL", dose_graph(study, "ko"))
        self.assertEqual(dose_graph({**study, "doses": ["10 mg/mL", "100 mg/kg/day"]}, "ko"), "")
        graph = dose_graph({**study, "noael": "10 mg/mL"}, "ko")
        self.assertNotIn('data-noael-marker="true"', graph)
        self.assertNotIn('data-noael-marker="true"', dose_graph({**study, "status": "planned"}, "ko"))
        self.assertIn('data-noael-marker="true"', dose_graph({**study, "doses": ["0, 10, 100 mg/kg/day"]}, "ko"))

    def test_actual_upload_switches_domains_and_preserves_evidence(self):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=40)
        page.query_params.update({"enter": "1", "page": "ctd", "lang": "ko"})
        clean(page)
        page.file_uploader(key="ctd_upload_0").set_value([("fixture.txt", SOURCE.encode(), "text/plain")])
        clean(page)
        page.button(key="ctd_import").click()
        clean(page)
        self.assertEqual(page.radio(key="ctd_intelligence_domain").value, "quality")
        html = "\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("98.0", html)
        self.assertIn("99.2", html)
        source_panels_are_closed(self, page)
        page.radio(key="ctd_intelligence_domain").set_value("nonclinical")
        clean(page)
        html = "\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("TOX-01", html)
        self.assertIn("10 mg/kg/day", html)
        self.assertNotIn("RAW ONLY narrative", html)
        source_panels_are_closed(self, page)
        page.radio(key="ctd_intelligence_domain").set_value("resolution")
        clean(page)
        html = "\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("protective packaging", html)
        self.assertIn("원인 가설", html)
        source_panels_are_closed(self, page)

    def test_standalone_analysis_has_the_same_structured_domains(self):
        page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=40)
        page.query_params.update({"enter": "1", "page": "extract", "lang": "ko"})
        clean(page)
        page.file_uploader(key="doc_extraction_upload").set_value(("fixture.txt", SOURCE.encode(), "text/plain"))
        clean(page)
        page.button(key="doc_extraction_submit").click()
        clean(page)
        self.assertEqual(page.session_state["standalone_document_extraction"]["result"]["status"], "ok")
        self.assertTrue(any(widget.key.endswith("_domain") for widget in page.radio))
        self.assertIn("Fixture Tablet", "\n".join(item.proto.body for item in page.get("html")))
        source_panels_are_closed(self, page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
