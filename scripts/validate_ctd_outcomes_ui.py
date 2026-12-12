"""Result navigation, literal-source graphics and missing-data preservation."""
from copy import deepcopy
from html.parser import HTMLParser
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from streamlit.testing.v1 import AppTest
from ctd_outcomes_ui import STYLE, outcomes_summary_html, outcomes_timeline_html, stability_chart_rows, _test_label


def source(key, **values):
    return {'id': key, 'document_id': 'generated', 'document_name': 'Synthetic CTD.docx',
            'entity': 'product', 'batch': 'B1', 'location': 'Table 1, row 2',
            'source_ref': {'format': 'docx', 'table': 1, 'row': 2}, **values}


def fixture():
    records = [source('assay', test='Assay', criterion='95–105%', result='101%', unit='%', basis='label',
                      comparison='within', lower=95, upper=105, value=101),
               source('water', test='Water', criterion='NMT 2%', result='3%', unit='%', basis='as_is',
                      comparison='outside', lower=None, upper=2, value=3),
               source('api', entity='substance', test='Assay', criterion='98–102%', result='', comparison='unassessed')]
    observations = [source(f'stab-{n}', test='Assay', unit='%', value=value, result=raw,
                           time_months=month, timepoint=f'{month} months')
                    for n, (month, value, raw) in enumerate([(0, 100, '100%'), (3, None, ''), (6, 98, '98%'), (12, None, '')])]
    series = {'id': 'stability-series', 'entity': 'product', 'batch': 'B1', 'test': 'Assay', 'unit': '%',
              'condition': 'Long-term 25°C/60% RH', 'points': observations, 'observed_months': 6}
    dissolution = []
    for row, label, values in [(2, 'Reference', [0, 50, 90]), (3, 'Test', [0, None, 88])]:
        for column, (time, value) in enumerate(zip([0, 10, 20], values), 2):
            dissolution.append(source(f'diss-{row}-{column}', raw='' if value is None else str(value), mean=value,
                                      numeric_value=value, time=time, unit='%', series=label, medium='pH 4.5',
                                      source_ref={'format': 'pdf', 'page': 1, 'table': 2, 'row': row, 'column': column}))
    return {'quality': {'records': records, 'summary': {'total': 3, 'within': 1, 'outside': 1, 'unassessed': 1}},
            'equivalence': {'bioequivalence': [source('be', endpoint='AUC', ci_lower=92.3, ci_upper=107.2, confidence_level=90, unit='%', ratio=None)],
                            'similarity_factors': [source('f2', raw_value='67.2', numeric_value=67.2)],
                            'dissolution_points': dissolution,
                            'statements': [source('conclusion', category='dissolution', reported_conclusion='positive', statement='Source reports similar profiles.')]},
            'stability': {'observations': observations, 'series': [series], 'observed_months': 6, 'statements': []},
            'shelf_life': {'claims': [source('period', claim_kind='shelf_life', claim_status='proposed', value_raw='24 months', months=24, conditions='')],
                           'storage_conditions': [source('storage', temperatures=['25°C'], humidities=[], statement='Store below 25°C.')],
                           'observed_months': 6, 'conflicts': []}, 'limited': False}


def page(data=None):
    app = AppTest.from_string('''
import streamlit as st
from ctd_outcomes_ui import render
render(st.session_state['outcomes'], 'ko', prefix='qa_outcomes', animate=False)
''', default_timeout=30)
    app.session_state['outcomes'] = deepcopy(data if data is not None else fixture())
    return run(app)


def run(app):
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    return app


class Tags(HTMLParser):
    def __init__(self, html):
        super().__init__(); self.tags = []; self.feed(html)
    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))


