"""Synthetic source-preserving manufacturing extraction regressions."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pdf_semantic_manufacturing import extract_manufacturing_data
from ctd_development_composition import extract_development_compositions
from document_data_inventory import build_document_inventory
from validate_ctd_development_composition import fixture as development_fixture


def row(values, number, page=4, table=2, *, bounds=None):
    bounds = bounds or list(range(0, (len(values)+1)*100, 100))
    return {'text':'\t'.join(' '.join((value or '').splitlines()) for value in values),
            'location':f'Page {page}, table {table}, row {number}',
            'source_ref':{'format':'pdf','page':page,'table':table,'row':number},
            'source_cells':[{'column':i+1,'span':1,'text':value,
                             'bbox':[bounds[i],number*20,bounds[i+1],number*20+20]}
                            for i,value in enumerate(values)]}


def item(units, kind='table', *, doc='doc', topics=None):
    return {'document_id':doc,'document_name':'Synthetic.pdf','kind':kind,
            'page':units[0]['source_ref']['page'],'units':units,'topics':topics or ['manufacturing']}


def identity(page, product='Example 25 mg Tablet',version='3.2.P.2_1.0',doc='doc'):
    unit={'text':product+'\t'+version,'source_ref':{'format':'pdf','page':page}}
    return item([unit],'running_header',doc=doc)


def inventory(items, running=None):
    return {'items':items,'running_metadata':running or []}


class ManufacturingChecks(unittest.TestCase):
    def test_comparison_and_per_unit_and_batch_amounts_keep_distinct_bases(self):
        inputs=[item([row(['Formula','Ref.','#1'],1),row(['Example API','250mg','500mg'],2)]),
                item([row(['','Amount (mg)/Tablet','Content Ratio (%)','Function'],1,table=3),
                      row(['Example API','500','78.4','Drug substance'],2,table=3)]),
                item([row(['','Amount (kg)','Equipments','Remarks'],1,table=4),
                      row(['Example API','15.00','',''],2,table=4)])]
        result=extract_manufacturing_data(inventory(inputs))
        self.assertEqual(len(result['formulations']),5)
        self.assertEqual([r['value'] for r in result['formulations'][:2]],['250mg','500mg'])
        self.assertTrue(all(r['context']['amount_basis']=='formula_column_as_stated' for r in result['formulations'][:2]))
        final=next(r for r in result['formulations'] if r['value']=='500')
        self.assertEqual(final['context']['amount_basis'],'per_unit')
        charged=next(r for r in result['formula_sheets'] if r['value']=='15.00')
        self.assertEqual(charged['unit'],'kg')
        self.assertEqual(charged['context']['amount_basis'],'batch_input')
        self.assertEqual(charged['source_ref']['cell'],2)

    def test_ipc_preserves_blank_sample_literal_kb_and_missing_thickness_unit(self):
        rows=[row(['Test','Specifications','Sample','Time'],1),
              row(['Hardness','10 – 20 kb','','Every 1hr'],2),
              row(['Thickness','6.0 – 7.0','','Every 4 hrs'],3)]
        result=extract_manufacturing_data(inventory([item(rows)]))
        self.assertEqual(len(result['in_process_controls']),6)
        hardness=next(r for r in result['in_process_controls'] if r['entity']=='Hardness' and r['attribute']=='Specifications')
        self.assertEqual(hardness['unit'],'kb')
        blank=next(r for r in result['in_process_controls'] if r['entity']=='Hardness' and r['attribute']=='Sample')
        self.assertEqual(blank['value'],'')
        self.assertEqual(blank['status'],'source_blank')
        thickness=next(r for r in result['in_process_controls'] if r['entity']=='Thickness' and r['attribute']=='Specifications')
        self.assertEqual(thickness['unit'],'')
        self.assertEqual(thickness['status'],'candidate')
        self.assertTrue(thickness['verification']['required'])

    def test_adjacent_headerless_table_requires_same_identity_version_and_exact_bounds(self):
        first=item([row(['Test','Specifications','Sample','Time'],1,page=4),row(['Assay','95–105%','10','Every 20 min'],2,page=4)])
        second=item([row(['Hardness','10–20 kb','','Every 1hr'],1,page=5)])
        result=extract_manufacturing_data(inventory([first,second],[identity(4),identity(5)]))
        carried=[r for r in result['in_process_controls'] if r['source_ref']['page']==5]
        self.assertEqual(len(carried),3)
        self.assertEqual(carried[0]['context']['page_continuation']['header_page'],4)
        for running in [[identity(4),identity(5,version='3.2.P.2_2.0')],[identity(4)],[]]:
            rejected=extract_manufacturing_data(inventory([first,second],running))
            self.assertFalse(any(r['source_ref']['page']==5 for r in rejected['facts']))
        altered=deepcopy(second);altered['units'][0]['source_cells'][1]['bbox'][0]+=5
        rejected=extract_manufacturing_data(inventory([first,altered],[identity(4),identity(5)]))
        self.assertTrue(rejected['candidates'])
        self.assertFalse(any(r['source_ref']['page']==5 for r in rejected['in_process_controls']))

    def test_document_boundary_and_intervening_narrative_do_not_supply_headers(self):
        first=item([row(['Test','Specifications'],1),row(['Assay','95–105%'],2)])
        second=item([row(['Hardness','10–20 kb'],1,page=5)],doc='other')
        result=extract_manufacturing_data(inventory([first,second],[identity(4),identity(5,doc='other')]))
        self.assertFalse(any(r['document_id']=='other' for r in result['facts']))
        prose=item([{'text':'Another experiment follows.','source_ref':{'format':'pdf','page':5}}],'narrative')
        second['document_id']='doc'
        result=extract_manufacturing_data(inventory([first,prose,second],[identity(4),identity(5)]))
        self.assertFalse(any(r['source_ref']['page']==5 for r in result['finished_properties']))
        prose['page']=4;prose['units'][0]['source_ref']['page']=4
        result=extract_manufacturing_data(inventory([first,prose,second],[identity(4),identity(5)]))
        self.assertFalse(any(r['source_ref']['page']==5 for r in result['finished_properties']))

    def test_before_after_same_dash_and_multiline_conditions_are_not_expanded(self):
        rows=[row(['Manufacturing process','Before','After','In-process control','Equipment design and operating principles.'],1),
              row(['Mixing','Planetary Mixer\n20 min','High Speed Mixer\n3 min','-','Different'],2),
              row(['Coating','Hi-Coater','Auto-Coater','Average mass','Same'],3)]
        result=extract_manufacturing_data(inventory([item(rows)]))
        self.assertEqual(len(result['equipment_changes']),8)
        self.assertIn('Planetary Mixer\n20 min',[r['value'] for r in result['equipment_changes']])
        same=next(r for r in result['equipment_changes'] if r['value']=='Same')
        self.assertEqual(same['attribute'],'Equipment design and operating principles.')
        self.assertTrue(any(r['value']=='-' and r['status']=='source_dash' for r in result['equipment_changes']))

    def test_narrative_steps_inputs_and_figure_ocr_conditions_stay_separate(self):
        prose={'text':'Step 1. Dispensing\nExample API…….15.00kg\nStep 2. Drying\nDry for 15 hours at 50℃.','source_ref':{'format':'pdf','page':4}}
        figure={'text':'Kneading (220rpm,100sec)\nSizing (16 mm)','source_ref':{'format':'pdf','page':4,'figure':1,'ocr':True}}
        diagram=item([figure],'figure');diagram['caption']='Flow diagram'
        result=extract_manufacturing_data(inventory([item([prose],'narrative'),diagram]))
        self.assertEqual(len(result['manufacturing_steps']),2)
        self.assertEqual(result['formula_sheets'][0]['value'],'15.00kg')
        figures=[r for r in result['process_parameters'] if r['context']['source_kind']=='figure_ocr']
        self.assertEqual(len(figures),2)
        self.assertTrue(all(r['verification']['status']=='ocr_unverified' for r in figures))
        self.assertTrue(all(r['context']['stage']=='' for r in figures))
        self.assertIn('220rpm',figures[0]['value'])
        self.assertEqual(figures[0]['context']['measurements'][0]['unit'],'rpm')

    def test_source_cells_raw_newlines_and_source_blanks_are_immutable(self):
        rows=[row(['','Amount (kg)','Equipments','Remarks'],1),row(['Example binder','0.00','Preparation\ncontainer',''],2)]
        data=inventory([item(rows)])
        saved=deepcopy(data)
        first=extract_manufacturing_data(data)
        second=extract_manufacturing_data(data)
        self.assertEqual(data,saved)
        self.assertEqual(first,second)
        self.assertIn('0.00',[r['value'] for r in first['formula_sheets']])
        self.assertIn('Preparation\ncontainer',[r['value'] for r in first['formula_sheets']])

    def test_merged_cell_covering_multiple_declared_roles_remains_a_candidate(self):
        rows=[row(['Test','Specifications','Sample','Time'],1),row(['Assay','95% 10','Every 1hr'],2,bounds=[0,100,300,400])]
        result=extract_manufacturing_data(inventory([item(rows)]))
        self.assertFalse(result['in_process_controls'])
        self.assertEqual(len(result['candidates']),1)
        self.assertEqual(result['candidates'][0]['context']['source_cells'][1]['text'],'95% 10')

    def test_excipient_typical_properties_do_not_become_product_process_conditions(self):
        prose={'text':'Typical properties of Example binder\nCrosslinking at 70–90°C.\nMoisture 7.2%.','source_ref':{'format':'pdf','page':2}}
        result=extract_manufacturing_data(inventory([item([prose],'narrative',topics=['manufacturing','excipients'])]))
        self.assertFalse(result['process_parameters'])
        row_data=[row(['Example API','500','78.4','Drug substance'],1)]
        result=extract_manufacturing_data(inventory([item(row_data)]))
        self.assertFalse(result['formulations'])
        self.assertEqual(result['candidate_count'],1)
        self.assertEqual(result['candidates'][0]['context']['amount_basis'],'unassigned')

    def test_truncated_or_incomplete_units_never_supply_structured_values_or_headers(self):
        for marker in [{'truncated':True},{'complete':False}]:
            rows=[row(['','Amount (kg)','Equipments','Remarks'],1),row(['Example API','15.00','',''],2)]
            rows[1].update(marker)
            result=extract_manufacturing_data(inventory([item(rows)]))
            self.assertFalse(result['formula_sheets'])
            self.assertEqual(result['candidates'][0]['context']['candidate_reason'],'source_unit_truncated_or_incomplete')
            self.assertEqual(result['candidates'][0]['context']['source_cells'],[])
            rows=[row(['','Amount (kg)','Equipments','Remarks'],1),row(['Example API','15.00','',''],2)]
            rows[0].update(marker)
            self.assertFalse(extract_manufacturing_data(inventory([item(rows)]))['formula_sheets'])

    def test_vertically_merged_entity_label_requires_actual_covering_bbox(self):
        head=row(['Item','Pre-operation','Coating','Drying'],1,bounds=[0,200,300,400,500])
        first=row(['Injection Pressure','A','','100',''],2,bounds=[0,150,200,300,400,500])
        first['source_cells'][0]['bbox'][3]=80
        second=row(['','P','','60 – 80',''],3,bounds=[0,150,200,300,400,500])
        second['source_cells'][0]['bbox']=None
        result=extract_manufacturing_data(inventory([item([head,first,second])]))
        pressure=next(r for r in result['process_parameters'] if r['value']=='60 – 80')
        self.assertEqual(pressure['entity'],'Injection Pressure P')
        self.assertEqual(pressure['unit'],'')
        self.assertEqual(pressure['status'],'candidate')
        self.assertEqual(pressure['context']['merged_entity_refs'][0]['row'],2)

    def test_existing_final_formula_producer_is_reused_without_removing_candidates(self):
        sections=development_fixture()
        composition=extract_development_compositions(sections)
        inv=build_document_inventory([{'file_id':'example','name':'Synthetic development.pdf','result':{'status':'ok','units':sections[0]['source_units']}}])
        before=deepcopy((inv,composition))
        baseline=extract_manufacturing_data(inv)
        result=extract_manufacturing_data(inv,composition=composition)
        self.assertEqual((inv,composition),before)
        self.assertEqual(result['candidates'],baseline['candidates'])
        self.assertEqual(result['composition_projection']['adopted_components'],3)
        self.assertEqual(result['composition_projection']['projected_fields'],9)
        projected=[r for r in result['formulations'] if r['context'].get('projection')=='existing_composition']
        self.assertEqual(len(projected),9)
        self.assertEqual([r['value'] for r in projected[:3]],['25.0','50.0','Drug substance'])
        self.assertEqual([r['unit'] for r in projected[:3]],['mg/Tablet','%',''])
        self.assertEqual([r['source_ref']['cell'] for r in projected[:3]],[2,3,4])
        self.assertTrue(all(r['header_refs'][0]['source_ref']['page']==3 for r in projected))
        self.assertIn('formula_total_evidence',projected[0]['context'])
        self.assertIn('page_continuation_evidence',projected[0]['context'])

    def test_reused_composition_requires_current_document_cells_and_header(self):
        sections=development_fixture()
        composition=extract_development_compositions(sections)
        inv=build_document_inventory([{'file_id':'example','name':'Synthetic.pdf','result':{'status':'ok','units':sections[0]['source_units']}}])
        for change in ['document','value','header','basis','kind']:
            bad=deepcopy(composition[:1])
            if change=='document':bad[0]['document_id']='other'
            elif change=='value':bad[0]['amount_raw']='2500'
            elif change=='header':bad[0]['header_evidence']['text']='Missing quantity header'
            elif change=='basis':bad[0]['amount_basis']='batch_input'
            else:bad[0]['composition_context']='initial_formula'
            result=extract_manufacturing_data(inv,composition=bad)
            self.assertEqual(result['composition_projection']['adopted_components'],0,change)
            self.assertFalse(any(r['context'].get('projection') for r in result['formulations']),change)

    def test_duplicate_upstream_rows_and_ocr_holds_are_preserved_correctly(self):
        sections=development_fixture()
        composition=extract_development_compositions(sections)[:1]
        composition[0].update(source_verification='ocr_unverified',verification_required=True)
        inv=build_document_inventory([{'file_id':'example','name':'Synthetic.pdf','result':{'status':'ok','units':sections[0]['source_units']}}])
        result=extract_manufacturing_data(inv,composition=composition+deepcopy(composition))
        self.assertEqual(result['composition_projection']['adopted_components'],1)
        self.assertEqual(result['composition_projection']['projected_fields'],3)
        self.assertEqual(result['composition_projection']['reasons']['duplicate_source_component'],1)
        projected=[r for r in result['formulations'] if r['context'].get('projection')]
        self.assertTrue(all(r['verification']['status']=='ocr_unverified' and r['verification']['required'] for r in projected))


if __name__ == '__main__':
    unittest.main()
