"""Literal-source helpers and compact-board evidence navigation."""
from copy import deepcopy
from html import escape
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from ctd_test_catalog import build_test_catalog
from ctd_test_catalog_visuals import (STYLE, criterion_html, entry_counts, lane_header_html,
                                      planned_record, requires_verification, summary_html)


def row(key, entity='product', criterion='95–105%', result='99%', **extra):
    return {'id':key, 'document_id':'synthetic', 'document_name':'synthetic.pdf',
            'test':'Synthetic '+key, 'criterion':criterion, 'result':result, 'entity':entity,
            'comparison':'unassessed', 'evidence_status':'result_reported',
            'source_ref':{'format':'pdf', 'page':1, 'table':1, 'row':ord(key[0])},
            'location':'Page 1, table 1, row '+key, 'excerpt':'Synthetic evidence '+key, **extra}


def fixture():
    return {'controls':[row('a','substance'), row('b'), row('c','unassigned',criterion='',result='')]}


def start(data=None, motion=True):
    app=AppTest.from_string('''
import streamlit as st
from ctd_test_catalog_ui import render
render(st.session_state['quality'], 'ko', prefix='visual_check')
''',default_timeout=40)
    app.session_state['quality']=deepcopy(data or fixture())
    app.session_state['vcc_motion_preference']=motion
    return clean(app)


def clean(app):
    app.run()
    assert not app.exception,[error.message for error in app.exception]
    return app


def html(app):
    return '\n'.join(item.proto.body for item in app.get('html'))


def table(app):
    return next(item for item in app.dataframe if item.key and item.key.startswith('visual_check_table_'))


def pick(app, letter):
    record=next(record for record in app.session_state['quality']['controls'] if record['id']==letter)
    entity=record.get('entity')
    cell_id='other|'+entity if entity in {'substance','product'} else 'unassigned|unassigned'
    app.session_state[app.session_state['visual_check_board_key']]={'pick':{'context':table(app).key,'cell_id':cell_id}}
    return clean(app)


def payload(app):
    return json.loads(app.get('bidi_component')[0].proto.json)


