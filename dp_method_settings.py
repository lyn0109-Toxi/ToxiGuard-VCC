"""Source-specific DP settings and explicit conditional method variants."""
from copy import deepcopy
from html import escape

import streamlit as st

from analytical_workspace import CATALOG, new_workspace, select_tests, refresh_reviews
from analytical_intake import Q6A_URL
from dp_method_coverage import build_dp_test_coverage
from dp_method_sources import DP_METHOD_CONDITIONS
from who_dp_source import WHO_DP_CONDITIONS

STATE_KEY = "analytical_method_workspace"


def conditions(reference_id, test):
    return deepcopy({**DP_METHOD_CONDITIONS, **WHO_DP_CONDITIONS}.get(reference_id, {}).get(test, []))


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _criterion(variant):
    if "specification" in variant:
        return variant["specification"]
    value = variant.get("criterion", {})
    if value.get("is_q"):
        return f"Q = {value['lower']:g}% · {value['time_min']:g} min; apply the stated compendial stage rules"
    return ""


def variant_reference(reference, test, variant, *, multiple=False):
    """A selected condition owns its criterion and exact chapter locator."""
    result = deepcopy(reference)
    method = result["tests"][test]
    fields = method["fields"]
    owned_criteria = [c for c in method.get("criteria", []) if variant.get("analyte") and c.get("analyte") == variant["analyte"]]
    if multiple:
        fields["specification"] = ""
        method.update({"criteria": [], "unit": "", "basis": "unknown"})
    specification = _criterion(variant)
    if specification or "specification" in variant:
        fields["specification"] = specification
    criterion = variant.get("criterion", {})
    if criterion:
        method.update({"criteria": [deepcopy(criterion)], "unit": criterion.get("unit", ""), "basis": criterion.get("basis", "unknown")})
    elif owned_criteria:
        method.update({"criteria": deepcopy(owned_criteria), "unit": owned_criteria[0].get("unit", ""), "basis": owned_criteria[0].get("basis", "unknown")})
    if variant.get("body"):
        fields["procedure"] = variant["body"]
    elif variant.get("parameters"):
        fields["procedure"] = "; ".join(str(p["label"]) + ": " + str(p["value"]) for p in variant["parameters"])
    previous = method.get("provenance", [{}])[0]
    source = {**previous, "source": variant.get("source", previous.get("source", "")),
              "source_url": variant.get("source_url", previous.get("source_url", "")),
              "version": variant.get("version", previous.get("version", "")),
              "edition": variant.get("version", previous.get("edition", "")),
              "location": variant.get("location", previous.get("location", "")),
              "applicability": "pending", "historical": bool(variant.get("historical"))}
    sources = [source]
    for supporting in variant.get("supporting_sources", []):
        linked = {**source, **deepcopy(supporting)}
        if linked not in sources:
            sources.append(linked)
    method["provenance"] = sources
    result["provenance"] = deepcopy(sources)
    fields.update({"source": "\n".join(item["source"] + "\n" + item["source_url"] for item in sources), "version": source["version"], "location": source["location"]})
    return result


def parameter_rows(variant, lang="ko"):
    rows = []
    for p in variant.get("parameters", []):
        value, unit = str(p.get("value", "")), str(p.get("unit", ""))
        if unit and unit.casefold() not in value.casefold():
            value += " " + unit
        rows.append({"label": p.get("label_en", p.get("label", "")) if lang == "en" else p.get("label", ""), "value": value,
                     "detail": p.get("detail", ""), "value_kind": "source_derived",
                     "source_url": p.get("source_url", variant.get("source_url", "")),
                     "version": p.get("version", variant.get("version", "")),
                     "location": p.get("location", variant.get("location", ""))})
    return rows


