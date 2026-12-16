"""Shared, offline-safe rendering of the source-linked CTD quality summary."""
from __future__ import annotations

from base64 import b64encode
from html import escape
from math import ceil, floor, log10
import re

INK, GREEN, BLUE, RED = "#163c46", "#007c70", "#3568b1", "#b63a20"
PALETTE = (GREEN, BLUE, "#93569f", "#b67613", "#4d7053", "#64499d")
LABELS = {
    "overview": ("품질 요약", "Quality summary"), "batches": ("배치 통계", "Batch statistics"),
    "trends": ("안정성 추세", "Stability trends"), "specs": ("조성·규격", "Composition & specifications"),
    "scope": ("심사 근거", "Evidence scope"),
}

CSS = """
.qos{color:#163c46;font:15px/1.48 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif;font-variant-numeric:tabular-nums;letter-spacing:-.014em;word-break:keep-all;overflow-wrap:anywhere;container-type:inline-size}
.qos *{box-sizing:border-box}.qos .q-row{display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}
.qos .q-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.qos .q-column{display:grid;gap:12px}
.qos .q-card{background:#fff;padding:17px 19px;border:1px solid #d3e3e0;border-radius:15px;min-width:0;overflow:hidden}
.qos .q-k{font-weight:700;color:#117469;font-size:12px;letter-spacing:.06em}
.qos .q-h{font-size:19px;font-weight:730;line-height:1.32;letter-spacing:-.028em;margin:4px 0}
.qos .q-muted{font-size:13px;color:#536f77;margin:6px 0;line-height:1.5}
.qos .q-notice{background:#eaf5f3;padding:12px 16px;border-radius:11px;color:#175f57;margin:0 0 12px;font-size:15px}
.qos .q-warn{color:#98351c;background:#fff1e8}.qos .q-num{font-size:22px;color:#116b62;font-weight:700;line-height:1.36;letter-spacing:-.03em}
.qos .q-stats{display:flex;flex-wrap:wrap;gap:10px 22px;margin:12px 0}.qos .q-stats>div{flex:1;min-width:max-content}
.qos .q-stats small{display:block;color:#57717b;font-size:12px}
.qos img.q-img{display:block;width:100%;height:auto;max-height:243px;object-fit:contain;margin:8px 0}
.qos .q-tag{background:#eaf5f1;color:#126457;font-size:12px;padding:3px 8px;border-radius:5px;font-weight:630}
.qos .q-bad{color:#a6351e!important;background:#fff0e6!important}.qos .q-key{font-size:13px;font-weight:650;display:inline-flex;align-items:center;gap:7px;margin:4px 14px 4px 0}
.qos .q-key i{display:inline-block;height:10px;width:10px;border-radius:50%;flex-shrink:0}
.qos .q-scroll{overflow-x:auto;margin:10px 0 6px}.qos table.q-table{border:0!important;border-collapse:collapse;font-size:14px;width:100%;margin:0;color:#163c46}
.qos .q-table th,.qos .q-table td{padding:8px;border:0;border-bottom:1px solid #e2ebeb;text-align:right;white-space:nowrap;vertical-align:middle}
.qos .q-table tr:last-child td{border-bottom:none}.qos .q-table th{background:#eff5f5;color:#405e67;font-size:12px;font-weight:650}
.qos .q-table td:first-child,.qos .q-table th:first-child,.qos .q-text td,.qos .q-text th{text-align:left;white-space:normal}
.qos .q-table td:first-child{font-weight:650}.qos .q-text td:first-child{width:22%}.qos .q-c{background:#f4f8f8;border-radius:10px;padding:12px 14px;font-size:14px;line-height:1.65;margin:10px 0 0}
.qos .q-stack{display:flex;overflow:hidden;height:20px;border-radius:5px;gap:1px;margin:16px 0}
.qos .q-table:not(.q-text) .q-key{white-space:nowrap;margin:0}.qos table.q-table:not(.q-text) :is(td,th){padding-left:5px;padding-right:5px}
.qos .q-card+.q-note{margin-top:0}.qos .q-note{font-size:13px;color:#48656d;line-height:1.5;margin:12px 2px 6px}
.qos .q-item{border-top:1px solid #dce9e5;padding:12px 0 4px;margin-top:12px}.qos .q-item strong{font-weight:650}
@container(max-width:830px){.qos .q-grid{grid-template-columns:minmax(0,1fr)}.qos .q-card{padding:15px}}
@container(max-width:520px){.qos .q-h{font-size:17px}.qos .q-stats{gap:7px 12px}.qos .q-num{font-size:19px}.qos .q-table td,.qos .q-table th{padding:6px;font-size:12px}}
"""


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _e(v):
    return escape(str(v if v is not None else ""))


