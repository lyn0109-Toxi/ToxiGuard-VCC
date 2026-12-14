"""A compact, cited setup before the full analytical-method workspace."""
from __future__ import annotations

from copy import deepcopy
from html import escape
import json

import streamlit as st

import analytical_setup_visuals as visuals
import analytical_compendial_setup as setup
from analytical_workspace import CATALOG, label, new_workspace, refresh_reviews, report_markdown, test_label
from method_reference_defaults import resolve_catalog

STATE_KEY = "analytical_method_workspace"


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _clear_widgets() -> None:
    for key in list(st.session_state):
        if key.startswith("am_") and key != "am_advanced_mode":
            del st.session_state[key]


def _load(name: str, kind: str, market: str, form: str, lang: str) -> None:
    current = st.session_state.get(STATE_KEY, new_workspace())
    try:
        updated = setup.prepare_setup(current, name, material_type=kind, market=market, form=form, lang=lang)
    except setup.SetupScopeConflict:
        updated = setup.prepare_setup(new_workspace(), name, material_type=kind, market=market, form=form, lang=lang)
        st.session_state.setdefault("analytical_method_archives", []).append(deepcopy(current))
    except ValueError:
        st.session_state.am_simple_error = _t(lang, "성분명과 선택한 약전·대상 범위를 확인해 주세요.",
                                             "Check the subject name, compendium and material scope.")
        return
    st.session_state[STATE_KEY] = updated
    _clear_widgets()
    st.session_state.am_simple_error = ""


def _load_from_form(lang: str) -> None:
    _load(st.session_state.get("am_simple_name", ""), st.session_state.get("am_simple_material_type", "api"),
          st.session_state.get("am_simple_market", "KR"), st.session_state.get("am_simple_form", ""), lang)


def _telmisartan(lang: str) -> None:
    _load("Telmisartan", "api", "KR", "", lang)


def _pick_test() -> None:
    key = st.session_state.get("am_simple_test")
    if key:
        state = st.session_state[STATE_KEY]
        state["active_method_test"] = key
        state["active_calculation_test"] = key


def _save_setting(test: str, field: str, widget: str, lang: str) -> None:
    state = st.session_state[STATE_KEY]
    record = state["tests"][test]
    record[field] = st.session_state[widget]
    record["value_kind"] = "entered"
    for origin in record.get("input_sources", []):
        if origin.get("field") == field:
            origin["value_kind"] = "entered"
            origin["status"] = "user_modified"
            origin["basis_note"] = _t(lang, "사용자 수정값 · 원문과 적용성 대조 필요", "User edit · compare against the source and applicability")
    marker = record.get("reference_default_markers", {}).get(field)
    if marker:
        marker["action"] = "user_modified"
    refresh_reviews(state)


def _edit(test: str, field: str, lang: str, *, area: bool = True) -> None:
    widget = "am_tests_"+test+"_"+field
    st.session_state[widget] = st.session_state[STATE_KEY]["tests"][test].get(field, "")
    args = dict(key=widget, on_change=_save_setting, args=(test, field, widget, lang))
    if area:
        st.text_area(label(field, lang), **args)
    else:
        st.text_input(label(field, lang), **args)


def _target_form(state: dict, lang: str, *, loaded: bool) -> None:
    product = state["product"]
    kind = product.get("material_type", "api")
    st.radio(_t(lang, "분석 대상", "Analysis target"), ["api", "finished_product"],
             index=int(kind == "finished_product"), horizontal=True, key="am_simple_material_type",
             format_func=lambda key: _t(lang, "원료의약품", "Drug substance") if key == "api" else _t(lang, "완제의약품", "Finished drug product"))
    with st.form("am_simple_setup_form", border=False):
        name, market = st.columns([3, 1.2])
        name.text_input(_t(lang, "성분명 또는 제품명", "Substance or product name"),
                        value=product.get("name") or product.get("api_name", ""), placeholder="Telmisartan / 텔미사르탄", key="am_simple_name")
        market.selectbox(_t(lang, "약전 출처", "Compendial source"), ["KR", "US"],
                         index=int(product.get("market") == "US"), key="am_simple_market",
                         format_func=lambda value: "KP · 한국" if value == "KR" and lang == "ko" else "KP · Korea" if value == "KR" else "USP–NF · 미국" if lang == "ko" else "USP–NF · US")
        if st.session_state.get("am_simple_material_type") == "finished_product":
            st.selectbox(_t(lang, "제형", "Dosage form"), ["", "Tablet", "modified_release", "sterile"],
                         format_func=lambda value: {"": _t(lang, "선택 필요", "Select form"), "Tablet": _t(lang, "정제", "Tablet"),
                                                   "modified_release": _t(lang, "방출조절 제형", "Modified release"), "sterile": _t(lang, "무균 제형", "Sterile")}[value], key="am_simple_form")
        st.form_submit_button(_t(lang, "약전 기본 설정 불러오기", "Load compendial setup"), type="primary", on_click=_load_from_form, args=(lang,))
    if not loaded:
        st.button(_t(lang, "텔미사르탄 · KP로 시작", "Start with Telmisartan · KP"), key="am_simple_telmisartan",
                  icon=":material/science:", on_click=_telmisartan, args=(lang,))
    if st.session_state.get("am_simple_error"):
        st.warning(st.session_state.am_simple_error)


