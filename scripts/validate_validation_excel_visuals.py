"""Synthetic workbook reading, independent regression and compact UI checks."""
from copy import deepcopy
from pathlib import Path
from io import BytesIO
import base64
import json
import math
import re
import sys
import unittest
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as ET

from streamlit.testing.v1 import AppTest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'scripts'))
import validation_excel_import as excel
from validation_excel_visuals import STYLE, overview_html, regression_chart_html, regression_metrics_html, source_status_html
from validate_validation_excel_import import xlsx


def cell(value, coordinate, *, kind=None, **extra):
    kind=kind or ('blank' if value is None else 'number' if isinstance(value,(int,float)) and not isinstance(value,bool) else 'text')
    return {'coordinate':coordinate,'kind':kind,'raw':value,'number_format':'General','formula':None,'cached':None,'cache_status':'',**extra}


def fixture(blank=False, sets=1):
    data=[[None]*9 for _ in range(2+5*sets)]
    data[0][1]='Concentration unit';data[0][2]='mg/mL'
    data[1][2]='Measurement';data[1][3:6]=['L1','L2','L3'];data[1][6:9]=['Slope','Intercept','R²']
    for i in range(sets):
        r=2+5*i;data[r][1]='Calibration '+str(i+1);data[r][2]='Theoretical concentration'
        data[r][3:6]=[1,2,3] if not blank else [None]*3
        data[r+1][2]='Corrected concentration';data[r+1][3:6]=[1,2,3] if not blank else [None]*3
        data[r+2][2]='Peak area';data[r+2][3:6]=[3+i,5+i,7+i] if not blank else [None]*3
    rows=[[cell(v,f'{excel.column_letter(j+1)}{i+1}') for j,v in enumerate(row)] for i,row in enumerate(data)]
    for i in range(sets):
        r=2+5*i
        for j,value in zip((6,7,8),(2,1+i,1)):
            rows[r][j]=cell('=SOURCE_FORMULA()',f'{excel.column_letter(j+1)}{r+1}',kind='formula',formula='=SOURCE_FORMULA()',cached=None if blank else value,cache_status='no_cache' if blank else 'cache_snapshot_unverified')
    return {'filename':'Synthetic.xlsx','sha256':'a'*64,'sheets':[{'name':'Calibration','max_row':len(rows),'max_column':9,'rows':rows}]}


def series(workbook):return excel.build_validation_review(workbook)['sheets'][0]['series'][0]


def svg_asset(output):
    match=re.search(r'src="data:image/svg\+xml;base64,([A-Za-z0-9+/=]+)"',output)
    if not match:raise AssertionError('Expected sanitizer-safe SVG image asset')
    decoded=base64.b64decode(match.group(1),validate=True).decode('utf-8')
    root=ET.fromstring(decoded)
    for node in root.iter():
        for key,value in node.attrib.items():
            if key in {'cx','cy','x','y','r','width','height','viewBox','d','pathLength'}:
                if re.search(r'(?<![A-Za-z])(?:nan|[-+]?inf)(?![A-Za-z])',value,re.I):
                    raise AssertionError('Non-finite SVG geometry')
                if any(not math.isfinite(float(number)) for number in re.findall(r'[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?',value)):
                    raise AssertionError('Non-finite SVG geometry')
    return decoded


