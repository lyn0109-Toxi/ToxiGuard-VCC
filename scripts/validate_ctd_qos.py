"""Regression tests with generated CTD evidence only."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_qos import build_qos
from ctd_qos_ui import offline_report


def source(code, row):
    return dict(document_id="d", section_code=code, section_id=code,
                source_ref=dict(format="docx", table=1, row=row))


class QualityReview(unittest.TestCase):
    def setUp(self):
        codes = ("3.2.P.5.4", "3.2.P.8.3", "3.2.P.1", "3.2.P.5.1", "3.2.P.8.1")
        self.report = dict(documents=[dict(id="d", name="test.docx", profile=dict(family="ctd"))],
                           sections=[dict(id=c, code=c, document_id="d", kind="content",
                                          evidence_status="body_located") for c in codes])
        self.rows = [dict(**source(codes[0], n+2), entity="product", batch=b, test="Assay",
                          unit="%", basis="label", criterion="95–105%", lower=95, upper=105,
                          comparison="outside" if x < 95 else "within", value=x, result=str(x))
                     for n, (b, x) in enumerate(zip("ABC", [100.2, 99.4, 94.6]))]
        self.points = [dict(**source(codes[1], 8), time_months=m, value=y, result=str(y), unit="%")
                       for m, y in [(9, .14), (0, .05), (3, .08)]]
        self.series = dict(**source(codes[1], 8), entity="product", id="s", batch="A", test="Impurity",
                           condition="long term", basis="label", unit="%", points=self.points)
        self.outcomes = dict(quality=dict(records=self.rows), stability=dict(series=[self.series]))

    def documents(self):
        return build_qos(self.report, self.outcomes)["documents"]

    def data(self):
        return self.documents()[0]

    def test_mean_cannot_clear_an_individual_excursion(self):
        g, = self.data()["batches"]
        self.assertEqual((g["stats"]["n"], g["outside"]), (3, 1))
        self.assertAlmostEqual(g["stats"]["mean"], 98.06666667)
        self.assertAlmostEqual(g["stats"]["sample_sd"], 3.02875112)
        self.assertAlmostEqual(g["stats"]["rsd_pct"], 3.08846137)
        self.assertAlmostEqual(g["points"][2]["outside_delta"], -.4)
        self.assertEqual(g["points"][2]["source"]["ref"]["row"], 4)

    def test_never_mix_different_basis_method_limit_table_or_units(self):
        for change in (dict(unit="mg"), dict(basis="dry"), dict(method="M2"), dict(upper=110),
                       dict(strength="2 mg"), dict(source_ref=dict(format="docx", table=2))):
            with self.subTest(change=change):
                self.rows.append({**self.rows[0], **change})
                self.assertEqual([g["stats"]["n"] for g in self.data()["batches"]], [3, 1])
                self.rows.pop()

    def test_duplicate_and_zero_mean(self):
        self.rows.append(deepcopy(self.rows[0]))
        self.assertIsNone(self.data()["batches"][0]["stats"])
        self.rows.pop()
        for row in self.rows:
            row.update(value=0, result="0", comparison="outside")
        self.assertIsNone(self.data()["batches"][0]["stats"]["rsd_pct"])

    def test_ocr_incompleteness_and_nonfinite_values_excluded(self):
        self.rows[0]["source_ref"]["ocr"] = True
        self.rows[1]["evidence_ref"] = {"row_complete": False}
        self.rows[2]["value"] = float("nan")
        doc = self.data()
        self.assertEqual(doc["batches"], [])
        self.assertEqual(len(doc["held_batch_rows"]), 3)

    def test_ols_uses_distinct_actual_months_per_batch(self):
        self.outcomes["stability"]["series"].append({**self.series, "batch": "B", "id": "s2",
                                                   "points": [dict(p, value=.3) for p in self.points]})
        a, b = self.data()["trends"][0]["batches"]
        self.assertEqual([p["month"] for p in a["points"]], [0, 3, 9])
        self.assertAlmostEqual(a["fit"]["slope_per_month"], .01)
        self.assertAlmostEqual(a["fit"]["r2"], 1)
        self.assertAlmostEqual(a["delta"], .09)
        self.assertIsNone(b["fit"]["r2"])
        self.assertNotIn("upper", self.data()["trends"][0])

    def test_replicates_censored_and_unverified_points_do_not_produce_fit(self):
        for change in (dict(result="ND"), dict(result="<0.05"), dict(unit="mg"), dict(ocr=True),
                       dict(time_months=3), dict(batch="B"), dict(document_id="other")):
            self.points.append({**self.points[0], "time_months": 12, **change})
            self.assertIsNone(self.data()["trends"][0]["batches"][0]["fit"])
            self.points.pop()

    def test_stability_comparison_is_scoped_and_has_no_release_limit(self):
        other = dict(self.series, batch="B", id="s2", points=[
            dict(p, value=.05 + p["time_months"] * .005) for p in self.points])
        self.outcomes["stability"]["series"].append(other)
        group, = self.data()["trends"]
        self.assertAlmostEqual(group["comparison"]["relative_pct"], 100)
        self.assertIsNone(group["comparison"]["within"])
        self.assertNotIn("example_limit", group)
        self.assertIn("100%", offline_report(self.data(),"en"))
        for key,value in [("method", "different"),("condition", "accelerated"),("basis","dry")]:
            original = other.get(key)
            other[key] = value
            self.assertTrue(all(not g.get("comparison") for g in self.data()["trends"]))
            other[key] = original
        self.report["documents"][0]["limited"] = True
        self.assertNotIn("comparison", self.data()["trends"][0])

    def test_review_snapshot_matches_exports_and_leaves_original_unchanged(self):
        import csv
        from stability_pair import EXAMPLE_CSV
        from stability_pair_ui import pair_report
        from streamlit.testing.v1 import AppTest
        rows = list(csv.DictReader(EXAMPLE_CSV.read_text().splitlines()))
        self.outcomes["stability"]["series"] = [
            dict(self.series, batch=batch, id=batch, points=[
                dict(self.points[0], time_months=float(r["month"]), result=r["value"], value=float(r["value"]))
                for r in rows if r["batch"] == batch]) for batch in sorted({r["batch"] for r in rows})]
        original = self.documents()
        app = AppTest.from_string(
            "import streamlit as st\nfrom ctd_qos_ui import render\n"
            "st.session_state['view']=render(st.session_state['raw'],'en','example-1234')", default_timeout=90)
        app.session_state["raw"] = {"documents": deepcopy(original)}
        app.run()
        app.pills[0].set_value("trends").run()
        app.number_input[0].set_value(.15)
        app.text_input[0].set_value("Example <v2>").run()
        app.select_slider[0].set_value(24.).run()
        self.assertFalse(app.exception)
        view = app.session_state["view"]
        self.assertTrue(view)
        review = view["comparison"]
        self.assertEqual(review["within"], 13)
        self.assertEqual(view["focus"], 24)
        for html in (offline_report(original[0], "en", view),
                     pair_report(review, "en", "Impurity", "%", view["source"], focus=view["focus"]),
                     "".join(h.proto.body for h in app.get("html"))):
            for marker in ("13/14", "46%", "Month 24", "Limit ≤ 0.15%"):
                self.assertIn(marker, html)
            self.assertNotIn("Example <v2>", html)
        self.assertIn("Example &lt;v2&gt;", offline_report(original[0], "en", view))
        self.assertNotIn("13/14", offline_report(dict(original[0], document_id="other"), "en", view))
        app.pills[0].set_value("batches").run()
        self.assertEqual(app.session_state["view"], view)
        app.pills[0].set_value("trends").run()
        self.assertEqual(app.session_state["view"], view)
        app.text_input[0].set_value("").run()
        self.assertIsNone(app.session_state["view"]["comparison"]["limit"])
        self.assertEqual(original, app.session_state["raw"]["documents"])

    def test_filename_does_not_apply_demo_profile_or_clear_missing_basis(self):
        self.report["documents"][0]["name"] = "01_LY-01_CTD.docx"
        self.series.update(batch="LY-01-P01", test="Impurity A", basis="unspecified", study_type="long_term")
        self.outcomes["stability"]["series"].append(dict(self.series, batch="LY-01-P02", id="s2"))
        group, = self.data()["trends"]
        self.assertFalse(self.data()["marked_fictional"])
        self.assertNotIn("example_limit", group)
        self.assertIsNone(group["comparison"])
        self.assertIsNone(group["batches"][0]["fit"])

    def test_no_protocol_or_table_of_contents(self):
        self.report["documents"][0]["profile"]["family"] = "cta"
        self.assertFalse(self.documents())
        self.report["documents"][0]["profile"]["family"] = "ctd"
        for section in self.report["sections"]:
            section["evidence_status"] = "toc_only"
        self.assertFalse(self.documents())

    def test_identical_section_ids_in_different_files(self):
        self.report["documents"].append(dict(id="e", name="other", profile=dict(family="ctd")))
        self.report["sections"].append(dict(self.report["sections"][0], document_id="e"))
        self.rows.append(dict(self.rows[0], document_id="e", batch="D"))
        first, second = self.documents()
        self.assertEqual(first["batches"][0]["stats"]["n"], 3)
        self.assertEqual(second["batches"][0]["stats"]["n"], 1)
        self.assertIsNone(second["batches"][0]["stats"]["sample_sd"])
        self.assertFalse(second["trends"])

    def test_composition_requires_unique_parts_and_explicit_mass_per_unit(self):
        parts = self.report["composition"] = [
            dict(**source("3.2.P.1", i), amount=x, component=name,
                 header_evidence={"text": "Component   Amount (mg/tablet)"})
            for i, (name, x) in enumerate([("A", "40"), ("B", "210")])]
        self.assertEqual(self.data()["composition"][0]["listed_mass"], 250)
        for name in ("A", "Total", "합계"):
            parts[1]["component"] = name
            self.assertFalse(self.data()["composition"])
        parts[1]["component"] = "B"
        parts[0]["header_evidence"]["text"] = "Amount"
        self.assertFalse(self.data()["composition"])

    def test_offline_untrusted_text_language_and_explicit_demo_marker(self):
        attack = "<script>alert(1)</script>"
        self.report["documents"][0]["name"] = attack
        self.rows[0]["batch"] = attack
        self.report["sections"][-1]["source_units"] = [{"text": attack}]
        self.assertFalse(self.data()["marked_fictional"])
        self.report["sections"].append(dict(document_id="d", code="", text="가상 품목 임의 예시"))
        for lang, label in [("ko", "가상 품목"), ("en", "Fictional product")]:
            html = offline_report(self.data(), lang)
            self.assertNotIn(attack, html)
            self.assertIn("&lt;script&gt;", html)
            self.assertIn(label, html)
            self.assertIn("data:image/svg+xml;base64", html)
            self.assertIn('href="#trends"', html)
            self.assertIn('id="scope"', html)


if __name__ == "__main__":
    unittest.main()
