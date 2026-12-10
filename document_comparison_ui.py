"""Explicit, source-separated comparisons for imported dossier documents."""
from hashlib import sha256
from html import escape
import json
import re

import streamlit as st

from ctd_visuals import observation_timeline
from document_intelligence_ui import dose_graph


CHOICES_KEY = "_vcc_comparison_choices"


def _remember(key):
    st.session_state.setdefault(CHOICES_KEY,{})[key] = st.session_state[key]


def _saved_index(key, options, default=0):
    value=st.session_state.setdefault(CHOICES_KEY,{}).get(key)
    return options.index(value) if value in options else min(default,len(options)-1)


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _value(value, lang):
    if value is None or value == "" or value == []:
        return _t(lang, "미식별 · 원문 확인", "Unidentified · inspect source")
    if isinstance(value, list):
        value = " · ".join(map(str, value))
    value = str(value)
    return value if len(value) <= 600 else _t(lang, "상세 기술 · 근거 패널에서 확인", "Detailed information · inspect evidence")


def _norm(value):
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def comparison_rows(left, right, fields, lang="ko"):
    """Compare source wording only; absent on both sides is never a match."""
    result = []
    for key, ko, en in fields:
        a, b = left.get(key), right.get(key)
        if key == "basis":
            a = "" if a in {"unspecified","ambiguous"} else a
            b = "" if b in {"unspecified","ambiguous"} else b
        missing_a = a is None or a == "" or a == []
        missing_b = b is None or b == "" or b == []
        status = "unidentified" if missing_a or missing_b else "same_wording" if _norm(a) == _norm(b) else "different_wording"
        values = [a,b]
        if key in {"record_kind","proof_status"}:
            names={"detailed_study":_t(lang,"상세 시험 근거","Detailed study evidence"),
                   "summary_row":_t(lang,"목록 행","Summary row"),"source_study_record":_t(lang,"시험 근거","Study evidence"),
                   "unverified":_t(lang,"미검증","Unverified")}
            values=[names.get(str(value),value) for value in values]
        result.append({"label":_t(lang,ko,en), "left":_value(values[0],lang), "right":_value(values[1],lang), "status":status})
    return result


def _board(rows, lang, *, names=None):
    labels = {"same_wording":_t(lang,"동일 표기","Same wording"), "different_wording":_t(lang,"다른 표기 · 범위 확인","Different wording · check scope"),
              "unidentified":_t(lang,"근거 추가 확인","Check evidence")}
    html = '<div class="vcc-compare-board" role="table" aria-label="'+_t(lang,"문서별 원문 표기 비교","Source wording by document")+'">'
    if names:
        html += '<div class="vcc-compare-row vcc-compare-board-heading" role="row"><div class="vcc-compare-label" role="columnheader">'+_t(lang,"비교 항목","Comparison")+'</div>'+''.join('<div class="vcc-compare-value" role="columnheader">'+escape(name)+'</div>' for name in names)+'</div>'
    for row in rows:
        html += f'<article class="vcc-compare-row {row["status"]}" role="row"><div class="vcc-compare-label" role="rowheader">{escape(row["label"])}<small>{labels[row["status"]]}</small></div>'
        html += ''.join(f'<div class="vcc-compare-value" role="cell">{escape(row[side])}</div>' for side in ("left","right"))+'</article>'
    return html+'</div>'


def _source(record, lang):
    with st.expander(_t(lang,"선택 항목의 근거·출처","Selected item evidence"), expanded=False):
        st.text(f"{record.get('document_name','')} · {record.get('location','')}")
        if record.get("excerpt"):
            st.code(record["excerpt"],language=None,wrap_lines=True)
        for key in ("source_ref","header_source_ref","subheader_source_ref","batch_merge_source_ref"):
            if record.get(key):
                st.code(json.dumps({key:record[key]},ensure_ascii=False),language=None,wrap_lines=True)
        for key,sources in record.get("field_sources",{}).items():
            for source in sources:
                st.text(f"{key} · {source.get('location','')}")


def _record_picker(records, document_id, prefix, side, lang, *, detailed=False):
    candidates = [record for record in records if record.get("document_id") == document_id]
    if detailed:
        candidates.sort(key=lambda row:row.get("record_kind")=="summary_row")
    if not candidates:
        st.info(_t(lang,"이 문서에서 해당 항목을 식별하지 못했습니다.","No item identified in this document."))
        return {}
    def label(i):
        row=candidates[i]
        return f"{i+1:02d} · "+" · ".join(str(row.get(key) or "") for key in ("test","study_id","study_type","issue","batch","timepoint") if row.get(key))[:180]
    identity=sha256((document_id+"|"+"|".join(str(row.get("id",i)) for i,row in enumerate(candidates))).encode()).hexdigest()[:12]
    key=f"{prefix}_{side}_{identity}"
    options=list(range(len(candidates)))
    index=st.selectbox(_t(lang,"왼쪽 비교 항목","Left comparison item") if side=="left" else _t(lang,"오른쪽 비교 항목","Right comparison item"),
                       options,index=_saved_index(key,options),format_func=label,key=key,on_change=_remember,args=(key,))
    return candidates[index]


