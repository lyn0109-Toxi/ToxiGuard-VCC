"""Compact, source-scoped calculation journey for imported validation data.

This renderer observes the production model. It neither evaluates workbook
formulas nor invents acceptance criteria or a validation approval.
"""
from __future__ import annotations

from html import escape
import math

KINDS = ("linearity", "accuracy", "precision", "robustness", "lod", "loq")
_LABELS = {
    "linearity": ("회귀", "Regression"), "accuracy": ("정확성", "Accuracy"),
    "precision": ("정밀성", "Precision"), "robustness": ("완건성", "Robustness"),
    "lod": ("LOD", "LOD"), "loq": ("LOQ", "LOQ"),
}

STYLE = '''<style>
.vj{font-family:inherit;color:#2b4d58;margin:8px 0 14px;padding:13px 16px 11px;border:1px solid #dfe9ee;border-radius:15px;background:linear-gradient(110deg,#f4fbfd 0%,#fff 48%,#f8f5fc 100%);box-sizing:border-box}.vj *{box-sizing:border-box}.vj-head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0 0 11px}.vj-scope{font-size:.66rem;color:#617b89;overflow-wrap:anywhere}.vj-title{font-size:.76rem;font-weight:600;margin:0!important;color:#2b4d58}.vj-route{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:27px;margin:0;padding:0;list-style:none}.vj-step{position:relative;min-width:0;padding-left:31px}.vj-num{position:absolute;left:0;top:2px;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;color:#478ba2;background:#e1f1f7;font-size:.58rem;font-variant-numeric:tabular-nums}.vj-step:nth-child(3) .vj-num{color:#8069a4;background:#ece5f5}.vj-step:last-child .vj-num{color:#8a6c43;background:#f5ecdf}.vj-link{position:absolute;right:-23px;top:12px;width:20px;height:1px;background:#cadde6}.vj-link:after{content:"";position:absolute;left:0;top:-2px;width:5px;height:5px;border-radius:50%;background:#7cb9d1}.vj-step:last-child .vj-link{display:none}.vj-label{font-size:.63rem;color:#66808a;display:block;line-height:1.6}.vj-value{font-weight:600;color:#365d70;font-size:1.02rem;line-height:1.5;display:block;font-variant-numeric:tabular-nums;overflow-wrap:anywhere}.vj-value.review{font-size:.83rem;color:#997c52}.vj-value.alert{color:#aa5c59}.vj-note{font-size:.59rem;line-height:1.55;color:#73858e;display:block;overflow-wrap:anywhere}.vj-checks{display:flex;gap:5px;flex-wrap:wrap;margin-top:3px}.vj-checks span{font-size:.56rem;line-height:1.45;color:#647888}.vj-checks .outside{color:#ad615b}.vj-checks .held{color:#997c52}.vj-foot{display:flex;flex-wrap:wrap;gap:5px 13px;border-top:1px solid #e2eaf0;margin:10px 0 0;padding-top:8px;font-size:.59rem;line-height:1.6;color:#73858e}.vj-issue{color:#997c52}.vj-issue.mismatch,.vj-issue.outside{color:#ad615b}.vj-empty{font-size:.68rem;color:#87929a;padding:4px 0}.vj[data-animate=false] *{animation:none!important;transition:none!important}
@keyframes vj-source-route{0%{transform:translateX(0);opacity:0}20%{opacity:1}100%{transform:translateX(20px);opacity:0}}
@keyframes vj-reveal{from{opacity:.5;transform:translateY(3px)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:no-preference){.vj[data-animate=true] .vj-link:after{animation:vj-source-route 1.2s ease-out 1 both;animation-delay:var(--vj-delay,0ms)}.vj[data-animate=true] .vj-value{animation:vj-reveal .45s ease-out 1 both;animation-delay:var(--vj-delay,0ms)}}
@media(prefers-reduced-motion:reduce){.vj *{animation:none!important;transition:none!important}}
@media(max-width:650px){.vj{padding:12px}.vj-route{grid-template-columns:repeat(2,minmax(0,1fr));gap:14px 24px}.vj-step:nth-child(2) .vj-link{display:none}.vj-head{align-items:flex-start}.vj-value{font-size:.97rem}.vj-note{font-size:.58rem}}
</style>'''


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _source_key(source):
    return (str(source.get("source_sha256", "")), str(source.get("sheet", "")),
            str(source.get("coordinate", "")))


