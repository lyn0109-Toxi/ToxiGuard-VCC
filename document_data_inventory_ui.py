"""Source-complete document data with concise summaries and closed evidence."""
from html import escape
from hashlib import sha256
import json
import math
import re
import pandas as pd
import streamlit as st

from document_data_inventory import TOPICS
from ctd_test_catalog_ui import selected_entry

# Literal mentions only: never infer a limit, batch, storage period or result.
_VALUE = re.compile(r'(?:pH\s*[:=]?\s*\d+(?:\.\d+)?|(?:[<>≤≥~]\s*)?\d+(?:\.\d+)?(?:\s*[–−-]\s*\d+(?:\.\d+)?)?\s*(?:±\s*\d+(?:\.\d+)?\s*)?(?:μg/mL|µg/mL|mg/mL|g/cc|mW/cm2|kDa|rpm|mm|nm|μm|µm|micron|kg|mg|mcg|μg|µg|mL|mbar|kN|minutes?|mins?|seconds?|sec|hours?|hrs?|months?|days?|°\s*C|℃|%)(?:\s*(?:RH|rel\.\s*humidity))?)',re.I)


def _t(lang,ko,en):return ko if lang=='ko' else en


def inventory_fingerprint(inventory):
    payload=[(item['id'],item.get('document_id'),item.get('text',''),[u.get('source_ref',{}) for u in item.get('units',[])]) for item in inventory.get('items',[])]
    return sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()[:14]


def condition_candidates(item):
    """Keep original characters and order; recognition is not verification."""
    return list(dict.fromkeys(match.group(0) for match in _VALUE.finditer(item.get('text',''))))


def topic_summary(item,lang='ko'):
    labels=[TOPICS[key][lang!='ko'] for key in item.get('topics',[]) if key in TOPICS]
    topic=' · '.join(labels) or _t(lang,'문서 내용','Document content')
    if item.get('kind')=='figure':
        return _t(lang,f'{topic} 관련 그림의 문자·조건을 확인할 수 있습니다. 인식값은 원문 대조가 필요합니다.',f'Figure text and conditions related to {topic}. Recognised values require source verification.')
    return _t(lang,f'{topic} 관련 설명입니다. 명시된 숫자·조건을 후보로 표시하며 원문은 근거 패널에서 확인할 수 있습니다.',f'Content related to {topic}. Explicit number/condition mentions appear as candidates; the original is available in the evidence panel.')


def table_frame(item,lang='ko'):
    rows=[[cell.get('raw_text',cell.get('text','')) for cell in row['source_cells']]
          if row.get('source_cells') and len(row['source_cells'])==len(row.get('cells',[]))
          else list(row.get('cells',[])) for row in item.get('rows',[])]
    width=max((len(row) for row in rows),default=0)
    # Pandas pads absent cells with None; actual empty strings, 0 and signs stay intact.
    return pd.DataFrame(rows,columns=[_t(lang,f'열 {i+1}',f'Column {i+1}') for i in range(width)])


def figure_preview(item,records=None):
    """Render only the selected original figure locally; never OCR or rewrite it."""
    if item.get('kind')!='figure':return None
    ref=item.get('source_ref',{});box=ref.get('figure_bbox');page_number=ref.get('page')
    if (type(page_number) is not int or page_number<1 or ref.get('figure_bbox_units')!='pdf_points'
            or not isinstance(box,(list,tuple)) or len(box)!=4
            or not all(isinstance(v,(int,float)) and math.isfinite(v) for v in box)):
        return None
    source=next((r for r in (records or []) if r.get('file_id')==item.get('document_id')),None)
    if not source or not isinstance(source.get('content'),bytes):return None
    document=page=bitmap=None
    try:
        import pypdfium2 as pdfium
        document=pdfium.PdfDocument(source['content'])
        if page_number>len(document):return None
        page=document[page_number-1];width,height=page.get_size()
        if width<=0 or height<=0:return None
        bitmap=page.render(scale=min(2,1800/max(width,height)))
        image=bitmap.to_pil();sx,sy=image.width/width,image.height/height
        bounds=(max(0,math.floor(box[0]*sx)),max(0,math.floor(box[1]*sy)),min(image.width,math.ceil(box[2]*sx)),min(image.height,math.ceil(box[3]*sy)))
        return image.crop(bounds) if bounds[0]<bounds[2] and bounds[1]<bounds[3] else None
    except Exception:
        return None
    finally:
        for handle in (bitmap,page,document):
            if handle is not None:handle.close()


