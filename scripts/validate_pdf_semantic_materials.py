"""Generic material semantics: exact cells, scope and strict continuations."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from document_data_inventory import build_document_inventory
from pdf_semantic_materials import extract_material_data


def row(text,number,page=1,table=1,left=100,widths=(120,120),raw=None,ocr=False):
    values=text.split('\t');boxes=[];x=left
    for w in widths:boxes.append([x,100+number*20,x+w,120+number*20]);x+=w
    ref={'format':'pdf','page':page,'table':table,'row':number,'cells':list(range(1,len(values)+1)),
         'grid_cells':[{'column':i+1,'span':1,'vertical_merge':''} for i in range(len(values))],
         'cell_bboxes':boxes,'ocr':ocr,'cell_line_counts':[len(v.splitlines()) for v in (raw or values)]}
    unit={'text':text,'location':f'Page {page}, table {table}, row {number}','source_ref':ref}
    if raw is not None:
        unit['source_cells']=[{'column':i+1,'span':1,'raw_text':value,'bbox':boxes[i]} for i,value in enumerate(raw)]
    return unit


def unit(text,page=1):return {'text':text,'location':f'Page {page}','source_ref':{'format':'pdf','page':page}}


def header(page,version='1.0'):
    return [row(f'Synthetic Confidential Page:{page} / 9',1,page,table=10,widths=(240,)),
            row(f'Noverate (Nova) 80 mg Tablet\t3.2.P.2_{version}',2,page,table=10)]


def document(units,ident='doc'):
    return {'file_id':ident,'name':'unrelated-filename.pdf','result':{'status':'ok','units':units}}


def inspect(*docs):return extract_material_data(build_document_inventory(list(docs)))


def typical():
    return header(1)+[unit('Table A. Typical Properties of BetaBinder',1),
        row('Criteria\tBetaBinder',1),row('MW (kDa)\t987',2),row('Water Activity\t0',3)]+header(2)+[
        row('Glass transition temperature in °C (DSC)\t145',1,2),
        row('Particle size in μm X 10% X 50% X 90%\t11 22 33',2,2,raw=['Particle size in μm\nX\n10%\nX\n50%\nX\n90%','11\n22\n33']),
        row('Color (10% solution)\tBrighter than X2',3,2),
        row('Moisture absorption at saturation in %*\t14 (40 % rel. humidity, 21 °C) 29 (70 % rel. humidity, 21 °C)',4,2,raw=['Moisture absorption at saturation in %*','14 (40 % rel. humidity, 21 °C)\n29 (70 % rel. humidity, 21 °C)'])]


class MaterialSemantics(unittest.TestCase):
    def test_supplier_fields_follow_explicit_reordered_columns_and_keep_raw_newline(self):
        units=[row('Manufacturer\tFunction\tComponent\tGrade',1,widths=(100,100,100,100)),
               row('Supplier One\tBinder\tBeta Binder\tXP',2,widths=(100,100,100,100),raw=['Supplier\nOne','Binder','Beta Binder','XP'])]
        data=inspect(document(units));self.assertEqual(len(data['excipients']),1)
        item=data['excipients'][0];self.assertEqual(item['supplier'],'Supplier\nOne')
        self.assertEqual(item['specification_grade'],'XP');self.assertEqual(item['supplier_role'],'excipient_supplier')
        fact=next(f for f in data['facts'] if f['attribute']=='supplier')
        self.assertEqual(fact['source_ref']['cell'],1);self.assertEqual(fact['component_source_ref']['cell'],3)
        self.assertEqual(fact['context'],'product_component_declaration')
        self.assertIn('Supplier\nOne',fact['source_text'])

    def test_explicit_active_function_is_api_supplier_and_never_excipient_or_product_manufacturer(self):
        units=[row('Component\tGrade\tFunction\tManufacturer',1,widths=(100,100,100,100)),
               row('Synthetic active\tXP\tDrug substance\tAPI supplier',2,widths=(100,100,100,100))]
        data=inspect(document(units));self.assertEqual(data['excipients'],[])
        self.assertEqual(data['api_suppliers'][0]['supplier_role'],'input_api_supplier')
        self.assertTrue(all(f['entity_role']=='input_api' for f in data['facts']))

    def test_merged_or_shifted_supplier_columns_are_not_guessed(self):
        for mutation in ['merged','shifted','truncated']:
            units=[row('Component\tGrade\tFunction\tManufacturer',1,widths=(100,100,100,100)),row('Beta\tXP\tBinder\tSupplier',2,widths=(100,100,100,100))]
            if mutation=='merged':units[0]['source_ref']['grid_cells'][0]['span']=2
            elif mutation=='shifted':units[1]['source_ref']['cell_bboxes'][1][0]+=4
            else:units[1]['truncated']=True
            with self.subTest(mutation=mutation):self.assertEqual(inspect(document(units))['excipients'],[])

    def test_same_version_adjacent_page_geometry_connects_every_property_including_top_row(self):
        data=inspect(document(typical()));properties=data['properties']
        self.assertEqual(len(properties),9)
        self.assertEqual([f['value_raw'] for f in properties],['987','0','145','11','22','33','Brighter than X2','14 (40 % rel. humidity, 21 °C)','29 (70 % rel. humidity, 21 °C)'])
        glass=next(f for f in properties if f['value_raw']=='145')
        self.assertEqual(glass['source_ref']['page'],2);self.assertEqual(glass['header_source_ref']['page'],1)
        self.assertEqual(glass['entity'],'BetaBinder');self.assertEqual(glass['context'],'general_reference')
        self.assertEqual(glass['unit'],'°C');self.assertIn('continuation_evidence',glass)
        self.assertEqual(next(f for f in properties if f['value_raw']=='Brighter than X2')['unit'],'')

    def test_continuation_never_crosses_document_version_grid_or_intervening_text(self):
        for mutation in ['version','grid','text','document']:
            units=typical()
            if mutation=='version':next(u for u in units if u['text'].endswith('3.2.P.2_1.0') and u['source_ref']['page']==2)['text']='Noverate (Nova) 80 mg Tablet\t3.2.P.2_2.0'
            elif mutation=='grid':
                for u in units:
                    if u['source_ref'].get('page')==2 and u['source_ref'].get('table')==1:
                        for box in u['source_ref']['cell_bboxes']:box[0]+=5;box[2]+=5
                        for cell in u.get('source_cells',[]):cell['bbox'][0]+=5;cell['bbox'][2]+=5
            elif mutation=='text':units.insert(5,unit('A new independent material follows.',1))
            if mutation=='document':data=inspect(document([u for u in units if u['source_ref']['page']==1]),document([u for u in units if u['source_ref']['page']==2],'other'))
            else:data=inspect(document(units))
            with self.subTest(mutation=mutation):self.assertEqual(len(data['properties']),2)

    def test_caption_material_conflict_does_not_assign_properties_to_header_name(self):
        units=typical()[:5];units[2]['text']='Table A. Typical Properties of OtherMaterial'
        self.assertEqual(inspect(document(units))['properties'],[])

    def test_ocr_and_flattened_percentile_alignment_remain_unverified(self):
        units=typical()
        for u in units:
            if u.get('source_cells') and 'Particle size' in u['text']:
                del u['source_cells'];u['source_ref']['ocr']=True
        props=inspect(document(units))['properties']
        points=[f for f in props if 'Particle size' in f['attribute']]
        self.assertEqual(len(points),3);self.assertTrue(all(f['verification_required'] for f in points))
        self.assertTrue(all(f['comparison']=='unassessed' for f in points))
        self.assertEqual({f['source_verification'] for f in points},{'ocr_unverified'})

    def test_api_properties_keep_conditions_punctuation_and_repeated_sources(self):
        text='Noverate (NVR) is a pale crystalline powder. It is soluble in water (31μg/mL at pH\n6.2). The apparent partition coefficient in octanol/water is 117. The pKa values are 4.8 for the amine group and 9.1 for the phenolic group. 5 for the control group.'
        data=inspect(document([unit(text,3),unit(text,8)]));facts=data['api_physicochemical']
        self.assertEqual(len(facts),10)
        self.assertEqual([f['value_raw'] for f in facts if f['attribute']=='apparent_partition_coefficient'],['117','117'])
        self.assertEqual({f['source_ref']['page'] for f in facts},{3,8})
        self.assertTrue(all(f['context']=='general_reference' for f in facts))
        sol=next(f for f in facts if f['attribute']=='solubility');self.assertEqual(sol['conditions_raw'],['pH\n6.2'])
        self.assertFalse(any('control group' in f['attribute'] for f in facts))

    def test_existing_origin_relations_are_reused_without_mutation_or_supplier_inference(self):
        inventory={'origin_relationships':[{'kind':'origin','entity':'Related acid','origin':'Literal fungus','custom':'preserve'}],'items':[]}
        before=deepcopy(inventory);data=extract_material_data(inventory)
        self.assertEqual(data['relationships'],inventory['origin_relationships'])
        data['relationships'][0]['entity']='Changed';self.assertEqual(inventory,before)
        self.assertEqual(data['input_apis'],[]);self.assertEqual(data['excipients'],[])

    def test_dose_prose_and_typical_reference_do_not_become_api_or_product_manufacturer(self):
        text='Study dose 20 mg/kg. Material specifications discussed. pKa 5.2 for the amine group.'
        data=inspect(document([unit(text)]));self.assertEqual(data['api_physicochemical'],[])
        self.assertEqual(data['input_apis'],[])


if __name__=='__main__':unittest.main(verbosity=2)
