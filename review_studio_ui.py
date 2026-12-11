"""Focused source-to-cause review, with private case inputs and explicit decisions."""
from __future__ import annotations

from hashlib import sha256
from html import escape
import json
from pathlib import Path
from typing import Callable

import streamlit as st

import review_case_data as case_data
import review_investigations as investigations
import review_story_visuals as visuals
import review_workspace as workspace
from review_report import review_text

STATE_KEY = "vcc_review_studio"
BUILD = "review-studio-2026-12-11-navigation"
STAGES = ("차이 살펴보기", "근거 연결", "가설과 검증", "영향 검토", "검토 기록")
STAGES_EN = ("Observe", "Connect sources", "Hypotheses & checks", "Assess impact", "Review record")
TOPIC_LABELS = {"formulation": ("처방과 전체량", "Formula & mass"), "impurities": ("유연물질 계산", "Impurity calculations"),
                "preparation": ("조제와 농도", "Preparation & concentration"), "stability": ("안정성 근거", "Stability evidence")}
STYLE = """
<style>
:root{--rvs-ink:#173748;--rvs-muted:#627985;--rvs-teal:#087e79;--rvs-line:#d8e5e9;}
[data-testid="stAppViewContainer"]{background:#f4f8fa;}
[data-testid="stHeader"]{background:rgba(244,248,250,.95);}
.block-container{max-width:1440px;padding:4.4rem 2.2rem 2.5rem;}
.block-container [data-testid="stVerticalBlock"]{gap:.65rem;}
h1,h2,h3,h4{color:var(--rvs-ink);letter-spacing:-.035em;word-break:keep-all;}
.rvs-topline{display:flex;align-items:center;gap:10px;font-size:1rem;color:var(--rvs-ink);font-weight:700;letter-spacing:-.025em;}
.rvs-topline span{color:#72929d;font-size:.72rem;letter-spacing:.07em;font-weight:500;}
.rvs-hero{display:flex;align-items:center;justify-content:space-between;gap:20px;margin:12px 0 15px;padding:21px 26px;border:1px solid #285464;border-radius:18px;background:radial-gradient(ellipse at 95% 0%,#246c6780,transparent 65%),linear-gradient(115deg,#153145,#184858);color:#fff;}
.rvs-hero h1{color:#fff;font-size:clamp(1.4rem,2.5vw,2.15rem);font-weight:650;line-height:1.25;margin:4px 0 7px;padding:0;}
.rvs-eyebrow{font-size:.65rem;color:#9eddd1;letter-spacing:.13em;font-weight:650;}
.rvs-hero p{font-size:.86rem;color:#c7dde1;margin:0;line-height:1.65;}
.rvs-hero-stats{display:flex;gap:23px;flex:none;}
.rvs-hero-stats b{display:block;font-size:1.65rem;font-weight:650;font-variant-numeric:tabular-nums;line-height:1.3;}
.rvs-hero-stats small{font-size:.71rem;color:#b0ccd1;white-space:nowrap;}
.rvs-section-label{color:#6b8490;letter-spacing:.06em;font-size:.7rem;font-weight:650;margin:10px 0 7px;}
.st-key-rvs_story_picker [data-testid="stHorizontalBlock"]{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:11px;}
.st-key-rvs_story_picker [data-testid="stColumn"],.st-key-rvs_steps [data-testid="stColumn"]{width:auto!important;min-width:0!important;}
.st-key-rvs_story_picker button{width:100%;min-height:76px;padding:12px 15px;border-radius:12px;background:#fff;border:1px solid var(--rvs-line);color:#44616d;text-align:left;}
.st-key-rvs_story_picker button p{font-size:.87rem;font-weight:600;line-height:1.5;word-break:keep-all;}
.st-key-rvs_story_picker button[data-testid="stBaseButton-primary"]{color:#075f59;background:#e6f5ee;border:1px solid #7abdb0;box-shadow:inset 0 -2px #19887b;}
.st-key-rvs_steps [data-testid="stHorizontalBlock"]{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:7px;}
.st-key-rvs_steps button{min-height:40px;border-radius:9px;border:1px solid #dce7ea;color:#69808b;background:#f8fbfc;padding:8px;}
.st-key-rvs_steps button p{font-size:.79rem;white-space:normal;line-height:1.3;}
.st-key-rvs_steps button[data-testid="stBaseButton-primary"]{background:#183e50;color:#fff;border-color:#183e50;}
.rvs-topic{display:flex;align-items:center;justify-content:space-between;gap:15px;margin:16px 0 10px;}
.rvs-topic h2{font-size:1.24rem;margin:0;padding:0;line-height:1.4;}
.rvs-topic p{margin:5px 0 0;color:#5b7783;font-size:.84rem;line-height:1.65;word-break:keep-all;}
.rvs-badge{display:inline-flex;align-items:center;gap:6px;white-space:nowrap;border:1px solid #ead6ac;border-radius:999px;background:#fff6e5;color:#8e651f;padding:5px 10px;font-size:.72rem;}
.rvs-badge::before{content:"";height:5px;width:5px;border-radius:50%;background:#c28a31;}
.rvs-card{border:1px solid var(--rvs-line);border-radius:13px;padding:18px 20px;background:#fff;margin:0 0 11px;}
.rvs-card h3{font-size:.94rem;margin:0 0 9px;padding:0;line-height:1.5;}
.rvs-card p{color:#526e7b;font-size:.87rem;line-height:1.75;margin:0;word-break:keep-all;white-space:pre-line;}
.rvs-card strong{color:#1a5e62;font-size:1.05rem;font-weight:650;line-height:1.6;}
.rvs-source{display:block;color:#7d929c;font-size:.72rem;margin-top:10px;line-height:1.6;}
.rvs-pending{border-left:3px solid #d4a252;background:#fffbf3;}
.rvs-positive{border-left:3px solid #479e91;background:#f1f9f6;}
.rvs-brief{border-left:3px solid #2d8f8a;background:#eaf5f3;border-radius:0 10px 10px 0;padding:13px 16px;font-size:.87rem;color:#315f66;line-height:1.7;margin:5px 0 10px;white-space:pre-line;}
.rvs-small{font-size:.76rem;color:#7a919b;line-height:1.7;}
.rvs-record-status{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:5px 0 16px;}
.rvs-record-status>div{background:#fff;border:1px solid var(--rvs-line);border-radius:11px;padding:14px 16px;}
.rvs-record-status small{font-size:.73rem;color:#78909b;display:block;margin-bottom:6px;}
.rvs-record-status b{font-size:.95rem;color:#264e5d;font-weight:600;}
.rvs-overview-card{padding:20px 23px;border:1px solid var(--rvs-line);border-radius:14px;background:#fff;margin:0 0 7px;}
.rvs-overview-card h3{font-size:1.02rem;margin:9px 0 10px;padding:0;line-height:1.5;}
.rvs-overview-card p{font-size:.85rem;line-height:1.7;color:#597583;margin:8px 0;}
.rvs-overview-meta{display:flex;gap:14px;flex-wrap:wrap;color:#6e8793;font-size:.74rem;}
.rvs-overview-next{color:#126e68!important;border-top:1px solid #e5ecef;padding-top:11px;}
.rvs-record-line{border-top:1px solid #e3ecef;padding:12px 0;color:#526e7b;font-size:.85rem;line-height:1.7;white-space:pre-line;}
.stButton button,.stDownloadButton button,[data-testid="stFormSubmitButton"] button{border-radius:9px;min-height:40px;}
.stButton button:focus-visible,.stDownloadButton button:focus-visible{outline:3px solid #168b82;outline-offset:2px;}
[data-testid="stExpander"]{border:1px solid var(--rvs-line);border-radius:11px;background:#fff;overflow:hidden;}
[data-testid="stForm"]{border-color:var(--rvs-line);border-radius:12px;background:#fff;}
[data-testid="stDataFrame"]{border-radius:10px;overflow:hidden;border:1px solid var(--rvs-line);}
.st-key-rvs_navline [data-testid="stHorizontalBlock"]{align-items:center;}
@media(prefers-reduced-motion:no-preference){.rvs-hero{animation:rvs-enter 400ms ease-out both;}.rvs-card{animation:rvs-enter 260ms ease-out both;}.st-key-rvs_story_picker button{transition:border-color 160ms,background 160ms,box-shadow 160ms;}.st-key-rvs_story_picker button:hover{border-color:#76b5aa;box-shadow:0 5px 14px #173d4b0d;}}
@keyframes rvs-enter{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:translateY(0)}}
@media(prefers-reduced-motion:reduce){.rvs-hero,.rvs-card,.st-key-rvs_story_picker button{animation:none!important;transition:none!important;transform:none!important;}}
@media(max-width:850px){.block-container{padding:2rem 1.1rem}.rvs-hero{padding:20px;gap:15px}.rvs-hero-stats{gap:14px}.rvs-hero-stats b{font-size:1.3rem}.st-key-rvs_story_picker [data-testid="stHorizontalBlock"]{grid-template-columns:repeat(2,minmax(0,1fr));}.rvs-record-status{grid-template-columns:1fr;}}
@media(max-width:580px){.rvs-hero{display:block}.rvs-hero-stats{margin-top:17px}.st-key-rvs_steps [data-testid="stHorizontalBlock"]{grid-template-columns:repeat(3,minmax(0,1fr))}.rvs-topic{display:block}.rvs-badge{margin-top:8px}.rvs-topline span{display:none}}
</style>
"""


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _text(value) -> str:
    if isinstance(value, list):
        return "\n".join(_text(item) for item in value)
    if isinstance(value, dict):
        return "\n".join(f"{k}: {_text(v)}" for k, v in value.items())
    return "" if value is None else str(value)


