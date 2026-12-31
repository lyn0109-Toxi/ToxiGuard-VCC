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
from request_risk import BUILD, history_csv, snapshot, follow_up, entry_timing
from scripts.validate_request_risk import fixture


def submit(page, form):
    next(b for b in page.button if form in (b.key or "")).click()
    clean(page)
    assert not page.error,[e.value for e in page.error]


class RequestUITest(unittest.TestCase):
    def test_outcome_rehearsal_and_filters(self):
        for lang in ("ko","en"):
            page = AppTest.from_string(f"from request_risk_ui import render\nrender({lang!r})")
            def review():
                return next(s for s in page.selectbox if (s.key or "").startswith("vcc_d7_review_group"))
            clean(page)
            page.toggle(key="vcc_d7_toggle").set_value(True)
            clean(page)
            previous_id = None
            for step in range(3):
                page.checkbox(key=f"vcc_d7_practice_{step}").set_value(True)
                clean(page)
                if previous_id:
                    self.assertEqual(review().id, previous_id)
                page.button(key="vcc_d7_restore").click()
                clean(page)
                self.assertFalse(page.error)
                self.assertNotEqual(review().id, previous_id)
                self.assertEqual(review().value, "unflagged" if step else "pending")
                if step == 1:
                    before_filter = review().id
                    page.checkbox(key="vcc_d7_early_only").set_value(True)
                    clean(page)
                    self.assertNotEqual(review().id, before_filter)
                    self.assertEqual(review().value, "pending")
                    self.assertTrue(any("50.0%" in c.value and "100.0%" in c.value for c in page.caption))
                previous_id = review().id
            self.assertTrue(any("1 / 2 (50.0%)" in e.proto.body or "1 / 2건 (50.0%)" in e.proto.body
                                for e in page.get("html")))
            self.assertEqual(len(page.session_state[KEY]),5)
            self.assertTrue(any("SIM-4" in x.value for x in page.info))
            def cases():
                return next(d.value for d in page.dataframe if len(d.value.columns)==9
                            and d.value.columns[-1] in ("완비 접수 (KST)","Complete receipt (KST)"))
            self.assertEqual(cases().iloc[:,1].tolist(), ["SIM-4"])
            self.assertEqual(cases().iloc[0,-1],"2025-11-11 00:00")
            page.checkbox(key="vcc_d7_early_only").set_value(False)
            clean(page)
            self.assertEqual(cases().iloc[:,1].tolist(), ["SIM-4","SIM-5"])
            review().set_value("flagged_on_time")
            clean(page)
            self.assertEqual(review().value, "flagged_on_time")
            self.assertEqual(cases().iloc[:,1].tolist(),["SIM-3"])

    def test_no_file_rehearsal(self):
        for lang in ("ko","en"):
            page = AppTest.from_file(str(ROOT/"streamlit_app.py"), default_timeout=60)
            page.query_params.update({"lang":lang, "enter":"1", "page":"ctd"})
            clean(page)
            page.toggle(key="vcc_d7_toggle").set_value(True)
            clean(page)
            for step in (0,1):
                page.checkbox(key=f"vcc_d7_practice_{step}").set_value(True)
                clean(page)
                page.button(key="vcc_d7_restore").click()
                clean(page)
                self.assertFalse(page.error)
                self.assertEqual(len(page.session_state[KEY]), 4+step)
            self.assertIn("2 / 4", [m.value for m in page.metric])
            self.assertEqual(page.selectbox(key="vcc_d7_select").value, 3)
            self.assertTrue(any("SIM-5" in x.value for x in page.info))
            page.checkbox(key="vcc_d7_ack").set_value(True)
            clean(page)
            page.button(key="vcc_d7_clear").click()
            clean(page)
            self.assertNotIn(KEY, page.session_state)

    def test_csv_merge_and_filter(self):
        due = datetime(2025, 1, 10, tzinfo=timezone.utc)
        now = due + timedelta(days=1)
        opened = snapshot("P1","R1",due,"CTD.2",9,1,"yes",due-timedelta(days=7))
        closed = follow_up(opened, "received", due, now)
        late = dict(follow_up(opened, "missing", now, now), request_id="R2",
                    recorded_at=due.isoformat())
        for route,lang in (("ctd","ko"), ("documents","en")):
            page = AppTest.from_file(str(ROOT/"streamlit_app.py"), default_timeout=60)
            page.query_params.update({"lang":lang, "enter":"1", "page":route})
            clean(page)
            page.toggle(key="vcc_d7_toggle").set_value(True)
            clean(page)

            def upload(slot, rows):
                page.file_uploader(key=f"vcc_d7_upload_{slot}").set_value(
                    ("history.csv", history_csv(rows), "text/csv"))
                clean(page)

            upload(0, [opened])
            self.assertNotIn(KEY, page.session_state)
            page.button(key="vcc_d7_restore").click()
            clean(page)
            self.assertEqual(page.session_state[KEY], [opened])
            upload(1, [closed,late])
            self.assertFalse(page.error)
            self.assertEqual(page.session_state[KEY], [opened])
            page.button(key="vcc_d7_restore").click()
            clean(page)
            self.assertEqual(page.session_state[KEY], [closed,late])
            def rate():
                return next(d.value.iloc[0,-1] for d in page.dataframe
                            if d.value.columns[0] in ("D-7 경고","D-7 alert"))
            self.assertEqual(rate(), "50.0%")
            page.checkbox(key="vcc_d7_early_only").set_value(True)
            clean(page)
            self.assertEqual(rate(), "0.0%")
            upload(2, [closed,late])
            self.assertFalse(any(b.key=="vcc_d7_restore" for b in page.button))
            for clash in (dict(closed,days_open="30"), dict(closed,project_key="DEMO-1")):
                upload(2, [clash])
                self.assertTrue(page.error)
                self.assertFalse(any(b.key=="vcc_d7_restore" for b in page.button))
                self.assertEqual(page.session_state[KEY], [closed,late])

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
            self.assertEqual(entry_timing(page.session_state[KEY][0]), "late")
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
