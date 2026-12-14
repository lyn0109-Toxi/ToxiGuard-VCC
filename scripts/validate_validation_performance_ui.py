"""Exercise imported validation characteristic selection and source isolation."""
from copy import deepcopy
from pathlib import Path
import json
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import validation_excel_import as excel
from validate_validation_performance import fixture


def page(review, lang="ko", motion=True):
    app = AppTest.from_string('''import streamlit as st
from validation_excel_ui import render_workbook_review
render_workbook_review(st.session_state["review"], st.session_state["language"], prefix="qa_performance")
''', default_timeout=30)
    app.session_state["review"] = review
    app.session_state["language"] = lang
    app.session_state["vcc_motion_preference"] = motion
    app.session_state["validation_ext_tables"] = {"sentinel": "preserved"}
    return app.run()


def picker(app):
    return next(item for item in app.pills if item.key.endswith("_characteristic"))


def choose(app, kind):
    picker(app).set_value(kind)
    app.run()
    if app.exception:
        raise AssertionError([item.message for item in app.exception])
    return app


def html(app):
    return "\n".join(item.proto.body for item in app.get("html"))


class ValidationPerformanceUI(unittest.TestCase):
    def setUp(self):
        self.review = excel.build_validation_review(fixture())

    def assert_clean(self, app):
        self.assertFalse(app.exception, [item.message for item in app.exception])

    def test_characteristic_only_sheet_is_retained_without_a_regression(self):
        app = page(self.review)
        self.assert_clean(app)
        self.assertTrue(self.review["sheets"])
        self.assertEqual(set(picker(app).options), {"정확성", "정밀성", "완건성", "LOD", "LOQ"})
        self.assertFalse(app.number_input)

    def test_each_characteristic_opens_its_own_graphic(self):
        app = page(self.review)
        for key in ("accuracy", "precision", "robustness", "lod", "loq"):
            choose(app, key)
            self.assertIn('data-characteristic="' + key + '"', html(app))
            self.assertEqual(picker(app).value, key)
            self.assertEqual(app.session_state["validation_ext_tables"], {"sentinel": "preserved"})

    def test_groups_remain_separately_selectable(self):
        app = page(self.review)
        choose(app, "precision")
        panel = self.review["sheets"][0]["panels"]["precision"]
        groups = panel["groups"]
        self.assertGreaterEqual(len(groups), 2)
        control = next(item for item in app.selectbox if "_group_" in item.key)
        for group in groups:
            control.set_value(group["id"])
            app.run()
            self.assert_clean(app)
            self.assertIn('data-group="' + group["id"] + '"', html(app))
            control = next(item for item in app.selectbox if "_group_" in item.key)

    def test_source_evidence_is_collapsed_and_source_coordinates_are_retained(self):
        app = choose(page(self.review), "accuracy")
        self.assertTrue(app.expander)
        self.assertTrue(all(not item.proto.expanded for item in app.expander))
        self.assertTrue(app.dataframe)
        frame = app.dataframe[0].value
        self.assertTrue({"Sheet", "Cell", "Type", "Role", "Source SHA256"}.issubset(frame.columns))
        self.assertTrue(all(frame["Cell"].astype(str).str.match(r"^[A-Z]+[1-9]\d*$")))

    def test_rendering_does_not_apply_result_tables_or_mutate_the_review(self):
        original = deepcopy(self.review)
        app = page(self.review)
        for key in ("accuracy", "precision", "robustness", "lod", "loq"):
            choose(app, key)
        self.assertEqual(app.session_state["review"], original)
        self.assertEqual(app.session_state["validation_ext_tables"], {"sentinel": "preserved"})
        self.assertTrue(all(item.key.endswith("_replay") for item in app.button))

    def test_english_selection_and_evidence_render_without_korean_control_labels(self):
        app = page(self.review, "en")
        self.assert_clean(app)
        self.assertEqual(picker(app).label, "Validation characteristic")
        self.assertIn("Accuracy", picker(app).options)
        choose(app, "robustness")
        self.assertIn('data-characteristic="robustness"', html(app))
        self.assertTrue(any(item.label == "Source cells and calculation evidence" for item in app.expander))

    def test_motion_preference_disables_the_selected_graphic(self):
        app = choose(page(self.review, motion=False), "accuracy")
        self.assert_clean(app)
        detail = next(item.proto.body for item in app.get("html") if 'data-characteristic="accuracy"' in item.proto.body and 'data-group="' in item.proto.body)
        self.assertIn('data-animate="false"', detail)

    def test_a_different_worksheet_cannot_keep_a_previous_group(self):
        review = deepcopy(self.review)
        second = deepcopy(review["sheets"][0])
        second["name"] = "Other analyte"
        for panel in second["panels"].values():
            for group in panel.get("groups", []):
                group["id"] = "other_" + group["id"]
                group["label"] = "Other " + group["label"]
        review["sheets"].append(second)
        app = choose(page(review), "precision")
        app.selectbox(key="qa_performance_sheet").set_value("Other analyte").run()
        choose(app, "precision")
        selected = next(item for item in app.selectbox if "_group_" in item.key)
        self.assertTrue(selected.value.startswith("other_"))
        self.assertIn('data-group="' + selected.value + '"', html(app))

    def test_waiting_panel_remains_selectable_without_numeric_controls(self):
        review = deepcopy(self.review)
        review["sheets"][0]["panels"]["robustness"] = {"kind": "robustness", "status": "waiting", "groups": [], "source_values": [], "holds": [], "notes": []}
        app = choose(page(review), "robustness")
        self.assert_clean(app)
        self.assertIn('data-characteristic="robustness"', html(app))
        self.assertFalse(app.number_input)
        self.assertFalse(app.dataframe)

    def test_download_preserves_all_five_characteristics_as_json(self):
        app = page(self.review)
        self.assert_clean(app)
        self.assertEqual(len(app.get("download_button")), 1)
        payload = json.loads(json.dumps(app.session_state["review"], allow_nan=False))
        self.assertEqual(set(payload["sheets"][0]["panels"]), {"accuracy", "precision", "robustness", "lod", "loq"})

    def test_confirmed_loq_issue_remains_visible_when_an_estimate_is_selected(self):
        review = deepcopy(self.review)
        groups = review["sheets"][0]["panels"]["loq"]["groups"]
        confirmed = next(group for group in groups if group["role"] == "confirmed")
        confirmed["signals"] = [{"code": "confirmed_loq_above_reporting", "value": .7, "reference": .4,
            "unit": "ug/mL", "reference_label": "Reporting concentration", "sources": confirmed["points"][0]["sources"]}]
        app = choose(page(review), "loq")
        self.assertTrue(app.warning)
        self.assertIn("0.7", app.warning[0].value)
        self.assertIn("Reporting concentration", app.warning[0].value)
        frame = app.dataframe[0].value
        self.assertIn("source_comparison", set(frame["Role"]))
        choose(app, "accuracy")
        self.assertFalse(app.warning)

    def test_quantitation_requirement_keeps_its_source_label(self):
        review = deepcopy(self.review)
        group = review["sheets"][0]["panels"]["loq"]["groups"][0]
        group["metrics"]["reference_label"] = "최저 요구 정량농도"
        group["signals"] = [{"code": "confirmed_loq_above_quantitation_requirement", "value": 3, "reference": 2,
            "unit": "ug/mL", "sources": []}]
        app = choose(page(review), "loq")
        self.assertTrue(app.warning)
        self.assertIn("최저 요구 정량농도", app.warning[0].value)
        self.assertNotIn("보고수준", app.warning[0].value)

    def test_same_named_groups_with_different_units_have_distinct_options(self):
        review = deepcopy(self.review)
        groups = review["sheets"][0]["panels"]["precision"]["groups"]
        for index, group in enumerate(groups):
            group["label"] = "Same experiment label"
            group["unit"] = "mg/mL" if index == 0 else "ug/mL"
        app = choose(page(review), "precision")
        control = next(item for item in app.selectbox if "_group_" in item.key)
        self.assertEqual(len(set(control.options)), len(groups))
        control.set_value(groups[-1]["id"]).run()
        self.assert_clean(app)
        self.assertIn('data-group="' + groups[-1]["id"] + '"', html(app))

    def test_replay_changes_animation_token_and_preserves_selected_data(self):
        original = deepcopy(self.review)
        app = choose(page(self.review), "precision")
        control = next(item for item in app.selectbox if "_group_" in item.key)
        group = self.review["sheets"][0]["panels"]["precision"]["groups"][-1]
        control.set_value(group["id"]).run()
        self.assertIn('data-replay="0"', html(app))
        next(item for item in app.button if item.key.endswith("_replay")).click().run()
        self.assert_clean(app)
        self.assertEqual(picker(app).value, "precision")
        self.assertEqual(next(item for item in app.selectbox if "_group_" in item.key).value, group["id"])
        self.assertIn('data-replay="1"', html(app))
        self.assertEqual(app.session_state["review"], original)
        self.assertEqual(app.session_state["validation_ext_tables"], {"sentinel": "preserved"})

    def test_motion_off_disables_replay_and_journey(self):
        app = choose(page(self.review, motion=False), "robustness")
        self.assertTrue(next(item for item in app.button if item.key.endswith("_replay")).disabled)
        journey = next(item.proto.body for item in app.get("html") if 'class="vj"' in item.proto.body)
        self.assertIn('data-animate="false"', journey)

    def test_scoped_criteria_panel_keeps_an_outside_comparison_visible(self):
        review = deepcopy(self.review)
        group = review["sheets"][0]["panels"]["precision"]["groups"][0]
        group["checks"] = [{"metric":"rsd", "value":10., "operator":"lte", "upper":2., "unit":"%", "label":"Public RSD", "status":"outside", "sources":group["points"][0]["sources"]}]
        app = choose(page(review), "precision")
        self.assertIn('data-check-status="outside"', html(app))
        self.assertIn("Public RSD", html(app))
        self.assertTrue(any("criterion_comparison" in set(frame.value.get("Role",[])) for frame in app.dataframe))

    def test_workbook_coverage_retains_unrecognized_sheets(self):
        from validation_excel_ui import workbook_coverage_rows
        review = deepcopy(self.review)
        review["source_sheets"] = [{"name":review["sheets"][0]["name"], "recognized":True}, {"name":"Unconnected public worksheet", "recognized":False}]
        rows = workbook_coverage_rows(review, "en")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[-1]["Worksheet"], "Unconnected public worksheet")
        self.assertTrue(all(value == "—" for key,value in rows[-1].items() if key != "Worksheet"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