def _origin_cards(relations,lang):
    if not relations:return
    st.markdown('#### '+_t(lang,'관련 성분의 기원·반합성 관계','Origin and semisynthetic relationships'))
    for relation in relations:
        entity=relation.get('entity','')+(' ('+relation['abbr']+')' if relation.get('abbr') else '')
        if relation['kind']=='origin':
            label=_t(lang,'관련 성분 기원','Related-substance origin');value=entity+' ← '+relation.get('origin','')
        else:
            label=_t(lang,'반합성 관계','Semisynthetic relationship');value=entity+' · '+relation.get('link','')+' of '+relation.get('parent','')
        st.html('<article style="border:1px solid #d3e5e4;background:#f2f8f7;border-radius:12px;padding:14px 18px;margin:8px 0"><small style="color:#526d76">'+escape(label)+'</small><p style="margin:6px 0;color:#255563"><b>'+escape(value)+'</b></p><small style="color:#526d76">'+escape(relation.get('document_name','')+' · '+relation.get('location',''))+'</small></article>')
    st.caption(_t(lang,'관련 성분의 기원·체내 역할과 투입 API를 구분합니다. 기원 설명은 API 공급사·배치의 제조 출처를 뜻하지 않습니다.',
                       'Related-substance origin and biological roles remain separate from the input API. Origin statements do not establish its supplier or a batch manufacturing source.'))
    with st.expander(_t(lang,'성분 관계의 원문·출처','Relationship source evidence'),expanded=False):
        for relation in relations:
            st.caption(relation.get('document_name','')+' · '+relation.get('location',''))
            st.code(relation.get('source_text',''),language=None,wrap_lines=True)
            st.code(json.dumps(relation.get('source_ref',{}),ensure_ascii=False),language=None,wrap_lines=True)


def render(inventory,lang='ko',prefix='ctd_document_data',*,records=None):
    coverage=inventory.get('coverage',{});items=inventory.get('items',[])
    st.markdown('### '+_t(lang,'전체 문서 데이터','All document data'))
    st.caption(_t(lang,f'표 {coverage.get("tables",0)}개 · 본문·그림 포함 {coverage.get("data_blocks",0)}개 블록 · 원문 {coverage.get("accounted_units",0)}/{coverage.get("source_units",0)}개 단위 연결. 머리글·바닥글·목차는 별도 보존합니다.',
                       f'{coverage.get("tables",0)} tables · {coverage.get("data_blocks",0)} blocks including prose/figures · {coverage.get("accounted_units",0)}/{coverage.get("source_units",0)} source units accounted for. Headers, footers and contents are retained separately.'))
    signature=inventory_fingerprint(inventory)
    docs={doc['id']:doc.get('name','') for doc in inventory.get('documents',[])}
    document='all'
    if len(docs)>1:
        document=st.selectbox(_t(lang,'문서','Document'),['all',*docs],format_func=lambda key:_t(lang,'전체 문서','All documents') if key=='all' else docs[key],key=f'{prefix}_document_{signature}')
    relations=[r for r in inventory.get('origin_relationships',[]) if document=='all' or r.get('document_id')==document]
    _origin_cards(relations,lang)
    choices=['all']+[topic for topic in TOPICS if any(topic in item.get('topics',[]) for item in items)]
    topic=st.selectbox(_t(lang,'자료 항목','Data category'),choices,format_func=lambda key:_t(lang,'전체','All') if key=='all' else TOPICS[key][lang!='ko'],key=f'{prefix}_topic_{signature}')
    query=st.text_input(_t(lang,'내용 검색','Search content'),placeholder=_t(lang,'성분명, 제조단계, 기준, 단위 등','Ingredient, process step, criterion or unit'),key=f'{prefix}_query_{signature}').strip().casefold()
    from pdf_semantic_data_ui import render as render_structured
    facts=[fact for fact in inventory.get('structured_data',{}).get('facts',[])
           if (document=='all' or fact.get('document_id')==document)
           and (topic=='all' or fact.get('category')==topic)
           and (not query or query in json.dumps({key:fact.get(key) for key in ('entity','attribute','value_raw','context','conditions_raw','batch','medium')},ensure_ascii=False).casefold())]
    render_structured(inventory,facts,lang,prefix=prefix+'_fields')
    with st.expander(_t(lang,'원문 구조 탐색 · 표·본문·그림','Source navigation · tables, prose and figures'),expanded=False):
        _render_source_blocks(inventory,items,document,topic,query,lang,prefix,signature,records)
    st.download_button(_t(lang,'전체 문서 데이터 JSON 받기','Download all document data as JSON'),json.dumps(inventory,ensure_ascii=False,indent=2),file_name='VCC_document_data.json',mime='application/json',key=f'{prefix}_download',on_click='ignore')