def _sources(record):
    found = list(record.get("sources", []))
    for key in ("x_source", "y_source", "source", "reporting_source", "reference_label_source"):
        if isinstance(record.get(key), dict):
            found.append(record[key])
    return [source for source in found if isinstance(source, dict) and source.get("coordinate")]


def journey_summary(review, *, sheet_name=None, characteristic=None, group_id=None, series_id=None):
    """Summarize exact selected source records without inferring acceptance.

    Omit selectors to summarize all connected sheets. Invalid selectors fail
    closed, so a stale selection cannot silently display another analyte.
    ``checks`` are supplied by the calculation model; a chart's availability or
    a high R² never substitutes for a source-linked criterion comparison.
    """
    if characteristic is not None and characteristic not in KINDS:
        raise ValueError("Unknown validation characteristic")
    if group_id is not None and characteristic in {None, "linearity"}:
        raise ValueError("Select a performance characteristic before its group")
    if series_id is not None and characteristic != "linearity":
        raise ValueError("Select regression before its series")
    sheets = review.get("sheets", [])
    if sheet_name is not None:
        sheets = [sheet for sheet in sheets if sheet.get("name") == sheet_name]
        if not sheets:
            raise ValueError("Selected worksheet is unavailable")
    out = {"sheet_count": len(sheets), "source_sheet_count": len(review.get("source_sheets") or review.get("sheets", [])),
           "connected_sheet_count": len(review.get("sheets", [])), "series_count": 0, "calculated_series": 0,
           "performance_groups": 0, "calculated_groups": 0, "input_slots": 0,
           "unused_slots": 0, "input_points": 0,
           "usable_points": 0, "held_points": 0, "calculated_outputs": 0,
           "source_cells": 0, "criteria": 0, "checks_within": 0,
           "checks_outside": 0, "checks_held": 0, "unchecked_scopes": 0,
           "formula_snapshots": 0, "snapshot_matches": 0, "snapshot_mismatches": 0,
           "detection_holds": 0, "calculation_holds": 0, "not_applicable_scopes": 0,
           "awaiting_data": False, "resource_held": False, "scope_labels": [],
           "sheet_name": sheet_name, "characteristic": characteristic,
           "group_id": group_id, "series_id": series_id, "issues": []}
    sources, cache_sources, matched_sources, mismatched_sources, criteria = set(), set(), set(), set(), set()
    found_group, found_series = group_id is None, series_id is None

    def consume(record, kind):
        nonlocal found_group, found_series
        slots = record.get("points", [])
        # Only the model may identify entirely empty, optional template slots.
        # A partial observation, formula hold or missing required result stays
        # active. The original slots remain available in the source packet.
        points = [point for point in slots if point.get("planned_unused") is not True]
        out["input_slots"] += len(slots)
        out["unused_slots"] += len(slots) - len(points)
        out["input_points"] += len(points)
        out["usable_points"] += sum(bool(point.get("usable")) for point in points)
        out["held_points"] += sum(not point.get("usable", False) for point in points)
        for point in points:
            for source in _sources(point):
                sources.add(_source_key(source))
                if source.get("kind") == "formula":
                    cache_sources.add(_source_key(source))
        if kind == "linearity":
            out["series_count"] += 1
            found_series = found_series or record.get("id") == series_id
            metrics = record.get("regression", {})
            calculated = _finite(metrics.get("slope")) and _finite(metrics.get("intercept"))
            out["calculated_series"] += bool(calculated)
            out["calculation_holds"] += bool(points) and not calculated
            out["calculated_outputs"] += sum(_finite(metrics.get(key)) for key in ("slope", "intercept", "r2"))
            snapshots = record.get("source_metrics", [])
            label = record.get("name", "")
        else:
            out["performance_groups"] += 1
            found_group = found_group or record.get("id") == group_id
            metrics = record.get("metrics", {})
            out["calculated_groups"] += record.get("status") == "calculated"
            out["calculation_holds"] += bool(points) and record.get("status") != "calculated"
            keys = {"accuracy": ("recovery_mean", "sd", "rsd"), "precision": ("mean", "sd", "rsd"),
                    "robustness": ("max_abs_delta",), "lod": ("value",), "loq": ("value", "recovery_mean", "rsd")}[kind]
            out["calculated_outputs"] += sum(_finite(metrics.get(key)) for key in keys)
            snapshots = record.get("source_values", [])
            label = record.get("label", "")
        if label:
            out["scope_labels"].append(str(label))
        for snapshot in snapshots:
            for source in _sources(snapshot):
                identity = _source_key(source)
                sources.add(identity)
                if source.get("kind") == "formula" or snapshot.get("role") == "formula_cache_unverified":
                    cache_sources.add(identity)
                match = snapshot.get("independent_calculation_matches_snapshot")
                if match is True:
                    matched_sources.add(identity)
                elif match is False:
                    mismatched_sources.add(identity)
        for criterion in record.get("criteria", []):
            evidence = tuple(sorted(_source_key(s) for s in _sources(criterion)))
            # Only an explicit source-linked criterion counts as connected.
            if evidence and any(_finite(criterion.get(key)) for key in ("lower", "upper")):
                criteria.add((str(criterion.get("metric", "")), str(criterion.get("operator", "")),
                              str(criterion.get("lower", "")), str(criterion.get("upper", "")), evidence))
                sources.update(evidence)
        checks = record.get("checks", [])
        if not checks:
            out["unchecked_scopes"] += 1
        for check in checks:
            evidence = _sources(check)
            # A supplied numeric result without criterion provenance is held.
            has_bound = any(_finite(check.get(key)) for key in ("lower", "upper"))
            status = check.get("status") if evidence and has_bound else "held"
            out[{"within": "checks_within", "outside": "checks_outside"}.get(status, "checks_held")] += 1
            sources.update(_source_key(s) for s in evidence)

    for sheet in sheets:
        if characteristic in {None, "linearity"}:
            for series in sheet.get("series", []):
                if series_id is None or series.get("id") == series_id:
                    consume(series, "linearity")
        if characteristic != "linearity":
            for kind, panel in sheet.get("panels", {}).items():
                if kind not in KINDS or (characteristic is not None and kind != characteristic):
                    continue
                groups = panel.get("groups", [])
                for group in groups:
                    if group_id is None or group.get("id") == group_id:
                        consume(group, kind)
                if group_id is None and not groups:
                    if panel.get("status") == "not_applicable":
                        out["not_applicable_scopes"] += 1
                    else:
                        out["unchecked_scopes"] += 1
    if not found_group or not found_series:
        raise ValueError("Selected validation data group is unavailable")
    for hold in review.get("detection_holds", []):
        source = hold.get("source", {})
        if characteristic in {None, "linearity"} and (sheet_name is None or source.get("sheet") == sheet_name):
            out["detection_holds"] += 1
    out["resource_held"] = review.get("coverage_status") == "resource_limit_exceeded" or review.get("performance", {}).get("status") == "resource_limit_exceeded"
    out["awaiting_data"] = not (out["input_points"] or out["not_applicable_scopes"]) and not out["resource_held"]
    out.update(source_cells=len(sources), criteria=len(criteria), formula_snapshots=len(cache_sources),
               snapshot_matches=len(matched_sources), snapshot_mismatches=len(mismatched_sources))
    for key, count in (("held_input", out["held_points"]), ("outside", out["checks_outside"]),
                       ("held_check", out["checks_held"]), ("criterion", out["unchecked_scopes"]),
                       ("cache", out["formula_snapshots"]), ("mismatch", out["snapshot_mismatches"]),
                       ("detection", out["detection_holds"]), ("calculation", out["calculation_holds"]),
                       ("waiting", int(out["awaiting_data"])), ("resource", int(out["resource_held"]))):
        if count:
            out["issues"].append({"kind": key, "count": count})
    return out