class OutcomeUIChecks(unittest.TestCase):
    def test_unestablished_period_is_retained_but_never_a_duration_lane(self):
        data = fixture()
        data['shelf_life']['claims'][0].update(claim_status='not_established_as_stated')
        data['stability'] = {'series': [], 'observations': [], 'statements': []}
        before = deepcopy(data)
        html = outcomes_summary_html(data)
        self.assertIn('기간 설정 보류', html)
        self.assertNotIn('문서 기재 24 개월', html)
        self.assertEqual(outcomes_timeline_html(data['shelf_life'], []), '')
        app = page(data)
        app.radio(key='qa_outcomes_domain').set_value('shelf_life'); run(app)
        self.assertTrue(any('미확립·근거 부족으로 기재' in frame.value.to_string() for frame in app.dataframe))
        self.assertTrue(any('타임라인에 채택하지 않았습니다' in info.value for info in app.info))
        self.assertEqual(data, before)

    def test_drug_period_does_not_absorb_negated_or_standard_periods(self):
        data = fixture()
        data['shelf_life']['claims'] = [
            source('dp', claim_kind='shelf_life', claim_status='proposed', months=30, value_raw='30 months'),
            source('unsupported', claim_kind='shelf_life', claim_status='not_established_as_stated', months=24, value_raw='24 months'),
            source('standard', entity='unassigned', entity_role='reference_standard', claim_kind='shelf_life', claim_status='document_stated', months=36, value_raw='36 months')]
        html = outcomes_summary_html(data)
        self.assertIn('제안 30 개월', html)
        timeline = outcomes_timeline_html(data['shelf_life'], [])
        self.assertIn('30 개월', timeline)
        self.assertNotIn('24 개월', timeline)
        self.assertNotIn('36 개월', timeline)
        data['shelf_life']['claims'] = [data['shelf_life']['claims'][-1]]
        self.assertIn('기간 미식별', outcomes_summary_html(data))
        self.assertEqual(outcomes_timeline_html(data['shelf_life'], []), '')

    def test_unclear_conclusion_and_held_ci_are_not_positive_findings(self):
        data = fixture()
        data['equivalence'] = {'bioequivalence': [], 'similarity_factors': [], 'dissolution_points': [],
                               'statements': [source('unclear', reported_conclusion='unclear', statement='It cannot be concluded that the products are bioequivalent.')],
                               'unresolved': [source('held-ci', statement='The reported interval was corrected in the source.') ]}
        html = outcomes_summary_html(data)
        self.assertIn('문서 결론 보류', html)
        self.assertNotIn('문서상 동등·유사', html)
        app = page(data); app.radio(key='qa_outcomes_domain').set_value('equivalence'); run(app)
        self.assertFalse(app.get('vega_lite_chart'))
        self.assertTrue(any('실측 신뢰구간으로 채택하지 않았습니다' in item.value for item in app.caption))
        data['equivalence']['statements'].append(source('positive', reported_conclusion='positive'))
        self.assertIn('문서 결론 혼재', outcomes_summary_html(data))
        data['equivalence']['statements'] = []
        self.assertIn('수치 채택 보류', outcomes_summary_html(data))
        self.assertNotIn('판정 근거 미식별', outcomes_summary_html(data))

    def test_ocr_only_in_a_header_still_holds_the_visual_comparison(self):
        data = fixture(); data['quality']['records'] = [data['quality']['records'][0]]
        data['quality']['records'][0]['header_source_ref'] = {'format': 'pdf', 'page': 1, 'table': 1, 'row': 1, 'ocr': True}
        self.assertIn('OCR 원문 대조 필요', outcomes_summary_html(data))
        app = page(data)
        self.assertFalse(any('ctd-range-track' in item.proto.body for item in app.get('html')))
        self.assertIn('검토 필요', app.dataframe[0].value['수치 대조'].tolist())

    def test_summary_keeps_source_conclusions_and_proposed_period_visible(self):
        data = fixture(); before = deepcopy(data)
        html = outcomes_summary_html(data)
        self.assertIn('수치 범위 밖 1', html)
        self.assertIn('문서상 동등·유사', html)
        self.assertIn('제안 24 개월', html)
        self.assertIn('6 개월', html)
        self.assertNotIn('승인 완료', html)
        self.assertEqual(data, before)

    def test_statements_without_metrics_are_evidence_instead_of_missing(self):
        data = {'equivalence': {'statements': [source('statement', reported_conclusion='negative')]}}
        html = outcomes_summary_html(data)
        self.assertIn('문서상 비동등·비유사', html)
        self.assertNotIn('판정 근거 미식별', html)
        data['equivalence']['statements'].append(source('positive', reported_conclusion='positive'))
        self.assertIn('문서 결론 혼재', outcomes_summary_html(data))

    def test_untrusted_values_are_escaped_and_icons_are_local(self):
        data = fixture(); attack = '<img src="https://invalid.test/x" onerror="bad()">'
        data['equivalence']['statements'] = []
        data['equivalence']['bioequivalence'] = []
        data['equivalence']['similarity_factors'][0]['raw_value'] = attack
        html = outcomes_summary_html(data)
        images = [attrs for tag, attrs in Tags(html).tags if tag == 'img']
        self.assertEqual(len(images), 4)
        self.assertTrue(all(img['src'].startswith('data:image/svg+xml;base64,') for img in images))
        self.assertIn('&lt;img', html)

    def test_no_synthetic_values_are_generated_from_empty_input(self):
        html = outcomes_summary_html({})
        self.assertEqual(html.count('data-empty="true"'), 4)
        self.assertIn('기간 미식별', html)
        self.assertNotIn('24 개월', html)
        self.assertEqual(outcomes_timeline_html({}, []), '')

    def test_claims_and_observations_remain_separate_lanes(self):
        data = fixture(); before = deepcopy(data)
        html = outcomes_timeline_html(data['shelf_life'], data['stability']['series'])
        self.assertIn('24 개월', html); self.assertIn('6 개월', html)
        self.assertIn('--extent:25.0000%', html)
        self.assertIn('각 줄은 별도의 근거', html)
        self.assertIn('유효기간을 외삽하지 않았습니다', html)
        self.assertEqual(data, before)

    def test_retest_period_is_named_in_summary(self):
        data = fixture(); data['shelf_life']['claims'][0]['claim_kind'] = 'retest_period'
        self.assertIn('제안 재시험 24 개월', outcomes_summary_html(data))

    def test_stability_blanks_break_lines_and_zero_is_retained(self):
        series = fixture()['stability']['series'][0]
        series['test'] = series['condition'] + ' · Assay'
        self.assertEqual(_test_label(series), 'Assay')
        self.assertEqual(_test_label({'condition': '25°C', 'test': 'Assay at 25°C'}), 'Assay at 25°C')
        series['points'][0].update(value=0, result='0%')
        before = deepcopy(series); rows = stability_chart_rows(series)
        self.assertEqual([r['value'] for r in rows], [0, 98])
        self.assertNotEqual(rows[0]['segment'], rows[1]['segment'])
        self.assertEqual(series, before)
        series['points'][2]['unit'] = 'mg'
        self.assertEqual(len(stability_chart_rows(series)), 1)

    def test_motion_off_and_reduced_motion_are_supported(self):
        self.assertIn('data-animate="false"', outcomes_summary_html({}, animate=False))
        self.assertIn('prefers-reduced-motion:reduce', STYLE)
        self.assertNotIn('infinite', STYLE)

    def test_actual_domain_navigation_and_all_charts_work(self):
        app = page()
        self.assertTrue(any('기준 대비 결과' in item.proto.body for item in app.get('html')))
        self.assertTrue(all(not e.proto.expanded for e in app.expander))
        app.radio(key='qa_outcomes_domain').set_value('equivalence'); run(app)
        self.assertEqual(len(app.get('vega_lite_chart')), 2)
        self.assertTrue(any('Source reports similar profiles.' in item.value for item in app.text))
        app.radio(key='qa_outcomes_domain').set_value('stability'); run(app)
        self.assertEqual(len(app.get('vega_lite_chart')), 1)
        values = next(frame.value for frame in app.dataframe if '결과' in frame.value.columns)
        self.assertIn('미기재', values['결과'].tolist())
        app.radio(key='qa_outcomes_domain').set_value('shelf_life'); run(app)
        self.assertTrue(any('Store below 25°C.' in frame.value.to_string() for frame in app.dataframe))
        self.assertTrue(any('자동 연결하지 않았습니다' in item.value for item in app.caption))

    def test_ocr_cannot_show_a_numeric_conformity_band(self):
        data = fixture(); data['quality']['records'] = [data['quality']['records'][0]]
        data['quality']['records'][0]['source_ref']['ocr'] = True
        self.assertIn('OCR 원문 대조 필요', outcomes_summary_html(data))
        app = page(data)
        self.assertFalse(any('ctd-range-track' in item.proto.body for item in app.get('html')))
        self.assertIn('검토 필요', app.dataframe[0].value['수치 대조'].tolist())

    def test_untrusted_statement_is_plain_text(self):
        data = fixture(); attack = '![image](https://invalid.test/track) <script>bad()</script>'
        data['equivalence']['statements'][0]['statement'] = attack
        app = page(data); app.radio(key='qa_outcomes_domain').set_value('equivalence'); run(app)
        self.assertTrue(any(item.value == attack for item in app.text))
        self.assertFalse(any(attack in item.value for item in app.markdown))

    def test_missing_be_unit_does_not_get_a_default_threshold_chart(self):
        data = fixture(); data['equivalence']['bioequivalence'][0]['unit'] = ''
        data['equivalence']['dissolution_points'] = []
        app = page(data); app.radio(key='qa_outcomes_domain').set_value('equivalence'); run(app)
        self.assertEqual(len(app.get('vega_lite_chart')), 0)
        self.assertTrue(any('단위가 미명시' in item.value for item in app.caption))


if __name__ == '__main__':
    unittest.main(verbosity=2)
