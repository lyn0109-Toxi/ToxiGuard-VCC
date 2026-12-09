"""Scoped, cited reference defaults shared by search and method entry."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from html import escape

import pandas as pd
import streamlit as st

import method_reference_defaults as defaults
from analytical_workspace import new_workspace, refresh_reviews, select_tests

STATE_KEY = "analytical_method_workspace"


def _basis_copy(text: str, lang: str) -> str:
    labels = {
        "label_claim_per_active": ("각 성분 표시량 기준", "Label claim per active"),
        "label_claim": ("표시량 기준", "Label claim"),
        "dried_basis": ("건조물 기준", "Dried basis"),
        "monograph_external_reference_ratio": ("각조의 표준액 대비 기준", "Monograph reference ratio"),
        "loss_on_drying_mass_fraction": ("건조감량 질량비", "Loss-on-drying mass fraction"),
        "unknown": ("보고 기준 미확인", "Reporting basis unconfirmed"),
    }
    for key, pair in labels.items():
        text = text.replace(key, pair[0 if lang == "ko" else 1])
    return text


def render_comparison(subject, lang: str = "ko", *, profile: dict | None = None) -> dict:
    """Show drug-substance and finished-product criteria on their stated bases."""
    ko = lang == "ko"
    profile = profile if profile is not None else defaults.resolve_catalog(subject, lang=lang)
    rows = defaults.comparison_rows(profile, lang=lang)
    if not rows:
        return profile
    with st.container(border=True):
        st.markdown("### 원료 · 완제 기준 비교" if ko else "### Drug substance · finished product criteria")
        st.caption("같은 성분이라도 원료 함량과 완제 표시량은 보고 기준이 다릅니다. 출처가 확인된 참고값과 적용 범위를 함께 비교하세요."
                   if ko else "Drug-substance content and finished-product label claim use different bases. Compare cited values with their scopes.")
        references = profile.get("references", [])
        chosen = []
        identity = sha256("|".join(ref["id"] for ref in references).encode()).hexdigest()[:12]
        for column, kind, title in zip(st.columns(2), ("api", "finished_product"),
                                       (("원료 기준 출처", "Drug-substance source"), ("완제 기준 출처", "Finished-product source"))):
            options = [ref for ref in references if ref["material_type"] == kind]
            if not options:
                continue
            ids = [ref["id"] for ref in options]
            primary = profile.get("id")
            initial = ids.index(primary) if primary in ids else next((i for i, ref in enumerate(options) if any(test["fields"].get("specification") for test in ref["tests"].values())), 0)
            selected = column.selectbox(title[0 if ko else 1], ids, index=initial,
                                        format_func=lambda rid, opts=options: next(f"{ref['name']} · {ref['market']} {ref.get('strength', '')}" for ref in opts if ref["id"] == rid),
                                        key=f"mr_{identity}_{kind}")
            chosen.append(next(ref for ref in options if ref["id"] == selected))
        filtered = {**profile, "references": chosen}
        rows = defaults.comparison_rows(filtered, lang=lang)
        test_col, api_col, product_col, source_col, status_col = list(rows[0])
        selected_test = st.selectbox("비교할 시험" if ko else "Test to compare", list(range(len(rows))),
                                     index=next((i for i, row in enumerate(rows) if row[test_col].startswith(("함량", "Assay"))), 0),
                                     format_func=lambda i: rows[i][test_col], key=f"mr_{identity}_test")
        item = rows[selected_test]
        for column, heading, body in zip(st.columns(2), (api_col, product_col), (item[api_col], item[product_col])):
            with column:
                st.html(f'<article style="border:1px solid #d8e5e9;border-top:3px solid #27857c;border-radius:10px;padding:16px 18px;background:#f8fcfb;overflow-wrap:anywhere">'
                        f'<h4 style="margin:0 0 10px;color:#244d5a">{escape(heading)}</h4>'
                        f'<p style="white-space:pre-line;line-height:1.75;margin:0;color:#315966">{escape(_basis_copy(body, lang))}</p></article>')
        with st.expander("출처 · 판본 · 위치와 전체 항목" if ko else "Sources, editions, locations and all tests"):
            st.text(item[source_col])
            for ref in chosen:
                for source in ref.get("provenance", []):
                    st.link_button(source["source"], source["source_url"])
            st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
        st.caption("수록되지 않은 기준은 미확인으로 둡니다. 선택한 원문 기준은 검토 초안으로 채우며, 사용자가 입력한 값은 유지합니다."
                   if ko else "Unpublished criteria remain unconfirmed. Cited values fill the review draft while existing user entries are retained.")
    return profile


def start_reference(record, lang: str = "ko") -> dict:
    """Open a chosen source without transferring it to another material scope."""
    profile = defaults.profile_from_reference(record, lang=lang)
    existing = st.session_state.get(STATE_KEY)
    target = {
        "material_type": "api" if record.kind == "api" else "finished_product",
        "name": record.ingredients[0].en if record.kind == "api" and record.ingredients else record.name.en,
        "api_name": record.ingredients[0].en if record.ingredients else "",
        "market": record.jurisdiction,
        "dosage_form": record.dosage_form.en,
        "reference_key": record.key,
    }
    identity = ("material_type", "name", "market", "reference_key")
    same = existing and all(str(existing["product"].get(k, "")).casefold() == str(target.get(k, "")).casefold() for k in identity)
    if existing and not same and (existing.get("tests") or any(existing.get("product", {}).get(k) for k in ("name", "api_name", "batch"))):
        st.session_state.setdefault("analytical_method_archives", []).append(deepcopy(existing))
    workspace = deepcopy(existing) if same else new_workspace()
    workspace["product"].update(target)
    keys = list(profile.get("tests", {}))
    if keys:
        select_tests(workspace, list(dict.fromkeys([*workspace["selected"], *keys])))
        for key in keys:
            workspace = defaults.seed_defaults(workspace, key, profile, lang=lang)
    refresh_reviews(workspace)
    st.session_state[STATE_KEY] = workspace
    for key in list(st.session_state):
        if key.startswith("am_"):
            del st.session_state[key]
    st.session_state.am_tab_index = 1 if workspace["selected"] else 0
    return workspace


def _open_reference(record, lang: str, go_to_page) -> None:
    start_reference(record, lang)
    go_to_page("method")


def render_start_buttons(records, lang: str, go_to_page) -> None:
    if go_to_page is None:
        return
    ko = lang == "ko"
    for record in records:
        if not record.methods:
            continue
        scope = ("원료" if record.kind == "api" else "완제") if ko else ("drug substance" if record.kind == "api" else "finished product")
        text = f"{scope} 기준으로 검토 시작 · {record.name.text(lang)}" if ko else f"Start {scope} review · {record.name.text(lang)}"
        st.button(text, key="method_reference_start_"+record.key, icon=":material/edit_document:", width="stretch",
                  on_click=_open_reference, args=(record, lang, go_to_page))


def _resume_archive(index: int) -> None:
    archives = list(st.session_state.get("analytical_method_archives", []))
    selected = deepcopy(archives.pop(index))
    current = st.session_state.get(STATE_KEY)
    if current:
        archives.append(deepcopy(current))
    st.session_state["analytical_method_archives"] = archives
    st.session_state[STATE_KEY] = selected
    for key in list(st.session_state):
        if key.startswith("am_"):
            del st.session_state[key]


def render_archives(lang: str = "ko") -> None:
    archives = st.session_state.get("analytical_method_archives", [])
    if not archives:
        return
    ko = lang == "ko"
    with st.expander("이전 대상의 검토 이어하기" if ko else "Resume a previous target"):
        st.caption("다른 출처로 새 검토를 열 때 보관한 기록입니다. 현재 검토도 보관한 뒤 전환합니다."
                   if ko else "Records retained when starting another target. Switching also retains your current review.")
        index = st.selectbox("보관된 검토" if ko else "Saved workspace", list(range(len(archives))),
                             format_func=lambda i: f"{i+1}. {archives[i]['product'].get('name', '')} · {archives[i]['product'].get('market', '')}",
                             key="am_archive_choice")
        st.button("보관된 검토 열기" if ko else "Open saved workspace", key="am_archive_resume",
                  on_click=_resume_archive, args=(index,))
