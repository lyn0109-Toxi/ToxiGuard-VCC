"""Scientific display regressions over compact Excel performance graphics."""
from copy import deepcopy
import base64
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import validation_performance_visuals as visual

NS = {"s": "http://www.w3.org/2000/svg"}


def source(coordinate="D48", *, kind="number", raw=1):
    return {"filename": "experiment.xlsx", "source_sha256": "fixture", "sheet": "Assay", "coordinate": coordinate, "kind": kind, "raw": raw}


def point(value, index=0, **extra):
    return {"id": f"p{index}", "label": f"Replicate {index+1}", "value": value, "usable": True,
            "hold_reasons": [], "sources": [source(f"D{48+index}", raw=value)], **extra}


def group(values=(98, 100, 102), *, identity="g1", unit="%", role="calculated", **extra):
    return {"id": identity, "label": identity, "analyte": "API", "unit": unit, "section": "Accuracy",
            "points": [point(value, i) for i, value in enumerate(values)], "role": role,
            "metrics": {"n": len(values), "mean": 100.0, "sd": 2.0, "rsd": 2.0, "recovery_mean": 100.0},
            "source_values": [], **extra}


def panel(kind="accuracy", groups=None, **extra):
    return {"kind": kind, "status": "calculated", "groups": [group()] if groups is None else groups,
            "source_values": [], "holds": [], "notes": [], **extra}


def images(html):
    return [base64.b64decode(value).decode() for value in re.findall(r'src="data:image/svg\+xml;base64,([^"]+)"', html)]


def chart(html):
    found = images(html)
    if len(found) != 1:
        raise AssertionError(f"Expected one selected source chart, found {len(found)}")
    return ET.fromstring(found[0])


def cls(tree, tag, name):
    return [element for element in tree.findall(f"s:{tag}", NS) if name in element.get("class", "").split()]


