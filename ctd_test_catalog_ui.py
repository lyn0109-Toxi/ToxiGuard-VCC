"""Compact source comparison, with exact source records in closed details."""
from hashlib import sha256
from html import escape
from base64 import b64encode
import json
import re

import pandas as pd
import streamlit as st

from ctd_test_catalog import build_test_catalog, filter_test_catalog
from document_intelligence_ui import _control_record, _evidence
from ctd_comparison_board import build_comparison_board, verification_required as requires_verification, is_planned as planned_record
from ctd_comparison_component import render_board, picked_cell
from ctd_comparison_visuals import entity_comparison_html, evidence_flow_html


def _t(lang, ko, en):
    return ko if lang == 'ko' else en


def _present(value):
    return value is not None and str(value).strip() != ''


def _entity(value, lang):
    return {'substance':_t(lang,'원료','Substance'), 'product':_t(lang,'완제','Product')}.get(value,_t(lang,'범위 확인','Scope unassigned'))


def _scope(entry, lang):
    if entry.get('record_scope') == 'development_batch_comparison':
        label = _t(lang,'개발 배치 비교','Development comparison')
    elif entry.get('record_kind') == 'timepoint_observation':
        label = _t(lang,'시점별 기재값','Time-point observations')
    else:
        label = _t(lang,'문서 기재 기준·결과','Stated criteria / results')
    if any(planned_record(row) for row in entry['records']):
        label += _t(lang,' · 계획 포함',' · Includes plans')
    if any(requires_verification(row) for row in entry['records']):
        label += _t(lang,' · 원문 대조',' · Source verification')
    return label


def _result_text(row, lang):
    if _present(row.get('result')):
        return str(row['result'])
    return _t(lang,'결과 미식별','Result not identified') if row.get('evidence_status') == 'criterion_only' else _t(lang,'미기재','Not reported')


def catalog_frame(entries, lang='ko'):
    """Keep full source strings; display grouping never modifies evidence."""
    columns = [_t(lang,'구분','Scope'), _t(lang,'시험항목','Test item'), _t(lang,'시험기준','Test criterion'),
               _t(lang,'배치·시점별 결과','Batch / time-point results'), _t(lang,'자료 구분','Evidence context')]
    rows = []
    for entry in entries:
        values = []
        for row in entry['records']:
            label = ' / '.join(str(row.get(key)) for key in ('batch','timepoint') if _present(row.get(key)))
            values.append((label+': ' if label else '')+_result_text(row,lang))
        rows.append([_entity(entry.get('entity'),lang),entry.get('test',''),
                     entry.get('criterion') if _present(entry.get('criterion')) else _t(lang,'기준 미식별','Criterion not identified'),
                     '\n'.join(values), _scope(entry,lang)])
    return pd.DataFrame(rows, columns=columns)


def catalog_fingerprint(entries):
    payload = [(entry['id'],entry['records']) for entry in entries]
    return sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:16]


def selected_entry(entries, event):
    """Selection positions belong only to this exact displayed dataframe."""
    if not isinstance(event,dict) or not isinstance(event.get('selection'),dict):
        return None
    selection=event['selection']
    positions=selection.get('rows',[])
    cells=selection.get('cells',[])
    if cells:
        if (not isinstance(cells,(list,tuple)) or len(cells)!=1
            or not isinstance(cells[0],(list,tuple)) or len(cells[0])!=2
            or not isinstance(cells[0][1],str) or not cells[0][1]):
            return None
        if positions and positions != [cells[0][0]]:
            return None
        positions=[cells[0][0]]
    if not isinstance(positions,(list,tuple)) or len(positions) != 1:
        return None
    position = positions[0]
    return entries[position] if type(position) is int and 0 <= position < len(entries) else None


