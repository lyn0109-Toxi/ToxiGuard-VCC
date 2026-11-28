"""VCC client decision panel. Scenarios reflect entered evidence, not ML or approval probabilities."""
from hashlib import sha256

import streamlit as st
from dissolution_graphs_ui import render as render_graphs
from dissolution_planning import NA, SOURCE, estimate, next_check

COPY = {
    "obtain_method": ("일본 시험법 원본과 적용 기준을 먼저 확인하세요.", "Obtain the original Japanese method and check the applicable criteria first."),
    "repeat_reference": ("일본 대조약 동일 로트의 반복시험 개별 곡선을 확보하세요.", "Obtain individual curves from independent runs of the same Japanese reference lot."),
    "investigate_method": ("대조약도 재현되지 않습니다. 제품 차이를 판단하기 전에 시험법 이전과 분석 변동을 점검하세요.", "Reference results are not reproducible. Investigate method transfer and analytical variation before interpreting product differences."),
    "align_conditions": ("비교 불가. 대조약·시험약의 시험 조건과 채취 시점을 맞추세요.", "Not comparable. Align test conditions and sampling times for both products."),
    "obtain_profiles": ("같은 조건의 시험약·대조약 개별 곡선과 로트 정보를 확보하세요.", "Obtain matched individual profiles and lot information for both products."),
    "apply_criteria": ("조건별 실측 자료를 일본 지침에 따라 검토하고 근거를 기록하세요.", "Review the measured data by condition under Japanese guidance and record the evidence."),
    "review_formulation": ("비교용출 검토에서 기준 미충족이 기록됐습니다. 차이의 반복 여부를 확인하고 제형 재검토 범위를 정하세요.", "Review recorded the dissolution criteria as not met. Check recurrence and scope formulation review."),
    "review_remaining": ("비교용출 기준 충족이 기록됐습니다. 생동성 및 나머지 제출 요건은 별도로 검토하세요.", "Review recorded the dissolution criteria as met. Review BE and other filing requirements separately."),
    NA: ("미확인", "Unknown"),
    "verified": ("원본 확인", "Source verified"),
    "reproducible": ("재현됨", "Reproducible"),
    "unstable": ("재현되지 않음", "Not reproducible"),
    "comparable": ("비교 가능", "Comparable"),
    "mismatch": ("시험 조건 불일치", "Conditions differ"),
    "met": ("전문가 검토: 충족", "Reviewer: met"),
    "not_met": ("전문가 검토: 미충족", "Reviewer: not met"),
}

def render(lang):
    k = lang == "ko"
    def t(ko, en):
        return ko if k else en

    scope = ""

    def pick(key, ko, en, *options):
        nonlocal scope
        widget = "dplan_" + key + "_" + sha256(scope.encode()).hexdigest()[:16]
        value = st.selectbox(t(ko, en), (NA, *options), key=widget,
                             format_func=lambda option: t(*COPY[option]))
        if value == NA:
            return NA
        source = st.text_input(t("근거 문서·위치", "Evidence document and location") + " · " + t(ko, en), key=widget + "_source")
        source = source.strip()
        scope = repr((scope, value, source))
        return value if source else NA

    st.subheader(t("일본 서방제 비교용출 검토", "Japanese extended-release dissolution review"))
    st.caption(t("검토 지원용입니다. 고객 기밀 자료는 공개 앱에 넣지 마세요. 문서·시험 근거의 검증과 최종 판단은 담당자가 수행합니다.",
                 "For review support. Do not enter confidential records into the public app. Reviewers verify sources and make final decisions."))
    scope = st.text_input(t("검토 건 ID (선택, 비기밀)", "Review case ID (optional, non-confidential)"), key="dplan_case").strip()
    scenario_scope = sha256(scope.encode()).hexdigest()[:16]
    st.markdown(t("**현재 판단**", "**Current assessment**"))
    method = pick("method", "일본 시험법 원본", "Japanese method source", "verified")
    repeat = pick("repeat", "동일 대조약 로트 반복시험", "Same-reference-lot repeats", "reproducible", "unstable") if method == "verified" else NA
    comparison = pick("compare", "개별 곡선·로트·시험 조건", "Individual profiles, lots and conditions", "comparable", "mismatch") if repeat == "reproducible" else NA
    criteria = pick("criteria", "실측 결과에 대한 전문가 판정", "Expert review of measured results", "met", "not_met") if comparison == "comparable" else NA
    action = next_check(method, repeat, comparison, criteria)
    if action == "review_remaining":
        st.info(t("비교용출 충족 기록 · 제출 가능 여부 별도", "Dissolution criteria recorded as met · filing decision separate"))
    elif action == "review_formulation":
        st.warning(t("비교용출 기준 미충족 기록 · 제출 보류", "Dissolution criteria recorded as not met · hold filing"))
    else:
        st.warning(t("비교용출 판정 보류", "Dissolution assessment pending"))
    st.markdown(t("**다음 확인**", "**Next check**"))
    st.write(t(*COPY[action]))
    st.link_button(t("일본 생동성 지침 원문", "Japanese BE guideline (original)"), SOURCE)
    with st.expander(t("용출 그래프 및 밸리데이션", "Dissolution graphics and validation"), expanded=True):
        render_graphs(lang, scenario_scope)
    st.markdown(t("**비용·일정 전망**", "**Cost and timeline scenarios**"))
    st.caption(t("확인한 견적·과거 기록으로 입력한 범위만 표시합니다. 예상값은 시험 결과나 허가 판단과 별개입니다.",
                 "Only ranges entered from documented quotes or records are displayed. These are separate from test results and filing decisions."))
    for key, ko, en in (("method", "시험법 보완", "Method remediation"), ("formulation", "제형 추가 검토", "Additional formulation review")):
        with st.expander(t(ko, en)):
            source = st.text_input(t("견적·과거 기록의 출처", "Quote or historical record source"), key=f"dplan_{scenario_scope}_{key}_quote")
            currency = st.selectbox(t("통화", "Currency"), ["JPY", "KRW", "USD", "EUR"], key=f"dplan_{scenario_scope}_{key}_ccy")
            for unit, label in (("cost", t("비용", "Cost")), ("weeks", t("기간 (주)", "Duration (weeks)"))):
                a, b = st.columns(2)
                low = a.number_input(label + t(" 하한", " low"), min_value=0.0, value=None, key=f"dplan_{scenario_scope}_{key}_{unit}_low")
                high = b.number_input(label + t(" 상한", " high"), min_value=0.0, value=None, key=f"dplan_{scenario_scope}_{key}_{unit}_high")
                result = estimate(low, high, source)
                if result is None:
                    st.caption(label + ": " + t("유효한 범위와 출처가 필요합니다.", "Needs a valid range and source."))
                else:
                    lo, hi = result
                    suffix = currency if unit == "cost" else t("주", "weeks")
                    st.write(f"{label}: {lo:,.2f}–{hi:,.2f} {suffix}")