def _card(title: str, body, source: str = "", tone: str = "") -> None:
    st.html(f'<article class="rvs-card {escape(tone)}"><h3>{escape(title)}</h3><p>{escape(_text(body))}</p>'
            + (f'<span class="rvs-source">{escape(source)}</span>' if source else "") + '</article>')


def _remember_navigation() -> None:
    if STATE_KEY in st.session_state:
        active_ids = set(st.session_state[STATE_KEY]["investigations"])
        st.session_state[STATE_KEY]["navigation"] = {
            "story_id": st.session_state.get("rvs_story_id"),
            "stages": {sid: stage for sid, stage in st.session_state.get("rvs_stage_by_topic", {}).items() if sid in active_ids},
        }


def _change_story(story_id: str, stage: int | None = None) -> None:
    stages = st.session_state.setdefault("rvs_stage_by_topic", {})
    current = st.session_state.get("rvs_story_id")
    if current:
        stages[current] = st.session_state.get("rvs_stage", 0)
    st.session_state.rvs_story_id = story_id
    st.session_state.rvs_stage = stages.get(story_id, 0) if stage is None else stage
    stages[story_id] = st.session_state.rvs_stage
    st.session_state.rvs_overview_open = False
    st.session_state.rvs_replay = st.session_state.get("rvs_replay", 0) + 1
    _remember_navigation()


def _change_stage(stage: int) -> None:
    st.session_state.rvs_stage = stage
    sid = st.session_state.get("rvs_story_id")
    if sid:
        st.session_state.setdefault("rvs_stage_by_topic", {})[sid] = stage
    st.session_state.rvs_replay = st.session_state.get("rvs_replay", 0) + 1
    _remember_navigation()


def _toggle_overview() -> None:
    st.session_state.rvs_overview_open = not st.session_state.get("rvs_overview_open", False)


def _store_preference(name: str, key: str) -> None:
    st.session_state.setdefault("rvs_preferences", {})[name] = st.session_state[key]


def _remember_selection(group: str, story_id: str, field: str, key: str) -> None:
    st.session_state.setdefault(group, {}).setdefault(story_id, {})[field] = st.session_state[key]


def _replay() -> None:
    st.session_state.rvs_replay = st.session_state.get("rvs_replay", 0) + 1


def _state(data: dict) -> dict:
    fingerprint = data.get("case_fingerprint") or sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    name = _text(data.get("name", data.get("case", "")))
    saved = st.session_state.get(STATE_KEY)
    if not saved or saved.get("case_name") != name:
        saved = {"schema": "vcc-review-studio-1", "case_name": name, "case_fingerprint": fingerprint, "investigations": {}}
        st.session_state.rvs_stage_by_topic = {}
        st.session_state.rvs_stage = 0
        st.session_state.rvs_overview_open = False
    active_ids = {story["id"] for story in data.get("stories", [])}
    archived = saved.setdefault("archived_investigations", {})
    for sid in list(saved["investigations"]):
        if sid not in active_ids:
            archived[sid] = saved["investigations"].pop(sid)
    for story in data.get("stories", []):
        sid = story["id"]
        if sid not in saved["investigations"] and sid in archived:
            saved["investigations"][sid] = archived.pop(sid)
        if sid not in saved["investigations"]:
            scope = " / ".join(story.get("issue_ids", []))
            row = investigations.new_investigation(sid, story["title"], scope=scope)
            for hypothesis in story.get("hypotheses", []):
                row = investigations.add_hypothesis(row, hypothesis.get("title", ""), hypothesis.get("mechanism", ""),
                                                    expected_evidence=hypothesis.get("expected_evidence", ""))
            saved["investigations"][sid] = row
        row = saved["investigations"][sid]
        saved["investigations"][sid] = investigations.update_dependencies(row, {"case_fingerprint": fingerprint, "story_id": sid}, reason="Loaded source packet")
    saved["case_fingerprint"] = fingerprint
    st.session_state[STATE_KEY] = saved
    return saved