class PerformanceGraphics(unittest.TestCase):
    def test_accuracy_actual_points_and_100_reference_share_scale(self):
        tree = chart(visual.performance_chart_html(panel()))
        dots = cls(tree, "circle", "vp-point")
        self.assertEqual(len(dots), 3)
        self.assertGreater(float(dots[0].get("cy")), float(dots[1].get("cy")))
        self.assertGreater(float(dots[1].get("cy")), float(dots[2].get("cy")))
        reference = cls(tree, "path", "vp-reference")[0]
        y = float(re.search(r'M75 ([\d.]+)H', reference.get("d")).group(1))
        self.assertAlmostEqual(y, float(dots[1].get("cy")), places=3)
        self.assertEqual(reference.get("data-reference"), "100")
        self.assertIn("100% 회수율 참고선", visual.performance_chart_html(panel()))

    def test_accuracy_sd_uses_percentage_points_and_rsd_percent(self):
        html = visual.performance_chart_html(panel())
        self.assertIn("2 %p", html)
        self.assertIn("100 %", html)
        self.assertIn("2 %", html)
        self.assertNotIn("98–102", html)

    def test_accuracy_reference_not_added_for_unknown_unit(self):
        tree = chart(visual.performance_chart_html(panel(groups=[group(unit="mg/mL")])))
        self.assertFalse(cls(tree, "path", "vp-reference"))

    def test_precision_replicates_mean_and_sd_band(self):
        g = group((10, 12), unit="mg/mL", metrics={"n": 2, "mean": 11, "sd": 2**.5, "rsd": 100*2**.5/11})
        html = visual.performance_chart_html(panel("precision", [g]))
        tree = chart(html)
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 2)
        self.assertEqual(len(cls(tree, "path", "vp-mean")), 1)
        self.assertGreater(float(cls(tree, "rect", "vp-sd")[0].get("height")), 0)
        self.assertIn("mg/mL", html)
        self.assertNotIn("%p", html)

    def test_percent_precision_sd_uses_percentage_points(self):
        html = visual.performance_chart_html(panel("precision"))
        self.assertIn("2 %p", html)

    def test_robustness_baseline_deltas_keep_sign_and_source_unit(self):
        g = group((), unit="%p", metrics={"n": 2, "mean": 0, "max_abs_delta": .4})
        g["points"] = [point(.4, baseline=100, modified=100.4, delta=.4), point(-.4, 1, baseline=100, modified=99.6, delta=-.4)]
        html = visual.performance_chart_html(panel("robustness", [g]))
        tree = chart(html)
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 2)
        self.assertEqual(cls(tree, "path", "vp-reference")[0].get("data-reference"), "0")
        self.assertIn("최대 절대변화", html)
        self.assertIn("0.4 %p", html)
        self.assertIn("-0.4", "".join(tree.itertext()))

    def test_robustness_no_fake_baseline_for_unpaired_observations(self):
        g = group((100, 101), unit="%")
        tree = chart(visual.performance_chart_html(panel("robustness", [g])))
        self.assertFalse(cls(tree, "path", "vp-reference"))
        self.assertFalse(cls(tree, "path", "vp-stem"))
        self.assertIn("조건별 원문 수치", "".join(tree.itertext()))

    def test_robustness_absolute_difference_is_labelled_as_absolute(self):
        g = group((), unit="%p", metrics={"n": 2, "mean": .4, "max_abs_delta": .4})
        g["points"] = [point(.4, baseline=100, modified=100.4, delta=.4), point(.4, 1, baseline=100, modified=99.6, delta=-.4)]
        html = visual.performance_chart_html(panel("robustness", [g]))
        tree = chart(html)
        self.assertEqual(len(cls(tree, "path", "vp-reference")), 1)
        self.assertIn("기준 조건 대비 절대변화", "".join(tree.itertext()))
        self.assertIn("평균 절대변화", html)
        dots = cls(tree, "circle", "vp-point")
        self.assertEqual(dots[0].get("cx"), dots[1].get("cx"))

    def test_estimated_limit_uses_distinct_marker_and_label(self):
        g = group((.05,), unit="µg/mL", role="estimated", metrics={"n": 1, "value": .05})
        html = visual.performance_chart_html(panel("lod", [g]))
        tree = chart(html)
        self.assertEqual(len(cls(tree, "path", "vp-estimate")), 1)
        self.assertFalse(cls(tree, "circle", "vp-point"))
        self.assertIn("계산 추정값", html)
        self.assertIn("µg/mL", html)

    def test_confirmed_limit_remains_source_reported(self):
        g = group((.2,), unit="µg/mL", role="confirmed", metrics={"n": 1, "value": .2})
        html = visual.performance_chart_html(panel("loq", [g]), "en")
        tree = chart(html)
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 1)
        self.assertFalse(cls(tree, "path", "vp-estimate"))
        self.assertIn("Source-reported value", html)
        self.assertNotIn("Pass", html)

    def test_explicit_compatible_reporting_marker_carries_source_and_value(self):
        g = group((.6,), unit="µg/mL", role="confirmed", metrics={"n": 1, "value": .6, "reporting_level": .5}, reporting_source=source("C107", raw=.5))
        html = visual.performance_chart_html(panel("loq", [g]))
        tree = chart(html)
        marker = cls(tree, "path", "vp-reporting")[0]
        self.assertEqual(marker.get("data-reporting-level"), "0.5")
        self.assertIn("Assay!C107", "".join(marker.itertext()))
        self.assertIn("원문 보고수준 0.5 µg/mL", html)
        self.assertLess(float(re.search(r'M([\d.]+) ', marker.get("d")).group(1)), float(cls(tree, "circle", "vp-point")[0].get("cx")))

    def test_reporting_marker_requires_explicit_unit_and_finite_threshold(self):
        for unit, reference in (("", .5), ("µg/mL", float("nan")), ("µg/mL", -.5)):
            g = group((.2,), unit=unit, role="confirmed", metrics={"n": 1, "value": .2, "reporting_level": reference})
            tree = chart(visual.performance_chart_html(panel("loq", [g])))
            self.assertFalse(cls(tree, "path", "vp-reporting"))

    def test_reference_marker_retains_source_semantic_label(self):
        for label, reference_kind in (("최저 요구 정량농도", "minimum_quantitation_concentration"), ("보고기준 (농도)", "reporting_level")):
            g = group((.6,), unit="µg/mL", role="confirmed", metrics={"n": 1, "value": .6, "reporting_level": .5, "reference_label": label, "reference_kind": reference_kind}, reporting_source=source("C107"))
            html = visual.performance_chart_html(panel("loq", [g]))
            tree = chart(html)
            marker = cls(tree, "path", "vp-reporting")[0]
            self.assertIn(label, "".join(marker.itertext()))
            self.assertIn(label+' 0.5 µg/mL', html)
            self.assertNotIn("원문 보고수준", html)

    def test_missing_robustness_mean_is_omitted_without_losing_maximum(self):
        g = group((.3,.4), unit="%p", metrics={"n": 2, "mean": None, "max_abs_delta": .4})
        html = visual.performance_chart_html(panel("robustness", [g]))
        self.assertNotIn("평균 변화", html)
        self.assertNotIn("평균 절대변화", html)
        self.assertIn("최대 절대변화", html)
        self.assertIn("0.4 %p", html)

    def test_snapshot_number_format_does_not_change_exact_source(self):
        g = group()
        g['source_values'] = [{"label":"Change","value":0.4000000000000057,"role":"source_literal","source":source(raw=0.4000000000000057)}]
        before = deepcopy(g)
        html = visual.performance_chart_html(panel(groups=[g]))
        self.assertIn("Change: 0.4", html)
        self.assertNotIn("0.4000000000000057", html)
        self.assertEqual(g, before)

    def test_formula_caches_are_separate_without_fake_observations(self):
        values = [{"label": "LOQ", "value": .3, "role": "formula_cache_unverified", "source": source("C104", kind="formula")}]
        html = visual.performance_chart_html(panel("loq", [], status="source_only", source_values=values))
        self.assertFalse(images(html))
        self.assertIn('class="cache"', html)
        self.assertIn("미검증 저장값", html)
        self.assertIn('data-animate="false"', html)

    def test_formula_cache_point_never_plotted_even_if_marked_usable(self):
        g = group(())
        g["points"] = [point(999, role="formula_cache_unverified"), point(100, 1, role="source_literal")]
        tree = chart(visual.performance_chart_html(panel(groups=[g])))
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 1)
        self.assertNotIn("999", "".join(tree.itertext()))

    def test_loq_preparation_shows_mean_recovery_and_precision_metrics(self):
        g = group((.245, .25, .255), unit="µg/mL", role="confirmed", metrics={"n": 3, "mean": .25, "sd": .005, "rsd": 2, "recovery_mean": 100})
        html = visual.performance_chart_html(panel("loq", [g]))
        self.assertIn("평균 확인농도", html)
        self.assertIn("0.25 µg/mL", html)
        self.assertIn('<small>RSD</small><b>2 %</b>', html)
        self.assertIn("평균 회수율", html)
        self.assertEqual(len(cls(chart(html), "circle", "vp-point")), 3)

    def test_empty_template_has_five_waiting_states_without_numeric_dots(self):
        panels = {key: panel(key, [], status="waiting") for key in visual.KEYS}
        html = visual.performance_overview_html(panels)
        self.assertEqual(html.count('data-status="waiting"'), 5)
        self.assertEqual(len(images(html)), 5)
        for image in images(html):
            tree = ET.fromstring(image)
            self.assertFalse(tree.findall("s:circle", NS))
        self.assertNotIn("PASS", html)

    def test_mixed_groups_require_selection_and_selected_scope_stays_separate(self):
        a = group((98, 100), identity="API-A", unit="%")
        b = group((.2,), identity="IMP-B", unit="µg/mL", role="confirmed")
        html = visual.performance_chart_html(panel("accuracy", [a, b]))
        self.assertIn('data-state="group-selection"', html)
        self.assertFalse(images(html))
        selected = visual.performance_chart_html(panel("accuracy", [a, b]), group_id="API-A")
        self.assertIn('data-group="API-A"', selected)
        self.assertNotIn("IMP-B", selected)
        self.assertNotIn("µg/mL", selected)
        self.assertEqual(len(cls(chart(selected), "circle", "vp-point")), 2)

    def test_invalid_group_never_falls_back(self):
        html = visual.performance_chart_html(panel(), group_id="wrong")
        self.assertIn('data-state="unknown-group"', html)
        self.assertFalse(images(html))

    def test_selected_group_snapshot_cannot_leak_other_group_or_panel_value(self):
        values = [{"label": "foreign-source", "value": 999, "role": "source_literal", "source": source()}]
        g = group()
        g["source_values"] = [{"label": "selected-source", "value": 0, "role": "source_literal", "source": source("E60")}]
        html = visual.performance_chart_html(panel(groups=[g], source_values=values))
        self.assertIn("selected-source: 0", html)
        self.assertNotIn("foreign-source", html)

    def test_nonfinite_boolean_held_inputs_do_not_become_points(self):
        g = group(())
        g["points"] = [point(float("nan")), point(float("inf"), 1), point(True, 2), point(100, 3, usable=False), point(101, 4)]
        tree = chart(visual.performance_chart_html(panel(groups=[g])))
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 1)
        self.assertIn("D52", "".join(tree.itertext()))

    def test_zero_equal_precision_preserves_points_without_invented_rsd(self):
        g = group((0, 0), metrics={"n": 2, "mean": 0, "sd": 0, "rsd": None})
        html = visual.performance_chart_html(panel("precision", [g]))
        tree = chart(html)
        dots = cls(tree, "circle", "vp-point")
        self.assertEqual(len(dots), 2)
        self.assertEqual(dots[0].get("cy"), dots[1].get("cy"))
        self.assertIn('<small>RSD</small><b>—</b>', html)

    def test_zero_limit_is_displayed_and_negative_limit_held(self):
        g = group((0, -.1), unit="µg/mL", role="confirmed", metrics={"n": 1, "value": 0})
        tree = chart(visual.performance_chart_html(panel("lod", [g])))
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 1)
        self.assertNotIn("-0.1", "".join(tree.itertext()))

    def test_extreme_numeric_range_has_no_nan_or_infinite_geometry(self):
        g = group((-1e308, 1e308), unit="mg/mL", metrics={"n": 2})
        html = visual.performance_chart_html(panel("precision", [g]))
        self.assertFalse(images(html))
        self.assertIn("수치 범위 확인", html)

    def test_overflowing_sd_bounds_never_make_invalid_svg(self):
        g = group((1, 2), unit="mg/mL", metrics={"n": 2, "mean": 1e308, "sd": 1e308})
        html = visual.performance_chart_html(panel("precision", [g]))
        for svg in images(html):
            ET.fromstring(svg)
            self.assertNotRegex(svg, r'(?:cx|cy|height|width)="(?:nan|inf|-inf)"')

    def test_chart_bound_is_explicit_and_keeps_source_provenance(self):
        g = group(tuple(range(250)), unit="mg/mL", metrics={"n": 250})
        html = visual.performance_chart_html(panel("precision", [g]))
        self.assertIn("180 / 250", html)
        tree = chart(html)
        self.assertEqual(len(cls(tree, "circle", "vp-point")), 180)
        self.assertIn("Assay!D48", "".join(tree.itertext()))

    def test_html_and_svg_escape_source_labels_and_group_identifiers(self):
        g = group((99,), identity='g\"<script>alert(1)</script>')
        g["label"] = '<img src=x onerror="alert(2)">'
        g["points"][0]["label"] = '<script>alert(3)</script>'
        html = visual.performance_chart_html(panel(groups=[g]))
        self.assertNotIn('<script>', html)
        self.assertNotIn('<img src=x', html)
        tree = chart(html)
        self.assertFalse(tree.findall("s:script", NS))
        self.assertIn('<script>alert(3)</script>', "".join(tree.itertext()))

    def test_motion_off_and_reduced_motion_apply_inside_svg(self):
        html = visual.performance_chart_html(panel(), animate=False)
        self.assertIn('data-animate="false"', html)
        svg = images(html)[0]
        self.assertIn('data-animate="false"', svg)
        self.assertIn('prefers-reduced-motion:reduce', svg)
        self.assertIn('animation:none!important', svg)

    def test_estimated_overview_markers_are_distinct_from_observations(self):
        g = group((.1,), role="estimated", unit="mg/mL")
        html = visual.performance_overview_html({"lod": panel("lod", [g])})
        trees = [ET.fromstring(svg) for svg in images(html)]
        self.assertEqual(sum(len(cls(tree, "path", "vp-estimate")) for tree in trees), 1)
        self.assertNotIn("Source value distribution", html)

    def test_render_does_not_mutate_review_data(self):
        data = panel()
        before = deepcopy(data)
        visual.performance_chart_html(data)
        visual.performance_overview_html({"accuracy": data})
        self.assertEqual(data, before)

    def test_overview_compatible_group_metrics_are_ranges_without_pooled_mean(self):
        a = group((89,91), identity='low', metrics={'n':2,'mean':90,'recovery_mean':90,'rsd':1})
        b = group((109,111), identity='high', metrics={'n':2,'mean':110,'recovery_mean':110,'rsd':5})
        accuracy = visual.performance_overview_html({'accuracy':panel('accuracy',[a,b])})
        precision = visual.performance_overview_html({'precision':panel('precision',[a,b])})
        self.assertIn('90–110',accuracy)
        self.assertIn('그룹 평균 회수율 범위',accuracy)
        self.assertIn('1–5',precision)
        self.assertIn('그룹 RSD 범위',precision)
        self.assertNotIn('>100<',accuracy)

    def test_overview_incompatible_scope_requests_group_choice(self):
        a = group((1,),identity='API',unit='mg/mL')
        b = group((.1,),identity='IMP',unit='µg/mL',analyte='Impurity')
        html=visual.performance_overview_html({'accuracy':panel('accuracy',[a,b])})
        self.assertIn('그룹 선택',html)
        self.assertNotIn('100<em>',html)

    def test_overview_limit_role_selection_never_combines_estimate_and_confirmed(self):
        estimated=group((.1,),identity='estimate',role='estimated',unit='µg/mL',metrics={'n':1,'value':.1})
        confirmed=group((.2,),identity='confirmed',role='confirmed',unit='µg/mL',metrics={'n':1,'value':.2})
        html=visual.performance_overview_html({'lod':panel('lod',[estimated,confirmed])})
        self.assertIn('>0.2<em>µg/mL</em>',html)
        self.assertIn('원문 확인값',html)
        self.assertNotIn('0.1–0.2',html)
        self.assertEqual(sum(len(cls(ET.fromstring(svg),'path','vp-estimate')) for svg in images(html)),1)

    def test_source_snapshots_can_be_hidden_in_every_empty_and_selected_branch(self):
        values=[{'label':'Private snapshot','value':.4000000000000057,'role':'formula_cache_unverified','source':source('C104')}]
        source_only=panel('loq',[],status='source_only',source_values=values)
        html=visual.performance_chart_html(source_only,show_snapshots=False)
        self.assertNotIn('Private snapshot',html)
        self.assertNotIn('class="cache"',html)
        self.assertIn('근거에서 확인',html)
        g=group();g['source_values']=values
        selected=visual.performance_chart_html(panel(groups=[g]),show_snapshots=False)
        self.assertNotIn('Private snapshot',selected)
        self.assertEqual(len(cls(chart(selected),'circle','vp-point')),3)
        self.assertEqual(g['source_values'],values)

    def test_not_applicable_overview_has_no_numeric_waiting_request(self):
        html=visual.performance_overview_html({key:panel(key,[],status='not_applicable') for key in visual.KEYS})
        self.assertIn('원문 적용 범위',html)
        self.assertNotIn('숫자 데이터 대기',html)
        self.assertNotIn('Numeric data pending',html)
        for svg in images(html):
            self.assertIn('원문 적용 범위상 해당 없음',svg)

    def test_png_icons_are_decorative_and_observation_chart_has_compact_height(self):
        html=visual.performance_chart_html(panel(),animate=False)
        self.assertIn('aria-hidden="true"',html)
        self.assertIn('vpng-icon--accuracy',html)
        tree=chart(html)
        self.assertEqual(tree.get('height'),'230')
        self.assertIn('data-animate="false"',html)
        self.assertIn('prefers-reduced-motion:reduce',html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
