"""Purpose, orientation, and task guidance for the existing VCC workbench."""
from base64 import b64encode
from html import escape
from pathlib import Path
from typing import Callable

import streamlit as st


COPY = {
    "ko": {
        "title": "CMC 검토를 한눈에",
        "description": "DMF·CTD 문서와 시험 결과를 검토하고, 보완할 항목을 메모로 정리하세요.",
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
        "sample_note": "예시 자료로 시작합니다. 실제 검토에는 프로젝트 자료를 입력하세요.",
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
        "title": "CMC review at a glance",
        "description": "Review DMF / CTD documents and test results, then capture follow-up in a memo.",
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
        "sample_note": "Example data is prefilled. Add your project evidence for an actual review.",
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

STYLE = """
<style>
.block-container {max-width:1220px; padding-top:4.5rem; padding-bottom:3rem;}
.vcc-guidance {border-left:3px solid #429387; padding:8px 16px; margin:4px 0 16px; color:inherit;}
.vcc-guidance strong {display:block; margin-bottom:5px;}
.vcc-guidance span {font-size:.9rem; line-height:1.65;}
@media(max-width:640px) {
  .block-container {padding-top:4rem; padding-left:1rem; padding-right:1rem;}
}
</style>
"""

LANDING_STYLE = """
<style>
.vcc-brand {
  display:flex;
  align-items:center;
  gap:10px;
  font-size:1.14rem;
  font-weight:800;
  letter-spacing:-.025em;
  padding:6px 0;
}
.vcc-brand-mark {
  display:grid;
  place-items:center;
  width:34px;
  height:34px;
  border-radius:10px;
  background:linear-gradient(135deg, #174c56, #207970);
}
.vcc-brand-mark::after {
  content:"";
  width:14px;
  height:8px;
  border-left:2px solid #dbf9f2;
  border-bottom:2px solid #dbf9f2;
  transform:rotate(-45deg) translate(1px, -1px);
}
.vcc-hero {
  display:grid;
  grid-template-columns:minmax(0, 1fr) minmax(0, 1.14fr);
  align-items:center;
  gap:clamp(16px, 3vw, 44px);
  isolation:isolate;
  overflow:hidden;
  background:
    radial-gradient(ellipse at 82% 48%, #215b61 0%, transparent 62%),
    linear-gradient(117deg, #0e2937, #143b46);
  border:1px solid #2b5960;
  border-radius:22px;
  padding:clamp(22px, 4vw, 48px);
}
.vcc-hero h1 {
  color:#fff;
  font-size:clamp(1.85rem, 3.65vw, 3.3rem);
  line-height:1.13;
  letter-spacing:-.055em;
  word-break:keep-all;
  margin:0 0 14px;
  padding:0;
}
.vcc-hero p {max-width:40ch; color:#e0eeed; margin:0; line-height:1.65; word-break:keep-all;}
.vcc-hero-visual {
  display:grid;
  place-items:center;
  aspect-ratio:2 / 1;
  width:100%;
  max-width:600px;
  margin-inline:auto;
  isolation:isolate;
}
.vcc-hero-visual img {
  display:block;
  width:100%;
  height:100%;
  min-height:0;
  object-fit:contain;
  filter:drop-shadow(0 12px 22px #0e223f40);
  animation:vcc-scene-in 850ms ease-out both;
}
.vcc-hero-visual img.vcc-hero-fallback {width:42%; height:auto; aspect-ratio:1;}
.st-key-vcc_landing_entry {margin-top:12px;}
.st-key-vcc_reference_lookup {
  padding:14px 16px 16px;
  border:1px solid #c5e0da;
  border-radius:14px;
  background:linear-gradient(130deg, #eff9f6, #f9fcfb);
}
.st-key-vcc_reference_lookup [data-testid="stHorizontalBlock"] {
  display:grid;
  grid-template-columns:minmax(0, 1fr) auto;
  align-items:end;
  gap:12px;
}
.st-key-vcc_reference_lookup [data-testid="stColumn"] {
  width:100% !important;
  min-width:0 !important;
}
.st-key-vcc_reference_lookup [data-testid="stWidgetLabel"] p {
  color:#1b4350;
  font-weight:700;
}
.st-key-landing_extract_button button {
  padding:12px;
  border-color:#c5dce9;
  border-radius:12px;
  background:#eef6fb;
  color:#1b4350;
  font-weight:700;
}
.st-key-landing_extract_button button:is(:hover, :focus-visible) {
  border-color:#547f93;
  color:#1b4350;
}
.st-key-landing_extract_button button [data-testid="stMarkdownContainer"],
.st-key-landing_extract_button button p {white-space:normal;}
.vcc-flow {
  --vcc-flow-gap:40px;
  display:grid;
  grid-template-columns:repeat(3, minmax(0, 1fr));
  gap:var(--vcc-flow-gap);
  padding:0;
  margin:0;
  list-style:none;
}
.stMarkdown ol.vcc-flow {padding-inline-start:0; margin:12px 0 4px;}
.vcc-flow li {
  display:flex;
  align-items:center;
  justify-content:center;
  gap:10px;
  min-width:0;
  min-height:58px;
  position:relative;
  margin:0;
  padding:6px 8px;
  border:1px solid #d4e3e6;
  border-radius:13px;
  background:linear-gradient(130deg, #f1f8f7, #fff);
  text-align:center;
  font-size:.9rem;
  line-height:1.3;
  font-weight:680;
  color:#1b4350;
  overflow-wrap:anywhere;
}
.vcc-flow li:nth-child(2) {--vcc-step-delay:320ms;}
.vcc-flow li:nth-child(3) {--vcc-step-delay:640ms;}
.vcc-flow li:not(:last-child)::before,
.vcc-flow li:not(:last-child)::after {
  content:"";
  position:absolute;
  top:50%;
  pointer-events:none;
}
.vcc-flow li:not(:last-child)::before {
  left:calc(100% + 4px);
  width:calc(var(--vcc-flow-gap) - 10px);
  height:2px;
  background:#96b8b9;
  transform:translateY(-50%);
}
.vcc-flow li:not(:last-child)::after {
  right:calc(5px - var(--vcc-flow-gap));
  width:6px;
  height:6px;
  border-top:2px solid #638b91;
  border-right:2px solid #638b91;
  transform:translateY(-50%) rotate(45deg);
}
.vcc-flow img {
  display:block;
  flex:none;
  width:44px;
  height:44px;
  animation:vcc-node-in 550ms var(--vcc-step-delay, 0ms) ease-out both;
}
.vcc-flow-signal {
  position:absolute;
  top:50%;
  left:calc(100% + 3px);
  z-index:1;
  width:6px;
  height:6px;
  border:1px solid #fff;
  border-radius:50%;
  background:#158478;
  opacity:0;
  animation:vcc-link-signal 430ms calc(140ms + var(--vcc-step-delay, 0ms)) ease-in-out both;
}
@keyframes vcc-scene-in {
  from {opacity:.6; transform:translateX(12px);}
  to {opacity:1; transform:translateX(0);}
}
@keyframes vcc-node-in {
  0% {transform:translateY(3px) scale(.9);}
  64% {transform:translateY(-3px) scale(1.04);}
  100% {transform:translateY(0) scale(1);}
}
@keyframes vcc-link-signal {
  0% {opacity:0; transform:translate(0, -50%);}
  20%, 78% {opacity:1;}
  100% {opacity:0; transform:translate(calc(var(--vcc-flow-gap) - 12px), -50%);}
}
.st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {
  display:grid;
  grid-template-columns:repeat(4, minmax(0, 1fr));
  gap:12px;
  align-items:stretch;
}
.st-key-vcc_landing_actions [data-testid="stColumn"] {width:100% !important; min-width:0 !important;}
.st-key-vcc_landing_actions .stButton button {
  width:100%;
  min-height:120px;
  display:grid;
  grid-template-rows:54px minmax(2.4em, auto);
  justify-items:center;
  align-items:center;
  align-content:center;
  gap:6px;
  padding:10px;
  color:#173642;
  background:linear-gradient(145deg, var(--vcc-tile, #f7fafb), #fff 92%);
  border:1px solid #d3e0e4;
  border-radius:15px;
  box-shadow:0 2px 4px #1736420c;
  text-align:center;
  transition:border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease;
}
.st-key-vcc_landing_actions .stButton button[data-testid="stBaseButton-primary"] {
  border-color:#76aaa4;
  background:linear-gradient(145deg, #dcf0ec, #fbfefd 90%);
}
.st-key-vcc_landing_actions .stButton button::before {
  content:"";
  display:block;
  width:54px;
  height:54px;
  background:var(--vcc-art, none) center / contain no-repeat;
  transition:transform 180ms ease;
}
.st-key-vcc_landing_actions .stButton button:is(:hover, :focus-visible) {
  border-color:#2c7774;
  color:#173642;
  box-shadow:0 7px 17px #17364224;
  transform:translateY(-3px);
}
.st-key-vcc_landing_actions .stButton button:is(:hover, :focus-visible)::before {
  transform:translateY(-2px) scale(1.07);
}
.st-key-vcc_landing_actions .stButton button:active {
  transform:translateY(0);
}
.st-key-vcc_landing_actions .stButton button:focus-visible {
  outline:2px solid #143b53;
  outline-offset:2px;
}
.st-key-vcc_landing_actions .stButton button [data-testid="stMarkdownContainer"] {
  white-space:normal;
}
.st-key-vcc_landing_actions .stButton button p {
  color:inherit;
  overflow-wrap:anywhere;
  white-space:normal;
  word-break:keep-all;
  font-size:.9rem;
  font-weight:680;
  line-height:1.25;
  margin:0;
}
.vcc-example {display:grid; grid-template-columns:repeat(3, minmax(0, 1fr)); gap:12px; margin:0;}
[data-testid="stHtml"] dl.vcc-example {padding-inline-start:0;}
.vcc-example > div {
  padding:14px 16px;
  border:1px solid #d7e1e1;
  border-radius:13px;
  background:#fff;
  color:#233e48;
}
.vcc-example > div:nth-child(1) {--vcc-example-ink:#8a531c; --vcc-example-tint:#fff1d9;}
.vcc-example > div:nth-child(2) {--vcc-example-ink:#604791; --vcc-example-tint:#f3ecfd;}
.vcc-example dt {display:flex; align-items:center; gap:8px; font-weight:750; font-size:.88rem;}
.vcc-example-icon {
  display:grid;
  flex:none;
  place-items:center;
  width:26px;
  height:26px;
  border-radius:8px;
  color:var(--vcc-example-ink, #1d6154);
  background:var(--vcc-example-tint, #def4e9);
  font-size:.97rem;
  font-weight:800;
}
.vcc-example dd {margin:6px 0 0 34px; font-size:.9rem; line-height:1.5; word-break:keep-all;}
@media(max-width:820px) {
  .st-key-vcc_landing_actions [data-testid="stHorizontalBlock"] {
    grid-template-columns:repeat(2, minmax(0, 1fr));
  }
}
@media(max-width:600px) {
  .vcc-hero {grid-template-columns:1fr; gap:12px;}
  .vcc-hero-visual {max-width:360px;}
  .st-key-vcc_reference_lookup [data-testid="stHorizontalBlock"] {grid-template-columns:1fr; gap:8px;}
  .vcc-flow {--vcc-flow-gap:18px;}
  .vcc-flow li {flex-direction:column; gap:3px; padding:6px 2px; font-size:.78rem;}
  .vcc-flow img {width:35px; height:35px;}
  .vcc-example {grid-template-columns:1fr; gap:8px;}
}
@media(prefers-reduced-motion:reduce) {
  .vcc-hero-visual img, .vcc-flow img, .vcc-flow-signal {animation:none;}
  .st-key-vcc_landing_actions .stButton button,
  .st-key-vcc_landing_actions .stButton button::before {transition:none;}
  .st-key-vcc_landing_actions .stButton button:is(:hover, :focus-visible),
  .st-key-vcc_landing_actions .stButton button:is(:hover, :focus-visible)::before {transform:none;}
}
</style>
"""

WORKFLOW_ART = Path(__file__).resolve().parent / "assets" / "workflow"
LANDING_ACTIONS = (
    ("start", "landing_enter_button", "intake", "intake", "#eff8f5"),
    ("validation_start", "landing_validation_button", "validation", "validation", "#fdf6eb"),
    ("method", "landing_method_button", "method", "method", "#eff5fd"),
    ("preview", "landing_preview_button", "response", "response", "#f0f7ec"),
)


def workflow_image(name: str) -> str:
    artwork = (WORKFLOW_ART / f"{name}.png").read_bytes()
    return "data:image/png;base64," + b64encode(artwork).decode("ascii")


def landing_hero_image() -> str:
    artwork = WORKFLOW_ART / "review-scene.webp"
    if artwork.is_file():
        source = "data:image/webp;base64," + b64encode(artwork.read_bytes()).decode("ascii")
        return f'<img src="{source}" alt="" decoding="async">'
    return f'<img class="vcc-hero-fallback" src="{workflow_image("dashboard")}" alt="">'


def render_landing(lang: str, go_to_page: Callable, language_selector: Callable) -> None:
    c = COPY[lang]

    def open_reference() -> None:
        st.session_state.reference_query = st.session_state.landing_reference_query.strip()
        go_to_page("reference")

    cards = "".join(
        f'.st-key-{key}{{--vcc-tile:{color};--vcc-art:url("{workflow_image(art)}")}}'
        for _, key, _, art, color in LANDING_ACTIONS
    )
    st.html(STYLE + LANDING_STYLE + "<style>" + cards + "</style>")
    brand, language = st.columns([2, 1], vertical_alignment="center")
    with brand:
        st.markdown(
            '<div class="vcc-brand"><span class="vcc-brand-mark" aria-hidden="true"></span>ToxiGuard VCC</div>',
            unsafe_allow_html=True,
        )
    with language:
        language_selector(lang)

    steps = "".join(
        f'<li><img src="{workflow_image(art)}" width="44" height="44" alt=""><span>{escape(label)}</span>'
        + ('<span class="vcc-flow-signal" aria-hidden="true"></span>' if art != "response" else "")
        + "</li>"
        for art, label in zip(("intake", "dashboard", "response"), c["flow"])
    )
    st.markdown(
        f'<section class="vcc-hero"><div><h1>{escape(c["title"])}</h1>'
        f'<p>{escape(c["description"])}</p></div>'
        f'<div class="vcc-hero-visual" aria-hidden="true">{landing_hero_image()}</div></section>',
        unsafe_allow_html=True,
    )
    with st.container(key="vcc_landing_entry"):
        lookup, tools = st.columns([4, 1.22], vertical_alignment="center")
        with lookup, st.container(key="vcc_reference_lookup"), st.form("vcc_reference_lookup_form", border=False):
            query, compare = st.columns([3, 1], vertical_alignment="bottom")
            query.text_input(c["reference_label"], value=st.session_state.get("reference_query", ""),
                             placeholder=c["reference_example"], max_chars=150, key="landing_reference_query")
            compare.form_submit_button(c["reference_action"], type="primary", width="stretch",
                                       icon=":material/compare_arrows:", on_click=open_reference)
        tools.button(c["extract"], key="landing_extract_button", icon=":material/document_scanner:",
                     width="stretch", on_click=go_to_page, args=("extract",))
    st.markdown(f'<ol class="vcc-flow" role="list">{steps}</ol>', unsafe_allow_html=True)
    st.caption(c["sample_note"])
    with st.container(key="vcc_landing_actions"):
        for column, (label, key, target, _, _) in zip(st.columns(len(LANDING_ACTIONS)), LANDING_ACTIONS):
            column.button(c[label], key=key, width="stretch", type="primary" if target == "intake" else "secondary",
                          on_click=go_to_page, args=(target,))

    st.subheader(c["example"])
    example = "".join(
        f'<div><dt><span class="vcc-example-icon" aria-hidden="true">{symbol}</span>{escape(label)}</dt>'
        f'<dd>{escape(note)}</dd></div>'
        for symbol, (label, note) in zip(("!", "?", "↗"), c["example_rows"])
    )
    st.html(f'<dl class="vcc-example">{example}</dl>')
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