def _save(story: dict, row: dict, message: str, *, rerun: bool = True) -> None:
    st.session_state[STATE_KEY]["investigations"][story["id"]] = row
    st.session_state.rvs_notice = message
    if rerun:
        st.rerun()


def _submit_impact(story_id: str, lang: str) -> None:
    """Commit before the render, so the next navigation click is not dropped.

    An inline rerun while an impact form was being rendered could leave the
    first following step click without a registered callback. A form callback
    uses the newly submitted values and completes the ordinary render instead.
    """
    row = st.session_state[STATE_KEY]['investigations'][story_id]
    reviewer = st.session_state.get('rvs_impact_reviewer_' + story_id, '')
    try:
        updated = investigations.record_impact(row,
            st.session_state.get('rvs_impact_note_' + story_id, ''),
            st.session_state.get('rvs_impact_scope_' + story_id, ''), reviewer)
    except ValueError as exc:
        st.session_state.rvs_form_error = _t(lang, '평가 범위·내용·검토자를 입력해 주세요.',
                                             'Enter the scope, assessment and reviewer.') + ' ' + str(exc)
    else:
        st.session_state.rvs_reviewer = reviewer
        _save({'id': story_id}, updated, _t(lang, '영향평가를 저장했습니다.', 'Impact assessment saved.'), rerun=False)


def _status_copy(key: str, lang: str) -> str:
    labels = {
        "not_started": ("검증 대기", "Checks pending"), "verification_needed": ("검증 기록 필요", "Verification needed"),
        "verification_stale": ("검증 재확인 필요", "Verification needs recheck"), "mixed_evidence": ("상반된 근거 검토", "Conflicting evidence"),
        "impact_needed": ("영향평가 필요", "Impact needed"), "impact_stale": ("영향 재평가 필요", "Impact needs recheck"),
        "value_stale": ("선택값 재검토", "Recheck value decision"), "review_ready": ("검토 기록 확인", "Review the record"),
        "closed_explained": ("차이 설명 종결", "Difference explained"), "closed_corrected": ("정정 근거 종결", "Correction recorded"),
        "closed_limited": ("한계부 종결", "Closed with limitations"),
    }
    return labels.get(key, ("조사 중", "Investigation open"))[int(lang != "ko")]


def _next_copy(key: str, lang: str) -> str:
    labels = {
        "record_verification": ("판별할 원자료와 검증 결과를 기록하세요.", "Record discriminating evidence and the verification result."),
        "recheck_verification": ("변경된 근거에 맞춰 검증을 다시 확인하세요.", "Recheck verification against the changed evidence."),
        "review_mixed_evidence": ("지지·반박 근거를 함께 검토하세요.", "Review supporting and refuting evidence together."),
        "record_impact": ("확인된 영향과 적용 범위를 기록하세요.", "Record established impact and applicability."),
        "reassess_impact": ("추가 근거를 반영해 영향을 재평가하세요.", "Reassess impact using the updated evidence."),
        "recheck_value_choice": ("기존 선택값의 적용 근거를 다시 확인하세요.", "Recheck the evidence for the prior value decision."),
        "review_and_record": ("기록과 남은 한계를 확인하고 처분을 정하세요.", "Review the record and remaining limitations before disposition."),
        "review_closed_record": ("종결 근거를 확인하고 새 근거가 있으면 재개하세요.", "Review closure evidence and reopen if new evidence is available."),
    }
    return labels.get(key, ("근거와 다음 확인을 검토하세요.", "Review the evidence and next check."))[int(lang != "ko")]


def _overview(data: dict, state: dict, lang: str) -> None:
    st.subheader(_t(lang, "작업 현황", "Workspace overview"))
    st.caption(_t(lang, "실제로 저장한 검증·영향평가·종결 기록을 기준으로 다음 확인을 안내합니다.",
                       "Next actions use saved verification, impact and closure records."))
    for index, item in enumerate(workspace.workspace_rows(data, state)):
        if index % 2 == 0:
            columns = st.columns(2, gap="large")
        with columns[index % 2]:
            title = TOPIC_LABELS.get(item.get("kind"), (item["title"], item["title"]))[int(lang != "ko")]
            meta = _t(lang, f"현재 검증 {item['verification_current']}건 · 재검토 {item['verification_stale']}건",
                      f"{item['verification_current']} current checks · {item['verification_stale']} stale")
            st.html(f'<article class="rvs-overview-card"><span class="rvs-badge">{escape(_status_copy(item["status_label_key"], lang))}</span>'
                    f'<h3>{escape(title)}</h3><div class="rvs-overview-meta">{escape(meta)}</div>'
                    f'<p>{escape(item["title"])}</p><p class="rvs-overview-next">{escape(_next_copy(item["next_action_key"], lang))}</p></article>')
            resume, next_action = st.columns(2)
            resume.button(_t(lang, "이어서 검토", "Resume topic"), key="rvs_resume_"+item["id"], on_click=_change_story, args=(item["id"],), width="stretch")
            next_action.button(_t(lang, "다음 확인으로", "Go to next check"), key="rvs_action_"+item["id"], type="primary", on_click=_change_story,
                               args=(item["id"], item["next_stage"]), width="stretch")
    st.button(_t(lang, "선택한 주제로 돌아가기", "Back to selected topic"), key="rvs_overview_back", on_click=_toggle_overview)


def _add_hypothesis(story: dict, row: dict, lang: str) -> None:
    with st.expander(_t(lang, "새 원인 가설 추가", "Add a competing hypothesis")):
        with st.form("rvs_add_hyp_form_"+story["id"]):
            title = st.text_input(_t(lang, "가설 이름", "Hypothesis title"), key="rvs_new_hyp_title_"+story["id"])
            mechanism = st.text_area(_t(lang, "가능한 발생 경로", "Possible mechanism"), key="rvs_new_hyp_mechanism_"+story["id"])
            expected = st.text_area(_t(lang, "이 가설을 구분할 근거", "Evidence that distinguishes this hypothesis"), key="rvs_new_hyp_expected_"+story["id"])
            st.caption(_t(lang, "추가한 가설은 미확정 후보로 기록되며 기존 영향평가는 재검토 대상이 됩니다.",
                               "A new hypothesis remains a candidate and requires renewed impact review."))
            if st.form_submit_button(_t(lang, "가설 추가", "Add hypothesis"), type="primary"):
                try:
                    updated = investigations.add_hypothesis(row, title, mechanism, expected_evidence=expected)
                except ValueError:
                    st.error(_t(lang, "가설 이름과 가능한 발생 경로를 입력해 주세요.", "Enter the hypothesis title and possible mechanism."))
                else:
                    _save(story, updated, _t(lang, "새 원인 후보를 추가했습니다. 확인된 원인으로 판정하지 않습니다.", "Competing hypothesis added; it is not a confirmed cause."))


