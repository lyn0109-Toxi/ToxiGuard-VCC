"""Compact document-family and IB reading views; raw evidence starts closed."""
from __future__ import annotations

from html import escape
import pandas as pd
import streamlit as st
from document_summary_ui import render_study_plan

_STATES = {
    "planned_as_stated": ("계획·예정", "Planned"),
    "not_reported_as_stated": ("미수행·자료 없음 언급", "Not performed / unavailable as stated"),
    "literature_or_citation": ("문헌·인용 문맥", "Literature / citation context"),
    "reported_statement": ("결과 관련 기재", "Result-related statement"),
    "document_statement": ("문서 기재", "Source statement"),
}
_CSS = """<style>
.vcc-clinical{--ink:#143d46;--muted:#607980;--mint:#238b7d;color:var(--ink);margin:12px 0 18px}
.vcc-clinical .clinical-head{background:linear-gradient(110deg,#eaf6f1,#edf3fb);border:1px solid #d9e9e5;border-radius:23px;padding:22px 26px}
.clinical-head small{font-size:11px;letter-spacing:1.7px;color:#50877e}.clinical-head h2{font-size:26px;margin:7px 0}.clinical-head p{color:#607980;font-size:13px;margin:0}
.clinical-types{display:flex;flex-wrap:wrap;gap:7px;margin:9px 0}.clinical-types span{background:#eef5f5;border:1px solid #dae9e7;border-radius:20px;padding:6px 11px;font-size:12px}
.clinical-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:9px;margin:13px 0}.clinical-card{background:white;border:1px solid #dae8e7;border-radius:16px;padding:14px 17px;animation:clinical-in .48s ease both}
.clinical-card b{font-size:16px}.clinical-card small{display:block;color:#607980;font-size:11px;margin:5px 0 0}.clinical-track{height:4px;background:#edf2f1;border-radius:8px;margin-top:12px}.clinical-track i{display:block;height:4px;background:#3c9d90;border-radius:8px;width:var(--amount)}
@keyframes clinical-in{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@media(max-width:700px){.clinical-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.clinical-head h2{font-size:21px}}
@media(prefers-reduced-motion:reduce){.clinical-card{animation:none}}
</style>"""


def profile_strip(report, lang="ko"):
    key = "label_ko" if lang == "ko" else "label_en"
    docs = report.get("documents", [])
    tokens = ''.join('<span title="' + escape(str(doc.get('name', '')), quote=True) + '">' + escape(str(doc.get('profile', {}).get(key, ''))) + '</span>' for doc in docs)
    if tokens:
        st.html(_CSS + '<div class="clinical-types" aria-label="Document types">' + tokens + '</div>')


