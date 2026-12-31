"""Synthetic public-regulatory-source regressions; no product dossiers included."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from document_profile import classify_document
from ctd_review import build_ctd_review
from ctd_quality_insights import extract_quality_insights
from ctd_outcomes import build_ctd_outcomes
from ctd_digest import build_section_digest


def document(text, *, name='source.pdf', truncated=False):
    return {'file_id':name, 'name':name, 'result':{'status':'ok','truncated':truncated,'units':[
        {'text':text,'location':'Page 1','source_ref':{'format':'pdf','page':1,'text_mode':'layout'}}]}}


def label(presentations=1):
    text = 'SUMMARY OF PRODUCT CHARACTERISTICS\n'
    for strength, dose in [('10 mg/2 mg',10),('20 mg/2 mg',20)][:presentations]:
        text += f'''1. NAME OF THE MEDICINAL PRODUCT
Synthetic {strength} tablets
2. QUALITATIVE AND QUANTITATIVE COMPOSITION
Each tablet contains {dose} mg compoundalpha and 2 mg compoundbeta (as compoundbeta salt).
Excipient(s) with known effect:
Each tablet contains 90 mg sorbitol (E420).
3. PHARMACEUTICAL FORM
Tablet
4.1 Therapeutic indications
Treatment of a synthetic condition in adults.
4.2 Posology and method of administration
Maximum dose is 40 mg compoundalpha daily.
5.3 Preclinical safety data
A study used 80 mg/kg in rats.
6.1 List of excipients
Sorbitol (E420)
Magnesium stearate
6.3 Shelf life
3 years
6.4 Special precautions for storage
Store in the original package.
'''
    return document(text)


def assessment(text):
    return document('CHMP assessment report\n2.2. Quality aspects\nQuality review.\n2.2.3. Finished Medicinal Product\n'+text,name='assessment.pdf')


def analyse(doc):
    report=build_ctd_review([doc],'full')
    quality=extract_quality_insights(report,[])
    outcomes=build_ctd_outcomes(report,[],{'quality':quality})
    return report,quality,outcomes


class RegulatorySources(unittest.TestCase):
    def test_filename_and_mention_do_not_establish_smpc(self):
        for text in ['See summary of product characteristics.', 'SUMMARY OF PRODUCT CHARACTERISTICS\nAn isolated title.']:
            self.assertEqual(classify_document('SmPC.pdf', document(text)['result'])['family'],'unknown')

    def test_label_headings_do_not_become_ich_modules(self):
        report,_,_=analyse(label())
        self.assertEqual(report['documents'][0]['profile']['family'],'regulatory_label')
        self.assertFalse(report['ctd_checklist_applicable'])
        self.assertTrue(all(not s['code'] for s in report['sections']))
        section=next(s for s in report['sections'] if s.get('source_number')=='5.3')
        self.assertIn('Preclinical safety',build_section_digest(section,[],'ko')['title'])
        self.assertTrue(all(row['status']=='out_of_scope' for row in report['checklist']))

    def test_label_product_api_salt_and_excipients_are_source_scoped(self):
        _,quality,_=analyse(label())
        self.assertEqual(quality['identity']['product'][0]['value'],'Synthetic 10 mg/2 mg tablets')
        self.assertEqual([r['amount'] for r in quality['composition'] if r['function']=='Active ingredient'],['10 mg','2 mg'])
        self.assertIn('as compoundbeta salt',quality['identity']['ingredient'][1]['value'])
        self.assertEqual(len([r for r in quality['composition'] if r['function']=='Excipient']),2)
        self.assertFalse(any('80 mg' in r['amount'] or '40 mg' in r['amount'] for r in quality['composition']))
        self.assertTrue(all(r['source_ref']['page']==1 for r in quality['composition']))

    def test_multiple_presentations_retain_separate_compositions(self):
        _,quality,_=analyse(label(2))
        active=[r for r in quality['composition'] if r['function']=='Active ingredient']
        self.assertEqual(len(active),4)
        self.assertEqual({(r['strength'],r['amount']) for r in active if r['component']=='compoundalpha'},
                         {('Synthetic 10 mg/2 mg tablets','10 mg'),('Synthetic 20 mg/2 mg tablets','20 mg')})

    def test_wrapped_salt_name_is_preserved_and_unfinished_name_is_held(self):
        doc=label();doc['result']['units'][0]['text']=doc['result']['units'][0]['text'].replace('compoundbeta salt).','compoundbeta\nsalt).')
        _,quality,_=analyse(doc)
        self.assertIn('compoundbeta salt)',quality['identity']['ingredient'][1]['value'])
        self.assertEqual(quality['identity']['ingredient'][1]['source_ref']['line_join'],'same_page_wrapped_label_sentence')
        doc['result']['units'][0]['text']=doc['result']['units'][0]['text'].replace('\nsalt).','')
        _,quality,_=analyse(doc)
        self.assertEqual(quality['identity']['ingredient'],[])

    def test_shelf_field_on_next_line_is_a_claim_not_extrapolation(self):
        _,_,outcomes=analyse(label())
        claim=outcomes['shelf_life']['claims'][0]
        self.assertEqual((claim['months'],claim['claim_status'],claim['value_raw']),(36,'document_stated','3 years'))
        self.assertEqual(claim['source_document_kind'],'regulatory_label')
        self.assertEqual(claim['heading_context']['source_number'],'6.3')
        self.assertIsNone(outcomes['shelf_life']['observed_months'])
        self.assertEqual(outcomes['stability']['observations'],[])

    def test_duration_under_preclinical_heading_is_not_shelf_life(self):
        doc=label();doc['result']['units'][0]['text']=doc['result']['units'][0]['text'].replace('6.3 Shelf life\n3 years\n','')
        doc['result']['units'][0]['text']=doc['result']['units'][0]['text'].replace('A study used 80 mg/kg in rats.','A study lasted 3 years.')
        self.assertEqual(analyse(doc)[2]['shelf_life']['claims'],[])

    def test_assessment_test_mentions_are_not_limits_or_results(self):
        _,quality,outcomes=analyse(assessment('The product specifications include tests by validated methods for appearance, identification (HPLC, TLC),\nhardness, water content, dissolution, assay (HPLC), and microbiological quality.'))
        self.assertEqual(len(quality['controls']),7)
        self.assertTrue(all(r['entity']=='product' and r['comparison']=='unassessed' and not r['criterion'] and not r['result'] for r in quality['controls']))
        self.assertEqual(outcomes['quality']['summary']['within'],0)
        self.assertIn('HPLC, TLC',[r['method'] for r in quality['controls']])

    def test_assessment_storage_narrative_never_supplies_measured_months(self):
        _,_,outcomes=analyse(assessment('Stability of the product\nThree batches in commercial packaging were stored for up to 24 months at 25°C/60%RH and up to 6 months at 40°C/75%RH.'))
        self.assertEqual(outcomes['stability']['observations'],[])
        self.assertEqual(outcomes['stability']['series'],[])
        self.assertIsNone(outcomes['shelf_life']['observed_months'])
        self.assertTrue(any('25°C' in r['temperatures'] and '40°C' in r['temperatures'] for r in outcomes['stability']['conditions']))

    def test_additional_api_test_list_stops_before_stability_prose(self):
        doc=assessment('Placeholder')
        doc['result']['units'][0]['text']=('CHMP assessment report\n2.2. Quality aspects\nReview.\n2.2.2. Active substance\n'
            'Compoundalpha salt is tested according to specifications, limits and methods set in the respective Ph\n'
            'Eur monograph. The following parameters are additionally tested: heavy metals (Ph Eur), residual solvent,\n'
            'particle size (laser diffraction\nStability data for production batches stored for 60 months are presented.')
        _,quality,_=analyse(doc)
        self.assertEqual([r['test'] for r in quality['controls']],['heavy metals','residual solvent','particle size'])
        self.assertEqual(quality['controls'][-1]['method'],'')
        self.assertTrue(quality['controls'][-1]['method_text_incomplete'])
        self.assertTrue(all(r['analyte']=='Compoundalpha salt' for r in quality['controls']))

    def test_wrapped_development_goal_is_not_a_positive_be_result(self):
        _,_,outcomes=analyse(assessment('The product was developed to be\nbioequivalent to the corresponding individual tablets.\nBioequivalence was demonstrated in the submitted study.'))
        statements=outcomes['equivalence']['statements']
        self.assertEqual([r['reported_conclusion'] for r in statements],['unclear','positive'])
        self.assertEqual(outcomes['equivalence']['bioequivalence'],[])
        self.assertEqual(outcomes['equivalence']['similarity_factors'],[])

    def test_three_line_goal_is_held_and_clinical_tables_lose_quality_scope(self):
        source=assessment('The product was developed with the objective\nof providing a fixed-dose presentation which is\nbioequivalent to the corresponding individual tablets.\n'
                          '2.3. Non-clinical aspects\nTest|Specification|Result\nAssay|90-110%|99%\n'
                          '2.4. Clinical aspects\nTest|Specification|Result\nAssay|90-110%|99%')
        report,quality,outcomes=analyse(source)
        self.assertEqual(outcomes['equivalence']['statements'][0]['reported_conclusion'],'unclear')
        for section in report['sections']:
            if section.get('source_number') in {'2.3','2.4'}:
                self.assertNotIn('quality_scope',section)
        self.assertFalse(any(r['entity']=='product' for r in quality['controls']))

    def test_truncation_remains_visible_and_inputs_remain_unchanged(self):
        doc=label();doc['result']['truncated']=True;original=deepcopy(doc)
        report,quality,outcomes=analyse(doc)
        self.assertTrue(report['limited']);self.assertTrue(outcomes['limited'])
        self.assertIn('extraction_truncated',report['documents'][0]['limitations'])
        self.assertEqual(doc,original)


if __name__ == '__main__':
    # Include the primary-source crosswalk and numeric boundary checks in CI.
    from scripts.validate_regulatory_basis import RegulatoryBasis
    unittest.main()