def _graphic(story: dict, animate: bool) -> None:
    graphic = story.get("graphic", {})
    items = graphic.get("items", [])
    kind = graphic.get("type", "comparison")
    if kind == "preparation":
        steps = [{"label": item.get("label", ""), "value": _text(item.get("value")), "detail": item.get("detail", "")} for item in items]
        result = graphic["result"] if "result" in graphic else (items[-1].get("value", "") if items else "")
        st.html(visuals.preparation_flow(steps, result=_text(result), animate=animate))
    elif kind == "timeline":
        st.html(visuals.coverage_timeline(items, animate=animate))
    elif len(items) >= 2:
        details = " / ".join(f"{item.get('label', '')}: {item.get('detail', '')}" for item in items[:2] if item.get("detail"))
        caption = _text(graphic.get("caption")) or details
        st.html(visuals.comparison_graph(items[0].get("label", ""), _text(items[0].get("value", "")),
                                        items[1].get("label", ""), _text(items[1].get("value", "")),
                                        unit=_text(graphic.get("unit", "")), caption=caption, animate=animate))
    else:
        for fact in story.get("facts", [])[:2]:
            _card(fact.get("label", ""), fact.get("value", ""), " / ".join(filter(None, [fact.get("source_id"), fact.get("location")])))


def _observe(data: dict, story: dict, row: dict, lang: str, animate: bool) -> None:
    main, aside = st.columns([1.65, 1], gap="large")
    with main:
        _graphic(story, animate)
        facts = story.get("facts", [])
        if len(facts) > 2:
            fact = facts[2]
            st.html(f'<div class="rvs-brief">{escape(fact.get("label", ""))}<br><strong>{escape(_text(fact.get("value", "")))}</strong></div>')
            st.caption(" / ".join(filter(None, [fact.get("source_id"), fact.get("location")])))
    with aside:
        impact = story.get("impact", {})
        _card(_t(lang, "지금 확인한 연결", "Observed connection"), impact.get("known", story.get("subtitle", "")), tone="rvs-positive")
        _card(_t(lang, "조사할 질문", "Question to investigate"), impact.get("next_action", ""), tone="rvs-pending")
    st.caption(_t(lang, "원문 보고값·명목 계산·원인 가설은 서로 다른 근거입니다. 실제 배치 적용과 원인은 별도 확인합니다.",
                       "Reported values, nominal arithmetic and causal hypotheses are different evidence. Batch applicability and causes need separate checks."))
    if story.get("kind") in {"impurities", "stability"}:
        _batch_values(data, story, lang)


def _batch_values(data: dict, story: dict, lang: str) -> None:
    records = [item for item in data.get("observations", []) if item.get("batch") and item.get("study")]
    if not records:
        return
    with st.expander(_t(lang, "배치 확인값 살펴보기", "Inspect batch-reported values")):
        batches = list(dict.fromkeys(item["batch"] for item in records))
        initial = next((item["batch"] for item in records if str(item["study"]).startswith("DP")), batches[0])
        selections = st.session_state.get("rvs_batch_selections", {}).get(story["id"], {})
        initial = selections.get("batch") if selections.get("batch") in batches else initial
        first, second = st.columns(2)
        batch_key = "rvs_batch_"+story["id"]
        batch = first.selectbox(_t(lang, "배치", "Batch"), batches, index=batches.index(initial), key=batch_key,
                                on_change=_remember_selection, args=("rvs_batch_selections", story["id"], "batch", batch_key))
        studies = list(dict.fromkeys(item["study"] for item in records if item["batch"] == batch))
        target = "long-term" if story.get("kind") == "stability" else "accelerated"
        selected = next((name for name in studies if target in str(name)), studies[0])
        selected = selections.get("study:"+batch) if selections.get("study:"+batch) in studies else selected
        labels = {"DP accelerated": "완제 · 가속", "DP long-term": "완제 · 장기", "DS accelerated": "원료 · 가속", "DS long-term": "원료 · 장기"}
        study_key = "rvs_study_"+story["id"]
        study = second.selectbox(_t(lang, "시험 조건", "Study condition"), studies, index=studies.index(selected),
                                 format_func=lambda name: labels.get(name, name) if lang == "ko" else name, key=study_key,
                                 on_change=_remember_selection, args=("rvs_batch_selections", story["id"], "study:"+batch, study_key))
        rows = [item for item in records if item["batch"] == batch and item["study"] == study]
        qualifiers = {"numeric_reported": "기재값", "not_reported": "공란", "dash_unspecified": "대시 · 의미 미정", "text": "정성 표기"}
        if lang != "ko":
            qualifiers = {"numeric_reported": "Reported value", "not_reported": "Blank", "dash_unspecified": "Dash · unspecified", "text": "Qualitative"}
        st.dataframe([{_t(lang, "항목", "Test"): item.get("metric", ""), _t(lang, "시점", "Timepoint"): item.get("timepoint", ""),
                       _t(lang, "원문값", "Reported text"): item.get("reported_text", ""), _t(lang, "표기 상태", "Qualifier"): qualifiers.get(item.get("qualifier"), item.get("qualifier", "")),
                       _t(lang, "출처", "Source"): f"{item.get('source_id', '')} · p{item.get('pdf_page', '')}"} for item in rows], hide_index=True, width="stretch")
        st.caption(_t(lang, "출처 요약표의 보고값입니다. 실제 실행·출하승인과 구분하며, 공란과 대시를 0으로 바꾸지 않습니다.",
                           "These are source-summary values, separate from actual runs and release approval. Blanks and dashes are never changed to zero."))


def _sources(data: dict, story: dict, row: dict, lang: str) -> None:
    facts = story.get("facts", [])
    columns = st.columns(2, gap="large")
    for index, fact in enumerate(facts):
        with columns[index % 2]:
            _card(fact.get("label", ""), fact.get("value", ""), " / ".join(filter(None, [fact.get("source_id"), fact.get("location")])))
    previews = story.get("previews", [])
    if previews:
        with st.expander(_t(lang, "원문 페이지 펼치기", "Open source pages")):
            preview_key = "rvs_preview_"+story["id"]
            initial = st.session_state.get("rvs_source_selections", {}).get(story["id"], {}).get("preview", 0)
            initial = initial if type(initial) is int and 0 <= initial < len(previews) else 0
            selected = st.radio(_t(lang, "원문 위치", "Source location"), range(len(previews)), horizontal=True,
                                index=initial, format_func=lambda i: f"{previews[i].get('source_id', '')} · {previews[i].get('location', '')}", key=preview_key,
                                on_change=_remember_selection, args=("rvs_source_selections", story["id"], "preview", preview_key))
            preview = previews[selected]
            path = Path(preview.get("resolved_path", preview.get("path", "")))
            if path.is_absolute() and path.is_file() and path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}:
                st.image(str(path), caption=preview.get("caption", ""), width="stretch")
            else:
                st.caption(_t(lang, "이 원문 미리보기는 현재 연결되지 않았습니다.", "The source preview is not currently linked."))
    with st.expander(_t(lang, "원본 식별과 비교 범위", "Source identities and comparison scope")):
        source_ids = {fact.get("source_id") for fact in facts}
        for source in data.get("public_sources", data.get("sources", [])):
            if source.get("id") in source_ids or not source_ids:
                st.write(f"**{source.get('id', '')}** · {source.get('title', '')}")
        st.caption(_t(lang, "같은 내용의 보관본은 독립 실험으로 중복 계산하지 않습니다. 원문을 연결한 사실이 원인이나 배치 적합성을 확정하지는 않습니다.",
                           "Equivalent copies are not independent experiments. A source link does not confirm a cause or batch disposition."))


