"""Extract text from an upload independently of document intake."""
from hashlib import sha256

import streamlit as st

from document_insights import EXTRACTION_BUILD, MAX_FILE_BYTES, extract_document
from document_insights_ui import pdf_needs_refresh, refresh_pdf_record, render_insight_result


RESULT_KEY = "standalone_document_extraction"


def _clear_result() -> None:
    st.session_state.pop(RESULT_KEY, None)


def render(lang: str) -> None:
    def bi(ko, en):
        return ko if lang == "ko" else en

    st.subheader(bi("문서 추출", "Document extraction"))
    with st.container(border=True):
        upload = st.file_uploader(
            bi("추출할 파일", "File to extract"), type=["pdf", "docx", "xlsx", "txt"],
            max_upload_size=MAX_FILE_BYTES // (1024 * 1024),
            key="doc_extraction_upload", on_change=_clear_result,
        )
        st.caption(bi("파일과 추출 결과는 현재 접속 세션에만 보관됩니다.",
                      "Files and extraction results are held in this session."))
        st.caption(bi("PDF의 본문과 표를 읽고 스캔된 쪽은 자동으로 문자 인식합니다.",
                      "PDF text and tables are read, with automatic recognition for scanned pages."))
        extract = st.button(
            bi("텍스트 추출", "Extract text"), key="doc_extraction_submit", type="primary",
            icon=":material/document_scanner:", disabled=upload is None,
        )
    if extract and upload is not None:
        content = upload.getvalue()
        with st.spinner(bi("파일에서 텍스트를 추출하고 있습니다…", "Extracting text from the file…")):
            from nora_character import nora_status_html
            companion=st.empty()
            companion.html(nora_status_html(lang,'reading',animate=st.session_state.get('vcc_motion_preference',True)))
            st.session_state[RESULT_KEY] = {
                "file_id": sha256(content).hexdigest(), "name": upload.name,
                "content": content,
                "result": extract_document(upload.name, content),
                "extraction_build": EXTRACTION_BUILD,
            }
            companion.empty()
    if record := st.session_state.get(RESULT_KEY):
        if pdf_needs_refresh(record):
            with st.spinner(bi("PDF 본문·표와 스캔된 쪽을 다시 읽고 있습니다…", "Reading PDF text, tables and scanned pages…")):
                from nora_character import nora_status_html
                companion=st.empty()
                companion.html(nora_status_html(lang,'reading',animate=st.session_state.get('vcc_motion_preference',True)))
                record = refresh_pdf_record(record)
                st.session_state[RESULT_KEY] = record
                companion.empty()
        st.markdown("#### " + bi("추출 결과", "Extraction results"))
        st.text(record["name"])
        if record.get("content") and record["result"].get("status") == "ok":
            def open_ctd():
                from app import go_to_page
                from ctd_review_ui import STATE_KEY
                st.session_state[STATE_KEY] = [record]
                go_to_page("ctd")
            st.button(bi("이 문서를 CTD 섹션 요약으로 열기", "Open CTD section summaries"),
                      key="doc_extraction_ctd", icon=":material/auto_stories:", on_click=open_ctd)
        if upload is None:
            st.button(bi("추출 결과 지우기", "Clear extraction results"),
                      key="doc_extraction_clear", on_click=_clear_result)
        render_insight_result(record["file_id"], record["name"], record["result"], lang, source_content=record.get('content'))
