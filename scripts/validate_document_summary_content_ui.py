"""Information-rich summary interactions using fictional source-scoped values."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from document_summary_visuals import fact_rows_html,source_flow_html


def fact(i,*,document='source-A',value=None,entity='product',state='source_statement'):
    return {'id':'f'+str(i),'category':'quality','kind':'criterion','label':'Fictional criterion '+str(i),
            'value':value if value is not None else 'NMT '+str(i)+'.75 µg/g on dry basis',
            'entity':entity,'statement_state':state,'document_id':document,'document_name':document+'.txt',
            'section_id':document+'-section','section_code':'3.2.P.5.1','location':'Line '+str(i),
            'source_ref':{'format':'txt','line':i}}


def fixture():
    facts=[fact(i) for i in range(1,9)]+[fact(9,document='source-B',value='90–110% label claim',entity='substance',state='planned')]
    sections=[]
    for doc in ('source-A','source-B'):
        rows=[{'text':'SOURCE_EVIDENCE_'+f['id'],'location':f['location'],'source_ref':f['source_ref']} for f in facts if f['document_id']==doc]
        sections.append({'id':doc+'-section','document_id':doc,'document_name':doc+'.txt','line_sources':rows})
    item={'key':'quality','title':'품질관리','summary':'실제 시험별 기준과 출처를 확인합니다.','highlights':facts[:6],'details':facts,
          'missing_fields':[{'key':'method','label':'시험법 판본','scope_note':'Fictional source set; not identified in read scope'}],
          'section_summaries':[{'section_id':'source-A-section','document_id':'source-A','document_name':'source-A.txt','section_code':'3.2.P.5.1','title':'Fictional specifications','location':'Line 1','facts':facts[:8]}]}
    return {'categories':[item]}, {'sections':sections},facts


def start(overview=None,report=None):
    default,source,_=fixture()
    page=AppTest.from_string('''
import sys,streamlit as st
sys.path.insert(0,ROOT_PATH)
from document_summary_ui import render_summary
render_summary(st.session_state['overview'],st.session_state['report'],'ko',prefix='check')
'''.replace('ROOT_PATH',repr(str(ROOT))),default_timeout=30)
    page.session_state['overview']=deepcopy(default if overview is None else overview)
    page.session_state['report']=deepcopy(source if report is None else report)
    return run(page)


def run(page):
    page.run(timeout=30)
    assert not page.exception,[e.message for e in page.exception]
    return page


def html(page):return '\n'.join(x.proto.body for x in page.get('html'))


class Tags(HTMLParser):
    def __init__(self,s):super().__init__();self.tags=[];self.feed(s)
    def handle_starttag(self,t,a):self.tags.append((t,dict(a)))


class DetailedSummaryUI(unittest.TestCase):
    def test_default_displays_values_not_only_keyword_counts_and_keeps_sources_closed(self):
        page=start()
        self.assertIn('NMT 1.75 µg/g on dry basis',html(page))
        self.assertIn('source-A.txt',html(page))
        self.assertNotIn('SOURCE_EVIDENCE_',html(page))
        self.assertTrue(all(not e.proto.expanded for e in page.expander))
        table=next(d.value for d in page.dataframe if '요약 정보' in d.value.columns)
        self.assertEqual(len(table),9)
        self.assertIn('90–110% label claim',table['요약 정보'].tolist())
        self.assertEqual(table.iloc[-1]['문서'],'source-B.txt')
        self.assertEqual(table.iloc[-1]['정보 구분'],'계획·예정')

    def test_exact_fact_selection_preserves_document_scope_and_original_source(self):
        page=start()
        select=next(s for s in page.selectbox if s.key.startswith('check_quality_fact_'))
        select.set_value(8);run(page)
        self.assertIn('source-B.txt',html(page))
        self.assertIn('90–110% label claim',html(page))
        self.assertEqual([c.value for c in page.code],['SOURCE_EVIDENCE_f9'])
        self.assertEqual(page.session_state['overview'],fixture()[0])

    def test_changed_source_set_does_not_reuse_an_old_fact_index(self):
        page=start();s=next(s for s in page.selectbox if s.key.startswith('check_quality_fact_'));old=s.key
        s.set_value(8);run(page)
        overview,report,facts=fixture()
        overview['categories'][0]['details']=[facts[0]]
        overview['categories'][0]['highlights']=[facts[0]]
        page.session_state['overview']=overview;run(page)
        current=next(s for s in page.selectbox if s.key.startswith('check_quality_fact_'))
        self.assertNotEqual(current.key,old)
        self.assertEqual(current.value,0)
        self.assertEqual([c.value for c in page.code],['SOURCE_EVIDENCE_f1'])

    def test_untrusted_values_are_literal_and_never_create_remote_images_or_scripts(self):
        evil='<img src="https://invalid.example/leak"> ![x](https://invalid.example/image)'
        f=fact(1,value=evil,document=evil)
        for markup in (fact_rows_html([f]),source_flow_html(f)):
            tags=Tags(markup).tags
            self.assertFalse(any(t in {'img','script','iframe'} for t,_ in tags))
            self.assertIn('&lt;img',markup)
        overview,report,_=fixture();overview['categories'][0]['summary']=evil
        overview['categories'][0]['highlights']=[f];overview['categories'][0]['details']=[f]
        page=start(overview,report)
        self.assertFalse(any(t in {'img','script','iframe'} for t,_ in Tags(html(page)).tags))
        self.assertFalse(any('![x]' in m.value for m in page.markdown))

    def test_no_exact_source_row_does_not_display_another_sections_text(self):
        overview,report,_=fixture();report['sections'][0]['line_sources'][0]['source_ref']={'line':999}
        page=start(overview,report)
        self.assertFalse(page.code)
        self.assertTrue(any('정확한 원문 행' in c.value for c in page.caption))

    def test_unit_header_context_remains_available_separately_from_the_value_row(self):
        overview,report,_=fixture()
        f={**fact(1,value='2/1 mg/kg/day'),'source_text':'2/1\t4','context_refs':[{'text':'Dose (mg/kg/day)\tDuration (weeks)','location':'Page 2 / header','source_ref':{'page':2,'table':1,'row':1}}]}
        overview['categories'][0]['highlights']=[f];overview['categories'][0]['details']=[f]
        page=start(overview,report)
        self.assertEqual([c.value for c in page.code],['2/1\t4','Dose (mg/kg/day)\tDuration (weeks)'])
        self.assertTrue(all(not e.proto.expanded for e in page.expander))

    def test_plan_summary_has_planned_context_and_retains_full_fields(self):
        fields=[]
        for key,label,value in [('design','설계','Randomised two-arm, double-blind'),('dose','용량','1.25 mg once daily for 14 days')]:
            f={**fact(len(fields)+1,value=value),'key':key,'label_ko':label,'label_en':key,'state':'planned_as_stated','statement_state':'planned'}
            fields.append({'key':key,'label_ko':label,'label_en':key,'facts':[f]})
        page=AppTest.from_string('''
import sys,streamlit as st
sys.path.insert(0,ROOT_PATH)
from document_summary_ui import render_study_plan
render_study_plan(st.session_state['doc'])
'''.replace('ROOT_PATH',repr(str(ROOT))),default_timeout=20)
        page.session_state['doc']={'study_plan':{'fields':fields,'summary_ko':'Fictional source plan'}}
        run(page)
        self.assertIn('1.25 mg once daily for 14 days',html(page))
        self.assertIn('계획·예정',html(page))
        self.assertTrue(all(not e.proto.expanded for e in page.expander))

    def test_animation_is_finite_and_can_be_disabled(self):
        body=fact_rows_html([fact(1)],animate=False)
        self.assertIn('data-motion="false"',body)
        self.assertIn('prefers-reduced-motion:reduce',body)
        self.assertNotIn('infinite',body)

    def test_empty_plan_fields_do_not_imply_a_cmc_document_needs_a_clinical_protocol(self):
        page=AppTest.from_string('''
import sys
sys.path.insert(0,ROOT_PATH)
from document_summary_ui import render_study_plan
render_study_plan({'profile':{'family':'quality_document'},'study_plan':{'fields':[{'key':'phase','label_ko':'임상단계','facts':[]}]}})
'''.replace('ROOT_PATH',repr(str(ROOT))),default_timeout=20)
        run(page)
        self.assertFalse(page.markdown)
        self.assertFalse(page.dataframe)
        self.assertNotIn('임상시험 계획 요약',html(page))


if __name__=='__main__':unittest.main(verbosity=2)