def _short(v, length=24):
    s = " ".join(str(v).split())
    return _e(s if len(s) <= length else s[:length-1]+"…")


def _num(val, places=4, sign=False):
    if val is None:
        return "—"
    if val and (abs(val) < 10**-places or abs(val) >= 1e7):
        return f"{val:+.3g}" if sign else f"{val:.3g}"
    text = f"{val:.{places}f}".rstrip("0").rstrip(".") if places else str(round(val))
    return ("+" if sign and val > 0 else "") + text


def _unit(g, diff=False):
    u = g.get("unit") or ""
    return ("%p" if diff else "%") if u == "%" else " " + _e(u)


def _loc(source, lang):
    ref = source.get("ref", {})
    parts = []
    for k, ko, en in (("page", "쪽", "p."), ("sheet", "시트", "sheet"), ("table", "표", "table"), ("row", "행", "row")):
        if ref.get(k) is not None:
            parts.append(_t(lang, ko, en) + " " + _e(ref[k]))
    return " · ".join(parts) or _e(source.get("location", ""))


def _label(g, lang):
    test = str(g.get("test") or "")
    cond = g.get("condition") or ""
    if cond and test.startswith(cond + " · "):
        test = test[len(cond)+3:]
    if lang == "ko":
        test = {"assay":"함량", "identification":"확인시험", "water":"수분", "dissolution":"용출",
                "lead":"납 (Pb)"}.get(test.casefold(), test)
        test = re.sub(r"^nitrosamine\b", "니트로사민", test, flags=re.I)
        test = re.sub(r"^impurity\b", "유연물질", test, flags=re.I)
    analyte = g.get("analyte")
    if analyte and analyte not in test:
        test += " / " + str(analyte)
    return _e(test)


def _entity(g, lang):
    return {"product": _t(lang, "완제", "Product"), "substance": _t(lang, "원료", "Substance")}.get(g["entity"], _t(lang, "대상 미확인", "Scope unresolved"))


def _tag(label, warn=False):
    return '<span class="q-tag'+(' q-bad' if warn else '')+'">'+label+'</span>'


def _head(g, lang, badge=""):
    context = [_entity(g, lang), _e(g["section_code"])]
    if g.get("basis") not in ("", None, "unspecified"):
        basis = g["basis"]
        context.append(_e({"label": "표시량 기준", "dry": "건조 기준", "anhydrous": "무수물 기준", "as_is": "현물 기준"}.get(basis, basis) if lang == "ko" else basis))
    context.extend(_e(g[k]) for k in ("strength", "formulation", "packaging", "method") if g.get(k))
    return ('<div class="q-k">'+"　/　".join(context)+'</div><div class="q-row"><div class="q-h">'+
            _label(g, lang)+'</div>'+badge+'</div>')


def _table(header, rows, prose=False):
    return ('<div class="q-scroll"><table class="q-table'+(' q-text' if prose else '')+'"><thead><tr>'+
            ''.join('<th scope="col">'+h+'</th>' for h in header)+'</tr></thead><tbody>'+
            ''.join('<tr>'+''.join('<td>'+str(v)+'</td>' for v in row)+'</tr>' for row in rows)+'</tbody></table></div>')


def _stats(pairs):
    return '<div class="q-stats">'+''.join('<div><small>'+key+'</small><div class="q-num">'+val+'</div></div>' for key, val in pairs)+'</div>'


def _img(body, height, alt):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 570 {height}" width="570" height="{height}">'
           '<g font-family="Arial, Apple SD Gothic Neo, sans-serif" font-size="14" fill="#33565f">'+body+'</g></svg>')
    return '<img class="q-img" alt="'+alt+'" src="data:image/svg+xml;base64,'+b64encode(svg.encode()).decode()+'">'


def _text(x, y, v, anchor="middle", color=INK, bold=False):
    return f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" fill="{color}" font-weight="{650 if bold else 400}">{v}</text>'


