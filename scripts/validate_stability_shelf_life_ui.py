"""Measured/scenario separation, source fidelity and review-state safeguards."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from stability_shelf_life import build_stability_assessment
from stability_shelf_life_ui import STYLE, timeline_html, empty_html


def fixture(*,unassigned=False):
    series=[]
    for batch in ("B1","B2","B3"):
        for role,condition,times in (("long_term","Long-term 25°C/60% RH",(0,3,6,9,12)),("accelerated","Accelerated 40°C/75% RH",(0,3,6))):
            for test,unit,initial in (("Assay","%",100),("Total impurities","%",.1)):
                base={"document_id":"synthetic-ctd","document_name":"Synthetic CTD.docx","entity":"product","product_name":"Synthetic product","strength":"40 mg","formulation":"Tablet","packaging":"Blister","batch":batch,"test":test,"unit":unit,"criterion":"95–105%" if test=="Assay" else "NMT 1%","lower":95 if test=="Assay" else None,"upper":105 if test=="Assay" else 1}
                points=[]
                for month in times:
                    value=initial-month*.01 if test=="Assay" else initial+month*.001
                    points.append({**base,"id":f"{batch}-{role}-{test}-{month}","value":value,"result":str(value)+"%","time_months":month,"timepoint":f"{month} months","comparison":"within","source_ref":{"format":"docx","table":1 if role=="long_term" else 2,"row":month+1},"location":"Table 1"})
                series.append({**base,"id":f"{batch}-{role}-{test}","condition":condition.replace("Long-term ","").replace("Accelerated ","") if unassigned else condition,"study_type":"unassigned" if unassigned else role,"points":points})
    claim={"id":"claim","document_id":"synthetic-ctd","document_name":"Synthetic CTD.docx","entity":"product","product_name":"Synthetic product","strength":"40 mg","formulation":"Tablet","packaging":"Blister","claim_kind":"shelf_life","claim_status":"proposed","months":24,"value_raw":"24 months"}
    return {"stability":{"series":series,"conditions":[],"statements":[]},"shelf_life":{"claims":[claim]},"limited":False}


def scope_fixture(status="scenario_only"):
    return {"id":"scope","entity":"product","label":"Synthetic CTD","observed_months":12,"max_observed_months":12,"common_months":12,
            "assessment":{"status":status,"observed_months":12,"common_months":12,"scenario_basis_months":12,"candidate_basis_months":12,"scenario_months":24,"candidate_months":24 if status=="conditional_candidate" else None,"conditions":[]},
            "studies":{"long_term":{"observed_months":12,"source_count":5},"accelerated":{"observed_months":6,"source_count":3},"stress":{"source_count":1}},
            "claims":[{"claim_kind":"shelf_life","claim_status":"approved_as_stated","months":30}],"issues":[]}


def nine_month_scope(*,common=0,status="scenario_only",candidate=None):
    scope=scope_fixture(status)
    scope.update(observed_months=9,max_observed_months=9,common_months=common,claims=[])
    scope["studies"]["long_term"]["observed_months"]=9
    scope["assessment"].update(observed_months=9,common_months=common,scenario_basis_months=9,
                               scenario_months=18,candidate_basis_months=common,candidate_months=candidate)
    scope["issues"]=[{"code":"long_term_schedule_review","label_ko":"항목별 시험일정·적용시점 확인",
                       "label_en":"Review attribute test schedules and applicable time points","severity":"missing"}]
    return scope


def nine_month_data(*,initial_only=False):
    data=fixture()
    data["shelf_life"]["claims"]=[]
    for series in data["stability"]["series"]:
        if series["study_type"]=="long_term":
            series["points"]=[p for p in series["points"] if p["time_months"]<=9]
            if initial_only and series["test"]=="Total impurities":
                series["points"]=[p for p in series["points"] if p["time_months"]==0]
                series["points"].append({**deepcopy(series["points"][0]),"id":series["id"]+"-planned-12",
                                         "time_months":12,"timepoint":"12 months","result":"","value":None})
    return data


def linked_fixture(*,entity="product"):
    data=fixture()
    source=deepcopy(data["stability"]["series"][0])
    data["stability"]["conditions"]=[{key:source[key] for key in ("entity","product_name","strength","formulation","packaging")} | {"entity":entity,"id":"development-stress","document_id":"development-support","document_name":"Synthetic development.docx","study_type":"stress","condition":"Stress 60°C and light","value":.2,"result":"0.2%","unit":"%","statement":"Forced degradation results showed 0.2% degradation products under heat, light and oxidation.","source_ref":{"format":"docx","table":3,"row":1}}]
    return data


def page(data=None):
    app=AppTest.from_string('''
import streamlit as st
from stability_shelf_life_ui import render, get_reviewed_assessment
if st.session_state.get('show_review',True):
    render(st.session_state['input'],'ko',prefix='qa',animate=False)
else:
    result=get_reviewed_assessment(st.session_state['input'],prefix='qa')
    st.text('stored:'+str(result['scopes'][0]['review']['scope_confirmed']) if result.get('scopes') else 'empty')
''',default_timeout=30)
    app.session_state["input"]=deepcopy(data if data is not None else fixture())
    app.session_state["show_review"]=True
    return run(app)


def run(app):
    app.run()
    assert not app.exception,[e.message for e in app.exception]
    return app


def choose(app,suffix,value):
    control=next(x for x in app.selectbox if x.key.endswith(suffix))
    control.set_value(value)


def link_supporting_document(app):
    # Use actual scope IDs, not a translated display string as the source key.
    scopes = app.session_state["qa_result"]["assessment"]["scopes"]
    other, = [s for s in scopes if "development-support" in s["document_ids"]]
    app.multiselect[0].set_value([other["id"]])


def complete(app):
    choose(app,"_product_type","synthetic")
    choose(app,"_storage","room")
    choose(app,"_trend_support","little_change")
    for control in app.checkbox:
        control.set_value(True)
    app.text_input[0].set_value("Synthetic protocol v1, Tables 1–2")
    app.text_area[0].set_value("Synthetic review: same pack, full batch/test scope and trends reviewed.")
    return run(app)


class Tags(HTMLParser):
    def __init__(self,html):
        super().__init__();self.tags=[];self.feed(html)
    def handle_starttag(self,tag,attrs):
        self.tags.append((tag,dict(attrs)))


class StabilityShelfLifeUIChecks(unittest.TestCase):
    def test_measured_scenario_and_stated_markers_are_distinct(self):
        html=timeline_html(scope_fixture())
        tags=Tags(html).tags
        self.assertTrue(any(a.get("class")=="stbl-solid" for _,a in tags))
        self.assertTrue(any(a.get("class")=="stbl-extension" for _,a in tags))
        self.assertTrue(any(a.get("class")=="stbl-point" for _,a in tags))
        self.assertIn("조건 충족 가정 상한",html)
        self.assertIn("조건 충족 가정 · 미확정",html)
        self.assertIn("문서상 승인 기재 · 미검증",html)
        self.assertNotIn("승인 완료",html)

    def test_candidate_label_only_for_model_qualified_candidate(self):
        scope=scope_fixture("insufficient")
        scope["assessment"]["candidate_months"]=24
        html=timeline_html(scope)
        self.assertNotIn('class="stbl-extension"',html)
        self.assertNotIn('<b>24 개월</b>',html)
        html=timeline_html(scope_fixture("conditional_candidate"))
        self.assertIn("조건부 예측 후보",html)
        self.assertIn("허가기간 미확정",html)

    def test_held_and_nonapplicable_never_draw_theoretical_extension(self):
        for status in ("held","not_applicable"):
            html=timeline_html(scope_fixture(status))
            self.assertNotIn('class="stbl-extension"',html)

    def test_common_zero_and_latest_reported_time_are_not_conflated(self):
        scope=scope_fixture();scope.update(observed_months=9,common_months=0,max_observed_months=9,claims=[])
        scope["studies"]["long_term"]["observed_months"]=9
        scope["assessment"].update(status="insufficient",scenario_months=None)
        html=timeline_html(scope)
        self.assertIn("장기 최대 기재시점",html)
        self.assertIn("<b>9 개월</b>",html)
        self.assertIn("일부 항목 후속시점·시험일정 확인",html)
        self.assertNotIn("공통 확보 0 개월",html)
        self.assertIn("--extent:100.0000%",html)
        self.assertNotIn("1 개월",html)

    def test_unknown_common_coverage_has_no_invented_zero(self):
        scope=scope_fixture("insufficient");scope["common_months"]=None
        html=timeline_html(scope)
        self.assertIn("일부 항목 후속시점·시험일정 확인",html)
        self.assertIn("<b>12 개월</b>",html)
        self.assertNotIn('data-lane="common"',html)
        self.assertNotIn(">0 개월<",html)

    def test_nine_month_reported_endpoint_and_eighteen_month_assumption_remain_visible(self):
        scope=nine_month_scope()
        before=deepcopy(scope)
        html=timeline_html(scope)
        self.assertIn("<b>9 개월</b>",html)
        self.assertIn("<b>18 개월</b>",html)
        self.assertIn("조건 충족 가정 상한",html)
        self.assertIn("항목별 시험일정·적용시점 확인",html)
        self.assertNotIn("공통 확보 0 개월",html)
        scenario=html.split('data-lane="scenario"',1)[1].split('</div></div>',1)[0]
        self.assertIn("--start:50.0000%;--extent:50.0000%",scenario)
        self.assertIn('data-status="scenario_only"',html)
        self.assertNotIn('data-lane="candidate"',html)
        self.assertEqual(scope,before)

    def test_lower_reviewed_candidate_is_separate_from_larger_hypothetical_ceiling(self):
        html=timeline_html(nine_month_scope(common=6,status="conditional_candidate",candidate=12))
        self.assertIn('data-kind="scenario"><small>조건 충족 가정 상한</small><b>18 개월</b>',html)
        self.assertIn('data-kind="candidate"><small>검토 조건부 상한</small><b>12 개월</b>',html)
        candidate=html.split('data-lane="candidate"',1)[1].split('</div></div>',1)[0]
        scenario=html.split('data-lane="scenario"',1)[1].split('</div></div>',1)[0]
        self.assertIn("--start:33.3333%;--extent:33.3333%",candidate)
        self.assertIn("--start:50.0000%;--extent:50.0000%",scenario)
        self.assertIn('data-lane="common"',html)
        self.assertIn("공통 관찰기간 기준 · 승인 아님",html)

    def test_nine_month_english_labels_do_not_imply_shared_nine_month_coverage(self):
        html=timeline_html(nine_month_scope(),"en")
        self.assertIn("Latest reported long-term point",html)
        self.assertIn("Review follow-up times and test schedules",html)
        self.assertIn("Hypothetical rule ceiling",html)
        self.assertNotIn("Shared coverage 9 mo",html)

    def test_invalid_scenario_basis_never_draws_an_extension(self):
        for basis in (float("nan"),float("inf"),-1,True,"9",19):
            scope=nine_month_scope();scope["assessment"]["scenario_basis_months"]=basis
            html=timeline_html(scope)
            self.assertNotIn('data-lane="scenario"',html)
            self.assertIn("<b>9 개월</b>",html)

    def test_finite_large_claim_does_not_overflow_graph_geometry(self):
        scope=scope_fixture();scope["claims"][0]["months"]=1e308
        html=timeline_html(scope)
        self.assertNotIn("--point:inf",html)
        self.assertNotIn("--extent:inf",html)
        self.assertIn("--point:100.0000%",html)

    def test_empty_view_contains_no_demonstration_duration(self):
        html=empty_html()
        self.assertIn("CTD 안정성 자료를 연결하세요",html)
        self.assertNotIn("24 개월",html)
        self.assertNotIn("12 개월",html)

    def test_unsafe_source_labels_are_escaped(self):
        scope=scope_fixture();scope["issues"]=[{"code":"unsafe","label_ko":'<img src="https://invalid.test/x" onerror="bad()">'}]
        html=timeline_html(scope)
        self.assertIn("&lt;img",html)
        self.assertFalse(any(tag in {"img","script"} for tag,_ in Tags(html).tags))

    def test_critical_gaps_are_visible_before_generic_missing_items(self):
        scope=scope_fixture("held")
        scope["issues"]=[{"code":str(i),"label_ko":"일반 누락"+str(i),"severity":"missing"} for i in range(8)]+[{"code":"ocr","label_ko":"OCR 대조 필요","severity":"blocked"}]
        html=timeline_html(scope)
        self.assertIn("<span>OCR 대조 필요</span>",html)
        self.assertLess(html.index("<span>OCR 대조 필요</span>"),html.index("<span>일반 누락0</span>"))

    def test_study_chips_distinguish_ocr_conditions_and_results(self):
        scope=scope_fixture()
        scope["studies"]["long_term"].update(status="results_present",records=[{"source_ref":{"ocr":True}}])
        scope["studies"]["accelerated"].update(status="conditions_only",observed_months=None)
        scope["studies"]["stress"].update(status="results_present")
        html=timeline_html(scope)
        self.assertIn('data-state="unverified" data-found="false"',html)
        self.assertIn("OCR 대조 필요",html)
        self.assertIn("조건만 확인",html)
        self.assertIn("결과 기재",html)

    def test_bad_numeric_values_do_not_draw_bands(self):
        for value in (float("nan"),float("inf"),-1,True,"12"):
            scope=scope_fixture();scope.update(common_months=value,observed_months=value,max_observed_months=value,claims=[])
            scope["studies"]["long_term"]["observed_months"]=value
            scope["assessment"].update(scenario_months=value,scenario_basis_months=value)
            html=timeline_html(scope)
            self.assertNotIn('class="stbl-extension"',html)
            self.assertNotIn('class="stbl-solid"',html)

    def test_reference_standard_and_held_claims_do_not_create_markers(self):
        scope=scope_fixture();scope["claims"]=[{"claim_kind":"shelf_life","claim_status":"document_stated","months":36,"entity_role":"reference_standard"},{"claim_kind":"shelf_life","claim_status":"not_established_as_stated","months":24}]
        html=timeline_html(scope)
        self.assertNotIn('class="stbl-point"',html)

    def test_period_kinds_remain_distinct(self):
        scope=scope_fixture();scope["claims"][0]["claim_kind"]="retest_period"
        self.assertIn("재시험",timeline_html(scope))

    def test_nonmutation_and_finite_motion(self):
        scope=scope_fixture();before=deepcopy(scope)
        html=timeline_html(scope,animate=False)
        self.assertEqual(scope,before)
        self.assertIn('data-animate="false"',html)
        self.assertIn("prefers-reduced-motion:reduce",STYLE)
        self.assertNotIn("infinite",STYLE)

    def test_english_view_has_source_and_scenario_labels(self):
        html=timeline_html(scope_fixture(),"en")
        self.assertIn("Hypothetical rule ceiling",html)
        self.assertIn("Source states approval · unverified",html)
        self.assertIn("Conditions assumed · unconfirmed",html)

    def test_default_form_has_unknown_defaults_and_closed_details(self):
        app=page()
        self.assertEqual(next(x for x in app.selectbox if x.key.endswith("_product_type")).value,"unknown")
        self.assertEqual(next(x for x in app.selectbox if x.key.endswith("_storage")).value,"unknown")
        self.assertTrue(all(not c.value for c in app.checkbox))
        self.assertTrue(all(not e.proto.expanded for e in app.expander))
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertIsNone(scope["assessment"]["candidate_months"])

    def test_all_reviews_show_conditional_candidate_not_approval(self):
        app=complete(page())
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertEqual(scope["assessment"]["status"],"conditional_candidate",scope["issues"])
        self.assertEqual(scope["assessment"]["candidate_months"],24)
        self.assertTrue(any("허가기간 미확정" in x.proto.body for x in app.get("html")))

    def test_complete_nine_month_review_yields_eighteen_month_candidate(self):
        app=complete(page(nine_month_data()))
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertEqual(scope["assessment"]["candidate_months"],18,scope["issues"])
        self.assertEqual(scope["assessment"]["scenario_basis_months"],9)
        self.assertTrue(any("<b>18 개월</b>" in x.proto.body for x in app.get("html")))
        self.assertTrue(any("허가기간 미확정" in x.proto.body for x in app.get("html")))

    def test_initial_only_scheduled_attribute_does_not_hide_nine_to_eighteen_scenario(self):
        data=nine_month_data(initial_only=True);before=deepcopy(data)
        app=complete(page(data))
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertEqual(scope["common_months"],0)
        self.assertEqual(scope["assessment"]["status"],"scenario_only",scope["issues"])
        self.assertEqual(scope["assessment"]["scenario_basis_months"],9)
        self.assertEqual(scope["assessment"]["scenario_months"],18)
        self.assertIsNone(scope["assessment"]["candidate_months"])
        html="".join(x.proto.body for x in app.get("html"))
        self.assertIn("<b>9 개월</b>",html)
        self.assertIn("<b>18 개월</b>",html)
        self.assertIn("항목별 시험일정·적용시점 확인",html)
        self.assertNotIn("공통 확보 0 개월",html)
        self.assertEqual(data,before)

    def test_nine_month_default_still_requires_explicit_product_and_storage(self):
        app=page(nine_month_data(initial_only=True))
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertIsNone(scope["assessment"]["scenario_months"])
        self.assertIsNone(scope["assessment"]["candidate_months"])

    def test_nine_month_scenario_cannot_bypass_ocr_failure_or_frozen_source(self):
        for mode in ("ocr","outside","frozen"):
            data=nine_month_data()
            if mode=="frozen":
                for series in data["stability"]["series"]:
                    if series["study_type"]=="long_term":series["condition"]="Long-term −20°C"
            else:
                point=data["stability"]["series"][0]["points"][0]
                if mode=="ocr":point["source_ref"]["ocr"]=True
                else:point.update(value=90,result="90%",comparison="outside")
            app=complete(page(data))
            scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
            self.assertEqual(scope["assessment"]["status"],"held")
            self.assertIsNone(scope["assessment"]["scenario_months"])
            self.assertIsNone(scope["assessment"]["candidate_months"])
            self.assertFalse(any('data-lane="scenario"' in x.proto.body for x in app.get("html")))

    def test_source_and_rationale_are_required_even_with_every_checkbox(self):
        app=page()
        choose(app,"_product_type","synthetic");choose(app,"_storage","room");choose(app,"_trend_support","little_change")
        for c in app.checkbox:c.set_value(True)
        run(app)
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertIsNone(scope["assessment"]["candidate_months"])
        self.assertTrue(any(c["key"]=="review_evidence" and c["status"]!="met" for c in scope["assessment"]["conditions"]))

    def test_modified_values_reset_reviews_even_when_ids_do_not_change(self):
        app=complete(page());old=app.session_state["qa_result"]["input_signature"]
        changed=deepcopy(app.session_state["input"])
        changed["stability"]["series"][0]["points"][1]["value"]=99.8
        app.session_state["input"]=changed;run(app)
        self.assertNotEqual(old,app.session_state["qa_result"]["input_signature"])
        self.assertTrue(all(not c.value for c in app.checkbox))
        self.assertIsNone(app.session_state["qa_result"]["assessment"]["scopes"][0]["assessment"]["candidate_months"])

    def test_hidden_domain_preserves_review_and_restores_controls(self):
        app=complete(page());signature=app.session_state["qa_result"]["input_signature"]
        app.session_state["show_review"]=False;run(app)
        self.assertTrue(any(x.value=="stored:True" for x in app.text))
        app.session_state["show_review"]=True;run(app)
        self.assertTrue(all(c.value for c in app.checkbox))
        self.assertEqual(signature,app.session_state["qa_result"]["input_signature"])
        self.assertEqual(app.session_state["qa_result"]["assessment"]["scopes"][0]["assessment"]["candidate_months"],24)

    def test_stale_hidden_review_is_not_exported_for_new_input(self):
        app=complete(page());changed=fixture();changed["stability"]["series"][0]["points"][1]["value"]=99.7
        app.session_state["input"]=changed;app.session_state["show_review"]=False;run(app)
        self.assertTrue(any(x.value=="stored:False" for x in app.text))

    def test_grouped_condition_mapping_requires_explicit_selection(self):
        data=fixture(unassigned=True);app=page(data)
        mappings=[x for x in app.selectbox if "_mapping_" in x.key]
        self.assertEqual(len(mappings),2)
        self.assertTrue(all(x.value=="unassigned" for x in mappings))
        for widget in mappings:
            widget.set_value("accelerated" if "40°C" in widget.label else "long_term")
        complete(app)
        scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
        self.assertEqual(scope["assessment"]["status"],"conditional_candidate",scope["issues"])
        self.assertEqual(len(scope["review"]["study_mappings"]),12)

    def test_manual_reviews_cannot_clear_ocr_or_observed_failure(self):
        for mode in ("ocr","outside"):
            data=fixture();point=data["stability"]["series"][0]["points"][0]
            if mode=="ocr":point["source_ref"]["ocr"]=True
            else:point.update(value=90,result="90%",comparison="outside")
            app=complete(page(data));scope=app.session_state["qa_result"]["assessment"]["scopes"][0]
            self.assertEqual(scope["assessment"]["status"],"held")
            self.assertIsNone(scope["assessment"]["candidate_months"])

    def test_empty_input_returns_serializable_cache(self):
        app=page({})
        self.assertEqual(app.session_state["qa_result"]["assessment"]["scopes"],[])
        self.assertTrue(any("CTD 안정성 자료를 연결하세요" in x.proto.body for x in app.get("html")))

    def test_cross_document_connection_is_explicit_and_source_bound(self):
        app=page(linked_fixture())
        self.assertEqual(app.multiselect[0].value,[])
        choose(app,"_region","mfds_new_drug")
        link_supporting_document(app)
        complete(app)
        assessment=app.session_state["qa_result"]["assessment"]
        selected=next(s for s in assessment["scopes"] if s["review"]["scope_confirmed"])
        self.assertEqual(set(selected["document_ids"]),{"synthetic-ctd","development-support"})
        self.assertEqual(selected["assessment"]["candidate_months"],24,selected["issues"])

    def test_conflicting_api_and_product_link_is_held(self):
        app=page(linked_fixture(entity="substance"))
        link_supporting_document(app)
        complete(app)
        selected=next(s for s in app.session_state["qa_result"]["assessment"]["scopes"] if s["review"]["scope_confirmed"])
        self.assertEqual(selected["assessment"]["status"],"held")
        self.assertIsNone(selected["assessment"]["candidate_months"])

    def test_derived_assessment_field_does_not_reset_source_review(self):
        app=complete(page());signature=app.session_state["qa_result"]["input_signature"]
        data=deepcopy(app.session_state["input"]);data["stability_assessment"]={"derived":"changed"}
        app.session_state["input"]=data;run(app)
        self.assertEqual(signature,app.session_state["qa_result"]["input_signature"])
        self.assertTrue(all(c.value for c in app.checkbox))

    def test_empty_conditions_are_not_bulk_mapped(self):
        data=fixture(unassigned=True)
        for series in data["stability"]["series"]:series["condition"]=""
        app=page(data)
        self.assertFalse(any("_mapping_" in x.key for x in app.selectbox))
        self.assertTrue(any("보관조건 미기재 12개" in x.value for x in app.caption))

    def test_unassigned_ocr_labels_latest_reported_duration_and_first_gap(self):
        scope=scope_fixture("held")
        scope.update(observed_months=None,max_observed_months=24,common_months=None)
        scope["studies"]={"unassigned":{"status":"unverified","series_ids":[str(n) for n in range(70)]}}
        scope["issues"]=[{"code":str(n),"label_ko":"일반 확인"+str(n),"label_en":"General check "+str(n),"severity":"missing"} for n in range(8)]
        for lang,marker,gap in (("ko","OCR 원문 대조 전","OCR 수치·표 연결 확인"),("en","OCR source verification pending","Verify OCR values and table links")):
            html=timeline_html(scope,lang)
            self.assertIn("<b>24 "+("개월" if lang=="ko" else "mo")+"</b>",html)
            self.assertIn(marker,html)
            gaps=html.split('<div class="stbl-gaps">',1)[1]
            self.assertIn("<span>"+gap+"</span>",gaps)
            self.assertLess(gaps.index(gap),gaps.index("일반 확인0" if lang=="ko" else "General check 0"))
            self.assertNotIn('class="stbl-extension"',html)

    def test_unassigned_tests_have_one_compact_linkage_note(self):
        scope=scope_fixture("insufficient")
        scope["studies"]["unassigned"]={"status":"results_present","series_ids":["unknown-a","unknown-b"]}
        html=timeline_html(scope)
        self.assertEqual(html.count("시험유형 연결 전 2개 항목"),1)
        self.assertEqual(sum(a.get("class")=="stbl-study" for _,a in Tags(html).tags),3)
        self.assertNotIn("OCR 원문 대조 전",html)
        self.assertIn("2 tests await study-type linkage",timeline_html(scope,"en"))


if __name__=="__main__":
    unittest.main(verbosity=2)
