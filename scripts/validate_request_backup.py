"""Boundary and rerun tests for the optional encrypted D-7 browser copy."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from streamlit.testing.v1 import AppTest
from scripts.validate_document_risk import clean
from request_risk_ui import KEY
import request_risk as risk
import request_backup as backup


class BackupBoundary(unittest.TestCase):
    def setUp(self):
        self.rows = risk.demo_history()
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.payload = backup.payload(self.rows, "ko", "session-a")
        self.event = {k: self.payload[k] for k in ("scope", "csv", "session")}

    def test_bound_to_empty_session_and_scope(self):
        restored = backup.restore(self.event, [], "session-a", self.now)
        self.assertEqual(restored, self.rows)
        for event in (None, {}, 1, "csv", dict(self.event, scope="work"),
                      dict(self.event, session="elsewhere"), dict(self.event, secret="not-accepted"),
                      dict(self.event, csv=1), dict(self.event, csv="x"*4_000_001),
                      dict(self.event, csv=self.event["csv"].replace("SIM-1","SIM-2")),
                      dict(self.event, csv=self.event["csv"].replace("SIM-1","=bad"))):
            with self.assertRaises(ValueError):
                backup.restore(event, [], "session-a", self.now)
        with self.assertRaises(ValueError):
            backup.restore(self.event, restored, "session-a", self.now)
        with self.assertRaises(ValueError):
            backup.restore(self.event, [], "session-a", datetime(2024, 1, 1, tzinfo=timezone.utc))

    def test_minimal_payload_and_limits(self):
        self.assertEqual(set(self.payload), {"scope","csv","lang","session","count"})
        self.assertEqual(self.payload["scope"], "demo")
        self.assertEqual(backup.payload([], "ko", "x")["csv"], "")
        row = dict(self.rows[0], project_key="P1", request_id="R1", raw_source="private text")
        p = backup.payload([row], "en", "x")
        self.assertNotIn("private text",str(p))
        self.assertEqual(p["scope"],"work")
        self.assertEqual(backup.restore(dict(scope="work",session="x",csv=p["csv"]), [], "x", self.now)[0]["request_id"], "R1")
        self.assertNotIn("private text", str(backup.restore(dict(scope="work",session="x",csv=p["csv"]), [], "x", self.now)))

    def test_component_event_consumed_once(self):
        # Streamlit merges state after trigger values. A default would mask the event.
        with patch.object(backup.st.components.v2, "component") as factory:
            from streamlit.components.v2.bidi_component.state import ComponentResult
            factory.return_value.side_effect = lambda **kwargs: ComponentResult(
                kwargs.get("default"), {"restore": self.event})
            self.assertEqual(backup._component_event(self.payload), self.event)
        for lang in ("ko","en"):
            page = AppTest.from_string(f"from request_risk_ui import render\nrender({lang!r})", default_timeout=90)
            clean(page)
            page.toggle(key="vcc_d7_toggle").set_value(True)
            clean(page)
            ident = page.session_state[backup.SESSION]
            with patch.object(backup, "_component_event", return_value=dict(self.event, session=ident)):
                clean(page)
            self.assertEqual(page.session_state[KEY], self.rows)
            clean(page)
            self.assertFalse(page.error)
            page.checkbox(key="vcc_d7_ack").set_value(True)
            clean(page)
            page.button(key="vcc_d7_clear").click()
            clean(page)
            self.assertNotIn(KEY,page.session_state)
            if backup.SESSION in page.session_state:
                self.assertNotEqual(page.session_state[backup.SESSION], ident)


if __name__ == "__main__":
    unittest.main()
