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


def _prepare_lookup_reference(record, lang, test=None):
    workspace = start_reference(record, lang)
    if not workspace.get("compendial_setup") and workspace.get("selected"):
        from analytical_compendial_setup import prepare_setup
        product = workspace["product"]
        workspace = prepare_setup(workspace, product.get("name") or product.get("api_name", ""),
                                  material_type=product["material_type"], market=product.get("market", "KR"),
                                  form=product.get("dosage_form", "") if product["material_type"] == "finished_product" else product.get("form", ""), lang=lang)
        st.session_state[STATE_KEY] = workspace
    if test in workspace.get("selected", []):
        workspace["active_method_test"] = test
        workspace["active_calculation_test"] = test
    return workspace


def _open_lookup_reference(record, lang, go_to_page, test=None):
    _prepare_lookup_reference(record, lang, test)
    go_to_page("method")


def render_lookup(query, catalog, lang="ko", go_to_page=None, *, prefix="reference_review_lookup"):
    """One comparison-first view. Looking up a source never edits a workspace."""
    from analytical_workspace import CATALOG
    from method_search_model import build_method_lookup
    from method_search_visuals import connection_html, criteria_matrix_html, method_settings_html
    ko = lang == "ko"
    animate = st.session_state.get("vcc_motion_preference", True)
    catalog = tuple(catalog)
    context = sha256((query + lang + "|".join(row.key for row in catalog)).encode()).hexdigest()
    widget_keys = {}
    def wire(suffix, options, subject=""):
        # Streamlit's key-based frontend identity survives options changes.
        # A new search/source must mount a new control, not reuse old labels
        # or a prior selected index while the backend shows another record.
        token = sha256((context + repr(options) + subject).encode()).hexdigest()[:14]
        key = f"{prefix}_{suffix}_{token}"
        widget_keys[suffix] = key
        return key
    if st.session_state.get(prefix + "_context") != context:
        for suffix in ("identity", "api", "product", "source", "test"):
            st.session_state.pop(prefix + "_" + suffix, None)
        st.session_state[prefix + "_context"] = context
        st.session_state[prefix + "_active_entity"] = "api"
    lookup = build_method_lookup(query, catalog, lang)
    primary = st.container()
    candidates = lookup.get("identity_candidates", [])
    if candidates:
        with st.expander("제품 후보 · 함량·제형 확인" if ko else "Product candidates, strength and form", expanded=False):
            candidates = candidates[:50]
            candidate_ids = [record.key for record in candidates]
            candidate_labels = {r.key: f"{r.name.text(lang)} · {r.strength} · {r.dosage_form.text(lang)} · {r.jurisdiction}" for r in candidates}
            identity_widget = wire("identity", candidate_ids)
            if st.session_state.get(identity_widget) not in candidate_ids:
                st.session_state.pop(identity_widget, None)
            selected_product = st.selectbox("확인할 완제품" if ko else "Product to inspect", candidate_ids, index=None,
                                            format_func=candidate_labels.get,
                                            key=identity_widget, placeholder="선택 시 해당 품목으로 연결 범위 좁히기" if ko else "Choose to restrict the source links")
            st.caption("브랜드명만으로 함량·제형을 확정하지 않습니다. 약전 참고 기준과 해당 브랜드의 승인 규격은 구분합니다."
                       if ko else "A brand alone does not confirm strength or form. Compendial references remain separate from a brand's approved specification.")
        if selected_product:
            lookup = build_method_lookup(query, catalog, lang, selected_product=selected_product)
    if lookup.get("discovery_status") == "partial_candidates":
        st.caption("제품 후보 일부를 표시합니다. 성분명·함량·제형을 추가해 검색 범위를 좁혀 주세요."
                   if ko else "Only a bounded set of product candidates is shown. Add ingredient, strength or dosage form to narrow the search.")
    with primary:
        ingredients = lookup.get("relationship", {}).get("ingredients", [])
        names = [item.get(lang, item.get("en", "")) if isinstance(item, dict) else str(item) for item in ingredients]
        if lookup.get("profile", {}).get("references"):
            st.html(connection_html(query, names, lang, animate=animate, scopes={r.get("material_type") for r in lookup["profile"]["references"]}))
        references = lookup.get("profile", {}).get("references", [])
        st.session_state[prefix] = {"query": query, "linked_reference_ids": [r["id"] for r in references], "selected_reference_ids": [], "widget_keys": widget_keys}
        if not references:
            st.info("연결 가능한 시험 근거가 아직 없습니다. 제품의 성분·제형과 해당 각조 원문을 확인하거나 공식 자료를 추가해 주세요."
                    if ko else "No analytical source is connected yet. Check the ingredients, dosage form and monograph, or add an official reference.")
            if go_to_page:
                st.button("보유 문서에서 기준·시험방법 찾기" if ko else "Find criteria and methods in your files",
                          key=prefix + "_own_documents", icon=":material/auto_stories:", on_click=go_to_page, args=("ctd",))
                st.caption("규격서·기시법을 가져온 후 ‘시험항목·기준’에서 물질과 적용 범위를 확인하세요." if ko else
                           "Import your specification or method, then verify the substance and scope in Tests and criteria.")
            return lookup
        selected = []
        for column, kind, suffix, title in zip(st.columns(2), ("api", "finished_product"), ("api", "product"),
                                               (("원료 기준 출처", "Drug-substance source"), ("완제 기준 출처", "Finished-product source"))):
            options = [ref for ref in references if ref.get("material_type") == kind and ref.get("tests")]
            if not options:
                column.caption("연결된 원료 시험 근거 없음" if ko and kind == "api" else "연결된 완제 시험 근거 없음" if ko else "No linked source in this scope")
                continue
            ids = [ref["id"] for ref in options]
            widget = wire(suffix, [(r["id"], r["name"], r["market"]) for r in options])
            if st.session_state.get(widget) not in ids:
                st.session_state.pop(widget, None)
            rid = column.selectbox(title[0 if ko else 1], ids,
                                   format_func=lambda value, refs=options: next(f"{r['name']} · {r['market']}" for r in refs if r['id'] == value), key=widget)
            selected.append(next(ref for ref in options if ref["id"] == rid))
        st.session_state[prefix]["selected_reference_ids"] = [ref["id"] for ref in selected]
        if not selected:
            return lookup
        matrix, graphic = st.columns([1.15, 1], gap="medium")
        with matrix:
            # Every compatible DP source stays visible; a short definition
            # must not conceal tests retained by another source.
            matrix_references = [r for r in selected if r["material_type"] == "api"] + [r for r in references if r["material_type"] == "finished_product"]
            from dp_method_coverage import build_dp_test_coverage
            dp_refs = [r for r in references if r["material_type"] == "finished_product"]
            planning_keys = [row["key"] for row in build_dp_test_coverage(dp_refs, form=dp_refs[0].get("form", "") if dp_refs else "", lang=lang) if row["planning"]]
            st.html(criteria_matrix_html(matrix_references, lang, animate=animate, planning_keys=planning_keys))
        with graphic:
            source_control, test_control = st.columns([1, 1.2])
            source_ids = [ref["id"] for ref in selected]
            source_widget = wire("source", source_ids)
            if st.session_state.get(source_widget) not in source_ids:
                st.session_state.pop(source_widget, None)
            default_source = next((r['id'] for r in selected if r['material_type'] == st.session_state.get(prefix + '_active_entity')), source_ids[0])
            rid = source_control.pills("기시법 설정 근거" if ko else "Method settings source", source_ids, default=default_source, key=source_widget,
                           format_func=lambda value: next(("원료 · " if ko else "API · ") + ref["market"] if ref["material_type"] == "api" else ("완제 · 시험별 근거" if ko else "Product · test sources") for ref in selected if ref["id"] == value)) or source_ids[0]
            reference = next(ref for ref in selected if ref["id"] == rid)
            st.session_state[prefix + '_active_entity'] = reference['material_type']
            if reference["material_type"] == "finished_product":
                from dp_method_settings import render_dp_detail
                render_dp_detail(lookup, reference, lang, prefix, wire, go_to_page, test_control)
            else:
                _render_api_detail(lookup, reference, lang, prefix, wire, go_to_page, test_control, animate)
        with st.expander("근거 원문 · 판본 · 상세 조건" if ko else "Original sources, editions and full settings", expanded=False):
            for ref in matrix_references:
                st.markdown("**" + ref["name"] + "**")
                for source in ref.get("provenance", []):
                    st.link_button(source["source"], source["source_url"])
                for key, method in ref.get("tests", {}).items():
                    st.markdown("**" + CATALOG[key][1 if ko else 0] + "**")
                    for field in ("specification", "procedure", "preparation", "sst", "version", "location"):
                        if method.get("fields", {}).get(field):
                            st.text(_basis_copy(method["fields"][field], lang))
        st.caption("원료는 원료 기준, 완제는 표시량·제형별 기준으로 비교합니다. 공개 정의에 없는 상세 시험조건과 브랜드 승인규격은 원문 대조 대상입니다."
                   if ko else "API and product criteria keep their own bases and dosage forms. Detailed procedures absent from public definitions and brand-approved specifications require their original sources.")
        return lookup


