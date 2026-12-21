"""Purpose, orientation, and task guidance for the existing VCC workbench."""
from html import escape
from typing import Callable

import streamlit as st


COPY = {
    "ko": {
        "title": "시험 기준을 찾고\n위험을 미리 보세요",
        "description": "물질별 기준과 시험방법을 찾고 밸리데이션 결과를 분석합니다. CTD 등 문서 전반에서 위험 신호를 찾아 원문 근거와 확인할 사항을 알려드립니다.",
        "reference_label": "성분명 또는 제품명",
        "reference_example": "예: 텔미사르탄, 트윈스타 40/5",
        "reference_action": "기시법·기준 비교",
        "extract": "문서 추출",
        "flow": ("물질별 기준·시험방법", "밸리데이션 분석", "문서 검증·위험 사전 경고"),
        "start": "문서 검토 시작",
        "validation_start": "밸리데이션 분석하기",
        "method": "분석법 작업공간",
        "preview": "검토 메모 보기",
        "case": "Telmisartan · NORA 연계 사례",
        "sample_note": "계산과 접수 검토표에는 예시가 들어 있습니다. 문서 사전 경고에는 직접 가져온 파일만 사용합니다.",
        "example": "결과물 예시",
        "example_rows": (
            ("근거 공백", "최신 DMF 버전과 참조 권한 확인 필요"),
            ("고객에게 물을 질문", "현재 LoA와 DMF 버전 이력을 제공할 수 있나요?"),
            ("CTD 보완", "3.2.S에 DMF 참조 근거 추가"),
        ),
        "scope": "도구 사용 범위",
        "scope_text": "공개 근거가 부족하면 보유한 규격서와 시험방법을 가져와 검토하세요. 검색한 기준은 밸리데이션에 자동 적용되지 않습니다. 문서 사전 경고는 추출한 범위에서 다시 확인할 문구와 수치를 찾습니다. 경고가 없어도 원문 검토가 필요합니다.",
        "session": "작업 내용은 현재 접속 세션에 유지됩니다. 새로고침이나 접속 종료 전에 검토 메모를 내려받으세요.",
        "sample_banner": "예시에서 시작한 검토 초안 · 기본 제품·문서 상태·시험 수치는 예시입니다. 실제 자료로 수정하고 출처를 확인하세요.",
        "score_note": "준비도와 검토 상태는 입력값을 요약한 내부 점검 지표입니다. 규제기관의 평가나 허가 가능성을 뜻하지 않습니다.",
    },
    "en": {
        "title": "Find test criteria.\nSpot risks early.",
        "description": "Look up methods by substance, analyse validation results and review your CTD or other documents. See where risks appear and what to check before submission.",
        "reference_label": "Active ingredient or product name",
        "reference_example": "e.g. telmisartan, Twynsta 40/5",
        "reference_action": "Compare methods and criteria",
        "extract": "Document extraction",
        "flow": ("Criteria and methods", "Validation analysis", "Document risk alerts"),
        "start": "Start document review",
        "validation_start": "Analyse validation data",
        "method": "Analytical methods",
        "preview": "View the review memo",
        "case": "Telmisartan · NORA linked case",
        "sample_note": "Calculations and intake forms start with examples. Document alerts use only the files you import.",
        "example": "Example output",
        "example_rows": (
            ("Evidence gap", "Current DMF version and right of reference need confirmation"),
            ("Question for the client", "Can you provide the current LoA and DMF version history?"),
            ("CTD action", "Add the DMF reference evidence to 3.2.S"),
        ),
        "scope": "What VCC covers",
        "scope_text": "When public references are incomplete, review your own specifications and methods. Search results are never applied automatically to validation. Alerts flag text and values in the extracted material. Review the original even when no alerts appear.",
        "session": "Work is kept in this browser session. Download your memo before refreshing or ending the session.",
        "sample_banner": "Review draft started from examples · Default product details, document statuses, and test values are examples. Replace them with your evidence and verify the sources.",
        "score_note": "Readiness and review states summarize your inputs for internal review. They are not regulatory assessments or approval probabilities.",
    },
}

from vcc_design import SHELL_STYLE as STYLE, LANDING_STYLE


def landing_hero_image(lang: str = "en") -> str:
    from vcc_landing_visuals import landing_scene_html
    return landing_scene_html(lang,animate=st.session_state.get('vcc_motion_preference',True),replay_token=st.session_state.get('vcc_landing_replay_token',0))


