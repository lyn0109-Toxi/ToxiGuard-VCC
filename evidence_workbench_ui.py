"""Session-only UI for method versions, analytical runs and source conflicts."""
from __future__ import annotations

from html import escape
from typing import Any, Callable

import streamlit as st

import evidence_workbench as ew

STATE_KEY = "vcc_evidence_workbench"

STYLE = """
<style>
.vcc-evidence-flow {color:#526477;font-size:.88rem;border-left:3px solid #32877f;
  padding:.55rem .85rem;margin:.4rem 0 1.1rem;background:#f5f8fa;border-radius:0 6px 6px 0;}
.vcc-evidence-record {color:#18354b;font-weight:600;margin:.8rem 0 .3rem;}
.vcc-evidence-note {color:#526477;font-size:.84rem;line-height:1.5;}
.st-key-ev_workspace [data-testid="stMetric"] {padding:.55rem .7rem;border:1px solid #dde5eb;
  border-radius:8px;background:#fbfcfd;}
.st-key-ev_workspace [data-testid="stMetricValue"] {color:#18354b;font-size:1.5rem;}
.st-key-ev_metrics [data-testid="stHorizontalBlock"] {display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:.75rem;}
.st-key-ev_metrics [data-testid="stColumn"] {width:auto!important;min-width:0!important;flex:unset!important;}
@media (max-width:600px) {
  .st-key-ev_metrics [data-testid="stHorizontalBlock"] {grid-template-columns:repeat(2,minmax(0,1fr));gap:.6rem;}
}
</style>
"""

_STATUS = {
    "unconfirmed": ("미확인", "Unconfirmed"), "confirmed": ("확인 기록됨", "Confirmation recorded"),
    "conflicting": ("불일치", "Conflicting"), "stale": ("재검토 필요", "Recheck needed"),
    "unassessed": ("미평가", "Unassessed"), "pass": ("계산 통과 기록됨", "Calculation pass recorded"),
    "review": ("검토 필요", "Review needed"), "info": ("참고", "Information"),
    "open": ("미해결", "Open"), "resolved": ("결정 기록됨", "Decision recorded"),
    "unresolved": ("미해결", "Unresolved"), "no_conflict": ("불일치 없음", "No conflict"),
    "active": ("현재 검토 대상", "Active claim"), "superseded": ("이후 주장으로 대체", "Superseded"),
    "withdrawn": ("철회됨", "Withdrawn"),
    "exact": ("정량값", "Exact numeric value"), "below_lod": ("검출한계 미만", "Below LOD"),
    "below_loq": ("정량한계 미만", "Below LOQ"), "not_detected": ("불검출", "Not detected"),
    "lt": ("미만 (<)", "Less than (<)"), "le": ("이하 (≤)", "At most (≤)"),
    "gt": ("초과 (>)", "Greater than (>)"), "ge": ("이상 (≥)", "At least (≥)"),
    "text": ("문자 결과", "Text result"), "unknown": ("미확인", "Unknown"),
    "solution": ("용액 농도", "Solution concentration"), "api_mass": ("API 질량 기준", "API mass"),
    "product_mass": ("완제 질량 기준", "Product mass"), "material_mass": ("원료 질량 기준", "Material mass"),
    "daily_exposure": ("일일 노출량", "Daily exposure"), "area_percent": ("면적 백분율", "Area percent"),
    "other": ("기타 명시 기준", "Other stated basis"),
}


