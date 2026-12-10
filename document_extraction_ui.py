"""Extract text from an upload independently of document intake."""
from hashlib import sha256

import streamlit as st

from document_insights import MAX_FILE_BYTES, extract_document
from document_insights_ui import render_insight_result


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
        extract = st.button(
            bi("텍스트 추출", "Extract text"), key="doc_extraction_submit", type="primary",
            icon=":material/document_scanner:", disabled=upload is None,
        )
    if extract and upload is not None:
        content = upload.getvalue()
        with st.spinner(bi("파일에서 텍스트를 추출하고 있습니다…", "Extracting text from the file…")):
            st.session_state[RESULT_KEY] = {
                "file_id": sha256(content).hexdigest(), "name": upload.name,
                "content": content,
                "result": extract_document(upload.name, content),
            }
    if record := st.session_state.get(RESULT_KEY):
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
        render_insight_result(record["file_id"], record["name"], record["result"], lang)