def _batch_chart(g, lang):
    pts = g["points"]
    values = [r["value"] for r in pts] + [v for v in (g["lower"], g["upper"]) if v is not None]
    lo, hi = min(values), max(values)
    pad = (hi-lo)*.09 or abs(hi)*.06 or 1
    left, right = 149, 468
    scale = lambda v: left+(v-lo+pad)/(hi-lo+2*pad)*(right-left)
    a = left if g["lower"] is None else scale(g["lower"])
    b = right if g["upper"] is None else scale(g["upper"])
    bottom = 29+len(pts)*34
    body = f'<rect x="{a}" y="25" width="{max(1,b-a)}" height="{bottom-25}" fill="#e1f4ee" rx="5"/>'
    for v, side in ((g["lower"], "end"), (g["upper"], "start")):
        if v is not None:
            x = scale(v)
            body += f'<path d="M{x} 23 V{bottom}" stroke="#539489" stroke-dasharray="4 3"/>'
            body += _text(x, 16, _num(v)+_unit(g), side if b-a < 100 else "middle", GREEN, True)
    for j, p in enumerate(pts):
        y, x = 44+j*34, scale(p["value"])
        bad = p["status"] == "outside"
        color = RED if bad else GREEN
        body += _text(5, y+5, _short(p["batch"], 15), "start", color, bad)
        body += f'<path d="M{left} {y} H{right}" stroke="#c5d9d7"/>'
        body += (f'<path d="M{x} {y-9}l9 9 -9 9 -9 -9z" fill="{RED}"/>' if bad else
                 f'<circle cx="{x}" cy="{y}" r="7" fill="{color}" stroke="white" stroke-width="2"/>')
        body += _text(565, y+5, _num(p["value"])+_unit(g), "end", color, True)
    return _img(body, bottom+4, _label(g, lang)+' '+_t(lang,"배치별 결과와 기준 범위","batch measurements and specification band"))


def _batch_card(g, lang, compact=False):
    t = lambda a,b: _t(lang,a,b)
    outside = g["outside"]
    badge = _tag(t(f'기준 밖 {outside}건', f'{outside} outside') if outside else t("비교값 모두 이내", "All compared values within"), outside)
    unit = _unit(g)
    stats = g["stats"]
    detail = '<div class="q-muted">'+t("원문 기준", "Source criterion")+'　'+_e(g["criterion"])+(' '+unit if g["unit"] not in g["criterion"] else '')+'</div>'
    if stats and stats["n"] >= 2:
        places = 2 if abs(stats["mean"]) >= 10 else 4
        detail += _stats([(t("배치 평균","Mean"),_num(stats["mean"], places)+unit),
                          (t("표본 SD","Sample SD"),_num(stats["sample_sd"], places)+_unit(g,True)),
                          (t("배치 간 RSD","Batch RSD"),_num(stats["rsd_pct"], 2)+("%" if stats["rsd_pct"] is not None else ""))])
    elif g["duplicated"]:
        detail += '<div class="q-c">'+t("배치번호가 중복되어 통계 산출을 보류했습니다.", "Repeated batch identifiers. Aggregate statistics withheld.")+'</div>'
    if len(g["points"]) <= 6 and len(unit) < 12:
        detail += _batch_chart(g, lang)
    if stats:
        detail += '<div class="q-muted">'+t("배치","Batches")+' n = '+str(stats["n"])+'　/　'+t("관측 범위","Observed range")+' '+_num(stats["minimum"])+'–'+_num(stats["maximum"])+unit+'</div>'
        if compact and outside and stats["n"] > 1:
            detail += '<div class="q-c">'+t("배치의 평균과 개별 규격 이탈은 따로 검토합니다. 해당 배치의 원시험기록과 일탈 조사 결과를 확인하세요.",
                "Review individual deviations alongside the mean. Check the affected batch record and investigation.")+'</div>'
    if not compact or len(g["points"]) > 6 or len(unit) >= 12:
        rows = []
        for p in g["points"]:
            bad = p["status"] == "outside"
            delta = p["outside_delta"]
            rows.append([_e(p["batch"]), _e(p["raw"]) if p["raw"] not in (None,"") else _num(p["value"]),
                         _tag(t("기준 밖","Outside") if bad else t("이내","Within"), bad),
                         _num(delta, 5, True)+_unit(g,True) if delta is not None else "—", _loc(p["source"],lang)])
        detail += _table(t(["배치","원문값","기준 대조","경계 대비 이탈","원문 위치"], ["Batch","Source","Check","Deviation","Location"]),rows)
    return '<article class="q-card">'+_head(g,lang,badge)+detail+'</article>'


