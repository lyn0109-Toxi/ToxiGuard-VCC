"""Synthetic COA scope, display and interaction checks; no private fixtures."""
from copy import deepcopy
import base64
import math
from pathlib import Path
import re
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from validation_coa import coa_groups
from validation_coa_visuals import coa_summary_html


def source(cell="C8", sheet="Public impurity", sha="public-sha"):
    return {"coordinate":cell,"sheet":sheet,"source_sha256":sha}


def item(key, value, status, *, category="related_substances", sheet="Public impurity", unit="%", upper=.2):
    return {"id":key,"category":category,"name":key,"analyte":sheet,"sheet":sheet,"sample_id":key,"batch":None,
            "source":{"sha256":"public-sha","filename":"public.xlsx","sheet":sheet},"result":value,"result_text":None,
            "unit":unit,"status":status,"release_status":"unconfirmed",
            "criterion":{"operator":"lte","upper":upper,"unit":unit,"origin":"source_product_specification","sources":[source()]},
            "sources":[source("D9")],"calculation":{"method":"public synthetic calculation"},"diagnostics":[]}


def fixture():
    records=[item("PUBLIC-1",.1,"within"),item("PUBLIC-2",.25,"outside"),item("PUBLIC-3",None,"held")]
    records[-1]["result_text"]="<LOQ"
    assay=item("PUBLIC-A",100,"held",category="assay",sheet="Public assay")
    assay["criterion"]={}
    records.append(assay)
    for index,value in enumerate((20,None)):
        record=item("PUBLIC-D"+str(index),value,"held",category="dissolution",sheet="Public dissolution")
        record.update(timepoint=5+index*5,time_unit="min",criterion={})
        record["diagnostics"]=[{"metric":"rsd","value":23 if index==0 else None,"status":"outside" if index==0 else "held"}]
        records.append(record)
    return {"source":{"filename":"public.xlsx","sha256":"public-sha"},"items":records,"contexts":[],"release_status":"unconfirmed"}


def html(page):
    return "\n".join(element.proto.body for element in page.get("html"))


