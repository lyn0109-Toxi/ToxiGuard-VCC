"""Purpose, orientation, and task guidance for the existing VCC workbench."""
from html import escape
from typing import Callable

import streamlit as st


COPY = {
    "ko": {
        "title": "문서의 숫자를,\n근거의 흐름으로.",
        "description": "노라와 함께 CTD·CMC의 제품·품질·독성을 보고, 차이의 근거를 연결하세요.",
        "reference_label": "성분명 또는 제품명",
        "reference_example": "예: 텔미사르탄, 트윈스타 40/5",
        "reference_action": "기시법·기준 비교",
        "extract": "문서 추출",
        "flow": ("자료 입력", "근거 검토", "검토 메모"),
        "start": "문서 검토 시작",
        "validation_start": "계산·밸리데이션",
        "method": "분석법 작업공간",
        "preview": "검토 메모 보기",
        "case": "Telmisartan · NORA 연계 사례",
        "sample_note": "문서·계산 화면은 예시로, 분석법·근거 추적은 빈 작업공간으로 시작합니다.",
        "example": "결과물 예시",
        "example_rows": (
            ("근거 공백", "최신 DMF 버전과 참조 권한 확인 필요"),
            ("고객에게 물을 질문", "현재 LoA와 DMF 버전 이력을 제공할 수 있나요?"),
            ("CTD 보완", "3.2.S에 DMF 참조 근거 추가"),
        ),
        "scope": "도구 사용 범위",
        "scope_text": "시료 제조값으로 농도를 계산하고, 편집 가능한 판정 기준으로 시험 결과를 점검합니다. 원문·확인값, 고객 질문과 CTD 보완사항을 한 메모로 저장할 수 있습니다.",
        "session": "작업 내용은 현재 접속 세션에 유지됩니다. 새로고침이나 접속 종료 전에 검토 메모를 내려받으세요.",
        "sample_banner": "예시에서 시작한 검토 초안 · 기본 제품·문서 상태·시험 수치는 예시입니다. 실제 자료로 수정하고 출처를 확인하세요.",
        "score_note": "준비도와 검토 상태는 입력값을 요약한 내부 점검 지표입니다. 규제기관의 평가나 허가 가능성을 뜻하지 않습니다.",
    },
    "en": {
        "title": "See the data.\nConnect the evidence.",
        "description": "Explore CTD and CMC product, quality and toxicology data with NORA. Trace each difference to its source.",
        "reference_label": "Active ingredient or product name",
        "reference_example": "e.g. telmisartan, Twynsta 40/5",
        "reference_action": "Compare methods and criteria",
        "extract": "Document extraction",
        "flow": ("Add inputs", "Review evidence", "Build a memo"),
        "start": "Start document review",
        "validation_start": "Calculation and validation",
        "method": "Analytical methods",
        "preview": "View the review memo",
        "case": "Telmisartan · NORA linked case",
        "sample_note": "Documents and calculations start with examples; methods and evidence trace start blank.",
        "example": "Example output",
        "example_rows": (
            ("Evidence gap", "Current DMF version and right of reference need confirmation"),
            ("Question for the client", "Can you provide the current LoA and DMF version history?"),
            ("CTD action", "Add the DMF reference evidence to 3.2.S"),
        ),
        "scope": "What VCC covers",
        "scope_text": "Calculate concentrations from sample preparations and check results against editable criteria. Save sources, confirmed values, client questions, and CTD actions in one memo.",
        "session": "Work is kept in this browser session. Download your memo before refreshing or ending the session.",
        "sample_banner": "Review draft started from examples · Default product details, document statuses, and test values are examples. Replace them with your evidence and verify the sources.",
        "score_note": "Readiness and review states summarize your inputs for internal review. They are not regulatory assessments or approval probabilities.",
    },
}

from vcc_design import SHELL_STYLE as STYLE, LANDING_STYLE, line_icon


LANDING_ACTIONS = (
    ("start", "landing_enter_button", "intake"),
    ("validation_start", "landing_validation_button", "validation"),
    ("method", "landing_method_button", "method"),
    ("preview", "landing_preview_button", "response"),
)


def landing_hero_image(lang: str = "en") -> str:
    from nora_character import nora_companion_html
    ko=lang=='ko'
    companion=nora_companion_html(lang, 'idle', caption='', animate=st.session_state.get('vcc_motion_preference',True))
    icons=('M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6',
           'M4 19h16M5 16l4-6 4 2 6-8M5 12l4 2 4-6 6-2',
           'M4 7h6l3 4h7v9H4zM8 14h8M8 17h5')
    labels=(('문서에서','Source'),('차이를 보고','Compare'),('근거로 연결','Trace evidence'))
    chips=''.join('<span class="vcc-scene-chip chip-'+name+'">'+line_icon(icon,color=color)+escape(label[0 if ko else 1])+'</span>' for name,icon,label,color in zip(('source','compare','evidence'),icons,labels,('#308c78','#8878b6','#ba8a4c')))
    return '<div class="vcc-nora-scene">'+companion+chips+'</div>'


