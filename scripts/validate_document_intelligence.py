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
from document_intelligence_ui import dose_graph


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


class IntelligenceChecks(unittest.TestCase):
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
        html = "\n".join(item.value for item in page.get("html"))
        self.assertIn("98.0", html)
        self.assertIn("99.2", html)
        source_panels_are_closed(self, page)
        page.radio(key="ctd_intelligence_domain").set_value("nonclinical")
        clean(page)
        html = "\n".join(item.value for item in page.get("html"))
        self.assertIn("TOX-01", html)
        self.assertIn("10 mg/kg/day", html)
        self.assertNotIn("RAW ONLY narrative", html)
        source_panels_are_closed(self, page)
        page.radio(key="ctd_intelligence_domain").set_value("resolution")
        clean(page)
        html = "\n".join(item.value for item in page.get("html"))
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
        self.assertIn("Fixture Tablet", "\n".join(item.value for item in page.get("html")))
        source_panels_are_closed(self, page)


if __name__ == "__main__":
    unittest.main(verbosity=2)