class CoaScopeAndGraphics(unittest.TestCase):
    def test_individual_results_are_not_averaged_or_lost(self):
        packet=fixture(); before=deepcopy(packet)
        group=coa_groups(packet)[0]
        self.assertEqual(group["values"],[.1,.25])
        self.assertEqual(group["counts"],{"within":1,"outside":1,"held":1})
        self.assertEqual([i["sample_id"] for i in group["items"]],["PUBLIC-1","PUBLIC-2","PUBLIC-3"])
        self.assertEqual(packet,before)

    def test_different_sources_batches_analytes_units_and_limits_do_not_merge(self):
        for field in ("source","batch","analyte","unit","criterion"):
            with self.subTest(field=field):
                first=item("A",.1,"within");second=deepcopy(first);second["id"]="B"
                second[field]={"sha256":"other"} if field=="source" else "other" if field not in {"criterion"} else {**second["criterion"],"upper":.3}
                self.assertEqual(len(coa_groups({"items":[first,second]})),2)

    def test_dissolution_is_time_coverage_without_a_pooled_numeric_range(self):
        group=next(g for g in coa_groups(fixture()) if g["category"]=="dissolution")
        self.assertFalse(group["comparable"])
        self.assertEqual([i["timepoint"] for i in group["items"]],[5,10])
        self.assertEqual(group["diagnostic_outside"],1)
        output=coa_summary_html(fixture(),category="dissolution")
        self.assertIn("2개 시점",output)
        self.assertIn("추가 지표 주의",output)
        self.assertNotIn("수치 범위 내",output)

    def test_unsupported_success_states_fail_closed(self):
        for change in ({"criterion":{}},{"result":math.nan},{"result":True},{"unit":"ng/g"}):
            with self.subTest(change=change):
                record=item("A",.1,"within");record.update(change)
                self.assertEqual(coa_groups({"items":[record]})[0]["counts"],{"held":1})

    def test_missing_criterion_sources_do_not_become_within(self):
        record=item("A",.1,"within");record["criterion"]["sources"]=[]
        self.assertEqual(coa_groups({"items":[record]})[0]["counts"],{"held":1})

    def test_result_without_source_cells_cannot_appear_within(self):
        record=item("A",.1,"within");record["sources"]=[]
        self.assertEqual(coa_groups({"items":[record]})[0]["counts"],{"held":1})

    def test_source_worksheet_fallback_keeps_records_separate(self):
        first=item("A",.1,"within");second=deepcopy(first)
        first.pop("sheet");second.pop("sheet")
        first["source"]["sheet"]="Public source A";second["source"]["sheet"]="Public source B"
        self.assertEqual(len(coa_groups({"items":[first,second]})),2)

    def test_equal_converted_limits_keep_distinct_original_exposure_bases(self):
        first=item("A",.1,"within");second=deepcopy(first)
        first["criterion"]["original_limit"]={"value":10,"unit":"ng/day","label":"Public comparison"}
        second["criterion"]["original_limit"]={"value":20,"unit":"ng/day","label":"Public comparison"}
        self.assertEqual(len(coa_groups({"items":[first,second]})),2)

    def test_plot_limit_is_declared_and_an_outside_record_is_prioritized(self):
        records=[item(str(i),.1,"within") for i in range(24)]+[item("last",.3,"outside")]
        output=coa_summary_html({"items":records})
        self.assertIn("그래프 24/25",output)
        svg=base64.b64decode(re.search(r'base64,([^\"]+)',output).group(1)).decode()
        self.assertIn("last: 0.3",svg)

    def test_below_quantitation_stays_missing_without_zero_marker(self):
        output=coa_summary_html({"items":[fixture()["items"][2]]})
        self.assertIn("수치 확인 0/1",output)
        self.assertIn("정량 결과 확인 필요",base64.b64decode(re.search(r'base64,([^\"]+)',output).group(1)).decode())
        self.assertNotIn("coa-dot\" cx=",base64.b64decode(re.search(r'base64,([^\"]+)',output).group(1)).decode())

    def test_source_exposure_limit_is_labelled_as_converted(self):
        record=item("A",10,"within",category="nitrosamines",unit="ng/g",upper=20)
        record["criterion"]["origin"]="derived_exposure_limit"
        output=coa_summary_html({"items":[record]},"en")
        self.assertIn("Converted source exposure limit",output)
        self.assertIn("Release not confirmed",output)

    def test_filename_and_labels_are_escaped_in_html_and_svg(self):
        packet=fixture();packet["source"]["filename"]='<script>alert(1)</script>'
        for record in packet["items"]:record["analyte"]='<img src=x onerror=alert(1)>'
        output=coa_summary_html(packet)
        self.assertNotIn('<script>',output)
        self.assertNotIn('<img src=x',output)
        self.assertIn('&lt;script&gt;',output)

    def test_extreme_values_do_not_emit_invalid_geometry(self):
        record=item("A",1e308,"outside",upper=-1e308)
        output=coa_summary_html({"items":[record]})
        for encoded in re.findall(r'base64,([^\"]+)',output):
            svg=base64.b64decode(encoded).decode()
            self.assertNotRegex(svg,r'(?:cx|width|d)="[^\"]*(?:nan|inf)')

    def test_motion_off_replay_and_reduced_motion_are_respected(self):
        a=coa_summary_html(fixture(),animate=False,replay_token=0)
        b=coa_summary_html(fixture(),animate=False,replay_token=1)
        self.assertIn('data-animate="false"',a)
        self.assertIn('prefers-reduced-motion:reduce',a)
        self.assertNotEqual(a,b)
        self.assertNotIn('infinite',a)

    def test_category_filter_keeps_other_analytes_out(self):
        output=coa_summary_html(fixture(),category="assay")
        self.assertIn("Public assay",output)
        self.assertNotIn("Public impurity",output)
        self.assertNotIn("Public dissolution",output)