def _bi(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _label(value: str, lang: str) -> str:
    return _STATUS.get(value, (value, value))[0 if lang == "ko" else 1]


_FIELD_LABELS = {
    "source_system": "문서 관리 시스템", "source": "출처·문서번호", "version": "버전", "location": "원문 위치",
    "product": "제품·물질", "batch_scope": "적용 배치·범위", "stage": "개발·사용 단계", "site": "제조소·시험소",
    "issuer": "발행 조직", "lab": "수행 시험소", "analysis_date": "분석일", "batch": "배치",
    "scope": "적용 범위", "excerpt": "원문 발췌", "value": "숫자·한계값", "estimated_value": "정량한계 미만 추정값",
    "lod": "LOD", "loq": "LOQ", "effective_date": "시행일",
}


def _error_message(exc: Exception, lang: str) -> str:
    """Localize validation messages without translating any source evidence."""
    message = str(exc)
    if lang != "ko":
        return message
    translations = {
        "Method name is required": "방법명을 입력하세요.",
        "ND/BDL/BQL must keep value empty; use reported_text or a separate below-LOQ estimate": "불검출·한계 미만 결과는 숫자 입력을 비우세요. 원문 표기와 LOD·LOQ를 기록할 수 있습니다.",
        "Text observations cannot contain a numerical value": "문자 결과는 숫자 입력을 비우세요.",
        "Text observations require reported_text": "문자 결과의 원문 표기를 입력하세요.",
        "An inequality requires a numerical bound": "미만·이하·초과·이상의 기준 숫자를 입력하세요.",
        "A below-LOQ estimate is separate and only applies to BQL": "추정값은 정량한계 미만 결과에만 별도로 기록하세요.",
        "LOD must not exceed LOQ": "LOD는 LOQ보다 클 수 없습니다.",
        "The below-LOQ estimate must be below LOQ": "정량한계 미만 추정값은 LOQ보다 작아야 합니다.",
        "Batch is required; runs are saved separately even for the same batch": "배치를 입력하세요. 같은 배치의 실행도 각각 저장됩니다.",
        "A recorded calculation pass requires an exact numeric value, unit and known basis": "계산 통과를 기록하려면 정량값·단위·확인된 기준을 입력하세요.",
        "A claim needs subject, field and candidate value": "원문 주장의 대상·항목·값을 입력하세요.",
        "Claim method and run method differ": "원문 주장에 연결한 방법과 실행의 방법이 다릅니다. 연결 대상을 확인하세요.",
        "Source review requires reviewer and review note": "검토자와 출처 확인 근거를 입력하세요.",
        "Review changed method metadata and explicitly refresh the run method snapshot first": "변경된 방법을 확인한 뒤 ‘현재 방법으로 스냅샷 갱신’을 먼저 실행하세요.",
        "Review changed dependencies and explicitly refresh the claim links first": "변경된 연결 근거를 확인한 뒤 원문 주장의 연결 스냅샷을 먼저 갱신하세요.",
        "Supporting snapshots changed; explicitly refresh the run method and claim links before resolving": "결정 근거가 변경되었습니다. 실행의 방법 스냅샷과 원문 주장의 연결 스냅샷을 순서대로 갱신하세요.",
        "Resolution requires reviewer, reason and supporting source claim IDs": "검토자·결정 근거·근거로 사용한 원문 주장을 모두 입력하세요.",
        "Supporting claims must belong to this active conflict": "현재 불일치에 포함된 원문 주장을 결정 근거로 선택하세요.",
        "The selected value must come from a cited candidate; add a new claim for a new proposal": "선택한 원문 주장의 값 중에서 확인값을 입력하세요. 새 값은 원문 주장으로 먼저 등록하세요.",
        "Choose one candidate unit and basis for the selected value": "확인값의 단위와 기준이 하나로 정해지도록 근거 주장을 선택하세요.",
        "Supporting claims require original excerpt, source, version and location": "결정에 사용한 원문 주장에 발췌·출처·버전·위치를 모두 기록하세요.",
        "Method version lineage must not contain a cycle": "이전 방법 버전 연결이 순환합니다. 연결 관계를 확인하세요.",
        "Unknown observation qualifier": "결과 구분을 다시 선택하세요.",
        "Unknown observation basis": "결과 기준을 다시 선택하세요.",
        "Unknown calculation status": "계산 점검 상태를 다시 선택하세요.",
        "Unknown claim status": "원문 주장 상태를 다시 선택하세요.",
        "Unknown conflict": "불일치 기록을 다시 선택하세요.",
    }
    if message.startswith("Source review is missing: "):
        fields = message.split(": ", 1)[1].split(", ")
        return "출처 확인에 필요한 항목을 입력하세요: " + ", ".join(_FIELD_LABELS.get(field, field) for field in fields)
    if message.endswith(" must be YYYY-MM-DD"):
        field = message.removesuffix(" must be YYYY-MM-DD")
        return _FIELD_LABELS.get(field, field) + "은 YYYY-MM-DD 형식으로 입력하세요."
    if message.endswith(" must be a finite nonnegative number"):
        field = message.removesuffix(" must be a finite nonnegative number")
        return _FIELD_LABELS.get(field, field) + "에 0 이상의 유한한 숫자를 입력하세요."
    if message.startswith("Text exceeds "):
        return "입력 문구가 허용 길이를 넘었습니다. 내용을 줄여 주세요."
    return translations.get(message, message)


def _method_option(state: dict[str, Any], method_id: str, lang: str) -> str:
    if not method_id:
        return _bi(lang, "연결 없음", "No link")
    method = state["methods"][method_id]
    name = method.get("source") or method.get("name") or _bi(lang, "방법", "Method")
    return " · ".join(filter(None, [name, method.get("version", ""), method_id[-8:]]))


def _run_option(state: dict[str, Any], run_id: str, lang: str) -> str:
    if not run_id:
        return _bi(lang, "연결 없음", "No link")
    run = state["runs"][run_id]
    return " · ".join(filter(None, [run.get("run_label") or _bi(lang, "실행", "Run"), run.get("batch", ""), run_id[-8:]]))


def _details(rows: list[tuple[str, str, Any]], lang: str) -> None:
    st.dataframe([{_bi(lang, "항목", "Field"): _bi(lang, ko, en),
                   _bi(lang, "기록값", "Recorded value"): "—" if value is None or value == "" else str(value)}
                  for ko, en, value in rows], hide_index=True, width="stretch")


def _method_snapshot_details(snapshot: dict[str, Any], lang: str) -> None:
    _details([(ko, en, snapshot.get(field, "")) for field, ko, en in (
        ("name", "방법명", "Method name"), ("version", "버전", "Version"),
        ("source_system", "문서 관리 시스템", "Source system"), ("source", "출처·문서번호", "Source / document identifier"),
        ("location", "원문 위치", "Source location"), ("product", "제품·물질", "Product / material"),
        ("batch_scope", "적용 배치·범위", "Applicable batch / scope"), ("stage", "개발·사용 단계", "Stage"),
        ("site", "제조소·시험소", "Site"), ("issuer", "발행 조직", "Issuing organization"),
        ("effective_date", "시행일", "Effective date"))], lang)


def get_workbench() -> dict[str, Any]:
    if STATE_KEY not in st.session_state:
        st.session_state[STATE_KEY] = ew.new_workbench()
    return st.session_state[STATE_KEY]


def evidence_memo(lang: str = "ko", state: dict[str, Any] | None = None) -> str:
    """Return the current evidence section without changing the review model."""
    return ew.report_markdown(state if state is not None else get_workbench(), lang=lang)


def append_evidence_memo(memo: str, lang: str = "ko", state: dict[str, Any] | None = None) -> str:
    """Append a section only when the workspace contains actual session records."""
    current = state if state is not None else get_workbench()
    if not any(current.get(kind) for kind in ("methods", "runs", "claims")):
        return memo
    return memo.rstrip() + "\n\n" + evidence_memo(lang, current)


def _commit(action: Callable[[], dict[str, Any]], lang: str) -> None:
    try:
        updated = action()
    except (ValueError, TypeError, KeyError) as exc:
        st.error(_bi(lang, "저장하지 못했습니다: ", "Could not save: ") + _error_message(exc, lang))
        return
    st.session_state[STATE_KEY] = updated
    st.session_state["ev_form_epoch"] = st.session_state.get("ev_form_epoch", 0) + 1
    st.session_state["ev_notice"] = _bi(lang, "기록을 저장했습니다.", "Record saved.")
    st.rerun()


def _options(label: str, values: list[str], current: str, key: str, lang: str) -> str:
    items = values if current in values or not current else [current, *values]
    return st.selectbox(label, items, index=items.index(current) if current in items else 0,
                        format_func=lambda value: _label(value, lang), key=key)


def _record_selector(state: dict[str, Any], kind: str, lang: str) -> str | None:
    records = state[kind]
    # A save can rerun before later tabs render. Keep the chosen source ID
    # outside widget-owned state so cleanup cannot erase the next tab's choice.
    choices = st.session_state.setdefault("ev_record_choices", {})
    choice_key = f"{kind}_{lang}"
    widget_key = f"ev_{kind}_selector_{lang}"
    current = st.session_state.get(widget_key, choices.get(choice_key))
    options = [None, *records]
    if current not in options:
        current = None
        st.session_state[widget_key] = None
    elif widget_key not in st.session_state and choice_key in choices:
        st.session_state[widget_key] = current
    labels = {"methods": ("방법 기록", "Method record"), "runs": ("실행 기록", "Run record"),
              "claims": ("원문 주장 기록", "Source claim record")}
    def display(record_id: str | None) -> str:
        if record_id is None:
            return _bi(lang, "새 기록 등록", "Create a new record")
        record = records[record_id]
        name = record.get("source") if kind == "methods" else record.get("run_label") if kind == "runs" else record.get("field")
        suffix = record.get("version", "") if kind == "methods" else record.get("batch", "") if kind == "runs" else record.get("subject", "")
        return f"{name or record_id} · {suffix or ''} · {record_id[-8:]}"
    selected = st.selectbox(labels[kind][0 if lang == "ko" else 1], options,
                            format_func=display, key=widget_key)
    choices[choice_key] = selected
    return selected


def _source_fields(current: dict[str, Any], key: str, lang: str) -> dict[str, str]:
    a, b = st.columns(2)
    with a:
        source = st.text_input(_bi(lang, "출처·문서번호", "Source / document identifier"), current.get("source", ""), key=key + "_source")
        location = st.text_input(_bi(lang, "페이지·절·표·셀", "Page / section / table / cell"), current.get("location", ""), key=key + "_location")
    with b:
        version = st.text_input(_bi(lang, "출처 버전", "Source version"), current.get("version", ""), key=key + "_version")
        issuer = st.text_input(_bi(lang, "발행 조직", "Issuing organization"), current.get("issuer", ""), key=key + "_issuer")
    return dict(source=source, version=version, location=location, issuer=issuer)


def _review_form(state: dict[str, Any], kind: str, record_id: str | None, lang: str) -> None:
    if not record_id:
        return
    collection = {"method": "methods", "run": "runs", "claim": "claims"}[kind]
    record = state[collection][record_id]
    status = record.get("source_status", "unconfirmed")
    st.caption(_bi(lang, "출처 확인: ", "Source confirmation: ") + _label(status, lang))
    with st.expander(_bi(lang, "출처·적용 범위 확인 기록", "Record source and scope confirmation")):
        st.caption(_bi(lang, "저장한 원문 위치와 적용 범위를 확인한 뒤 기록하세요. 계산 통과와 별도로 관리합니다.",
                           "Check the saved source location and applicability before recording a review. This is separate from a calculation check."))
        key = f"ev_review_{kind}_{record_id}_{lang}_{st.session_state.get('ev_form_epoch', 0)}"
        with st.form(key):
            reviewer = st.text_input(_bi(lang, "확인한 검토자", "Confirming reviewer"), key=key + "_reviewer")
            note = st.text_area(_bi(lang, "확인 근거·적용 범위·한계", "Confirmation basis / scope / limitations"), key=key + "_note")
            submitted = st.form_submit_button(_bi(lang, "출처 확인 기록 저장", "Save source confirmation"))
        if submitted:
            _commit(lambda: ew.record_review(state, kind, record_id, reviewer, note), lang)


def _methods(state: dict[str, Any], lang: str) -> None:
    if state["methods"]:
        rows = [{_bi(lang, "방법 ID", "Method ID"): key,
                 _bi(lang, "출처", "Source"): item.get("source", ""),
                 _bi(lang, "버전", "Version"): item.get("version", ""),
                 _bi(lang, "제품·범위", "Product / scope"): " · ".join(filter(None, [item.get("product", ""), item.get("batch_scope", "")])),
                 _bi(lang, "시험소·제조소", "Laboratory / site"): item.get("site", ""),
                 _bi(lang, "출처 확인", "Source confirmation"): _label(item.get("source_status", "unconfirmed"), lang)}
                for key, item in state["methods"].items()]
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info(_bi(lang, "등록된 방법 버전이 없습니다. 문서번호와 버전, 적용 제품·범위부터 등록하세요.",
                         "No method versions yet. Start with a document identifier, version and applicable product / scope."))
    record_id = _record_selector(state, "methods", lang)
    current = state["methods"].get(record_id, {})
    key = f"ev_method_{record_id or 'new'}_{lang}_{st.session_state.get('ev_form_epoch', 0)}"
    with st.form(key):
        name = st.text_input(_bi(lang, "방법명", "Method name"), current.get("name", ""), key=key + "_name")
        source = _source_fields(current, key, lang)
        a, b = st.columns(2)
        with a:
            product = st.text_input(_bi(lang, "적용 제품·물질", "Applicable product / material"), current.get("product", ""), key=key + "_product")
            batch_scope = st.text_input(_bi(lang, "적용 배치·범위", "Applicable batch / scope"), current.get("batch_scope", ""), key=key + "_batch")
            stage = st.text_input(_bi(lang, "개발·사용 단계", "Development / use stage"), current.get("stage", ""), key=key + "_stage")
        with b:
            site = st.text_input(_bi(lang, "적용 시험소·제조소", "Applicable laboratory / site"), current.get("site", ""), key=key + "_site")
            source_system = st.text_input(_bi(lang, "문서 관리 시스템", "Document management system"), current.get("source_system", ""), key=key + "_system")
            effective_date = st.text_input(_bi(lang, "시행일 (YYYY-MM-DD, 미확인 시 공란)", "Effective date (YYYY-MM-DD; blank if unknown)"), current.get("effective_date", ""), key=key + "_date")
        previous_options = ["", *[item for item in state["methods"] if item != record_id]]
        previous = current.get("previous_method_id", "") or ""
        previous = st.selectbox(_bi(lang, "이전 방법 버전 연결 (선택)", "Link previous method version (optional)"), previous_options,
                                index=previous_options.index(previous) if previous in previous_options else 0,
                                format_func=lambda mid: _method_option(state, mid, lang), key=key + "_previous")
        change = st.text_area(_bi(lang, "변경 내용·영향", "Changes / impact"), current.get("change_summary", ""), key=key + "_change")
        notes = st.text_area(_bi(lang, "적용 근거·한계", "Applicability basis / limitations"), current.get("notes", ""), key=key + "_notes")
        submitted = st.form_submit_button(_bi(lang, "방법 기록 저장", "Save method record"), type="primary")
    if submitted:
        values = {**source, "name": name, "product": product, "batch_scope": batch_scope, "stage": stage, "site": site,
                  "source_system": source_system, "effective_date": effective_date, "previous_method_id": previous,
                  "change_summary": change, "notes": notes}
        _commit(lambda: ew.save_method(state, values, id=record_id), lang)
    st.caption(_bi(lang, "방법 정보를 바꾸면 연결된 검토가 재검토 대상으로 표시됩니다. 실행 당시 방법 스냅샷은 보존합니다.",
                        "Method changes flag linked reviews for recheck. Method snapshots captured at execution are preserved."))
    _review_form(state, "method", record_id, lang)


def _observation_text(observation: dict[str, Any]) -> str:
    if observation.get("reported_text"):
        return str(observation["reported_text"])
    value = observation.get("value")
    return " ".join(str(part) for part in (observation.get("qualifier", ""), value, observation.get("unit", "")) if part is not None and part != "")


def _recorded_value(value: Any) -> str:
    """Retain a reported zero while marking an empty structured field."""
    return "—" if value is None or value == "" else str(value)


def _runs(state: dict[str, Any], lang: str) -> None:
    if state["runs"]:
        rows = [{_bi(lang, "실행 ID", "Run ID"): rid, _bi(lang, "실행명", "Run label"): run.get("run_label", ""),
                 _bi(lang, "배치", "Batch"): run.get("batch", ""), _bi(lang, "시험소", "Laboratory"): run.get("lab", ""),
                 _bi(lang, "방법 버전·당시", "Method version / snapshot"): run.get("method_snapshot", {}).get("version", ""),
                 _bi(lang, "원문 결과 표기", "Original reported result"): _recorded_value(run.get("observation", {}).get("reported_text")),
                 _bi(lang, "기록된 결과 구분", "Recorded result qualifier"): _label(run.get("observation", {}).get("qualifier", "unknown"), lang),
                 _bi(lang, "기록된 숫자·한계값", "Recorded numeric value / limit"): _recorded_value(run.get("observation", {}).get("value")),
                 _bi(lang, "기록된 단위", "Recorded unit"): _recorded_value(run.get("observation", {}).get("unit")),
                 "LOD": _recorded_value(run.get("observation", {}).get("lod")),
                 "LOQ": _recorded_value(run.get("observation", {}).get("loq")),
                 _bi(lang, "정량한계 미만 추정값", "Estimate below LOQ"): _recorded_value(run.get("observation", {}).get("estimated_value")),
                 _bi(lang, "기준", "Basis"): _label(run.get("observation", {}).get("basis", "unknown"), lang),
                 _bi(lang, "기록된 계산 점검", "Recorded calculation check"): _label(run.get("calculation_status", "unassessed"), lang),
                 _bi(lang, "출처 확인", "Source confirmation"): _label(run.get("source_status", "unconfirmed"), lang),
                 _bi(lang, "범위 대조 항목", "Scope differences"): ", ".join(run.get("scope_issues", []))}
                for rid, run in state["runs"].items()]
        st.caption(_bi(lang, "원문 표기와 기록된 구조화 입력을 별도로 표시합니다. —는 미입력이고 0이 아닙니다.",
                           "Original wording and recorded structured entries are shown separately. — means not entered, not zero."))
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info(_bi(lang, "실행 기록이 없습니다. 같은 배치도 실행 ID별로 독립해 등록합니다.",
                         "No runs yet. Each run has its own ID, including runs for the same batch."))
    if not state["methods"]:
        st.caption(_bi(lang, "방법 이력 탭에서 방법 버전을 먼저 등록하세요.", "Register a method version in Method history first."))
        return
    record_id = _record_selector(state, "runs", lang)
    current = state["runs"].get(record_id, {})
    if current.get("scope_issues"):
        fields = {"product": _bi(lang, "제품", "product"), "stage": _bi(lang, "단계", "stage"), "site": _bi(lang, "시험소·제조소", "site")}
        st.warning(_bi(lang, "현재 방법과 실행의 적용 범위가 다릅니다: ", "Current method and run scopes differ: ")
                   + ", ".join(fields.get(item, item) for item in current["scope_issues"]))
    if current.get("source_status") == "stale" or current.get("recheck_required"):
        st.warning(_bi(lang, "연결 방법 또는 근거가 변경되었습니다. 아래 스냅샷과 현재 방법을 대조해 재검토하세요.",
                           "The linked method or evidence changed. Compare the captured snapshot with the current method and recheck."))
    if current:
        with st.expander(_bi(lang, "실행 당시 방법 스냅샷", "Method snapshot captured for this run")):
            _method_snapshot_details(current.get("method_snapshot", {}), lang)
            if current.get("recheck_required") or current.get("source_status") == "stale":
                st.caption(_bi(lang, "현재 방법으로 스냅샷을 갱신하면 기존 확인 기록은 다시 검토해야 합니다. 이전 스냅샷은 이력에 남습니다.",
                                    "Updating to the current method requires a new review. The prior snapshot stays in history."))
                if st.button(_bi(lang, "현재 방법으로 스냅샷 갱신", "Update snapshot to current method"), key=f"ev_refresh_run_{record_id}"):
                    _commit(lambda: ew.refresh_run_method(state, record_id), lang)
        with st.expander(_bi(lang, "스냅샷 전체 JSON (선택)", "Full snapshot JSON (optional)")):
            st.json(current.get("method_snapshot", {}))
    key = f"ev_run_{record_id or 'new'}_{lang}_{st.session_state.get('ev_form_epoch', 0)}"
    with st.form(key):
        mids = list(state["methods"])
        mid = current.get("method_id", "")
        method_id = st.selectbox(_bi(lang, "연결 방법 버전", "Linked method version"), mids,
                                  index=mids.index(mid) if mid in mids else 0,
                                  format_func=lambda value: _method_option(state, value, lang), key=key + "_method")
        a, b = st.columns(2)
        with a:
            run_label = st.text_input(_bi(lang, "실행명·분석번호", "Run label / analysis number"), current.get("run_label", ""), key=key + "_label")
            batch = st.text_input(_bi(lang, "배치", "Batch"), current.get("batch", ""), key=key + "_batch")
            product = st.text_input(_bi(lang, "제품·물질", "Product / material"), current.get("product", ""), key=key + "_product")
            site = st.text_input(_bi(lang, "적용 제조소·시험소", "Applicable manufacturing / testing site"), current.get("site", ""), key=key + "_site")
        with b:
            lab = st.text_input(_bi(lang, "수행 시험소", "Performing laboratory"), current.get("lab", ""), key=key + "_lab")
            analysis_date = st.text_input(_bi(lang, "분석일 (YYYY-MM-DD)", "Analysis date (YYYY-MM-DD)"), current.get("analysis_date", ""), key=key + "_date")
            stage = st.text_input(_bi(lang, "시험 단계·목적", "Testing stage / purpose"), current.get("stage", ""), key=key + "_stage")
        source = _source_fields(current, key, lang)
        scope = st.text_input(_bi(lang, "실행의 적용 범위·조건", "Run applicability / conditions"), current.get("scope", ""), key=key + "_scope")
        obs = current.get("observation", {})
        st.markdown("**" + _bi(lang, "보고된 관측값", "Reported observation") + "**")
        analyte = st.text_input(_bi(lang, "분석대상 성분·항목", "Analyte / test item"), obs.get("analyte", ""), key=key + "_analyte")
        a, b = st.columns(2)
        with a:
            qualifier = _options(_bi(lang, "결과 구분", "Result qualifier"),
                                 ["exact", "not_detected", "below_lod", "below_loq", "lt", "le", "gt", "ge", "text"], obs.get("qualifier", "exact"), key + "_qualifier", lang)
            value = st.number_input(_bi(lang, "숫자·한계값 (미입력 가능)", "Numeric value / limit (may be blank)"), value=obs.get("value"), format="%.8g", key=key + "_value")
            unit = st.text_input(_bi(lang, "단위", "Unit"), obs.get("unit", ""), key=key + "_unit")
            basis = _options(_bi(lang, "결과 기준", "Result basis"), ["unknown", "solution", "api_mass", "product_mass", "material_mass", "daily_exposure", "area_percent", "other"], obs.get("basis", "unknown"), key + "_basis", lang)
        with b:
            reported_text = st.text_input(_bi(lang, "원문 결과 표기", "Original reported result"), obs.get("reported_text", ""), key=key + "_reported")
            lod = st.number_input("LOD", min_value=0.0, value=obs.get("lod"), format="%.8g", key=key + "_lod")
            loq = st.number_input("LOQ", min_value=0.0, value=obs.get("loq"), format="%.8g", key=key + "_loq")
            estimated = st.number_input(_bi(lang, "정량한계 미만 추정값 (선택)", "Estimate below LOQ (optional)"), value=obs.get("estimated_value"), format="%.8g", key=key + "_estimated")
        st.caption(_bi(lang, "불검출·검출/정량한계 미만은 숫자를 비워 두고 LOD·LOQ와 원문 표기를 기록하세요. 0으로 바꾸지 않습니다.",
                            "Leave numeric value blank for ND / below LOD / below LOQ; record limits and the original wording. These results are not converted to zero."))
        st.caption(_bi(lang, "검토자가 수행한 계산 점검의 결과를 기록하세요. 이 선택은 출처 확인 상태와 별도로 저장됩니다.",
                            "Record the outcome of the reviewer's calculation check. This selection is saved separately from source confirmation."))
        calculation_status = _options(_bi(lang, "검토자가 기록하는 계산 점검 상태", "Reviewer-recorded calculation check status"), ["unassessed", "pass", "review", "info"], current.get("calculation_status", "unassessed"), key + "_calculation", lang)
        calculation_note = st.text_area(_bi(lang, "계산 점검 근거", "Calculation check basis"), current.get("calculation_note", ""), key=key + "_calculation_note")
        notes = st.text_area(_bi(lang, "실행 메모·한계", "Run notes / limitations"), current.get("notes", ""), key=key + "_notes")
        submitted = st.form_submit_button(_bi(lang, "실행 기록 저장", "Save run record"), type="primary")
    if submitted:
        values = {**source, "method_id": method_id, "run_label": run_label, "batch": batch, "product": product,
                  "lab": lab, "site": site, "scope": scope, "analysis_date": analysis_date, "stage": stage, "notes": notes,
                  "calculation_status": calculation_status, "calculation_note": calculation_note,
                  "observation": dict(value=value, unit=unit, basis=basis, qualifier=qualifier, lod=lod, loq=loq,
                                      estimated_value=estimated, reported_text=reported_text, analyte=analyte)}
        _commit(lambda: ew.save_run(state, values, id=record_id), lang)
    _review_form(state, "run", record_id, lang)


def _claims(state: dict[str, Any], lang: str) -> None:
    if state["claims"]:
        rows = [{_bi(lang, "주장 ID", "Claim ID"): cid, _bi(lang, "대상", "Subject"): claim.get("subject", ""),
                 _bi(lang, "항목", "Field"): claim.get("field", ""), _bi(lang, "원문 값", "Source value"): claim.get("value", ""),
                 _bi(lang, "단위", "Unit"): claim.get("unit", ""), _bi(lang, "출처", "Source"): claim.get("source", ""),
                 _bi(lang, "버전·위치", "Version / location"): " · ".join(filter(None, [claim.get("version", ""), claim.get("location", "")])),
                 _bi(lang, "출처 확인", "Source confirmation"): _label(claim.get("source_status", "unconfirmed"), lang)}
                for cid, claim in state["claims"].items()]
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.info(_bi(lang, "원문 주장 기록이 없습니다. 같은 대상·항목의 서로 다른 값을 원문별로 등록하면 불일치를 검토할 수 있습니다.",
                         "No source claims yet. Record each source's value for the same subject and field to review disagreements."))
    record_id = _record_selector(state, "claims", lang)
    current = state["claims"].get(record_id, {})
    if current.get("recheck_required") and (current.get("method_id") or current.get("run_id")):
        st.warning(_bi(lang, "연결된 방법·실행과 원문 주장의 적용 범위를 다시 확인하세요.",
                           "Recheck the linked method / run and the source claim's applicability."))
        if st.button(_bi(lang, "현재 방법·실행으로 연결 스냅샷 갱신", "Update linked method / run snapshots"), key=f"ev_refresh_claim_{record_id}"):
            _commit(lambda: ew.refresh_claim_links(state, record_id), lang)
    key = f"ev_claim_{record_id or 'new'}_{lang}_{st.session_state.get('ev_form_epoch', 0)}"
    with st.form(key):
        a, b = st.columns(2)
        with a:
            subject = st.text_input(_bi(lang, "대상 식별자·범위", "Subject identifier / scope"), current.get("subject", ""), key=key + "_subject")
            field = st.text_input(_bi(lang, "검토 항목", "Field under review"), current.get("field", ""), key=key + "_field")
            value = st.text_input(_bi(lang, "원문 값·문구", "Source value / wording"), str(current.get("value", "")), key=key + "_value")
        with b:
            unit = st.text_input(_bi(lang, "단위 (해당 시)", "Unit (if applicable)"), current.get("unit", ""), key=key + "_unit")
            basis = _options(_bi(lang, "값의 기준", "Value basis"), ["unknown", "solution", "api_mass", "product_mass", "material_mass", "daily_exposure", "area_percent", "other"], current.get("basis", "unknown"), key + "_basis", lang)
            scope = st.text_input(_bi(lang, "적용 범위·조건", "Applicable scope / conditions"), current.get("scope", ""), key=key + "_scope")
            claim_status = _options(_bi(lang, "원문 주장 상태", "Source claim status"), ["active", "superseded", "withdrawn"], current.get("claim_status", "active"), key + "_status", lang)
        source = _source_fields(current, key, lang)
        excerpt = st.text_area(_bi(lang, "원문 발췌", "Original source excerpt"), current.get("excerpt", ""), key=key + "_excerpt")
        method_options = ["", *state["methods"]]
        method = current.get("method_id", "") or ""
        method_id = st.selectbox(_bi(lang, "관련 방법 (선택)", "Related method (optional)"), method_options,
                                index=method_options.index(method) if method in method_options else 0,
                                format_func=lambda mid: _method_option(state, mid, lang), key=key + "_method")
        run_options = ["", *state["runs"]]
        run = current.get("run_id", "") or ""
        run_id = st.selectbox(_bi(lang, "관련 실행 (선택)", "Related run (optional)"), run_options,
                             index=run_options.index(run) if run in run_options else 0,
                             format_func=lambda rid: _run_option(state, rid, lang), key=key + "_run")
        submitted = st.form_submit_button(_bi(lang, "원문 주장 저장", "Save source claim"), type="primary")
    if submitted:
        values = {**source, "subject": subject, "field": field, "value": value, "unit": unit, "basis": basis, "scope": scope, "claim_status": claim_status, "excerpt": excerpt,
                  "method_id": method_id, "run_id": run_id}
        _commit(lambda: ew.save_claim(state, values, id=record_id), lang)
    _review_form(state, "claim", record_id, lang)
    _conflicts(state, lang)


def _conflicts(state: dict[str, Any], lang: str) -> None:
    st.markdown("#### " + _bi(lang, "불일치 결정", "Conflict decisions"))
    conflicts = state["conflicts"]
    if not conflicts:
        st.caption(_bi(lang, "현재 감지된 불일치가 없습니다. 기록하지 않은 자료의 일치 여부는 평가하지 않습니다.",
                            "No conflicts detected in recorded claims. Unrecorded sources have not been assessed."))
        return
    st.dataframe([{_bi(lang, "대상", "Subject"): c.get("subject", ""), _bi(lang, "항목", "Field"): c.get("field", ""),
                   _bi(lang, "적용 범위", "Scope"): c.get("scope", ""), _bi(lang, "상태", "Status"): _label(c.get("status", "unresolved"), lang),
                   _bi(lang, "선택값", "Selected value"): c.get("selected_value"), _bi(lang, "원문 주장 ID", "Source claim IDs"): c.get("claim_ids", [])}
                  for c in conflicts.values()], hide_index=True, width="stretch")
    active = [cid for cid in conflicts if conflicts[cid].get("status") != "no_conflict"]
    if not active:
        st.caption(_bi(lang, "현재 활성 주장 사이의 불일치는 없습니다. 이전 결정과 변경 이력은 내려받는 기록에 보존됩니다.",
                            "No active claims currently disagree. Prior decisions and change history are preserved in the export."))
        return
    conflict_id = st.selectbox(_bi(lang, "검토할 불일치", "Conflict to review"), active,
                              format_func=lambda cid: f"{conflicts[cid].get('subject', '')} · {conflicts[cid].get('field', '')} · {cid[-8:]}", key=f"ev_conflict_selector_{lang}")
    conflict = conflicts[conflict_id]
    claim_ids = conflict.get("claim_ids", [])
    for cid in claim_ids:
        claim = state["claims"].get(cid, {})
        st.write(f"{claim.get('value', '')} {claim.get('unit', '')} · {_label(claim.get('basis', 'unknown'), lang)} · {cid[-8:]}")
        st.caption(" · ".join(str(claim.get(field, "")) for field in ("source", "version", "location") if claim.get(field)))
    resolution = conflict.get("resolution")
    if resolution:
        with st.expander(_bi(lang, "저장된 결정", "Saved decision"), expanded=True):
            _details([("채택한 확인값", "Selected confirmed value", resolution.get("selected_value", "")),
                      ("단위", "Unit", resolution.get("selected_unit", "")),
                      ("값의 기준", "Value basis", _label(resolution.get("selected_basis", "unknown"), lang)),
                      ("결정한 검토자", "Deciding reviewer", resolution.get("reviewer", "")),
                      ("채택·배제 근거", "Selection / exclusion rationale", resolution.get("reason", "")),
                      ("기록 시각", "Recorded at", resolution.get("at", ""))], lang)
            st.markdown("**" + _bi(lang, "결정에 사용한 원문 근거", "Source evidence used for this decision") + "**")
            cited = set(resolution.get("source_claim_ids", []))
            snapshots = [claim for claim in resolution.get("claim_snapshots", []) if claim.get("id") in cited]
            st.dataframe([{_bi(lang, "출처", "Source"): claim.get("source", ""),
                           _bi(lang, "버전", "Version"): claim.get("version", ""),
                           _bi(lang, "원문 위치", "Source location"): claim.get("location", ""),
                           _bi(lang, "원문 발췌", "Original excerpt"): claim.get("excerpt", ""),
                           _bi(lang, "근거 ID", "Evidence ID"): claim.get("id", "")[-8:]}
                          for claim in snapshots], hide_index=True, width="stretch")
        with st.expander(_bi(lang, "결정 전체 JSON (선택)", "Full decision JSON (optional)")):
            st.json(resolution)
    key = f"ev_resolution_{conflict_id}_{lang}_{st.session_state.get('ev_form_epoch', 0)}"
    with st.form(key):
        selected_value = st.text_input(_bi(lang, "채택할 확인값 (직접 입력)", "Selected confirmed value (enter explicitly)"), key=key + "_value")
        source_claim_ids = st.multiselect(_bi(lang, "결정 근거로 사용한 원문 주장", "Source claims supporting this decision"), claim_ids,
                                         format_func=lambda cid: " · ".join(filter(None, [state['claims'][cid].get('source', ''), state['claims'][cid].get('version', ''), cid[-8:]])), key=key + "_sources")
        reviewer = st.text_input(_bi(lang, "결정한 검토자", "Deciding reviewer"), key=key + "_reviewer")
        reason = st.text_area(_bi(lang, "채택·배제 근거와 적용 범위", "Selection / exclusion rationale and scope"), key=key + "_reason")
        submitted = st.form_submit_button(_bi(lang, "불일치 결정 저장", "Save conflict decision"))
    if submitted:
        _commit(lambda: ew.resolve_claim(state, conflict_id, selected_value, reviewer, reason, source_claim_ids), lang)
    st.caption(_bi(lang, "결정은 원문 주장을 지우지 않습니다. 근거가 바뀌면 결정을 다시 검토해야 합니다.",
                        "A decision preserves the original claims. Recheck the decision when its evidence changes."))


def render_evidence_workbench(lang: str = "ko") -> None:
    state = get_workbench()
    st.markdown(STYLE, unsafe_allow_html=True)
    with st.container(key="ev_workspace"):
        st.subheader(_bi(lang, "근거·변경 추적", "Evidence and change tracking"))
        st.caption(_bi(lang, "방법 버전, 실행별 결과, 원문의 불일치를 연결해 검토합니다. 이 작업공간은 현재 접속 세션에만 유지됩니다.",
                            "Connect method versions, run-specific results and conflicting sources. This workspace is retained only in the current session."))
        notice = st.session_state.pop("ev_notice", None)
        if notice:
            st.success(notice)
        unresolved = sum(conflict.get("status") in {"unresolved", "stale"} for conflict in state["conflicts"].values())
        recheck = sum(record.get("source_status") == "stale" or bool(record.get("recheck_required")) for kind in ("methods", "runs", "claims") for record in state[kind].values())
        with st.container(key="ev_metrics"):
            for column, label, value in zip(st.columns(4),
                    [_bi(lang, "방법 버전", "Method versions"), _bi(lang, "시험 실행", "Analytical runs"),
                     _bi(lang, "미해결 불일치", "Open conflicts"), _bi(lang, "재검토 기록", "Records to recheck")],
                    [len(state["methods"]), len(state["runs"]), unresolved, recheck]):
                column.metric(label, value)
        flow = _bi(lang, "방법 버전 → 실행 ID·관측값 → 원문 주장 → 불일치 결정", "Method version → Run ID / observation → Source claims → Conflict decision")
        st.markdown(f'<div class="vcc-evidence-flow">{escape(flow)}</div>', unsafe_allow_html=True)
        tabs = st.tabs([_bi(lang, "방법 이력", "Method history"), _bi(lang, "시험 실행", "Analytical runs"), _bi(lang, "불일치 검토", "Conflict review")])
        with tabs[0]:
            _methods(state, lang)
        with tabs[1]:
            _runs(state, lang)
        with tabs[2]:
            _claims(state, lang)
        st.divider()
        st.caption(_bi(lang, "계산 점검 상태는 검토자가 선택해 기록한 결과입니다. 출처 확인은 별도로 기록하며, 확인 기록은 현재 입력에 대한 검토입니다.",
                            "Calculation check status is an outcome selected and recorded by a reviewer. Source confirmation is recorded separately and applies to the current inputs."))
        summary = evidence_memo(lang, state)
        with st.expander(_bi(lang, "검토 메모 미리보기", "Review memo preview")):
            st.markdown(summary)
        left, right = st.columns(2)
        left.download_button(_bi(lang, "검토 메모 내려받기", "Download review memo"), summary,
                             file_name="VCC_evidence_review.md", mime="text/markdown", key="ev_download_memo")
        right.download_button(_bi(lang, "전체 기록 내려받기 (JSON)", "Download all records (JSON)"), ew.export_json(state),
                              file_name="VCC_evidence_workbench.json", mime="application/json", key="ev_download_json")


def apply_evidence_workbench(app: Any) -> None:
    """Install the workspace and memo section once in the existing app shell."""
    if getattr(app, "_evidence_workbench_applied", False):
        return
    app.TEXT["ko"]["evidence_workbench"] = "근거·변경 추적"
    app.TEXT["en"]["evidence_workbench"] = "Evidence and change tracking"
    if not any(item["key"] == "trace" for item in app.NAV_ITEMS):
        app.NAV_ITEMS.insert(1, {"key": "trace", "label_key": "evidence_workbench",
                                "description": "Method history, analytical runs and source conflicts",
                                "description_ko": "방법 이력, 시험 실행 및 원문 불일치",
                                "icon": "network", "tone": "teal"})
    original_page = app.render_selected_page
    original_packet = app.build_decision_packet

    def page(page_key: str, lang: str, profile: dict[str, Any]) -> None:
        if page_key == "trace":
            render_evidence_workbench(lang)
        else:
            original_page(page_key, lang, profile)

    def packet(profile: dict[str, Any]) -> str:
        memo = original_packet(profile)
        if STATE_KEY in st.session_state:
            memo = append_evidence_memo(memo, st.session_state.get("lang", "ko"), st.session_state[STATE_KEY])
        return memo

    app.render_selected_page = page
    app.build_decision_packet = packet
    app._evidence_workbench_applied = True

