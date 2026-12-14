"""Compact validation characteristic graphics over source-linked review data.

Scientific calculations and grouping belong to validation_performance. These
renderers scale supplied observations only; source statements and unverified
formula caches never become chart observations or acceptance decisions.
"""
from __future__ import annotations

import base64
from html import escape
import math

KEYS = ("accuracy", "precision", "robustness", "lod", "loq")
MAX_PLOT_POINTS = 180

STYLE = '''<style>
.vperf{color:#2d5558;box-sizing:border-box}.vperf-overview{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:0;margin:7px 0 14px;padding:13px 0 8px;border-top:1px solid #e5ece8;border-bottom:1px solid #e5ece8}.vperf-summary{border:0;border-right:1px solid #e4ebe7;background:transparent;padding:0 15px;min-width:0}.vperf-summary:last-child{border-right:0}.vperf-summary.waiting,.vperf-summary.held{background:transparent}.vperf-summary-top{display:flex;gap:7px;align-items:center;margin-bottom:5px}.vperf-icon{display:inline-flex;align-items:center;justify-content:center;flex:none;line-height:0}.vperf-icon-placeholder{display:inline-block;width:30px;height:30px;border:1px solid #dbe7df;border-radius:50%;background:#f3f7f4}.vperf-summary h4{font-size:.72rem!important;font-weight:550!important;margin:0!important}.vperf-summary small{display:block;font-size:.59rem;color:#8b9a92;overflow-wrap:anywhere;line-height:1.5}.vperf-summary b{font-size:1.3rem;line-height:1.35;font-weight:600;color:#426f67;display:block;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;letter-spacing:-.025em}.vperf-summary b.compact{font-size:.97rem;letter-spacing:-.03em}.vperf-summary b em{font-style:normal;font-size:.6rem;color:#8b9c94;margin-left:4px;letter-spacing:0;font-weight:400}.vperf-summary.waiting b,.vperf-summary.held b{color:#8b958d;font-size:.83rem;font-weight:400;letter-spacing:0}.vperf-mini{height:20px;display:block;width:100%;margin-top:3px}.vperf-detail{border:0;background:#fff;border-radius:13px;padding:14px 17px 11px;margin:9px 0}.vperf-head{display:flex;justify-content:space-between;gap:10px;align-items:center;margin-bottom:7px}.vperf-title{display:flex;gap:9px;align-items:center;min-width:0}.vperf-head h3{font-size:.91rem!important;margin:0!important;font-weight:600!important}.vperf-head small{color:#889b91;font-size:.62rem;overflow-wrap:anywhere}.vperf-count{font-size:.62rem;color:#8b9c95;white-space:nowrap}.vperf-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:18px;padding:3px 0 9px;margin-left:50px;max-width:690px}.vperf-metric small{font-size:.6rem;color:#8a9c92;display:block}.vperf-metric b{font-size:1.11rem;line-height:1.5;display:block;color:#426f6a;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;font-weight:550}.vperf-chart{display:block;width:100%;height:auto;max-height:250px;object-fit:contain}.vperf-foot{display:flex;gap:12px;justify-content:space-between;align-items:center;flex-wrap:wrap;font-size:.6rem;color:#91a096;line-height:1.5;margin-top:5px}.vperf-foot i{font-style:normal}.vperf-legend{display:flex;gap:13px;flex-wrap:wrap;font-size:.61rem;color:#8a9a91;margin-top:4px}.vperf-legend span:before{content:"";display:inline-block;width:6px;height:6px;background:#569a91;border-radius:50%;margin-right:5px}.vperf-legend .estimate:before{background:#9281af;transform:rotate(45deg);border-radius:0}.vperf-legend .line:before{width:14px;height:1px;border-radius:0;background:#9a8bb1;vertical-align:middle}.vperf-empty{background:#f8faf8;border:1px dashed #d0dcd4;border-radius:10px;padding:17px;text-align:center;min-height:78px;display:grid;place-content:center}.vperf-empty b{font-size:.79rem;color:#7c8f83;font-weight:400}.vperf-empty small{font-size:.62rem;color:#a0aca3;margin-top:4px}.vperf-snapshots{display:flex;flex-wrap:wrap;gap:5px;margin-top:9px}.vperf-snapshots span{font-size:.63rem;padding:5px 8px;border:1px solid #e3e7e4;background:#f7f9f8;border-radius:7px;color:#7b8a84;overflow-wrap:anywhere}.vperf-snapshots span.cache{background:#faf6ee;border-color:#e9dfcd;color:#977c53}.vperf-flow{display:flex;gap:7px;align-items:center;font-size:.59rem;color:#95a89c;min-width:170px}.vperf-flow i{position:relative;height:1px;background:#dce6df;flex:1;min-width:20px}.vperf-flow i:after{content:"";position:absolute;width:4px;height:4px;border-radius:50%;top:-1.5px;left:0;background:#83af99}
@keyframes vperf-flow{from{left:0;opacity:0}25%{opacity:1}to{left:100%;opacity:0}}@keyframes vperf-enter{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:no-preference){.vperf[data-animate=true] .vperf-flow i:after{animation:vperf-flow 1s ease-out 1 both}.vperf[data-animate=true] .vperf-summary{animation:vperf-enter .42s ease-out 1 both;animation-delay:var(--delay,0ms)}.vperf[data-animate=true] .vperf-detail{animation:vperf-enter .42s ease-out 1 both}}
.vperf-summary.source_only b,.vperf-summary.not_applicable b{color:#8b958d;font-size:.83rem;font-weight:400;letter-spacing:0}
.vperf[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.vperf *{animation:none!important;transition:none!important}}
@media(max-width:650px){.vperf-overview{grid-template-columns:repeat(3,minmax(0,1fr));row-gap:13px}.vperf-summary{padding:0 9px}.vperf-summary:nth-child(3){border-right:0}.vperf-summary b{font-size:1.07rem}.vperf-summary b.compact{font-size:.83rem}.vperf-metrics{margin-left:0;gap:8px}.vperf-metric b{font-size:.97rem}.vperf-detail{padding:12px}.vperf-head small{display:block;margin-top:3px}.vperf-count{font-size:.58rem}.vperf-flow{min-width:130px}}
</style>'''

