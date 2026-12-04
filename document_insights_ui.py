"""Session-only visual map of automatically extracted CTD evidence."""
from base64 import b64encode
from functools import lru_cache
from html import escape
import json
from pathlib import Path

import streamlit as st

from document_insights import extract_document
from document_trace import source_label

CACHE_KEY = "customer_document_insights"
WORKFLOW_ART = Path(__file__).resolve().parent / "assets" / "workflow"

INSIGHTS_STYLE = """
<style>
.vcc-insight-summary {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: .5rem;
    margin: 0;
}
.vcc-insight-summary div {
    display: grid;
    grid-template-rows: auto 1fr;
    gap: .3rem;
    padding: .72rem .8rem;
    background: linear-gradient(145deg, #fff 12%, #eaf6f3);
    border: 1px solid #d3e5e3;
    border-radius: .75rem;
    color: #183642;
}
.vcc-insight-summary dt {
    grid-row: 2;
    font-size: .79rem;
    line-height: 1.3;
    overflow-wrap: anywhere;
}
.vcc-insight-summary dd {
    grid-row: 1;
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin: 0;
    font-size: clamp(1.2rem, 2.5vw, 1.65rem);
    font-weight: 750;
    line-height: 1.2;
    font-variant-numeric: tabular-nums;
}
.vcc-insight-summary img {width: 32px; height: 32px;}
.vcc-insight-panel-heading {
    display: flex;
    gap: .5rem;
    align-items: center;
}
.vcc-insight-panel-heading img {width: 29px; height: 29px; flex: 0 0 auto;}
[data-testid="stHtml"] .vcc-insight-panel-heading h4 {
    color: #183642;
    margin: 0;
    padding: 0;
    font-size: 1rem;
    line-height: 1.35;
}
[data-testid="stHtml"] ul.vcc-insight-topics {
    list-style: none;
    margin: 0;
    padding: 0;
    display: grid;
    gap: .55rem;
}
.vcc-insight-topics li {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(38px, .65fr) 5ch;
    align-items: center;
    gap: .55rem;
    padding: .35rem .5rem;
    border-radius: .45rem;
    font-size: .88rem;
    line-height: 1.3;
}
.vcc-insight-topics li[aria-current='true'] {
    background: #e6f3ef;
    color: #10463f;
    box-shadow: inset 3px 0 #2a8178;
    font-weight: 700;
}
.vcc-insight-track {
    height: .55rem;
    background: #e2eeeb;
    border-radius: 999px;
}
.vcc-insight-fill {
    display: block;
    height: 100%;
    background: linear-gradient(90deg, #25796f, #3b978a);
    border-radius: inherit;
    transform-origin: left center;
}
.vcc-insight-count {text-align: right; font-variant-numeric: tabular-nums;}
.vcc-insight-location {
    display: inline-block;
    padding: .25rem .5rem;
    border-radius: .35rem;
    background: #faf2e3;
    color: #694b29;
    overflow-wrap: anywhere;
}
@media (max-width: 540px) {
    .vcc-insight-summary div {padding: .6rem;}
    .vcc-insight-summary img {width: 25px; height: 25px;}
}
@media (prefers-reduced-motion: no-preference) {
    .vcc-insight-summary div,
    [class*="st-key-vcc_insight_preview_"] {
        animation: vcc-insight-reveal 320ms ease-out both;
    }
    .vcc-insight-summary div:nth-child(2) {animation-delay: 45ms;}
    .vcc-insight-summary div:nth-child(3) {animation-delay: 90ms;}
    .vcc-insight-fill {
        animation: vcc-insight-grow 480ms cubic-bezier(.2,.75,.3,1) both;
        animation-delay: calc(var(--vcc-insight-order, 0) * 24ms);
    }
    .vcc-insight-topics li[aria-current='true'] {
        animation: vcc-insight-select 300ms ease-out;
    }
}
@keyframes vcc-insight-reveal {
    from {opacity: .6; transform: translateY(4px);}
    to {opacity: 1; transform: translateY(0);}
}
@keyframes vcc-insight-grow {
    from {transform: scaleX(0);}
    to {transform: scaleX(1);}
}
@keyframes vcc-insight-select {
    from {background: #f5f9f8;}
    to {background: #e6f3ef;}
}
</style>
"""


@lru_cache(maxsize=4)
def insight_art(name: str) -> str:
    asset = WORKFLOW_ART / f"{name}.png"
    if not asset.is_file():
        return ""
    encoded = b64encode(asset.read_bytes()).decode("ascii")
    return f'<img src="data:image/png;base64,{encoded}" alt="" width="32" height="32">'


