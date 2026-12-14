"""Source-scope and acceptance boundaries for the Excel evidence journey."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation_journey import journey_html, journey_summary


def source(coordinate, *, kind="number"):
    return {"coordinate": coordinate, "sheet": "Assay", "source_sha256": "synthetic", "kind": kind}


def check(status="within", **extra):
    return {"metric": "mean", "value": 100, "lower": 95, "upper": 105,
            "operator": "between", "status": status, "sources": [source("B2")], **extra}


def group(identity="A", *, held=False, checks=None):
    return {"id": identity, "label": identity, "status": "calculated", "unit": "%",
            "points": [{"id": identity+"1", "usable": True, "sources": [source("D10")]},
                       {"id": identity+"2", "usable": not held, "sources": [source("D11", kind="formula" if held else "number")]}],
            "metrics": {"n": 2, "mean": 100, "sd": 1, "rsd": 1, "recovery_mean": 100},
            "criteria": [{"metric": "mean", "lower": 95, "upper": 105, "operator": "between", "sources": [source("B2")]}],
            "checks": [check()] if checks is None else checks, "source_values": []}


def review():
    series = {"id": "s1", "name": "Calibration A", "points": [
        {"usable": True, "x_source": source("A10"), "y_source": source("B10")},
        {"usable": True, "x_source": source("A11"), "y_source": source("B11")},
        {"usable": True, "x_source": source("A12"), "y_source": source("B12")}],
        "regression": {"slope": 2, "intercept": 1, "r2": .999}, "source_metrics": [], "checks": [], "criteria": []}
    return {"source": {"filename": "synthetic.xlsx"}, "sheets": [{"name": "Assay", "series": [series], "panels": {
        "accuracy": {"kind": "accuracy", "status": "calculated", "groups": [group("A"), group("B", held=True, checks=[check("outside")])]},
        "lod": {"kind": "lod", "status": "not_applicable", "groups": []},
        "loq": {"kind": "loq", "status": "waiting", "groups": []}}},
        {"name": "Impurity", "series": [], "panels": {"precision": {"kind": "precision", "groups": [group("C")]}}}],
        "detection_holds": [{"source": {"sheet": "Impurity"}}]}


class JourneyReview(unittest.TestCase):
    def test_selected_group_does_not_pool_other_analytes_or_characteristics(self):
        data = journey_summary(review(), sheet_name="Assay", characteristic="accuracy", group_id="A")
        self.assertEqual((data["input_points"], data["usable_points"], data["performance_groups"]), (2, 2, 1))
        self.assertEqual((data["checks_within"], data["checks_outside"], data["held_points"]), (1, 0, 0))
        self.assertEqual(data["scope_labels"], ["A"])
        self.assertEqual(data["detection_holds"], 0)

    def test_scope_specific_held_inputs_and_failed_criteria_remain_visible(self):
        data = journey_summary(review(), sheet_name="Assay", characteristic="accuracy", group_id="B")
        self.assertEqual((data["held_points"], data["checks_outside"], data["formula_snapshots"]), (1, 1, 1))
        html = journey_html(review(), sheet_name="Assay", characteristic="accuracy", group_id="B")
        self.assertIn("1 기준 밖", html)
        self.assertIn("입력 보류 1", html)
        self.assertIn("수식 저장값 미검증 1", html)

    def test_high_r2_and_available_calculations_do_not_create_acceptance(self):
        data = journey_summary(review(), sheet_name="Assay", characteristic="linearity", series_id="s1")
        self.assertEqual((data["calculated_outputs"], data["calculated_series"]), (3, 1))
        self.assertEqual((data["checks_within"], data["criteria"], data["unchecked_scopes"]), (0, 0, 1))
        html = journey_html(review(), sheet_name="Assay", characteristic="linearity", series_id="s1")
        self.assertIn("기준 확인", html)
        self.assertIn("승인 전", html)

    def test_missing_criterion_evidence_or_bound_cannot_display_within(self):
        item = review()
        for unsupported in [check(sources=[]), check(lower=None, upper=None)]:
            item["sheets"][0]["panels"]["accuracy"]["groups"][0]["checks"] = [unsupported]
            data = journey_summary(item, sheet_name="Assay", characteristic="accuracy", group_id="A")
            self.assertEqual(data["checks_within"], 0)
            self.assertEqual(data["checks_held"], 1)

    def test_snapshot_disagreement_is_a_review_item_even_with_good_regression(self):
        item = review()
        item["sheets"][0]["series"][0]["source_metrics"] = [
            {"source": source("G10", kind="formula"), "role": "formula_cache_unverified", "independent_calculation_matches_snapshot": False},
            {"source": source("H10", kind="formula"), "role": "formula_cache_unverified", "independent_calculation_matches_snapshot": True}]
        data = journey_summary(item, sheet_name="Assay", characteristic="linearity")
        self.assertEqual((data["formula_snapshots"], data["snapshot_mismatches"], data["snapshot_matches"]), (2, 1, 1))
        html = journey_html(item, sheet_name="Assay", characteristic="linearity")
        self.assertIn("저장값과 재계산 불일치 1", html)
        self.assertIn("재계산과 저장값 일치 1", html)

    def test_source_evidence_counts_unique_cells_instead_of_repeated_references(self):
        item = review()
        first = item["sheets"][0]["panels"]["accuracy"]["groups"][0]
        first["source_values"] = [{"source": source("D10")}, {"source": source("D10")}]
        data = journey_summary(item, sheet_name="Assay", characteristic="accuracy", group_id="A")
        self.assertEqual(data["source_cells"], 3)
        self.assertEqual(data["criteria"], 1)

    def test_not_applicable_is_not_a_missing_criterion(self):
        data = journey_summary(review(), sheet_name="Assay", characteristic="lod")
        self.assertEqual(data["unchecked_scopes"], 0)
        self.assertEqual(data["input_points"], 0)
        self.assertEqual(data["not_applicable_scopes"], 1)
        self.assertIn("해당 없음", journey_html(review(), sheet_name="Assay", characteristic="lod"))
        self.assertFalse(data["awaiting_data"])

    def test_waiting_characteristic_exposes_missing_basis_without_zero_pass(self):
        data = journey_summary(review(), sheet_name="Assay", characteristic="loq")
        self.assertEqual(data["unchecked_scopes"], 1)
        self.assertEqual(data["checks_within"], 0)

    def test_invalid_scope_fails_closed(self):
        for scope in [{"sheet_name": "Missing"}, {"characteristic": "unknown"},
                      {"characteristic": "accuracy", "group_id": "missing"},
                      {"characteristic": "linearity", "series_id": "missing"},
                      {"characteristic": "accuracy", "series_id": "s1"}, {"group_id": "A"}]:
            with self.subTest(scope=scope), self.assertRaises(ValueError):
                journey_summary(review(), **scope)

    def test_motion_toggle_and_os_reduced_motion_disable_animation(self):
        html = journey_html(review(), animate=False)
        self.assertIn('data-animate="false"', html)
        self.assertIn('.vj[data-animate=false] *{animation:none!important;transition:none!important}', html)
        self.assertIn('@media(prefers-reduced-motion:reduce)', html)
        self.assertNotIn('infinite', html)

    def test_replay_changes_presentation_without_mutating_source_or_scope(self):
        item = review(); original = deepcopy(item)
        first = journey_html(item, characteristic="accuracy", sheet_name="Assay", group_id="A", replay_token=0)
        replay = journey_html(item, characteristic="accuracy", sheet_name="Assay", group_id="A", replay_token=1)
        self.assertNotEqual(first, replay)
        self.assertEqual(first.replace('data-replay="0"', 'data-replay="1"'), replay)
        self.assertEqual(item, original)
        for invalid in [-1, "1", True]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                journey_html(item, replay_token=invalid)

    def test_source_labels_are_escaped_in_text_and_attributes(self):
        item = review()
        label = '<img src=x onerror="alert(1)">'
        item["sheets"][0]["panels"]["accuracy"]["groups"][0].update(id=label, label=label)
        html = journey_html(item, sheet_name="Assay", characteristic="accuracy", group_id=label)
        self.assertNotIn(label, html)
        self.assertIn('&lt;img src=x onerror=&quot;alert(1)&quot;&gt;', html)

    def test_full_workbook_summary_counts_connected_scopes_without_cross_scope_holds(self):
        data = journey_summary(review())
        self.assertEqual((data["sheet_count"], data["series_count"], data["performance_groups"]), (2, 1, 3))
        self.assertEqual((data["input_points"], data["held_points"], data["detection_holds"]), (9, 1, 1))

    def test_resource_limit_is_not_a_clean_empty_result(self):
        data = journey_summary({"sheets": [], "coverage_status": "resource_limit_exceeded"})
        self.assertTrue(data["resource_held"])
        self.assertEqual(data["issues"], [{"kind": "resource", "count": 1}])
        self.assertIn("분석 한도 초과 1", journey_html({"sheets": [], "coverage_status": "resource_limit_exceeded"}))

    def test_no_connected_data_cannot_look_like_no_review_items(self):
        item = {"sheets": []}
        self.assertTrue(journey_summary(item)["awaiting_data"])
        self.assertIn("연결 자료 대기 1", journey_html(item))
        self.assertNotIn("표시 이슈 없음", journey_html(item))

    def test_insufficient_calibration_stays_a_held_calculation(self):
        item = review()
        item["sheets"][0]["series"][0]["regression"] = {"status": "constant_x", "slope": None, "intercept": None, "r2": None}
        data = journey_summary(item, sheet_name="Assay", characteristic="linearity")
        self.assertEqual(data["calculation_holds"], 1)
        self.assertEqual(data["calculated_series"], 0)
        self.assertIn("계산 보류 1", journey_html(item, sheet_name="Assay", characteristic="linearity"))

    def test_only_model_confirmed_unused_template_slots_are_excluded_from_inputs(self):
        item = review()
        g = item["sheets"][0]["panels"]["accuracy"]["groups"][0]
        g["points"].extend([
            {"id": "empty", "usable": False, "planned_unused": True, "sources": [source("D12", kind="blank")]},
            {"id": "partial", "usable": False, "hold_reasons": ["missing_added_amount"], "sources": [source("D13")]},
            {"id": "unconfirmed", "usable": False, "planned_unused": "yes", "sources": [source("D14", kind="blank")]}])
        before = deepcopy(item)
        data = journey_summary(item, sheet_name="Assay", characteristic="accuracy", group_id="A")
        self.assertEqual((data["input_slots"], data["unused_slots"], data["input_points"]), (5, 1, 4))
        self.assertEqual((data["usable_points"], data["held_points"]), (2, 2))
        html = journey_html(item, sheet_name="Assay", characteristic="accuracy", group_id="A")
        self.assertIn("미사용 폼 슬롯 1", html)
        self.assertIn("입력 보류 2", html)
        self.assertEqual(item, before)

    def test_optional_empty_form_alone_is_awaiting_input_not_calculation_error(self):
        item = review()
        g = item["sheets"][0]["panels"]["accuracy"]["groups"][0]
        g.update(status="waiting", metrics={"n": 0}, criteria=[], checks=[],
                 points=[{"usable": False, "planned_unused": True, "sources": [source("D12", kind="blank")]}])
        data = journey_summary(item, sheet_name="Assay", characteristic="accuracy", group_id="A")
        self.assertEqual((data["input_slots"], data["input_points"], data["held_points"], data["calculation_holds"]), (1, 0, 0, 0))
        self.assertTrue(data["awaiting_data"])
        self.assertIn("미사용 폼 슬롯 1", journey_html(item, sheet_name="Assay", characteristic="accuracy", group_id="A"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
