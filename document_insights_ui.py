"""Session-only visual map of automatically extracted CTD evidence."""
from base64 import b64encode
from functools import lru_cache
from html import escape
import json
from pathlib import Path
import re

import streamlit as st

from document_insights import EXTRACTION_BUILD, extract_document
from document_trace import source_label

CACHE_KEY = "customer_document_insights"
CACHE_BUILD_KEY = "_customer_document_insights_builds"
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

INSIGHTS_STYLE += """
<style>
.vcc-insight-identities {display:flex;flex-wrap:wrap;gap:8px;margin:13px 0 17px;}
.vcc-insight-identity {min-width:0;max-width:100%;border:1px solid #d6e4e8;border-radius:10px;background:#fff;padding:10px 14px;}
.vcc-insight-identity small {display:block;color:#627d8a;font-size:.68rem;line-height:1.5;}
.vcc-insight-identity strong {display:block;font-size:.96rem;line-height:1.6;color:#204b5c;overflow-wrap:anywhere;}
.vcc-insight-topic-summary {color:#214858;min-width:0;}
.vcc-insight-topic-summary .insight-role {color:#69838f;font-size:.69rem;letter-spacing:.03em;margin:0 0 10px;}
.vcc-insight-topic-summary h4 {color:#193c4e;font-size:1.1rem;line-height:1.4;margin:0 0 10px;padding:0;overflow-wrap:anywhere;}
.vcc-insight-topic-summary p {margin:0 0 12px;color:#4f6e7c;font-size:.87rem;line-height:1.75;overflow-wrap:anywhere;}
.vcc-insight-topic-flow {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:15px;margin:15px 0!important;padding:0!important;list-style:none;}
.vcc-insight-topic-flow li {position:relative;border:1px solid #d4e5e6;border-radius:11px;background:#f4faf8;padding:12px;min-width:0;margin:0;}
.vcc-insight-topic-flow li:not(:last-child)::after {content:"";position:absolute;left:100%;width:15px;height:1px;background:#96bdb7;top:50%;}
.vcc-insight-topic-flow b {display:block;font-size:1.5rem;line-height:1.3;font-variant-numeric:tabular-nums;color:#1c5e64;}
.vcc-insight-topic-flow span {display:block;font-size:.71rem;line-height:1.5;color:#557885;margin-top:5px;overflow-wrap:anywhere;}
.vcc-insight-section-chips {display:flex;flex-wrap:wrap;gap:6px;margin:8px 0 13px;}
.vcc-insight-section-chips span {padding:4px 8px;border:1px solid #d5e2ea;border-radius:6px;background:#f2f6fa;color:#426675;font-size:.73rem;}
.vcc-insight-followup {border-left:3px solid #539c92;border-radius:0 9px 9px 0;background:#edf7f3;padding:12px 14px;margin-top:10px;}
.vcc-insight-followup small {display:block;color:#4e7776;font-size:.7rem;margin-bottom:5px;}
.vcc-insight-followup p {margin:0;font-size:.86rem;line-height:1.7;}
@media(max-width:540px) {.vcc-insight-topic-flow{gap:9px}.vcc-insight-topic-flow li{padding:10px 8px}.vcc-insight-topic-flow li:not(:last-child)::after{width:9px}.vcc-insight-topic-flow b{font-size:1.25rem}}
@media(prefers-reduced-motion:no-preference) {.vcc-insight-topic-flow li {animation:vcc-insight-reveal 320ms ease-out 1 backwards}.vcc-insight-topic-flow li:nth-child(2){animation-delay:70ms}.vcc-insight-topic-flow li:nth-child(3){animation-delay:140ms}}
@media(prefers-reduced-motion:reduce) {.vcc-insight-summary div,.vcc-insight-topic-flow li,[class*="st-key-vcc_insight_preview_"]{animation:none!important;transition:none!important;transform:none!important}.st-key-doc_insights_topic [data-testid="stMarkdownContainer"] p::after{animation:none!important;transform:none!important}}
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
    peak = max([int(topic["matches"]) for topic in topics] or [1]) or 1
    css_key = re.sub(r"[^a-zA-Z0-9_-]", "_", key)
    # Streamlit owns the selection and keyboard behavior. Each radio row also
    # shows the size of its deduplicated matching-block count relative to the peak.
    bars = "".join(
        f'.st-key-{css_key} [data-testid="stRadioGroup"] '
        f'> div:nth-child({order + 1}) {{'
        f'--vcc-insight-width:{100 * topic["matches"] / peak:g}%;--vcc-insight-order:{order}'
        '}'
        for order, topic in enumerate(topics)
    )
    st.html(f"<style>{bars}</style>")
    topic_key = st.radio(
        "키워드가 일치한 주제" if lang == "ko" else "Topics with keyword matches",
        list(by_key), format_func=lambda key: f'{_markdown_label(by_key[key][lang])} **{by_key[key]["matches"]:,}**',
        key=key, label_visibility="collapsed",
    )
    return by_key[topic_key]


def _markdown_label(value) -> str:
    """Radio option labels support Markdown: keep supplied labels literal."""
    return re.sub(r"([\\`*_\[\]{}()#+.!|>~-])", r"\\\1", " ".join(str(value).split()))


def _topic_summary(topic: dict, result: dict, lang: str) -> dict:
    """Generated navigation summary, without quoting or adjudicating evidence."""
    locations = {item.get("location") for item in topic.get("evidence", []) if item.get("location")}
    references = [item.get("source_ref") for item in topic.get("evidence", []) if item.get("source_ref")]
    sections = list(dict.fromkeys(str(item.get("section", "")) for item in result.get("sections", [])
                                 if item.get("section") and (item.get("location") in locations
                                 or item.get("source_ref") and item.get("source_ref") in references)))
    count = int(topic.get("matches", 0))
    if lang == "ko":
        summary = f"{topic[lang]} 관련 키워드를 {count:,}개 원문 블록에서 탐지해 검토 대상으로 정리했습니다."
    else:
        summary = f"Keywords for {topic[lang]} were detected in {count:,} source blocks and grouped for review."
    return {"title": str(topic[lang]), "summary": summary, "count": count, "sections": sections,
            "followup": str(topic.get("review_" + lang, ""))}


def _render_topic_summary(topic: dict, result: dict, lang: str) -> None:
    def bi(ko, en):
        return ko if lang == "ko" else en
    summary = _topic_summary(topic, result, lang)
    cards = ((summary["count"], bi("탐지 블록", "Matched blocks")),
             (len(summary["sections"]), bi("함께 탐지한 섹션", "Co-located section codes")),
             ("→", bi("후속 검토", "Follow-up review")))
    st.html('<section class="vcc-insight-topic-summary"><p class="insight-role">'
            + bi("추출 기반 자동 요약", "Generated extraction summary") + '</p>'
            + f'<h4>{escape(summary["title"])}</h4><p>{escape(summary["summary"])}</p>'
            + '<ol class="vcc-insight-topic-flow">' + ''.join(
                f'<li><b>{escape(str(value))}</b><span>{escape(label)}</span></li>' for value, label in cards) + '</ol>'
            + '<div class="vcc-insight-section-chips">' + (''.join(f'<span>{escape(code)}</span>' for code in summary["sections"][:8])
                or f'<span>{bi("직접 연결된 섹션 표기 없음", "No directly linked section code")}</span>') + '</div>'
            + f'<div class="vcc-insight-followup"><small>{bi("다음 확인", "Next check")}</small><p>{escape(summary["followup"])}</p></div></section>')
    st.caption(bi("건수는 키워드가 일치한 원문 블록입니다. 섹션 코드는 연결된 근거에 함께 있는 표기이며, 제출 완전성이나 위험 점수가 아닙니다.",
                  "Counts are keyword-matched source blocks. Section codes are co-located source markings, not completeness or risk scores."))


def render_excerpt(evidence: dict) -> None:
    location = evidence["location"]
    reference = source_label(evidence.get("source_ref"))
    if reference and reference != location:
        location += " · " + reference
    st.html(f'<small class="vcc-insight-location">{escape(location)}</small>')
    st.code(evidence["excerpt"], language=None, wrap_lines=True)


def pdf_needs_refresh(record: dict) -> bool:
    """Old PDF text-only results must not survive an OCR/table reader upgrade."""
    if Path(str(record.get("name", ""))).suffix.lower() != ".pdf" or not record.get("content"):
        return False
    result = record.get("result") or {}
    return (record.get("extraction_build") != EXTRACTION_BUILD
            and result.get("extraction_version") != EXTRACTION_BUILD)


def refresh_pdf_record(record: dict) -> dict:
    """Refresh only a stale PDF, preserving source bytes and successful old text."""
    if not pdf_needs_refresh(record):
        return record
    result = extract_document(record["name"], record["content"], pdf_layout=True)
    previous = record.get("result") or {}
    if result.get("status") != "ok" and previous.get("status") == "ok":
        result = {**previous, "pdf_refresh_error": result.get("status", "error")}
    return {**record, "result": result, "extraction_build": EXTRACTION_BUILD}


def _page_numbers(values) -> list[int]:
    return sorted({value for value in values or [] if type(value) is int and value > 0})


def pdf_reading_summary(result: dict, lang: str) -> tuple[str, list[int]]:
    """Describe recovered text, not merely attempted pages or OCR confidence."""
    total = result.get("pdf_pages")
    if type(total) is not int or total < 1:
        return "", []
    read = [number for number in _page_numbers([unit.get("source_ref", {}).get("page")
            for unit in result.get("units", []) if str(unit.get("text", "")).strip()]) if number <= total]
    ocr = [number for number in _page_numbers(result.get("ocr_pages")) if number <= total]
    tables = result.get("table_count", 0)
    tables = tables if type(tables) is int and tables >= 0 else 0
    missing = set(_page_numbers(result.get("textless_pages"))) - set(ocr)
    for key in ("unreadable_pages", "ocr_unavailable_pages", "ocr_failed_pages", "pending_pages"):
        missing.update(_page_numbers(result.get(key)))
    if lang == "ko":
        summary = f"PDF {total}쪽 중 {len(read)}쪽 읽음 · 표 {tables}개 · 스캔 자동 인식 {len(ocr)}쪽"
    else:
        summary = f"PDF: {len(read)}/{total} pages read · {tables} tables · {len(ocr)} pages recognised by OCR"
    return summary, sorted(number for number in missing if number <= total)


def render_pdf_reading_status(result: dict, lang: str) -> None:
    summary, missing = pdf_reading_summary(result, lang)
    if not summary:
        return
    st.caption(summary)
    if result.get("ocr_pages"):
        st.caption("자동 인식한 숫자·단위·부등호와 표의 연결은 원문 확인 전입니다." if lang == "ko"
                   else "OCR numbers, units, inequalities and table alignment await source verification.")
    figure_regions=result.get('figure_ocr_regions',[])
    if figure_regions:
        st.caption(f"본문·표와 함께 그림 {len(figure_regions)}개 영역의 문자를 읽었습니다. 그림의 숫자·소수점·단위는 원본 대조 전입니다." if lang=='ko'
                   else f"Text from {len(figure_regions)} figure regions supplements native text/tables. Verify numbers, decimals and units against the original.")
    pending_figures=sum(len(result.get(key,[])) for key in ('figure_ocr_failed_regions','figure_ocr_unavailable_regions','figure_ocr_pending_regions'))
    if pending_figures:
        st.caption(f"그림 {pending_figures}개 영역의 자동 읽기를 완료하지 못했습니다. 본문·표는 유지했으며 그림 원본을 확인할 수 있습니다." if lang=='ko'
                   else f"Recognition of {pending_figures} figure regions is incomplete. Native text/tables remain available; inspect the original figures.")
    if result.get("layout_unresolved_tables"):
        count = len(result["layout_unresolved_tables"])
        st.caption(f"표 구조가 불명확한 {count}곳은 본문으로 보존했습니다. 셀별 연결은 원문에서 확인하세요." if lang == "ko"
                   else f"{count} ambiguous table regions were preserved as text. Review cell alignment in the source.")
    if missing:
        pages = ", ".join(map(str, missing[:20])) + (" …" if len(missing) > 20 else "")
        st.warning(("비어 있거나 아직 읽지 못한 쪽: " if lang == "ko" else "Blank or unread pages: ") + pages)
    if result.get("pdf_refresh_error"):
        st.caption("추가 자동 인식을 완료하지 못해 이전에 읽은 본문을 유지했습니다." if lang == "ko"
                   else "Additional recognition could not finish; previously read text was retained.")


def render_insights(state: dict, lang: str) -> None:
    def bi(ko, en):
        return ko if lang == "ko" else en

    st.subheader(bi("문서 분석 요약", "Document insights"))
    # No shared cache: derived document content stays with the file's session.
    cache = st.session_state.setdefault(CACHE_KEY, {})
    builds = st.session_state.setdefault(CACHE_BUILD_KEY, {})
    for key in set(cache) | set(builds):
        if key not in state["files"]:
            cache.pop(key, None)
            builds.pop(key, None)
    if not state["files"]:
        st.info(bi("‘섹션별 파일 접수’에서 문서를 등록하면 분석 결과가 표시됩니다.",
                   "Register a document in Files by section to see its analysis."))
        return
    file_id = st.selectbox(bi("분석할 문서", "Document to analyse"), list(state["files"]),
                          format_func=lambda key: state["files"][key]["name"], key="doc_insights_file")
    item = state["files"][file_id]
    candidate = {**item, "result": cache.get(file_id), "extraction_build": builds.get(file_id)}
    if file_id not in cache or pdf_needs_refresh(candidate):
        with st.spinner(bi("문서의 텍스트와 검토 항목을 추출하고 있습니다…", "Extracting text and review topics…")):
            from nora_character import nora_status_html
            companion=st.empty()
            companion.html(nora_status_html(lang,'reading',animate=st.session_state.get('vcc_motion_preference',True)))
            if file_id in cache:
                cache[file_id] = refresh_pdf_record(candidate)["result"]
            else:
                cache[file_id] = extract_document(item["name"], item["content"], pdf_layout=True)
            builds[file_id] = EXTRACTION_BUILD
            companion.empty()
    def open_ctd():
        from app import go_to_page
        from ctd_review_ui import STATE_KEY
        st.session_state[STATE_KEY] = [{"file_id": file_id, "name": item["name"],
                                       "content": item["content"], "result": cache[file_id],
                                       "extraction_build": builds.get(file_id)}]
        go_to_page("ctd")
    st.button(bi("CTD 섹션 요약·누락 검토로 열기", "Open CTD summaries and evidence gaps"),
              key="doc_insights_ctd", icon=":material/auto_stories:", on_click=open_ctd)
    render_insight_result(file_id, item["name"], cache[file_id], lang, intake_state=state, source_content=item.get('content'))


def render_insight_result(
    file_id: str, name: str, result: dict, lang: str, *, intake_state: dict | None = None,
    source_content: bytes | None = None,
) -> None:
    """Render an extraction result, linking evidence only for intake files."""
    def bi(ko, en):
        return ko if lang == "ko" else en

    standalone = intake_state is None
    prefix = "doc_extraction" if standalone else "doc_insights"
    extension = Path(name).suffix.lower()
    if extension == ".pdf":
        render_pdf_reading_status(result, lang)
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
            message = bi("자동 인식 후에도 읽을 수 있는 본문을 찾지 못했습니다. 원본의 선명도·회전 상태와 읽지 못한 쪽을 확인하세요.",
                         "No readable body was recovered after automatic recognition. Check source clarity, orientation and unread pages.")
        st.warning(message)
        return
    text = "\n\n".join(f"[{unit['location']}]\n{unit['text']}" for unit in result["units"])
    json_data = json.dumps({"file_name": name, **result}, ensure_ascii=False, indent=2)
    matched = sorted((topic for topic in result["topics"] if topic["matches"]),
                     key=lambda topic: topic["matches"], reverse=True)
    unmatched = [topic[lang] for topic in result["topics"] if not topic["matches"]]
    from ctd_review import build_ctd_review
    from ctd_metrics import extract_ctd_metrics
    from document_intelligence_ui import render as render_intelligence
    from document_data_inventory import build_document_inventory
    from document_data_inventory_ui import render as render_document_data
    from document_intelligence import build_document_intelligence
    from pdf_semantic_data import merge_pdf_quality
    from clinical_document import build_clinical_documents
    from ctd_overview import build_document_overview, overview_memo
    from document_summary_ui import render_summary
    records = [{"file_id": file_id, "name": name, "result": result}]
    if isinstance(source_content, bytes):
        records[0]['content'] = source_content
    intelligence_report = build_ctd_review(records, "full")
    intelligence_metrics = extract_ctd_metrics(intelligence_report["sections"])
    intelligence = build_document_intelligence(intelligence_report, intelligence_metrics)
    inventory = build_document_inventory(records, composition=intelligence['quality'].get('composition', []))
    intelligence['quality'] = merge_pdf_quality(intelligence['quality'], inventory)
    clinical=build_clinical_documents(intelligence_report,intelligence)
    overview=build_document_overview(intelligence_report,intelligence_metrics,intelligence,lang,document_data=inventory,clinical_documents=clinical)
    render_summary(overview,intelligence_report,lang,prefix=f'{prefix}_summary_{file_id[:12]}')
    st.download_button(bi('문서 요약 받기','Download document summary'),overview_memo(overview),file_name='VCC_document_summary.txt',mime='text/plain',key=f'{prefix}_summary_download_{file_id[:12]}',on_click='ignore')
    with st.expander(bi('전체 추출 데이터·세부 검토','Full extracted data and detailed review'),expanded=False):
        render_document_data(inventory, lang, prefix=f"{prefix}_data_{file_id[:12]}", records=records)
        render_intelligence(intelligence_report, intelligence_metrics, lang,
                            prefix=f"{prefix}_intelligence_{file_id[:12]}", show_identity=True, intelligence=intelligence)
    topic = None
    with st.expander(bi("문서 주제별 탐색", "Explore document topics"), expanded=False):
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
        if result["drugs"]:
            st.html('<div class="vcc-insight-identities">' + ''.join(
                f'<div class="vcc-insight-identity"><small>{bi("원문 명칭 후보", "Source name candidate")}</small><strong>{escape(str(drug["name"]))}</strong></div>'
                for drug in result["drugs"][:6]) + '</div>')
            if len(result["drugs"]) > 6:
                st.caption(bi("추가 명칭 후보는 근거 원문·출처 상세에서 확인할 수 있습니다.", "Additional name candidates are in Source evidence and provenance."))
        topic = None
        if matched:
            chart, digest = st.columns([1, 1.2], gap="medium")
            with chart.container(border=True):
                render_panel_heading(bi("주제별 분석 내용", "Topics in the analysed text"), "dashboard")
                topic = choose_topic(matched, lang, topic_key)
                st.caption(bi("숫자는 키워드가 일치한 원문 블록 수입니다.", "Counts show source text blocks with matching keywords."))
            with digest.container(border=True):
                with st.container(key=f"vcc_insight_preview_{prefix}_{file_id}_{topic['key']}", gap="small"):
                    _render_topic_summary(topic, result, lang)
        else:
            st.info(bi("분석 범위에서 일치한 주제가 없습니다. 추출한 원문을 확인하세요.",
                       "No topics matched in the analysed text. Inspect the extracted text."))
        if unmatched:
            with st.expander(bi(f"키워드가 일치하지 않은 주제 ({len(unmatched)})", f"Topics without keyword matches ({len(unmatched)})")):
                st.text(" · ".join(unmatched))
                st.caption(bi("분석한 텍스트의 키워드 결과입니다. 해당 주제는 원문과 다른 자료에서 확인하세요.",
                              "Keyword results cover the analysed text. Check the original and related documents for these topics."))
    with st.expander(bi("근거 원문·출처 상세", "Source evidence and provenance"), expanded=False):
        if topic is not None:
            render_panel_heading(topic[lang], "response")
            for evidence in topic.get("evidence", []):
                render_excerpt(evidence)
            if intake_state is not None:
                from document_trace_ui import render_evidence_capture
                render_evidence_capture(intake_state, file_id, topic, lang)
        with st.expander(bi("약물명 후보·CTD 섹션의 원문 위치", "Name candidates and CTD source locations"), expanded=False):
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
                st.caption(bi("분석 범위에서 CTD 섹션 코드를 찾지 못했습니다.", "No CTD section codes found in the analysed text."))
            if not standalone:
                st.caption(bi("탐지한 섹션 코드는 원문 표기이며, 파일을 연결한 섹션은 접수 현황에서 확인할 수 있습니다.",
                              "Detected codes come from the source text. Find linked sections in the receipt inventory."))
        with st.expander(bi("추출된 전체 텍스트 확인", "Inspect extracted text"), expanded=False):
            st.code(text, language=None)
        if standalone:
            txt_column, json_column = st.columns(2)
            txt_column.download_button(bi("추출 텍스트 받기 (TXT)", "Download extracted text (TXT)"), text,
                file_name="VCC_extracted_text.txt", mime="text/plain", key=f"{prefix}_text_download", icon=":material/download:", width="stretch")
            json_column.download_button(bi("추출 결과 받기 (JSON)", "Download extracted results (JSON)"), json_data,
                file_name="VCC_document_insights.json", mime="application/json", key=f"{prefix}_download", icon=":material/download:", width="stretch")
        else:
            st.download_button(bi("추출 결과 내려받기 (JSON)", "Download extracted results (JSON)"), json_data,
                               file_name="VCC_document_insights.json", mime="application/json", key=f"{prefix}_download", icon=":material/download:")
    with st.expander(bi("추출 방식·범위", "Extraction method and scope")):
        st.caption(bi("키워드 추출은 VCC 서버 내부에서 이루어집니다. 판정에는 출처, 근거의 충분성 및 품질 검토가 필요합니다.",
                      "Keyword extraction stays on the VCC server. Review the source, evidence sufficiency and quality before deciding."))
        if extension == ".xlsx":
            st.caption(bi("Excel에서는 저장된 셀 값을 읽습니다. 원본에서 수식과 저장값의 최신성을 확인하세요.",
                          "Extraction reads stored Excel cell values. Check formulas and cached values in the original workbook."))