def _trend_chart(g, lang):
    batches = g["batches"]
    points = [p for row in batches for p in row["points"]]
    xs = sorted({p["month"] for p in points})
    ys = [p["value"] for p in points]
    # Use actual elapsed months, not equally spaced categories.
    low, high = min(ys), max(ys)
    width = high-low or abs(low)*.1 or 1
    rough = width / 4
    mag = 10**floor(log10(rough)) if rough > 0 else 1
    step = next((f*mag for f in (1, 2, 2.5, 5, 10) if f*mag >= rough), rough)
    low, high = floor(low / step)*step, ceil(high / step)*step
    if high <= low:
        low, high = low-step, high+step
    xx = lambda v: 95+440*(v-xs[0])/(xs[-1]-xs[0]) if len(xs)>1 else 315
    yy = lambda v: 173-153*(v-low)/(high-low)
    body = ""
    for j in range(min(8, round((high-low)/step)+1)):
        v = low+step*j
        y = yy(v)
        body += f'<path d="M95 {y} H535" stroke="#d9e5e6"/>'+_text(84,y+5,_num(v,5),"end")
    last = -100
    for x in xs:
        if x == xs[-1] or (xx(x)-last >= 55 and xx(xs[-1])-xx(x) >= 55):
            last = xx(x)
            body += _text(last,199,_num(x))
    for i, batch in enumerate(batches):
        color = PALETTE[i%len(PALETTE)]
        coords = [(xx(p["month"]),yy(p["value"])) for p in batch["points"]]
        if not batch["duplicated"] and not batch["held"] and batch["batch"]:
            dots = " ".join(f'{x:.2f},{y:.2f}' for x,y in coords)
            dash = 'stroke-dasharray="7 4"' if i%2 else ''
            body += f'<polyline points="{dots}" stroke="{color}" {dash} stroke-width="3" fill="none"/>'
        for x,y in coords:
            body += f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" stroke="#fff" stroke-width="1.7" fill="{color}"/>'
    return _img(body,210,_label(g,lang)+_t(lang," 월별 배치 실측값"," observed values by month and batch"))


def _trend_card(g, lang, compact=False):
    t = lambda a,b: _t(lang,a,b)
    batches = g["batches"]
    caption = _e(g.get("condition") or t("보관조건 미식별","Storage condition not identified"))
    body = _head(g, lang, _tag(t("경과 개월","Months")+'　/　'+_e(g["unit"])))
    body += '<div class="q-muted">'+caption+'</div>'
    rows = []
    for i,b in enumerate(batches):
        pts = b["points"]
        start, end = pts[0], pts[-1]
        name = _e(b["batch"]) or t("배치 미상","Unknown batch")
        legend = f'<span class="q-key"><i style="background:{PALETTE[i%len(PALETTE)]}"></i>{name}</span>'
        fit = b["fit"] or {}
        pair = _num(start["value"])+' → '+_num(end["value"]) if len(pts)>1 else _num(start["value"])
        row = [legend, str(len(pts)), _num(start["month"])+'–'+_num(end["month"]), pair if not b["duplicated"] else "—",
               _num(b["delta"], 4, True)+(_unit(g,True) if b["delta"] is not None else "")]
        if not compact:
            row.extend([_num(fit.get("slope_per_month"),5,True), _num(fit.get("r2"),4)])
        rows.append(row)
    if len(batches) <= 6 and sum(len(b["points"]) for b in batches) <= 350:
        body += _trend_chart(g,lang)
    heads = t(["배치","n","개월","처음 → 마지막","변화"], ["Batch","n","Months","First → last","Change"])
    if not compact:
        heads += [t("기울기","Slope")+f' ({_unit(g, True)}/'+t("월","mo")+")","R²"]
    body += _table(heads,rows)
    if not compact:
        for b in batches:
            pts = b["points"]
            body += '<div class="q-muted">'+_e(b["batch"])+'　/　'+_loc(pts[0]["source"],lang)+'　/　'+t("시점별 실측","Observations")+'　'+' · '.join(_num(p["month"])+t("개월 "," mo ")+_num(p["value"])+_unit(g) for p in pts)+'</div>'
    if any(b["held"] for b in batches):
        body += '<div class="q-c">'+t("일부 시점의 수치를 확인할 수 없어 해당 배치는 실측점만 표시하고 회귀를 보류했습니다.","Missing or unverified points. Only observed values are shown for those batches, without regression.")+'</div>'
    if any(b["duplicated"] for b in batches):
        body += '<div class="q-c">'+t("동일 시점 중복값이 있는 배치의 변화량과 회귀는 보류했습니다.","Delta and regression withheld for batches with duplicate times.")+'</div>'
    return '<article class="q-card">'+body+'</article>'