def render_landing(lang: str, go_to_page: Callable, language_selector: Callable) -> None:
    c = COPY[lang]

    def open_reference() -> None:
        st.session_state.reference_query = st.session_state.landing_reference_query.strip()
        go_to_page("reference")

    st.html(STYLE + LANDING_STYLE)
    brand, replay = st.columns([2, 1], vertical_alignment="center")
    with brand:
        st.markdown(
            '<div class="vcc-brand"><span class="vcc-brand-mark" aria-hidden="true"></span><div class="vcc-brand-copy"><span>ToxiGuard VCC</span><small>Validation &amp; CMC Review</small></div></div>',
            unsafe_allow_html=True,
        )
    with replay:
        def replay_scene():
            st.session_state['vcc_landing_replay_token']=st.session_state.get('vcc_landing_replay_token',0)+1
        st.button('근거 흐름 재생' if lang=='ko' else 'Replay evidence flow',key='landing_replay_button',icon=':material/replay:',
                  disabled=not st.session_state.get('vcc_motion_preference',True),on_click=replay_scene,width='stretch')

    st.html(
        f'<section class="vcc-hero"><div><div class="vcc-hero-eyebrow">NORA × VCC / VALIDATION &amp; CMC REVIEW</div><h1>{escape(c["title"])}</h1>'
        f'<p>{escape(c["description"])}</p></div>'
        f'<div class="vcc-hero-visual">{landing_hero_image(lang)}</div></section>'
    )
    ko = lang == "ko"
    details = (
        "성분명이나 제품명으로 원료와 완제의 기준·시험방법을 출처별로 비교하세요." if ko else
        "Compare substance and product specifications and test methods by source.",
        "Excel 원자료나 직접 입력한 값으로 직선성·정확성·정밀성을 확인하세요." if ko else
        "Check linearity, accuracy and precision with Excel data or manual entries.",
        "본문과 표에서 ML로 위험 문구를 찾고 기준 이탈과 문서 간 차이를 확인하세요." if ko else
        "Scan text and tables with ML, check numerical limits and compare documents.",
    )
    with st.container(key="vcc_paths"):
        for index, (column, title, detail) in enumerate(zip(st.columns(3), c["flow"], details)):
            with column:
                st.html(f'<div class="vcc-path"><h2><span>0{index+1}</span>{escape(title)}</h2><p>{escape(detail)}</p></div>')
                if index == 0:
                    with st.form("vcc_reference_lookup_form", border=False):
                        st.text_input(c["reference_label"], value=st.session_state.get("reference_query", ""),
                                      placeholder=c["reference_example"], max_chars=150, key="landing_reference_query",
                                      label_visibility="collapsed")
                        st.form_submit_button(c["reference_action"], type="primary", width="stretch",
                                              icon=":material/search:", on_click=open_reference)
                elif index == 1:
                    st.html('<div class="vcc-path-input">XLSX &nbsp; / &nbsp; XLS &nbsp; / &nbsp; ' + ('직접 입력' if ko else 'Manual entry') + '</div>')
                    st.button(c["validation_start"], key="landing_validation_button", icon=":material/analytics:",
                              width="stretch", on_click=go_to_page, args=("validation",))
                else:
                    st.html('<div class="vcc-path-input">PDF &nbsp; / &nbsp; DOCX &nbsp; / &nbsp; XLSX &nbsp; / &nbsp; TXT</div>')
                    st.button("문서 검토·위험 확인" if ko else "Review documents and risks", key="landing_ctd_button",
                              icon=":material/policy:", width="stretch", on_click=go_to_page, args=("ctd",))
    st.caption("공개 조회 시 검색어가 외부 기관에 전달될 수 있습니다. 비공개 물질은 문서 검토에서 보유 자료를 사용하세요." if ko else
               "Public searches may send your query to external registries. For confidential substances, use your own files in document review.")
    from vcc_session_visuals import session_snapshot, session_board_html
    snapshot=session_snapshot(st.session_state.get('ctd_reading_documents',[]),st.session_state.get('_ctd_analysis_cache'))
    if not snapshot["documents"]:
        from document_risk_ui import render_demo
        render_demo(lang)
    st.html(session_board_html(snapshot,lang))
    with st.expander("VCC Functional diagram · 전체 업무 흐름" if ko else "VCC Functional diagram · complete workflow", expanded=False):
        from vcc_functional_diagram import diagram_html, diagram_svg
        st.html(diagram_html(lang,animated=st.session_state.get('vcc_motion_preference',True)))
        st.download_button("다이어그램 SVG 받기" if ko else "Download diagram SVG", diagram_svg(lang, animated=False),
                           file_name="VCC_Functional_Diagram.svg", mime="image/svg+xml", key="landing_diagram_download", on_click="ignore")
    with st.expander("VCC 기능 안내 · 입력에서 결과까지" if ko else "VCC feature guide · input to output", expanded=False):
        from vcc_feature_guide import render as render_feature_guide
        render_feature_guide(lang, go_to_page)
    with st.expander("분석법 설정·원인 조사·기타 도구" if ko else "Method setup, investigations and other tools", expanded=False):
        secondary = ((c["method"], "landing_method_button", "method"),
                     ("차이·원인 조사" if ko else "Investigate differences", "landing_studio_button", "studio"),
                     (c["start"], "landing_enter_button", "intake"),
                     (c["preview"], "landing_preview_button", "response"),
                     (c["extract"], "landing_extract_button", "extract"),
                     ("근거·변경 추적" if ko else "Evidence trace", "landing_trace_button", "trace"),
                     (c["case"], "landing_case_button", "case"))
        columns = st.columns(2)
        for index, (label, key, target) in enumerate(secondary):
            columns[index % 2].button(label, key=key, width="stretch", on_click=go_to_page, args=(target,))
    st.caption(c["sample_note"])
    with st.expander(c["scope"]):
        st.write(c["scope_text"])
        st.caption(c["session"])