def _detail(entry, lang, prefix, fingerprint):
    animate = st.session_state.get('vcc_motion_preference', True)
    st.html('<style>.ctd-test-detail{border-top:2px solid #79a8b2;margin-top:18px;padding:18px 0 4px}.ctd-test-detail small{color:#52717b}.ctd-test-detail h3{margin:8px 0!important;color:#214e5c!important}.ctd-test-detail p{color:#355c66;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere}@keyframes ctd-test-open{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}@media(prefers-reduced-motion:no-preference){.ctd-test-detail[data-animate=true]{animation:ctd-test-open .25s ease-out}}.ctd-test-detail[data-animate=false]{animation:none!important}@media(prefers-reduced-motion:reduce){.ctd-test-detail{animation:none!important}}</style>'
            '<section class="ctd-test-detail" data-animate="'+str(bool(animate)).lower()+'"><small>'+escape(_entity(entry.get('entity'),lang)+' · '+_scope(entry,lang))+'</small><h3>'+escape(str(entry.get('test','')))+'</h3>'
            '<p><b>'+_t(lang,'시험기준','Test criterion')+'</b><br>'+escape(str(entry.get('criterion') if _present(entry.get('criterion')) else _t(lang,'이 항목의 적용 기준을 원문에서 확인하세요.','Confirm the applicable criterion in the source.')))+'</p></section>')
    records = entry['records']
    if len(records) <= 4 and not any(row.get('record_kind')=='timepoint_observation' for row in records):
        for offset in range(0,len(records),2):
            for column,row in zip(st.columns(min(2,len(records)-offset)),records[offset:offset+2]):
                with column:
                    _review_record(row,[row],lang)
        return
    frame = pd.DataFrame([{
        _t(lang,'배치','Batch'):row.get('batch',''), _t(lang,'시점','Time point'):row.get('timepoint',''),
        _t(lang,'기재 결과','Reported result'):_result_text(row,lang),
        _t(lang,'원문 확인','Source verification'):_t(lang,'확인 필요','Required') if requires_verification(row) else _t(lang,'문서 기재값','Source value'),
        _t(lang,'출처 문서','Source document'):row.get('document_name',''), _t(lang,'원문 위치','Source location'):row.get('location','')
    } for row in records])
    st.dataframe(frame,hide_index=True,width='stretch')
    options=list(range(len(records)))
    def label(index):
        row=records[index]
        return ' · '.join([str(index+1)]+[str(row.get(key)) for key in ('batch','timepoint') if _present(row.get(key))]+[_result_text(row,lang),str(row.get('location',''))])
    point=st.selectbox(_t(lang,'근거를 볼 배치·시점','Batch / time point evidence'),options,format_func=label,
                       key=f'{prefix}_point_{fingerprint}_{entry["id"]}')
    _review_record(records[point],records,lang)


def _review_record(row, records, lang):
    """Display holds without changing the retained source comparison record."""
    held = requires_verification(row)
    planned = planned_record(row)
    if held:
        st.caption(_t(lang,'원문 대조가 필요한 기재값입니다. 수치 적합 판정을 보류합니다.',
                           'This value requires source verification; numeric conformance is held.'))
    if planned:
        st.caption(_t(lang,'계획·예정 값입니다. 수행된 시험의 결과와 구분합니다.',
                           'This is a planned value, separate from performed-study results.'))
        value = str(row.get('result')) if _present(row.get('result')) else _t(lang,'미기재','Not reported')
        st.html('<article class="ctd-test-plan"><small>'+escape(_t(lang,'계획·예정 값','Planned value'))+'</small>'
                '<p style="white-space:pre-wrap;overflow-wrap:anywhere;color:#73829b">'+escape(value)+'</p></article>')
        _evidence(row,lang,_t(lang,'계획값의 근거·출처','Planned-value source evidence'))
        return
    view = {**row, 'comparison':'unassessed'} if held else row
    _control_record(view,records,lang)


def _choose_visual(prefix, context, entry_id):
    current = st.session_state.get(f'{prefix}_visual_navigation', {})
    st.session_state[f'{prefix}_visual_navigation'] = {
        'context':context, 'entry_id':entry_id, 'origin':'card',
        'table_id':current.get('table_id') if current.get('context') == context else None,
        'card_pending':True}


def _navigation(entries, event, prefix, context, *, final=False):
    navigation = st.session_state.get(f'{prefix}_visual_navigation', {})
    if navigation.get('context') != context:
        navigation = {'context':context, 'entry_id':None, 'table_id':None, 'origin':'table'}
    table_entry = selected_entry(entries,event)
    table_id = table_entry['id'] if table_entry else None
    if navigation.get('card_pending'):
        # Streamlit may reset a dataframe event during another widget's click.
        # That reset must not replace the explicit test-button selection.
        navigation = {**navigation, 'table_id':table_id}
        if final:
            navigation.pop('card_pending',None)
    elif table_id != navigation.get('table_id'):
        navigation = {'context':context, 'entry_id':table_id, 'table_id':table_id, 'origin':'table'}
    st.session_state[f'{prefix}_visual_navigation'] = navigation
    return next((entry for entry in entries if entry['id'] == navigation.get('entry_id')), None)