def _lead(doc, lang):
    for group in doc["batches"]:
        for p in group["points"]:
            if p["status"] != "outside":
                continue
            delta = p["outside_delta"]
            text = _e(p["batch"])+"　"+_label(group, lang)+" "+_num(p["value"])+_unit(group)
            if delta is not None:
                below = delta < 0
                bound = _num(group["lower" if below else "upper"])+_unit(group)
                gap = _num(abs(delta))+_unit(group, True)
                text += "　/　"+_t(lang, ("하한 " if below else "상한 ")+bound+"보다 "+gap+(" 낮음" if below else " 높음"),
                                    gap+(" below lower limit " if below else " above upper limit ")+bound)
            else:
                text += "　/　"+_t(lang, "기준 밖", "Outside criterion")
            return '<div class="q-notice q-warn"><b>'+text+'</b>　 '+_e(group["section_code"])+'　'+_loc(p["source"], lang)+'</div>'
    return ""


def _overview(doc, lang):
    t = lambda a,b: _t(lang,a,b)
    groups, trends = doc["batches"], doc["trends"]
    cards = []
    if groups:
        cards.append(_batch_card(groups[0],lang,True))
    if trends:
        # Prefer a long-term impurity series for display only, never as a risk rank.
        g = min(trends,key=lambda a:(a.get("study_type") != "long_term",
                not re.search("impurit|degrad|유연물질|분해물",a.get("test") or "",re.I)))
        cards.append(_trend_card(g,lang,True))
    elif len(groups)>1:
        cards.append(_batch_card(groups[1],lang,True))
    if not cards:
        return _specs(doc,lang) if doc["specs"] or doc["composition"] else _scope(doc, lang)
    cls = "q-grid" if len(cards)>1 else "q-column"
    info = []
    if groups:
        pts = [p for group in groups for p in group["points"]]
        n = len(pts)
        outside = sum(g["outside"] for g in groups)
        info.append(t(f"배치 시험값 {n}건 중 {outside}건이 기준 밖입니다. 배치별 결과를 평균과 함께 확인하세요.",
                      f"{outside} of {n} comparable batch results outside limits. Inspect each value alongside the mean."))
    if trends:
        info.append(t("안정성 그래프는 관측 구간만 표시합니다. 사용기간은 별도 근거가 필요합니다.",
                      "Trends cover observed time only. Shelf life requires a separate assessment."))
    return _lead(doc,lang)+f'<div class="{cls}">'+"".join(cards)+'</div><div class="q-note">'+" ".join(info)+'</div>'


def _batches(doc,lang):
    t = lambda a,b: _t(lang,a,b)
    items = ''.join(_batch_card(g,lang) for g in doc["batches"])
    return (_lead(doc,lang)+'<div class="q-grid">'+items+'</div><div class="q-note">'+
            t("같은 표에서 대상, 시험, 기준, 단위와 환산 기준이 같은 배치끼리 계산했습니다. 초록 영역은 원문 기준 범위, 마름모는 기준 밖 결과입니다. SD는 표본 표준편차이며 RSD는 SD를 평균으로 나눈 백분율입니다. 평균이 작으면 RSD가 커질 수 있어 절대 범위도 함께 봅니다. 배치 간 변동은 시험법의 반복정밀성과 별개입니다.",
              "Statistics use like-for-like batches in one source table. Green shows stated limits and diamonds mark outside values. SD is sample SD. RSD is SD divided by the mean as a percentage. Check absolute ranges for small means. Between-batch variation is separate from method repeatability.")+'</div>')


def _trends(doc,lang):
    excerpts = ''.join('<div class="q-c"><b>'+_t(lang,"안정성 요약 원문","Source stability summary")+'　'+
                       _e(r["section_code"])+'　'+_e(r["location"])+'</b><br>'+_e(r["text"])+'</div>'
                       for r in doc["stability_excerpts"])
    return ('<div class="q-grid">'+''.join(_trend_card(g,lang) for g in doc["trends"])+'</div>'+excerpts+'<div class="q-note">'+
            _t(lang,"n은 수치로 확인한 시점 수입니다. 기울기는 배치별로 서로 다른 시점 3개 이상에서 구한 단순 선형회귀 결과입니다. R²는 직선이 설명하는 변동의 비율입니다. 출하 규격을 안정성 한도로 자동 적용하지 않습니다. 관찰 범위 밖 예측이나 사용기간 산정에는 별도 평가가 필요합니다.",
               "n counts numeric observations. Slopes use ordinary least squares for at least three distinct times per batch. R² describes fit. Release limits are not applied as stability limits. Extrapolation and shelf life require separate assessment.")+'</div>')