class CatalogVisualChecks(unittest.TestCase):
    def test_full_multiline_criterion_is_never_truncated(self):
        criterion='Long literal criterion\n'+'A' * 5000+'\nFINAL LIMIT ≤ 0.125 mg'
        entry=build_test_catalog([row('a',criterion=criterion)])[0]
        self.assertIn(escape(criterion),criterion_html(entry))
        self.assertIn('max-height:none',STYLE)
        self.assertNotIn('text-overflow:ellipsis',STYLE)

    def test_source_text_is_html_escaped(self):
        entry=build_test_catalog([row('a',criterion='<script>alert(1)</script> & "limit"')])[0]
        output=criterion_html(entry)
        self.assertNotIn('<script>',output)
        self.assertIn('&lt;script&gt;',output)
        self.assertIn('&amp;',output)

    def test_blank_criterion_and_unassigned_scope_remain_visible(self):
        entry=build_test_catalog([row('a','unassigned',criterion='',result='')])[0]
        self.assertIn('기준 미식별',criterion_html(entry))
        self.assertIn('대상 확인 필요',lane_header_html('unassigned',[entry]))
        self.assertEqual(entry['criterion'],'')

    def test_plans_are_not_counted_as_observed_results(self):
        entry=build_test_catalog([row('a',result='99%',status='planned')])[0]
        self.assertEqual(entry_counts(entry)['results'],0)
        self.assertEqual(entry_counts(entry)['planned'],1)
        self.assertIn('계획 1 · 결과와 구분',criterion_html(entry))
        self.assertNotIn('결과 1',criterion_html(entry))

    def test_nested_ocr_or_verification_hold_is_retained(self):
        record=row('a',criterion_source_ref={'parent':{'text_mode':'ocr_figure'}})
        self.assertTrue(requires_verification(record))
        self.assertEqual(entry_counts(build_test_catalog([record])[0])['unverified'],1)

    def test_zero_is_a_reported_value_and_blank_is_not(self):
        self.assertEqual(entry_counts(build_test_catalog([row('a',result=0)])[0])['results'],1)
        self.assertEqual(entry_counts(build_test_catalog([row('a',result='')])[0])['results'],0)

    def test_source_counts_do_not_create_a_pass_or_fail_graph(self):
        entry=build_test_catalog([row('a',comparison='within')])[0]
        output=summary_html([entry])+criterion_html(entry)
        self.assertNotIn('기준 범위 안',output)
        self.assertNotIn('적합 판정 완료',output)
        self.assertIn('기재 건수는 적합 판정이나 검증 완료를 뜻하지 않습니다',output)

    def test_motion_is_finite_optional_and_respects_os_preference(self):
        entry=build_test_catalog([row('a')])[0]
        self.assertIn('prefers-reduced-motion:reduce',STYLE)
        self.assertNotIn('infinite',STYLE)
        for output in (summary_html([entry],animate=False),lane_header_html('product',[entry],animate=False),
                       criterion_html(entry,animate=False)):
            self.assertIn('data-animate="false"',output)

    def test_overview_does_not_drop_late_entries_or_mutate_input(self):
        entries=build_test_catalog([row(str(index),criterion='Literal '+str(index)) for index in range(300)])
        before=deepcopy(entries)
        output=''.join(criterion_html(entry) for entry in entries)
        self.assertEqual(output.count('data-entry='),300)
        self.assertIn('Literal 299',output)
        self.assertEqual(entries,before)

    def test_status_description_alone_does_not_turn_result_into_a_plan(self):
        self.assertFalse(planned_record(row('a',notes='The development plan is discussed elsewhere.')))

    def test_initial_ui_compares_api_dp_without_long_criterion_cards(self):
        data=fixture();data['controls'][0]['criterion']='A'*2000+' FINAL RAW CRITERION'
        app=start(data)
        output=html(app)
        board=payload(app)
        self.assertLessEqual(len(board['rows']),10)
        self.assertEqual(set(board['rows'][0]['cells']),{'substance','product'})
        self.assertEqual(board['unassigned']['entries'],1)
        self.assertNotIn(data['controls'][0]['criterion'],output)
        self.assertEqual(table(app).value.iloc[0]['시험기준'],data['controls'][0]['criterion'])
        self.assertNotEqual(board['rows'][0]['cells']['substance']['preview'],data['controls'][0]['criterion'])
        self.assertTrue(all(not item.proto.expanded for item in app.expander))
        self.assertEqual(len([b for b in app.button if 'Synthetic ' in b.label]),0)

    def test_board_cell_opens_original_existing_detail(self):
        app=pick(start(),'b')
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],['b'])
        self.assertIn('class="ctd-test-detail"',html(app))
        self.assertTrue(any(code.value=='Synthetic evidence b' for code in app.code))

    def test_board_selection_survives_a_rerun(self):
        app=pick(start(),'a');clean(app)
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],['a'])

    def test_table_then_board_then_another_table_row_keeps_exact_selection(self):
        app=start()
        app.session_state[table(app).key]={'selection':{'rows':[0]}};clean(app)
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],['a'])
        pick(app,'b')
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],['b'])
        app.session_state[table(app).key]={'selection':{'rows':[2]}};clean(app)
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],['c'])

    def test_scope_filter_clears_stale_board_selection(self):
        app=pick(start(),'b')
        scope=next(item for item in app.get('button_group') if item.key.startswith('visual_check_scope_'))
        app.session_state[scope.key]='substance';clean(app)
        self.assertIsNone(app.session_state['visual_check_selected_id'])
        self.assertEqual(len(table(app).value),1)
        pick(app,'a')
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],['a'])

    def test_document_replacement_clears_stale_board_selection(self):
        app=pick(start(),'a')
        updated=fixture()
        for record in updated['controls']:record['document_id']='new-document'
        app.session_state['quality']=updated;clean(app)
        self.assertIsNone(app.session_state['visual_check_selected_id'])

    def test_empty_import_clears_board_and_record_selection(self):
        app=pick(start(),'a')
        app.session_state['quality']={'controls':[]};clean(app)
        self.assertIsNone(app.session_state['visual_check_selected_id'])
        self.assertEqual(app.session_state['visual_check_selected_record_ids'],[])
        self.assertNotIn('visual_check_visual_navigation',app.session_state)

    def test_held_or_planned_value_never_displays_a_positive_comparison(self):
        for extra in ({'criterion_source_ref':{'text_mode':'ocr_figure'}},{'status':'planned'}):
            with self.subTest(extra=extra):
                data={'controls':[row('a',comparison='within',**extra)]}
                before=deepcopy(data)
                app=pick(start(data),'a')
                self.assertNotIn('기준 범위 안 · 수치 대조',html(app))
                if extra.get('status')=='planned':
                    self.assertIn('class="ctd-test-plan"',html(app))
                    self.assertNotIn('class="vcc-record vcc-control-record"',html(app))
                else:
                    self.assertIn('비교 조건 확인',html(app))
                self.assertEqual(app.session_state['quality'],before)

    def test_global_motion_off_reaches_overview_and_detail(self):
        app=pick(start(motion=False),'a')
        output=html(app)
        self.assertFalse(payload(app)['animate'])
        self.assertIn('class="vcc-evidence-flow" data-animate="false"',output)
        self.assertIn('class="ctd-test-detail" data-animate="false"',output)
        self.assertNotIn('data-animate="true"',output)


if __name__=='__main__':
    unittest.main(verbosity=2)