SVG_STYLE = '''text{font-family:Arial,sans-serif;font-size:11px;fill:#7b8e87}.vp-axis{stroke:#d4e1db;stroke-width:1;fill:none}.vp-grid{stroke:#eef3f0;stroke-width:1}.vp-reference{stroke:#a391b6;stroke-width:1.2;stroke-dasharray:4 4}.vp-mean{stroke:#8c7ba8;stroke-width:2;fill:none}.vp-sd{fill:#f0edf5}.vp-point{fill:#4e968a;stroke:#fff;stroke-width:1.8}.vp-estimate{fill:#9380ad;stroke:#fff;stroke-width:1.8}.vp-stem{stroke:#aaccc1;stroke-width:2;fill:none}
@keyframes vp-appear{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:none}}@keyframes vp-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}
@media(prefers-reduced-motion:no-preference){svg[data-animate=true] .vp-point,svg[data-animate=true] .vp-estimate{animation:vp-appear .42s ease-out 1 both;animation-delay:var(--delay,0ms)}svg[data-animate=true] .vp-stem{stroke-dasharray:1;stroke-dashoffset:1;animation:vp-draw .65s ease-out 1 forwards}}
svg[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){svg *{animation:none!important;transition:none!important}}
'''


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def characteristic_label(key, lang="ko"):
    names = {"accuracy": ("정확성", "Accuracy"), "precision": ("정밀성", "Precision"),
             "robustness": ("완건성", "Robustness"), "lod": ("LOD", "LOD"), "loq": ("LOQ", "LOQ")}
    return names.get(key, (str(key), str(key)))[0 if lang == "ko" else 1]


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _fmt(value):
    return f"{value:.5g}" if _finite(value) else "—"


def _text(value, length=140):
    return str(value if value is not None else "")[:length]


def _icon(kind, size=36):
    try:
        from validation_design import icon_html
    except ImportError:
        content = '<span class="vperf-icon-placeholder"></span>'
    else:
        content = icon_html(kind, size=size)
    return '<span class="vperf-icon" aria-hidden="true">'+content+'</span>'


