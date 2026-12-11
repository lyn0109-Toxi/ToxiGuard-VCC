"""Synthetic physical-grid dissolution semantics; no private source fixtures."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from pdf_semantic_dissolution import extract_pdf_dissolution


def table(specs,caption='',page=4,number=2):
    units=[]
    for rn,spec in enumerate(specs,1):
        cells=[];grid=[];values=[]
        for column,span,text,merge in spec:
            cells.append(dict(column=column,span=span,text=text,vertical_merge=merge,
                              bbox=None if merge=='continue' else [column*100,rn*20,(column+span)*100,(rn+1)*20]))
            grid.append(dict(column=column,span=span,vertical_merge=merge));values.append(text)
        units.append(dict(text='\t'.join(values),source_cells=cells,location=f'Page {page}, table {number}, row {rn}',
                          source_ref=dict(format='pdf',page=page,table=number,row=rn,grid_cells=grid)))
    return dict(kind='table',document_id='fixture-doc',document_name='Fixture.pdf',caption=caption,
                caption_source_ref=dict(format='pdf',page=page,bbox=[20,40,500,100]),units=units)


def flat(values):return [(i,1,value,'') for i,value in enumerate(values,1)]


def paired():
    return table([
        flat(['Time (minutes)','0','5','10','F(2)']),
        [(1,1,'Reference',''),(2,1,'0',''),(3,1,'97.0',''),(4,1,'98.0',''),(5,1,'67','restart')],
        [(1,1,'Formula A',''),(2,1,'0',''),(3,1,'',''),(4,1,'99.0',''),(5,1,'','continue')]],
        caption='Comparison of dissolution rate (%) in pH 4.0.')


class SemanticDissolutionChecks(unittest.TestCase):
    def test_pair_profile_retains_all_slots_zero_and_middle_blank(self):
        output=extract_pdf_dissolution(paired());points=output['dissolution_points']
        self.assertEqual(len(points),6)
        self.assertEqual([p['raw'] for p in points],['0','97.0','98.0','0','','99.0'])
        self.assertEqual([p['source_ref']['column'] for p in points],[2,3,4,2,3,4])
        self.assertEqual(points[0]['numeric_value'],0)
        self.assertEqual(points[-2]['time'],'5');self.assertIsNone(points[-2]['numeric_value'])
        self.assertTrue(all(p['unit']=='%' and p['medium']=='pH 4.0' for p in points))

    def test_reported_f2_is_one_pair_fact_and_never_computed_or_be_decision(self):
        output=extract_pdf_dissolution(paired());facts=output['similarity_factors']
        self.assertEqual(len(facts),1);self.assertEqual(facts[0]['raw'],'67')
        self.assertFalse(facts[0]['calculated']);self.assertEqual(facts[0]['comparison'],'unassessed')
        self.assertEqual(len(facts[0]['context']['paired_row_refs']),2)
        self.assertIsNone(facts[0]['context']['n']);self.assertIsNone(facts[0]['context']['regulatory_conclusion'])

    def test_unmerged_or_conflicting_f2_cells_do_not_assert_pair_scope(self):
        for raw,merge in [('',''),('71','')]:
            source=paired();source['units'][2]['source_cells'][-1].update(text=raw,vertical_merge=merge)
            output=extract_pdf_dissolution(source)
            self.assertEqual(output['similarity_factors'],[])
            self.assertIn('f2_pair_scope_not_proven_by_physical_merge',[i['reason'] for i in output['issues']])

    def test_four_medium_rows_keep_missing_final_and_internal_cells(self):
        source=table([flat(['Time (minute)','5','10','15']),flat(['pH 1.2','0','','92.9']),
                      flat(['pH 4.0','20.2','49.1','']),flat(['pH 6.8','0.8','6.7','10.3']),
                      flat(['Water','1.0','6.0','11.3'])],caption='Reference dissolution rate (%) screening')
        points=extract_pdf_dissolution(source)['dissolution_points']
        self.assertEqual(len(points),12)
        self.assertEqual([(p['medium'],p['time'],p['raw']) for p in points if p['raw']==''],[('pH 1.2','10',''),('pH 4.0','15','')])
        self.assertTrue(all(p['series']=='Reference' for p in points))

    def mean_table(self,caption='Comparison (DEV-01, Test drug) with (REF-02, Reference).'):
        return table([
            [(1,2,'','restart'),(3,3,'Average dissolution rate (%) (Average ± SD)','')],
            [(1,2,'','continue'),(3,1,'5 min',''),(4,1,'10 min',''),(5,1,'15 min','')],
            [(1,1,'pH\n1.2','restart'),(2,1,'Test',''),(3,1,'0±0',''),(4,1,'',''),(5,1,'98.2±0.4','')],
            [(1,1,'','continue'),(2,1,'Ref.',''),(3,1,'33.1±3.8',''),(4,1,'67.8±5.3',''),(5,1,'','')]],caption=caption)

    def test_two_header_mean_sd_uses_explicit_media_merge_and_caption_batches(self):
        output=extract_pdf_dissolution(self.mean_table());points=output['dissolution_points']
        self.assertEqual(len(points),6)
        self.assertEqual({p['medium'] for p in points},{'pH 1.2'})
        self.assertEqual([p['batch'] for p in points],['DEV-01']*3+['REF-02']*3)
        self.assertEqual((points[0]['mean'],points[0]['sd']),(0,0))
        self.assertIsNone(points[1]['mean']);self.assertIsNone(points[1]['sd'])
        self.assertEqual(points[1]['source_ref']['column'],4)
        self.assertEqual(points[0]['context']['unit_source_ref']['row'],1)
        self.assertEqual(points[0]['context']['unit_source_ref']['cell'],3)

    def test_plain_blank_medium_without_merge_is_not_inherited(self):
        source=self.mean_table();source['units'][3]['source_cells'][0]['vertical_merge']=''
        points=extract_pdf_dissolution(source)['dissolution_points']
        self.assertEqual([p['medium'] for p in points[3:]],['','',''])

    def test_batches_are_never_guessed_from_test_reference_labels(self):
        points=extract_pdf_dissolution(self.mean_table(caption='Comparison of two products'))['dissolution_points']
        self.assertTrue(all(p['batch']=='' for p in points))

    def test_unlabelled_plus_minus_is_not_promoted_to_sd(self):
        source=paired();source['units'][1]['source_cells'][1]['text']='0±0'
        point=extract_pdf_dissolution(source)['dissolution_points'][0]
        self.assertNotIn('mean',point);self.assertNotIn('sd',point)
        self.assertEqual(point['raw'],'0±0');self.assertIsNone(point['numeric_value'])

    def test_unrelated_coating_percentage_does_not_declare_dissolution_unit(self):
        source=paired();source['caption']='Coating amount 3% of total tablet. Dissolution in pH 4.0.'
        output=extract_pdf_dissolution(source)
        self.assertTrue(all(p['unit']=='' for p in output['dissolution_points']))
        self.assertIn('dissolution_unit_not_explicit_in_table_or_caption',[i['reason'] for i in output['issues']])

    def test_missing_physical_time_column_keeps_raw_row_instead_of_left_shift(self):
        source=paired();source['units'][2]['source_cells'].pop(2)
        output=extract_pdf_dissolution(source)
        self.assertEqual(len(output['dissolution_points']),3)
        issue=next(i for i in output['issues'] if i['reason']=='timepoint_grid_gap_or_merge')
        self.assertEqual(issue['raw_row'],source['units'][2])

    def test_namespace_and_duplicate_rows_cannot_cross_link_headers(self):
        for field,value in [('page',5),('table',3),('row',1)]:
            source=paired();source['units'][2]['source_ref'][field]=value
            output=extract_pdf_dissolution(source)
            self.assertEqual(output['dissolution_points'],[],field)
            self.assertEqual(output['issues'][0]['reason'],'table_geometry_unresolved')

    def test_cell_merge_metadata_can_fall_back_to_matching_grid_without_filling_unmarked_blanks(self):
        source=paired()
        for row in source['units']:
            for cell in row['source_cells']:cell.pop('vertical_merge')
        self.assertEqual(len(extract_pdf_dissolution(source)['similarity_factors']),1)

    def test_wrong_column_bbox_keeps_row_as_unresolved_instead_of_reassigning_value(self):
        source=paired();source['units'][2]['source_cells'][2]['bbox'][0]+=15
        output=extract_pdf_dissolution(source)
        self.assertEqual(len(output['dissolution_points']),3)
        self.assertIn('timepoint_column_bbox_mismatch',[i['reason'] for i in output['issues']])

    def test_legacy_tabs_and_inventory_rows_are_supported_without_mutation(self):
        source=paired();original=deepcopy(source)
        output=extract_pdf_dissolution({'items':[source]})
        self.assertEqual(source,original)
        for row in source['units']:row.pop('source_cells')
        legacy=extract_pdf_dissolution(source)
        self.assertEqual([p['raw'] for p in legacy['dissolution_points']],[p['raw'] for p in output['dissolution_points']])
        source['rows']=source.pop('units')
        for row in source['rows']:row['cells']=row.pop('text').split('\t')
        self.assertEqual(len(extract_pdf_dissolution(source)['dissolution_points']),6)

    def test_ocr_status_survives_and_all_numeric_comparisons_stay_unassessed(self):
        source=paired()
        for row in source['units']:row['source_ref'].update(ocr=True,verification='ocr_unverified')
        points=extract_pdf_dissolution(source)['dissolution_points']
        self.assertTrue(all(p['comparison']=='unassessed' and p['verification_required'] and p['source_verification']=='ocr_unverified' for p in points))

    def quality_table(self):
        source=table([
            [(1,1,'Test Items',''),(2,1,'Specifications',''),(3,2,'Result','')],
            [(1,1,'','continue'),(2,1,'','continue'),(3,1,'(DEV-1)',''),(4,1,'(REF-2)','')],
            flat(['Description\nColor\nForm','-\nWhite\nOblong tablet','White\nOblong\ntablet','White\nOblong\ntablet']),
            flat(['Dissolution','NLT 50%, 15 minutes\nNLT 70%, 60 minutes','78%\n98%','87%\n101%']),
            flat(['Assay','95–105%','97.9%','98.0%'])],caption='Comparison of fixture tablet batches.')
        layouts={3:{1:[('Description',100),('Color',125),('Form',155)],2:[('-',100),('White',125),('Oblong tablet',155)],
                    3:[('White',125),('Oblong',148),('tablet',162)],4:[('White',125),('Oblong',148),('tablet',162)]},
                 4:{1:[('Dissolution',223)],2:[('NLT 50%, 15 minutes',200),('NLT 70%, 60 minutes',240)],
                    3:[('78%',200),('98%',240)],4:[('87%',200),('101%',240)]}}
        for rn,columns in layouts.items():
            for cell in source['units'][rn-1]['source_cells']:
                col=cell['column'];cell['bbox']=[col*100,90 if rn==3 else 190,(col+1)*100,180 if rn==3 else 270]
                cell['lines']=[dict(text=text,bbox=[col*100+2,y-5,(col+1)*100-2,y+5]) for text,y in columns[col]]
        return source

    def test_quality_children_and_duration_results_require_line_bbox_alignment(self):
        rows=extract_pdf_dissolution(self.quality_table())['quality_controls']
        self.assertEqual(len(rows),10)
        self.assertEqual([r['raw'] for r in rows if r['test']=='Description · Form'],['Oblong\ntablet','Oblong\ntablet'])
        self.assertEqual([(r.get('time'),r['batch'],r['raw']) for r in rows if r['test']=='Dissolution'],
                         [('15','DEV-1','78%'),('15','REF-2','87%'),('60','DEV-1','98%'),('60','REF-2','101%')])
        self.assertTrue(all(r['comparison']=='unassessed' for r in rows))
        self.assertTrue(all(r['entity']=='drug_product' for r in rows))

    def test_quality_missing_or_unaligned_lines_retains_raw_group_without_guessing(self):
        for change in ['missing','outside']:
            source=self.quality_table()
            cell=source['units'][2]['source_cells'][2]
            if change=='missing':cell.pop('lines')
            else:cell['lines'][0]['bbox'][1:4:2]=[199,209]
            output=extract_pdf_dissolution(source)
            rows=[r for r in output['quality_controls'] if r['source_ref']['row']==3]
            self.assertEqual(len(rows),2)
            self.assertTrue(all(r['row_split_status']=='raw_multiline' for r in rows))
            self.assertEqual(rows[0]['raw'],'White\nOblong\ntablet')
            self.assertIn('quality_multiline_layout_unresolved',[i['reason'] for i in output['issues']])

    def test_quality_multivalue_criteria_without_explicit_times_are_not_split_by_order(self):
        source=self.quality_table()
        for line in source['units'][3]['source_cells'][1]['lines']:line['text']=line['text'].split(',')[0]
        output=extract_pdf_dissolution(source)
        rows=[r for r in output['quality_controls'] if r['test']=='Dissolution']
        self.assertEqual(len(rows),2);self.assertTrue(all('time' not in r for r in rows))
        self.assertTrue(all(r['row_split_status']=='raw_multiline' for r in rows))

    def test_unassigned_criterion_qualification_keeps_the_raw_group(self):
        source=self.quality_table()
        cell=source['units'][2]['source_cells'][1]
        cell['lines'].insert(1,dict(text='Special restriction',bbox=[202,106,298,114]))
        cell['text']='-\nSpecial restriction\nWhite\nOblong tablet'
        output=extract_pdf_dissolution(source)
        rows=[r for r in output['quality_controls'] if r['source_ref']['row']==3]
        self.assertEqual(len(rows),2)
        self.assertTrue(all(r['row_split_status']=='raw_multiline' for r in rows))
        self.assertIn('Special restriction',rows[0]['criterion'])


if __name__=='__main__':unittest.main(verbosity=2)
