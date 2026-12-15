"""Shared CTD / CTA information summaries for both document entry points."""
from hashlib import sha256
from html import escape
import json

import pandas as pd
import streamlit as st

from document_summary_visuals import context_label, entity_label, fact_rows_html, source_flow_html


def _t(lang,ko,en):return ko if lang=='ko' else en


def _token(items):
    return sha256(json.dumps(items,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()[:12]


def _fact_label(fact,lang):
    return str(fact.get('label') or fact.get('label_ko' if lang=='ko' else 'label_en') or fact.get('kind',''))


def fact_frame(facts,lang='ko'):
    return pd.DataFrame([{
        _t(lang,'항목','Field'):_fact_label(f,lang),
        _t(lang,'요약 정보','Summary value'):f.get('value') if f.get('value') not in (None,'') else f.get('text',''),
        _t(lang,'대상','Entity'):entity_label(f.get('entity'),lang),
        _t(lang,'정보 구분','Context'):context_label(f.get('statement_state',f.get('state')),lang),
        _t(lang,'문서','Document'):f.get('document_name',''),
        _t(lang,'섹션','Section'):f.get('section_code',f.get('heading','')),
        _t(lang,'위치','Location'):f.get('location',''),
    } for f in facts])


def _source_rows(fact,report):
    """Find exact source records only; an entire section is never a substitute."""
    ref=fact.get('source_ref') or {}
    section=next((s for s in report.get('sections',[]) if s.get('id')==fact.get('section_id') and s.get('document_id')==fact.get('document_id')),None)
    if not section or not ref:return []
    result=[]
    for key in ('line_sources','source_units'):
        for row in section.get(key,[]) or []:
            if row.get('source_ref')==ref and row.get('text') and row['text'] not in result:
                result.append(row['text'])
    return result


def render_fact_evidence(facts,report,lang='ko',*,prefix='summary_evidence'):
    if not facts:return
    token=_token([(f.get('id'),f.get('document_id'),f.get('section_id'),f.get('source_ref'),f.get('value')) for f in facts])
    with st.expander(_t(lang,'정보별 근거 확인','Inspect a summary fact and its source'),expanded=False):
        selected=st.selectbox(_t(lang,'근거를 볼 정보','Summary fact to inspect'),list(range(len(facts))),
            format_func=lambda i:_fact_label(facts[i],lang)+' · '+str(facts[i].get('value',facts[i].get('text','')))[:90],key=prefix+'_'+token)
        fact=facts[selected]
        st.html(source_flow_html(fact,lang,animate=st.session_state.get('vcc_motion_preference',True)))
        st.html('<p class="vcc-summary-prose">'+escape(str(fact.get('value') if fact.get('value') not in (None,'') else fact.get('text','')))+'</p>')
        st.html('<small>'+escape(' · '.join(str(fact.get(k,'')) for k in ('document_name','location') if fact.get(k)))+'</small>')
        with st.expander(_t(lang,'근거 원문·출처 상세','Source evidence and provenance'),expanded=False):
            rows=_source_rows(fact,report)
            if fact.get('source_text'):
                rows=[fact['source_text']]
            if rows:
                for row in rows:st.code(row,language=None,wrap_lines=True)
            else:
                st.caption(_t(lang,'정확한 원문 행은 표시한 문서·섹션·위치에서 확인하세요.','Inspect the exact source row at the indicated document, section and location.'))
            st.json(fact.get('source_ref',{}),expanded=False)
            contexts=list(fact.get('context_refs') or [])
            for name in ('header_evidence','context_evidence'):
                if isinstance(fact.get(name),dict):contexts.append(fact[name])
            seen=set()
            for context in contexts:
                token=_token(context)
                if token in seen:continue
                seen.add(token)
                st.caption(_t(lang,'단위·열 제목·문맥의 근거','Unit, column-header and context evidence'))
                st.html('<small>'+escape(str(context.get('location','')))+'</small>')
                original=context.get('source_text') or context.get('text')
                lines=[original] if original else _source_rows({**fact,**context},report)
                for line in lines:st.code(line,language=None,wrap_lines=True)
                st.json(context.get('source_ref',{}),expanded=False)


def render_category_details(item,report,lang='ko',*,prefix='ctd_summary'):
    highlights=item.get('highlights') or []
    details=item.get('details') or highlights
    if highlights:
        st.html(fact_rows_html(highlights,lang,animate=st.session_state.get('vcc_motion_preference',True)))
        if len(details)>len(highlights):
            st.caption(_t(lang,f'핵심 {len(highlights)}개 정보입니다. 전체 {len(details)}개는 아래에서 확인할 수 있습니다.',f'{len(highlights)} highlights are shown; all {len(details)} facts remain available below.'))
    if details:
        with st.expander(_t(lang,'이 영역의 상세 요약 정보','Detailed summary facts in this category'),expanded=False):
            st.dataframe(fact_frame(details,lang),hide_index=True,width='stretch')
        render_fact_evidence(details,report,lang,prefix=prefix+'_fact')
    missing=item.get('missing_fields') or []
    if missing:
        with st.expander(_t(lang,'추가로 확인할 정보','Information to follow up'),expanded=False):
            st.caption(_t(lang,'읽은 범위에서 구조화하지 못한 항목입니다. 미제출 또는 규제상 필수자료의 누락 판정이 아닙니다.','These fields were not structured in the read scope; this does not establish non-submission or a regulatory deficiency.'))
            st.dataframe(pd.DataFrame([{_t(lang,'정보','Field'):m.get('label',''),_t(lang,'검토 범위','Scope'):m.get('scope_note','')} for m in missing]),hide_index=True,width='stretch')
    sections=item.get('section_summaries') or []
    if sections:
        with st.expander(_t(lang,'원문 순서로 세부 요약 보기','Detailed summaries in source order'),expanded=False):
            token=_token([(s.get('section_id'),s.get('document_id')) for s in sections])
            selected=st.selectbox(_t(lang,'요약할 문서 섹션','Source section to inspect'),list(range(len(sections))),
                format_func=lambda i:' · '.join(str(sections[i].get(k,'')) for k in ('document_name','section_code','title') if sections[i].get(k)),key=prefix+'_section_'+token)
            section=sections[selected]
            st.html('<small>'+escape(' · '.join(str(section.get(k,'')) for k in ('document_name','location') if section.get(k)))+'</small>')
            facts=section.get('facts') or []
            st.html(fact_rows_html(facts,lang,title=section.get('title',''),limit=12,animate=st.session_state.get('vcc_motion_preference',True)))
            if len(facts)>12:st.dataframe(fact_frame(facts,lang),hide_index=True,width='stretch')
    if item.get('limited') or item.get('coverage',{}).get('limited'):
        st.caption(_t(lang,'요약 범위에 제한이 있습니다. 분할 파일·표·그림의 나머지 내용을 원문에서 확인하세요.','Summary limits apply. Inspect the remaining split files, tables and figures in the source.'))
        omitted=item.get('coverage',{}).get('omitted_fact_count',0)
        if omitted:st.caption(_t(lang,f'요약 상한으로 표시하지 못한 정보 {omitted}개가 있습니다. 전체 추출 데이터와 원문에서 확인하세요.',f'{omitted} facts were omitted by the summary bound; inspect the full extraction and source.'))


def render_summary(overview,report,lang='ko',*,prefix='document_summary'):
    """One category choice opens actual information; detailed sources start closed."""
    choices={item['key']:item for item in overview.get('categories',[])}
    if not choices:return
    st.markdown('### '+_t(lang,'문서 핵심정보','Key document information'))
    key=st.selectbox(_t(lang,'요약 영역','Summary area'),list(choices),format_func=lambda k:choices[k]['title'],key=prefix+'_category')
    item=choices[key]
    st.html('<p class="vcc-summary-prose">'+escape(str(item.get('summary','')))+'</p>')
    render_category_details(item,report,lang,prefix=prefix+'_'+key)
    return key


def render_study_plan(doc,lang='ko',*,prefix='clinical_plan'):
    plan=doc.get('study_plan') or {}
    fields=plan.get('fields') or []
    if not fields or not any(field.get('facts') for field in fields):return
    facts=[]
    for field in fields:
        for fact in field.get('facts',[]):
            facts.append({**fact,'label':field.get('label_ko' if lang=='ko' else 'label_en',field.get('key',''))})
    st.markdown('### '+_t(lang,'임상시험 계획 요약','Clinical trial plan summary'))
    summary=plan.get('summary_ko' if lang=='ko' else 'summary_en')
    if summary:st.html('<p class="vcc-summary-prose">'+escape(str(summary))+'</p>')
    first=[]
    for field in fields:
        values=field.get('facts') or []
        if values:first.append({**values[0],'label':field.get('label_ko' if lang=='ko' else 'label_en',field.get('key',''))})
    st.html(fact_rows_html(first,lang,limit=10,animate=st.session_state.get('vcc_motion_preference',True)))
    st.caption(_t(lang,'이 문서에 기재된 계획입니다. 과거 임상결과·문헌자료와 구분하며 시험 수행이나 승인 완료를 뜻하지 않습니다.','These are plans stated in this document, separate from prior human results and literature; they do not establish execution or approval.'))
    with st.expander(_t(lang,'시험계획 전체 항목','All trial-plan fields'),expanded=False):
        st.dataframe(fact_frame(facts,lang),hide_index=True,width='stretch')
        missing=[f for f in fields if not f.get('facts')]
        if missing:st.caption(_t(lang,'읽은 범위에서 미식별: ','Not identified in the read scope: ')+' · '.join(f.get('label_ko' if lang=='ko' else 'label_en',f.get('key','')) for f in missing))
    render_fact_evidence(facts,{},lang,prefix=prefix+'_evidence')