def render_panel_heading(title: str, art: str) -> None:
    st.html(f'<div class="vcc-insight-panel-heading">{insight_art(art)}<h4>{escape(title)}</h4></div>')


def render_topic_chart(topics: list[dict], selected: str, lang: str) -> None:
    ranked_topics = sorted(topics, key=lambda topic: topic["matches"], reverse=True)
    peak = max(ranked_topics[0]["matches"], 1)
    rows = []
    for order, topic in enumerate(ranked_topics):
        count = topic["matches"]
        current = ' aria-current="true"' if topic["key"] == selected else ""
        rows.append(
            f'<li{current}><span>{escape(topic[lang])}</span>'
            '<span class="vcc-insight-track" aria-hidden="true">'
            f'<span class="vcc-insight-fill" style="width:{100 * count / peak:g}%;--vcc-insight-order:{order}"></span></span>'
            f'<span class="vcc-insight-count">{count:,}</span></li>'
        )
    st.html('<ul class="vcc-insight-topics">' + "".join(rows) + '</ul>')


def render_excerpt(evidence: dict) -> None:
    location = evidence["location"]
    reference = source_label(evidence.get("source_ref"))
    if reference and reference != location:
        location += " · " + reference
    st.html(f'<small class="vcc-insight-location">{escape(location)}</small>')
    st.code(evidence["excerpt"], language=None, wrap_lines=True)