def _hypotheses(data: dict, story: dict, row: dict, lang: str) -> None:
    _add_hypothesis(story, row, lang)
    hypotheses = row.get("hypotheses", {})
    if not hypotheses:
        st.info(_t(lang, "원인 후보를 추가해 조사를 시작하세요.", "Add a causal hypothesis to start the investigation."))
        return
    left, right = st.columns([1.05, 1.3], gap="large")
    with left:
        selection_key = "rvs_hyp_"+story["id"]
        remembered = st.session_state.get("rvs_hyp_selections", {}).get(story["id"], {}).get("hypothesis")
        initial = list(hypotheses).index(remembered) if remembered in hypotheses else 0
        selected = st.radio(_t(lang, "검증할 원인 후보", "Hypothesis to test"), list(hypotheses),
                            index=initial, format_func=lambda hid: hypotheses[hid]["title"], key=selection_key,
                            on_change=_remember_selection, args=("rvs_hyp_selections", story["id"], "hypothesis", selection_key))
        hypothesis = hypotheses[selected]
        statuses = {"untested": _t(lang, "후보 · 검증 대기", "Candidate · checks pending"), "supported": _t(lang, "지지 근거 기록 · 원인 확정 별도", "Supporting evidence · cause not confirmed"),
                    "refuted": _t(lang, "반박 근거 기록", "Refuting evidence"), "mixed": _t(lang, "지지·반박 근거 공존", "Supporting and refuting evidence"), "inconclusive": _t(lang, "미결", "Inconclusive")}
        assessment = investigations.hypothesis_assessment(row, selected)
        st.caption(statuses.get(assessment, assessment))
        _card(_t(lang, "가능한 발생 경로", "Possible mechanism"), hypothesis.get("mechanism", ""))
    with right:
        expected = hypothesis.get("expected_evidence", "")
        _card(_t(lang, "가설을 구분할 근거", "Evidence that distinguishes this hypothesis"),
              expected or _t(lang, "아직 기록하지 않았습니다.", "Not recorded yet."), tone="rvs-positive")
        st.caption(_t(lang, "선택한 후보에 연결된 근거입니다. 자료 확보와 실제 검증 결과는 별도로 기록합니다.",
                           "This evidence is specified for the selected candidate. Acquisition and actual findings are recorded separately."))
    checks = story.get("checks", [])
    if checks:
        with st.expander(_t(lang, "이 주제의 확인 질문", "Checks for this topic")):
            st.caption(_t(lang, "주제 전체의 조사 계획입니다. 목록 순서로 원인 후보에 배정하지 않습니다.",
                               "These checks cover the topic as a whole and are not assigned to hypotheses by list order."))
            for check in checks:
                _card(check.get("question", ""), check.get("evidence", ""), _text(check.get("discriminates", "")))
    with st.expander(_t(lang, "검증 결과 기록", "Record a verification")):
        st.caption(_t(lang, "실제로 확보한 자료와 확인 내용을 기록합니다. 가설 선택이나 애니메이션 재생은 검증 완료가 아닙니다.",
                           "Record evidence actually obtained and checked. Selecting a hypothesis or replaying a graphic is not a completed verification."))
        with st.form("rvs_verify_form_"+story["id"]):
            reviewer = st.text_input(_t(lang, "검토자", "Reviewer"), value=st.session_state.get("rvs_reviewer", ""), key="rvs_verify_reviewer_"+story["id"])
            outcome = st.selectbox(_t(lang, "확인 결과", "Outcome"), ["inconclusive", "supports", "refutes"],
                                   format_func=lambda value: {"inconclusive": _t(lang, "미결 · 추가 확인 필요", "Inconclusive · further checks needed"), "supports": _t(lang, "가설 지지", "Supports hypothesis"), "refutes": _t(lang, "가설 반박", "Refutes hypothesis")}[value], key="rvs_verify_outcome_"+story["id"])
            evidence = st.text_area(_t(lang, "검증 근거와 확인 내용", "Verification evidence and findings"), placeholder=_t(lang, "자료명·버전·위치와 실제 확인 내용을 입력하세요.", "Document, revision, location and actual finding."), key="rvs_verify_evidence_"+story["id"])
            if st.form_submit_button(_t(lang, "검증 기록 저장", "Save verification"), type="primary"):
                try:
                    updated = investigations.record_verification(row, selected, outcome, evidence, reviewer)
                except ValueError as exc:
                    st.error(_t(lang, "검토자와 실제 검증 근거를 입력해 주세요.", "Enter a reviewer and actual verification evidence.") + " " + str(exc))
                else:
                    st.session_state.rvs_reviewer = reviewer
                    _save(story, updated, _t(lang, "검증 결과를 기록했습니다. 영향평가와 조사 종결은 별도입니다.", "Verification recorded. Impact assessment and closure remain separate."))
    if row.get("verifications"):
        with st.expander(_t(lang, f"저장된 검증 기록 {len(row['verifications'])}건", f"{len(row['verifications'])} saved verification records")):
            labels = {"supports": _t(lang, "지지", "Supports"), "refutes": _t(lang, "반박", "Refutes"), "inconclusive": _t(lang, "미결", "Inconclusive")}
            for record in reversed(row["verifications"]):
                title = hypotheses.get(record["hypothesis_id"], {}).get("title", "")
                stale = _t(lang, " · 재검토 필요", " · recheck needed") if record.get("stale") else ""
                _card(title, record["evidence"], f"{labels[record['outcome']]}{stale} / {record['reviewer']} / {record['at']}")


