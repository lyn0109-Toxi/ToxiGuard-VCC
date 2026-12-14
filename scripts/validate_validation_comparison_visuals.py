"""User-facing boundaries for source-criterion comparison graphics."""
from copy import deepcopy
import base64
from html.parser import HTMLParser
import math
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validation_comparison_visuals import comparison_html

NS = {"s": "http://www.w3.org/2000/svg"}


class _Elements(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


def check(value=100, **extra):
    return {"metric": "recovery", "label": "Recovery", "value": value,
            "operator": "between", "lower": 95, "upper": 105, "unit": "%",
            "status": "within", "sources": [{"sheet": "Source", "coordinate": "B2", "kind": "number"}], **extra}


def image_trees(html):
    result = []
    for tag, attrs in _Elements(html).elements:
        if tag == "img" and attrs.get("src", "").startswith("data:image/svg+xml;base64,"):
            result.append(ET.fromstring(base64.b64decode(attrs["src"].split(",", 1)[1])))
    return result


def row_statuses(html):
    return [attrs["data-check-status"] for tag, attrs in _Elements(html).elements if "data-check-status" in attrs]


class ComparisonGraphics(unittest.TestCase):
    def test_replicate_range_has_two_endpoints_on_one_criterion_axis(self):
        html = comparison_html({"checks": [check(97), check(99), check(102)]})
        trees = image_trees(html)
        self.assertEqual(len(trees), 1, "Replicate range must use one shared criterion axis")
        tree = trees[0]
        dots = tree.findall("s:circle", NS)
        self.assertEqual(len(dots), 2)
        ticks = {float(text.text): float(text.get("x")) for text in tree.findall("s:text", NS)}
        a, b = ticks[95.0], ticks[105.0]
        positions = sorted(float(dot.get("cx")) for dot in dots)
        self.assertAlmostEqual((positions[0]-a)/(b-a), .2, places=5)
        self.assertAlmostEqual((positions[1]-a)/(b-a), .7, places=5)
        self.assertIn("97–102 %", html)
        self.assertIn("3값", html)

    def test_identical_replicates_use_single_marker_without_losing_count(self):
        html = comparison_html({"checks": [check(100) for _ in range(120)]})
        self.assertEqual(row_statuses(html), ["within"])
        self.assertEqual(len(image_trees(html)), 1)
        self.assertEqual(len(image_trees(html)[0].findall("s:circle", NS)), 1)
        self.assertIn("120값", html)

    def test_outside_decision_is_preserved_and_visible(self):
        html = comparison_html({"checks": [check(110, status="outside")]})
        self.assertEqual(row_statuses(html), ["outside"])
        self.assertIn("기준 밖", html)
        tree = image_trees(html)[0]
        marker = float(tree.find("s:circle", NS).get("cx"))
        maximum = next(float(text.get("x")) for text in tree.findall("s:text", NS) if text.text == "105")
        self.assertGreater(marker, maximum)

    def test_within_and_outside_replicates_are_not_collapsed_into_one_success(self):
        html = comparison_html({"checks": [check(100), check(110, status="outside")]})
        self.assertCountEqual(row_statuses(html), ["within", "outside"])
        self.assertEqual(len(image_trees(html)), 2)

    def test_missing_or_invalid_criterion_evidence_cannot_show_within(self):
        cases = [check(sources=[]), check(sources=[{"sheet": "Source"}]),
                 check(lower=None, upper=None), check(operator="unsupported"), check(lower=105, upper=95)]
        for item in cases:
            with self.subTest(item=item):
                html = comparison_html({"checks": [item]})
                self.assertEqual(row_statuses(html), ["held"])
                self.assertFalse(image_trees(html))
                self.assertIn("확인 필요", html)

    def test_bool_nonfinite_and_missing_values_do_not_become_successful_zeroes(self):
        for value in [None, True, False, float("nan"), float("inf"), float("-inf"), "100"]:
            with self.subTest(value=value):
                html = comparison_html({"checks": [check(value)]})
                self.assertEqual(row_statuses(html), ["held"])
                self.assertFalse(image_trees(html))
                self.assertIn("— %", html)

    def test_invalid_bounds_are_held_without_a_plausible_acceptance_band(self):
        cases = [check(lower=True), check(upper=float("nan")), check(upper=float("inf")), check(lower=106, upper=95)]
        for item in cases:
            with self.subTest(item=item):
                html = comparison_html({"checks": [item]})
                self.assertEqual(row_statuses(html), ["held"])
                self.assertFalse(image_trees(html))

    def test_formula_snapshot_held_by_model_remains_held_despite_numeric_value(self):
        item = check(100, status="held", reason="formula_cache_unverified",
                     sources=[{"sheet": "Source", "coordinate": "B2", "kind": "formula"}])
        html = comparison_html({"checks": [item]})
        self.assertEqual(row_statuses(html), ["held"])
        self.assertIn("100 %", html)
        self.assertFalse(image_trees(html), "Held snapshots must not receive an acceptance marker")

    def test_metric_unit_and_source_labels_are_escaped_in_html_and_svg(self):
        hostile = '<img src=x onerror="alert(1)">'
        item = check(label=hostile, unit=hostile, sources=[{"sheet": hostile, "coordinate": 'B2" onmouseover="alert(2)'}])
        html = comparison_html({"checks": [item]})
        self.assertNotIn(hostile, html)
        tree = image_trees(html)[0]
        self.assertIn(hostile, tree.find("s:title", NS).text)
        self.assertFalse(tree.findall(".//s:img", NS))
        self.assertFalse(tree.findall(".//s:script", NS))
        rows = [attrs for tag, attrs in _Elements(html).elements if "data-check-status" in attrs]
        self.assertIn(hostile, rows[0]["title"])
        self.assertNotIn("onmouseover", rows[0], "Source addresses must not become HTML event attributes")

    def test_explicit_not_applicable_does_not_request_criteria(self):
        html = comparison_html({"status": "not_applicable", "checks": []})
        self.assertIn("해당 없음", html)
        self.assertNotIn("기준 연결 필요", html)
        self.assertNotIn("확인 필요", html)
        self.assertFalse(image_trees(html))

    def test_missing_checks_request_source_criteria_without_pass_state(self):
        html = comparison_html({"checks": []})
        self.assertIn("기준 연결 필요", html)
        self.assertEqual(row_statuses(html), [])
        self.assertFalse(image_trees(html))

    def test_motion_off_and_os_reduced_motion_disable_embedded_svg_animations(self):
        html = comparison_html({"checks": [check()]}, animate=False)
        tree = image_trees(html)[0]
        self.assertEqual(tree.get("data-animate"), "false")
        styles = tree.find("s:style", NS).text
        self.assertIn('svg[data-animate=false] *{animation:none!important}', styles)
        self.assertIn('@media(prefers-reduced-motion:reduce)', styles)
        self.assertNotIn("infinite", styles)

    def test_replay_changes_animation_payload_without_source_mutation(self):
        item = {"checks": [check()]}; before = deepcopy(item)
        first = image_trees(comparison_html(item, replay_token=0))[0]
        replay = image_trees(comparison_html(item, replay_token=1))[0]
        self.assertEqual(first.get("data-replay"), "0")
        self.assertEqual(replay.get("data-replay"), "1")
        self.assertEqual(first.find("s:circle", NS).attrib, replay.find("s:circle", NS).attrib)
        self.assertEqual(item, before)

    def test_extreme_ranges_do_not_emit_nan_or_infinite_svg_coordinates(self):
        cases = [check(0, lower=-1e308, upper=1e308), check(1e308, operator="lte", lower=None, upper=1.1e308),
                 check(1e-308, lower=0, upper=2e-308)]
        for item in cases:
            with self.subTest(item=item):
                html = comparison_html({"checks": [item]})
                for tree in image_trees(html):
                    for node in tree.iter():
                        for name, value in node.attrib.items():
                            if name in {"x", "y", "cx", "cy", "width", "height", "r"}:
                                self.assertTrue(math.isfinite(float(value)))
                            if name == "d":
                                self.assertNotRegex(value.casefold(), r"nan|inf")

    def test_one_sided_criteria_use_requested_bound_and_source_unit(self):
        for item, symbol in [(check(100, operator="gte", lower=95, upper=None, unit="ng/mL"), "≥ 95"),
                             (check(100, operator="lte", lower=None, upper=105, unit="ng/mL"), "≤ 105")]:
            with self.subTest(item=item):
                html = comparison_html({"checks": [item]})
                self.assertEqual(row_statuses(html), ["within"])
                self.assertIn(symbol+" ng/mL", html)
                self.assertEqual(len(image_trees(html)), 1)

    def test_missing_source_replicate_is_not_laundered_by_a_valid_first_row(self):
        html = comparison_html({"checks": [check(100), check(101, sources=[])]})
        statuses = row_statuses(html)
        self.assertIn("held", statuses, "An unsupported replicate must remain visible as held")

    def test_nonfinite_replicate_is_not_hidden_inside_a_valid_range(self):
        html = comparison_html({"checks": [check(100), check(float("nan"))]})
        statuses = row_statuses(html)
        self.assertIn("held", statuses, "An unusable replicate must not inflate a successful range count")

    def test_failed_comparison_after_many_successes_stays_visible(self):
        checks = [check(100, metric=f"measurement_{i}", label=f"Measurement {i}") for i in range(9)]
        checks.append(check(110, metric="critical", label="Critical result", status="outside"))
        html = comparison_html({"checks": checks})
        self.assertIn("outside", row_statuses(html))
        self.assertIn("Critical result", html)
        self.assertIn("추가 비교", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
