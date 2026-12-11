"""Visual desk for actual uploaded product, quality and nonclinical content."""
from __future__ import annotations

from html import escape
from hashlib import sha256
import json
import math
from pathlib import PurePosixPath
import re

import pandas as pd
import streamlit as st

from ctd_visuals import identity_cards, metric_range, observation_timeline
from document_intelligence import build_document_intelligence

CHOICES_KEY = "_vcc_intelligence_choices"


def _remember_choice(key):
    choices = st.session_state.setdefault(CHOICES_KEY, {})
    choices[key] = st.session_state[key]
    while len(choices) > 2048:
        choices.pop(next(iter(choices)))


def _saved_index(key, options, default=0):
    value = st.session_state.setdefault(CHOICES_KEY, {}).get(key)
    return options.index(value) if value in options else min(default, len(options) - 1)


def _quality_fingerprint(controls):
    fields = ("id", "document_id", "entity", "test", "criterion", "result", "batch", "timepoint", "unit", "basis", "analyte", "method", "location")
    values = [[*[row.get(key) for key in fields], row.get("source_ref", {})] for row in controls]
    return sha256(json.dumps(values, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:14]


def _has_value(value):
    return value is not None and str(value).strip() != ""


def quality_groups(controls, view="all"):
    """Navigation groups only; retain every source row and never join criteria."""
    groups, positions = [], {}
    units = {}
    families = {}
    for index, row in enumerate(controls):
        reference = row.get("source_ref") if isinstance(row.get("source_ref"), dict) else {}
        table = reference.get("table")
        if row.get("record_kind") != "timepoint_observation" or not _has_value(row.get("document_id")) or table is None or str(table).strip() == "" or not _has_value(row.get("test")) or not _has_value(row.get("batch")):
            continue
        identity = [row.get(key) for key in ("document_id", "entity", "test", "batch", "basis", "analyte", "method")]
        identity.extend(reference.get(key) for key in ("format", "part", "sheet", "table"))
        family = json.dumps(identity, sort_keys=True, ensure_ascii=False, default=str)
        families[index] = family
        if _has_value(row.get("unit")):
            units.setdefault(family, set()).add(str(row["unit"]))
    for index, row in enumerate(controls):
        criterion = _has_value(row.get("criterion"))
        observation = row.get("record_kind") == "timepoint_observation"
        result = observation or _has_value(row.get("result"))
        if view == "criteria" and not criterion or view == "results" and not result:
            continue
        reference = row.get("source_ref") if isinstance(row.get("source_ref"), dict) else {}
        can_group = index in families
        missing_unit_navigation = False
        if can_group:
            unit = row.get("unit")
            if not _has_value(unit) and not _has_value(row.get("result")) and len(units.get(families[index], set())) == 1:
                unit = next(iter(units[families[index]]))
                missing_unit_navigation = True
            identity = [families[index], unit]
            key = "series_" + sha256(json.dumps(identity, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:20]
        else:
            key = "row_" + sha256(json.dumps([index, row.get("id"), row.get("document_id"), reference], sort_keys=True, default=str).encode()).hexdigest()[:20]
        if key not in positions:
            positions[key] = len(groups)
            groups.append({"key": key, "rows": [], "series": can_group, "missing_unit_navigation": 0})
        group = groups[positions[key]]
        group["rows"].append(row)
        group["missing_unit_navigation"] += int(missing_unit_navigation)
    return groups


def _control_frame(rows, lang):
    return pd.DataFrame([{
        _t(lang, "시험", "Test"): row.get("test", ""), _t(lang, "기준", "Criterion"): row.get("criterion", ""),
        _t(lang, "결과", "Result"): row.get("result", ""), _t(lang, "방법", "Method"): row.get("method", ""),
        _t(lang, "배치", "Batch"): row.get("batch", ""), _t(lang, "시점", "Time point"): row.get("timepoint", ""),
        _t(lang, "분석 성분", "Analyte"): row.get("analyte", ""), _t(lang, "단위", "Unit"): row.get("unit", ""),
        _t(lang, "환산 기준", "Reporting basis"): row.get("basis", ""), _t(lang, "출처 문서", "Source document"): row.get("document_name", ""),
        _t(lang, "출처 ID", "Source ID"): str(row.get("document_id", ""))[:12],
        _t(lang, "원문 위치", "Source location"): row.get("location", ""),
        _t(lang, "표", "Table"): str(row.get("source_ref", {}).get("table") or ""),
        _t(lang, "행", "Row"): str(row.get("source_ref", {}).get("row") or ""),
        "CTD": row.get("section_code", "")
    } for row in rows])

STYLE = """<style>
.vcc-intro{margin:12px 0 14px;color:#53727c;font-size:.87rem;line-height:1.8}
.vcc-domain-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:13px 0 18px}
.vcc-domain{padding:18px 19px;border:1px solid #d4e5e5;border-radius:14px;background:linear-gradient(135deg,#fff,#eff7f4);color:#50717a;min-width:0;font-size:.76rem}
.vcc-domain b{display:block;font-size:1.9rem;font-weight:650;color:#205f5b;line-height:1.35;margin-bottom:5px}
.vcc-domain small{display:block;color:#526d76;font-size:.68rem;margin-top:7px;line-height:1.6}
.vcc-data-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:9px;margin:12px 0 17px}
.vcc-datum{border:1px solid #dce7e8;background:white;border-radius:11px;padding:14px 16px;min-width:0}.vcc-datum small{display:block;color:#526d76;font-size:.73rem;margin-bottom:7px}.vcc-datum strong{display:block;color:#2a5561;font-size:.96rem;line-height:1.7;overflow-wrap:anywhere}
.vcc-record{border:1px solid #d4e4e5;border-radius:16px;padding:21px 23px;background:linear-gradient(130deg,#fff,#f3f8f8);margin:12px 0}
.vcc-record h3{font-size:1.13rem!important;color:#255463;line-height:1.6;margin:5px 0 12px!important;padding:0!important}.vcc-record p{font-size:.87rem;color:#4e6c75;line-height:1.85;white-space:pre-wrap;overflow-wrap:anywhere;margin:8px 0}
.vcc-control-record{background:#fff;padding:22px 23px;border-radius:15px}.vcc-control-record h3{margin:10px 0 15px!important;font-size:1.03rem!important}.vcc-control-result small{display:block;color:#526d76;font-size:.73rem;margin-bottom:5px}.vcc-control-result strong{display:block;color:#174f53;font-size:clamp(1.45rem,2vw,1.9rem);font-weight:650;line-height:1.45;overflow-wrap:anywhere;white-space:pre-wrap}.vcc-control-unit{display:inline-block;font-size:.85rem;font-weight:500;color:#526d76;margin-left:7px}.vcc-control-criterion{display:grid;grid-template-columns:auto minmax(0,1fr);gap:12px;align-items:baseline;margin-top:16px;padding:12px 0;border-top:1px solid #e3ebed;border-bottom:1px solid #e3ebed;font-size:.79rem;line-height:1.75}.vcc-control-criterion span{color:#526d76}.vcc-control-criterion b{font-weight:550;color:#2a5561;overflow-wrap:anywhere;white-space:pre-wrap}.vcc-control-meta{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px;margin:14px 0 0}.vcc-control-meta div{min-width:0}.vcc-control-meta dt{font-size:.71rem;color:#526d76;margin-bottom:4px}.vcc-control-meta dd{margin:0;color:#315866;font-size:.8rem;line-height:1.65;overflow-wrap:anywhere;white-space:pre-wrap}
.vcc-status{display:inline-block;padding:4px 9px;border-radius:20px;background:#e7f3ec;color:#326857;font-size:.7rem}.vcc-status.attention{background:#fff1dc;color:#83561c}.vcc-status.pending{background:#edf1f4;color:#4d6875}
.vcc-steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:16px 0}.vcc-step{position:relative;padding:16px;border:1px solid #d7e5e6;border-radius:12px;background:#fff;min-width:0}.vcc-step small{display:block;color:#526d76;font-size:.72rem;margin-bottom:10px}.vcc-step p{font-size:.84rem;line-height:1.8;color:#355c67;overflow-wrap:anywhere;white-space:pre-wrap;margin:0}.vcc-step:not(:last-child)::after{content:'→';position:absolute;right:-10px;top:18px;color:#84aaa3;background:#f5f8f9;z-index:1}
.vcc-composition{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}.vcc-component{padding:12px 15px;border:1px solid #d4e5e0;border-radius:11px;background:#f0f7f3;flex:1;min-width:160px}.vcc-component b{display:block;font-size:.88rem;color:#2d665c}.vcc-component span{font-size:.78rem;color:#52766e;display:block;margin-top:6px;overflow-wrap:anywhere}
.vcc-plot{padding:20px;border:1px solid #d7e5e7;border-radius:14px;background:#fbfdfc;margin:14px 0}.vcc-plot p{font-size:.73rem;color:#526d76;margin:7px 0 0;line-height:1.7}
.vcc-dose-axis{position:relative;height:130px;margin:24px 45px 0}.vcc-dose-track{position:absolute;top:48px;left:0;right:0;height:8px;border-radius:8px;background:#d5e3e6}.vcc-dose-dot{position:absolute;top:46px;width:12px;height:12px;border-radius:50%;background:#548f9f;transform:translateX(-50%)}.vcc-dose-label{position:absolute;width:110px;transform:translateX(-50%);text-align:center;font-size:.72rem;color:#426876;line-height:1.4}.vcc-noael-marker{position:absolute;top:18px;transform:translateX(-50%);width:0;height:0;border-left:7px solid transparent;border-right:7px solid transparent;border-top:12px solid #b87c40}.vcc-noael-label{position:absolute;top:-4px;width:90px;text-align:center;transform:translateX(-50%);font-size:.67rem;color:#8d672f}
@keyframes vcc-domain-reveal{from{opacity:0;transform:translateY(7px)}to{opacity:1;transform:translateY(0)}}
@media(prefers-reduced-motion:no-preference){.vcc-record:not(.vcc-control-record){animation:vcc-domain-reveal .3s ease-out both}}
@media(max-width:750px){.vcc-domain-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.vcc-steps{grid-template-columns:repeat(2,minmax(0,1fr))}.vcc-step::after{display:none}}
</style>"""


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _value(value, lang, maximum=220):
    if value is None or value == "" or value == []:
        return _t(lang, "문서에서 미식별", "Not identified in source")
    if isinstance(value, list):
        value = " · ".join(map(str, value))
    value = str(value)
    return value if len(value) <= maximum else _t(lang, "상세 기술된 정보 · 근거에서 확인", "Detailed information · inspect evidence")


def _facts(fields, lang):
    return '<div class="vcc-data-grid">' + ''.join(
        f'<div class="vcc-datum"><small>{escape(label)}</small><strong>{escape(_value(value, lang))}</strong></div>'
        for label, value in fields) + '</div>'


def _evidence(record, lang, label=None):
    with st.expander(label or _t(lang, "근거 원문·출처 상세", "Source evidence and provenance"), expanded=False):
        st.text(f"{record.get('document_name', '')} · {record.get('section_code', '')} · {record.get('location', '')}")
        if record.get("document_id"):
            st.caption(_t(lang, "출처 식별자: ", "Source identifier: ") + str(record["document_id"]))
        if record.get("excerpt"):
            st.code(record["excerpt"], language=None, wrap_lines=True)
        for key in ("source_ref", "header_source_ref", "subheader_source_ref", "batch_merge_source_ref",
                    "result_source_ref", "criterion_source_ref", "parameter_source_ref", "batch_source_ref"):
            if record.get(key):
                st.code(json.dumps({key: record[key]}, ensure_ascii=False), language=None, wrap_lines=True)
        for fact in record.get("facts", []):
            st.text(f"{fact.get('label', '')}: {fact.get('value', '')} · {fact.get('location', '')}")
            if fact.get("source_ref"):
                st.code(json.dumps(fact["source_ref"], ensure_ascii=False), language=None, wrap_lines=True)
        for field, sources in record.get("field_sources", {}).items():
            for source in sources:
                st.text(f"{field} · {source.get('location', '')}")
                st.code(json.dumps(source.get("source_ref", {}), ensure_ascii=False), language=None, wrap_lines=True)


def _control_panel(controls, entity, lang, prefix, view="all", fingerprint=None):
    title = _t(lang, "원료의약품 관리", "Drug substance controls") if entity == "substance" else _t(lang, "완제품 관리", "Drug product controls")
    st.markdown("#### " + title)
    rows = [row for row in controls if row.get("entity") == entity]
    if not rows:
        st.info(_t(lang, "관리항목을 아직 식별하지 못했습니다. 해당 규격·시험법 자료와 가져온 범위를 확인하세요.", "No control item identified yet. Check specifications, methods and the imported scope."))
        return
    fingerprint = fingerprint or _quality_fingerprint(controls)
    groups = quality_groups(rows, view)
    if not groups:
        st.info(_t(lang, "이 보기에서 식별한 항목이 없습니다. 다른 보기를 선택하거나 전체 표를 확인하세요.", "No item identified in this view. Select another view or inspect the full table."))
    else:
        options = [group["key"] for group in groups]
        lookup = {group["key"]: group for group in groups}
        numbers = {value: index + 1 for index, value in enumerate(options)}
        key = f"{prefix}_{entity}_item_{fingerprint}_{view}"
        def label(value):
            group = lookup[value]
            first = group["rows"][0]
            test = str(first.get("test", ""))[:80]
            analyte = str(first.get("analyte") or "")
            if analyte and analyte not in test:
                test += " / " + analyte[:24]
            source = str(first.get("document_name", ""))[:48]
            if first.get("document_id"):
                source += " [" + str(first["document_id"])[:6] + "]"
            parts = [test, str(first.get("batch") or "")[:32], source]
            table = first.get("source_ref", {}).get("table")
            if table is not None:
                parts.append(_t(lang, f"표 {table}", f"Table {table}"))
            if group["series"]:
                start = str(first.get("timepoint") or "")[:12]
                end = str(group["rows"][-1].get("timepoint") or "")[:12]
                parts.append(start + " → " + end if start != end else start)
                parts.append(_t(lang, f"{len(group['rows'])}시점", f"{len(group['rows'])} time points"))
            return f"{numbers[value]:02d} · " + " · ".join(str(part) for part in parts if part)[:240]
        selected = st.selectbox(_t(lang, "원료 관리항목", "Substance control item") if entity == "substance" else _t(lang, "완제품 관리항목", "Product control item"),
                                options, format_func=label, index=_saved_index(key, options), key=key, on_change=_remember_choice, args=(key,))
        group = lookup[selected]
        row = group["rows"][0]
        if group["series"]:
            points = list(range(len(group["rows"])))
            point_key = f"{prefix}_{entity}_timepoint_{fingerprint}_{selected}"
            def point_label(index):
                item = group["rows"][index]
                result = item.get("result")
                text = str(result) if _has_value(result) else _t(lang, "미기재", "Not reported")
                return f"{index+1:02d} · {item.get('timepoint', '')} · {text}"
            point = st.selectbox(_t(lang, "근거를 확인할 시점", "Time point evidence"), points, format_func=point_label,
                                 index=_saved_index(point_key, points), key=point_key, on_change=_remember_choice, args=(point_key,))
            row = group["rows"][point]
            if group["missing_unit_navigation"]:
                st.caption(_t(lang, "단위가 비어 있는 미기재 시점도 같은 원문 범위의 시점으로 함께 표시합니다. 원문 단위값은 채우지 않습니다.",
                                   "Unreported time points with no unit remain in the same source series for navigation. Source unit values are not filled."))
        _control_record(row, group["rows"], lang)
    with st.expander(_t(lang, f"관리항목 전체 {len(rows)}행", f"All control rows · {len(rows)}"), expanded=False):
        st.dataframe(_control_frame(rows, lang), hide_index=True, width="stretch")


def _control_record(row, series, lang):
    statuses = {"within": (_t(lang, "기준 범위 안 · 수치 대조", "Within range · numeric comparison"), ""),
                "outside": (_t(lang, "기준 범위 밖 · 우선 확인", "Outside range · review first"), "attention"),
                "unassessed": (_t(lang, "비교 조건 확인", "Check comparison conditions"), "pending")}
    status, tone = statuses.get(row.get("comparison"), statuses["unassessed"])
    if row.get("evidence_status") == "criterion_only":
        status, tone = _t(lang, "관리 기준 식별 · 결과 미식별", "Criterion identified · result not identified"), "pending"
    criterion_only = row.get("evidence_status") == "criterion_only"
    primary_label, secondary_label = (_t(lang, "관리 기준", "Criterion"), _t(lang, "문서 기재 결과", "Reported result")) if criterion_only else (_t(lang, "문서 기재 결과", "Reported result"), _t(lang, "관리 기준", "Criterion"))
    primary_value, secondary_value = (row.get("criterion"), row.get("result")) if criterion_only else (row.get("result"), row.get("criterion"))
    unit = str(row.get("unit") or "").strip()
    unit_html = f'<span class="vcc-control-unit">{escape(unit)}</span>' if unit and _has_value(primary_value) and unit.casefold() not in str(primary_value).casefold() else ""
    token = sha256(json.dumps({key: row.get(key) for key in ("id", "document_id", "source_ref", "result", "criterion")}, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:12]
    motion = f'vcc-control-select-{token}'
    st.html(f'<style>@keyframes {motion}{{from{{opacity:0;transform:translateY(5px)}}to{{opacity:1;transform:translateY(0)}}}}'
            f'@media(prefers-reduced-motion:no-preference){{.vcc-control-record[data-selection="{token}"]{{animation:{motion} .3s ease-out both}}}}</style>'
            f'<article class="vcc-record vcc-control-record" data-selection="{token}"><span class="vcc-status {tone}">{escape(status)}</span><h3>{escape(str(row.get("test", "")))}</h3>'
            f'<div class="vcc-control-result"><small>{escape(primary_label)}</small><strong>{escape(_value(primary_value, lang))}{unit_html}</strong></div>'
            f'<div class="vcc-control-criterion"><span>{escape(secondary_label)}</span><b>{escape(_value(secondary_value, lang))}</b></div>'
            '<dl class="vcc-control-meta">' + ''.join(f'<div><dt>{escape(label)}</dt><dd>{escape(_value(value, lang))}</dd></div>' for label, value in
                [(_t(lang, "시험법", "Method"), row.get("method")), (_t(lang, "배치", "Batch"), row.get("batch"))]) + '</dl></article>')
    timeline = observation_timeline(series, row, lang)
    graph = timeline or metric_range(row, lang)
    if graph:
        st.html(graph)
    _evidence(row, lang, _t(lang, "관리항목 근거·출처", "Control-item evidence"))


def _quality(data, lang, prefix):
    composition = data.get("composition", [])
    if composition:
        if any(row.get('composition_context') == 'development_final_formula' for row in composition):
            st.caption(_t(lang,'제제개발 문서의 최종 처방입니다. 승인된 제조처방의 적용 판본은 별도 확인하세요.',
                          'Final formulation stated in pharmaceutical development. Confirm the applicable approved manufacturing version separately.'))
        preview, seen = [], set()
        for row in composition:
            token = tuple(str(row.get(key, "")) for key in ("component", "amount", "function", "strength", "evidence_status"))
            if token not in seen:
                seen.add(token)
                preview.append(row)
        st.html('<div class="vcc-composition">' + ''.join(
            f'<div class="vcc-component"><b>{escape(str(row.get("component", "")))}</b><span>{escape(str(row.get("amount", "")))}</span><span>{escape(str(row.get("strength", "")))} · {escape(str(row.get("function") or _t(lang,"역할 미기재","Role unstated")))}</span></div>'
            for row in preview[:3]) + '</div>')
        with st.expander(_t(lang, f"조성 전체 · 원문 {len(composition)}행", f"All composition · {len(composition)} source rows"), expanded=False):
            st.dataframe(pd.DataFrame([{
                _t(lang,"성분","Component"):row.get("component",""), _t(lang,"분량","Amount"):row.get("amount",""),
                _t(lang,"제품 함량 열","Presentation strength"):row.get("strength",""),
                _t(lang,"값의 종류","Value kind"):row.get("evidence_status","source wording"),
                _t(lang,"역할","Function"):row.get("function",""), _t(lang,"출처 문서","Source document"):row.get("document_name",""),
                _t(lang,"원문 위치","Source location"):row.get("location",""),
                _t(lang,"문서 식별자","Document ID"):str(row.get("document_id",""))[:16]
            } for row in composition]),hide_index=True,width="stretch")
            st.caption(_t(lang,"위 카드는 서로 다른 표기 3개를 미리 보여줍니다. 이 표에는 반복된 원문 행도 모두 남기며 성분명·역할의 동등성을 추정하지 않습니다.",
                              "The cards preview three distinct wordings. This table retains repeated source rows without inferring ingredient or role equivalence."))
    controls = data.get("controls", [])
    if any(row.get('record_scope') == 'development_batch_comparison' for row in controls):
        st.caption(_t(lang,'제제개발의 배치 비교표를 포함합니다. 해당 표를 승인된 완제품 규격으로 확정하지 않습니다.',
                      'Includes development batch comparisons; these tables do not establish approved finished-product specifications.'))
    fingerprint = _quality_fingerprint(controls)
    modes = ["criteria", "results", "all"]
    development_only = bool(controls) and all(row.get('record_scope')=='development_batch_comparison' for row in controls)
    default = 1 if development_only else 0 if any(_has_value(row.get("criterion")) for row in controls) else 1 if any(row.get("record_kind") == "timepoint_observation" or _has_value(row.get("result")) for row in controls) else 2
    view_key = f"{prefix}_quality_view_{fingerprint}"
    view = st.radio(_t(lang, "품질 정보 보기", "Quality information"), modes,
                    format_func=lambda value: {"criteria": _t(lang, "관리 기준", "Control criteria"), "results": _t(lang, "배치·시점 결과", "Batch / time-point results"), "all": _t(lang, "전체", "All")}[value],
                    index=_saved_index(view_key, modes, default), horizontal=True, key=view_key, on_change=_remember_choice, args=(view_key,))
    st.caption(_t(lang, "결과는 같은 문서·표·시험·배치·단위·환산 기준의 시점을 묶어 탐색합니다. 관측 행을 삭제하거나 규격을 자동 연결하지 않습니다.",
                       "Browse time points grouped by the same document, table, test, batch, unit and reporting basis. No observation is removed or automatically linked to a criterion."))
    for column, entity in zip(st.columns(2, gap="medium"), ("substance", "product")):
        with column:
            _control_panel(controls, entity, lang, prefix, view, fingerprint)
    unassigned = [row for row in controls if row.get("entity") not in {"substance", "product"}]
    if unassigned:
        with st.expander(_t(lang, f"원료·완제품 적용 범위 확인 {len(unassigned)}건", f"Substance/product scope unassigned · {len(unassigned)}")):
            st.dataframe(_control_frame(unassigned, lang), hide_index=True, width="stretch")
    st.caption(_t(lang, "명시된 관리 기준과 문서 기재 결과입니다. 약전·승인 규격의 적용성 및 출하 판정은 검토자가 확인합니다.",
                  "These are stated controls and reported values. Review compendial/approved specification applicability and release decisions separately."))


_DOSE = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*(mg/kg(?:/(?:day|d))?|µg/kg(?:/(?:day|d))?|μg/kg(?:/(?:day|d))?|ug/kg(?:/(?:day|d))?|mg/mL|mg/L)\s*$", re.I)
_DOSE_GROUP = re.compile(r"^\s*([0-9]+(?:\.[0-9]+)?(?:\s*,\s*[0-9]+(?:\.[0-9]+)?)+)\s*(mg/kg(?:/(?:day|d))?|µg/kg(?:/(?:day|d))?|μg/kg(?:/(?:day|d))?|ug/kg(?:/(?:day|d))?|mg/mL|mg/L)\s*$", re.I)


def dose_graph(study, lang):
    """Show only explicitly matching numeric dose units, without conversion."""
    raw_values = []
    if len(study.get("doses", [])) > 12 or any(len(str(raw)) > 180 for raw in study.get("doses", [])):
        return ""
    for raw in study.get("doses", []):
        group = _DOSE_GROUP.fullmatch(str(raw))
        raw_values.extend([f"{number.strip()} {group[2]}" for number in group[1].split(",")] if group else [str(raw)])
    parsed = [_DOSE.fullmatch(value) for value in raw_values]
    if not parsed or any(match is None for match in parsed):
        return ""
    units = {match[2].casefold() for match in parsed}
    if len(units) != 1:
        return ""
    values = [(float(match[1]), raw) for raw, match in zip(raw_values, parsed)]
    if len(values) > 12 or any(not math.isfinite(value) for value, _ in values) or max(value for value, _ in values) <= 0:
        return ""
    maximum = max(value for value, _ in values)
    points = []
    for index, (value, label) in enumerate(values):
        position = 100 * value / maximum
        top = 74 if index % 2 == 0 else 103
        points.append(f'<span class="vcc-dose-dot" style="left:{position:.3f}%"></span><span class="vcc-dose-label" style="left:{position:.3f}%;top:{top}px">{escape(label)}</span>')
    noael = _DOSE.fullmatch(str(study.get("noael", "")))
    marker = ""
    if noael and noael[2].casefold() in units and study.get("status") == "reported" and 0 <= float(noael[1]) <= maximum:
        position = 100 * float(noael[1]) / maximum
        marker = f'<span class="vcc-noael-marker" data-noael-marker="true" style="left:{position:.3f}%"></span><span class="vcc-noael-label" style="left:{position:.3f}%">NOAEL</span>'
    title = _t(lang, "문서 기재 시험용량", "Study doses stated in source")
    note = _t(lang, "같은 단위의 용량만 표시합니다. NOAEL은 보고된 값이 같은 단위일 때만 표시하며, 인체 안전용량으로 환산하지 않습니다.",
              "Only matching dose units are plotted. A reported NOAEL marker requires the same unit. No human-dose conversion is performed.")
    return f'<figure class="vcc-plot"><strong>{title}</strong><div class="vcc-dose-axis" role="group" aria-label="{title}"><div class="vcc-dose-track"></div>{"".join(points)}{marker}</div><p>{note}</p></figure>'


def _nonclinical(data, lang, prefix):
    studies = sorted(data.get("studies", []), key=lambda row: row.get("record_kind") == "summary_row")
    if not studies:
        st.info(_t(lang, "구조화할 전임상 독성시험을 아직 식별하지 못했습니다. 비임상 요약·독성시험 보고서와 가져온 범위를 확인하세요.",
                   "No structured nonclinical toxicology study identified yet. Check nonclinical summaries, toxicology reports and the imported scope."))
        return
    index = st.selectbox(_t(lang, "전임상 독성시험", "Nonclinical toxicology study"), list(range(len(studies))),
                         format_func=lambda i: f"{i+1:02d} · {studies[i].get('study_id') or studies[i].get('study_type') or 'Study'} · {studies[i].get('species', '')} · " + (_t(lang, "목록", "Summary") if studies[i].get("record_kind") == "summary_row" else _t(lang, "상세 근거", "Study evidence")), key=f"{prefix}_study")
    study = studies[index]
    if any(row.get("record_kind") == "summary_row" for row in studies):
        st.caption(_t(lang, "목록 행과 상세표는 별도 근거 기록입니다. 같은 시험이 반복될 수 있어 표시 건수를 독립 시험 수로 보지 않습니다.",
                          "Summary rows and detailed tables are separate evidence records. The same study can recur; record counts are not independent study counts."))
    states = {"reported": _t(lang, "문서상 시험 정보 기재", "Study information reported"), "planned": _t(lang, "계획 자료", "Planned study"),
              "not_provided": _t(lang, "미수행·미제공 언급", "Not performed/provided mentioned"), "partial": _t(lang, "일부 정보 · 추가 확인", "Partial information · review")}
    status = states.get(study.get("status"), _t(lang, "보고 상태 확인", "Check reporting status"))
    noael_label = _t(lang, "NOAEL · 계획자료 기재값", "NOAEL · planned-source value") if study.get("status") == "planned" else _t(lang, "NOAEL · 문서 기재값", "NOAEL · stated value")
    fields = [(_t(lang, "시험 유형", "Study type"), study.get("study_type")), (_t(lang, "시험종", "Species"), study.get("species")),
              (_t(lang, "투여경로", "Route"), study.get("route")), (_t(lang, "시험 기간", "Duration"), study.get("duration")),
              (noael_label, study.get("noael")), (_t(lang, "LOAEL · 문서 기재값", "LOAEL · stated value"), study.get("loael"))]
    st.html(f'<article class="vcc-record"><span class="vcc-status pending">{escape(status)}</span><h3>{escape(str(study.get("study_id") or study.get("study_type") or "Study"))}</h3>' + _facts(fields, lang) + '</article>')
    graph = dose_graph(study, lang)
    if graph:
        st.html(graph)
    else:
        st.html(_facts([(_t(lang, "시험용량 · 원문 단위 유지", "Study doses · source units"), study.get("doses"))], lang))
    findings = study.get("findings", [])
    fields = [(_t(lang, f"주요 독성 소견 {i}", f"Toxicology finding {i}"), finding) for i, finding in enumerate(findings[:3], 1)]
    fields.append((_t(lang, "문서의 결과·결론", "Reported outcome"), study.get("outcome")))
    st.html(_facts(fields, lang))
    st.text(_t(lang, "출처 문서: ", "Source document: ") + str(study.get("document_name", "")))
    st.caption(_t(lang, "시험별 자료를 분리해 표시합니다. 전임상 결과의 임상 적용성과 제품 연결은 별도 확인이 필요합니다.",
                  "Study records remain separate. Clinical relevance and attribution to a product need separate review."))
    _evidence(study, lang, _t(lang, "독성시험 근거·출처", "Toxicology-study evidence"))


def _resolution(data, lang, prefix):
    issues = data.get("issues", [])
    if not issues:
        st.info(_t(lang, "명시된 이슈·원인·대응·보완 근거를 아직 연결하지 못했습니다. 검토 의견서·보완 답변·개발 보고서를 함께 가져오세요.",
                   "No explicit issue/cause/action/evidence chain identified yet. Import review comments, responses and development reports together."))
        return
    index = st.selectbox(_t(lang, "이슈 해결 전략", "Issue-resolution strategy"), list(range(len(issues))),
                         format_func=lambda i: f"{i+1:02d} · {str(issues[i].get('issue', ''))[:90]}", key=f"{prefix}_issue")
    issue = issues[index]
    states = {"proposed": _t(lang, "제안된 대응", "Proposed action"), "in_progress": _t(lang, "진행 중 기재", "Reported in progress"),
              "evidence_reported": _t(lang, "결과·근거 기재 · 검토 전", "Outcome/evidence stated · unconfirmed"), "unverified": _t(lang, "보완 근거 확인 필요", "Supporting evidence unverified"),
              "not_provided": _t(lang, "대응 근거 미식별", "Action evidence not identified")}
    st.html(f'<article class="vcc-record"><span class="vcc-status pending">{escape(states.get(issue.get("status"), states["unverified"]))}</span><h3>{escape(_value(issue.get("issue"), lang))}</h3></article>')
    cause_label = _t(lang, "원인 가설", "Suspected cause") if issue.get("cause_status") == "suspected" else _t(lang, "문서상 원인", "Stated cause")
    steps = [(cause_label, issue.get("cause")), (_t(lang, "대응 전략", "Action"), issue.get("action")),
             (_t(lang, "보완 근거", "Supporting evidence"), issue.get("evidence")), (_t(lang, "기재된 결과", "Reported outcome"), issue.get("outcome"))]
    st.html('<div class="vcc-steps">' + ''.join(f'<article class="vcc-step"><small>{i:02d} · {escape(label)}</small><p>{escape(_value(value, lang))}</p></article>' for i, (label, value) in enumerate(steps, 1)) + '</div>')
    if issue.get("evidence_type") == "reference_only":
        st.info(_t(lang, "보완자료는 참조 정보로 기재되어 있습니다. 참조의 존재만으로 결과가 검증된 상태로 표시하지 않습니다.",
                   "Supporting material is referenced only. The reference does not verify its results."))
    links = issue.get("links", [])
    filename_stems = {PurePosixPath(str(link.get("target", ""))).stem.casefold() for link in links
                      if PurePosixPath(str(link.get("target", ""))).suffix.casefold() in {".pdf", ".docx", ".xlsx", ".txt"}}
    for link in links:
        if str(link.get("target", "")).casefold() in filename_stems:
            continue
        note = _t(lang, "동일 파일명 업로드 있음 · 내용 검토 전", "Matching uploaded filename · content unreviewed") if link.get("matching_upload_ids") else _t(lang, "참조 대상 · 업로드 연결 미확인", "Referenced target · upload link unconfirmed")
        st.text(f"{link.get('target', '')} · {note}")
    st.caption(_t(lang, "문서에 명시된 연결을 보여줍니다. 원인 확정·조치 효과·이슈 종결은 근거를 검토한 뒤 판단합니다.",
                  "These links reflect source statements. Confirm causality, action effectiveness and closure after reviewing evidence."))
    _evidence(issue, lang, _t(lang, "이슈·대응 근거 원문·출처", "Issue and response evidence"))


def render(report, metrics, lang="ko", *, prefix="document_intelligence", intelligence=None, show_identity=False):
    intelligence = intelligence or build_document_intelligence(report, metrics)
    st.html(STYLE)
    if show_identity:
        st.html(identity_cards(intelligence["quality"].get("identity", {}), lang))
    counts = intelligence["counts"]
    cards = [(counts["substance_controls"], _t(lang, "원료 관리항목", "Substance controls"), _t(lang, "규격·시험법·기재 결과", "Specifications, methods and reported values")),
             (counts["product_controls"], _t(lang, "완제품 관리항목", "Product controls"), _t(lang, "완제 기준과 배치 결과", "Product criteria and batch results")),
             (counts["studies"], _t(lang, "독성 근거 기록", "Toxicology records"), _t(lang, "목록·상세 및 계획·보고 구분", "Summary/detail and planned/reported kept separate")),
             (counts["issues"], _t(lang, "이슈·해결 전략", "Issues and resolution strategies"), _t(lang, "원인·대응·보완 근거", "Cause, action and supporting evidence"))]
    st.html('<div class="vcc-domain-grid">' + ''.join(f'<article class="vcc-domain"><b>{value}</b>{label}<small>{note}</small></article>' for value, label, note in cards) + '</div>')
    domains = ["quality", "nonclinical", "resolution"]
    domain_key = f"{prefix}_domain"
    choice = st.radio(_t(lang, "핵심 정보", "Key information"), domains,
                                  format_func=lambda key: {"quality": _t(lang, "원료·완제품 관리", "Substance / product controls"),
                                                           "nonclinical": _t(lang, "전임상 독성", "Nonclinical toxicology"),
                                                           "resolution": _t(lang, "이슈 해결·보완 근거", "Resolution / supporting evidence")}[key],
                                  index=_saved_index(domain_key, domains), key=domain_key, horizontal=True, on_change=_remember_choice, args=(domain_key,))
    if choice == "nonclinical":
        _nonclinical(intelligence["nonclinical"], lang, prefix)
    elif choice == "resolution":
        _resolution(intelligence["resolution"], lang, prefix)
    else:
        _quality(intelligence["quality"], lang, prefix)
    if intelligence.get("limited"):
        st.caption(_t(lang, "일부 추출·식별 범위가 제한되어 있습니다. 미식별 정보는 원본과 나머지 자료에서 확인하세요.",
                      "Extraction or identification is limited for some content. Check originals and remaining materials for unidentified information."))
    if intelligence.get("limitations") or intelligence.get("notes"):
        with st.expander(_t(lang, "추출 검토 메모", "Extraction review notes"), expanded=False):
            for note in intelligence.get("limitations", []) + intelligence.get("notes", []):
                st.text(note)
    return intelligence