def _header(kind, subtitle, lang, *, group=None):
    count = group.get("metrics", {}).get("n") if group else None
    count_html = '<span class="vperf-count">'+escape(_fmt(count)+' '+_t(lang,"값","values"))+'</span>' if _finite(count) else ''
    return '<div class="vperf-head"><div class="vperf-title">'+_icon(kind, 41)+'<div><h3>'+escape(characteristic_label(kind,lang))+'</h3><small>'+escape(subtitle)+'</small></div></div>'+count_html+'</div>'


def _image(body, label, *, height=275, animate=True, mini=False):
    width = 140 if mini else 740
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label, quote=True)}" data-animate="{str(bool(animate)).lower()}"><title>{escape(label)}</title><style>{SVG_STYLE}</style>{body}</svg>'
    data = base64.b64encode(svg.encode()).decode()
    return f'<img class="{"vperf-mini" if mini else "vperf-chart"}" src="data:image/svg+xml;base64,{data}" width="{width}" height="{height}" alt="{escape(label, quote=True)}"/>'


def _points(group, kind):
    if group.get("role") == "formula_cache_unverified":
        return []
    return [point for point in group.get("points", []) if point.get("usable") and point.get("role") != "formula_cache_unverified" and _finite(point.get("value"))
            and (kind not in {"lod", "loq"} or point["value"] >= 0)]


def _domain(values, *, include=()):
    numbers = [value for value in [*values, *include] if _finite(value)]
    if not numbers:
        return None
    low, high = min(numbers), max(numbers)
    width = high - low
    if not math.isfinite(width):
        return None
    padding = max(width * .12, abs(high) * .015, abs(low) * .015, 1e-9)
    low, high = low - padding, high + padding
    if not all(math.isfinite(value) for value in (low, high, high - low)) or high <= low:
        return None
    return low, high


def _point_title(point, unit=""):
    cells = ", ".join(str(source.get("sheet", "")) + "!" + str(source.get("coordinate", "")) for source in point.get("sources", []))
    return escape(_text(point.get("label", point.get("id", ""))) + ": " + str(point.get("value")) + (" " + unit if unit else "") + (" · " + cells if cells else ""))


def _status(panel, lang):
    status = panel.get("status", "waiting")
    return _t(lang, {"calculated": "계산 데이터", "source_only": "원문 정보", "held": "확인 필요", "not_applicable": "해당 없음"}.get(status, "입력 대기"),
              {"calculated": "Calculated data", "source_only": "Source information", "held": "Review needed", "not_applicable": "Not applicable"}.get(status, "Awaiting input"))


def _spark(panel, lang, animate):
    groups = panel.get("groups", [])
    scopes = {(str(group.get("unit", "")), str(group.get("analyte", ""))) for group in groups if _points(group, panel.get("kind"))}
    entries = [(p["value"], group.get("role", group.get("value_kind", ""))) for group in groups for p in _points(group, panel.get("kind"))]
    values = [value for value, _ in entries]
    domain = _domain(values)
    if not values or len(scopes) != 1 or not domain:
        if panel.get('status') == 'not_applicable':
            label = _t(lang,"원문 적용 범위상 해당 없음","Not applicable in the source")
        elif panel.get('status') == 'held':
            label = _t(lang,"원문 확인 필요","Source review needed")
        elif values and len(scopes) != 1:
            label = _t(lang,"성분과 단위별 그룹 선택","Choose an analyte and unit group")
        else:
            label = _t(lang,"숫자 데이터 대기","Numeric data pending")
        return _image('<path d="M8 11H132" stroke="#d1dcd7" stroke-dasharray="3 4"/>', label, height=22, mini=True, animate=False)
    low, high = domain
    body = []
    for i, (value, role) in enumerate(entries[:80]):
        x, y = 8+(value-low)/(high-low)*124, 8+(i%3)*3
        if role in {"estimated", "estimate", "calculated_estimate", "estimated_limit"}:
            body.append(f'<path class="vp-estimate" d="M{x:.3f} {y-3}l3 3-3 3-3-3Z"/>')
        else:
            body.append(f'<circle class="vp-point" cx="{x:.3f}" cy="{y:.1f}" r="2.3" style="--delay:{min(i,10)*25}ms"/>')
    return _image(''.join(body), _t(lang, "수치 분포", "Value distribution"), height=22, mini=True, animate=animate)