def _specs(doc,lang):
    t = lambda a,b: _t(lang,a,b)
    cards = []
    for group in doc["composition"]:
        parts, total = group["components"], group["listed_mass"]
        unit = _e(group["unit"])
        items = [(_e(p["name"]), _e(p["role"]) or "—", _num(p["mass"]), _num(100*p["mass"]/total,2)+"%") for p in parts]
        bars = ''.join(f'<span style="flex:{p["mass"]/total:.8f};background:{PALETTE[i%6]}"></span>' for i,p in enumerate(parts))
        body = '<div class="q-k">3.2.P.1</div><div class="q-h">'+t("기재 성분 합계","Listed composition")+'　'+_num(total)+' '+unit+'</div>'
        body += '<div class="q-stack">'+bars+'</div>'
        rows = [[f'<span class="q-key"><i style="background:{PALETTE[i%6]}"></i>{p[0]}</span>',*p[1:]] for i,p in enumerate(items)]
        body += _table([t("성분","Component"),t("역할","Function"),unit,t("구성비","Share")],rows)
        body += '<div class="q-muted">'+t("구성비는 같은 표에 기재된 질량 합계 기준입니다.","Shares use listed masses in the same table.")+'</div>'
        cards.append('<article class="q-card">'+body+'</article>')
    for entity, code in (("product","3.2.P.5.1"),("substance","3.2.S.4.1")):
        specs = [r for r in doc["specs"] if r["entity"] == entity]
        if not specs:
            continue
        title = _entity(specs[0],lang)+t(" 규격 및 시험방법"," specifications and methods")
        body = '<div class="q-k">'+code+'</div><div class="q-h">'+title+'</div>'
        body += _table(t(["시험","원문 기준","시험방법"],["Test","Stated criterion","Method"]),
                       [[_label(r,lang),_e(r["criterion"]),_e(r["method"]) or "—"] for r in specs],True)
        cards.append('<article class="q-card">'+body+'</article>')
    return '<div class="q-grid">'+''.join(cards)+'</div>'