def render_landing(lang: str, go_to_page: Callable, language_selector: Callable) -> None:
    c = COPY[lang]

    def open_reference() -> None:
        st.session_state.reference_query = st.session_state.landing_reference_query.strip()
        go_to_page("reference")

    st.html(STYLE + LANDING_STYLE)
    brand, language = st.columns([2, 1], vertical_alignment="center")
    with brand:
        st.markdown(
            '<div class="vcc-brand"><span class="vcc-brand-mark" aria-hidden="true"></span>ToxiGuard VCC</div>',
            unsafe_allow_html=True,
        )
    with language:
        language_selector(lang)

    steps = "".join(
        f'<li style="--delay:{120+index*110}ms"><span class="vcc-flow-number" aria-hidden="true">{index+1:02}</span><span>{escape(label)}</span></li>'
        for index, label in enumerate(c["flow"])
    )
    st.html(
        f'<section class="vcc-hero"><div><div class="vcc-hero-eyebrow">NORA × VCC / VISUAL EVIDENCE WORKSPACE</div><h1>{escape(c["title"])}</h1>'
        f'<p>{escape(c["description"])}</p></div>'
        f'<div class="vcc-hero-visual" aria-hidden="true">{landing_hero_image(lang)}</div></section>'
    )
    ko = lang == "ko"
    actions = (("문서 검토", "Review documents", "제품·품질·독성 요약과 문서 비교", "Product, quality, toxicology and comparison", "landing_ctd_button", "ctd", ":material/auto_stories:"),
               ("분석법·계산", "Methods and calculations", "시험법 설정과 조제·밸리데이션", "Method setup, preparation and validation", "landing_method_button", "method", ":material/science:"),
               ("차이·원인 조사", "Investigate differences", "근거 → 가설 → 검증 → 영향", "Evidence → hypothesis → checks → impact", "landing_studio_button", "studio", ":material/account_tree:"))
    with st.container(key="vcc_landing_actions"):
        for column, (kr, en, kr_detail, en_detail, key, target, icon) in zip(st.columns(3), actions):
            with column:
                st.button(kr if ko else en, key=key, icon=icon, width="stretch", type="primary" if target == "ctd" else "secondary",
                          on_click=go_to_page, args=(target,))
                st.caption(kr_detail if ko else en_detail)
    st.markdown(f'<ol class="vcc-flow" role="list">{steps}</ol>', unsafe_allow_html=True)
    from vcc_session_visuals import session_snapshot, session_board_html
    snapshot=session_snapshot(st.session_state.get('ctd_reading_documents',[]),st.session_state.get('_ctd_analysis_cache'))
    st.html(session_board_html(snapshot,lang))
    with st.expander("VCC Functional diagram · 전체 업무 흐름" if ko else "VCC Functional diagram · complete workflow", expanded=False):
        from vcc_functional_diagram import diagram_html, diagram_svg
        st.html(diagram_html(lang,animated=st.session_state.get('vcc_motion_preference',True)))
        st.download_button("다이어그램 SVG 받기" if ko else "Download diagram SVG", diagram_svg(lang, animated=False),
                           file_name="VCC_Functional_Diagram.svg", mime="image/svg+xml", key="landing_diagram_download", on_click="ignore")
    with st.expander("VCC 기능 안내 · 입력에서 결과까지" if ko else "VCC feature guide · input to output", expanded=False):
        from vcc_feature_guide import render as render_feature_guide
        render_feature_guide(lang, go_to_page)
    with st.expander("기준 조회·문서 접수·기타 도구" if ko else "References, document intake and other tools", expanded=False):
        with st.container(key="vcc_reference_lookup"), st.form("vcc_reference_lookup_form", border=False):
            query, compare = st.columns([3, 1], vertical_alignment="bottom")
            query.text_input(c["reference_label"], value=st.session_state.get("reference_query", ""),
                             placeholder=c["reference_example"], max_chars=150, key="landing_reference_query")
            compare.form_submit_button(c["reference_action"], type="primary", width="stretch",
                                       icon=":material/compare_arrows:", on_click=open_reference)
        secondary = ((c["start"], "landing_enter_button", "intake"),
                     (c["validation_start"], "landing_validation_button", "validation"),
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
    from feedback import render_feedback
    render_feedback(lang)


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
