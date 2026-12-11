"""List-first CTD navigation, real dataframe events and source isolation."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from ctd_test_catalog import build_test_catalog
from ctd_test_catalog_ui import catalog_frame, selected_entry
from ctd_review_ui import STATE_KEY, import_documents

ROOT=Path(__file__).resolve().parents[1]


def control(key,number,test='Assay',criterion='95–105%',result='99%',batch='B1',entity='product'):
    return {'id':key,'document_id':'synthetic','document_name':'synthetic.pdf','entity':entity,
            'test':test,'criterion':criterion,'result':result,'batch':batch,'unit':'%','basis':'label_claim','method':'HPLC',
            'record_scope':'development_batch_comparison','comparison':'unassessed','evidence_status':'result_reported',
            'source_ref':{'format':'pdf','page':1,'table':1,'row':number,'result_cell':3 if batch=='B1' else 4},
            'location':f'Page 1, table 1, row {number}','excerpt':f'Synthetic source row {number}'}


def fixture():
    return {'controls':[control('assay-1',1,result='97.9%'),control('assay-2',1,result='98.0%',batch='B2'),
                        control('water',2,test='Water',criterion='NMT 2%',result=0,entity='substance'),
                        control('blank',3,test='Stability',criterion='',result='',entity='unassigned')]}


def start(data=None):
    p=AppTest.from_string('''
import streamlit as st
from ctd_test_catalog_ui import render
render(st.session_state['quality'],"ko",prefix="qa_catalog")
''',default_timeout=40)
    p.session_state['quality']=deepcopy(data or fixture())
    return clean(p)


def clean(page):
    page.run()
    assert not page.exception,[e.message for e in page.exception]
    return page


def table(page):
    return next(frame for frame in page.dataframe if frame.key and frame.key.startswith('qa_catalog_table_'))


def choose(page,index):
    page.session_state[table(page).key]={'selection':{'cells':[[index,'시험항목']]}}
    return clean(page)


class CatalogUIChecks(unittest.TestCase):
    def test_all_tests_criteria_results_and_unassigned_items_are_visible_before_selection(self):
        p=start();frame=table(p).value
        self.assertEqual(len(frame),3)
        self.assertEqual(frame.iloc[0]['시험기준'],'95–105%')
        self.assertIn('B1: 97.9%',frame.iloc[0]['배치·시점별 결과'])
        self.assertIn('B2: 98.0%',frame.iloc[0]['배치·시점별 결과'])
        self.assertIn('B1: 0',frame.iloc[1]['배치·시점별 결과'])
        self.assertEqual(frame.iloc[2]['시험기준'],'기준 미식별')
        self.assertIn('미기재',frame.iloc[2]['배치·시점별 결과'])
        self.assertIsNone(p.session_state['qa_catalog_selected_id'])
        self.assertFalse(any('class="ctd-test-detail"' in item.proto.body for item in p.get('html')))

    def test_clicking_one_test_opens_both_batches_and_their_exact_source_records(self):
        p=choose(start(),0)
        self.assertEqual(p.session_state['qa_catalog_selected_record_ids'],['assay-1','assay-2'])
        html='\n'.join(item.proto.body for item in p.get('html'))
        self.assertIn('class="ctd-test-detail"',html)
        self.assertIn('97.9%',html);self.assertIn('98.0%',html)
        self.assertEqual(sum('Synthetic source row 1' in code.value for code in p.code),2)
        self.assertTrue(all(not expander.proto.expanded for expander in p.expander))

    def test_last_row_blank_value_and_criterion_remain_unreported(self):
        p=choose(start(),2)
        self.assertEqual(p.session_state['qa_catalog_selected_record_ids'],['blank'])
        self.assertEqual(p.session_state['quality']['controls'][-1]['result'],'')
        self.assertEqual(p.session_state['quality']['controls'][-1]['criterion'],'')

    def test_replacing_document_clears_old_selection_instead_of_reusing_an_index(self):
        p=choose(start(),0);old_key=table(p).key
        other=fixture()
        for row in other['controls']:row['document_id']='different-document'
        p.session_state['quality']=other;clean(p)
        self.assertNotEqual(table(p).key,old_key)
        self.assertIsNone(p.session_state['qa_catalog_selected_id'])

    def test_scope_filter_cannot_reuse_previous_row_position(self):
        p=choose(start(),0)
        scope=next(item for item in p.get('button_group') if item.key.startswith('qa_catalog_scope_'))
        p.session_state[scope.key]='unassigned';clean(p)
        self.assertEqual(len(table(p).value),1)
        self.assertIsNone(p.session_state['qa_catalog_selected_id'])
        choose(p,0)
        self.assertEqual(p.session_state['qa_catalog_selected_record_ids'],['blank'])

    def test_search_keeps_exact_matching_records_and_resets_stale_selection(self):
        data={'controls':[control(f'r{i}',i+1,test=f'Test {i}') for i in range(15)]}
        p=choose(start(data),0)
        p.text_input[0].set_value('Test 14');clean(p)
        self.assertEqual(len(table(p).value),1)
        self.assertIsNone(p.session_state['qa_catalog_selected_id'])
        choose(p,0)
        self.assertEqual(p.session_state['qa_catalog_selected_record_ids'],['r14'])

    def test_selection_decoder_rejects_invalid_positions(self):
        entries=build_test_catalog(fixture()['controls'])
        for positions in ([],[-1],[99],[True],['0'],[0,1]):
            self.assertIsNone(selected_entry(entries,{'selection':{'rows':positions}}))
        self.assertEqual(selected_entry(entries,{'selection':{'rows':[2]}})['records'][0]['id'],'blank')
        self.assertEqual(selected_entry(entries,{'selection':{'cells':[[2,'시험항목']]}})['records'][0]['id'],'blank')
        self.assertIsNone(selected_entry(entries,{'selection':{'cells':[[0,'시험항목']],'rows':[2]}}))

    def test_catalogue_is_the_first_full_app_tab(self):
        raw=b'Product name: Synthetic\n3.2.P.5.4 Batch analyses\nTest\tAcceptance criteria (% label claim)\tResult (% label claim)\tBatch\nAssay\t95-105\t99\tEXAMPLE\n'
        p=AppTest.from_file(str(ROOT/'streamlit_app.py'),default_timeout=40)
        p.query_params.update({'enter':'1','page':'ctd','lang':'ko'})
        p.session_state[STATE_KEY]=import_documents([{'name':'synthetic.txt','content':raw}]);clean(p)
        self.assertEqual(p.tabs[0].label,'시험항목·기준')
        self.assertEqual(p.tabs[1].label,'문서 요약')
        self.assertTrue(any(frame.key and frame.key.startswith('ctd_test_catalog_table_') for frame in p.dataframe))
        p.button(key='ctd_clear').click();clean(p)
        self.assertNotIn('ctd_test_catalog_selected_id',p.session_state)
        self.assertFalse(any(frame.key and frame.key.startswith('ctd_test_catalog_table_') for frame in p.dataframe))


if __name__=='__main__':unittest.main(verbosity=2)