def render(report, metrics, intelligence, lang="ko", *, prefix="ctd_compare"):
    documents=report.get("documents",[])
    if len(documents)<2:
        st.info(_t(lang,"문서 두 개 이상을 가져오면 제품 정보와 선택한 근거를 나란히 비교합니다.","Import at least two documents to compare product information and selected evidence."))
        return
    generation=st.session_state.get(prefix+"_replay",0)
    st.html('''<style>
.vcc-compare-heading{padding:4px 0 14px;margin:10px 0 16px;border-bottom:1px solid #d7e4e7;color:#28596b}.vcc-compare-heading h3{margin:0!important;padding:0!important;font-size:1.15rem!important}.vcc-compare-heading p{font-size:.81rem;line-height:1.8;margin:8px 0 0;color:#526d76}
.vcc-compare-source{padding:12px 0;border-bottom:1px solid #d7e4e7;color:#325f68;margin:4px 0 15px;overflow-wrap:anywhere;font-size:.83rem;line-height:1.8}.vcc-compare-source small{display:block;color:#526d76;font-size:.69rem}
.vcc-compare-board{margin:12px 0 20px;border:1px solid #d7e4e7;border-radius:13px;background:#fff}.vcc-compare-row{display:grid;grid-template-columns:150px minmax(0,1fr) minmax(0,1fr);margin:0;border-bottom:1px solid #e3ebed;background:#fff}.vcc-compare-row:last-child{border-bottom:0;border-radius:0 0 13px 13px}.vcc-compare-label{padding:15px 16px;color:#315866;font-size:.78rem;font-weight:600}.vcc-compare-label small{display:block;color:#526d76;font-size:.65rem;margin-top:6px;font-weight:400}.vcc-compare-value{padding:15px 18px;color:#315866;font-size:.86rem;line-height:1.8;overflow-wrap:anywhere;white-space:pre-wrap}.vcc-compare-row.different_wording{background:#fffbf1;box-shadow:inset 3px 0 #ba8943}.vcc-compare-row.unidentified .vcc-compare-label{color:#526d76}
.vcc-compare-board-heading{position:sticky;top:0;z-index:2;font-weight:650;background:#edf5f3;border-radius:13px 13px 0 0;box-shadow:0 2px 8px #254c580a}.vcc-compare-board-heading .vcc-compare-value{font-size:.8rem}
@media(max-width:700px){.vcc-compare-row{grid-template-columns:1fr 1fr}.vcc-compare-label{grid-column:1/-1}.vcc-compare-value{font-size:.8rem;padding:12px}}
@media(prefers-reduced-motion:no-preference){.vcc-compare-row{animation:vcc-compare-reveal-'''+str(generation)+''' .4s ease-out both}.vcc-compare-row:nth-child(2){animation-delay:.05s}.vcc-compare-row:nth-child(3){animation-delay:.1s}}
@keyframes vcc-compare-reveal-'''+str(generation)+'''{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
</style>''')
    st.html('<header class="vcc-compare-heading"><h3>'+_t(lang,"두 문서, 같은 화면에서","Two documents, one view")+'</h3><p>'+_t(lang,"제품·배치·시점과 원문 근거를 함께 확인하세요. 동일 표기는 적용성·동등성·적합성 확인과 별개입니다.","Inspect product, batch, time point and source evidence together. Matching wording does not establish applicability, equivalence or compliance.")+'</p></header>')
    ids=[document["id"] for document in documents]
    names={document["id"]:document["name"] for document in documents}
    fingerprint=sha256("|".join(ids).encode()).hexdigest()[:12]
    columns=st.columns(2,gap="medium")
    chosen=[]
    for index,(column,side) in enumerate(zip(columns,("left","right"))):
        with column:
            widget_key=f"{prefix}_{fingerprint}_{side}_document"
            document_id=st.selectbox(_t(lang,"왼쪽 문서","Left document") if side=="left" else _t(lang,"오른쪽 문서","Right document"),ids,
                                     index=_saved_index(widget_key,ids,index),format_func=lambda value:names[value]+" · "+value[:6],key=widget_key,on_change=_remember,args=(widget_key,))
            chosen.append(document_id)
            document=next(document for document in documents if document["id"]==document_id)
            st.html('<div class="vcc-compare-source">'+escape(document["name"])+'<small>SHA-256 '+escape(document_id[:16])+'… · '+escape(document.get("status",""))+'</small></div>')
    if chosen[0]==chosen[1]:
        st.caption(_t(lang,"같은 문서 안의 서로 다른 항목도 비교할 수 있습니다.","Different items within one document can also be compared."))
    domains=["identity","quality","nonclinical","resolution"]
    domain_key=prefix+"_domain"
    domain=st.radio(_t(lang,"비교할 정보","Information to compare"),domains,index=_saved_index(domain_key,domains),
                    format_func=lambda key:{"identity":_t(lang,"제품·성분","Product / ingredient"),"quality":_t(lang,"품질·결과","Quality / results"),
                                            "nonclinical":_t(lang,"독성 근거","Toxicology evidence"),"resolution":_t(lang,"이슈·대응","Issues / actions")}[key],horizontal=True,key=domain_key,on_change=_remember,args=(domain_key,))
    if domain=="identity":
        identities=[]
        for document_id in chosen:
            identities.append({field:list(dict.fromkeys(str(row.get("value","")) for row in candidates if row.get("document_id")==document_id))
                               for field,candidates in intelligence["quality"].get("identity",{}).items() if isinstance(candidates,list)})
        fields=[("product","제품","Product"),("ingredient","유효성분","Active ingredient"),("strength","함량","Strength"),
                ("dosage_form","제형","Dosage form"),("manufacturer","제조자","Manufacturer"),("route","투여경로","Route")]
        st.html(_board(comparison_rows(*identities,fields,lang),lang,names=[names[value] for value in chosen]))
    else:
        records = intelligence["quality"]["controls"] if domain=="quality" else intelligence["nonclinical"]["studies"] if domain=="nonclinical" else intelligence["resolution"]["issues"]
        if domain=="quality":
            entities=["substance","product","unassigned"]
            entity_key=prefix+"_entity"
            entity=st.radio(_t(lang,"관리 대상","Controlled entity"),entities,index=_saved_index(entity_key,entities),
                            format_func=lambda key:{"substance":_t(lang,"원료","Substance"),"product":_t(lang,"완제품","Product"),"unassigned":_t(lang,"범위 확인","Scope unassigned")}[key],horizontal=True,key=entity_key,on_change=_remember,args=(entity_key,))
            records=[record for record in records if record.get("entity")==entity]
            fields=[("test","항목","Test"),("criterion","기준","Criterion"),("result","기재 결과","Reported result"),("method","시험법","Method"),
                    ("batch","배치","Batch"),("timepoint","시점","Time point"),("unit","단위","Unit"),("basis","환산 기준","Reporting basis")]
        elif domain=="nonclinical":
            fields=[("record_kind","근거 유형","Record kind"),("study_id","시험번호","Study ID"),("study_type","시험 유형","Study type"),
                    ("species","동물종","Species"),("route","경로","Route"),("duration","기간","Duration"),("doses","용량","Doses"),
                    ("noael","NOAEL","NOAEL"),("outcome","기재 결론","Reported outcome")]
        else:
            fields=[("issue","이슈","Issue"),("cause","문서상 원인·가설","Stated cause / hypothesis"),("action","대응","Action"),
                    ("evidence","보완 근거","Supporting evidence"),("outcome","기재 결과","Reported outcome"),("proof_status","검증 상태","Verification status")]
        selections=[]
        for column,document_id,side in zip(st.columns(2,gap="medium"),chosen,("left","right")):
            with column:
                selections.append(_record_picker(records,document_id,prefix+"_"+domain,side,lang,detailed=domain=="nonclinical"))
        st.html(_board(comparison_rows(*selections,fields,lang),lang,names=[names[value] for value in chosen]))
        for column,record in zip(st.columns(2,gap="medium"),selections):
            with column:
                if record:
                    graph=observation_timeline(records,record,lang) if domain=="quality" else dose_graph(record,lang) if domain=="nonclinical" else ""
                    if graph:
                        st.html(graph)
                    _source(record,lang)
    if st.button(_t(lang,"비교 근거 다시 보기","Replay comparison evidence"),key=prefix+"_replay_button",icon=":material/replay:"):
        st.session_state[prefix+"_replay"]=generation+1
        st.rerun()
    st.caption(_t(lang,"각 항목은 문서별 원문 표기입니다. 다른 문서의 규격을 결과에 자동 적용하거나 공란을 채우지 않습니다.",
                      "Each item preserves its document's wording. Specifications are not applied across documents and blanks are not filled."))
