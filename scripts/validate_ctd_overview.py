"""Meaningful summary/category and sparse-formulation regressions; synthetic data."""
import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ctd_composition_tables import extract_composition_matrices
from ctd_overview import CATEGORIES, build_document_overview, overview_memo
from ctd_quality_insights import extract_quality_insights
from streamlit.testing.v1 import AppTest

ROOT=str(Path(__file__).resolve().parents[1])


def unit(row, cells, values, formulas=()):
    return {"text":"\t".join(values),"location":f"Sheet Formula, row {row}","source_ref":{"format":"xlsx","sheet":"Formula","row":row,"cells":cells,"formula_cells":list(formulas)}}


def section(key, title, text, code="", units=None):
    return {"id":key,"document_id":"a"*64,"document_name":"synthetic.txt","kind":"content","evidence_status":"body",
            "title":title,"code":code,"text":text,"location":"Page 1","source_ref":{"page":1},
            "source_units":units or [{"text":text,"location":"Page 1","source_ref":{"page":1}}]}


def matrix():
    rows=[unit(3,['B3','C3','E3','F3'],['Process','Component','5 mg','20 mg']),
          unit(4,['E4','F4'],['mg/T','mg/T']),
          unit(5,['B5','C5','E5','F5','H5'],['Blending','Synthetic filler','37.5','150','Supplier']),
          unit(6,['H6'],['Grade note']),
          unit(7,['C7','E7','F7'],['Synthetic active','5','20']),
          unit(8,['C8','E8','F8'],['Total','42.5','170'])]
    return section('formula','Formula', '\n'.join(r['text'] for r in rows), units=rows)


def fixture():
    sections=[matrix(),section('qc','Specifications','Assay specification and HPLC method','3.2.P.5.1'),
              section('equiv','Bioequivalence / comparative dissolution','Bioequivalence and comparative dissolution\npH 6.8; 900 mL; 50 rpm; 37℃'),
              section('stable','Long-term stability','Long-term stability\n25 ± 2℃ / 60 ± 5% RH\n12 months','3.2.P.8.3'),
              section('tox','Toxicology','Repeat dose toxicity'),section('safety','Warnings','Adverse reactions and precautions'),
              section('other','Manufacture','Manufacturing and packaging')]
    report={'sections':sections,'documents':[{'id':'a'*64,'name':'synthetic.txt'}],'composition':[]}
    quality=extract_quality_insights(report,[])
    quality['identity']={'product':[{'value':'Synthetic product'}],'ingredient':[{'value':'Explicit active'}]}
    quality['controls']=[{'test':'Assay','section_id':'qc','document_id':'a'*64,'location':'Page 1','source_ref':{'page':1}}]
    intelligence={'quality':quality,'nonclinical':{'studies':[{'study_type':'Repeat-dose study'}]},'resolution':{'issues':[]}}
    return report,intelligence


