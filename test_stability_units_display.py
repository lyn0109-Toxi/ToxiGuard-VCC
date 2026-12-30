import ast
from copy import deepcopy
from html import escape
import math
from pathlib import Path
import unittest

import pandas as pd


class FakeStreamlit:
    def __init__(self):
        self.tables, self.charts, self.captions, self.html_parts, self.warnings = [], [], [], [], []
    def selectbox(self, label, options, **kwargs): return next(iter(options))
    def html(self, value): self.html_parts.append(value)
    def dataframe(self, frame, **kwargs): self.tables.append(frame.copy())
    def vega_lite_chart(self, frame, *args, **kwargs): self.charts.append(frame.copy())
    def caption(self, value): self.captions.append(value)
    def warning(self, value): self.warnings.append(value)


def build(st, evidence):
    source = Path(__file__).with_name("ctd_outcomes_ui.py").read_text()
    tree = ast.parse(source)
    names = {"_t", "_number", "_text", "_months", "_source_label", "_ocr", "_verify",
             "_entity", "_test_label", "_short", "stability_chart_rows", "_stability"}
    nodes = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    scope = {"st":st, "pd":pd, "math":math, "escape":escape,
             "_statements":lambda *args:None, "_evidence":lambda records, lang:evidence.extend(records),
             "_empty":lambda msg:None}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<stability UI>", "exec"), scope)
    return scope["_stability"]


class TestStabilityUnits(unittest.TestCase):
    def test_mismatch_and_omitted_unit_retained_in_bilingual_table(self):
        points = [
            {"timepoint":"0", "time_months":0, "result":"0", "value":0, "unit":"%", "location":"Table 1"},
            {"timepoint":"3", "time_months":3, "result":"12", "value":12, "unit":None, "location":"Table 1"},
            {"timepoint":"6", "time_months":6, "result":"42", "value":42, "unit":"mg", "location":"Table 1"},
            {"timepoint":"9", "time_months":9, "result":"", "value":None, "unit":"%", "location":"Table 1"},
        ]
        data = {"series":[{"entity":"product", "batch":"<batch>", "test":"Assay",
                            "condition":"25C", "unit":"%", "points":points}], "statements":[]}
        original = deepcopy(data)
        for lang in ("ko", "en"):
            with self.subTest(lang=lang):
                st, evidence = FakeStreamlit(), []
                build(st, evidence)(data, lang, "fixture")
                frame = st.tables[0]
                units = "점별 기록 단위" if lang == "ko" else "Point-level recorded unit"
                results = "결과" if lang == "ko" else "Result"
                self.assertEqual(frame[units].tolist(), ["%", "별도 미기재" if lang == "ko" else "Not separately recorded", "mg", "%"])
                self.assertEqual(frame[results].tolist(), ["0", "12", "42", "미기재" if lang == "ko" else "Not reported"])
                self.assertEqual(st.charts[0]["value"].tolist(), [0,12])
                self.assertEqual(evidence, points)
                self.assertTrue(any("시리즈 단위를 대체 사용" in c if lang == "ko" else "series unit as a fallback" in c for c in st.captions))
                self.assertIn("&lt;batch&gt;", st.html_parts[0])
        self.assertEqual(data, original)

    def test_no_point_or_series_units_never_creates_graph(self):
        point = {"timepoint":"0", "time_months":0, "result":"0", "value":0, "unit":None}
        st, evidence = FakeStreamlit(), []
        build(st, evidence)({"series":[{"test":"Assay", "points":[point]}]}, "en", "fixture")
        self.assertFalse(st.charts)
        self.assertTrue(st.warnings)
        self.assertEqual(st.tables[0]["Point-level recorded unit"].tolist(), ["Not separately recorded"])
        self.assertEqual(st.tables[0]["Result"].tolist(), ["0"])

    def test_mixed_or_missing_units_without_common_unit_withhold_graph(self):
        for units in (("mg", "%"), ("mg", None), (None, None)):
            points = [{"timepoint":"0", "time_months":0, "result":"5", "value":5, "unit":units[0]},
                      {"timepoint":"6", "time_months":6, "result":"6", "value":6, "unit":units[1]}]
            data = {"series":[{"test":"Assay", "points":points}]}
            original = deepcopy(data)
            for lang in ("ko", "en"):
                with self.subTest(units=units, lang=lang):
                    st, evidence = FakeStreamlit(), []
                    build(st, evidence)(data, lang, "fixture")
                    self.assertFalse(st.charts)
                    self.assertEqual(len(st.warnings), 1)
                    self.assertEqual(len(st.tables[0]), 2)
                    self.assertEqual(evidence, points)
            self.assertEqual(data, original)

    def test_one_point_unit_without_common_unit_remains_plottable(self):
        points = [{"time_months":0, "result":"5", "value":5, "unit":"mg"},
                  {"time_months":6, "result":"6", "value":6, "unit":"mg"},
                  {"time_months":9, "result":"—", "value":None, "unit":"%"}]
        st, evidence = FakeStreamlit(), []
        build(st, evidence)({"series":[{"test":"Assay", "points":points}]}, "en", "fixture")
        self.assertFalse(st.warnings)
        self.assertEqual(st.charts[0]["value"].tolist(), [5,6])
        self.assertEqual(len(st.tables[0]), 3)


if __name__ == "__main__":
    unittest.main()
