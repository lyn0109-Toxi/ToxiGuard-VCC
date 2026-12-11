"""Complete source accounting, safe summaries and real dataframe selection."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from document_data_inventory import build_document_inventory
from document_data_inventory_ui import condition_candidates, figure_preview, table_frame, topic_summary
from ctd_overview import build_document_overview


def unit(text,page=1,**ref):
    return {'text':text,'location':f'Page {page}','source_ref':{'format':'pdf','page':page,**ref}}


def record(ident='fixture'):
    units=[unit('Synthetic Confidential Page:1 / 3'),unit('Contents\n3.2.P.2 ........ 2'),
           unit('PRIVATE ORIGINAL PARAGRAPH. Active Ingredients\nNoveric acid (NVA), a product of a Penicillium fungus, is described.\nNoverate Mofetil (NMF) is the semi-synthetic morpholinoethyl ester of NVA.\nExplicit condition 43μg/mL at pH 7.4.',2),
           unit('Component\tAmount\tResult',3,table=1,row=1,cells=[1,2,3]),
           unit('Starch\t0\t',3,table=1,row=2,cells=[1,2,3]),
           unit('Binder\t≤ 0.02\t-',3,table=1,row=3,cells=[1,2,3]),
           unit('Temperature 37°C; time 30 min',3,figure=1,text_mode='ocr_figure',ocr=True,verification='ocr_unverified'),
           unit('CTD-Module 3 – Body of Data / Drug Product',3)]
    return {'file_id':ident,'name':ident+'.txt','content':b'synthetic','result':{'status':'ok','units':units}}


def start(inventory=None):
    page=AppTest.from_string('''
import streamlit as st
from document_data_inventory_ui import render
render(st.session_state['inventory'],prefix='qa_inventory')
''',default_timeout=40)
    page.session_state['inventory']=inventory or build_document_inventory([record()])
    return clean(page)


def clean(page):
    page.run()
    assert not page.exception,[e.message for e in page.exception]
    return page


def grid(page):return next(f for f in page.dataframe if f.key and f.key.startswith('qa_inventory_table_'))


def choose(page,index):
    page.session_state[grid(page).key]={'selection':{'cells':[[index,'데이터 항목']]}}
    return clean(page)


class InventoryChecks(unittest.TestCase):
    def test_every_unit_accounted_and_headers_contents_footers_retained_separately(self):
        r=record();before=deepcopy(r);data=build_document_inventory([r])
        self.assertEqual(data['coverage']['source_units'],8)
        self.assertEqual(data['coverage']['accounted_units'],8)
        self.assertEqual(len(data['items']),3)
        self.assertEqual({i['kind'] for i in data['running_metadata']},{'running_header','running_footer','contents'})
        self.assertEqual(r,before)

    def test_source_table_cells_and_page_boundaries_remain_literal(self):
        r=record();r['result']['units'].append(unit('Other\t0\t',4,table=1,row=1,cells=[1,2,3]))
        data=build_document_inventory([r]);tables=[i for i in data['items'] if i['kind']=='table']
        self.assertEqual(len(tables),2)
        frame=table_frame(tables[0]);self.assertEqual(frame.iloc[1].tolist(),['Starch','0',''])
        self.assertEqual(frame.iloc[2].tolist(),['Binder','≤ 0.02','-'])
        self.assertEqual(tables[0]['units'][1]['source_ref']['cells'],[1,2,3])

    def test_origin_and_derivative_are_distinct_and_figure_ocr_requires_verification(self):
        data=build_document_inventory([record()])
        self.assertEqual({r['kind'] for r in data['origin_relationships']},{'origin','semisynthetic_relationship'})
        origin=next(r for r in data['origin_relationships'] if r['kind']=='origin')
        self.assertEqual(origin['entity'],'Noveric acid');self.assertEqual(origin['origin'],'Penicillium fungus')
        figure=next(i for i in data['items'] if i['kind']=='figure')
        self.assertTrue(figure['ocr_unverified']);self.assertEqual(figure['source_ref']['figure'],1)

    def test_summaries_exclude_raw_paragraphs_and_conditions_stay_literal_candidates(self):
        item=build_document_inventory([record()])['items'][0]
        self.assertNotIn('PRIVATE ORIGINAL',topic_summary(item))
        self.assertEqual(condition_candidates(item),['43μg/mL','pH 7.4'])

    def test_figure_preview_requires_same_document_and_explicit_pdf_coordinate_units(self):
        item=next(i for i in build_document_inventory([record()])['items'] if i['kind']=='figure')
        self.assertIsNone(figure_preview(item,[]))
        item['source_ref'].update(figure_bbox=[1,2,100,200],figure_bbox_units='upright_crop_image_pixels')
        self.assertIsNone(figure_preview(item,[record()]))
        item['source_ref']['figure_bbox_units']='pdf_points'
        self.assertIsNone(figure_preview(item,[record('different')]))
        self.assertIsNone(figure_preview(item,[record()]))  # non-PDF bytes: simple fallback

    def test_selection_keeps_raw_narrative_only_inside_closed_source_panels(self):
        page=choose(start(),0)
        self.assertIsNotNone(page.session_state['qa_inventory_selected_id'])
        self.assertTrue(any('PRIVATE ORIGINAL' in block.value for block in page.code))
        self.assertFalse(any('PRIVATE ORIGINAL' in element.value for element in page.markdown))
        self.assertTrue(all(not e.proto.expanded for e in page.expander))
        self.assertTrue(any('43μg/mL' in f.value.to_string() for f in page.dataframe))

    def test_table_selection_preserves_zero_empty_signs_and_coordinates(self):
        page=choose(start(),1)
        detail=page.dataframe[-1].value
        self.assertEqual(detail.iloc[1].tolist(),['Starch','0',''])
        self.assertEqual(detail.iloc[2].tolist(),['Binder','≤ 0.02','-'])
        self.assertEqual(page.session_state['qa_inventory_selected_unit_refs'][1]['row'],2)

    def test_filter_and_document_replacement_cannot_reuse_previous_row_position(self):
        page=choose(start(),1);old=grid(page).key
        next(q for q in page.text_input if q.key.startswith('qa_inventory_query_')).set_value('37°C');clean(page)
        self.assertNotEqual(grid(page).key,old);self.assertIsNone(page.session_state['qa_inventory_selected_id'])
        choose(page,0);page.session_state['inventory']=build_document_inventory([record('different')]);clean(page)
        self.assertIsNone(page.session_state['qa_inventory_selected_id'])
        self.assertNotEqual(grid(page).key,old)

    def test_related_origin_summary_does_not_cross_document_identity(self):
        data=build_document_inventory([record()]);report={'sections':[]}
        intelligence={'quality':{'identity':{'ingredient':[{'value':'Noverate Mofetil','document_id':'other'}]}}}
        item=build_document_overview(report,[],intelligence,document_data=data)['categories'][0]
        self.assertNotIn('Penicillium',item['summary'])
        intelligence['quality']['identity']['ingredient'][0]['document_id']='fixture'
        item=build_document_overview(report,[],intelligence,document_data=data)['categories'][0]
        self.assertIn('Noveric acid (NVA)',item['summary']);self.assertIn('제조·배치 출처와 구분',item['summary'])

    def test_ctd_first_catalog_stays_first_and_inventory_is_cached_and_exported(self):
        from ctd_review_ui import STATE_KEY
        page=AppTest.from_string('from ctd_review_ui import render\nrender()',default_timeout=40)
        page.session_state[STATE_KEY]=[record()];clean(page)
        self.assertEqual(page.tabs[0].label,'시험항목·기준')
        self.assertEqual(page.tabs[2].label,'전체 문서 데이터')
        cache=page.session_state['_ctd_analysis_cache']
        self.assertEqual(cache['document_data']['coverage']['accounted_units'],8)
        self.assertEqual(json.loads(cache['exports']['ko']['json'])['document_data']['coverage']['source_units'],8)


if __name__=='__main__':unittest.main(verbosity=2)