def _headline(panel, lang):
    """Summarize comparable supplied metrics, retaining every value's role."""
    kind = panel.get("kind")
    groups = [group for group in panel.get("groups", []) if _points(group, kind)]
    scopes = {(str(group.get("unit", "")), str(group.get("analyte", ""))) for group in groups}
    if not groups:
        label = _t(lang,"원문 적용 범위","Source applicability") if panel.get('status') == 'not_applicable' else _t(lang,"원문 확인 필요","Source review needed") if panel.get('status') == 'held' else _t(lang,"정량 결과 대기","Quantitative results pending") if panel.get('status') == 'source_only' else _t(lang,"숫자 데이터 대기","Numeric data pending")
        return _status(panel, lang), '', label
    if len(scopes) != 1:
        return _t(lang,"그룹 선택","Choose group"), '', _t(lang,"성분과 단위별 구분","Separate analytes and units")
    unit = _text(groups[0].get("unit", ""), 35)
    candidates, label = [], ''
    if kind == 'accuracy':
        candidates = [group.get('metrics',{}).get('recovery_mean',group.get('metrics',{}).get('mean')) for group in groups]
        label = _t(lang,"그룹 평균 회수율" if len(groups)>1 else "평균 회수율","Group mean recovery" if len(groups)>1 else "Mean recovery")
    elif kind == 'precision':
        candidates = [group.get('metrics',{}).get('rsd') for group in groups]
        label, unit = _t(lang,"그룹 RSD" if len(groups)>1 else "RSD","Group RSD" if len(groups)>1 else "RSD"), '%'
    elif kind == 'robustness':
        values = [group.get('metrics',{}).get('max_abs_delta') for group in groups]
        candidates = [max(value for value in values if _finite(value))] if any(_finite(value) for value in values) else []
        label = _t(lang,"최대 절대변화","Maximum absolute change")
    elif kind in {'lod','loq'}:
        for roles, caption in [({'confirmed'}, _t(lang,"원문 확인값","Source-reported value")), ({'estimated','estimate','calculated_estimate','estimated_limit'},_t(lang,"계산 추정값","Calculated estimate")), ({'source_literal'},_t(lang,"원문 값","Source value"))]:
            candidates = [group.get('metrics',{}).get('value') for group in groups if group.get('role') in roles and _finite(group.get('metrics',{}).get('value'))]
            if candidates:
                label = caption
                break
    values = [value for value in candidates if _finite(value)]
    if not values:
        count = sum(len(_points(group,kind)) for group in groups)
        return str(count), _t(lang,"값","values"), _t(lang,"원문 연결 수치","Source-linked values")
    low, high = min(values), max(values)
    value = _fmt(low) if low == high else _fmt(low)+'–'+_fmt(high)
    if low != high:
        label += _t(lang," 범위"," range")
    return value, unit, label


def performance_overview_html(panels, lang="ko", *, animate=True):
    """A flat five-part graphic strip, retaining source roles and scopes."""
    body = []
    for index, key in enumerate(KEYS):
        panel = panels.get(key, {"kind": key, "status": "waiting"})
        value, unit, label = _headline(panel,lang)
        value_class = ' class="compact"' if len(value)>10 else ''
        body.append('<article class="vperf-summary '+escape(str(panel.get("status", "waiting")), quote=True)+'" data-kind="'+key+'" data-characteristic="'+key+'" data-status="'+escape(str(panel.get("status", "waiting")),quote=True)+'" style="--delay:'+str(index*55)+'ms"><div class="vperf-summary-top">'+_icon(key,32)+'<h4>'+characteristic_label(key, lang)+'</h4></div><b'+value_class+'>'+escape(value)+('<em>'+escape(unit)+'</em>' if unit else '')+'</b><small>'+escape(label)+'</small>'+_spark(panel, lang, animate)+'</article>')
    return STYLE + '<section class="vperf" data-animate="'+str(bool(animate)).lower()+'"><div class="vperf-overview">'+''.join(body)+'</div></section>'