def render_insights(state: dict, lang: str) -> None:
    def bi(ko, en):
        return ko if lang == "ko" else en

    st.subheader(bi("문서 분석 요약", "Document insights"))
    # No shared cache: derived document content stays with the file's session.
    cache = st.session_state.setdefault(CACHE_KEY, {})
    for key in list(cache):
        if key not in state["files"]:
            del cache[key]
    if not state["files"]:
        st.info(bi("‘섹션별 파일 접수’에서 문서를 등록하면 분석 결과가 표시됩니다.",
                   "Register a document in Files by section to see its analysis."))
        return
    file_id = st.selectbox(bi("분석할 문서", "Document to analyse"), list(state["files"]),
                          format_func=lambda key: state["files"][key]["name"], key="doc_insights_file")
    item = state["files"][file_id]
    if file_id not in cache:
        with st.spinner(bi("문서의 텍스트와 검토 항목을 추출하고 있습니다…", "Extracting text and review topics…")):
            cache[file_id] = extract_document(item["name"], item["content"])
    result = cache[file_id]
    statuses = {
        "unsupported": ("자동 추출은 PDF·DOCX·XLSX·TXT를 지원합니다. 이 형식은 원본을 확인하거나 지원 형식으로 변환해 등록하세요.", "Automatic extraction supports PDF, DOCX, XLSX and TXT. Inspect this original or convert it to a supported format."),
        "encrypted": ("암호화된 PDF는 추출할 수 없습니다. 암호화되지 않은 사본을 등록하세요.", "Encrypted PDFs cannot be extracted. Register an unencrypted copy."),
        "empty": ("추출 가능한 텍스트가 없습니다. 스캔 PDF는 OCR로 텍스트를 추가한 뒤 등록하세요.", "No extractable text found. For a scanned PDF, add text using OCR before registering it."),
        "limit": ("문서가 자동 추출 처리 한도를 초과했습니다. 필요한 부분을 나눠 등록하세요.", "The document exceeds extraction limits. Register the relevant parts separately."),
        "timeout": ("추출 시간 한도를 초과했습니다. 필요한 부분을 나눠 등록하거나 원본을 확인하세요.", "Extraction timed out. Register smaller parts or inspect the original."),
        "error": ("이 문서의 텍스트를 읽을 수 없습니다. 손상 여부를 확인하거나 지원 형식으로 다시 저장하세요.", "Could not read this document. Check for damage or resave in a supported format."),
    }
    if result["status"] != "ok":
        st.warning(bi(*statuses.get(result["status"], statuses["error"])))
        return
    if result["truncated"]:
        st.warning(bi("일부만 분석했습니다: 최대 PDF 120쪽, 텍스트 30만 자 또는 2,000개 텍스트 블록. 나머지는 별도로 확인하세요.",
                      "Partial analysis: at most 120 PDF pages, 300,000 characters or 2,000 text blocks. Inspect the remaining content separately."))
    topics = {topic["key"]: topic for topic in result["topics"]}
    summary = (
        (bi("약물명 후보", "Drug name candidates"), len(result["drugs"]), "method"),
        (bi("원문의 CTD 섹션", "CTD sections in source"), len(result["sections"]), "intake"),
        (bi("키워드 일치 주제", "Topics with matches"),
         sum(topic["matches"] > 0 for topic in topics.values()), "dashboard"),
    )
    st.html(INSIGHTS_STYLE + '<dl class="vcc-insight-summary">' + "".join(
        f'<div><dt>{escape(label)}</dt><dd>{count}{insight_art(art)}</dd></div>'
        for label, count, art in summary
    ) + '</dl>')
    chart, excerpts = st.columns(2, gap="medium")
    with excerpts.container(border=True):
        render_panel_heading(bi("원문 확인", "Inspect source"), "response")
        topic_key = st.selectbox(bi("검토 주제", "Review topic"), list(topics),
                                format_func=lambda key: topics[key][lang], key="doc_insights_topic")
        topic = topics[topic_key]
        evidence = topic["evidence"]
        with st.container(key=f"vcc_insight_preview_{file_id}_{topic_key}", gap="small"):
            st.caption(topic[f"review_{lang}"])
            if evidence:
                render_excerpt(evidence[0])
            else:
                st.info(bi("분석 범위에서 키워드를 찾지 못했습니다. 원문과 다른 자료도 확인하세요.",
                           "No matching keywords in the analysed text. Check the source and related documents."))
        if len(evidence) > 1:
            additional = len(evidence) - 1
            with st.expander(bi(f"발췌문 {additional}개 더 보기", f"More excerpts ({additional})")):
                for entry in evidence[1:]:
                    render_excerpt(entry)
        from document_trace_ui import render_evidence_capture
        render_evidence_capture(state, file_id, topic, lang)
    with chart.container(border=True):
        render_panel_heading(bi("주제별 키워드 일치", "Keyword matches by topic"), "dashboard")
        st.caption(bi("숫자는 키워드가 나온 텍스트 블록 수입니다. 판정에는 원문 검토가 필요합니다.",
                      "Counts show text blocks with keywords. Review the source before drawing conclusions."))
        render_topic_chart(list(topics.values()), topic_key, lang)
    with st.expander(bi("약물명 후보·CTD 섹션", "Drug name candidates and CTD sections")):
        st.markdown("#### " + bi("약물명·제품명 후보", "Drug / product name candidates"))
        if result["drugs"]:
            for drug in result["drugs"]:
                st.code(f"{drug['name']}\n{drug['location']} · {drug['excerpt']}", language=None, wrap_lines=True)
        else:
            st.caption(bi("명칭 후보를 찾지 못했습니다. 원문의 제품명·주성분 표기를 확인하세요.",
                          "No name candidate found. Check product and active ingredient fields in the source."))
        st.markdown("#### " + bi("원문에서 탐지한 CTD 섹션", "CTD sections detected in source"))
        if result["sections"]:
            for section in result["sections"]:
                st.code(f"{section['section']} · {section['location']}\n{section['excerpt']}", language=None, wrap_lines=True)
        else:
            st.caption(bi("분석 범위에서 CTD 섹션 코드를 찾지 못했습니다.",
                          "No CTD section codes found in the analysed text."))
        st.caption(bi("탐지한 섹션 코드는 원문 표기이며, 파일을 연결한 섹션은 접수 현황에서 확인할 수 있습니다.",
                      "Detected codes come from the source text. Find linked sections in the receipt inventory."))
    st.download_button(bi("추출 결과 내려받기 (JSON)", "Download extracted results (JSON)"),
                       json.dumps({"file_name": item["name"], **result}, ensure_ascii=False, indent=2),
                       file_name="VCC_document_insights.json", mime="application/json", key="doc_insights_download",
                       icon=":material/download:")
    with st.expander(bi("추출된 전체 텍스트 확인", "Inspect extracted text")):
        st.code("\n\n".join(f"[{u['location']}]\n{u['text']}" for u in result["units"]), language=None)
    with st.expander(bi("추출 방식·범위", "Extraction method and scope")):
        st.caption(bi("키워드 추출은 VCC 서버 내부에서 이루어집니다. 판정에는 출처, 근거의 충분성 및 품질 검토가 필요합니다.",
                      "Keyword extraction stays on the VCC server. Review the source, evidence sufficiency and quality before deciding."))
        if item["extension"] == "xlsx":
            st.caption(bi("Excel에서는 저장된 셀 값을 읽습니다. 원본에서 수식과 저장값의 최신성을 확인하세요.",
                          "Extraction reads stored Excel cell values. Check formulas and cached values in the original workbook."))
