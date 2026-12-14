"""Show supplied, source-linked checks beside the underlying validation chart."""
from __future__ import annotations

import base64
from html import escape
import math


STYLE = '''<style>
.vcmp{color:#284d50;border-left:1px solid #e1eae7;padding:5px 0 5px 19px;margin:7px 0;min-width:0}.vcmp h4{font-size:.8rem!important;margin:0 0 11px!important;font-weight:600!important}.vcmp-row{margin:0 0 13px}.vcmp-title{display:flex;justify-content:space-between;gap:8px;font-size:.7rem;align-items:baseline}.vcmp-title strong{font-size:.73rem;font-weight:550;font-variant-numeric:tabular-nums}.vcmp-label{overflow-wrap:anywhere}.vcmp-status{font-size:.61rem;white-space:nowrap;color:#417e78}.vcmp-status.outside{color:#a85b3e}.vcmp-status.held{color:#8a7451}.vcmp img{display:block;width:100%;height:auto;max-height:70px}.vcmp-limit{font-size:.64rem;color:#637a72;line-height:1.5;overflow-wrap:anywhere}.vcmp-note{font-size:.64rem;color:#6f7e77;margin-top:9px;line-height:1.55}.vcmp-empty{border:1px dashed #d5dfd8;border-radius:11px;padding:15px 13px;font-size:.72rem;color:#73837b;line-height:1.6}.vcmp-key{display:flex;gap:10px;align-items:center;font-size:.6rem;color:#6a7f75;margin:5px 0 13px}.vcmp-key i{display:inline-block;width:15px;height:5px;border-radius:4px;background:#d7eee8;margin-right:4px}.vcmp-key b{display:inline-block;width:6px;height:6px;border-radius:100%;background:#417e78;margin-right:4px}
@media(max-width:650px){.vcmp{border-left:0;border-top:1px solid #e1eae7;padding:12px 0 0;margin:4px 0}}
</style>'''


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _fmt(value):
    return f"{value:.6g}" if _finite(value) else "—"


def _limit(check):
    op = check.get("operator")
    low, high = check.get("lower"), check.get("upper")
    if op == "between" and _finite(low) and _finite(high) and low <= high:
        return f"{_fmt(low)} – {_fmt(high)}", low, high
    if op in {"gte", ">=", "ge"} and _finite(low):
        return "≥ " + _fmt(low), low, None
    if op in {"lte", "<=", "le"} and _finite(high):
        return "≤ " + _fmt(high), None, high
    return "", None, None


def _gauge(value, low, high, label, *, status, animate, token, endpoint=None):
    values = [v for v in (value, low, high, endpoint) if _finite(v)]
    if not values or not _finite(value) or (low is None and high is None):
        return ""
    xmin, xmax = min(values), max(values)
    extent = xmax - xmin
    pad = max(extent * .18, abs(xmax) * .02, 1e-9)
    xmin, xmax = xmin - pad, xmax + pad
    if not all(_finite(v) for v in (xmin, xmax, xmax - xmin)) or xmax <= xmin:
        return ""
    sx = lambda v: 14 + (v - xmin) / (xmax - xmin) * 292
    a, b = sx(low) if low is not None else 14, sx(high) if high is not None else 306
    color = "#a85b3e" if status == "outside" else "#417e78"
    marker = sx(value)
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 56" width="320" height="56"'
           f' data-animate="{str(bool(animate)).lower()}" data-replay="{int(token)}" role="img" aria-label="{escape(label, quote=True)}"><title>{escape(label)}</title>'
           '<style>text{font:10px Arial,sans-serif;fill:#627a70}.vc-band{fill:#d7eee8}.vc-point{transform-box:fill-box;transform-origin:center}'
           '@keyframes vc-mark{from{opacity:0;transform:scale(.25)}to{opacity:1;transform:scale(1)}}'
           '@keyframes vc-band{from{opacity:.15}to{opacity:1}}'
           '@media(prefers-reduced-motion:no-preference){svg[data-animate=true] .vc-point{animation:vc-mark .5s ease-out .35s both}svg[data-animate=true] .vc-band{animation:vc-band .65s ease-out both}}'
           'svg[data-animate=false] *{animation:none!important}@media(prefers-reduced-motion:reduce){svg *{animation:none!important}}</style>'
           '<path d="M14 20H306" stroke="#e7ece9" stroke-width="8" stroke-linecap="round"/>'
           f'<rect class="vc-band" x="{a:.4f}" y="16" width="{max(0,b-a):.4f}" height="8" rx="3"/>' )
    for boundary in (low, high):
        if boundary is not None:
            x = sx(boundary)
            svg += f'<path d="M{x:.4f} 11V29" stroke="#93aaa0" stroke-width="1"/><text x="{x:.4f}" y="46" text-anchor="middle">{escape(_fmt(boundary))}</text>'
    svg += f'<circle class="vc-point" cx="{marker:.4f}" cy="20" r="5" fill="{color}" stroke="white" stroke-width="2"/></svg>'
    if _finite(endpoint) and endpoint != value:
        svg = svg.replace('</svg>', f'<path d="M{marker:.4f} 20H{sx(endpoint):.4f}" stroke="{color}" stroke-width="2"/><circle class="vc-point" cx="{sx(endpoint):.4f}" cy="20" r="5" fill="{color}" stroke="white" stroke-width="2"/></svg>')
    uri = base64.b64encode(svg.encode()).decode()
    return f'<img src="data:image/svg+xml;base64,{uri}" width="320" height="56" alt="{escape(label,quote=True)}"/>'


