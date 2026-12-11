"""Compact structured PDF fields and source-table dissolution graphics."""
from hashlib import sha256
from html import escape
import json

import pandas as pd
import streamlit as st

from ctd_test_catalog_ui import selected_entry
from document_data_inventory import TOPICS
from pdf_semantic_data import dissolution_plot_rows, dissolution_axis_domains, dissolution_datasets
from ctd_visual_dashboard import field_distribution, mini_stats


def _t(lang, ko, en): return ko if lang == 'ko' else en


def _context(fact):
    context = fact.get('context', {})
    if isinstance(context, str):
        return context
    keys = ('scope', 'stage', 'formula', 'formula_as_stated', 'phase', 'amount_basis', 'source_kind', 'candidate_reason')
    values = [str(context[k]) for k in keys if context.get(k)]
    values += [str(fact[k]) for k in ('series', 'batch', 'medium') if fact.get(k)]
    if fact.get('time') is not None: values.append(str(fact['time']) + ' min')
    values += fact.get('conditions_raw', [])
    return ' · '.join(values)


def _display_value(fact):
    # Process sentences stay in evidence; the main view shows their explicit
    # measurements and the stage already extracted by the parser.
    if fact.get('attribute') == 'condition_as_stated':
        measures = fact.get('context', {}).get('measurements', [])
        if measures:
            return ' · '.join(str(m['value']) for m in measures)
    return fact.get('value_raw', '')


def _verification_label(fact, lang):
    verification = fact.get('verification', {})
    state = fact.get('source_verification', verification.get('status', ''))
    if fact.get('source_ref', {}).get('ocr') or state == 'ocr_unverified':
        return _t(lang, '인식값 대조', 'Verify OCR')
    if fact.get('status') == 'candidate' or state == 'layout_alignment_candidate':
        return _t(lang, '구조 확인 필요', 'Check structure')
    if fact.get('verification_required') or verification.get('required'):
        return _t(lang, '근거 확인 필요', 'Verify evidence')
    return _t(lang, '문서 기재값', 'Source wording')


def structured_frame(facts, lang='ko'):
    return pd.DataFrame([{
        _t(lang, '자료 구분', 'Category'): TOPICS.get(f['category'], ('기타', 'Other'))[lang != 'ko'],
        _t(lang, '대상·성분', 'Entity / component'): str(f.get('entity', '')),
        _t(lang, '항목', 'Field'): str(f.get('attribute', f.get('test', ''))),
        _t(lang, '추출값', 'Source value'): _display_value(f),
        _t(lang, '단위', 'Unit'): f.get('unit', ''),
        _t(lang, '구분·조건', 'Scope / conditions'): _context(f),
        _t(lang, '원문 위치', 'Source location'): f.get('location', ''),
        _t(lang, '확인 상태', 'Verification'): _verification_label(f, lang)
    } for f in facts])


def _dissolution(data, facts, lang, prefix, signature):
    ids = {f['id'] for f in facts}
    datasets = dissolution_datasets(data.get('dissolution', {}).get('dissolution_points', []), ids)
    if not datasets: return
    choices = list(datasets)
    choice = st.selectbox(_t(lang, '용출 결과 표', 'Dissolution source table'), range(len(choices)),
                          format_func=lambda n: f"{datasets[choices[n]][0].get('document_name', '')} · p.{choices[n][1]} · Table {choices[n][2]}",
                          key=f'{prefix}_profile_{signature}')
    selected = datasets[choices[choice]]
    if any(p['id'] not in ids for p in selected):
        st.caption(_t(lang, '그래프는 검색된 값이 포함된 표 전체를 표시합니다. 검색으로 빈칸이나 비교 시리즈를 생략하지 않습니다.',
                           'The graph shows the complete matching source table, including blanks and comparison series omitted by search.'))
    axes = dissolution_axis_domains(selected)
    factors = [f for f in data.get('dissolution',{}).get('similarity_factors',[])
               if (f.get('document_id'),f.get('source_ref',{}).get('page'),f.get('source_ref',{}).get('table')) == choices[choice][:3]]
    if factors:
        st.caption(_t(lang,'문서 기재 f₂: ','Reported f₂: ')+' · '.join(str(f['raw']) for f in factors))
    media = list(dict.fromkeys(p.get('medium', '') for p in selected))
    if len(media) > 1:
        medium = st.pills(_t(lang, '용출액', 'Medium'), media, default=media[0], key=f'{prefix}_medium_{signature}_{choice}') or media[0]
        selected = [p for p in selected if p.get('medium', '') == medium]
    rows = dissolution_plot_rows(selected)
    if rows:
        unit = choices[choice][3]
        ytitle = _t(lang, '문서 기재값', 'Source value') + (f' ({unit})' if unit else _t(lang, ' · 단위 미명시', ' · unit unstated'))
        st.vega_lite_chart(pd.DataFrame(rows), {
            'height': 280,
            'config': {'view': {'stroke': None},
                       'axis': {'domain': False, 'gridColor': '#e8eee8', 'labelColor': '#647c70',
                                'titleColor': '#42675c', 'labelFontSize': 11, 'titleFontSize': 12},
                       'legend': {'labelColor': '#42675c', 'orient': 'bottom'},
                       'range': {'category': ['#168a7b','#8878b6','#c9924e','#4a8da3']}},
            'layer': [
                {'mark': {'type': 'line', 'strokeWidth': 2.6, 'point': {'filled': True, 'size': 48}}, 'encoding': {
                    'x': {'field': 'time', 'type': 'quantitative', 'title': _t(lang, '시간 (분)', 'Time (minutes)'), 'scale': {'domain': axes['time'], 'nice': False}},
                    'y': {'field': 'value', 'type': 'quantitative', 'title': ytitle, 'scale': {'domain': axes['value']}},
                    'color': {'field': 'series', 'type': 'nominal', 'title': None},
                    'detail': {'field': 'segment', 'type': 'nominal'},
                    'tooltip': [{'field': key} for key in ('series', 'medium', 'time', 'raw')]}},
                {'transform': [{'filter': 'isValid(datum.low) && isValid(datum.high)'}],
                 'mark': {'type': 'rule', 'opacity': .45}, 'encoding': {
                     'x': {'field': 'time', 'type': 'quantitative'}, 'y': {'field': 'low', 'type': 'quantitative'},
                     'y2': {'field': 'high'}, 'color': {'field': 'series', 'type': 'nominal', 'title': None}}}
            ]}, width='stretch')
    blank = sum(p.get('raw') == '' for p in selected)
    st.caption(_t(lang, f'원문 빈칸 {blank}개를 그대로 유지합니다. 같은 표의 용출액은 동일한 축으로 비교하며, 빈 시간점도 시간축에 남깁니다. Mean±SD와 f₂는 문서 기재값입니다.',
                       f'{blank} source blanks retained. Media in the same table share axes, including blank time columns. Mean±SD and f₂ are source-reported.'))


