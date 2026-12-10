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
.st-key-doc_insights_topic [data-testid="stRadioGroup"] {gap: .35rem;}
.st-key-doc_insights_topic [data-testid="stRadioOption"] {
    display: flex;
    width: 100%;
    min-height: 44px;
    padding: .35rem .5rem;
    border: 1px solid #d8e8e4;
    border-radius: .5rem;
    box-sizing: border-box;
}
.st-key-doc_insights_topic [data-testid="stRadioOption"] > div {width: 100%;}
.st-key-doc_insights_topic [data-testid="stRadioOption"] [data-testid="stMarkdownContainer"] {
    flex: 1;
    min-width: 0;
}
.st-key-doc_insights_topic [data-testid="stRadioOption"]:hover {background: #f3f9f7;}
.st-key-doc_insights_topic [data-testid="stRadioOption"][data-selected="true"] {
    background: #e6f3ef;
    border-color: #8ebcb4;
    box-shadow: inset 3px 0 #2a8178;
}
.st-key-doc_insights_topic [data-testid="stRadioOption"]:has(input:focus-visible) {
    outline: 2px solid #1b655d;
    outline-offset: 2px;
}
.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(32px, .65fr) 4.5ch;
    align-items: center;
    gap: .5rem;
    margin: 0;
    font-size: .88rem;
    line-height: 1.3;
    overflow-wrap: anywhere;
}
.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p::before,
.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p::after {
    content: "";
    grid-area: 1 / 2;
    height: .55rem;
    border-radius: 999px;
}
.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p::before {
    background: #dcebe7;
}
.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p::after {
    width: var(--vcc-insight-width, 0%);
    background: linear-gradient(90deg, #25796f, #3b978a);
    transform-origin: left center;
}
.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] strong {
    grid-area: 1 / 3;
    text-align: right;
    font-variant-numeric: tabular-nums;
}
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
    .st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p::after {
        animation: vcc-insight-grow 480ms cubic-bezier(.2,.75,.3,1) both;
        animation-delay: calc(var(--vcc-insight-order, 0) * 24ms);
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


def choose_topic(topics: list[dict], lang: str, key: str) -> dict:
    by_key = {topic["key"]: topic for topic in topics}
    peak = topics[0]["matches"]
    # Streamlit owns the selection and keyboard behavior. Each radio row also
    # shows the size of its deduplicated matching-block count relative to the peak.
    bars = "".join(
        f'.st-key-{key} [data-testid="stRadioGroup"] '
        f'> div:nth-child({order + 1}) {{'
        f'--vcc-insight-width:{100 * topic["matches"] / peak:g}%;--vcc-insight-order:{order}'
        '}'
        for order, topic in enumerate(topics)
    )
    st.html(f"<style>{bars}</style>")
    topic_key = st.radio(
        "키워드가 일치한 주제" if lang == "ko" else "Topics with keyword matches",
        list(by_key), format_func=lambda key: f'{by_key[key][lang]} **{by_key[key]["matches"]:,}**',
        key=key, label_visibility="collapsed",
    )
    return by_key[topic_key]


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
    def open_ctd():
        from app import go_to_page
        from ctd_review_ui import STATE_KEY
        st.session_state[STATE_KEY] = [{"file_id": file_id, "name": item["name"],
                                       "content": item["content"], "result": cache[file_id]}]
        go_to_page("ctd")
    st.button(bi("CTD 섹션 요약·누락 검토로 열기", "Open CTD summaries and evidence gaps"),
              key="doc_insights_ctd", icon=":material/auto_stories:", on_click=open_ctd)
    render_insight_result(file_id, item["name"], cache[file_id], lang, intake_state=state)


def render_insight_result(
    file_id: str, name: str, result: dict, lang: str, *, intake_state: dict | None = None,
) -> None:
    """Render an extraction result, linking evidence only for intake files."""
    def bi(ko, en):
        return ko if lang == "ko" else en

    standalone = intake_state is None
    prefix = "doc_extraction" if standalone else "doc_insights"
    extension = Path(name).suffix.lower()
    statuses = {
        "unsupported": ("텍스트 추출은 PDF·DOCX·XLSX·TXT를 지원합니다.", "Text extraction supports PDF, DOCX, XLSX and TXT."),
        "encrypted": ("암호화되지 않은 사본을 사용하세요.", "Use an unencrypted copy of the document."),
        "empty": ("추출 가능한 텍스트가 없습니다.", "No extractable text found."),
        "limit": ("파일이 비어 있거나 추출 한도를 초과했습니다. 필요하면 나눠 올려 주세요.", "The file is empty or exceeds extraction limits. Split the document into smaller parts if needed."),
        "timeout": ("추출 시간 한도를 초과했습니다. 필요한 부분을 나눠 올리거나 원본을 확인하세요.", "Extraction timed out. Upload smaller parts or inspect the original."),
        "error": ("이 문서의 텍스트를 읽을 수 없습니다. 손상 여부를 확인하거나 지원 형식으로 다시 저장하세요.", "Could not read this document. Check for damage or resave in a supported format."),
    }
    if result.get("truncated"):
        st.warning(bi("일부만 분석했습니다: 최대 PDF 120쪽, 텍스트 30만 자 또는 2,000개 텍스트 블록. 나머지는 별도로 확인하세요.",
                      "Partial analysis: at most 120 PDF pages, 300,000 characters or 2,000 text blocks. Inspect the remaining content separately."))
    if result["status"] != "ok":
        message = bi(*statuses.get(result["status"], statuses["error"]))
        if result["status"] == "empty" and extension == ".pdf":
            message += bi(" 이미지로 스캔한 PDF라면 OCR로 텍스트를 추가한 사본을 사용하세요.",
                          " For an image-only PDF, use a copy with a text layer added by OCR.")
        st.warning(message)
        return
    text = "\n\n".join(f"[{unit['location']}]\n{unit['text']}" for unit in result["units"])
    json_data = json.dumps({"file_name": name, **result}, ensure_ascii=False, indent=2)
    if standalone:
        txt_column, json_column = st.columns(2)
        txt_column.download_button(
            bi("추출 텍스트 받기 (TXT)", "Download extracted text (TXT)"), text,
            file_name="VCC_extracted_text.txt", mime="text/plain", key=f"{prefix}_text_download",
            icon=":material/download:", width="stretch",
        )
        json_column.download_button(
            bi("추출 결과 받기 (JSON)", "Download extracted results (JSON)"), json_data,
            file_name="VCC_document_insights.json", mime="application/json", key=f"{prefix}_download",
            icon=":material/download:", width="stretch",
        )
        with st.expander(bi("추출 텍스트 보기", "View extracted text")):
            st.code(text, language=None, wrap_lines=True)
    matched = sorted((topic for topic in result["topics"] if topic["matches"]),
                     key=lambda topic: topic["matches"], reverse=True)
    unmatched = [topic[lang] for topic in result["topics"] if not topic["matches"]]
    summary = (
        (bi("약물명 후보", "Drug name candidates"), len(result["drugs"]), "method"),
        (bi("원문의 CTD 섹션", "CTD sections in source"), len(result["sections"]), "intake"),
        (bi("키워드 일치 주제", "Topics with matches"), len(matched), "dashboard"),
    )
    topic_key = f"{prefix}_topic"
    style = INSIGHTS_STYLE.replace(".st-key-doc_insights_topic", f".st-key-{topic_key}")
    st.html(style + '<dl class="vcc-insight-summary">' + "".join(
        f'<div><dt>{escape(label)}</dt><dd>{count}{insight_art(art)}</dd></div>'
        for label, count, art in summary
    ) + '</dl>')
    if matched:
        chart, excerpts = st.columns(2, gap="medium")
        with chart.container(border=True):
            render_panel_heading(bi("주제를 선택해 원문 보기", "Choose a topic to view its source"), "dashboard")
            topic = choose_topic(matched, lang, topic_key)
            st.caption(bi("숫자는 키워드가 일치한 원문 블록 수입니다.", "Counts show source text blocks with matching keywords."))
        with excerpts.container(border=True):
            evidence = topic["evidence"]
            with st.container(key=f"vcc_insight_preview_{prefix}_{file_id}_{topic['key']}", gap="small"):
                render_panel_heading(topic[lang], "response")
                render_excerpt(evidence[0])
                st.caption(topic[f"review_{lang}"])
            if len(evidence) > 1:
                additional = len(evidence) - 1
                with st.expander(bi(f"발췌문 {additional}개 더 보기", f"More excerpts ({additional})")):
                    for entry in evidence[1:]:
                        render_excerpt(entry)
            if intake_state is not None:
                from document_trace_ui import render_evidence_capture
                render_evidence_capture(intake_state, file_id, topic, lang)
    else:
        st.info(bi("분석 범위에서 일치한 주제가 없습니다. 추출한 원문을 확인하세요.",
                   "No topics matched in the analysed text. Inspect the extracted text."))
    if unmatched:
        with st.expander(bi(f"키워드가 일치하지 않은 주제 ({len(unmatched)})", f"Topics without keyword matches ({len(unmatched)})")):
            st.write(" · ".join(unmatched))
            st.caption(bi("분석한 텍스트의 키워드 결과입니다. 해당 주제는 원문과 다른 자료에서 확인하세요.",
                          "Keyword results cover the analysed text. Check the original and related documents for these topics."))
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
        if not standalone:
            st.caption(bi("탐지한 섹션 코드는 원문 표기이며, 파일을 연결한 섹션은 접수 현황에서 확인할 수 있습니다.",
                          "Detected codes come from the source text. Find linked sections in the receipt inventory."))
    if not standalone:
        st.download_button(bi("추출 결과 내려받기 (JSON)", "Download extracted results (JSON)"), json_data,
                           file_name="VCC_document_insights.json", mime="application/json", key=f"{prefix}_download",
                           icon=":material/download:")
        with st.expander(bi("추출된 전체 텍스트 확인", "Inspect extracted text")):
            st.code(text, language=None)
    with st.expander(bi("추출 방식·범위", "Extraction method and scope")):
        st.caption(bi("키워드 추출은 VCC 서버 내부에서 이루어집니다. 판정에는 출처, 근거의 충분성 및 품질 검토가 필요합니다.",
                      "Keyword extraction stays on the VCC server. Review the source, evidence sufficiency and quality before deciding."))
        if extension == ".xlsx":
            st.caption(bi("Excel에서는 저장된 셀 값을 읽습니다. 원본에서 수식과 저장값의 최신성을 확인하세요.",
                          "Extraction reads stored Excel cell values. Check formulas and cached values in the original workbook."))
