"""Drive the evidence workspace's real widgets with synthetic session data.

Run: python scripts/validate_evidence_workbench_ui.py
No customer files, source uploads or network services are used.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from evidence_workbench_ui import STATE_KEY, append_evidence_memo
import evidence_workbench as ew


def clean(page: AppTest) -> AppTest:
    page.run(timeout=20)
    assert not page.exception, [(e.message, e.stack_trace) for e in page.exception]
    return page


def start(lang: str = "ko") -> AppTest:
    source = f"import sys\nsys.path.insert(0, {str(ROOT)!r})\nfrom evidence_workbench_ui import render_evidence_workbench\nrender_evidence_workbench({lang!r})"
    return clean(AppTest.from_string(source, default_timeout=20))


def state(page: AppTest) -> dict:
    return page.session_state[STATE_KEY]


def widget(page: AppTest, kind: str, prefix: str, suffix: str):
    matches = [item for item in getattr(page, kind) if item.key and item.key.startswith(prefix) and item.key.endswith(suffix)]
    assert len(matches) == 1, (kind, prefix, suffix, [item.key for item in matches])
    return matches[0]


def text(page: AppTest, prefix: str, suffix: str, value: str) -> None:
    widget(page, "text_input", prefix, suffix).set_value(value)


def area(page: AppTest, prefix: str, suffix: str, value: str) -> None:
    widget(page, "text_area", prefix, suffix).set_value(value)


def choose(page: AppTest, prefix: str, suffix: str, value) -> None:
    widget(page, "selectbox", prefix, suffix).set_value(value)


def submit(page: AppTest, label: str, key_contains: str = "") -> None:
    buttons = [button for button in page.button if button.label == label and key_contains in (button.key or "")]
    assert len(buttons) == 1, (label, key_contains, [b.key for b in buttons])
    buttons[0].click()
    clean(page)


def create_method(page: AppTest) -> str:
    prefix = "ev_method_new_ko_"
    for suffix, value in {"_name": "Fixture method Alpha", "_source": "Fixture document Alpha", "_version": "R1",
                          "_location": "Section A", "_issuer": "Fixture issuer", "_product": "Fixture material",
                          "_batch": "All fixture batches", "_stage": "Development", "_site": "Fixture site", "_system": "Fixture registry"}.items():
        text(page, prefix, suffix, value)
    submit(page, "방법 기록 저장")
    assert not page.error, [e.value for e in page.error]
    mid = state(page)["last_saved"]["id"]
    assert state(page)["methods"][mid]["source_status"] == "unconfirmed"
    return mid


def create_run(page: AppTest, label: str, qualifier="exact", numeric=4.25) -> str:
    prefix = "ev_run_new_ko_"
    for suffix, value in {"_label": label, "_batch": "Fixture batch shared", "_product": "Fixture material", "_lab": "Fixture lab",
                          "_date": "2030-02-03", "_stage": "Development", "_source": "Fixture result record", "_version": "R1",
                          "_location": "Result row A", "_issuer": "Fixture issuer", "_unit": "ug/mL", "_reported": str(numeric) if numeric is not None else "ND"}.items():
        text(page, prefix, suffix, value)
    choose(page, prefix, "_qualifier", qualifier)
    choose(page, prefix, "_basis", "solution")
    widget(page, "number_input", prefix, "_value").set_value(numeric)
    choose(page, prefix, "_calculation", "pass" if qualifier == "exact" else "info")
    submit(page, "실행 기록 저장")
    assert not page.error, [e.value for e in page.error]
    return state(page)["last_saved"]["id"]


def create_claim(page: AppTest, value: str, source: str) -> str:
    prefix = "ev_claim_new_ko_"
    for suffix, item in {"_subject": "Fixture formulation", "_field": "Preparation volume", "_value": value, "_unit": "mL",
                         "_scope": "Fixture study only", "_source": source, "_version": "Draft A", "_location": "Section X"}.items():
        text(page, prefix, suffix, item)
    area(page, prefix, "_excerpt", "Synthetic source statement: " + value)
    submit(page, "원문 주장 저장")
    assert not page.error, [e.value for e in page.error]
    return state(page)["last_saved"]["id"]


def check_empty_and_localization() -> None:
    for lang in ("ko", "en"):
        page = start(lang)
        assert [metric.value for metric in page.metric] == ["0", "0", "0", "0"]
        assert all(not state(page)[kind] for kind in ("methods", "runs", "claims", "conflicts"))
        assert len(page.tabs) == 3
        assert not page.error
        assert append_evidence_memo("Base memo", lang, state(page)) == "Base memo"


def check_same_batch_independent_runs_and_censoring() -> None:
    page = start()
    mid = create_method(page)
    first = create_run(page, "Fixture run one")
    second = create_run(page, "Fixture run two", qualifier="not_detected", numeric=None)
    assert first != second and len(state(page)["runs"]) == 2
    assert {run["batch"] for run in state(page)["runs"].values()} == {"Fixture batch shared"}
    assert state(page)["runs"][first]["calculation_status"] == "pass"
    assert state(page)["runs"][first]["source_status"] == "unconfirmed"
    assert state(page)["runs"][second]["observation"]["value"] is None
    assert state(page)["runs"][second]["observation"]["reported_text"] == "ND"
    method_choices = widget(page, "selectbox", "ev_claim_new_ko_", "_method").options
    run_choices = widget(page, "selectbox", "ev_claim_new_ko_", "_run").options
    assert any("Fixture document Alpha" in option and "R1" in option and mid[-8:] in option for option in method_choices)
    assert any("Fixture run one" in option and "Fixture batch shared" in option and first[-8:] in option for option in run_choices)
    prefix = "ev_run_new_ko_"
    text(page, prefix, "_batch", "Fixture invalid run")
    choose(page, prefix, "_qualifier", "not_detected")
    widget(page, "number_input", prefix, "_value").set_value(0.0)
    submit(page, "실행 기록 저장")
    assert page.error, "ND must reject numerical zero"
    assert "숫자 입력을 비우세요" in page.error[0].value
    assert len(state(page)["runs"]) == 2
    payload = json.loads(ew.export_json(state(page)))
    assert payload["runs"][second]["observation"]["value"] is None
    assert "Fixture run one" in append_evidence_memo("Base memo", "en", state(page))


def check_review_invalidation_and_snapshot_refresh() -> None:
    page = start()
    mid = create_method(page)
    rid = create_run(page, "Fixture retained snapshot")
    page.selectbox(key="ev_runs_selector_ko").set_value(rid)
    clean(page)
    review_prefix = f"ev_review_run_{rid}_ko_"
    text(page, review_prefix, "_reviewer", "Fixture reviewer")
    area(page, review_prefix, "_note", "Synthetic source and scope checked")
    submit(page, "출처 확인 기록 저장", f"ev_review_run_{rid}")
    assert state(page)["runs"][rid]["source_status"] == "confirmed"
    page.selectbox(key="ev_methods_selector_ko").set_value(mid)
    clean(page)
    prefix = f"ev_method_{mid}_ko_"
    text(page, prefix, "_version", "R2")
    submit(page, "방법 기록 저장")
    run = state(page)["runs"][rid]
    assert run["source_status"] == "stale" and run["recheck_required"]
    assert run["method_snapshot"]["version"] == "R1"
    assert page.selectbox(key="ev_runs_selector_ko").value == rid
    detail_tables = [table.value for table in page.dataframe if list(table.value.columns) == ["항목", "기록값"]]
    assert any("방법명" in list(table["항목"]) and "R1" in list(table["기록값"]) for table in detail_tables)
    assert any(expander.label == "스냅샷 전체 JSON (선택)" for expander in page.expander)
    assert any("스냅샷" in warning.value for warning in page.warning)
    page.button(key=f"ev_refresh_run_{rid}").click()
    clean(page)
    assert state(page)["runs"][rid]["method_snapshot"]["version"] == "R2"
    assert state(page)["runs"][rid]["source_status"] == "stale"
    assert state(page)["history"], "Prior snapshots and invalidations must be retained"


def check_explicit_conflict_resolution_and_reopening() -> None:
    page = start()
    first = create_claim(page, "12", "Fixture source one")
    second = create_claim(page, "18", "Fixture source two")
    assert len(state(page)["claims"]) == 2
    cid = next(iter(state(page)["conflicts"]))
    prefix = f"ev_resolution_{cid}_ko_"
    text(page, prefix, "_value", "18")
    submit(page, "불일치 결정 저장")
    assert page.error and state(page)["conflicts"][cid]["status"] == "unresolved"
    text(page, prefix, "_reviewer", "Fixture reviewer")
    area(page, prefix, "_reason", "Synthetic source two applies to the declared scope")
    widget(page, "multiselect", prefix, "_sources").set_value([second])
    submit(page, "불일치 결정 저장")
    assert not page.error, [e.value for e in page.error]
    assert state(page)["conflicts"][cid]["status"] == "resolved"
    detail_tables = [table.value for table in page.dataframe if list(table.value.columns) == ["항목", "기록값"]]
    assert any("채택한 확인값" in list(table["항목"]) and "18" in list(table["기록값"]) for table in detail_tables)
    assert any(expander.label == "결정 전체 JSON (선택)" for expander in page.expander)
    source_tables = [table.value for table in page.dataframe if "원문 발췌" in table.value.columns]
    assert any("Synthetic source statement: 18" in list(table["원문 발췌"]) for table in source_tables)
    assert len(state(page)["claims"]) == 2
    assert state(page)["claims"][first]["source_status"] == "unconfirmed"
    page.selectbox(key="ev_claims_selector_ko").set_value(first)
    clean(page)
    text(page, f"ev_claim_{first}_ko_", "_value", "14")
    submit(page, "원문 주장 저장")
    assert state(page)["conflicts"][cid]["status"] == "stale"
    assert state(page)["conflicts"][cid]["selected_value"] is None
    assert any(item["event"] == "resolution_invalidated" for item in state(page)["history"])


def check_idempotent_app_integration() -> None:
    source = f'''import sys
sys.path.insert(0, {str(ROOT)!r})
from types import SimpleNamespace
import streamlit as st
from evidence_workbench_ui import apply_evidence_workbench, STATE_KEY
import evidence_workbench as ew
app = SimpleNamespace(TEXT={{"ko": {{}}, "en": {{}}}}, NAV_ITEMS=[],
    render_selected_page=lambda key, lang, profile: st.text("Original page " + key),
    build_decision_packet=lambda profile: "Original memo")
apply_evidence_workbench(app)
apply_evidence_workbench(app)
assert len([n for n in app.NAV_ITEMS if n["key"] == "trace"]) == 1
assert STATE_KEY not in st.session_state
assert app.build_decision_packet({{}}) == "Original memo"
assert STATE_KEY not in st.session_state
app.render_selected_page("trace", "en", {{}})
assert app.build_decision_packet({{}}) == "Original memo"
'''
    page = clean(AppTest.from_string(source))
    assert [metric.value for metric in page.metric] == ["0", "0", "0", "0"]


def check_record_selector_cleanup_clear_and_scope_boundaries() -> None:
    source = f'''import sys
sys.path.insert(0, {str(ROOT)!r})
import streamlit as st
from evidence_workbench_ui import _record_selector
if 'fixture_records' not in st.session_state:
    st.session_state.fixture_records={{'methods':{{'a':{{'name':'Method A','version':'R1'}}}},'runs':{{'a':{{'run_label':'Run A','batch':'B'}}}}}}
kind=st.selectbox('Kind',['methods','runs'],key='qa_kind')
lang=st.selectbox('Language',['ko','en'],key='qa_lang')
show=st.checkbox('Render source selector',value=True,key='qa_show')
if show:
    st.session_state.qa_selected=_record_selector(st.session_state.fixture_records,kind,lang)
'''
    page = clean(AppTest.from_string(source))
    page.selectbox(key="ev_methods_selector_ko").set_value("a"); clean(page)
    page.checkbox(key="qa_show").uncheck(); clean(page)
    page.checkbox(key="qa_show").check(); clean(page)
    assert page.selectbox(key="ev_methods_selector_ko").value == "a"
    page.selectbox(key="ev_methods_selector_ko").set_value(None); clean(page)
    page.checkbox(key="qa_show").uncheck(); clean(page)
    page.checkbox(key="qa_show").check(); clean(page)
    assert page.selectbox(key="ev_methods_selector_ko").value is None
    page.selectbox(key="ev_methods_selector_ko").set_value("a"); clean(page)
    page.selectbox(key="qa_kind").set_value("runs"); clean(page)
    assert page.selectbox(key="ev_runs_selector_ko").value is None
    page.selectbox(key="qa_kind").set_value("methods"); clean(page)
    assert page.selectbox(key="ev_methods_selector_ko").value == "a"
    page.selectbox(key="qa_lang").set_value("en"); clean(page)
    assert page.selectbox(key="ev_methods_selector_en").value is None
    page.selectbox(key="qa_lang").set_value("ko"); clean(page)
    assert page.selectbox(key="ev_methods_selector_ko").value == "a"
    page.session_state["fixture_records"] = {"methods":{},"runs":{"a":{"run_label":"Run A","batch":"B"}}}
    clean(page)
    assert page.selectbox(key="ev_methods_selector_ko").value is None
    assert page.session_state["ev_record_choices"]["methods_ko"] is None
    assert page.session_state["fixture_records"] == {"methods":{},"runs":{"a":{"run_label":"Run A","batch":"B"}}}


if __name__ == "__main__":
    checks = (check_empty_and_localization, check_same_batch_independent_runs_and_censoring,
              check_review_invalidation_and_snapshot_refresh, check_explicit_conflict_resolution_and_reopening,
              check_idempotent_app_integration, check_record_selector_cleanup_clear_and_scope_boundaries)
    for check in checks:
        check()
        print("PASS", check.__name__)