def _impact(data: dict, story: dict, row: dict, lang: str) -> None:
    impact = story.get("impact", {})
    left, right = st.columns(2, gap="large")
    with left:
        _card(_t(lang, "문서에서 확인한 범위", "What the documents establish"), impact.get("known", ""), tone="rvs-positive")
    with right:
        _card(_t(lang, "실제 배치에서 확인할 범위", "What remains to verify for batches"), impact.get("unknown", ""), tone="rvs-pending")
    st.html(f'<div class="rvs-brief">{escape(_text(impact.get("next_action", "")))}</div>')
    with st.expander(_t(lang, "영향평가 기록", "Record an impact assessment")):
        with st.form("rvs_impact_form_"+story["id"]):
            saved = row.get('impact') or {}
            st.text_input(_t(lang, "평가한 배치·문서·기간", "Assessed batches, documents and period"),
                          value=saved.get('scope', ''), key="rvs_impact_scope_"+story["id"])
            st.text_area(_t(lang, "확인된 영향과 남은 미확인", "Established impact and remaining uncertainty"),
                         value=saved.get('assessment', ''), key="rvs_impact_note_"+story["id"])
            st.text_input(_t(lang, "검토자", "Reviewer"), value=saved.get('reviewer', st.session_state.get("rvs_reviewer", "")),
                          key="rvs_impact_reviewer_"+story["id"])
            st.form_submit_button(_t(lang, "영향평가 저장", "Save impact assessment"), type="primary",
                                  on_click=_submit_impact, args=(story['id'], lang))
    with st.expander(_t(lang, "작업용 값 잠정 채택", "Select a provisional working value")):
        st.caption(_t(lang, "값의 채택은 원인 확인이나 조사 종결 상태를 바꾸지 않습니다.", "A value decision does not confirm a cause or close the investigation."))
        with st.form("rvs_value_form_"+story["id"]):
            value = st.text_input(_t(lang, "잠정값과 단위·적용 범위", "Provisional value, unit and scope"), key="rvs_value_"+story["id"])
            reason = st.text_area(_t(lang, "잠정 사용 이유와 근거", "Reason and evidence for provisional use"), key="rvs_value_reason_"+story["id"])
            reviewer = st.text_input(_t(lang, "검토자", "Reviewer"), value=st.session_state.get("rvs_reviewer", ""), key="rvs_value_reviewer_"+story["id"])
            if st.form_submit_button(_t(lang, "잠정 선택 기록", "Record provisional selection")):
                try:
                    updated = investigations.choose_value(row, value, reason, reviewer, provisional=True)
                except ValueError as exc:
                    st.error(_t(lang, "값·사유·검토자를 입력해 주세요.", "Enter the value, reason and reviewer.") + " " + str(exc))
                else:
                    _save(story, updated, _t(lang, "잠정 선택을 기록했습니다. 기존 조사 상태는 바뀌지 않습니다.", "Provisional selection recorded. Investigation status is unchanged."))


def import_session(blob: bytes, data: dict) -> dict:
    if len(blob) > 3_000_000:
        raise ValueError("Review packet exceeds 3 MB")
    value = json.loads(blob)
    if not isinstance(value, dict) or value.get("schema") != "vcc-review-studio-1" or value.get("case_fingerprint") != data.get("case_fingerprint"):
        raise ValueError("Use a review packet for this exact case version")
    if value.get("case_name") != _text(data.get("name", data.get("case", ""))):
        raise ValueError("The review packet belongs to a different case")
    if not isinstance(value.get("investigations"), dict):
        raise ValueError("Invalid review packet")
    expected = {story["id"] for story in data.get("stories", [])}
    if set(value["investigations"]) != expected:
        raise ValueError("The review packet has a different investigation scope")
    for sid, row in value["investigations"].items():
        investigations.validate_state(row)
        if row.get("issue_id") != sid:
            raise ValueError("Investigation identity does not match")
    archived = value.get("archived_investigations", {})
    if not isinstance(archived, dict) or set(archived).intersection(expected):
        raise ValueError("Invalid archived investigation scope")
    for sid, row in archived.items():
        investigations.validate_state(row)
        if row.get("issue_id") != sid:
            raise ValueError("Archived investigation identity does not match")
    navigation = value.get("navigation")
    if navigation is not None:
        if not isinstance(navigation, dict) or navigation.get("story_id") not in expected or not isinstance(navigation.get("stages"), dict):
            raise ValueError("Invalid review navigation")
        if any(sid not in expected or type(stage) is not int or not 0 <= stage <= 4 for sid, stage in navigation["stages"].items()):
            raise ValueError("Invalid saved review step")
    return value