def parameters_html(reference_id, variant, lang="ko"):
    cells = ''.join('<div><small>'+escape(str(p['label']))+'</small><b>'+escape(p['value'])+'</b></div>' for p in parameter_rows(variant, lang))
    return '''<style>.dp-condition-parameters{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:7px;margin:8px 0 12px}.dp-condition-parameters>div{border:1px solid #dce8e5;background:#f8fbfa;border-radius:10px;padding:9px 11px;min-width:0}.dp-condition-parameters small{display:block;font-size:.64rem;color:#6c8b82}.dp-condition-parameters b{display:block;font-size:.82rem;color:#315f56;overflow-wrap:anywhere;margin-top:4px}@media(max-width:600px){.dp-condition-parameters{grid-template-columns:repeat(2,minmax(0,1fr))}}</style>'''+ '<section class="dp-condition-parameters" data-reference="'+escape(reference_id, quote=True)+'" data-variant="'+escape(variant['key'], quote=True)+'">'+cells+'</section>'


def _open_variant(record, test, variant, lang, go_to_page):
    from method_reference_ui import _prepare_lookup_reference
    from method_reference_defaults import profile_from_reference, SUPPLEMENTS
    allowed = conditions(record.key, test)
    if record not in SUPPLEMENTS or not isinstance(variant, dict) or variant not in allowed or variant.get('key') == 'applicability_check':
        raise ValueError("Select a concrete condition from the cited source")
    identity = f"{record.key}:{test}:{variant['key']}"
    existing = st.session_state.get(STATE_KEY)
    # A different documentary condition must not overwrite reviewed/user data.
    if existing and existing.get("product", {}).get("reference_key") == record.key:
        prior = existing.get("tests", {}).get(test, {})
        if prior.get("documentary_variant_key") != identity:
            st.session_state.setdefault("analytical_method_archives", []).append(deepcopy(existing))
            st.session_state.pop(STATE_KEY, None)
    workspace = _prepare_lookup_reference(record, lang, test)
    target = workspace["tests"][test]
    if target.get("documentary_variant_key") != identity:
        source_variants = conditions(record.key, test)
        view = variant_reference(profile_from_reference(record, lang), test, variant, multiple=len(source_variants) > 1)
        method = view["tests"][test]
        target.update(deepcopy(method["fields"]))
        source = method["provenance"][0]
        fields = set(method["fields"])
        target["input_sources"] = [entry for entry in target.get("input_sources", []) if entry.get("field") not in fields]
        target["input_sources"] += [{"field": field, "value_kind": "source_derived", **deepcopy(item)} for field in fields for item in method["provenance"]]
        target.update({"documentary_variant_key": identity, "documentary_variant": deepcopy(variant), "planning_only": False, "source_variant_pending": False,
                       "applicability": "pending", "evidence_review": None, "experiment_review": None})
        saved = workspace["compendial_setup"]
        for item in method["provenance"]:
            if item not in saved.setdefault("provenance", []):
                saved["provenance"].append(deepcopy(item))
        saved.setdefault("metrics", {})[test] = parameter_rows(variant, lang)
        saved.setdefault("condition_cards", {})[test] = [{"title": variant.get("title_ko", variant.get("title", "")),
            "body": variant.get("body", ""), "value_kind": "source_derived", **deepcopy(source),
            "supporting_sources": deepcopy(variant.get("supporting_sources", []))}]
    workspace["active_method_test"] = workspace["active_calculation_test"] = test
    st.session_state[STATE_KEY] = workspace
    refresh_reviews(workspace)
    go_to_page("method")


