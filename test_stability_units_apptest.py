from copy import deepcopy
import unittest
from streamlit.testing.v1 import AppTest


SCRIPT = """
import streamlit as st
from ctd_outcomes_ui import _stability
_stability(st.session_state['data'], st.session_state['lang'], 'test')
"""


class TestStabilityUnitsApp(unittest.TestCase):
    def test_missing_and_mixed_units_withhold_chart_and_retain_rows(self):
        for lang in ("ko", "en"):
            for units in (("mg", "%"), ("mg", None), (None, None)):
                with self.subTest(lang=lang, units=units):
                    data = {"series":[{"test":"Assay", "points":[
                        {"time_months":0, "result":"5", "value":5, "unit":units[0]},
                        {"time_months":6, "result":"6", "value":6, "unit":units[1]}]}]}
                    original = deepcopy(data)
                    app = AppTest.from_string(SCRIPT, default_timeout=30)
                    app.session_state["data"] = data
                    app.session_state["lang"] = lang
                    app.run()
                    self.assertFalse(app.exception, [e.message for e in app.exception])
                    self.assertEqual(len(app.get("vega_lite_chart")), 0)
                    self.assertTrue(app.warning)
                    column = "결과" if lang == "ko" else "Result"
                    self.assertEqual(app.dataframe[0].value[column].tolist(), ["5", "6"])
                    self.assertEqual(app.session_state["data"], original)

    def test_series_unit_fallback_unchanged(self):
        app = AppTest.from_string(SCRIPT, default_timeout=30)
        app.session_state["lang"] = "en"
        app.session_state["data"] = {"series":[{"test":"Assay", "unit":"%", "points":[
            {"time_months":0,"result":"5","value":5,"unit":"%"},
            {"time_months":6,"result":"6","value":6,"unit":None}]}]}
        app.run()
        self.assertFalse(app.exception, [e.message for e in app.exception])
        self.assertFalse(app.warning)
        self.assertEqual(len(app.get("vega_lite_chart")), 1)
        self.assertEqual(app.dataframe[0].value["Point-level recorded unit"].tolist(), ["%", "Not separately recorded"])


if __name__ == "__main__":
    unittest.main()
