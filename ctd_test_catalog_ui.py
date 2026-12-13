"""List-first, selectable quality catalogue for the CTD reading desk."""
from hashlib import sha256
from html import escape
import json
import re

import pandas as pd
import streamlit as st

from ctd_test_catalog import build_test_catalog, filter_test_catalog
from document_intelligence_ui import _control_record, _evidence
from ctd_test_catalog_visuals import (summary_html, lane_header_html, criterion_html,
                                      requires_verification, planned_record)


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


def _visual_catalog(entries, lang, prefix, context, selected):
    """Native test buttons with full, wrapping literal criteria in two lanes."""
    animate = st.session_state.get('vcc_motion_preference', True)
    ui_key = 'catalog_visual_' + sha256((prefix+context).encode()).hexdigest()[:16]
    st.html(summary_html(entries,lang,animate=animate))
    st.html('<style>.st-key-'+ui_key+' [data-testid="stButton"] button{justify-content:flex-start;text-align:left;border:0;background:transparent;padding:0;width:100%;min-height:0;color:#28584f;font-size:.9rem;font-weight:650;box-shadow:none}.st-key-'+ui_key+' [data-testid="stButton"] button p{text-align:left;white-space:normal;overflow-wrap:anywhere;line-height:1.6}.st-key-'+ui_key+' [data-testid="stButton"] button:hover{color:#158c76;background:#f4f9f5}.st-key-'+ui_key+' [class*="st-key-'+ui_key+'_item_"]{border:1px solid #dde8e0;border-radius:14px;padding:12px 14px;margin:0 0 10px;background:#fff;gap:0!important}</style>')
    numbered = {entry['id']:index+1 for index,entry in enumerate(entries)}

    def lane(entity):
        group = [entry for entry in entries if (entry.get('entity') if entry.get('entity') in {'substance','product'} else 'unassigned') == entity]
        st.html(lane_header_html(entity,group,lang,animate=animate))
        if not group:
            st.caption(_t(lang,'현재 표시 범위에서 식별한 항목이 없습니다.','No identified items in the displayed scope.'))
        for index,entry in enumerate(group):
            with st.container(key=f'{ui_key}_item_{entry["id"]}'):
                test = str(entry.get('test') or _t(lang,'시험명 미식별','Test not identified'))
                literal_label = re.sub(r'([`*_{}\[\]()#+.!|>~])',r'\\\1',test.replace('\\','\\\\'))
                st.button(f'{numbered[entry["id"]]:02d}  {literal_label}  ↗',width='stretch',
                          key=f'{ui_key}_pick_{entry["id"]}',
                          on_click=_choose_visual,args=(prefix,context,entry['id']))
                st.html(criterion_html(entry,lang,selected=bool(selected and selected['id']==entry['id']),
                                       animate=animate,index=index))
    with st.container(key=ui_key):
        substance, product = st.columns(2,gap='large')
        with substance: lane('substance')
        with product: lane('product')
        if any(entry.get('entity') not in {'substance','product'} for entry in entries):
            lane('unassigned')


def render(quality, lang='ko', *, prefix='ctd_test_catalog'):
    entries=build_test_catalog(quality.get('controls',[]))
    fingerprint=catalog_fingerprint(entries)
    st.markdown('### '+_t(lang,'전체 시험항목·시험기준','All test items and criteria'))
    st.caption(_t(lang,'시험항목이나 기준을 클릭하면 전체 기준, 배치별 결과와 근거가 아래에 열립니다. 기준이 없는 항목도 목록에 표시합니다.',
                       'Click a test or criterion to open its full criterion, batch results and evidence below. Items without an identified criterion remain listed.'))
    if not entries:
        st.info(_t(lang,'가져온 범위에서 구조화된 시험항목을 아직 식별하지 못했습니다. 문서 요약과 원문 범위를 확인하세요.',
                        'No structured test items were identified in the imported scope. Inspect the document summary and source coverage.'))
        st.session_state[f'{prefix}_selected_id']=None
        st.session_state[f'{prefix}_selected_record_ids']=[]
        st.session_state.pop(f'{prefix}_visual_navigation',None)
        return None
    scopes=list(dict.fromkeys(entry.get('entity') if entry.get('entity') in {'substance','product'} else 'unassigned' for entry in entries))
    entity='all'
    if len(scopes)>1:
        entity=st.pills(_t(lang,'대상','Scope'),['all']+scopes,default='all',
                        format_func=lambda value:_t(lang,'전체','All') if value=='all' else _entity(value,lang),
                        key=f'{prefix}_scope_{fingerprint}') or 'all'
    query=st.text_input(_t(lang,'시험항목·기준 검색','Search tests and criteria'),placeholder=_t(lang,'시험명, 기준, 배치 또는 문서명','Test, criterion, batch or document'),
                        key=f'{prefix}_search_{fingerprint}') if len(entries)>12 else ''
    visible=filter_test_catalog(entries,entity=entity,query=query)
    st.caption(_t(lang,f'{len(visible)}개 항목 · {sum(len(entry["records"]) for entry in visible)}개 문서 기재값',
                       f'{len(visible)} items · {sum(len(entry["records"]) for entry in visible)} source records'))
    if not visible:
        st.info(_t(lang,'검색 조건에 맞는 항목이 없습니다.','No items match the search.'))
        st.session_state[f'{prefix}_selected_id']=None
        st.session_state[f'{prefix}_selected_record_ids']=[]
        st.session_state.pop(f'{prefix}_visual_navigation',None)
        return None
    key=f'{prefix}_table_{catalog_fingerprint(visible)}_{lang}'
    selected=_navigation(visible,st.session_state.get(key,{}),prefix,key)
    _visual_catalog(visible,lang,prefix,key,selected)
    frame=catalog_frame(visible,lang)
    with st.expander(_t(lang,'배치·시점별 전체표 · 셀을 눌러 상세 보기','Full batch / time-point table · select a cell for detail'),expanded=False):
        event=st.dataframe(frame,hide_index=True,width='stretch',height=min(650,44+64*len(visible)),row_height=64,
                       column_config={frame.columns[0]:st.column_config.TextColumn(width=65),
                                      frame.columns[1]:st.column_config.TextColumn(width=170),
                                      frame.columns[2]:st.column_config.TextColumn(width=280),
                                      frame.columns[3]:st.column_config.TextColumn(width=240),
                                      frame.columns[4]:st.column_config.TextColumn(width=135)},
                       on_select='rerun',selection_mode='single-cell',key=key)
    selected=_navigation(visible,event,prefix,key,final=True)
    st.session_state[f'{prefix}_selected_id']=selected['id'] if selected else None
    st.session_state[f'{prefix}_selected_record_ids']=[row.get('id') for row in selected['records']] if selected else []
    if selected:
        _detail(selected,lang,prefix,fingerprint)
    return selected
