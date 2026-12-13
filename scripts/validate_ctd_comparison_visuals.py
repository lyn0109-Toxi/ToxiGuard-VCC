"""Synthetic source-link graphics checks; no clinical or conformance inference."""
from copy import deepcopy
from base64 import b64decode
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_comparison_board import build_comparison_board
from ctd_comparison_visuals import entity_comparison_html, evidence_flow_html
from ctd_test_catalog import build_test_catalog


def source(result="99", criterion="95–105", entity="substance", **extra):
    return {"id": "synthetic-r1", "test": "Assay", "criterion": criterion, "result": result,
            "entity": entity, "unit": "%", "basis": "dry basis", "document_id": "synthetic-doc",
            "document_name": "synthetic.pdf", "location": "Page 3 / table 1 / row 2",
            "source_ref": {"format": "pdf", "page": 3, "table": 1, "row": 2}, **extra}


def fixture(*records):
    entries = build_test_catalog(list(records) or [source()])
    board = build_comparison_board(entries)
    return board, board["rows"][0]["cells"][entries[0]["entity"]], entries[0]


class Elements(HTMLParser):
    def __init__(self, html):
        super().__init__(); self.nodes = []; self.assets = []; self.feed(html)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.nodes.append((tag, attrs))
        if tag == 'img' and attrs.get('src', '').startswith('data:image/svg+xml;base64,'):
            svg = b64decode(attrs['src'].split(',', 1)[1]).decode('utf-8')
            root = ET.fromstring(svg)
            if root.tag != '{http://www.w3.org/2000/svg}svg':
                raise AssertionError('SVG namespace missing')
            self.assets.append(svg)
            for element in root.iter():
                self.nodes.append((element.tag.rsplit('}', 1)[-1], dict(element.attrib)))
    def with_class(self, name):
        return [(tag, attrs) for tag, attrs in self.nodes if name in attrs.get("class", "").split()]