def render(inventory, facts, lang='ko', prefix='pdf_fields'):
    st.session_state[f'{prefix}_selected_id'] = None
    data = inventory.get('structured_data', {})
    if not data.get('facts'): return
    signature = sha256(json.dumps([(f['id'], f.get('value_raw')) for f in facts], ensure_ascii=False).encode()).hexdigest()[:14]
    st.markdown('#### ' + _t(lang, '자동 추출 · 항목별 데이터', 'Automatic extraction · structured fields'))
    coverage = data.get('coverage', {})
    fields = len(facts)
    st.html(mini_stats(((fields,_t(lang,'선택 범위 추출값','Fields in scope'),'source'),
                        (coverage.get('dissolution_slots',0),_t(lang,'전체 용출 데이터 칸','Total dissolution slots'),'source'),
                        (coverage.get('unresolved_candidates',0),_t(lang,'전체 구조 확인 후보','Total layout candidates'),'review')),lang))
    st.html(field_distribution(facts,lang))
    st.caption(_t(lang, '개발처방·배치 투입량·일반 원료 특성을 구분합니다. 아직 구조화하지 못한 내용도 원문 구조 탐색에 보존됩니다.',
                       'Development formulas, batch inputs and typical material properties retain distinct scopes. Content not yet structured remains in source navigation.'))
    if not facts:
        st.info(_t(lang, '선택 범위에 구조화된 값이 없습니다. 아래 원문 구조 탐색에서 확인할 수 있습니다.', 'No structured fields match this scope. Use source navigation below.'))
        return
    _dissolution(data, facts, lang, prefix, signature)
    st.caption(_t(lang, '값을 클릭하면 조건·기준과 원문 위치를 확인할 수 있습니다.', 'Click a value to inspect its context, criteria and source.'))
    event = st.dataframe(structured_frame(facts, lang), hide_index=True, width='stretch', height=min(420, 42+35*len(facts)),
                         on_select='rerun', selection_mode='single-cell', key=f'{prefix}_grid_{signature}_{lang}')
    fact = selected_entry(facts, event)
    st.session_state[f'{prefix}_selected_id'] = fact['id'] if fact else None
    if not fact: return
    raw = _display_value(fact)
    st.html('<article style="border-left:3px solid #5b9ba7;padding:12px 18px;background:#f4f9f9;border-radius:8px;margin:12px 0">'
            '<small>'+escape(str(fact.get('entity', '')))+' · '+escape(str(fact.get('attribute', '')))+'</small>'
            '<p style="font-size:1.2rem;margin:8px 0;white-space:pre-wrap">'+escape(raw if raw != '' else _t(lang,'원문 빈칸','Source blank'))+'</p>'
            '<small>'+escape(_context(fact))+'</small></article>')
    if fact.get('criterion'):
        st.write(_t(lang, '문서 기재 기준: ', 'Source criterion: ') + fact['criterion'])
    st.caption(fact.get('document_name', '') + ' · ' + fact.get('location', ''))
    with st.expander(_t(lang, '선택값의 원문·근거', 'Selected value · source evidence'), expanded=False):
        st.code(fact.get('source_text', ''), language=None, wrap_lines=True)
        st.json({key: fact[key] for key in ('source_ref', 'criterion_source_ref', 'context', 'header_refs', 'evidence', 'verification') if key in fact}, expanded=False)
