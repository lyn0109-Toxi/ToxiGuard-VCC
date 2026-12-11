"""Visual presentation must preserve calculator, source and review-state data."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from analytical_workspace import demo_workspace, calculate_preparation
from analytical_visuals import STYLE as ANALYTICAL_STYLE, flow_html, status_html
from analytical_setup_visuals import method_snapshot, theme_css as setup_css
from validation_visuals import STYLE as VALIDATION_STYLE, result_counts_html
from validation_extension import calculate_preparation_basis
from review_story_visuals import theme_css as story_css, comparison_graph, preparation_flow


class Markup(HTMLParser):
    def __init__(self):
        super().__init__();self.tags=[];self.text=[]
    def handle_starttag(self, tag, attrs):self.tags.append((tag, dict(attrs)))
    def handle_data(self, text):self.text.append(text)


def parsed(value):
    output=Markup();output.feed(value);return output


class WorkspaceVisualDataChecks(unittest.TestCase):
    def test_record_count_ring_does_not_promote_source_or_experiment_review(self):
        output=status_html(4,7,False,False,'pending','ko')
        self.assertIn('7개 중 4개 기록',output)
        self.assertIn('--am-count-angle:205.714deg',output)
        self.assertEqual(output.count('am-status am-pending'),2)
        self.assertIn('입력 기록 수 · 검토 상태와 별도',output)
        self.assertEqual(output.count('>미검토</strong>'),2)
        zero=status_html(0,0,False,True,'applicable','en')
        self.assertIn('--am-count-angle:0deg',zero)
        self.assertIn('0 of 0 recorded',zero)
        self.assertEqual(zero.count('am-status am-pending'),1)

    def test_preparation_tiles_show_only_core_validated_concentrations(self):
        workspace=demo_workspace();before=deepcopy(workspace)
        sample=workspace['tests']['assay']['sample']
        reference=workspace['tests']['assay']['reference']
        for prep,is_reference,expected in ((sample,False,'100 µg/mL'),(reference,True,'99.5 µg/mL')):
            calculation=calculate_preparation(prep,workspace['product'],is_reference)
            output=flow_html(prep,calculation,'ko')
            self.assertIn(expected,output)
            self.assertIn('5 mL →',output)
            details=[a for tag,a in parsed(output).tags if tag=='details']
            self.assertEqual(len(details),1);self.assertNotIn('open',details[0])
            self.assertIn('검토 상태 별도',output)
            self.assertNotIn(expected,flow_html(prep,None,'ko'))
        self.assertEqual(workspace,before)

    def test_source_criterion_is_visible_and_complete_procedure_is_closed(self):
        source='Original procedure 25 mL · 0.1 mol/L · retain complete source.'
        output=method_snapshot('Fixture test','98.0–101.0%',source,'Fixture source','Table 2')
        self.assertIn('98.0–101.0%',output);self.assertIn(source,output)
        detail=next(attrs for tag,attrs in parsed(output).tags if tag=='details')
        self.assertEqual(detail['class'],'asv-method-details');self.assertNotIn('open',detail)
        self.assertIn('Fixture source · Table 2',output)

    def test_distribution_uses_supplied_counts_and_keeps_zero_and_unknown_states(self):
        counts={'Pass':3,'Review':1,'Info':2};before=deepcopy(counts)
        output=result_counts_html(counts,True,lambda name:'')
        self.assertIn('#168a7b 0.000000deg 180.000000deg',output)
        self.assertIn('#c9924e 180.000000deg 240.000000deg',output)
        self.assertIn('#8878b6 240.000000deg 360.000000deg',output)
        self.assertIn('<b>6</b>입력 항목',output)
        self.assertIn('검증 완료·출하 판정과 별도',output)
        zero=result_counts_html({'Pass':0,'Review':2,'Info':0,'unassigned':1},False,lambda name:'')
        self.assertIn('data-result-state="Other"',zero);self.assertIn('<b>0</b>',zero)
        self.assertEqual(result_counts_html({},True,lambda name:''),'')
        self.assertEqual(counts,before)

    def test_actual_target_cards_keep_backend_units_and_withhold_incomparable_bars(self):
        calc=calculate_preparation_basis(2.5,100,25,99.8,100,1,50,2)
        calc['evidence_status']='Unconfirmed'
        original=deepcopy(calc)
        source='''
import streamlit as st
from validation_visuals import STYLE,render_preparation,render_result_counts
st.markdown(STYLE,unsafe_allow_html=True)
render_preparation(st.session_state['calc'],True,lambda name:'','수치 대조')
render_result_counts({'Pass':3,'Review':1,'Info':2},True,lambda name:'')
'''
        page=AppTest.from_string(source,default_timeout=25);page.session_state['calc']=calc;page.run()
        self.assertFalse(page.exception,[e.message for e in page.exception])
        output='\n'.join(e.value for e in page.markdown)
        self.assertIn('2.495 ug/mL',output);self.assertIn('2.5 ug/mL',output)
        self.assertIn('vc-fill-actual',output);self.assertIn('출처 미확인',output)
        self.assertEqual(page.session_state['calc'],original)
        incompatible=calculate_preparation_basis(.3,100,25,99.8,100,1,50,2,'ug/g or ppm')
        incompatible['evidence_status']='Unconfirmed'
        page.session_state['calc']=incompatible;page.run()
        self.assertFalse(page.exception)
        comparison=next(e.value for e in page.markdown if 'class="vc-comparison"' in e.value)
        self.assertIn('2.495 ug/mL',comparison);self.assertIn('0.3 ug/g or ppm',comparison)
        self.assertNotIn('vc-fill-actual',comparison)

    def test_source_comparison_and_preparation_preserve_raw_values_without_inference(self):
        output=comparison_graph('Source A','ND','Source B','<0.7','source-unit')
        self.assertIn('ND',output);self.assertIn('&lt;0.7',output)
        prep=preparation_flow([{'label':'First','value':0},{'label':'Blank','value':''},{'label':'Missing','value':None}],'Unverified nominal calculation')
        self.assertIn('data-value-kind="reported">0</div>',prep)
        self.assertIn('data-value-kind="blank" aria-label="공란"></div>',prep)
        self.assertIn('data-value-kind="not_reported"',prep)
        self.assertIn('Unverified nominal calculation',prep)

    def test_every_component_uses_finite_and_reduced_motion_aware_effects(self):
        for css in (ANALYTICAL_STYLE,VALIDATION_STYLE,setup_css(),story_css()):
            self.assertNotIn('infinite',css)
            self.assertIn('prefers-reduced-motion',css)
            self.assertIn('animation:none!important',css.replace(' ',''))
            self.assertIn('font-variant-numeric:tabular-nums',css.replace(' ',''))
        self.assertIn('.vc-result-donut',VALIDATION_STYLE)
        self.assertIn('.am-state-orbit',ANALYTICAL_STYLE)


if __name__=='__main__':unittest.main(verbosity=2)