def _metric_strip(group, kind, lang):
    metrics = group.get("metrics", {})
    unit = _text(group.get("unit", ""), 35)
    if kind == "accuracy":
        sd_unit = "%p" if unit.strip().casefold() in {"%", "percent", "pct"} else unit
        definitions = [("recovery_mean" if "recovery_mean" in metrics else "mean", _t(lang, "평균 회수율", "Mean recovery"), unit), ("sd", _t(lang, "표본 SD", "Sample SD"), sd_unit), ("rsd", "RSD", "%")]
    elif kind == "precision":
        sd_unit = "%p" if unit.strip().casefold() in {"%", "percent", "pct"} else unit
        definitions = [("mean", _t(lang, "평균", "Mean"), unit), ("sd", _t(lang, "표본 SD", "Sample SD"), sd_unit), ("rsd", "RSD", "%")]
    elif kind == "robustness":
        mean_label = _t(lang, "평균 절대변화", "Mean absolute change") if _robustness_basis(_points(group, kind)) == "absolute" else _t(lang, "평균 변화", "Mean change")
        definitions = []
        if _finite(metrics.get("mean")):
            definitions.append(("mean", mean_label, unit))
        definitions.append(("max_abs_delta", _t(lang, "최대 절대변화", "Maximum absolute change"), unit))
    else:
        if _finite(metrics.get("value")):
            definitions = [("value", characteristic_label(kind, lang), unit)]
        else:
            definitions = [("mean", _t(lang, "평균 확인농도", "Mean confirmation concentration"), unit), ("rsd", "RSD", "%"), ("recovery_mean", _t(lang, "평균 회수율", "Mean recovery"), "%")]
    return '<div class="vperf-metrics">'+''.join('<div class="vperf-metric"><small>'+escape(label)+'</small><b>'+escape(_fmt(metrics.get(key))+(' '+u if u and _finite(metrics.get(key)) else ''))+'</b></div>' for key, label, u in definitions)+'</div>'


def _snapshots(values, lang):
    body = []
    for item in values[:10]:
        role = item.get("role", "source_literal")
        source = item.get("source", {})
        cell = str(source.get("sheet", "")) + "!" + str(source.get("coordinate", ""))
        suffix = _t(lang, "미검증 저장값", "Unverified saved value") if role == "formula_cache_unverified" else _t(lang, "원문 값", "Source value")
        value = item.get("value")
        text = _t(lang, "값 대기", "Value pending") if value is None or value == "" else _fmt(value) if _finite(value) else _text(value, 80)
        body.append('<span class="'+('cache' if role == 'formula_cache_unverified' else 'literal')+'" title="'+escape(cell, quote=True)+'">'+escape(_text(item.get("label", ""), 90))+': '+escape(text)+' <small>'+suffix+'</small></span>')
    return '<div class="vperf-snapshots">'+''.join(body)+'</div>' if body else ''


def _empty(panel, lang, group=None, numeric_range=False, snapshots_visible=True):
    values = group.get("source_values", []) if group is not None else panel.get("source_values", [])
    if numeric_range:
        title, detail = _t(lang, "수치 범위 확인", "Check the numeric range"), _t(lang, "원문 단위와 값을 확인하세요.", "Check source units and values.")
    elif panel.get("status") == "not_applicable":
        title, detail = _t(lang, "원문에 해당 없음으로 기록", "Recorded as not applicable"), _t(lang, "적용 범위는 원문 근거에서 확인", "Check applicability in the source")
    elif any(item.get("role") == "formula_cache_unverified" for item in values):
        title = _t(lang, "숫자 원자료 대기", "Awaiting numeric source data")
        detail = _t(lang, "저장 수식값은 아래에 별도로 표시", "Saved formula values are shown separately below") if snapshots_visible else _t(lang,"저장 수식값은 근거에서 확인","Saved formula values are available in the evidence")
    elif values or panel.get("status") == "source_only":
        title, detail = _t(lang, "정량 데이터 대기", "Awaiting quantitative data"), _t(lang, "원문 기록 확인 · 그래프용 수치 필요", "Source record present · chart values needed")
    else:
        title, detail = _t(lang, "원자료 입력 대기", "Awaiting source data"), _t(lang, "공란과 보류값은 그래프에 채우지 않음", "Blank and held values remain unplotted")
    return '<div class="vperf-empty" data-state="waiting"><b>'+escape(title)+'</b><small>'+escape(detail)+'</small></div>'


