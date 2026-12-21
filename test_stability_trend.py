import unittest
import numpy as np
from scipy.stats import t
from stability_trend import DEMO,compare,parse,study
from stability_pair import EXAMPLE_CSV, EXAMPLE_LIMIT, compare_pair, csv_batches


class PairedTrendReview(unittest.TestCase):
    def setUp(self):
        groups = parse(EXAMPLE_CSV.read_text(encoding="utf-8"))
        _, fits, _, _ = study(groups, EXAMPLE_LIMIT)
        self.a, self.b = csv_batches(groups, fits)

    def test_ly01_uses_all_times_and_unrounded_slope_ratio(self):
        p = compare_pair(self.a, self.b, EXAMPLE_LIMIT)
        self.assertEqual((p["within"], p["total"], p["faster"]), (14, 14, 0))
        self.assertEqual(p["ties"], [3, 9])
        self.assertEqual([v[-1] for v in p["values"]], [.18, .15])
        np.testing.assert_allclose(p["end_margins"], [.02, .05])
        np.testing.assert_allclose(p["slopes"], [.005938123752495, .004061876247505])
        self.assertAlmostEqual(p["relative_pct"], 46.191646191646)
        self.assertEqual(compare_pair(self.b, self.a)["faster"], 1)

    def test_criterion_inclusive_optional_and_directional(self):
        self.assertIsNone(compare_pair(self.a, self.b)["within"])
        self.assertEqual(compare_pair(self.a, self.b, .15)["within"], 13)
        self.assertEqual(compare_pair(self.a, self.b, .05, -1)["within"], 13)
        self.assertIsNone(compare_pair(self.a, self.b, float("nan")))

    def test_flat_opposite_or_equal_slope_withholds_ratio(self):
        for v in (0., 1e-20, -.01, self.a["fit"]["slope_per_month"]):
            modified = dict(self.b, fit={"slope_per_month": v})
            self.assertIsNone(compare_pair(self.a, modified)["relative_pct"])

    def test_ambiguous_observations_or_different_times_do_not_compare(self):
        for change in (dict(batch=self.a["batch"]), dict(fit=None), dict(held=1),
                       dict(duplicated=True), dict(points=self.b["points"][:-1])):
            self.assertIsNone(compare_pair(self.a, dict(self.b, **change)))

    def test_labels_escaped_no_external_requests_and_ko_en(self):
        from stability_pair_ui import pair_html
        pair = compare_pair(self.a, self.b, EXAMPLE_LIMIT)
        for lang, text in (("ko", "9개월 · 동률"),("en", "Month 9 · Tie")):
            html = pair_html(pair, lang, "<script>hi</script>", "%")
            self.assertIn(text, html)
            self.assertIn("14/14", html)
            self.assertIn("46%", html)
            self.assertIn("0.00594", html)
            self.assertIn("0.00406", html)
            self.assertIn("data:image/svg+xml", html)
            self.assertNotIn("<script>", html)

    def test_quiz_hides_answer_then_updates_selected_month(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string(
            "from stability_pair_ui import show_example\nshow_example('en', quiz=True)",
            default_timeout=30).run()
        self.assertFalse(app.exception)
        self.assertFalse(app.select_slider)
        app.pills(key="ctd_qos_guess").set_value("P01").run()
        self.assertFalse(app.exception)
        self.assertTrue(app.success)
        self.assertEqual(app.select_slider[0].value, 9)
        app.select_slider[0].set_value(24.).run()
        self.assertTrue(any("Month 24" in el.proto.body for el in app.get("html")))

    def test_uploaded_csv_uses_user_limit_after_scope_confirmation(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string(
            "from stability_trend_ui import render_stability\nrender_stability('en')",default_timeout=30).run()
        app.toggle(key="stability_demo").set_value(False).run()
        for key, val in [("stb_scope","Example"),("stb_unit","%"),("stb_src","3.2.P.8.3")]:
            app.text_input(key=key).set_value(val)
        app.number_input(key="stb_limit").set_value(.15)
        app.file_uploader(key="stb_upload").set_value(("demo.csv", EXAMPLE_CSV.read_bytes(), "text/csv")).run()
        self.assertFalse(app.select_slider)
        app.checkbox(key="stb_confirm").set_value(True).run()
        self.assertFalse(app.exception)
        self.assertTrue(any("13/14" in el.proto.body for el in app.get("html")))
        self.assertIn("24", app.error[0].value)


    def test_confirmation_expires_on_changed_input_but_not_month(self):
        from streamlit.testing.v1 import AppTest
        app = AppTest.from_string("from stability_trend_ui import render_stability\nrender_stability('en')",
                                  default_timeout=90).run()
        app.toggle(key="stability_demo").set_value(False).run()
        for key, value in (("stb_scope", "Example"), ("stb_unit", "%"), ("stb_src", "3.2.P.8.3")):
            app.text_input(key=key).set_value(value)
        app.number_input(key="stb_limit").set_value(.2)
        csv = EXAMPLE_CSV.read_bytes()
        app.file_uploader(key="stb_upload").set_value(("demo.csv", csv, "text/csv")).run()
        app.checkbox(key="stb_confirm").set_value(True).run()
        app.select_slider[0].set_value(24.).run()
        self.assertTrue(app.checkbox(key="stb_confirm").value)
        for step in ("file", "unit", "limit", "paste"):
            with self.subTest(change=step):
                if step == "file":
                    app.file_uploader(key="stb_upload").set_value(("demo.csv", csv.replace(b"0.18", b"0.21"), "text/csv")).run()
                elif step == "unit":
                    app.text_input(key="stb_unit").set_value("ppm").run()
                elif step == "limit":
                    app.number_input(key="stb_limit").set_value(.15).run()
                else:
                    app.file_uploader(key="stb_upload").set_value(None).run()
                    app.text_area(key="stb_csv").set_value(csv.decode()).run()
                    app.checkbox(key="stb_confirm").set_value(True).run()
                    app.text_area(key="stb_csv").set_value(csv.decode().replace("0.18","0.21")).run()
                self.assertFalse(app.exception)
                self.assertFalse(app.checkbox(key="stb_confirm").value)
                self.assertFalse(app.select_slider)
                app.checkbox(key="stb_confirm").set_value(True).run()
                self.assertFalse(app.exception)
                self.assertTrue(app.select_slider)
                if step=="file":
                    self.assertIn("24",app.error[0].value)


class TrendReview(unittest.TestCase):
    def test_exact_upper(self):
        g=parse("batch,month,value\nA,0,1\nA,2,2\nA,4,3\nA,6,4")
        self.assertAlmostEqual(study(g,3.5)[2][0],5)
        self.assertIsNone(study(g,3.5)[1]["A"]["p_value"])
        self.assertIsNone(study(g,4)[3])
    def test_exact_lower(self):
        g=parse("batch,month,value\nA,0,100\nA,3,98\nA,6,96\nA,9,94")
        self.assertAlmostEqual(study(g,95,-1)[2][0],7.5)
    def test_no_extrapolate(self):
        self.assertIsNone(study(parse(DEMO),.60)[2])
    def test_first_batch(self):
        _,_,e,o=study(parse(DEMO),.475)
        self.assertEqual(e[1],"DEMO-B")
        self.assertIsNone(o)
    def test_bounds_independently(self):
        g=parse(DEMO)
        x,y=g["DEMO-B"]
        a=np.column_stack([np.ones(len(x)),x])
        beta=np.linalg.lstsq(a,y,rcond=None)[0]
        sigma=np.linalg.norm(y-a@beta)/np.sqrt(len(x)-2)
        point=np.array([1,12])
        expected=point@beta+t.ppf(.95,len(x)-2)*sigma*np.sqrt(point@np.linalg.inv(a.T@a)@point)
        self.assertAlmostEqual(study(g,.48)[1]["DEMO-B"]["bound"](12),expected,12)
    def test_reject_inputs(self):
        for sample in ("batch,month,value\nA,0,BLQ",DEMO+"\nDEMO-A,0,1",DEMO.replace("DEMO-A,0,0.08","DEMO-A,0,nan")):
            with self.assertRaises(ValueError):parse(sample)
    def test_models_time_order_and_separation(self):
        x,y=parse(DEMO)["DEMO-A"]
        a=compare(x,y,["OLS","Ridge (quadratic)","Random Forest"])
        self.assertEqual([row["n"] for row in a],[3,3,3])
        self.assertTrue(all(row["RMSE"]>=row["MAE"] for row in a))
        self.assertAlmostEqual(compare(x,3+2*x,["OLS"])[0]["RMSE"],0)
    def test_common_window_and_oos(self):
        g=parse(DEMO)
        g["DEMO-A"]=(g["DEMO-A"][0][:-1],g["DEMO-A"][1][:-1])
        h,_,cross,oos=study(g,.43)
        self.assertEqual(h,18)
        self.assertIsNone(cross)
        self.assertEqual(oos,(24,"DEMO-B"))

if __name__=="__main__":unittest.main()
