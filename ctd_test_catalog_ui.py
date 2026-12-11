"""List-first, selectable quality catalogue for the CTD reading desk."""
from hashlib import sha256
from html import escape
import json

import pandas as pd
import streamlit as st

from ctd_test_catalog import build_test_catalog, filter_test_catalog
from document_intelligence_ui import _control_record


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
    if any(row.get('verification_required') or row.get('source_ref',{}).get('ocr') for row in entry['records']):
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
    st.html('<style>.ctd-test-detail{border-top:2px solid #79a8b2;margin-top:18px;padding:18px 0 4px;animation:ctd-test-open .25s ease-out}.ctd-test-detail small{color:#52717b}.ctd-test-detail h3{margin:8px 0!important;color:#214e5c!important}.ctd-test-detail p{color:#355c66;line-height:1.8;white-space:pre-wrap;overflow-wrap:anywhere}@keyframes ctd-test-open{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}@media(prefers-reduced-motion:reduce){.ctd-test-detail{animation:none}}</style>'
            '<section class="ctd-test-detail"><small>'+escape(_entity(entry.get('entity'),lang)+' · '+_scope(entry,lang))+'</small><h3>'+escape(str(entry.get('test','')))+'</h3>'
            '<p><b>'+_t(lang,'시험기준','Test criterion')+'</b><br>'+escape(str(entry.get('criterion') if _present(entry.get('criterion')) else _t(lang,'이 항목의 적용 기준을 원문에서 확인하세요.','Confirm the applicable criterion in the source.')))+'</p></section>')
    records = entry['records']
    if len(records) <= 4 and not any(row.get('record_kind')=='timepoint_observation' for row in records):
        for offset in range(0,len(records),2):
            for column,row in zip(st.columns(min(2,len(records)-offset)),records[offset:offset+2]):
                with column:
                    _control_record(row,[row],lang)
        return
    frame = pd.DataFrame([{
        _t(lang,'배치','Batch'):row.get('batch',''), _t(lang,'시점','Time point'):row.get('timepoint',''),
        _t(lang,'기재 결과','Reported result'):_result_text(row,lang),
        _t(lang,'원문 확인','Source verification'):_t(lang,'확인 필요','Required') if row.get('verification_required') or row.get('source_ref',{}).get('ocr') else _t(lang,'문서 기재값','Source value'),
        _t(lang,'출처 문서','Source document'):row.get('document_name',''), _t(lang,'원문 위치','Source location'):row.get('location','')
    } for row in records])
    st.dataframe(frame,hide_index=True,width='stretch')
    options=list(range(len(records)))
    def label(index):
        row=records[index]
        return ' · '.join([str(index+1)]+[str(row.get(key)) for key in ('batch','timepoint') if _present(row.get(key))]+[_result_text(row,lang),str(row.get('location',''))])
    point=st.selectbox(_t(lang,'근거를 볼 배치·시점','Batch / time point evidence'),options,format_func=label,
                       key=f'{prefix}_point_{fingerprint}_{entry["id"]}')
    _control_record(records[point],records,lang)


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
        return None
    key=f'{prefix}_table_{catalog_fingerprint(visible)}_{lang}'
    frame=catalog_frame(visible,lang)
    event=st.dataframe(frame,hide_index=True,width='stretch',height=min(650,44+64*len(visible)),row_height=64,
                       column_config={frame.columns[0]:st.column_config.TextColumn(width=65),
                                      frame.columns[1]:st.column_config.TextColumn(width=170),
                                      frame.columns[2]:st.column_config.TextColumn(width=280),
                                      frame.columns[3]:st.column_config.TextColumn(width=240),
                                      frame.columns[4]:st.column_config.TextColumn(width=135)},
                       on_select='rerun',selection_mode='single-cell',key=key)
    selected=selected_entry(visible,event)
    st.session_state[f'{prefix}_selected_id']=selected['id'] if selected else None
    st.session_state[f'{prefix}_selected_record_ids']=[row.get('id') for row in selected['records']] if selected else []
    if selected:
        _detail(selected,lang,prefix,fingerprint)
    return selected