def _conditions(cards: list[dict], lang: str) -> None:
    if not cards:
        return
    st.markdown("#### " + _t(lang, "약전 원문 설정", "Compendial settings"))
    for offset in range(0, len(cards), 2):
        for column, card in zip(st.columns(2), cards[offset:offset+2]):
            badge = _t(lang, "명목 산술", "Nominal arithmetic") if card.get("value_kind") == "calculated_nominal" else _t(lang, "약전 기재", "Compendial text")
            with column:
                st.html('<article class="acs-condition"><small>'+escape(badge)+'</small><h4>'+escape(card.get("title", ""))+'</h4><p>'
                        +escape(card.get("body", ""))+'</p><span>'+escape(card.get("location", ""))+'</span></article>')


def render(lang: str = "ko") -> None:
    from analytical_workspace_ui import _preparation, _review, state as workspace_state
    from method_reference_ui import render_archives
    state = workspace_state()
    # An existing reference-selected case receives its complete setup once.
    if not state.get("compendial_setup"):
        profile = resolve_catalog(state["product"], lang=lang)
        if profile.get("seed_allowed") and profile.get("tests"):
            product = state["product"]
            updated = setup.prepare_setup(state, product.get("name") or product.get("api_name", ""),
                                          material_type=product["material_type"], market=product.get("market", "KR"),
                                          form=product.get("dosage_form", "") if product["material_type"] == "finished_product" else product.get("form", ""), lang=lang)
            st.session_state[STATE_KEY] = state = updated
    saved = state.get("compendial_setup", {})
    loaded = bool(saved)
    source = saved.get("provenance", [{}])[0] if saved.get("provenance") else {}
    source_title = source.get("source", "")
    edition = source.get("version", source.get("edition", ""))
    name = state["product"].get("name") or state["product"].get("api_name") or _t(lang, "약전으로 시작하는 분석 검토", "Start an analytical review with the source")
    scope = _t(lang, "원료의약품", "Drug substance") if state["product"].get("material_type") == "api" else _t(lang, "완제의약품", "Finished drug product")
    st.html(visuals.theme_css()+'''<style>
    [data-testid="stHeader"]{background:transparent!important;pointer-events:none}
    [data-testid="stHeader"] [data-testid="stExpandSidebarButton"]{pointer-events:auto}
    [data-testid="stAppDeployButton"],[data-testid="stMainMenuButton"],[data-testid="stToolbarActions"]{display:none!important}
    .block-container{padding-top:1.1rem!important}
    [data-testid="stHorizontalBlock"]:has(.st-key-workflow_studio){display:none!important}
    .vcc-workspace-header{margin-bottom:6px!important;padding-bottom:8px!important;padding-left:36px!important}
    .asv .asv-hero{padding:15px 20px;gap:18px}
    .acs-condition{border:1px solid #dbe7e8;border-radius:13px;padding:17px 19px;background:#fff;margin-bottom:10px;overflow-wrap:anywhere}
    .acs-condition small{color:#187b72;font-size:.7rem;font-weight:650}.acs-condition h4{color:#274c5c;font-size:.95rem;padding:0;margin:6px 0 9px}
    .acs-condition p{color:#486774;font-size:.87rem;line-height:1.8;white-space:pre-line;margin:0}.acs-condition span{display:block;color:#81939b;font-size:.7rem;margin-top:10px}
    .st-key-am_compact [data-testid="stExpander"]{background:#fff;border:1px solid #dce7e9;border-radius:11px}
    .st-key-am_compact [data-testid="stForm"]{border-color:#dce7e9}.st-key-am_simple_test button{border-radius:10px;min-height:42px}
    </style>''')
    with st.container(key="am_compact"):
        st.html(visuals.setup_hero(name, source=" · ".join(filter(None, [source_title, edition])), scope=scope,
                                  test_count=len(state["selected"]) if loaded else None, lang=lang))
        if loaded:
            with st.expander(_t(lang, "분석 대상 · 약전 변경", "Change target or compendium")):
                _target_form(state, lang, loaded=True)
        else:
            _target_form(state, lang, loaded=False)
        render_archives(lang)
        if not loaded:
            st.caption(_t(lang, "대상명과 약전을 선택하면 확인된 시험·기준·조제 설정을 먼저 불러옵니다.",
                               "Choose the subject and compendium to load cited tests, criteria and preparation settings."))
            return
        if saved.get("status") != "source_ready":
            st.info(_t(lang, "이 범위의 약전 상세 설정을 연결해야 합니다. 입력한 검토 기록은 유지됩니다.",
                           "Detailed compendial settings need a source for this scope. Existing review entries are retained."))
        keys = list(state.get("selected", []))
        if not keys:
            return
        initial = state.get("active_method_test")
        initial = initial if initial in keys else keys[0]
        selected = st.pills(_t(lang, "시험 선택", "Choose a test"), keys, selection_mode="single", default=initial,
                            key="am_simple_test", format_func=lambda key: test_label(key, state, lang), on_change=_pick_test)
        selected = selected or initial
        record = state["tests"][selected]
        if record.get("planning_only"):
            st.info(_t(lang,"근거 대기 검토 항목입니다. 시험 기준·조건을 원문과 함께 입력하세요.","This review item awaits source evidence. Enter criteria and conditions with their source."))
        if record.get("source_variant_pending"):
            from dp_method_settings import render_workspace_variant_selector
            render_workspace_variant_selector(state, selected, lang)
        st.html(visuals.method_snapshot(test_label(selected, state, lang), criterion=record.get("specification", ""),
                                       procedure=record.get("procedure", ""), source=record.get("source", "").split("\n")[0], location=record.get("location", ""), lang=lang))
        if record.get("reference_default_scope_changed") or record.get("reference_default_profile_mismatch"):
            st.warning(record.get("reference_default_scope_warning", ""))
        metrics = saved.get("metrics", {}).get(selected, [])
        if metrics:
            # The assay criterion is already prominent in the snapshot.
            shown_metrics = metrics[:4] if selected == "assay" else metrics
            st.html(visuals.parameter_tiles(shown_metrics, lang=lang))
            with st.expander(_t(lang, "세부 조제·이동상·SST 원문 조건", "Full preparation, mobile phases and SST")):
                _conditions(saved.get("condition_cards", {}).get(selected, []), lang)
        else:
            _conditions(saved.get("condition_cards", {}).get(selected, []), lang)
        st.caption(_t(lang, "약전 원문 설정은 참고 기준입니다. 실제 조제·시험 결과와 품목 적용성은 검토 기록에서 확인합니다.",
                           "Compendial settings are reference conditions. Actual preparation, results and applicability need their own review records."))
        with st.expander(_t(lang, "기본 설정 수정", "Edit setup")):
            for field in ("specification", "procedure", "preparation", "sst"):
                _edit(selected, field, lang)
        titration = selected == "assay" and saved.get("profile_id") == "kr-telmisartan-api"
        preparation_title = _t(lang, "적정법 적용 전 확인", "Before applying the titration") if titration else _t(lang, "검액·표준액 계산과 실제 조제값", "Sample/reference calculations and actual preparation")
        with st.expander(preparation_title):
            if titration:
                st.info(_t(lang, "이 함량 시험은 적정법입니다. 용매 첨가량을 정용 부피로 합산하지 않고, 유연물질 LC 조제법과 구분합니다.",
                               "This assay is titrimetric. Added solvents are not a final stock volume; the related-substances LC preparation is separate."))
            else:
                sample, reference = st.columns(2)
                with sample:
                    _preparation(selected, "sample", lang)
                with reference:
                    _preparation(selected, "reference", lang)
        with st.expander(_t(lang, "원문 출처와 검토 기록", "Source and review record")):
            method_sources = [item for item in record.get("input_sources", [])
                              if item.get("field") in {"source", "specification", "procedure"} and item.get("source_url")]
            seen_sources = set()
            for reference in method_sources or saved.get("provenance", []):
                identity = tuple(reference.get(field, "") for field in ("source_url", "version", "location"))
                if identity in seen_sources:
                    continue
                seen_sources.add(identity)
                if reference.get("source_url"):
                    st.link_button(reference.get("source", _t(lang, "약전 원문", "Compendial source")), reference["source_url"])
                    st.caption(reference.get("version", "") + " · " + reference.get("location", ""))
            for field in ("source", "version", "location", "scope", "excerpt", "verification_plan"):
                _edit(selected, field, lang, area=field not in {"version", "location"})
            _review(selected, "evidence", lang)
        memo = report_markdown(state, lang)
        left, right = st.columns(2)
        left.download_button(_t(lang, "검토 메모 내려받기", "Download review memo"), memo.encode("utf-8"),
                             file_name="VCC_analytical_review.md", mime="text/markdown", key="am_simple_memo", width="stretch")
        right.download_button(_t(lang, "설정과 출처 저장", "Save setup and sources"), json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False),
                              file_name="VCC_analytical_setup.json", mime="application/json", key="am_simple_json", width="stretch")