def _render_source_blocks(inventory,items,document,topic,query,lang,prefix,signature,records):
    visible=[item for item in items if (document=='all' or item.get('document_id')==document) and (topic=='all' or topic in item.get('topics',[])) and (not query or query in (item.get('text','')+' '+item.get('title','')).casefold())]
    st.session_state[f'{prefix}_selected_id']=None
    st.session_state[f'{prefix}_selected_unit_refs']=[]
    if not visible:
        st.info(_t(lang,'검색 조건에 맞는 자료가 없습니다.','No matching data blocks.'))
    else:
        labels={'table':_t(lang,'표','Table'),'narrative':_t(lang,'본문','Prose'),'figure':_t(lang,'그림 문자 인식','Figure OCR')}
        # Narrative headings are topic labels; raw first sentences stay in closed evidence.
        frame=pd.DataFrame([{
            _t(lang,'분류','Category'):' · '.join(TOPICS[key][lang!='ko'] for key in item.get('topics',[]) if key in TOPICS),
            _t(lang,'데이터 항목','Data block'):item.get('title','') if item['kind']=='table' else _t(lang,'본문 요약','Prose summary') if item['kind']=='narrative' else _t(lang,'그림 데이터','Figure data'),
            _t(lang,'쪽·위치','Page / location'):item.get('location',''),
            _t(lang,'형식','Type'):labels.get(item['kind'],item['kind']),_t(lang,'원문 행','Source rows'):item.get('source_rows',0)
        } for item in visible])
        visible_hash=sha256('|'.join(item['id'] for item in visible).encode()).hexdigest()[:12]
        event=st.dataframe(frame,hide_index=True,width='stretch',height=min(560,40+42*len(frame)),on_select='rerun',selection_mode='single-cell',key=f'{prefix}_table_{signature}_{visible_hash}')
        item=selected_entry(visible,event)
        if item:
            st.session_state[f'{prefix}_selected_id']=item['id']
            st.session_state[f'{prefix}_selected_unit_refs']=[unit.get('source_ref',{}) for unit in item.get('units',[])]
            st.markdown('#### '+(_t(lang,'표 데이터','Table data') if item['kind']=='table' else _t(lang,'본문 요약','Prose summary') if item['kind']=='narrative' else _t(lang,'그림 데이터','Figure data')))
            st.caption(item.get('document_name','')+' · '+item.get('location',''))
            if item['kind']=='table':
                st.dataframe(table_frame(item,lang),hide_index=True,width='stretch')
                st.caption(_t(lang,'표의 빈칸·0·기호·단위와 원문 순서를 유지했습니다. 개발처방·투입량·공정조건을 승인 규격으로 확정하지 않습니다.',
                                   'Blank cells, zeroes, signs, units and source order remain intact. Development formulas, inputs and process conditions are not approved specifications.'))
            else:
                st.write(topic_summary(item,lang))
                candidates=condition_candidates(item)
                if candidates:
                    st.caption(_t(lang,'명시적 숫자·조건 후보 · 원문 대조','Explicit number/condition candidates · verify source'))
                    st.dataframe(pd.DataFrame({_t(lang,'원문 표기','Source mention'):candidates}),hide_index=True,width='stretch')
            if item.get('ocr_unverified'):
                st.caption(_t(lang,'그림·스캔 인식값입니다. 수치·축·단위의 원문 대조가 필요합니다.','Figure/scan recognition requires verification of values, axes and units.'))
            with st.expander(_t(lang,'원문·행별 근거','Original text and row evidence'),expanded=False):
                if item['kind']=='figure':
                    preview=figure_preview(item,records)
                    if preview is not None:
                        st.image(preview,caption=_t(lang,'원본 그림 · 인식값의 숫자·소수점·단위를 대조하세요.','Original figure · verify recognised numbers, decimal points and units.'),width='stretch')
                    else:
                        st.caption(_t(lang,'원본 그림 미리보기를 사용할 수 없습니다. 원본 PDF의 해당 쪽에서 대조하세요.','Original figure preview is unavailable. Inspect this page in the original PDF.'))
                for unit in item.get('units',[]):
                    st.code(unit.get('text',''),language=None,wrap_lines=True)
                    st.code(json.dumps(unit.get('source_ref',{}),ensure_ascii=False),language=None,wrap_lines=True)
    metadata=inventory.get('running_metadata',[])
    if metadata:
        with st.expander(_t(lang,f'머리글·바닥글·목차 · {len(metadata)}개 블록',f'Headers, footers and contents · {len(metadata)} blocks'),expanded=False):
            for item in metadata:
                st.caption(item.get('document_name','')+' · '+item.get('location',''))
                for unit in item.get('units',[]):
                    st.code(unit.get('text',''),language=None,wrap_lines=True)
                    st.code(json.dumps(unit.get('source_ref',{}),ensure_ascii=False),language=None,wrap_lines=True)