def comparison_html(scope, lang="ko", *, animate=True, replay_token=0):
    """Render model decisions only; never invent a limit or an acceptance state."""
    checks = scope.get("checks", [])
    rows = []
    for supplied in checks:
        check = dict(supplied)
        text, _, _ = _limit(check)
        sources = [s for s in check.get("sources", []) if isinstance(s, dict) and s.get("coordinate")]
        if check.get("status") not in {"within", "outside", "held"} or not text or not sources or not _finite(check.get("value")):
            check["status"] = "held"
        # A repeated row-level check with the same decision is summarized by its
        # count, rather than displaying a tall stack of near-identical gauges.
        signature = (check.get("metric"), check.get("operator"), check.get("lower"), check.get("upper"), check.get("unit"), check.get("status"))
        existing = next((row for row in rows if row["signature"] == signature), None)
        if existing:
            existing["count"] += 1
            if _finite(check.get("value")):
                existing["values"].append(check["value"])
        else:
            rows.append({"signature": signature, "check": check, "count": 1, "values": [check["value"]] if _finite(check.get("value")) else []})
    rows.sort(key=lambda row: {"outside":0, "held":1, "within":2}.get(row["check"].get("status"), 1))
    heading = _t(lang, "기준과 결과", "Criteria and results")
    body = '<h4>'+heading+'</h4>'
    if not rows:
        status = scope.get("status", "waiting")
        message = _t(lang, "원문 적용 범위상 해당 없음", "Not applicable in the source") if status == "not_applicable" else _t(lang, "수치·기준 확인 필요", "Numeric data and criteria need review") if status == "held" else _t(lang, "명시된 기준 연결 필요", "Explicit criteria needed")
        body += '<div class="vcmp-empty">'+message+'</div>'
    else:
        body += '<div class="vcmp-key"><span><i></i>'+_t(lang,"원문 기준","Source limit")+'</span><span><b></b>'+_t(lang,"재계산값","Recalculated value")+'</span></div>'
        for row in rows[:8]:
            c, values = row["check"], row["values"]
            text, low, high = _limit(c)
            sources = [s for s in c.get("sources", []) if isinstance(s, dict) and s.get("coordinate")]
            status = c.get("status", "held")
            if status not in {"within", "outside", "held"} or not text or not sources or not values:
                status = "held"
            label = str(c.get("label") or c.get("metric") or "")
            value_text = _fmt(min(values)) if values else "—"
            if values and min(values) != max(values):
                value_text += "–" + _fmt(max(values))
            unit = str(c.get("unit") or "")
            status_label = _t(lang, {"within":"범위 내", "outside":"기준 밖", "held":"확인 필요"}[status], {"within":"Within limits", "outside":"Outside limits", "held":"Review needed"}[status])
            source_text = ", ".join(dict.fromkeys(str(s.get("sheet", ""))+"!"+str(s.get("coordinate", "")) for s in sources))
            body += '<div class="vcmp-row" data-check-status="'+status+'" title="'+escape(source_text,quote=True)+'"><div class="vcmp-title"><span class="vcmp-label">'+escape(label)+'</span><span class="vcmp-status '+status+'">'+status_label+'</span></div><div class="vcmp-title"><strong>'+escape(value_text+(" "+unit if unit else ""))+'</strong></div>'
            if values and status != "held":
                # A range is shown as two endpoint markers on one source band.
                body += _gauge(min(values), low, high, label+": "+value_text+" "+unit+" / "+text+" "+unit,status=status,animate=animate,token=replay_token,endpoint=max(values))
            limit_text = text if text and sources else _t(lang,"기준 확인 필요","Criteria review needed")
            body += '<div class="vcmp-limit">'+escape(limit_text+(" "+unit if text and unit else ""))+(" / "+str(row["count"])+_t(lang,"값"," values") if row["count"]>1 else "")+'</div></div>'
        if len(rows) > 8:
            body += '<div class="vcmp-note">'+_t(lang,"추가 비교는 근거 데이터에서 확인","Additional comparisons are in the evidence data")+'</div>'
    if rows:
        body += '<div class="vcmp-note">'+_t(lang,"원문 기준에 대한 수치 비교입니다.","Numerical comparison against supplied criteria.")+'</div>'
    return STYLE+'<aside class="vcmp" aria-label="'+heading+'" data-animate="'+str(bool(animate)).lower()+'">'+body+'</aside>'


__all__ = ["comparison_html"]