class ValidationWorkbookReading(unittest.TestCase):
    def test_dimensions_omitted_by_producer_are_derived_from_actual_cells(self):
        blob=xlsx([['Item','Result','Unit'],['Synthetic',0,'%']]);out=BytesIO()
        with ZipFile(BytesIO(blob)) as source,ZipFile(out,'w',ZIP_DEFLATED) as target:
            for item in source.infolist():
                raw=source.read(item)
                if item.filename=='xl/worksheets/sheet1.xml':
                    root=ET.fromstring(raw);ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                    dimension=root.find(ns+'dimension');root.remove(dimension);raw=ET.tostring(root)
                target.writestr(item.filename,raw)
        sheet=excel.read_workbook(out.getvalue(),'synthetic.xlsx')['sheets'][0]
        self.assertEqual((sheet['max_row'],sheet['max_column']),(2,3))
        self.assertEqual(sheet['rows'][1][1]['raw'],0)

    def test_regression_uses_corrected_not_theoretical_concentration(self):
        source=fixture();source['sheets'][0]['rows'][2][3:6]=[cell(v,f'{excel.column_letter(j+4)}3') for j,v in enumerate((100,200,300))]
        result=series(source)
        self.assertEqual(result['regression']['slope'],2)
        self.assertEqual(result['regression']['intercept'],1)
        self.assertEqual(result['points'][0]['x_source']['coordinate'],'D4')
        self.assertEqual(result['x_unit'],'mg/mL')

    def test_underdeclared_dimensions_do_not_truncate_actual_source_cells(self):
        blob=xlsx([['Item','Result','Unit'],['Synthetic',0,'%']]);out=BytesIO()
        with ZipFile(BytesIO(blob)) as source,ZipFile(out,'w',ZIP_DEFLATED) as target:
            for item in source.infolist():
                raw=source.read(item)
                if item.filename=='xl/worksheets/sheet1.xml':
                    root=ET.fromstring(raw);ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                    root.find(ns+'dimension').set('ref','A1:A1');raw=ET.tostring(root)
                target.writestr(item.filename,raw)
        sheet=excel.read_workbook(out.getvalue(),'synthetic.xlsx')['sheets'][0]
        self.assertEqual((sheet['max_row'],sheet['max_column']),(2,3));self.assertEqual(sheet['rows'][1][1]['raw'],0)

    def test_dimensionless_blank_rows_are_rectangular_and_keep_expected_levels(self):
        blob=xlsx([[None,None,None,'L1','L2','L3'],[None,None,'Corrected concentration'],[None,None,'Peak area']]);out=BytesIO()
        with ZipFile(BytesIO(blob)) as source,ZipFile(out,'w',ZIP_DEFLATED) as target:
            for item in source.infolist():
                raw=source.read(item)
                if item.filename=='xl/worksheets/sheet1.xml':
                    root=ET.fromstring(raw);ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                    root.remove(root.find(ns+'dimension'));raw=ET.tostring(root)
                target.writestr(item.filename,raw)
        book=excel.read_workbook(out.getvalue(),'synthetic.xlsx')
        self.assertEqual([len(r) for r in book['sheets'][0]['rows']],[6,6,6])
        result=excel.build_validation_review(book);self.assertEqual((result['expected_points'],result['usable_points']),(3,0))

    def test_oversized_sparse_extent_is_rejected_before_dense_padding(self):
        blob=xlsx([['Synthetic']]);out=BytesIO()
        with ZipFile(BytesIO(blob)) as source,ZipFile(out,'w',ZIP_DEFLATED) as target:
            for item in source.infolist():
                raw=source.read(item)
                if item.filename=='xl/worksheets/sheet1.xml':
                    root=ET.fromstring(raw);ns='{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
                    root.remove(root.find(ns+'dimension'));sheetdata=root.find(ns+'sheetData')
                    first=sheetdata.find(ns+'row');ET.SubElement(first,ns+'c',{'r':'BL1'})
                    row=ET.SubElement(sheetdata,ns+'row',{'r':'2000'});ET.SubElement(row,ns+'c',{'r':'A2000'})
                    raw=ET.tostring(root)
                target.writestr(item.filename,raw)
        with self.assertRaises(excel.ExcelImportError):excel.read_workbook(out.getvalue(),'synthetic.xlsx')

    def test_source_caches_are_comparisons_not_regression_inputs(self):
        source=fixture();source['sheets'][0]['rows'][2][6]['cached']=999
        result=series(source)
        self.assertEqual(result['regression']['slope'],2)
        self.assertFalse(result['source_metrics'][0]['independent_calculation_matches_snapshot'])
        self.assertEqual(result['source_metrics'][0]['role'],'formula_cache_unverified')

    def test_intervening_actual_concentration_is_not_joined_to_the_first_x(self):
        source=fixture();rows=source['sheets'][0]['rows']
        rows[4][2]=cell('Corrected concentration','C5');rows[4][3:6]=[cell(v,f'{excel.column_letter(i+4)}5') for i,v in enumerate((10,20,30))]
        rows[5][2]=cell('Peak area','C6');rows[5][3:6]=[cell(v,f'{excel.column_letter(i+4)}6') for i,v in enumerate((21,41,61))]
        result=excel.build_validation_review(source)
        self.assertEqual(result['series_count'],1);self.assertEqual(result['sheets'][0]['series'][0]['regression']['slope'],2)
        self.assertEqual(result['detection_holds'][0]['reason'],'intervening_concentration_row')

    def test_multiple_response_rows_are_held_as_ambiguous(self):
        source=fixture();source['sheets'][0]['rows'][5][2]=cell('Peak area','C6')
        result=excel.build_validation_review(source)
        self.assertEqual(result['series_count'],0);self.assertEqual(result['detection_holds'][0]['reason'],'ambiguous_response_rows')

    def test_dense_x_y_label_rows_do_not_amplify_into_overlapping_blocks(self):
        source=fixture();source['sheets'][0]['rows']=[
            [cell('Corrected concentration',f'{excel.column_letter(i+1)}1') for i in range(64)],
            [cell('Peak area',f'{excel.column_letter(i+1)}2') for i in range(64)]]
        result=excel.build_validation_review(source)
        self.assertEqual((result['series_count'],result['expected_points']),(0,0))
        self.assertEqual(len(result['detection_holds']),2)
        self.assertEqual(result['coverage_status'],'held_blocks')

    def test_multiple_response_labels_in_one_row_hold_the_block(self):
        source=fixture();source['sheets'][0]['rows'][4][6]=cell('Response','G5')
        result=excel.build_validation_review(source)
        self.assertEqual(result['series_count'],0)
        self.assertEqual(result['detection_holds'][0]['reason'],'multiple_response_labels_in_row')

    def test_global_series_limit_discards_partial_review_before_next_allocation(self):
        with patch.object(excel,'MAX_REVIEW_SERIES',2):
            result=excel.build_validation_review(fixture(sets=3))
        self.assertEqual((result['series_count'],result['expected_points']),(0,0))
        self.assertEqual(result['coverage_status'],'resource_limit_exceeded')
        hold=result['detection_holds'][-1]
        self.assertTrue(hold['partial_results_discarded']);self.assertEqual(hold['discarded_series'],2)
        self.assertEqual(hold['source']['coordinate'],'C14')

    def test_global_point_limit_spans_sheets_and_discards_partial_review(self):
        source=fixture(sets=2);other=deepcopy(source['sheets'][0]);other['name']='Other';source['sheets'].append(other)
        with patch.object(excel,'MAX_REVIEW_POINT_SLOTS',8):
            result=excel.build_validation_review(source)
        self.assertEqual((result['series_count'],result['expected_points']),(0,0))
        hold=result['detection_holds'][-1]
        self.assertEqual(hold['discarded_point_slots'],6);self.assertEqual(hold['source']['sheet'],'Other')

    def test_all_blank_calibration_sets_remain_expected_without_fake_zeroes(self):
        result=excel.build_validation_review(fixture(blank=True,sets=3))
        self.assertEqual((result['series_count'],result['expected_points'],result['usable_points']),(3,9,0))
        self.assertTrue(all(s['regression']['slope'] is None for s in result['sheets'][0]['series']))
        self.assertTrue(all(p['x'] is None and p['y'] is None for s in result['sheets'][0]['series'] for p in s['points']))

    def test_each_repeat_uses_its_own_source_rows_and_cache(self):
        result=excel.build_validation_review(fixture(sets=3))
        groups=result['sheets'][0]['series']
        self.assertEqual([s['regression']['intercept'] for s in groups],[1,2,3])
        self.assertEqual([s['points'][0]['x_source']['coordinate'] for s in groups],['D4','D9','D14'])
        self.assertTrue(all(len(s['source_metrics'])==3 for s in groups))

    def test_formula_inputs_are_held_even_with_a_numeric_cache(self):
        source=fixture();source['sheets'][0]['rows'][3][3]=cell('=D3','D4',kind='formula',formula='=D3',cached=1,cache_status='cache_snapshot_unverified')
        result=series(source)
        self.assertEqual(result['regression']['n'],2)
        self.assertIsNone(result['points'][0]['x'])
        self.assertIn('formula_input_not_executed',result['points'][0]['hold_reasons'])

    def test_real_zero_stays_numeric_while_nd_and_numeric_text_are_held(self):
        source=fixture();source['sheets'][0]['rows'][3][3]['raw']=0
        self.assertTrue(series(source)['points'][0]['usable'])
        for value in ('ND','0'):
            source['sheets'][0]['rows'][3][3]=cell(value,'D4')
            self.assertFalse(series(source)['points'][0]['usable'])

    def test_percent_formatted_input_requires_a_declared_basis(self):
        source=fixture();source['sheets'][0]['rows'][3][3]['number_format']='0.0%'
        result=series(source)
        self.assertIn('percent_basis_not_selected',result['points'][0]['hold_reasons'])
        self.assertEqual(result['points'][0]['x_source']['raw'],1)

    def test_merged_input_is_not_filled_from_its_anchor(self):
        source=fixture();source['sheets'][0]['rows'][3][3]['merged_range']='D4:E4'
        self.assertIn('merged_input',series(source)['points'][0]['hold_reasons'])

    def test_constant_x_and_constant_y_are_not_plausible_r2_values(self):
        source=fixture()
        for c in source['sheets'][0]['rows'][3][3:6]:c['raw']=1
        self.assertEqual(series(source)['regression']['status'],'constant_x')
        source=fixture()
        for c in source['sheets'][0]['rows'][4][3:6]:c['raw']=1
        result=series(source)['regression']
        self.assertEqual(result['status'],'constant_y_r2_undefined');self.assertIsNone(result['r2'])

    def test_large_finite_numbers_do_not_crash_or_emit_invalid_svg(self):
        source=fixture()
        for c,v in zip(source['sheets'][0]['rows'][3][3:6],(-1e308,0,1e308)):c['raw']=v
        result=series(source)
        self.assertEqual(result['regression']['status'],'numeric_range_unavailable')
        output=regression_chart_html(result)
        if 'data:image/svg+xml;' in output:output=svg_asset(output)
        self.assertNotIn('nan',output.lower());self.assertNotIn('cx="inf',output.lower())

    def test_different_sheets_and_unlabelled_data_never_form_a_pair(self):
        source=fixture();other=deepcopy(source['sheets'][0]);other['name']='Other'
        source['sheets'][0]['rows'][4][2]['raw']='Unlabelled response'
        other['rows'][3][2]['raw']='Unlabelled concentration';source['sheets'].append(other)
        self.assertEqual(excel.build_validation_review(source)['series_count'],0)

    def test_input_is_immutable_and_source_cells_are_complete(self):
        source=fixture();original=deepcopy(source);result=excel.build_validation_review(source)
        self.assertEqual(source,original)
        for point in result['sheets'][0]['series'][0]['points']:
            self.assertEqual(point['x_source']['source_sha256'],'a'*64)
            self.assertEqual(point['y_source']['sheet'],'Calibration')
        self.assertEqual(result,json.loads(json.dumps(result)))