def _render_api_detail(lookup, reference, lang, prefix, wire, go_to_page, test_control, animate):
    from analytical_workspace import CATALOG
    from method_search_visuals import method_settings_html
    ko = lang == "ko"
    rid = reference["id"]
    keys = list(reference["tests"])
    test_widget = wire("test", keys, rid)
    if st.session_state.get(test_widget) not in keys:
        st.session_state.pop(test_widget, None)
    test = test_control.selectbox("설정할 시험" if ko else "Test settings", keys, index=keys.index("assay") if "assay" in keys else 0,
                        format_func=lambda key: CATALOG[key][1 if ko else 0], key=test_widget)
    st.html(method_settings_html(reference, test, lang, animate=animate))
    records = {record.key: record for record in lookup.get("linked_references", [])}
    if go_to_page and rid in records:
        st.button("선택한 근거로 기시법 설정" if ko else "Open method settings with this source", key=prefix + "_open_" + rid,
                  type="primary", icon=":material/science:", width="stretch", on_click=_open_lookup_reference, args=(records[rid], lang, go_to_page, test))
    st.session_state[prefix].update({"active_method_reference_id": rid, "active_test_key": test, "planning_only": False, "variant_key": None})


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
            primary_has_methods = any(ref['id'] == primary and ref.get('tests') for ref in options)
            initial = ids.index(primary) if primary_has_methods else next((i for i, ref in enumerate(options) if any(test["fields"].get("specification") for test in ref["tests"].values())), 0)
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