def journey_html(review, lang="ko", *, animate=True, sheet_name=None, characteristic=None, group_id=None, series_id=None, replay_token=0):
    """Four compact evidence stages, with finite, optional reveal motion."""
    if not isinstance(replay_token, int) or isinstance(replay_token, bool) or replay_token < 0:
        raise ValueError("Replay token must be a nonnegative integer")
    data = journey_summary(review, sheet_name=sheet_name, characteristic=characteristic,
                           group_id=group_id, series_id=series_id)
    e = lambda value: escape(str(value), quote=True)
    scope = [sheet_name or _t(lang, "연결된 전체 시트", "All connected worksheets")]
    if characteristic:
        scope.append(_t(lang, *_LABELS[characteristic]))
    if (group_id is not None or series_id is not None) and data["scope_labels"]:
        scope.append(data["scope_labels"][0])
    total_checks = data["checks_within"] + data["checks_outside"] + data["checks_held"]
    criteria_value = (_t(lang, f"{data['checks_within']} 기준 내", f"{data['checks_within']} within") if total_checks
                      else _t(lang, "기준 확인", "Criteria pending"))
    if data["checks_outside"]:
        criteria_value = _t(lang, f"{data['checks_outside']} 기준 밖", f"{data['checks_outside']} outside")
    not_applicable = bool(data["not_applicable_scopes"] and not (data["series_count"] or data["performance_groups"]))
    if not_applicable:
        criteria_value = _t(lang, "해당 없음", "Not applicable")
    calculated = data["calculated_series"] + data["calculated_groups"]
    steps = [
        (_t(lang, "원본 입력", "Source inputs"), _t(lang, f"{data['input_points']}점", f"{data['input_points']} points"),
         _t(lang, f"사용 가능 {data['usable_points']}점", f"{data['usable_points']} usable points"), ""),
        (_t(lang, "독립 재계산", "Independent calculation"), _t(lang, f"{data['calculated_outputs']}결과", f"{data['calculated_outputs']} results"),
         _t(lang, f"{calculated}개 세트·그룹", f"{calculated} series / groups"), ""),
        (_t(lang, "기준 비교", "Criterion comparison"), criteria_value,
         _t(lang, "원문 적용 범위", "Source applicability") if not_applicable else _t(lang, f"원문 기준 {data['criteria']}개", f"{data['criteria']} source criteria"),
         "alert" if data["checks_outside"] else "review" if not total_checks or data["checks_held"] else ""),
        (_t(lang, "확인사항", "Review items"), _t(lang, f"{len(data['issues'])}종류", f"{len(data['issues'])} categories") if data["issues"] else _t(lang, "표시 이슈 없음", "No flagged items"),
         _t(lang, "아래 근거에서 확인", "See source evidence below") if data["issues"] else _t(lang, "계산과 기준 비교 결과", "Calculation and comparison results"),
         "review" if data["issues"] else ""),
    ]
    route = []
    for index, (label, value, note, cls) in enumerate(steps):
        route.append('<li class="vj-step" style="--vj-delay:'+str(index*180)+'ms"><span class="vj-num" aria-hidden="true">'+str(index+1)+'</span><span class="vj-label">'+e(label)+'</span><b class="vj-value '+cls+'">'+e(value)+'</b><span class="vj-note">'+e(note)+'</span><i class="vj-link" aria-hidden="true"></i></li>')
    issue_labels = {
        "held_input": ("입력 보류", "Held inputs"), "outside": ("기준 밖", "Outside criteria"),
        "held_check": ("비교 보류", "Held comparisons"), "criterion": ("기준 미연결", "Criteria not connected"),
        "cache": ("수식 저장값 미검증", "Unverified formula snapshots"), "mismatch": ("저장값과 재계산 불일치", "Snapshot differs from calculation"),
        "detection": ("X/Y 연결 확인", "X/Y mapping review"), "calculation": ("계산 보류", "Held calculations"),
        "waiting": ("연결 자료 대기", "Awaiting connected data"), "resource": ("분석 한도 초과", "Review limit exceeded"),
    }
    foot = ['<span class="vj-issue '+e(issue["kind"])+'">'+e(_t(lang, *issue_labels[issue["kind"]]))+' '+str(issue["count"])+'</span>' for issue in data["issues"]]
    if data["snapshot_matches"]:
        foot.append('<span>'+e(_t(lang, "재계산과 저장값 일치", "Calculation matches snapshot"))+' '+str(data["snapshot_matches"])+'</span>')
    if data["unused_slots"]:
        foot.append('<span>'+e(_t(lang, "미사용 폼 슬롯", "Unused template slots"))+' '+str(data["unused_slots"])+'</span>')
    foot.append('<span>'+e(_t(lang, "계산·기준 비교는 밸리데이션 승인 전입니다.", "Calculations and criterion comparisons precede validation approval."))+'</span>')
    return STYLE+'<section class="vj" data-animate="'+str(bool(animate)).lower()+'" data-replay="'+str(replay_token)+'" data-characteristic="'+e(characteristic or "all")+'" data-group="'+e(group_id or series_id or "all")+'" aria-label="'+e(_t(lang, "엑셀 검증 근거 흐름", "Workbook validation evidence journey"))+'"><header class="vj-head"><h4 class="vj-title">'+e(_t(lang, "원본에서 검증 결과까지", "From source to review"))+'</h4><span class="vj-scope">'+e(" / ".join(scope))+'</span></header><ol class="vj-route">'+''.join(route)+'</ol><div class="vj-foot">'+''.join(foot)+'</div></section>'


__all__ = ["journey_summary", "journey_html"]