def _scope(doc,lang):
    t = lambda a,b: _t(lang,a,b)
    codes = doc["body_sections"]
    def found(prefix):
        return any(c==prefix or c.startswith(prefix+".") for c in codes)
    categories = [
        ("3.2.S.4", t("원료 관리","Substance controls")), ("3.2.P.1",t("제제 조성","Composition")),
        ("3.2.P.3",t("제조 및 공정관리","Manufacture and controls")), ("3.2.P.5.1",t("완제 규격","Specifications")),
        ("3.2.P.5.2",t("시험방법","Methods")), ("3.2.P.5.3",t("시험법 밸리데이션","Validation")),
        ("3.2.P.5.4",t("배치 분석","Batch analyses")), ("3.2.P.5.6",t("규격 설정 근거","Justification")),
        ("3.2.P.7",t("용기 및 포장","Container closure")), ("3.2.P.8",t("완제 안정성","Stability")),
        ("4.2",t("비임상 시험보고서","Nonclinical reports")), ("5.3",t("임상 시험보고서","Clinical reports"))]
    rows = [[c,h,_tag(t("본문 식별","Body located")) if found(c) else t("미식별","Not identified")] for c,h in categories]
    body = '<article class="q-card"><div class="q-h">'+t("선택 문서에서 확인한 본문","Located in the selected document")+'</div>'
    body += _table(t(["CTD 절","근거","본문"],["Section","Evidence","Body"]),rows)
    body += '<div class="q-muted">'+t("미식별은 이 파일에서 찾지 못했다는 뜻입니다. 제출자료 전체의 완전성은 별도로 검토합니다.","Unidentified sections may exist outside this file. Completeness requires a separate review.")+'</div></article>'
    checks = []
    for entity in ("product","substance"):
        specs = [r for r in doc["specs"] if r["entity"]==entity]
        if not specs:
            continue
        tests = {g["test"].strip().casefold() for g in doc["batches"] if g["entity"]==entity}
        absent = [_label(r,lang) for r in specs if r["test"].strip().casefold() not in tests]
        if absent:
            checks.append((_entity(specs[0],lang)+t(" 규격과 배치 시험값"," specification vs. batch values"),
                           ", ".join(absent)+t(" 항목은 같은 명칭의 수치 대조 결과가 없습니다. 정성시험 여부와 배치 시험성적서를 확인하세요.",
                                              " — No comparable batch result under the same name in this file. Verify aliases and original batch analyses.")))
    if any(g["outside"] for g in doc["batches"]):
        checks.append((t("규격 이탈 조사","Investigation of outside values"),t("해당 배치의 시험기록과 시험법 판본, 원인 조사 및 조치 완료 근거를 대조하세요.",
                   "Verify the affected batch records, method version, investigation and corrective actions.")))
    if doc["trends"]:
        checks.append((t("사용기간 근거","Shelf-life evidence"),t("포장, 배치, 시험조건과 안정성 기준을 대조하고 원문에서 제안한 기간과 실제 관찰기간을 구분하세요.",
                       "Verify packaging, batches, conditions and stability limits. Separate proposed periods from actual observation windows.")))
    if not found("4.2") or not found("5.3"):
        checks.append((t("안전성·유효성 근거","Safety and efficacy"), t("비임상 또는 임상 시험보고서 본문이 이 파일에서 식별되지 않았습니다. 임상시험계획만으로 실제 안전성이나 유효성을 평가할 수 없습니다.",
              "Nonclinical or clinical study report sections were not identified in this file. Protocols alone cannot establish observed safety or efficacy.")))
    body += '<article class="q-card"><div class="q-h">'+t("심사 전 확인할 사항","Questions for review")+'</div>'
    body += ''.join('<div class="q-item"><strong>'+title+'</strong><div class="q-muted">'+t1+'</div></div>' for title,t1 in checks)
    body += '<div class="q-c">'+t("자료 범위와 판정의 한계","Limits of interpretation")+'<br>'+t(
        "통계는 선택한 문서에서 추출한 비교 가능한 수치만 설명합니다. 출하 적합성, 사용기간, 허가 여부는 확정하지 않습니다.",
        "Descriptive statistics cover eligible observations in this document only. Release, shelf life and approval remain undetermined.")+'</div></article>'
    return '<div class="q-grid">'+body+'</div>'


def _options(doc):
    keys = ["overview"] if doc["batches"] or doc["trends"] else []
    if doc["batches"]:
        keys.append("batches")
    if doc["trends"]:
        keys.append("trends")
    if doc["composition"] or doc["specs"]:
        keys.append("specs")
    return keys + ["scope"]


def _body(doc, key, lang):
    t = lambda a,b: _t(lang,a,b)
    counts = (len(doc["held_batch_rows"]),len(doc["held_observations"]))
    notice = ""
    if any(counts):
        notice = '<div class="q-note">'+t(f"통계 제외　배치 기록 {counts[0]}건, 안정성 관측 {counts[1]}건. 단위, 원문 판독과 수치 대조 가능 여부를 확인하세요.",
            f"Excluded from statistics　{counts[0]} batch rows and {counts[1]} stability points. Verify units, legibility and comparability.")+'</div>'
    if doc["limited"]:
        notice += '<div class="q-note">'+t("일부 내용만 읽혔습니다. 원문을 확인하세요.","Partial extraction. Check the source.")+'</div>'
    fn = dict(overview=_overview,batches=_batches,trends=_trends,specs=_specs,scope=_scope)[key]
    return '<div class="qos">'+fn(doc,lang)+notice+'</div>'