GUIDANCE = {
    "intake": (("받은 파일을 섹션에 연결하고, 누락된 자료를 요청하세요.", "DMF·CTD 파일을 등록하면 접수 현황이 갱신됩니다. ‘추가자료 요청’에서 고객에게 필요한 자료·담당자·기한을 정리하세요."), ("Link received files to sections and request missing documents.", "Register DMF / CTD files to update receipt. Use Information requests to organize needed documents, owners and due dates.")),
    "documents": (("접수한 원문을 확인하고 판단 근거를 기록하세요.", "파일 접수·누락 현황을 확인한 뒤 ‘원문·확인값 검토’에서 발췌문과 확인값을 기록하고 근거 맵에 적용하세요."), ("Review the received sources and record the evidence.", "Check file receipt and missing sections, then record excerpts and confirmed values in Source and confirmed-value review before applying them to the evidence map.")),
    "dashboard": (("부족한 근거와 우선 확인할 질문을 정리하세요.", "준비도 숫자보다 미해결 항목과 필요한 근거를 먼저 확인하세요. 세부 검토 화면에서 원문·규격·원료 연결성을 검토할 수 있습니다."), ("Prioritize evidence gaps and questions.", "Review unresolved items and evidence requests alongside the scores. Use detailed views for sources, specifications, and API linkage.")),
    "evidence": (("각 CTD 항목을 근거·담당자·다음 행동에 연결하세요.", "출처를 확인한 항목만 상태를 갱신하고, 근거가 부족하면 필요한 자료와 담당자를 기록하세요."), ("Connect each CTD section to evidence and an owner.", "Update status after checking the source. Record the required evidence, owner, and next action for gaps.")),
    "spec": (("규격의 숫자에 설정 근거가 있는지 검토하세요.", "시험항목별 기준, 시험법, 근거 자료를 확인하고 보완할 질문을 기록하세요."), ("Check the evidence behind each specification.", "Review criteria, methods, and supporting evidence, then record unresolved questions.")),
    "dmf": (("원료 자료가 완제의 품질 근거로 연결되는지 확인하세요.", "DMF 항목별 공급자 근거와 신청자 확인 상태를 검토하고 필요한 조치를 정리하세요."), ("Check how API evidence supports the drug product.", "Review supplier evidence, applicant verification, and follow-up actions for each DMF element.")),
    "validation": (("시험항목을 선택하고 실제 수치로 계산을 확인하세요.", "시료 제조 조건과 결과를 입력하고, 판정 규칙·허용기준을 조정하세요. 아래에서 Q14, 유연물질 PDE/TDI, Q3D 등 해당 시험의 검토 항목을 확인할 수 있습니다."), ("Choose a test and check the actual values.", "Enter preparation conditions and results, then adjust review rules and acceptance limits. Review Q14, related-substance PDE/TDI, Q3D and other checks for the selected test below.")),
    "response": (("고객 질문과 CTD 보완사항을 메모로 가져가세요.", "아래 초안에서 출처·담당자·보완 위치를 확인하세요. 검토 메모에는 현재 입력값과 계산 검토 결과가 함께 담깁니다."), ("Take client questions and CTD actions into your meeting.", "Review sources, owners, and CTD locations in the draft. The memo includes current inputs and calculation review results.")),
}


def render_guidance(page: str, lang: str) -> None:
    if page not in GUIDANCE:
        return
    title, detail = GUIDANCE[page][0 if lang == "ko" else 1]
    st.markdown(f'<div class="vcc-guidance"><strong>{escape(title)}</strong><span>{escape(detail)}</span></div>', unsafe_allow_html=True)
