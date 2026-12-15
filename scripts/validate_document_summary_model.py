"""Synthetic source/field/scope checks for substantive CTD/CTA summaries."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from document_summary_model import build_summary_details, MAX_VALUE, MAX_DETAILS
from ctd_overview import build_document_overview, overview_memo
from ctd_digest import build_section_digest


def section(sid,text,*,code='',title='General',doc='SYN-A',ref=None,**more):
    ref=ref or {'format':'pdf','page':2}
    return dict(id=sid,document_id=doc,document_name=doc+'.pdf',code=code,title=title,text=text,
                kind='content',evidence_status='body_located',location='Page 2',source_ref=ref,
                line_sources=[dict(text=t,location='Page 2, line '+str(i+1),source_ref=ref,complete=True) for i,t in enumerate(text.splitlines())],**more)


def record(sid,**more):
    return dict(section_id=sid,document_id='SYN-A',document_name='SYN-A.pdf',location='Page 2, table1 row2',source_ref={'page':2,'table':1,'row':2},**more)


class SummaryContent(unittest.TestCase):
    def details(self,sections,metrics=None,intelligence=None,clinical=None):
        return build_summary_details({'sections':sections},metrics or [],intelligence or {},clinical_documents=clinical or {'documents':[]})

    def test_quality_uses_criteria_methods_units_batches_without_inventing_results(self):
        s=section('quality','Specification',code='3.2.P.5.1')
        controls=[record('quality',test='Assay',criterion='95.0–105.0% of label claim',method='HPLC',result='98.7%',batch='SYN-B1',entity='product',unit='%',basis='label')]
        d=self.details([s],intelligence={'quality':{'controls':controls}})
        facts=d['categories']['quality']['details']
        self.assertEqual({f['kind'] for f in facts},{'criterion','method','reported_result'})
        observed=next(f for f in facts if f['kind']=='reported_result')
        self.assertEqual(observed['value'],'98.7%');self.assertIn('SYN-B1',observed['label'])
        self.assertEqual(observed['unit'],'%');self.assertEqual(observed['entity'],'product')
        self.assertEqual(observed['comparison'],'unassessed')
        self.assertTrue(all(f['source_ref']['table']==1 for f in facts))

    def test_assay_is_prioritized_over_many_appearance_rows(self):
        s=section('s','Specification')
        controls=[record('s',test='Description Color '+str(i),criterion='White') for i in range(8)]
        controls += [record('s',test='Assay',criterion='95–105%',result='99.4%',batch='SYN-B')]
        d=self.details([s],intelligence={'quality':{'controls':controls}})
        top=d['categories']['quality']['highlights']
        self.assertTrue(any('95–105%' in f['display_value'] and 'Assay' in f['label'] for f in top[:3]))
        self.assertTrue(any(f['kind']=='reported_result' and '99.4' in f['value'] for f in top[:3]))
        self.assertEqual(len(d['categories']['quality']['details']),10)

    def test_long_criterion_is_preserved_while_default_copy_is_compact(self):
        s=section('s','Specifications')
        value='Assay 95–105%; '+('Separate impurity limit 0.20%; '*35)+'Reference https://example.invalid/spec'
        d=self.details([s],intelligence={'quality':{'controls':[record('s',test='Assay',criterion=value)]}})
        f=d['categories']['quality']['details'][0]
        self.assertEqual(f['value'],value)
        self.assertLessEqual(len(f['display_value']),240)
        self.assertNotIn(value,f['text'])
        self.assertNotIn('Reference https:',f['display_value'])
        overview=build_document_overview({'sections':[s]},[],{'quality':{'controls':[record('s',test='Assay',criterion=value)]}},clinical_documents={'documents':[]})
        self.assertIn(value,overview_memo(overview))

    def test_overlong_field_reports_limit_and_keeps_source_without_truncating_value(self):
        s=section('s','Specifications')
        d=self.details([s],intelligence={'quality':{'controls':[record('s',test='Assay',criterion='X'*(MAX_VALUE+1))]}})
        f=d['categories']['quality']['details'][0]
        self.assertEqual(f['value'],'');self.assertTrue(f['value_omitted']);self.assertTrue(d['limited'])
        self.assertEqual(f['source_ref']['row'],2)

    def test_api_and_product_stability_periods_keep_scope_and_role(self):
        a=section('api','Long-term stability: 25°C / 60% RH for 60 months',code='3.2.S.7',title='Stability')
        b=section('dp','Long-term stability: 25°C / 60% RH for 24 months\nAccelerated stability: 40°C / 75% RH for 6 months',code='3.2.P.8',title='Stability')
        d=self.details([a,b]);facts=d['categories']['stability']['details']
        self.assertTrue(any(f['entity']=='substance' and '60 months' in f['value'] for f in facts))
        self.assertTrue(any(f['entity']=='product' and '24 months' in f['value'] for f in facts))
        self.assertEqual({f['entity'] for f in d['categories']['stability']['highlights']},{'product','substance'})
        self.assertFalse(any(f['statement_state']=='reported_result' for f in facts))

    def test_drug_code_does_not_become_weeks_or_days(self):
        s=section('stable','SYN-730 주사제 안정성\nABC-120 주\nLong-term: 5°C for 12 months',code='3.2.P.8',title='Stability')
        facts=self.details([s])['categories']['stability']['details']
        self.assertFalse(any('730' in f['value'] or '120' in f['value'] for f in facts))
        self.assertTrue(any('12 months' in f['value'] for f in facts))

    def test_ignition_temperature_and_general_process_temperature_are_not_storage(self):
        a=section('ignition','Stability discussed elsewhere\nIgnition temperature 600°C',title='Residue on ignition')
        b=section('general','Stability discussed elsewhere\nProcessing temperature 80°C')
        self.assertEqual(self.details([a,b])['categories']['stability']['details'],[])

    def test_ocr_observation_retains_timepoint_and_downgrades_comparison(self):
        s=section('stable','Long-term stability',code='3.2.P.8')
        m=record('stable',record_kind='timepoint_observation',test='Assay',result='99.3%',batch='SYN-B1',timepoint='T12M',comparison='within',unit='%',source_verification='ocr_unverified',context_evidence={'source_ref':{'ocr':True}})
        d=self.details([s],[m]);f=next(f for f in d['categories']['stability']['details'] if f['kind']=='stability_result')
        self.assertIn('T12M',f['label']);self.assertTrue(f['verification_required']);self.assertEqual(f['comparison'],'unassessed')

    def test_process_concepts_do_not_invent_a_sequence(self):
        s=section('process','Compression and granulation were compared for the 19.14 kg batch.',title='Manufacturing process')
        d=self.details([s]);f=next(f for f in d['categories']['other']['details'] if f['kind']=='manufacturing_process')
        self.assertNotIn('→',f['value']);self.assertEqual(f['order_basis'],'source_concepts_not_process_sequence')
        self.assertTrue(any(f['value']=='19.14 kg' for f in d['categories']['other']['details']))

    def test_physical_properties_have_quantitative_relationships(self):
        s=section('api','Solubility: 29 µg/mL (pH 6.9) and 3.15 mg/mL (pH 3.2).\npKa values of 5.6 and 8.5.',title='Active ingredients',code='3.2.P.2.1')
        facts=self.details([s])['categories']['product']['details']
        sol=next(f for f in facts if f['kind']=='solubility')
        self.assertIn('29 µg/mL (pH 6.9)',sol['value']);self.assertIn('3.15 mg/mL (pH 3.2)',sol['value'])
        self.assertEqual(sol['entity'],'substance');self.assertTrue(any(f['value']=='5.6 and 8.5' for f in facts))

    def test_wrapped_solubility_keeps_ph_and_never_emits_dangling_at(self):
        s=section('api','A fictional solubility example reads (29µg/mL at pH\n6.9); a second fictional condition reads (3.15mg/mL at pH 3.2).',title='Active ingredients')
        facts=self.details([s])['categories']['product']['details']
        sol=next(f for f in facts if f['kind']=='solubility')
        self.assertIn('29µg/mL at pH 6.9',sol['value']);self.assertIn('3.15mg/mL at pH 3.2',sol['value'])
        self.assertFalse(sol['value'].endswith('at'));self.assertTrue(sol['context_refs'])
        self.assertEqual(sol['value'].count('('),sol['value'].count(')'))

    def test_quality_highlights_cover_test_groups_and_exclude_merged_values(self):
        s=section('quality','Specification')
        controls=[record('quality',test='Assay',criterion='95–105%',result='99.4%',batch='SYN-B1'),record('quality',test='Assay',criterion='95–105%',result='100.2%',batch='SYN-B2'),record('quality',test='Fictional impurity R',criterion='≤0.5%',result='0.0%'),record('quality',test='Total impurities',criterion='≤1.0%',result='0.1%'),record('quality',test='Merged impurity row',criterion='≤1.0%',result='0.0 0.0 0.1'),record('quality',test='Dissolution',criterion='≥85% at 30 min',result='98.3%')]
        d=self.details([s],intelligence={'quality':{'controls':controls}})
        top=d['categories']['quality']['highlights']
        self.assertTrue(any('Dissolution' in f['label'] for f in top));self.assertTrue(any('Fictional impurity R' in f['label'] for f in top));self.assertTrue(any('Assay' in f['label'] for f in top))
        self.assertFalse(any(f['value']=='0.0 0.0 0.1' for f in top))
        self.assertTrue(any(f['value']=='0.0 0.0 0.1' for f in d['categories']['quality']['details']))

    def test_nonclinical_lists_and_study_sources_are_preserved(self):
        s=section('tox','Repeat dose toxicity',title='Toxicology')
        study=record('tox',study_id='SYN-T1',study_type='Repeat dose toxicity',species='Rat',doses=['1 mg/kg/day','3 mg/kg/day'],noael='1 mg/kg/day',findings=['Reversible change'],status='reported')
        facts=self.details([s],intelligence={'nonclinical':{'studies':[study]}})['categories']['nonclinical']['details']
        self.assertEqual(len([f for f in facts if f['kind']=='doses']),2)
        noael=next(f for f in facts if f['kind']=='noael');self.assertEqual(noael['study_id'],'SYN-T1')
        self.assertEqual(noael['statement_state'],'source_statement')

    def test_nonclinical_field_source_is_not_replaced_by_study_start_page(self):
        s=section('tox','Toxicology',title='Toxicology')
        study=record('tox',study_id='SYN-T1',noael='7 mg/kg/day',facts=[{'label':'noael','value':'7 mg/kg/day','location':'Page 9','source_ref':{'page':9}}])
        d=self.details([s],intelligence={'nonclinical':{'studies':[study]}})
        f=next(f for f in d['categories']['nonclinical']['details'] if f['kind']=='noael')
        self.assertEqual(f['source_ref'],{'page':9});self.assertEqual(f['location'],'Page 9')
        self.assertEqual(f['provenance_status'],'field_source')

    def test_cta_plan_and_document_metadata_do_not_become_stability_or_results(self):
        s=section('plan','Trial design',title='Clinical study plan')
        base=record('plan',id='syn-plan',key='sample_size',value='48 participants',label_ko='시험 대상자 수',label_en='Sample size',state='planned_as_stated')
        version=record('plan',id='syn-v',key='version',value='1.0',label_ko='문서 판본',label_en='Version')
        clinical={'documents':[{'study_plan':{'fields':[{'facts':[base]}]},'topics':[{'key':'handling','facts':[version]},{'key':'development','facts':[base]}]}]}
        d=self.details([s],clinical=clinical)
        f=d['categories']['other']['details'][0]
        self.assertEqual(f['statement_state'],'planned');self.assertEqual(f['kind'],'study_plan')
        self.assertEqual(d['categories']['stability']['details'],[])
        self.assertTrue(any(f['kind']=='version' for f in d['categories']['product']['details']))

    def test_same_plan_field_with_different_internal_ids_is_not_duplicated(self):
        s=section('plan','Trial design',title='Clinical study plan')
        base=record('plan',id='clinical_one',key='dose',value='15 mg',label_ko='투여량',label_en='Dose',state='planned_as_stated')
        plan={**base,'id':'plan_two'}
        clinical={'documents':[{'study_plan':{'fields':[{'facts':[plan]}]},'topics':[{'key':'development','facts':[base]}]}]}
        d=self.details([s],clinical=clinical)
        self.assertEqual(len(d['categories']['other']['details']),1)
        self.assertEqual(d['categories']['other']['details'][0]['statement_state'],'planned')

    def test_plan_header_unit_and_context_provenance_remain_available(self):
        s=section('plan','Study plan',title='Clinical study plan')
        fact=record('plan',id='plan_two',key='dose',value='2 mg/kg/day',label_ko='투여량',declared_unit='mg/kg/day',source_label='Dose (mg/kg/day)',context_refs=[{'source_ref':{'page':3,'table':1,'row':1}}])
        clinical={'documents':[{'study_plan':{'fields':[{'facts':[fact]}]}}]}
        f=self.details([s],clinical=clinical)['categories']['other']['details'][0]
        self.assertEqual(f['declared_unit'],'mg/kg/day');self.assertEqual(f['context_refs'][0]['source_ref']['row'],1)

    def test_toc_partial_rows_and_raw_sentences_are_excluded(self):
        s=section('toc','Dose: 9 mg',title='임상시험자자료집 목차')
        x=section('partial','Storage: 5°C');x['line_sources'][0]['complete']=False
        y=section('body','RAW_SOURCE_ONLY_UNIQUE This whole source paragraph must not be the summary.')
        d=self.details([s,x,y]);self.assertEqual(d['fact_count'],0)
        self.assertNotIn('RAW_SOURCE_ONLY_UNIQUE',json.dumps(d))
        self.assertTrue(all(f['status']=='not_identified_in_read_scope' for f in d['categories']['quality']['missing_fields']))

    def test_glossary_noael_definition_does_not_become_product_or_study_value(self):
        s=section('gloss','NOAEL: No Observed Adverse Effect Level, 무해용량',title='사용된 용어의 정의 및 약자')
        f=record('gloss',id='syn-definition',key='noael',value='No Observed Adverse Effect Level, 무해용량',label_ko='NOAEL 기재값')
        d=self.details([s],clinical={'documents':[{'topics':[{'key':'overview','facts':[f]}]}]})
        self.assertFalse(any(f['kind']=='noael' for c in d['categories'].values() for f in c['details']))

    def test_long_term_patient_treatment_is_not_stability(self):
        s=section('warning','자궁내막증 환자는 6개월을 초과하여 투여하지 않는다. 만일 장기에 걸친 투여가 필요한 경우 추가 확인한다.',title='시판 후 주의사항')
        d=self.details([s]);self.assertEqual(d['categories']['stability']['details'],[])

    def test_specific_safety_content_includes_restriction_not_only_topic_tags(self):
        s=section('warning','주의사항',title='시판 후 주의사항')
        value='자궁내막증 및 자궁근종 환자에게 6개월을 초과하여 투여하지 않는다. 장기간 투여가 필요한 경우 추가 검사가 필요하다.'
        f=record('warning',id='syn-warning',key='source_summary',value=value,label_ko='핵심 기재내용',state='document_statement',heading='시판 후 주의사항')
        d=self.details([s],clinical={'documents':[{'topics':[{'key':'safety','facts':[f]}]}]})
        self.assertEqual(d['categories']['stability']['details'],[])
        safety=d['categories']['safety']['details'][0]
        self.assertIn('6개월을 초과하여 투여하지 않는다',safety['display_value'])
        self.assertIn('자궁내막증',safety['display_value']);self.assertEqual(safety['value'],value)
        self.assertEqual(safety['statement_state'],'source_statement');self.assertEqual(safety['source_ref']['row'],2)

    def test_nonclinical_or_literature_safety_statement_keeps_attribution(self):
        s=section('warning','Safety',title='Safety precautions')
        f=record('warning',id='syn-animal',key='source_summary',value='Published literature reported adverse reactions in rats at 12 mg/kg/day.',label_en='Source statement',state='literature_or_citation')
        d=self.details([s],clinical={'documents':[{'topics':[{'key':'safety','facts':[f]}]}]})
        self.assertEqual(d['categories']['safety']['details'],[])
        f=d['categories']['nonclinical']['details'][0]
        self.assertEqual(f['statement_state'],'literature');self.assertEqual(f['population_context'],'nonclinical_as_stated')

    def test_multiple_documents_and_section_order_are_not_merged(self):
        a=section('s1','Shelf life: 24 months',doc='SYN-A',code='3.2.P.8')
        b=section('s2','Shelf life: 36 months',doc='SYN-B',code='3.2.P.8')
        d=self.details([a,b]);facts=d['categories']['stability']['details']
        self.assertEqual({f['document_id'] for f in facts},{'SYN-A','SYN-B'})
        self.assertEqual([r['section_id'] for r in d['section_summaries']],['s1','s2'])
        self.assertTrue(all(f['statement_state']=='document_stated' for f in facts))

    def test_overview_and_digest_expose_real_details_without_mutating_inputs(self):
        s=section('s','Column: C18, 150 × 4.6 mm\nFlow rate: 1.0 mL/min\nManufacturing process: Direct compression',title='Analytical method')
        report={'sections':[s]};before=deepcopy(report)
        overview=build_document_overview(report,[],{},clinical_documents={'documents':[]})
        q=next(x for x in overview['categories'] if x['key']=='quality')
        self.assertIn('C18',q['summary']);self.assertTrue(q['records']);self.assertTrue(q['details'])
        self.assertIn('C18',overview_memo(overview));self.assertIn('Page 2',overview_memo(overview))
        digest=build_section_digest(s,[]);self.assertIn('C18',digest['overview']);self.assertTrue(digest['substantive_facts'])
        self.assertEqual(report,before)


if __name__=='__main__':unittest.main(verbosity=2)