def _observation_chart(group, kind, lang, animate):
    all_points = _points(group, kind)
    points = all_points[:MAX_PLOT_POINTS]
    unit = _text(group.get("unit", ""), 35)
    metrics = group.get("metrics", {})
    mean, sd = metrics.get("mean"), metrics.get("sd")
    sd_bounds = (mean-sd, mean+sd) if _finite(mean) and _finite(sd) and sd >= 0 and _finite(mean-sd) and _finite(mean+sd) else None
    reference = 100.0 if kind == "accuracy" and unit.strip().casefold() in {"%", "percent", "pct"} else None
    extra = [reference] if reference is not None else []
    if kind == "precision" and _finite(mean):
        extra.append(mean)
        if sd_bounds:
            extra += list(sd_bounds)
    domain = _domain([point["value"] for point in points], include=extra)
    if not domain:
        return None
    low, high = domain
    left, right, top, bottom = 75, 715, 19, 179
    sy = lambda v: bottom - (v-low)/(high-low)*(bottom-top)
    sx = lambda i: (left+right)/2 if len(points) == 1 else left + i/(len(points)-1)*(right-left)
    body = ['<path class="vp-axis" d="M75 19V179H715"/>']
    for i in range(5):
        value = low + (high-low)*i/4
        body += [f'<path class="vp-grid" d="M75 {sy(value):.3f}H715"/>', f'<text x="66" y="{sy(value)+4:.3f}" text-anchor="end">{escape(_fmt(value))}</text>']
    if kind == "precision" and _finite(mean):
        if sd_bounds:
            body.append(f'<rect class="vp-sd" x="75" y="{sy(sd_bounds[1]):.3f}" width="640" height="{max(0,sy(sd_bounds[0])-sy(sd_bounds[1])):.3f}"/>')
        body.append(f'<path class="vp-mean" d="M75 {sy(mean):.3f}H715"/>')
    if reference is not None:
        body.append(f'<path class="vp-reference" d="M75 {sy(reference):.3f}H715" data-reference="100"/>')
    for i, point in enumerate(points):
        body.append(f'<circle class="vp-point" cx="{sx(i):.3f}" cy="{sy(point["value"]):.3f}" r="4.5" style="--delay:{min(i,12)*35}ms"><title>{_point_title(point, unit)}</title></circle>')
    for i in sorted({0, len(points)//2, len(points)-1}):
        body.append(f'<text x="{sx(i):.3f}" y="198" text-anchor="middle">{i+1}</text>')
    y_label = _t(lang, "회수율", "Recovery") if kind == "accuracy" else _t(lang, "측정값", "Observed value")
    if unit:
        y_label += ' ('+unit+')'
    body += ['<text x="19" y="99" text-anchor="middle" transform="rotate(-90 19 99)">'+escape(y_label)+'</text>', '<text x="395" y="222" text-anchor="middle">'+_t(lang, "결과 순서", "Observation order")+'</text>']
    chart = _image(''.join(body), characteristic_label(kind, lang)+' '+_t(lang, "원문 수치 그래프", "source value chart"), height=230, animate=animate)
    legend = '<span>'+_t(lang, "원문에서 계산한 회수율", "Recovery calculated from source cells")+'</span>' if kind == "accuracy" else '<span>'+_t(lang, "반복 측정값", "Replicate observations")+'</span>'
    if reference is not None:
        legend += '<span class="line">'+_t(lang, "100% 회수율 참고선", "100% recovery reference")+'</span>'
    elif kind == "precision" and _finite(mean):
        legend += '<span class="line">'+_t(lang, "평균 / 표본 SD", "Mean / sample SD")+'</span>'
    return chart+'<div class="vperf-legend">'+legend+'</div>', len(all_points), len(points)


def _robustness_basis(points):
    if not points or not all(_finite(p.get("baseline")) and _finite(p.get("modified")) and _finite(p.get("delta")) for p in points):
        return None
    if all(p["value"] == abs(p["delta"]) for p in points):
        return "absolute"
    if all(p["value"] == p["delta"] for p in points):
        return "signed"
    return None


def _robustness_chart(group, lang, animate):
    points = _points(group, "robustness")[:MAX_PLOT_POINTS]
    # A zero reference is meaningful only for supplied baseline differences.
    basis = _robustness_basis(points)
    changes = basis is not None
    domain = _domain([p["value"] for p in points], include=[0] if changes else [])
    if not domain:
        return None
    low, high = domain
    sx = lambda v: 180+(v-low)/(high-low)*525
    height = max(175, 65 + min(len(points), 12)*27)
    body = []
    if changes:
        body.append(f'<path class="vp-reference" d="M{sx(0):.3f} 22V{height-42}" data-reference="0"/>')
    for i, p in enumerate(points[:12]):
        y = 35+i*27
        label = _text(p.get("label", str(i+1)), 23)
        body.append(f'<text x="166" y="{y+4}" text-anchor="end">{escape(label)}</text>')
        if changes:
            body.append(f'<path class="vp-stem" pathLength="1" d="M{sx(0):.3f} {y}H{sx(p["value"]):.3f}"/>')
        body.append(f'<circle class="vp-point" cx="{sx(p["value"]):.3f}" cy="{y}" r="4.5" style="--delay:{min(i,12)*35}ms"><title>{_point_title(p, _text(group.get("unit", "")))}</title></circle>')
        body.append(f'<text x="{sx(p["value"])+8:.3f}" y="{y+4}">{escape(_fmt(p["value"]))}</text>')
    body.append(f'<path class="vp-axis" d="M180 {height-42}H705"/>')
    for i in range(5):
        v = low+(high-low)*i/4
        body.append(f'<text x="{sx(v):.3f}" y="{height-24}" text-anchor="middle">{escape(_fmt(v))}</text>')
    unit = _text(group.get("unit", ""), 35)
    label = _t(lang, "기준 조건 대비 절대변화", "Absolute change from baseline") if basis == "absolute" else _t(lang, "기준 조건 대비 변화", "Change from baseline") if changes else _t(lang, "조건별 원문 수치", "Source values by condition")
    body.append(f'<text x="442" y="{height-5}" text-anchor="middle">{escape(label+(" ("+unit+")" if unit else ""))}</text>')
    chart = _image(''.join(body), characteristic_label('robustness', lang)+' '+label, height=height, animate=animate)
    return chart, len(_points(group, "robustness")), min(len(points), 12)


def _limit_chart(group, kind, lang, animate):
    all_points = _points(group, kind)
    points = all_points[:12]
    reporting = group.get("metrics", {}).get("reporting_level")
    reference_label = _text(group.get("metrics", {}).get("reference_label", "")) or _t(lang, "원문 보고수준", "Source reporting level")
    has_reporting = _finite(reporting) and reporting >= 0 and bool(str(group.get("unit", "")).strip())
    domain = _domain([p["value"] for p in points], include=[0, reporting] if has_reporting else [0])
    if not domain:
        return None
    _, high = domain
    if high <= 0:
        return None
    sx = lambda v: 170+v/high*520
    height = max(160, 75+len(points)*31)
    role = str(group.get("role", group.get("value_kind", "")))
    estimated = role in {"estimated", "estimate", "calculated_estimate", "estimated_limit"}
    body = [f'<path class="vp-axis" d="M170 21V{height-45}H690"/>']
    if has_reporting:
        source = group.get("reporting_source", {})
        title = reference_label + ': '+_fmt(reporting)+' '+str(group.get("unit", ""))+' · '+str(source.get("sheet", ""))+'!'+str(source.get("coordinate", ""))
        body.append(f'<path class="vp-reference vp-reporting" d="M{sx(reporting):.3f} 21V{height-45}" data-reporting-level="{reporting}"><title>{escape(title)}</title></path>')
    for i, point in enumerate(points):
        y = 40+i*31
        label = _text(point.get("label", characteristic_label(kind, lang)), 22)
        body.append(f'<text x="155" y="{y+4}" text-anchor="end">{escape(label)}</text>')
        body.append(f'<path class="vp-stem" pathLength="1" d="M170 {y}H{sx(point["value"]):.3f}"/>')
        title = _point_title(point, _text(group.get("unit", "")))
        if estimated:
            x = sx(point["value"])
            body.append(f'<path class="vp-estimate" d="M{x:.3f} {y-5}l5 5-5 5-5-5Z" style="--delay:{i*35}ms"><title>{title}</title></path>')
        else:
            body.append(f'<circle class="vp-point" cx="{sx(point["value"]):.3f}" cy="{y}" r="4.8" style="--delay:{i*35}ms"><title>{title}</title></circle>')
        body.append(f'<text x="{sx(point["value"])+9:.3f}" y="{y+4}">{escape(_fmt(point["value"]))}</text>')
    for i in range(5):
        value = high*i/4
        body.append(f'<text x="{sx(value):.3f}" y="{height-26}" text-anchor="middle">{escape(_fmt(value))}</text>')
    body.append(f'<text x="430" y="{height-6}" text-anchor="middle">{escape(_text(group.get("unit", ""), 35) or _t(lang,"단위 확인 필요","Unit needs confirmation"))}</text>')
    legend = _t(lang,"계산 추정값","Calculated estimate") if estimated else _t(lang,"원문 확인값","Source-reported value")
    reporting_legend = '<span class="line">'+escape(reference_label+' '+_fmt(reporting)+' '+str(group.get("unit", "")))+'</span>' if has_reporting else ''
    return _image(''.join(body), characteristic_label(kind,lang)+' '+legend, height=height, animate=animate)+'<div class="vperf-legend"><span class="'+('estimate' if estimated else '')+'">'+legend+'</span>'+reporting_legend+'</div>', len(all_points), len(points)


def performance_chart_html(panel, lang="ko", *, animate=True, group_id=None, show_snapshots=True):
    """Render one explicit group; unlike analytes, sections and units stay apart."""
    kind = panel.get("kind", "")
    groups = panel.get("groups", [])
    group = next((g for g in groups if g.get("id") == group_id), None) if group_id is not None else (groups[0] if len(groups) == 1 else None)
    title = characteristic_label(kind, lang)
    if group is None:
        if groups and group_id is None:
            content = '<div class="vperf-empty" data-state="group-selection"><b>'+_t(lang,"비교할 그룹 선택","Choose a source group")+'</b><small>'+_t(lang,"성분·단위·시험 조건별로 구분","Separated by analyte, unit and test conditions")+'</small></div>'
        elif group_id is not None and groups:
            content = '<div class="vperf-empty" data-state="unknown-group"><b>'+_t(lang,"선택한 그룹을 확인하세요","Check the selected group")+'</b></div>'
        else:
            content = _empty(panel, lang, snapshots_visible=show_snapshots)+(_snapshots(panel.get("source_values", []), lang) if show_snapshots else '')
        return STYLE+'<section class="vperf" data-kind="'+escape(str(kind), quote=True)+'" data-characteristic="'+escape(str(kind),quote=True)+'" data-status="'+escape(str(panel.get("status", "waiting")),quote=True)+'" data-animate="false"><div class="vperf-detail">'+_header(kind,_status(panel,lang),lang)+content+'</div></section>'
    points = _points(group, kind)
    chart = None
    if points:
        if kind in {"accuracy", "precision"}:
            chart = _observation_chart(group, kind, lang, animate)
        elif kind == "robustness":
            chart = _robustness_chart(group, lang, animate)
        elif kind in {"lod", "loq"}:
            chart = _limit_chart(group, kind, lang, animate)
    content = _metric_strip(group, kind, lang)
    if chart is None:
        content += _empty(panel, lang, group, numeric_range=bool(points), snapshots_visible=show_snapshots)
    else:
        graphic, total, shown = chart
        content += graphic
        content += '<div class="vperf-foot"><div class="vperf-flow"><span>'+_t(lang,"원문","Source")+'</span><i aria-hidden="true"></i><span>'+_t(lang,"그래프","Chart")+'</span></div><i>'+escape(f'{shown} / {total} '+_t(lang,"값 표시","values shown"))+'</i></div>'
    if show_snapshots:
        content += _snapshots(group.get("source_values", []), lang)
    label = _text(group.get("label", group.get("id", "")))
    unit = _text(group.get("unit", ""), 35)
    subtitle = label + (' · '+unit if unit else '')
    return STYLE+'<section class="vperf" data-kind="'+escape(str(kind),quote=True)+'" data-characteristic="'+escape(str(kind),quote=True)+'" data-status="'+escape(str(panel.get("status", "waiting")),quote=True)+'" data-group="'+escape(str(group.get("id", "")),quote=True)+'" data-animate="'+str(bool(animate and chart is not None)).lower()+'"><div class="vperf-detail">'+_header(kind,subtitle,lang,group=group)+content+'</div></section>'


__all__ = ["KEYS", "characteristic_label", "performance_overview_html", "performance_chart_html"]