class ValidationGraphics(unittest.TestCase):
    def test_resource_limit_has_split_file_warning_and_no_partial_graph(self):
        with patch.object(excel,'MAX_REVIEW_SERIES',2):review=excel.build_validation_review(fixture(sets=3))
        app=AppTest.from_string('import streamlit as st\nfrom validation_excel_ui import render_workbook_review\nrender_workbook_review(st.session_state["review"],"ko",prefix="qa_limit")',default_timeout=30)
        app.session_state['review']=review;app.run()
        self.assertFalse(app.exception);self.assertTrue(any('파일을 나눠' in warning.value and '부분 결과' in warning.value for warning in app.warning))
        self.assertFalse(app.selectbox);self.assertFalse(any('data:image/svg+xml' in item.proto.body for item in app.get('html')))

    def test_ambiguous_review_has_a_visible_hold_even_without_a_valid_series(self):
        source=fixture();source['sheets'][0]['rows'][5][2]=cell('Peak area','C6');review=excel.build_validation_review(source)
        app=AppTest.from_string('import streamlit as st\nfrom validation_excel_ui import render_workbook_review\nrender_workbook_review(st.session_state["review"],"ko",prefix="qa_held")',default_timeout=30)
        app.session_state['review']=review;app.run()
        self.assertFalse(app.exception);self.assertTrue(any('X/Y 연결이 모호한' in info.value for info in app.info))
        self.assertFalse(app.selectbox)

    def test_reader_build_change_reloads_old_workbook_preview(self):
        from validate_validation_excel_ui import start,upload,clean
        page=upload(start());old=deepcopy(page.session_state['_validation_excel_preview'])
        old['reader_build']='obsolete-reader';old['workbook']['sheets'][0]['rows'][1][1]['raw']=-999
        page.session_state['_validation_excel_preview']=old;clean(page)
        refreshed=page.session_state['_validation_excel_preview']
        self.assertEqual(refreshed['reader_build'],excel.REVIEW_BUILD)
        self.assertEqual(refreshed['workbook']['sheets'][0]['rows'][1][1]['raw'],99.5)

    def test_graph_points_and_equation_are_literal_calculation_only(self):
        result=series(fixture());output=svg_asset(regression_chart_html(result))
        self.assertEqual(output.count('<circle class="vex-point"'),3)
        self.assertIn('D4 / D5',output)
        self.assertIn('pathLength="1"',output)
        self.assertNotIn('기준 충족',output)

    def test_blank_graph_does_not_draw_any_observed_point_or_fit(self):
        output=svg_asset(regression_chart_html(series(fixture(blank=True))))
        self.assertNotIn('<circle ',output);self.assertNotIn('pathLength=',output)

    def test_padding_near_float_ceiling_cannot_emit_nan_svg(self):
        source=fixture()
        for c in source['sheets'][0]['rows'][3][3:6]:c['raw']=1.79e308
        output=regression_chart_html(series(source))
        if 'data:image/svg+xml;' in output:output=svg_asset(output)
        self.assertNotIn('nan',output.lower());self.assertNotIn('<circle',output);self.assertIn('숫자 범위',output)

    def test_motion_is_finite_optional_and_reduced_motion_safe(self):
        self.assertIn('prefers-reduced-motion:reduce',STYLE);self.assertNotIn('infinite',STYLE)
        result=series(fixture())
        self.assertIn('data-animate="false"',regression_chart_html(result,animate=False))
        self.assertIn('data-animate="false"',regression_metrics_html(result,animate=False))

    def test_svg_asset_is_self_contained_accessible_and_sanitizer_safe(self):
        result=series(fixture());result['name']='Calibration <source> & "safe"'
        output=regression_chart_html(result);asset=svg_asset(output);root=ET.fromstring(asset)
        self.assertNotIn('<svg',output);self.assertIn('<img ',output)
        self.assertEqual(root.tag,'{http://www.w3.org/2000/svg}svg')
        self.assertEqual(root.attrib['viewBox'],'0 0 740 300');self.assertEqual(root.attrib['role'],'img')
        self.assertEqual(root.attrib['aria-label'],'Calibration <source> & "safe" 회귀 그래프')
        self.assertIn('alt="Calibration &lt;source&gt; &amp; &quot;safe&quot;',output)
        self.assertIn('stroke:#8b78ac',asset);self.assertIn('prefers-reduced-motion:reduce',asset)
        self.assertIn('@keyframes vex-draw',asset);self.assertNotIn('infinite',asset)
        self.assertIn('data-animate="false"',svg_asset(regression_chart_html(result,animate=False)))

    def test_hostile_source_labels_and_filename_are_escaped(self):
        source=fixture();source['filename']='<script>alert(1)</script>.xlsx';review=excel.build_validation_review(source)
        self.assertNotIn('<script>',overview_html(review));self.assertIn('&lt;script&gt;',overview_html(review))

    def test_cache_statement_is_labelled_as_saved_not_approved(self):
        result=source_status_html([{'key':'linearity','label':'Linearity','value':'Criterion met','role':'formula_cache_unverified','available':True,'source':{'coordinate':'I6'}}],'en')
        self.assertIn('(saved)',result);self.assertNotIn('Approved',result)

    def test_compact_ui_has_only_sheet_and_series_choices_before_closed_evidence(self):
        review=excel.build_validation_review(fixture(sets=3))
        app=AppTest.from_string('import streamlit as st\nfrom validation_excel_ui import render_workbook_review\nrender_workbook_review(st.session_state["review"],"ko",prefix="qa_excel")',default_timeout=30)
        app.session_state['review']=review;app.session_state['validation_ext_tables']={'sentinel':'unchanged'};app.run()
        self.assertFalse(app.exception,[e.message for e in app.exception]);self.assertEqual(len(app.selectbox),1)
        self.assertEqual(len(app.get('button_group')),1);self.assertFalse(app.number_input)
        self.assertTrue(all(not e.proto.expanded for e in app.expander))
        self.assertEqual(app.session_state['validation_ext_tables'],{'sentinel':'unchanged'})
        output='\n'.join(e.proto.body for e in app.get('html'));self.assertIn('class="vex-fit"',svg_asset(output))


if __name__=='__main__':unittest.main(verbosity=2)