def render_workspace_variant_selector(workspace, test, lang):
    """A workspace never treats an unselected conditional branch as a recipe."""
    rid = workspace.get('product', {}).get('reference_key', '')
    variants = conditions(rid, test)
    if len(variants) < 2 or not workspace['tests'][test].get('source_variant_pending'):
        return
    from method_reference_defaults import SUPPLEMENTS
    record = next((r for r in SUPPLEMENTS if r.key == rid), None)
    if record is None:
        return
    st.info(_t(lang,"이 시험에는 원문 조건이 여러 개 있습니다. 라벨·제형·분석대상에 맞는 조건을 먼저 선택하세요.","This test has several source conditions. Select the branch for the label, dosage form and analyte."))
    from hashlib import sha256
    key = 'am_dp_variant_' + sha256((rid+test).encode()).hexdigest()[:16]
    ids = [v['key'] for v in variants]
    vid = st.selectbox(_t(lang,"원문 시험·조건 선택","Select the source test / condition"),ids,index=None,
        format_func=lambda value:next(v.get('title_ko',v['title']) if lang=='ko' else v['title'] for v in variants if v['key']==value),key=key)
    chosen = next((v for v in variants if v['key']==vid), None)
    st.button(_t(lang,"선택 조건 불러오기","Load the selected conditions"),key=key+'_load',disabled=not chosen or chosen.get('key') == 'applicability_check',
        on_click=_open_variant,args=(record,test,chosen,lang,lambda _: None))


def _open_plan(record, test, lang, go_to_page):
    from method_reference_ui import _prepare_lookup_reference
    from method_reference_defaults import seed_defaults, profile_from_reference
    workspace = _prepare_lookup_reference(record, lang)
    select_tests(workspace, list(dict.fromkeys([*workspace["selected"], test])))
    workspace = seed_defaults(workspace, test, profile_from_reference(record, lang), lang)
    target = workspace["tests"][test]
    if not any(target.get(field) for field in ("specification", "procedure", "source")):
        target["planning_only"] = True
        target["planning_guidance_url"] = Q6A_URL
    workspace["active_method_test"] = workspace["active_calculation_test"] = test
    st.session_state[STATE_KEY] = workspace
    refresh_reviews(workspace)
    go_to_page("method")


