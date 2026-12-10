"""Purpose, orientation, and task guidance for the existing VCC workbench."""
from html import escape
from typing import Callable

import streamlit as st


COPY = {
    "ko": {
        "title": "CMC 근거를 연결하고,\n검토를 명확하게.",
        "description": "문서와 시험 결과를 같은 맥락에서 검토하세요. 원문부터 확인값, 보완사항까지 근거가 이어집니다.",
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
        "title": "A clearer path\nthrough CMC evidence.",
        "description": "Bring documents and test results into context. Connect each source to checked values and the next review action.",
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

from vcc_design import SHELL_STYLE as STYLE, LANDING_STYLE, hero_visual


LANDING_ACTIONS = (
    ("start", "landing_enter_button", "intake"),
    ("validation_start", "landing_validation_button", "validation"),
    ("method", "landing_method_button", "method"),
    ("preview", "landing_preview_button", "response"),
)


def landing_hero_image(lang: str = "en") -> str:
    return hero_visual(lang)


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
        f'<section class="vcc-hero"><div><div class="vcc-hero-eyebrow">CONNECTED EVIDENCE. CLEARER REVIEW.</div><h1>{escape(c["title"])}</h1>'
        f'<p>{escape(c["description"])}</p></div>'
        f'<div class="vcc-hero-visual" aria-hidden="true">{landing_hero_image(lang)}</div></section>'
    )
    st.caption(c["sample_note"])
    with st.container(border=True, key="vcc_studio_entry"):
        studio_intro, studio_action = st.columns([3, 1.3], vertical_alignment="center")
        with studio_intro:
            st.markdown("### " + ("근거를 잇고, 차이의 원인을 찾다" if lang == "ko" else "Connect sources and investigate the cause"))
            st.caption("항목 선택 → 원문 근거 → 가설과 검증 → 배치·문서 영향 → 검토 기록" if lang == "ko" else "Choose a topic → source evidence → hypotheses and checks → impact → review record")
        studio_action.button("검토 스튜디오 열기" if lang == "ko" else "Open review studio", key="landing_studio_button", icon=":material/account_tree:",
                             width="stretch", type="primary", on_click=go_to_page, args=("studio",))
    action_icons = {"intake": ":material/folder_open:", "validation": ":material/calculate:", "method": ":material/science:", "response": ":material/description:"}
    with st.container(key="vcc_landing_actions"):
        for column, (label, key, target) in zip(st.columns(len(LANDING_ACTIONS)), LANDING_ACTIONS):
            column.button(c[label], key=key, icon=action_icons[target], width="stretch", type="primary" if target == "intake" else "secondary",
                          on_click=go_to_page, args=(target,))

    with st.container(key="vcc_landing_entry"):
        lookup, tools = st.columns([4, 1.22], vertical_alignment="center")
        with lookup, st.container(key="vcc_reference_lookup"), st.form("vcc_reference_lookup_form", border=False):
            query, compare = st.columns([3, 1], vertical_alignment="bottom")
            query.text_input(c["reference_label"], value=st.session_state.get("reference_query", ""),
                             placeholder=c["reference_example"], max_chars=150, key="landing_reference_query")
            compare.form_submit_button(c["reference_action"], type="primary", width="stretch",
                                       icon=":material/compare_arrows:", on_click=open_reference)
        tools.button("CTD 요약·누락 검토" if lang == "ko" else "CTD summaries and gaps", key="landing_ctd_button",
                     icon=":material/auto_stories:", width="stretch", on_click=go_to_page, args=("ctd",))
        tools.button(c["extract"], key="landing_extract_button", icon=":material/document_scanner:",
                     width="stretch", on_click=go_to_page, args=("extract",))
    st.markdown(f'<ol class="vcc-flow" role="list">{steps}</ol>', unsafe_allow_html=True)
    with st.expander("VCC 기능 안내 · 입력에서 결과까지" if lang == "ko" else "VCC feature guide · input to output", expanded=False):
        from vcc_feature_guide import render as render_feature_guide
        render_feature_guide(lang, go_to_page)

    st.markdown(f'<div class="vcc-section-label">{escape(c["example"])}</div>', unsafe_allow_html=True)
    example = "".join(
        f'<div><dt><span class="vcc-example-icon" aria-hidden="true">{symbol}</span>{escape(label)}</dt>'
        f'<dd>{escape(note)}</dd></div>'
        for symbol, (label, note) in zip(("!", "?", "↗"), c["example_rows"])
    )
    st.html(f'<dl class="vcc-example">{example}</dl>')
    with st.container(key="vcc_trace_entry"):
        intro, action = st.columns([3, 1.5], vertical_alignment="center")
        with intro:
            title = "근거·변경 추적" if lang == "ko" else "Evidence & change trace"
            detail = "방법 이력, 시험 실행, 원문 불일치를 연결해 검토하세요." if lang == "ko" else "Connect method history, test runs and source discrepancies."
            st.markdown(f'<div class="vcc-trace-intro"><strong>{title}</strong><p>{detail}</p></div>', unsafe_allow_html=True)
        action.button("추적 작업공간 열기" if lang == "ko" else "Open evidence trace", key="landing_trace_button",
                      icon=":material/hub:", width="stretch", on_click=go_to_page, args=("trace",))
    st.write("")
    st.button(c["case"], key="landing_case_button", on_click=go_to_page, args=("case",))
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
