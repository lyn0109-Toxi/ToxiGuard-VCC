"""Run the actual VCC home and both D-7 entry points."""
from datetime import datetime, timedelta, timezone, time
from pathlib import Path
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.validate_document_risk import clean
from request_risk_ui import KEY
from request_risk import BUILD
from scripts.validate_request_risk import fixture


def submit(page, form):
    next(b for b in page.button if form in (b.key or "")).click()
    clean(page)
    assert not page.error,[e.value for e in page.error]


class RequestUITest(unittest.TestCase):
    def test_demo_context(self):
        for lang in ("ko","en"):
            page=AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=60)
            page.query_params.update({"lang":lang})
            clean(page)
            page.toggle(key="vcc_alert_demo").set_value(True)
            clean(page)
            page.radio(key="vcc_demo_version").set_value("context")
            clean(page)
            self.assertEqual(len(page.selectbox(key="vcc_example_signal_context").options),4)
            self.assertNotIn(KEY,page.session_state)

            page.radio(key="vcc_demo_version").set_value("indirect")
            clean(page)
            self.assertEqual(len(page.selectbox(key="vcc_example_signal_indirect").options),5)
            self.assertTrue(any("neither incomplete nor pending" in x.value for x in page.info))
            self.assertNotIn(KEY,page.session_state)

    def test_versions_readiness_and_group_scores(self):
        for lang in ("ko", "en"):
            page = AppTest.from_file(str(ROOT/"streamlit_app.py"), default_timeout=60)
            page.query_params.update({"lang":lang, "enter":"1", "page":"ctd"})
            rows=fixture(180)
            page.session_state[KEY] = rows + [dict(r,detector_build="document-alerts-2.3",
                request_id="legacy"+r["request_id"]) for r in rows]
            clean(page)
            self.assertEqual(page.radio(key="vcc_d7_eval_build").value,BUILD)
            page.radio(key="vcc_d7_eval_build").set_value("document-alerts-2.3")
            clean(page)
            page.button(key="vcc_d7_evaluate").click()
            clean(page)
            self.assertTrue(any("Brier" in x.value.columns for x in page.dataframe))
            self.assertTrue(any("관측 비율" in x.proto.body or "Observed" in x.proto.body for x in page.get("html")))
            self.assertEqual(len(page.session_state[KEY]),360)

    def test_workflow(self):
        for route,lang in [("ctd","ko"),("documents","en")]:
            page=AppTest.from_file(str(ROOT/"streamlit_app.py"),default_timeout=60)
            page.query_params.update({"lang":lang,"enter":"1","page":route})
            clean(page)
            page.toggle(key="vcc_d7_toggle").set_value(True)
            clean(page)
            page.text_input(key="vcc_d7_project").set_value("P1")
            page.text_input(key="vcc_d7_request").set_value("ID-1")
            page.date_input(key="vcc_d7_due").set_value((datetime.now(timezone.utc)-timedelta(days=3)).date())
            page.time_input(key="vcc_d7_time").set_value(time(16,0))
            page.number_input(key="vcc_d7_n").set_value(1)
            page.number_input(key="vcc_d7_days").set_value(7)
            page.checkbox(key="vcc_d7_verified").set_value(True)
            submit(page,"vcc_d7_new")
            self.assertEqual(len(page.session_state[KEY]),1)
            self.assertEqual(page.session_state[KEY][0]["detector_build"],"unverified")
            page.selectbox(key="vcc_d7_event_0").set_value("missing")
            clean(page)
            page.checkbox(key="vcc_d7_checked").set_value(True)
            submit(page,"vcc_d7_log")
            self.assertIn("1 / 1",[m.value for m in page.metric])
            page.button(key="vcc_d7_evaluate").click()
            clean(page)
            self.assertTrue(any("이력이 부족" in x.value or "Insufficient history" in x.value for x in page.info))
            page.checkbox(key="vcc_d7_ack").set_value(True)
            clean(page)
            page.button(key="vcc_d7_clear").click()
            clean(page)
            self.assertNotIn(KEY,page.session_state)


if __name__=="__main__":
    unittest.main()