class OverviewChecks(unittest.TestCase):
    def test_verified_table_layout_links_ocr_candidates_without_inventing_ctd_heading(self):
        s=section('scan-results','Assay','Duration of Stab. (months)\tTO\t12 months')
        metric={'section_id':'scan-results','record_kind':'timepoint_observation',
                'table_layout':'pdf_stability_passport','test':'Assay of Example',
                'result':'99.2%','batch':'EXAMPLE-1','timepoint':'12 months',
                'source_ref':{'format':'pdf','page':1,'table':1,'row':7,'ocr':True}}
        overview=build_document_overview({'sections':[s]},[metric],{'quality':{}})
        item=next(c for c in overview['categories'] if c['key']=='stability')
        self.assertEqual(item['status'],'identified')
        self.assertIn('안정성 관련 자료',item['summary'])
        self.assertIn('99.2%',item['summary'])
        self.assertIn('EXAMPLE-1',item['summary'])
        self.assertIn('원문 대조',item['summary'])
        self.assertTrue(any(r.get('source_ref',{}).get('row')==7 for r in item['records']))
        self.assertNotIn('적합',item['summary'])

    def test_user_seven_categories_and_actual_content_are_visible(self):
        report,intelligence=fixture();overview=build_document_overview(report,[],intelligence)
        self.assertEqual([c['title'] for c in overview['categories']],['제품정보','품질관리','의약품동등성','안정성','전임상','부작용 및 주의사항','기타'])
        by={c['key']:c for c in overview['categories']}
        self.assertIn('Synthetic filler',by['product']['summary']);self.assertIn('5 mg 제품',by['product']['summary'])
        self.assertIn('Assay',by['quality']['summary']);self.assertIn('pH 6.8',by['equivalence']['summary'])
        self.assertIn('25 ± 2℃',by['stability']['summary']);self.assertIn('Repeat-dose study',by['nonclinical']['summary'])
        self.assertEqual(overview['review_status'],'unconfirmed');self.assertNotIn('Pass',overview_memo(overview))

    def test_sparse_coordinates_keep_strength_unit_source_and_unknown_role(self):
        original=matrix();before=copy.deepcopy(original);rows=extract_composition_matrices([original])
        self.assertEqual(len(rows),4);self.assertEqual(rows[0]['amount'],'37.5 mg/T');self.assertEqual(rows[0]['strength'],'5 mg')
        self.assertEqual(rows[1]['amount'],'150 mg/T');self.assertEqual(rows[1]['source_ref']['cell'],'F5')
        self.assertEqual(rows[0]['header_evidence']['unit_cell'],'E4');self.assertTrue(all(r['function']=='' for r in rows))
        self.assertFalse(any(r['component']=='Total' for r in rows));self.assertEqual(original,before)

    def test_roleless_matrix_does_not_identify_an_active_ingredient(self):
        report,intelligence=fixture()
        quality=extract_quality_insights(report,[])
        self.assertEqual(len(quality['composition']),4)
        self.assertFalse(any(c.get('identity_context')=='active_composition' for c in quality['identity'].get('ingredient',[])))

    def test_unit_and_coordinate_ambiguity_do_not_shift_amounts(self):
        s=matrix();s['source_units'][1]['text']='mg/T'
        self.assertEqual(extract_composition_matrices([s]),[])
        s=matrix();s['source_units'][2]['source_ref']['cells']=['B5','C5','F5']
        rows=extract_composition_matrices([s]);self.assertEqual(len(rows),2)
        self.assertTrue(all(r['component']=='Synthetic active' for r in rows))

    def test_formula_cache_is_preserved_as_unconfirmed_cache(self):
        s=matrix();s['source_units'][2]['source_ref']['formula_cells']=['F5']
        rows=extract_composition_matrices([s]);self.assertEqual(rows[1]['evidence_status'],'formula_cache')
        self.assertEqual(rows[1]['amount_raw'],'150')

    def test_general_processing_temperature_is_not_a_stability_condition(self):
        s=section('mixed','General','Stability is discussed elsewhere\nProcessing temperature 80℃')
        o=build_document_overview({'sections':[s]},[],{'quality':{}})
        item=next(c for c in o['categories'] if c['key']=='stability')
        self.assertNotIn('80',item['summary']);self.assertEqual(item['records'],[])

    def test_missing_category_is_unidentified_not_missing_submission(self):
        o=build_document_overview({'sections':[]},[],{'quality':{}})
        self.assertTrue(all(c['status']=='not_identified' for c in o['categories']))
        self.assertTrue(all('미제출을 뜻하지 않습니다' in c['summary'] for c in o['categories']))

    def test_ordinary_dissolution_does_not_become_comparative_or_bioequivalence(self):
        s=section('diss','Dissolution','Dissolution test pH 6.8')
        o=build_document_overview({'sections':[s]},[],{'quality':{}})
        item=next(c for c in o['categories'] if c['key']=='equivalence')
        self.assertEqual(item['identified_subgroups'],[])
        self.assertEqual(item['status'],'not_identified')
        quality=next(c for c in o['categories'] if c['key']=='quality')
        self.assertIn('pH 6.8',quality['summary'])

    def test_ui_escapes_source_and_keeps_details_closed(self):
        report,intelligence=fixture();overview=build_document_overview(report,[],intelligence)
        overview['title']='<script>unsafe()</script>'
        script=f'''import sys\nsys.path.insert(0,{ROOT!r})\nfrom ctd_review_ui import _overview\n_overview({report!r},[],"ko",{overview!r})'''
        page=AppTest.from_string(script).run(timeout=30)
        self.assertFalse(page.exception,[e.message for e in page.exception])
        html='\n'.join(x.proto.body for x in page.get('html'))
        self.assertIn('&lt;script&gt;',html);self.assertNotIn('<script>',html)
        self.assertIn('문서 핵심 요약 7개 항목',html)
        self.assertFalse(next(x for x in page.expander if x.label=='항목별 세부 요약·근거 위치').proto.expanded)
        linked=next(x for x in page.selectbox if x.key.startswith('ctd_overview_source_product_'))
        self.assertIn('Sheet Formula, row 5',linked.options[0])
        page.selectbox(key='ctd_overview_category').set_value('stability').run()
        self.assertFalse(page.exception);self.assertIn('25 ± 2℃',' '.join(x.proto.body for x in page.get('html')))
        self.assertTrue(any(x.label=='핵심 요약 받기' for x in page.get('download_button')))


if __name__=='__main__':
    unittest.main(verbosity=2)
