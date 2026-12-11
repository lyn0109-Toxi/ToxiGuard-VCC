"""Synthetic source-linking and narrative-scope checks; no customer fixtures."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ctd_dissolution_evidence import reported_similarity_factors
from ctd_overview import build_document_overview
from ctd_visuals import similarity_factor_overview


def row(number,text,page=1,table=2,merge=''):
    values=text.split('\t')
    grid=[{'column':i+1,'span':1,'vertical_merge':merge if i==len(values)-1 else ''} for i in range(len(values))]
    return {'text':text,'location':f'Page {page}, table {table}, row {number}',
            'source_ref':{'format':'pdf','page':page,'table':table,'row':number,'grid_cells':grid}}


def fixture():
    rows=[row(1,'Time (minutes)\t5\t15\t30\tF(2)'),
          row(2,'Reference\t20\t50\t80\t56',merge='restart'),
          row(3,'Formula A\t15\t45\t77\t',merge='continue')]
    return {'id':'s','document_id':'synthetic','document_name':'example.pdf','kind':'content','evidence_status':'body',
            'title':'Pharmaceutical Development','code':'3.2.P.2','source_units':rows,
            'text':'Comparison results of dissolution\n'+'\n'.join(r['text'] for r in rows)}


class DissolutionEvidenceChecks(unittest.TestCase):
    def test_two_series_vertical_merge_preserves_literal_pair_provenance(self):
        source=fixture();before=deepcopy(source)
        found=reported_similarity_factors([source])
        self.assertEqual(len(found),1)
        self.assertEqual((found[0]['value'],found[0]['comparison']),(56.0,'unassessed'))
        self.assertEqual(found[0]['pair_labels'],['Reference','Formula A'])
        self.assertEqual(found[0]['source_ref']['row'],2)
        self.assertEqual(len(found[0]['pair_source_refs']),2)
        self.assertEqual(source,before)

    def test_headers_do_not_cross_a_page_or_document(self):
        source=fixture();source['source_units'][1]['source_ref']['page']=2
        self.assertEqual(reported_similarity_factors([source]),[])
        header=fixture();data=deepcopy(header)
        header['source_units']=header['source_units'][:1]
        data.update(document_id='other',source_units=data['source_units'][1:])
        self.assertEqual(reported_similarity_factors([header,data]),[])

    def test_conflicting_or_shifted_columns_do_not_create_a_pair(self):
        for change in ('second_value','shifted','broken_merge'):
            source=fixture()
            if change=='second_value':source['source_units'][2]['text']+='72'
            if change=='shifted':source['source_units'][1]['source_ref']['grid_cells'][1]['column']=3
            if change=='broken_merge':source['source_units'][2]['source_ref']['grid_cells'][-1]['vertical_merge']=''
            self.assertEqual(reported_similarity_factors([source]),[],change)

    def test_prose_is_literal_and_not_a_bioequivalence_verdict(self):
        source=fixture();source['source_units']=[{'text':'Dissolution factor 2 was 68.', 'location':'Page 1','source_ref':{'format':'pdf','page':1}}]
        found=reported_similarity_factors([source])
        self.assertEqual([x['value'] for x in found],[68])
        overview=build_document_overview({'sections':[source]},[],{'quality':{}})
        equiv=next(c for c in overview['categories'] if c['key']=='equivalence')
        self.assertIn('68',equiv['summary'])
        self.assertIn('생동시험 결과로 전환하지 않습니다',equiv['summary'])

    def test_toc_truncated_and_unlabelled_numbers_do_not_become_factors(self):
        source=fixture();source['kind']='toc'
        self.assertEqual(reported_similarity_factors([source]),[])
        source=fixture();source['source_units'][1]['complete']=False
        self.assertEqual(reported_similarity_factors([source]),[])
        source=fixture();source['source_units']=[{'text':'Assay 68 and yield 99','source_ref':{}}]
        self.assertEqual(reported_similarity_factors([source]),[])

    def test_chart_escapes_source_labels_and_avoids_pass_fail_markers(self):
        found=reported_similarity_factors([fixture()]);found[0]['pair_labels']=['<script>','Reference']
        html=similarity_factor_overview(found)
        self.assertIn('&lt;script&gt;',html)
        self.assertNotIn('<script>',html)
        self.assertIn('56',html)
        self.assertIn('prefers-reduced-motion',html)
        self.assertNotIn('적합 판정',html)
        self.assertEqual(similarity_factor_overview([{**found[0],'value':float('nan')}]),'')

    def test_quality_background_is_not_a_stability_or_toxicology_study_result(self):
        source=fixture();source.update(title='Excipients',code='3.2.P.2.2.2',
            text='General excipient long-term stability and toxicity are discussed.')
        source['source_units']=[{'text':source['text'],'source_ref':{'format':'pdf','page':1}}]
        overview=build_document_overview({'sections':[source]},[],{'quality':{}})
        by={c['key']:c for c in overview['categories']}
        self.assertEqual(by['stability']['evidence_level'],'quality_narrative')
        self.assertIn('실측 결과는 아직 구조화되지 않았습니다',by['stability']['summary'])
        self.assertIn('제품의 전임상 시험 결과',by['nonclinical']['summary'])


if __name__=='__main__':unittest.main(verbosity=2)