class CoaInteraction(unittest.TestCase):
    def page(self,motion=True):
        page=AppTest.from_string('''import streamlit as st
from validation_coa_ui import render_coa_review
render_coa_review(st.session_state.packet,prefix="qa_coa")
''',default_timeout=30)
        page.session_state["packet"]=fixture()
        page.session_state["vcc_motion_preference"]=motion
        page.session_state["validation_ext_tables"]={"sentinel":"preserved"}
        return page.run()

    def test_replay_preserves_sources_and_does_not_apply_tables(self):
        page=self.page();self.assertFalse(page.exception)
        before=deepcopy(page.session_state.packet)
        page.button(key="qa_coa_replay").click().run()
        self.assertFalse(page.exception)
        self.assertIn('data-replay="1"',html(page))
        self.assertEqual(page.session_state.packet,before)
        self.assertEqual(page.session_state.validation_ext_tables,{"sentinel":"preserved"})

    def test_category_selection_and_collapsed_sample_evidence(self):
        page=self.page()
        page.pills(key="qa_coa_category").set_value("assay").run()
        self.assertFalse(page.exception)
        self.assertIn("Public assay",html(page))
        self.assertNotIn("Public impurity",html(page))
        self.assertTrue(all(not e.proto.expanded for e in page.expander))
        self.assertTrue(page.dataframe)
        self.assertIn("PUBLIC-A", set(page.dataframe[0].value["원문 시료 / 시점"]))

    def test_dissolution_details_show_distinct_source_times(self):
        page=self.page()
        page.pills(key="qa_coa_category").set_value("dissolution").run()
        self.assertFalse(page.exception)
        labels=list(page.dataframe[0].value["원문 시료 / 시점"])
        self.assertEqual(len(set(labels)),2)
        self.assertTrue(any("5 min" in label for label in labels))
        self.assertTrue(any("10 min" in label for label in labels))

    def test_trace_qualifiers_remain_distinct_in_details(self):
        page=self.page()
        packet=fixture()
        packet["items"]=[item("T"+str(i),None,"held",category="nitrosamines",unit="ng/g") for i in range(3)]
        for record,qualifier in zip(packet["items"],("below_lod","below_loq","above_range")):
            record["qualifier"]=qualifier
        page.session_state["packet"]=packet
        page.pills(key="qa_coa_category").set_value("all").run()
        self.assertFalse(page.exception)
        self.assertEqual(set(page.dataframe[0].value["결과"]),{"<LOD","<LOQ","검량 범위 초과"})

    def test_motion_off_disables_replay(self):
        page=self.page(False)
        self.assertFalse(page.exception)
        self.assertTrue(page.button(key="qa_coa_replay").disabled)
        self.assertIn('data-animate="false"',html(page))

    def test_default_review_opens_coa_before_method_validation(self):
        page=AppTest.from_string('''import streamlit as st
from validation_excel_ui import render_workbook_review
render_workbook_review(st.session_state.review,prefix="qa_coa_combined")
''',default_timeout=30)
        page.session_state["review"]={"coa":fixture(),"source":{"filename":"public.xlsx"},"sheets":[{"name":"Public method","series":[],"panels":{}}]}
        page.run()
        self.assertFalse(page.exception)
        self.assertEqual([tab.label for tab in page.tabs],["COA 요약","시험법 밸리데이션"])
        self.assertTrue(any(p.key.endswith("_coa_category") for p in page.pills))

    def test_quantitation_gate_reason_is_human_readable(self):
        from validation_coa_ui import review_reason
        reason=review_reason({"limitations":["confirmed_loq_above_reporting_concentration"]})
        self.assertIn("확인 LOQ가 보고 수준 초과",reason)
        self.assertNotIn("confirmed_",reason)


if __name__ == "__main__":unittest.main(verbosity=2)