class CompactComparisonVisuals(unittest.TestCase):
    def test_pair_shows_short_literal_and_explicit_unit_basis(self):
        board, _, _ = fixture(source())
        html = entity_comparison_html(board["rows"][0])
        self.assertIn("95–105", html)
        self.assertIn("% · dry basis", html)
        self.assertIn("원료 · API", html)
        self.assertIn("완제 · DP", html)
        self.assertIn('data-empty="true"', html)

    def test_multiple_source_versions_are_records_not_distinct_rule_claim(self):
        board, _, _ = fixture(source(), source(id="synthetic-r2", document_id="other-doc"))
        html = entity_comparison_html(board["rows"][0])
        self.assertIn("기준 2건", html)
        self.assertNotIn("기준 2종", html)
        self.assertNotIn("95–105", html)

    def test_numeric_preview_requires_visible_explicit_unit_and_basis(self):
        contexts = ({"unit": "", "basis": ""}, {"unit": "%", "basis": ""},
                    {"unit": "", "basis": "dry basis"},
                    {"unit": "%", "basis": "Explicit but exceptionally long reporting basis that cannot fit in the compact comparison"},
                    {"unit": "%", "basis": "dry\nbasis"})
        for context in contexts:
            with self.subTest(context=context):
                board, _, entry = fixture(source(**context))
                html = entity_comparison_html(board["rows"][0])
                self.assertNotIn("95–105", html)
                self.assertIn("기준 보기", html)
                self.assertIn("단위·환산기준 확인", html)
                self.assertEqual(entry["criterion"], "95–105")

    def test_nonnumeric_criterion_can_be_previewed_without_numeric_basis(self):
        board, _, _ = fixture(source(criterion="Conforms to reference spectrum", unit="", basis=""))
        html = entity_comparison_html(board["rows"][0])
        self.assertIn("Conforms to reference spectrum", html)
        self.assertNotIn("단위·환산기준 확인", html)

    def test_long_criterion_is_not_repeated_or_truncated_in_compact_summary(self):
        long = "Meet each explicitly stated fictional product-specific limit and confirm the sampling plan, unit, reporting basis and method version."
        board, _, entry = fixture(source(criterion=long))
        html = entity_comparison_html(board["rows"][0])
        self.assertIn("기준 1건", html)
        self.assertNotIn(long[:30], html)
        self.assertNotIn("…", html)
        self.assertEqual(entry["criterion"], long)

    def test_complete_source_links_have_three_edges_and_finite_packets(self):
        _, cell, entry = fixture(source())
        parsed = Elements(evidence_flow_html(cell, entry))
        self.assertEqual([a["data-connected"] for _, a in parsed.with_class("vcc-flow-route")], ["true"] * 3)
        self.assertEqual(len(parsed.with_class("vcc-flow-packet")), 3)
        html = evidence_flow_html(cell, entry)
        self.assertNotIn("infinite", html)
        self.assertIn('data-link-kind="source-navigation"', html)

    def test_svg_is_embedded_as_self_contained_images_surviving_html_sanitising(self):
        _, cell, entry = fixture(source())
        html = evidence_flow_html(cell, entry)
        parsed = Elements(html)
        self.assertNotIn('<svg', html)
        self.assertEqual(len(parsed.assets), 5)
        flow = next(svg for svg in parsed.assets if 'vcc-flow-route' in svg)
        root = ET.fromstring(flow)
        self.assertEqual(root.attrib['viewBox'], '0 0 800 130')
        self.assertEqual(root.attrib['data-animate'], 'true')
        self.assertIn('prefers-reduced-motion:reduce', flow)
        self.assertIn('animation:vcc-flow-draw', flow)
        self.assertIn('animation:vcc-flow-travel', flow)
        self.assertNotIn('<script', flow)
        self.assertNotIn('http', flow.replace('http://www.w3.org/2000/svg', ''))

    def test_empty_result_is_disconnected_and_criterion_can_bypass_to_source(self):
        _, cell, entry = fixture(source(result=""))
        parsed = Elements(evidence_flow_html(cell, entry))
        edges = parsed.with_class("vcc-flow-route")
        self.assertEqual([a["data-connected"] for _, a in edges[:3]], ["true", "false", "false"])
        self.assertEqual(edges[-1][1]["data-route"], "criterion-source")
        self.assertEqual(len(parsed.with_class("vcc-flow-packet")), 1)
        self.assertEqual(parsed.with_class("vcc-flow-node")[2][1]["data-state"], "missing")

    def test_result_only_row_never_acquires_a_criterion(self):
        _, cell, entry = fixture(source(criterion=""))
        parsed = Elements(evidence_flow_html(cell, entry))
        self.assertEqual(parsed.with_class("vcc-flow-node")[1][1]["data-state"], "missing")
        self.assertEqual(parsed.with_class("vcc-flow-route")[-1][1]["data-route"], "test-result")

    def test_missing_locator_never_creates_a_source_connection(self):
        _, cell, entry = fixture(source(source_ref={}, location="Unverified arbitrary text"))
        parsed = Elements(evidence_flow_html(cell, entry))
        self.assertEqual(parsed.with_class("vcc-flow-node")[-1][1]["data-state"], "missing")
        self.assertEqual(parsed.with_class("vcc-flow-route")[2][1]["data-connected"], "false")
        self.assertEqual(len(parsed.with_class("vcc-flow-packet")), 2)

    def test_ocr_dependency_keeps_source_hold_and_suppresses_packets(self):
        _, cell, entry = fixture(source(header_source_ref={"format": "pdf", "page": 3, "ocr": True}))
        html = evidence_flow_html(cell, entry)
        parsed = Elements(html)
        self.assertEqual(parsed.with_class("vcc-flow-node")[-1][1]["data-state"], "hold")
        self.assertFalse(parsed.with_class("vcc-flow-packet"))
        self.assertIn("대조 필요", html)

    def test_planned_values_are_not_reported_results(self):
        _, cell, entry = fixture(source(result="99", study_status="planned_as_stated"))
        html = evidence_flow_html(cell, entry)
        parsed = Elements(html)
        self.assertEqual(parsed.with_class("vcc-flow-node")[2][1]["data-state"], "planned")
        self.assertIn("계획 1", html)
        self.assertNotIn("1개 기재값", html)

    def test_zero_and_nd_are_retained_as_reported_values(self):
        for value in (0, "ND"):
            with self.subTest(value=value):
                _, cell, entry = fixture(source(result=value))
                parsed = Elements(evidence_flow_html(cell, entry))
                self.assertEqual(parsed.with_class("vcc-flow-node")[2][1]["data-state"], "known")

    def test_wrong_cell_or_record_cannot_create_a_provenance_path(self):
        _, cell, entry = fixture(source())
        wrong = {**cell, "entry_ids": ["other-entry"]}
        for html in (evidence_flow_html(wrong, entry), evidence_flow_html(cell, entry, selected_record=source(id="not-retained"))):
            with self.subTest(html=html[-200:]):
                parsed = Elements(html)
                self.assertFalse(parsed.with_class("vcc-flow-packet"))
                self.assertTrue(all(a["data-connected"] == "false" for _, a in parsed.with_class("vcc-flow-route")))
                self.assertIn('data-selection-valid="false"', html)

    def test_partial_group_does_not_claim_every_result_has_a_source(self):
        _, cell, entry = fixture(source())
        entry["records"].append(source(id="unlocated", source_ref={}))
        parsed = Elements(evidence_flow_html(cell, entry))
        self.assertEqual(parsed.with_class("vcc-flow-node")[-1][1]["data-state"], "hold")
        self.assertEqual(parsed.with_class("vcc-flow-route")[2][1]["data-connected"], "false")
        self.assertIn("일부 위치", evidence_flow_html(cell, entry))

    def test_hostile_labels_are_escaped_and_no_script_is_created(self):
        board, cell, entry = fixture(source(test='<img src=x onerror="alert(1)">', criterion='<script>alert(1)</script>'))
        html = entity_comparison_html(board["rows"][0]) + evidence_flow_html(cell, entry)
        self.assertNotIn("<script>", html)
        self.assertNotIn('<img src=x', html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("&lt;img", html)

    def test_motion_respects_app_toggle_and_operating_system(self):
        board, cell, entry = fixture(source())
        html = entity_comparison_html(board["rows"][0], animate=False) + evidence_flow_html(cell, entry, animate=False)
        self.assertIn('data-animate="false"', html)
        self.assertIn("prefers-reduced-motion:reduce", html)
        self.assertIn("animation:none!important", html)
        self.assertNotIn("animateMotion", html)
        flow = next(svg for svg in Elements(html).assets if 'vcc-flow-route' in svg)
        self.assertEqual(ET.fromstring(flow).attrib['data-animate'], 'false')
        self.assertIn('svg[data-animate=false] *{animation:none!important', flow)

    def test_missing_and_hold_dashes_match_the_normalised_path_length(self):
        _, cell, entry = fixture(source(source_ref={}))
        html = evidence_flow_html(cell, entry)
        flow = next(svg for svg in Elements(html).assets if 'vcc-flow-route' in svg)
        self.assertIn('pathLength="1"', flow)
        self.assertIn("stroke-dasharray:.018 .026", flow)
        self.assertNotIn("stroke-dasharray:3 5", flow)

    def test_no_input_mutation_and_english_labels(self):
        board, cell, entry = fixture(source())
        before = deepcopy((board, cell, entry))
        html = entity_comparison_html(board["rows"][0], "en") + evidence_flow_html(cell, entry, "en", selected_record=entry["records"][0])
        self.assertEqual((board, cell, entry), before)
        self.assertIn("Evidence link", html)
        self.assertIn("Source criteria", html)
        self.assertNotIn("원료", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)