def _cell_for_entry(board, entry_id):
    for row in board['rows']:
        for cell in row['cells'].values():
            if entry_id in cell['entry_ids']:
                return cell, row
    cell = board['unassigned']
    return (cell, None) if entry_id in cell['entry_ids'] else (None, None)


def _component_pick(board, context, prefix, component_key):
    state = st.session_state.get(component_key, {})
    event = state.get('pick') if hasattr(state, 'get') else None
    cell = picked_cell(board, event, context)
    if cell:
        _choose_visual(prefix, context, cell['entry_ids'][0])


def _compact_catalog(board, visible, event, lang, prefix, context, selected):
    cell, row = _cell_for_entry(board, selected['id']) if selected else (None, None)
    key = f'{prefix}_board_{sha256((context+lang).encode()).hexdigest()[:16]}'
    st.session_state[f'{prefix}_board_key'] = key
    result = render_board(board, context, lang, key=key, selected_cell=cell['id'] if cell else None,
                 animate=st.session_state.get('vcc_motion_preference', True),
                 on_pick=lambda: _component_pick(board, context, prefix, key))
    # A real component event invokes its callback before the rerun. Reading its
    # state also supports a restored session; unknown/stale IDs are rejected.
    state = st.session_state.get(key, {})
    pending = result.get('pick') if hasattr(result, 'get') else None
    if pending is None:
        pending = state.get('pick') if hasattr(state, 'get') else None
    token = json.dumps(pending, sort_keys=True, ensure_ascii=False, default=str) if pending else None
    if token and token != st.session_state.get(f'{prefix}_last_board_event'):
        chosen = picked_cell(board, pending, context)
        if chosen:
            _choose_visual(prefix, context, chosen['entry_ids'][0])
        st.session_state[f'{prefix}_last_board_event'] = token
    return _navigation(visible, event, prefix, context, final=True)