def render_dp_detail(lookup, preferred, lang, prefix, wire, go_to_page, test_control):
    from method_search_visuals import method_settings_html
    from method_reference_ui import _open_lookup_reference
    refs = [r for r in lookup["profile"]["references"] if r["material_type"] == "finished_product"]
    by_id = {r["id"]: r for r in refs}
    coverage = build_dp_test_coverage(refs, form=preferred.get("form", ""), lang=lang)
    by_test = {row["key"]: row for row in coverage}
    keys = list(by_test)
    if not keys:
        return
    test_widget = wire("test", keys, "DP:" + '|'.join(by_id))
    if st.session_state.get(test_widget) not in keys:
        st.session_state.pop(test_widget, None)
    test = test_control.selectbox(_t(lang,"설정할 시험","Test settings"), keys, index=keys.index("assay") if "assay" in keys else 0,
        format_func=lambda key: CATALOG[key][1 if lang == "ko" else 0] + (_t(lang," · 근거 대기"," · source pending") if by_test[key]["planning"] else ""), key=test_widget)
    row = by_test[test]
    summary = st.session_state[prefix]
    summary.update({"dp_test_keys": keys, "active_test_key": test, "planning_only": row["planning"], "variant_key": None})
    records = {record.key: record for record in lookup["linked_references"]}
    animate = st.session_state.get("vcc_motion_preference", True)
    if row["planning"]:
        summary["active_method_reference_id"] = None
        empty = {"id": "planning_only", "name": CATALOG[test][1 if lang == "ko" else 0], "tests": {}}
        st.html(method_settings_html(empty, test, lang, animate=False))
        st.info(_t(lang,"검토 후보 · 현재 연결된 완제 원문에 기준·조건이 없습니다. 값을 만들지 않고 빈 검토 기록으로 엽니다.","Review candidate: no product-source criterion or conditions are connected. Open an empty record without invented defaults."))
        st.link_button(_t(lang,"ICH Q6A 검토 범위","ICH Q6A planning scope"), Q6A_URL)
        if go_to_page:
            st.button(_t(lang,"이 시험 검토 기록 만들기","Create this test's review record"), key=prefix+'_open_plan_'+test,
                on_click=_open_plan, args=(records[preferred['id']], test, lang, go_to_page))
        return
    ids = row["source_ids"]
    source_widget = wire("test_source", ids, test)
    if st.session_state.get(source_widget) not in ids:
        st.session_state.pop(source_widget, None)
    initial = ids.index(preferred['id']) if preferred['id'] in ids else next((i for i, rid in enumerate(ids) if by_id[rid]['tests'][test]['fields'].get('procedure')), 0)
    rid = st.selectbox(_t(lang,"시험별 근거","Source for this test"), ids, index=initial,
        format_func=lambda value: by_id[value]['name'], key=source_widget)
    reference = by_id[rid]
    summary["active_method_reference_id"] = rid
    variants = conditions(rid, test)
    chosen = None
    if len(variants) > 1:
        variant_ids = [v['key'] for v in variants]
        variant_widget = wire("variant", variant_ids, rid+test)
        if st.session_state.get(variant_widget) not in variant_ids:
            st.session_state.pop(variant_widget, None)
        vid = st.selectbox(_t(lang,"원문 시험·조건 선택","Select the source test / condition"), variant_ids, index=None,
            format_func=lambda value: next(v.get('title_ko',v['title']) if lang=='ko' else v['title'] for v in variants if v['key']==value),
            key=variant_widget, placeholder=_t(lang,"라벨·제형·분석대상에 맞는 조건 선택","Choose the condition for the label, form and analyte"))
        chosen = next((v for v in variants if v['key']==vid), None)
    elif variants:
        chosen = variants[0]
    view = variant_reference(reference, test, chosen, multiple=len(variants)>1) if chosen else deepcopy(reference)
    if variants and chosen is None:
        # General variant text may contain several different Q values. None
        # becomes the selected criterion before the source variant is chosen.
        view['tests'][test]['fields']['specification'] = ''
        view['tests'][test].update({'criteria':[], 'unit':'', 'basis':'unknown'})
    st.html(method_settings_html(view, test, lang, animate=animate))
    if chosen:
        summary['variant_key'] = chosen['key']
        st.html(parameters_html(rid, chosen, lang))
        if chosen.get('conditional'):
            st.caption(_t(lang,"조건부 일반시험 · 코팅·함량비·각조 적용 범위를 확인하세요.","Conditional general test: confirm coating, content and monograph applicability."))
    elif variants:
        st.caption(_t(lang,"서로 다른 시험 조건은 자동으로 합치거나 기본 선택하지 않습니다.","Different source conditions are neither combined nor selected automatically."))
    notes = [s.get('source_note','') for s in view.get('provenance',[]) if s.get('source_note')]
    if any(s.get('historical') for s in reference.get('provenance',[])):
        st.caption(_t(lang,"과거 판본 참고 · 현행 각조·제품 라벨과 적용성을 별도로 확인하세요.","Historical reference: separately confirm the current monograph and product labelling."))
    with st.expander(_t(lang,"선택 조건의 원문·판본·상세","Selected conditions and exact source"), expanded=False):
        method = view['tests'][test]
        st.text(method['fields'].get('procedure',''))
        st.text(method['fields'].get('specification',''))
        for source in method.get('provenance',[]):
            st.link_button(source['source'],source['source_url'])
            st.caption(source.get('version','')+' · '+source.get('location',''))
        if chosen and chosen.get('body'):
            st.text(chosen['body'])
        for note in notes:
            st.text(note)
    if go_to_page:
        callback = _open_variant if chosen else _open_lookup_reference
        args = (records[rid],test,chosen,lang,go_to_page) if chosen else (records[rid],lang,go_to_page,test)
        st.button(_t(lang,"선택한 근거로 기시법 설정","Open method settings with this source"), key=prefix+'_open_'+rid,
            type='primary', icon=':material/science:', width='stretch', disabled=bool(variants and not chosen) or bool(chosen and chosen.get('key') == 'applicability_check'), on_click=callback, args=args)