def render(bundle: dict, lang="ko", *, animate=True):
    bi = lambda ko, en: ko if lang == "ko" else en
    docs = [doc for doc in bundle.get("documents", []) if doc.get("profile", {}).get("family") in {"ib", "protocol", "amendment", "template"}]
    if not docs:
        return
    label = "label_ko" if lang == "ko" else "label_en"
    if len(docs) > 1:
        selected = st.selectbox(bi("검토할 CTA·IB 자료", "CTA / IB document to review"), [d["document_id"] for d in docs],
                                format_func=lambda value: next(d["document_name"] for d in docs if d["document_id"] == value), key="ctd_clinical_document")
        doc = next(d for d in docs if d["document_id"] == selected)
    else:
        doc = docs[0]
    product = next((f["value"] for f in doc["metadata"] if f["key"] == "product"), doc["document_name"])
    title = doc["profile"].get(label, "")
    style = _CSS + ("<style>.vcc-clinical .clinical-card{animation:none}</style>" if not animate else "")
    st.html(style + '<section class="vcc-clinical"><div class="clinical-head"><small>VCC / ' + escape(title) + '</small><h2>' + escape(product) + '</h2><p>' + bi('제품·비임상·임상·안전성 정보를 원문 구간별로 연결합니다.', 'Product, nonclinical, human experience and safety data linked to source sections.') + '</p></div></section>')
    if doc["profile"].get("family") in {"amendment", "template"}:
        st.info(bi("변경대비표·양식은 보조자료로 분리했습니다. 변경 전후 값으로 현행 IB의 결과나 판본을 자동 확정하지 않습니다.",
                   "Amendments and forms are supporting documents. Their values do not determine the current IB version or results."))
    meta = [f for f in doc["metadata"] if f["key"] in {"sponsor", "version", "document_id", "ingredient"}]
    if meta:
        unique = list({(f["key"], f["value"]): f for f in meta}.values())
        st.dataframe(pd.DataFrame([{bi("정보", "Field"): f[label], bi("문서 기재값", "Source value"): f["value"],
                                    bi("출처", "Source"): f["location"], bi("인식 상태", "Reading status"): bi("OCR 원문 확인", "Verify OCR") if f.get("ocr_unverified") else bi("텍스트", "Text")} for f in unique]), hide_index=True, width="stretch")
    if doc.get("limited"):
        st.warning(bi("추출·요약 범위에 제한이 있습니다. 원본과 전체 문서 데이터에서 나머지 내용을 확인하세요.",
                      "Extraction or summary limits apply. Check remaining content in the original and full document data."))
    render_study_plan(doc,lang,prefix='ctd_clinical_plan_'+str(doc.get('document_id',''))[:12])
    maximum = max((len(t["facts"]) for t in doc["topics"]), default=1) or 1
    statuses = {"body_located": bi("본문 확인", "Body located"), "heading_only": bi("제목만 확인", "Heading only"),
                "not_identified_in_import": bi("현재 파일에서 미식별", "Not identified in this import")}
    cards = []
    for topic in doc["topics"]:
        count = len(topic["facts"])
        cards.append('<div class="clinical-card" data-topic="' + escape(topic["key"]) + '"><b>' + escape(topic[label]) + '</b><small>' + escape(statuses[topic["status"]]) + ' · ' + str(count) + bi('개 데이터 필드', ' data fields') + '</small><div class="clinical-track" aria-hidden="true"><i style="--amount:' + str(round(100 * count / maximum, 3)) + '%"></i></div></div>')
    with st.expander(bi('주제별 추출 현황','Extraction by topic'),expanded=False):
        st.html('<section class="vcc-clinical"><div class="clinical-grid">' + ''.join(cards) + '</div></section>')
        st.caption(bi("막대는 추출 데이터의 분포입니다. 계획·문헌·개발약 결과는 같은 결과로 합치지 않습니다. 안전성·제출 완결성 판정은 검토 전입니다.",
                      "Bars show the distribution of extracted data. Plans, literature and development-drug results remain separate source statements; safety and submission completeness are unassessed."))
    chosen = st.selectbox(bi("자세히 볼 정보", "Information to inspect"), [t["key"] for t in doc["topics"]],
                          format_func=lambda key: next(t[label] for t in doc["topics"] if t["key"] == key), key="ctd_clinical_topic")
    topic = next(t for t in doc["topics"] if t["key"] == chosen)
    if topic["facts"]:
        facts = topic["facts"]
        st.dataframe(pd.DataFrame([{bi("소주제", "Source subsection"): f["heading"], bi("항목", "Field"): f[label],
                                    bi("기재값", "Stated value"): f["value"], bi("자료 구분", "Statement context"): _STATES[f["state"]][lang != "ko"],
                                    bi("출처", "Source"): f["location"], bi("인식 상태", "Reading status"): bi("OCR 원문 확인", "Verify OCR") if f["ocr_unverified"] else bi("텍스트", "Text")}
                                   for f in facts]), hide_index=True, width="stretch")
        with st.expander(bi("선택 데이터의 원문 근거", "Source evidence for a selected data field"), expanded=False):
            fact_id = st.selectbox(bi("근거를 확인할 항목", "Data field to verify"), [f["id"] for f in facts],
                                   format_func=lambda value: next(f[label] + " · " + f["value"][:80] for f in facts if f["id"] == value), key="ctd_clinical_evidence")
            fact = next(f for f in facts if f["id"] == fact_id)
            st.caption(fact["document_name"] + " · " + fact["location"])
            st.text(fact["source_text"])
            st.json(fact["source_ref"], expanded=False)
    elif topic["status"] == "heading_only":
        st.info(bi("제목은 있으나 이 구간에서 요약할 본문·데이터를 확인하지 못했습니다. 참조 파일과 원본을 확인하세요.",
                   "A heading was found without body data to summarise in this section. Check the original and referenced files."))
    else:
        st.info(bi("현재 추출 범위에서 구조화할 데이터를 찾지 못했습니다. 문서에 자료가 없다는 판정은 아닙니다.",
                   "No structured data was identified in this import scope. This does not establish absence from the dossier."))
    with st.expander(bi("문서 순서와 소주제", "Source order and subsections"), expanded=False):
        st.dataframe(pd.DataFrame([{bi("번호", "Number"): s["source_number"], bi("소주제", "Subsection"): s["title"],
                                    bi("추출 필드", "Fields"): len(s["fact_ids"]), bi("출처", "Source"): s["location"]} for s in doc["sections"]]),
                     hide_index=True, width="stretch")