def _record(data: dict, story: dict, row: dict, lang: str) -> None:
    choice = row.get("value_choice")
    verification_count = sum(not value.get("stale") for value in row.get("verifications", []))
    stale_count = len(row.get("verifications", [])) - verification_count
    choice_label = _t(lang, "재검토 필요", "Recheck required") if choice and choice.get("stale") else _t(lang, "잠정 선택 기록", "Provisional choice recorded") if choice and choice.get("provisional") else _t(lang, "채택 기록", "Value selection recorded") if choice else _t(lang, "선택 보류", "Not selected")
    states = [(_t(lang, "값 선택", "Value decision"), choice_label),
              (_t(lang, "실제 검증", "Verification"), _t(lang, f"현재 {verification_count}건 · 재검토 {stale_count}건", f"{verification_count} current · {stale_count} stale")),
              (_t(lang, "조사 종결", "Investigation closure"), _status_copy(workspace.topic_status(row)["status_label_key"], lang) if row.get("status") == "closed" else _t(lang, "열린 조사", "Open investigation"))]
    st.html('<div class="rvs-record-status">'+''.join(f'<div><small>{escape(k)}</small><b>{escape(v)}</b></div>' for k,v in states)+'</div>')
    state = st.session_state[STATE_KEY]
    scope = st.radio(_t(lang, "메모 범위", "Memo scope"), ["all", "current"], horizontal=True,
                     index=int(st.session_state.get("rvs_preferences", {}).get("memo_scope") == "current"),
                     format_func=lambda value: _t(lang, "전체 주제", "All topics") if value == "all" else _t(lang, "현재 주제만", "Current topic"), key="rvs_report_scope",
                     on_change=_store_preference, args=("memo_scope", "rvs_report_scope"))
    text = review_text(data, state, lang=lang, story_id=story["id"] if scope == "current" else None)
    a, b = st.columns(2)
    a.download_button(_t(lang, "검토 메모 내려받기", "Download review memo"), text.encode("utf-8"), file_name="VCC_review_memo.txt", mime="text/plain", type="primary", width="stretch", key="rvs_download_memo")
    b.download_button(_t(lang, "조사 기록 저장", "Save investigation packet"), json.dumps(state, ensure_ascii=False, indent=2), file_name="VCC_review_session.json", mime="application/json", width="stretch", key="rvs_download_session")
    with st.expander(_t(lang, "검토 메모 미리보기", "Preview review memo")):
        st.text(text)
    with st.expander(_t(lang, "저장한 조사 이어하기", "Resume a saved investigation")):
        uploaded = st.file_uploader(_t(lang, "이 사례 버전의 조사 JSON", "Investigation JSON for this case version"), type=["json"], key="rvs_session_upload")
        if st.button(_t(lang, "조사 기록 불러오기", "Load investigation packet"), disabled=uploaded is None, key="rvs_import_session"):
            try:
                saved = import_session(uploaded.getvalue(), data)
            except (ValueError, KeyError, TypeError) as exc:
                st.error(_t(lang, "현재 사례와 버전이 맞는 조사 파일을 선택해 주세요.", "Choose a valid investigation packet for this case version.") + " " + str(exc))
            else:
                st.session_state[STATE_KEY] = saved
                navigation = saved.get("navigation", {})
                st.session_state.rvs_stage_by_topic = dict(navigation.get("stages", {}))
                st.session_state.rvs_story_id = navigation.get("story_id", story["id"])
                st.session_state.rvs_stage = st.session_state.rvs_stage_by_topic.get(st.session_state.rvs_story_id, 4)
                st.session_state.rvs_notice = _t(lang, "조사 기록을 불러왔습니다.", "Investigation packet loaded.")
                st.rerun()
    with st.expander(_t(lang, "조사 종결 평가", "Assess investigation closure")):
        st.caption(_t(lang, "종결에는 검증과 영향평가 근거가 필요합니다. 한계부 종결은 사용 제한을 별도로 기록합니다.", "Closure requires verification and impact evidence. Limited closure also records use restrictions."))
        with st.form("rvs_close_form_"+story["id"]):
            disposition = st.selectbox(_t(lang, "종결 구분", "Disposition"), ["explained", "corrected", "limited"],
                                       format_func=lambda value: {"explained": _t(lang, "차이 설명과 근거 확인", "Difference explained with evidence"), "corrected": _t(lang, "정정 근거 확인", "Correction evidence recorded"), "limited": _t(lang, "한계와 사용 제한을 둔 종결", "Closure with limitations and use restrictions")}[value], key="rvs_close_kind_"+story["id"])
            reason = st.text_area(_t(lang, "종결 근거", "Closure evidence and reason"), key="rvs_close_reason_"+story["id"])
            limitations = st.text_area(_t(lang, "남은 미확인·사용 제한", "Remaining uncertainty and use restrictions"), key="rvs_close_limits_"+story["id"])
            reviewer = st.text_input(_t(lang, "검토자", "Reviewer"), value=st.session_state.get("rvs_reviewer", ""), key="rvs_close_reviewer_"+story["id"])
            if st.form_submit_button(_t(lang, "종결 평가 기록", "Record closure assessment")):
                try:
                    updated = investigations.close_investigation(row, disposition, reason, reviewer, limitations=limitations)
                except ValueError:
                    st.error(_t(lang, "검증 기록·영향평가·종결 근거를 먼저 확인해 주세요. 한계부 종결에는 사용 제한도 필요합니다.", "Check the verification, impact and closure evidence first. Limited closure also needs use restrictions."))
                else:
                    _save(story, updated, _t(lang, "조사 종결 평가를 기록했습니다.", "Closure assessment recorded."))
    if row.get("status") == "closed":
        with st.expander(_t(lang, "조사 다시 열기", "Reopen investigation")):
            with st.form("rvs_reopen_form_"+story["id"]):
                reason = st.text_area(_t(lang, "재개 이유와 새로 확인할 내용", "Reason to reopen and new questions"), key="rvs_reopen_reason_"+story["id"])
                reviewer = st.text_input(_t(lang, "검토자", "Reviewer"), value=st.session_state.get("rvs_reviewer", ""), key="rvs_reopen_reviewer_"+story["id"])
                if st.form_submit_button(_t(lang, "조사 재개", "Reopen investigation")):
                    try:
                        updated = investigations.reopen_investigation(row, reason, reviewer)
                    except ValueError:
                        st.error(_t(lang, "재개 이유와 검토자를 입력해 주세요.", "Enter a reason and reviewer."))
                    else:
                        _save(story, updated, _t(lang, "기존 종결 기록을 보존하고 조사를 다시 열었습니다.", "Investigation reopened; prior closure evidence is retained."))


