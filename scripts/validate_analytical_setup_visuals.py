"""Synthetic HTML/SVG/Streamlit contract checks for compendial setup visuals."""
from __future__ import annotations

from base64 import b64decode
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unittest
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import analytical_setup_visuals as visuals


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags, self.text = [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))

    def handle_data(self, text):
        self.text.append(text)


def markup(value):
    parsed = Markup();parsed.feed(value);return parsed


class AnalyticalSetupVisualChecks(unittest.TestCase):
    def setUp(self):
        self.cards = [
            {"id": "fixture-a", "title": "Synthetic identity", "criterion": "Source wording A", "source": "Fixture source", "location": "Fixture section"},
            {"id": "fixture-b", "title": "Synthetic assay", "criterion": "Source wording B", "source": "Fixture source", "location": "Fixture table"},
        ]

    def assert_safe(self, output):
        parsed = markup(output)
        self.assertFalse(any(tag in {"script", "iframe", "object", "svg"} for tag, attrs in parsed.tags))
        self.assertFalse(any(any(key.lower().startswith("on") for key in attrs) for tag, attrs in parsed.tags))
        self.assertFalse(any(tag == "a" and attrs.get("href", "").startswith("javascript:") for tag, attrs in parsed.tags))
        for tag, attrs in parsed.tags:
            if tag == "img":
                self.assertTrue(attrs["src"].startswith("data:image/svg+xml;base64,"))
                root = ET.fromstring(b64decode(attrs["src"].split(",", 1)[1]))
                self.assertEqual(root.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertFalse(any(node.tag.rsplit("}", 1)[-1] in {"script", "image", "animate", "animateMotion", "foreignObject"} for node in root.iter()))
        return parsed

    def test_hero_has_four_evidence_steps_without_generated_outcomes(self):
        output = visuals.setup_hero("Synthetic material", "Fixture compendium", "Fixture API scope", 0)
        parsed = self.assert_safe(output)
        text = " ".join(parsed.text)
        for label in ("약전 원문", "선정 시험", "조제 조건", "검토 기록", "Fixture API scope", "Fixture compendium"):
            self.assertIn(label, text)
        self.assertIn("선정 시험 0", text)
        self.assertEqual(sum(tag == "img" for tag, attrs in parsed.tags), 4)
        self.assertEqual(sum(attrs.get("class") == "asv-connect" for tag, attrs in parsed.tags), 3)
        self.assertNotIn("Pass", text)
        self.assertNotIn("승인 완료", text)

    def test_all_display_inputs_are_escaped(self):
        bad = '<script>bad()</script><img src=x onerror="bad()"> & "quoted"'
        outputs = [
            visuals.setup_hero(bad, bad, bad, bad),
            visuals.method_snapshot(bad, bad, bad, bad, bad),
            visuals.compendial_map([{"id": bad, "title": bad, "criterion": bad, "source": bad, "location": bad}], active=bad),
        ]
        for output in outputs:
            with self.subTest(output=output[:70]):
                self.assert_safe(output)
                self.assertIn("&lt;script&gt;", output)
                self.assertIn("&quot;quoted&quot;", output)

    def test_snapshot_preserves_source_values_and_missing_are_not_zero(self):
        text = " ".join(self.assert_safe(visuals.method_snapshot("Fixture test", 0, ["Original line", "Next line"], "Source", "Cell B3")).text)
        self.assertIn("0", text)
        self.assertIn("Original line\nNext line", text)
        self.assertIn("Source · Cell B3", text)
        missing = " ".join(markup(visuals.method_snapshot("Fixture test")).text)
        self.assertIn("기준 확인 전", missing)
        self.assertIn("절차 확인 전", missing)
        self.assertIn("원문 위치 확인 전", missing)

    def test_card_selection_is_explicit_and_never_mutates_inputs(self):
        original = deepcopy(self.cards)
        for active, selected in (("fixture-b", 1), (0, 0), ("unknown", None), (999, None), (None, None)):
            with self.subTest(active=active):
                parsed = self.assert_safe(visuals.compendial_map(self.cards, active=active))
                rows = [attrs for tag, attrs in parsed.tags if attrs.get("class") == "asv-card"]
                self.assertEqual([i for i, attrs in enumerate(rows) if attrs.get("aria-current") == "true"], [] if selected is None else [selected])
                self.assertFalse(any(tag in {"button", "input"} for tag, attrs in parsed.tags))
        self.assertEqual(self.cards, original)

    def test_english_empty_and_static_variants(self):
        hero = visuals.setup_hero("Fixture", lang="en", animate=False)
        self.assertIn("asv-static", hero)
        self.assertIn("Source not selected", hero)
        self.assertIn("Selected tests", hero)
        self.assertIn("Scope to confirm", hero)
        self.assertNotIn("asv-count", hero)
        self.assertIn("asv-static", visuals.compendial_map(self.cards, lang="en", animate=False))
        self.assertIn("Connect a source", visuals.compendial_map([], lang="en"))

    def test_parameter_tiles_preserve_values_blank_zero_and_source_roles(self):
        metrics = [{"label": "Fixture mass", "value": "8 mg", "detail": "Original reference setting"},
                   {"label": "Fixture solvent", "value": "2 mL + 40 mL"},
                   {"label": "Fixture zero", "value": 0}, {"label": "Fixture blank", "value": ""},
                   {"label": "Fixture dash", "value": "-"}, {"label": "Fixture missing", "value": None}]
        original = deepcopy(metrics)
        output = visuals.parameter_tiles(metrics)
        parsed = self.assert_safe(output)
        self.assertEqual(sum(attrs.get("class") == "asv-parameter" for tag, attrs in parsed.tags), 6)
        self.assertIn('data-value-kind="reported">0</strong>', output)
        self.assertIn('data-value-kind="blank" aria-label="공란"></strong>', output)
        self.assertIn('data-value-kind="reported">-</strong>', output)
        self.assertIn('data-value-kind="not_reported"', output)
        self.assertIn("약전 원문 기준", output)
        self.assertIn("실제 조제·검증 기록과 구분", output)
        self.assertEqual(metrics, original)

    def test_parameter_tiles_escape_custom_title_and_wrap_without_truncation(self):
        bad = '<script>bad()</script><img src=x onerror="bad()"> & "quoted"'
        output = visuals.parameter_tiles([{"label": bad, "value": bad, "detail": bad}], title=bad, animate=False)
        self.assert_safe(output)
        self.assertIn("&lt;script&gt;", output)
        self.assertIn("asv-static", output)
        long = "fixture-value-with-unit-" * 100
        self.assertIn(long, visuals.parameter_tiles([{"label": "Fixture", "value": long}]))
        self.assertIn("No compendial settings supplied", visuals.parameter_tiles([], lang="en"))
        self.assertIn("Compendial source settings", visuals.parameter_tiles([{"label": "Fixture", "value": 0}], lang="en"))

    def test_finite_motion_and_reduced_motion_disable_all_components(self):
        css = visuals.theme_css()
        self.assertNotIn("infinite", css)
        self.assertNotIn("repeatCount", css)
        self.assertIn("prefers-reduced-motion:reduce", css)
        self.assertIn(".asv .asv-connect::after {display:none!important;}", css)
        for declaration in re.findall(r"animation:([^;]+);", css):
            self.assertTrue(declaration == "none!important" or re.search(r"\s1\s", declaration), declaration)
        self.assertIn("animation:none!important", css)
        self.assertIn("transition:none!important", css)

    def test_responsive_styles_bound_card_width_and_keep_long_source_text(self):
        css = visuals.theme_css()
        self.assertIn("minmax(0,", css)
        self.assertIn("width:max(0px,calc(100% - 32px))", css)
        self.assertIn("@media(max-width:480px)", css)
        self.assertIn("repeat(2,minmax(0,1fr))", css)
        self.assertIn("overflow-wrap:anywhere", css)
        value = "fixture-long-source-" * 200
        self.assertIn(value, visuals.method_snapshot(value, value, value, value, value))
        self.assertIn(value, visuals.compendial_map([{"title": value, "criterion": value, "source": value}]))

    def test_fragments_render_in_real_streamlit_html(self):
        from streamlit.testing.v1 import AppTest
        source = f'''import sys
import streamlit as st
sys.path.insert(0,{str(ROOT)!r})
import analytical_setup_visuals as v
st.html(v.theme_css())
st.html(v.setup_hero("Synthetic material","Synthetic source","Synthetic scope",2))
st.html(v.compendial_map({self.cards!r},active="fixture-b"))
st.html(v.method_snapshot("Synthetic assay","Original source criterion","Original preparation wording","Synthetic source","Fixture location"))
st.html(v.parameter_tiles([{{"label":"Fixture setting","value":"8 mg","detail":"Source setting only"}}]))
'''
        page = AppTest.from_string(source).run(timeout=20)
        self.assertFalse(page.exception, [(error.message, error.stack_trace) for error in page.exception])
        self.assertEqual(len(page.get("html")), 5)
        bodies = "\n".join(item.proto.body for item in page.get("html"))
        self.assertIn("Synthetic material", bodies)
        self.assertIn("Original preparation wording", bodies)


if __name__ == "__main__":
    unittest.main(verbosity=2)