def offline_report(doc, lang="ko"):
    """Script-free HTML. Navigation, figures and print output work offline."""
    t = lambda a,b: _t(lang,a,b)
    title = _e(" / ".join(doc["products"]) or doc["name"])
    links, panels, active = [], [], []
    for i, k in enumerate(_options(doc)):
        name = LABELS[k][lang!="ko"]
        links.append(f'<a href="#{k}">{name}</a>')
        panels.append(f'<section id="{k}"><h2>{name}</h2>'+_body(doc,k,lang)+'</section>')
        active.append(f'body:has(#{k}:target) nav a[href="#{k}"]')
    active.append('body:not(:has(section:target)) nav a:first-child')
    demo = t("　/　가상 품목 · 시연용", "　/　Fictional product · demo") if doc.get("marked_fictional") else ""
    return ('<!doctype html><html lang="'+('ko' if lang=="ko" else 'en')+'"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
            '<title>CTD　/　'+title+'</title><style>'+CSS+"""
            html{scroll-padding-top:74px}body{margin:0;background:#f3f7f7;color:#163c46;font-family:-apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}
            header{background:#103f48;color:white;padding:24px 0}header div,main,nav div,footer{width:min(94%,1320px);margin:auto}
            header small{color:#9ee0d0;font-weight:700;letter-spacing:.08em}header h1{font-size:30px;margin:9px 0 4px}header p{margin:0;color:#cfe0e3;font-size:14px;overflow-wrap:anywhere}
            nav{position:sticky;top:0;background:#fff;border-bottom:1px solid #cddfdb;z-index:5}nav div{display:flex;gap:24px;overflow:auto}
            nav a{color:#13655a;white-space:nowrap;font-weight:650;padding:15px 0;text-decoration:none}nav a:hover{text-decoration:underline}
            section{margin:26px 0 38px}h2{letter-spacing:-.04em;font-size:23px;margin:0 0 12px}.qos .q-card{padding:22px 24px}.qos img.q-img{max-height:256px}
            footer{padding:0 0 32px;font-size:13px;color:#46656d;line-height:1.8}footer a{color:#126457}
            @media(max-width:720px){.qos .q-card{padding:14px}header h1{font-size:23px}nav div{gap:14px}}
            @media screen{
              @supports selector(body:has(section:target)){
                section{scroll-margin-top:100vh}
                main:has(section:target) section:not(:target),main:not(:has(section:target)) section:not(:first-child){display:none}
                """+",".join(active)+"""{box-shadow:inset 0 -3px #007c70;color:#103f48}
              }
            }
            @media(min-width:1600px) and (min-height:960px){
              header div,main,nav div,footer{width:min(92%,1500px)}
              .qos .q-grid{gap:22px}.qos .q-h{font-size:22px}.qos .q-num{font-size:27px}
              .qos .q-muted,.qos .q-note,.qos .q-k,.qos .q-tag,.qos .q-stats small,.qos .q-key,.qos .q-table th{font-size:15px}
              .qos .q-notice{font-size:18px}.qos table.q-table,.qos .q-c{font-size:16px}
              section{margin:22px 0 16px}
            }
            @media print{nav{display:none}section+section{break-before:page}article{break-inside:avoid}.qos .q-scroll{overflow:visible}*{print-color-adjust:exact}}
            </style><body><header><div><small>VCC　/　CTD　　2.3　QUALITY OVERALL SUMMARY</small>"""
            '<h1>'+title+'　'+t("품질 심사 요약","Quality review")+'</h1><p>'+_e(doc["name"])+'　/　'+
            t("모듈 3에서 추출한 근거에 따른 검토 초안","Draft review based on Module 3 evidence")+demo+
            '</p></div></header><nav><div>'+''.join(links)+'</div></nav><main>'+''.join(panels)+'</main><footer>'+
            t("구성 참고　","Structure　")+'<a href="https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf">ICH M4Q(R1)　2.3.S.4 / 2.3.P.5 / 2.3.P.8</a>'
            '</footer></body></html>')


def render(qos, lang, signature):
    import streamlit as st
    docs = qos["documents"]
    if not docs:
        return
    prefix = "ctd_qos_" + signature[:12]
    idx = 0
    if len(docs)>1:
        idx = st.selectbox(_t(lang,"품질 요약 원문","Quality summary source"),range(len(docs)),
                           format_func=lambda i:f'{i+1}. {docs[i]["name"]}',key=prefix+"_doc")
    doc = docs[idx]
    menu, download = st.columns([3.5,1],vertical_alignment="center")
    options = _options(doc)
    key = menu.pills(_t(lang,"CTD 품질 심사 요약","CTD quality review"),options,
                     format_func=lambda k: LABELS[k][lang!="ko"],default=options[0],
                     key=prefix+"_"+str(idx)) or options[0]
    download.download_button(_t(lang,"품질 요약 저장","Save quality review"),offline_report(doc,lang),
        file_name="VCC_CTD_Quality_"+doc["document_id"][:10]+".html",mime="text/html",
        key=prefix+"_save_"+str(idx),on_click="ignore",width="stretch")
    st.html("<style>"+CSS+"</style>"+_body(doc,key,lang))