def render(lang: str = "ko", go_to_page: Callable | None = None, go_home: Callable | None = None, data: dict | None = None) -> None:
    st.html(STYLE + visuals.theme_css())
    preferences = st.session_state.setdefault("rvs_preferences", {"presentation": st.session_state.get("rvs_presentation", True), "animate": st.session_state.get("rvs_animate", True)})
    with st.container(key="rvs_navline"):
        brand, overview, home, presentation = st.columns([3.2, 1.1, 1.1, 1.2], vertical_alignment="center")
        brand.html('<div class="rvs-topline">ToxiGuard VCC <span>REVIEW STUDIO</span></div>')
        overview.button(_t(lang, "작업 현황", "Overview"), icon=":material/view_cozy:", on_click=_toggle_overview, key="rvs_overview_button", width="stretch")
        if go_home:
            home.button(_t(lang, "시작 화면", "Home"), icon=":material/arrow_back:", on_click=go_home, key="rvs_home", width="stretch")
        presentation.toggle(_t(lang, "발표 모드", "Present"), value=preferences.get("presentation", True), key="rvs_presentation",
                            on_change=_store_preference, args=("presentation", "rvs_presentation"))
    if st.session_state.get("rvs_presentation", True):
        st.html('''<style>[data-testid="stHeader"]{display:none!important}
        .block-container{padding-top:1.1rem!important}.block-container [data-testid="stVerticalBlock"]{gap:.4rem}
        .rvs-hero{padding:15px 22px;margin:7px 0 5px}.rvs-hero h1{font-size:clamp(1.35rem,2.2vw,1.85rem)}
        .rvs-section-label{margin:5px 0 3px}.rvs-topic{margin:7px 0 4px}
        </style>''')
    try:
        data = data if data is not None else case_data.load_configured_case()
    except (ValueError, OSError):
        st.error(_t(lang, "연결된 사례를 읽을 수 없습니다. 사례 파일과 원문 연결을 확인해 주세요.", "The case could not be loaded. Check the case packet and source links."))
        return
    if not data or not data.get("stories"):
        st.html('<section class="rvs-hero"><div><div class="rvs-eyebrow">CONNECTED EVIDENCE</div><h1>'+_t(lang, "근거에서 원인까지", "From evidence to cause")+'</h1><p>'+_t(lang, "검토 사례를 연결하면 항목별 근거·가설·검증·영향을 이어서 살펴볼 수 있습니다.", "Connect a case to examine its evidence, hypotheses, checks and impact.")+'</p></div></section>')
        st.info(_t(lang, "현재 연결된 로컬 검토 사례가 없습니다.", "No local review case is connected."))
        if go_to_page:
            st.button(_t(lang, "분석법 작업공간 열기", "Open analytical workspace"), on_click=go_to_page, args=("method",), key="rvs_empty_method")
        with st.expander(_t(lang, "로컬 사례 연결 설정", "Local case configuration")):
            st.code('VCC_REVIEW_CASE_PATH="/absolute/path/case_data.json"', language="bash")
            st.caption(_t(lang, "서버에서 선택한 로컬 사례만 읽습니다. 공개 앱에 업무자료가 기본 포함되지는 않습니다.", "Only the server-configured local case is read. Business material is not bundled into the public app."))
        return
    state = _state(data)
    stories = data["stories"]
    ids = [story["id"] for story in stories]
    if st.session_state.get("rvs_story_id") not in ids:
        st.session_state.rvs_story_id = ids[0]
        st.session_state.rvs_stage = st.session_state.get("rvs_stage_by_topic", {}).get(ids[0], 0)
    for sid in ids:
        st.session_state.setdefault("rvs_stage_by_topic", {}).setdefault(sid, 0)
    _remember_navigation()
    stage = max(0, min(4, st.session_state.get("rvs_stage", 0)))
    story = next(story for story in stories if story["id"] == st.session_state.rvs_story_id)
    row = state["investigations"][story["id"]]
    closed = sum(value.get("status") == "closed" for value in state["investigations"].values())
    checks = sum(sum(not verification.get("stale") for verification in value.get("verifications", [])) for value in state["investigations"].values())
    title = _text(data.get("name", data.get("case", "")))
    stat_labels = (_t(lang, "조사 주제", "Topics"), _t(lang, "검증 기록", "Checks"), _t(lang, "조사 종결", "Closed"))
    stats = ''.join(f'<div><b>{number:02}</b><small>{escape(label)}</small></div>' for number, label in zip([len(stories), checks, closed], stat_labels))
    st.html(f'<section class="rvs-hero"><div><div class="rvs-eyebrow">SOURCE → CONTEXT → CAUSE</div><h1>{escape(title)} · '+_t(lang, "근거에서 원인까지", "From evidence to cause")+'</h1><p>'+_t(lang, "관찰된 차이를 고르고, 발생 경로와 검증할 근거를 연결하세요.", "Choose a discrepancy and connect its possible origins to discriminating evidence.")+f'</p></div><div class="rvs-hero-stats">{stats}</div></section>')
    notice = st.session_state.pop("rvs_notice", None)
    if notice:
        st.info(notice)
    if error := st.session_state.pop('rvs_form_error', None):
        st.error(error)
    if st.session_state.get("rvs_overview_open", False):
        _overview(data, state, lang)
        return
    st.html('<div class="rvs-section-label">'+_t(lang, "검토할 항목 선택", "CHOOSE A REVIEW TOPIC")+'</div>')
    icons = {"formulation": "account_tree", "impurities": "query_stats", "preparation": "science", "stability": "event_note"}
    with st.container(key="rvs_story_picker"):
        for column, item in zip(st.columns(len(stories)), stories):
            topic_label = TOPIC_LABELS.get(item.get("kind"), (item["title"], item["title"]))[int(lang != "ko")]
            column.button(topic_label, key="rvs_story_"+item["id"], icon=f":material/{icons.get(item.get('kind'), 'search') }:", width="stretch",
                          type="primary" if item["id"] == story["id"] else "secondary", on_click=_change_story, args=(item["id"],))
    if not st.session_state.get("rvs_presentation", True):
        st.html('<div class="rvs-section-label">'+_t(lang, "조사 경로 · 선택한 단계", "INVESTIGATION PATH · SELECTED STEP")+'</div>')
    with st.container(key="rvs_steps"):
        for index, (column, label) in enumerate(zip(st.columns(5), STAGES if lang == "ko" else STAGES_EN)):
            column.button(f"{index+1:02}  {label}", key=f"rvs_step_{index}", width="stretch", type="primary" if stage == index else "secondary", on_click=_change_stage, args=(index,))
    topic, replay = st.columns([5, 1], vertical_alignment="center")
    with topic:
        status_label = _status_copy(workspace.topic_status(row)["status_label_key"], lang)
        st.html(f'<div class="rvs-topic"><div><h2>{escape((STAGES if lang == "ko" else STAGES_EN)[stage])}</h2><p>{escape(story.get("subtitle", ""))}</p></div><span class="rvs-badge">{escape(status_label)}</span></div>')
    with replay:
        st.button(_t(lang, "연결 재생" if stage == 1 else "근거 흐름", "Replay" if stage == 1 else "Evidence flow"), icon=":material/replay:",
                  on_click=_replay if stage == 1 else _change_stage, args=() if stage == 1 else (1,), key="rvs_replay_button", width="stretch")
    animate = bool(preferences.get("animate", True) and st.session_state.get("vcc_motion_preference", True))
    nodes = story.get("evidence_nodes", [])
    if nodes and (stage == 1 or not st.session_state.get("rvs_presentation", True)):
        st.html(visuals.evidence_flow(nodes, active=min(stage, len(nodes)-1), animate=animate, compact=stage != 1,
                                      replay_key=f"{story['id']}-{stage}-{st.session_state.get('rvs_replay', 0)}"))
    if stage == 0:
        _observe(data, story, row, lang, animate)
    elif stage == 1:
        _sources(data, story, row, lang)
    elif stage == 2:
        _hypotheses(data, story, row, lang)
    elif stage == 3:
        _impact(data, story, row, lang)
    else:
        _record(data, story, row, lang)
    nav_left, nav_space, nav_right = st.columns([1, 3, 1])
    if stage:
        nav_left.button(_t(lang, "이전 단계", "Previous"), key="rvs_previous", on_click=_change_stage, args=(stage-1,), width="stretch")
    if stage < 4:
        nav_right.button(_t(lang, "다음 단계", "Next"), key="rvs_next", type="primary", on_click=_change_stage, args=(stage+1,), width="stretch")
    if not st.session_state.get("rvs_presentation", True):
        with st.expander(_t(lang, "화면 설정과 연결된 자료", "Display settings and case details")):
            st.toggle(_t(lang, "근거 연결 애니메이션", "Animate evidence connections"), value=preferences.get("animate", True), key="rvs_animate",
                      on_change=_store_preference, args=("animate", "rvs_animate"))
            st.caption(_t(lang, "재생은 근거 사이의 조사 경로를 보여줍니다. 검증이나 조사 상태는 기록을 통해서만 바뀝니다.", "Animation shows the investigation path. Only explicit records change verification or closure state."))
            st.json({"case": title, "source_observation_cells": len(data.get("observations", [])), "actual_run_ids": len(data.get("evidence_graph", {}).get("runs", {})), "build": BUILD})
    st.caption(_t(lang, "원문 사실 · 원인 가설 · 실제 검증 · 값 선택 · 조사 종결을 구분해 기록합니다.", "Source facts, hypotheses, verifications, value decisions and investigation closure are recorded separately."))