def render(quality, lang='ko', *, prefix='ctd_test_catalog'):
    entries = build_test_catalog(quality.get('controls', []))
    fingerprint = catalog_fingerprint(entries)
    st.markdown('### ' + _t(lang, '원료·완제 비교', 'Substance / product comparison'))
    if not entries:
        st.info(_t(lang, '현재 문서에서 구조화된 시험항목을 식별하지 못했습니다.', 'No structured test items were identified in this document.'))
        st.session_state[f'{prefix}_selected_id'] = None
        st.session_state[f'{prefix}_selected_record_ids'] = []
        for suffix in ('visual_navigation', 'last_board_event', 'board_key'):
            st.session_state.pop(f'{prefix}_{suffix}', None)
        return None
    comparison, connections = st.columns([1.3, 1], gap='medium')
    overview_slot = comparison.container()
    detail_slot = connections.container()
    with st.expander(_t(lang, '검색·전체 기준표', 'Search and full source table'), expanded=False):
        scopes = list(dict.fromkeys(entry.get('entity') if entry.get('entity') in {'substance', 'product'} else 'unassigned' for entry in entries))
        entity = 'all'
        if len(scopes) > 1:
            entity = st.pills(_t(lang, '대상', 'Scope'), ['all'] + scopes, default='all',
                              format_func=lambda value: _t(lang, '전체', 'All') if value == 'all' else _entity(value, lang),
                              key=f'{prefix}_scope_{fingerprint}') or 'all'
        query = st.text_input(_t(lang, '시험항목·기준 검색', 'Search tests and criteria'),
                              placeholder=_t(lang, '시험명, 기준, 배치 또는 문서명', 'Test, criterion, batch or document'),
                              key=f'{prefix}_search_{fingerprint}') if len(entries) > 12 else ''
        visible = filter_test_catalog(entries, entity=entity, query=query)
        context = f'{prefix}_table_{catalog_fingerprint(visible)}_{lang}'
        frame = catalog_frame(visible, lang)
        event = st.dataframe(frame, hide_index=True, width='stretch', height=min(500, 44 + 44 * len(visible)), row_height=44,
                             column_config={frame.columns[0]: st.column_config.TextColumn(width=65),
                                            frame.columns[1]: st.column_config.TextColumn(width=170),
                                            frame.columns[2]: st.column_config.TextColumn(width=280),
                                            frame.columns[3]: st.column_config.TextColumn(width=240),
                                            frame.columns[4]: st.column_config.TextColumn(width=135)},
                             on_select='rerun', selection_mode='single-cell', key=context)
    if not visible:
        st.session_state[f'{prefix}_selected_id'] = None
        st.session_state[f'{prefix}_selected_record_ids'] = []
        st.session_state.pop(f'{prefix}_visual_navigation', None)
        with overview_slot:
            st.info(_t(lang, '검색 조건에 맞는 항목이 없습니다.', 'No items match the search.'))
        return None
    selected = _navigation(visible, event, prefix, context)
    board = build_comparison_board(visible)
    st.session_state[f'{prefix}_board_entry_ids'] = [entry['id'] for entry in board['entries']]
    with overview_slot:
        selected = _compact_catalog(board, visible, event, lang, prefix, context, selected)
    if selected:
        cell, row = _cell_for_entry(board, selected['id'])
        with detail_slot:
            if row:
                st.html(entity_comparison_html(row, lang, animate=st.session_state.get('vcc_motion_preference', True)))
            members = cell['entries']
            if len(members) > 1:
                options = [entry['id'] for entry in members]
                labels = {entry['id']: f"{i+1:02d} · {entry.get('test', '')} · {entry.get('location', '')}" for i, entry in enumerate(members)}
                member_key = f'{prefix}_member_{sha256((context+cell["id"]+selected["id"]).encode()).hexdigest()[:16]}'
                member_id = st.selectbox(_t(lang, '세부 시험·기준 자료', 'Source test / criterion'), options,
                                         index=options.index(selected['id']), format_func=labels.get, key=member_key)
                if member_id != selected['id']:
                    selected = next(entry for entry in members if entry['id'] == member_id)
                    _choose_visual(prefix, context, selected['id'])
                    _navigation(visible, event, prefix, context, final=True)
            records = selected['records']
            point = 0
            if len(records) > 1:
                point = st.selectbox(_t(lang, '배치·시점', 'Batch / time point'), list(range(len(records))),
                                     format_func=lambda i: ' · '.join(str(records[i].get(k)) for k in ('batch', 'timepoint', 'result') if _present(records[i].get(k))) or str(i+1),
                                     key=f'{prefix}_flow_record_{selected["id"]}')
            st.html(evidence_flow_html(cell, selected, lang, animate=st.session_state.get('vcc_motion_preference', True), selected_record=records[point] if records else None))
            with st.expander(_t(lang, '기준·시험법·원문 상세', 'Criterion, method and source details'), expanded=False):
                _detail(selected, lang, prefix, fingerprint)
    else:
        with detail_slot:
            graphic = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 270 100"><path d="M60 30H130L190 67M60 70H130L190 67" fill="none" stroke="#c7dad4" stroke-width="2" stroke-dasharray="4 5"/><rect x="23" y="14" width="56" height="30" rx="9" fill="#e7f2ed" stroke="#a9cdbf"/><rect x="23" y="56" width="56" height="30" rx="9" fill="#f0ebf6" stroke="#c3b5d8"/><rect x="190" y="37" width="45" height="52" rx="8" fill="#eef4f6" stroke="#b4ced5"/><path d="M201 52H224M201 61H224M201 70H217" stroke="#97b5be" stroke-width="2"/></svg>'
            image = 'data:image/svg+xml;base64,' + b64encode(graphic.encode()).decode()
            st.html('<style>.vcc-connection-empty{border:1px dashed #dbe6e4;border-radius:18px;background:#f8fbfa;padding:26px 16px;text-align:center;color:#7d9692}.vcc-connection-empty img{width:100%;max-width:270px;height:100px}.vcc-connection-empty p{font-size:12px;line-height:1.8;margin:6px 0 0}</style><section class="vcc-connection-empty"><img src="'+image+'" alt=""><p>'+_t(lang,'항목을 선택하세요<br>기준 → 기재 결과 → 원문 근거','Select a test<br>Criterion → reported result → source')+'</p></section>')
    st.session_state[f'{prefix}_selected_id'] = selected['id'] if selected else None
    st.session_state[f'{prefix}_selected_record_ids'] = [row.get('id') for row in selected['records']] if selected else []
    return selected
