"""Synthetic full-app snapshot/session regressions; one AppTest per process.

No real dossiers, source files, live services or approval records are used.
"""
from copy import deepcopy
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from streamlit.testing.v1 import AppTest
from sokcheong_review_ui import SESSION_KEY, STATE_PREFIX

fixture_spec = importlib.util.spec_from_file_location("synthetic_dossier_fixture", ROOT / "tests/test_sokcheong_dossier.py")
fixtures = importlib.util.module_from_spec(fixture_spec)
fixture_spec.loader.exec_module(fixtures)


class SnapshotSessionUI(unittest.TestCase):
    def setUp(self):
        self.environment = {key: os.environ.pop(key, None) for key in ("VCC_NORA_REVIEW_URL", "VCC_METHOD_REVIEW_PATH")}

    def tearDown(self):
        for key, value in self.environment.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    def run_page(self):
        self.page.run(timeout=90)
        self.assertFalse(self.page.exception, [(e.message, e.stack_trace) for e in self.page.exception])

    def start(self):
        self.page = AppTest.from_file(str(ROOT / "streamlit_app.py"), default_timeout=90)
        self.page.query_params.update({"enter": "1", "page": "sokcheong_review", "lang": "ko"})
        self.run_page()
        self.profile = deepcopy(self.page.session_state["profile_values"]) if "profile_values" in self.page.session_state else None

    def upload(self, dossier):
        uploader = next(w for w in self.page.file_uploader if w.key and w.key.startswith(STATE_PREFIX + "upload"))
        content = dossier if isinstance(dossier, bytes) else json.dumps(dossier, ensure_ascii=False).encode()
        uploader.set_value(("synthetic-review.json", content, "application/json"))
        self.run_page()

    def entry(self):
        state = self.page.session_state[SESSION_KEY]
        return state["entries"][state["active"]]

    def note(self):
        return next(w for w in self.page.text_area if w.key and w.key.startswith(STATE_PREFIX) and w.key.endswith("_note"))

    def navigate(self, page):
        self.page.selectbox(key="detail_page_widget").set_value(page)
        self.run_page()

    def assert_unverified(self):
        package = self.entry()["package"]
        self.assertEqual(package["verification"]["status"], "unverified")
        self.assertEqual(package["verification"]["mode"], "snapshot")
        self.assertFalse(package["dossier"]["approval"])
        self.assertTrue(all(source["status"] == "unverified" for source in package["verification"]["sources"]))
        current_profile = self.page.session_state["profile_values"] if "profile_values" in self.page.session_state else None
        self.assertEqual(current_profile, self.profile)

    def test_packet_variant_and_note_survive_other_page_and_reload(self):
        self.start()
        data = fixtures.fixture()
        data["verification"] = fixtures.proof(data)
        self.upload(data)
        self.page.radio(key=STATE_PREFIX + "variant").set_value("cue")
        self.run_page()
        self.note().set_value("Synthetic unconfirmed session note")
        self.run_page()
        self.navigate("reference")
        self.navigate("sokcheong_review")
        self.assertEqual(self.page.radio(key=STATE_PREFIX + "variant").value, "cue")
        self.assertEqual(self.note().value, "Synthetic unconfirmed session note")
        self.page.button(key=STATE_PREFIX + "reload").click()
        self.run_page()
        self.assertEqual(self.note().value, "Synthetic unconfirmed session note")
        self.assert_unverified()

    def test_replacement_fingerprint_separates_notes_and_restores_same_packet(self):
        self.start()
        first = fixtures.fixture()
        self.upload(first)
        self.note().set_value("First synthetic revision note")
        self.run_page()
        first_fingerprint = self.page.session_state[SESSION_KEY]["active"]
        second = deepcopy(first)
        second["revision"] = "fictional-revision-2"
        second["variants"][0]["validationRows"][0]["result"]["value"] = .997
        self.upload(second)
        self.assertNotEqual(self.page.session_state[SESSION_KEY]["active"], first_fingerprint)
        self.assertEqual(self.note().value, "")
        self.note().set_value("Second synthetic revision note")
        self.run_page()
        self.upload(first)
        self.assertEqual(self.page.session_state[SESSION_KEY]["active"], first_fingerprint)
        self.assertEqual(self.note().value, "First synthetic revision note")
        self.assertEqual(len(self.page.session_state[SESSION_KEY]["entries"]), 2)
        self.assert_unverified()

    def test_explicit_clear_removes_packet_note_and_uploaded_widget(self):
        self.start()
        self.upload(fixtures.fixture())
        self.assertTrue(self.page.button(key=STATE_PREFIX + "clear"))
        self.note().set_value("Synthetic note to clear")
        self.run_page()
        self.page.button(key=STATE_PREFIX + "clear").click()
        self.run_page()
        self.assertFalse(self.page.session_state[SESSION_KEY]["entries"])
        self.assertFalse([w for w in self.page.radio if w.key == STATE_PREFIX + "variant"])
        uploader = next(w for w in self.page.file_uploader if w.key and w.key.startswith(STATE_PREFIX + "upload"))
        self.assertIsNone(uploader.value)
        self.upload(fixtures.fixture())
        self.assertEqual(self.note().value, "")
        self.assert_unverified()

    def test_invalid_replacement_never_overwrites_cached_valid_snapshot(self):
        self.start()
        self.upload(fixtures.fixture())
        before = deepcopy(self.page.session_state[SESSION_KEY])
        self.upload(b'{"approval":true}')
        self.assertTrue(self.page.error)
        self.assertEqual(self.page.session_state[SESSION_KEY]["entries"], before["entries"])
        self.assertEqual(self.page.session_state[SESSION_KEY]["active"], before["active"])
        self.upload(fixtures.fixture())
        self.assert_unverified()

    def test_configured_private_snapshot_defaults_and_clear_are_explicit(self):
        with tempfile.TemporaryDirectory(prefix="sok-ui-private-") as folder:
            path = Path(folder) / "synthetic-review.json"
            path.write_text(json.dumps(fixtures.fixture()))
            os.environ["VCC_METHOD_REVIEW_PATH"] = str(path)
            self.start()
            self.assertEqual(self.page.radio(key=STATE_PREFIX + "source").value, "private-file")
            self.assert_unverified()
            self.page.button(key=STATE_PREFIX + "clear").click()
            self.run_page()
            self.assertFalse(self.page.session_state[SESSION_KEY]["entries"])
            self.assertEqual(self.page.radio(key=STATE_PREFIX + "source").value, "upload")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--case":
        suite = unittest.TestSuite([SnapshotSessionUI(sys.argv[2])])
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        raise SystemExit(0 if result.wasSuccessful() else 1)
    names = unittest.defaultTestLoader.getTestCaseNames(SnapshotSessionUI)
    for name in names:
        completed = subprocess.run([sys.executable, __file__, "--case", name], text=True, capture_output=True, timeout=180)
        if completed.returncode:
            print(completed.stdout + completed.stderr)
            raise SystemExit(completed.returncode)
        print("PASS " + name, flush=True)
    print(f"PASS {len(names)} isolated full-app regressions")
