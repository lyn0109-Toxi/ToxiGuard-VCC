"""Small source-linked validation graphics; no workbook formula evaluation."""
from __future__ import annotations

from html import escape
import base64
import math

STYLE = '''<style>
.vex-review{color:#244b50}.vex-intro{display:flex;justify-content:space-between;align-items:center;gap:18px;padding:17px 20px;border:1px solid #d9e8e3;background:linear-gradient(120deg,#eef7f2,#f1f4fa);border-radius:18px;margin:6px 0 15px}.vex-intro h3{margin:0!important;font-size:1.2rem!important}.vex-intro p{margin:5px 0 0;color:#74877f;font-size:.73rem}.vex-intro strong{font-size:1.6rem;white-space:nowrap;color:#34877d}.vex-metrics{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:9px;margin:10px 0}.vex-metric{padding:12px 15px;border:1px solid #dce7e4;border-radius:14px;background:#fff;min-width:0}.vex-metric small{display:block;color:#758980;font-size:.67rem}.vex-metric b{display:block;color:#2b6d68;font-size:1.2rem;margin-top:5px;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}.vex-chart{background:#fff;border:1px solid #dbe8e4;border-radius:18px;padding:10px 12px;margin:13px 0}.vex-chart img.vex-chart-asset{width:100%;height:auto;display:block}.vex-legend{display:flex;gap:16px;align-items:center;justify-content:center;font-size:.7rem;color:#75857f}.vex-legend i{display:inline-block;width:9px;height:9px;border-radius:50%;background:#3d9b8d;margin-right:5px}.vex-legend i.line{width:16px;height:2px;background:#8b78ac;vertical-align:middle}.vex-source-flow{display:flex;align-items:center;gap:8px;margin:12px 0;color:#758980;font-size:.68rem}.vex-source-flow span{border:1px solid #dbe8e3;border-radius:30px;background:#f7faf8;padding:6px 10px;white-space:nowrap}.vex-source-flow i{display:block;height:1px;flex:1;min-width:10px;background:#d8e5df;position:relative}.vex-source-flow i:after{content:"";position:absolute;width:5px;height:5px;border-radius:50%;background:#65a896;top:-2px;left:0}.vex-source-status{display:flex;gap:7px;flex-wrap:wrap;margin:9px 0}.vex-source-status span{font-size:.69rem;color:#6d7c78;background:#f3f6f5;border:1px solid #e0e8e3;border-radius:9px;padding:6px 9px}.vex-source-status span.hold{background:#fbf6ee;color:#947748;border-color:#e9dfcd}
@keyframes vex-trace{from{left:0;opacity:0}30%{opacity:1}to{left:100%;opacity:0}}
@media(prefers-reduced-motion:no-preference){.vex-review[data-animate=true] .vex-source-flow i:after{animation:vex-trace 1s ease-out 1 both}}
.vex-review[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.vex-review *{animation:none!important;transition:none!important}}
@media(max-width:650px){.vex-metrics{grid-template-columns:repeat(2,minmax(0,1fr))}.vex-intro{padding:14px}.vex-source-flow{gap:4px;font-size:.61rem}.vex-source-flow span{padding:5px 7px}}
</style>'''


def _t(lang, ko, en):
    return ko if lang == "ko" else en


SVG_STYLE = '''text{font-family:Arial,sans-serif;font-size:11px;fill:#71867f}.vex-axis{stroke:#d3dfdb;stroke-width:1;fill:none}.vex-grid{stroke:#edf2f0;stroke-width:1}.vex-fit{stroke:#8b78ac;stroke-width:2;fill:none}.vex-point{fill:#3d9b8d;stroke:white;stroke-width:2}
@keyframes vex-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}@keyframes vex-point{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:no-preference){svg[data-animate=true] .vex-fit{stroke-dasharray:1;stroke-dashoffset:1;animation:vex-draw .7s ease-out .15s forwards}svg[data-animate=true] .vex-point{animation:vex-point .45s ease-out both;animation-delay:var(--delay,0ms)}}
svg[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){svg *{animation:none!important;transition:none!important}}'''


def _svg_image(content, label, *, height=300, animate=True):
    """Keep SVG intact through Streamlit's HTML sanitizer, including its styles."""
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="740" height="' + str(height)
           + '" viewBox="0 0 740 ' + str(height) + '" role="img" aria-label="'
           + escape(label, quote=True) + '" data-animate="' + str(bool(animate)).lower()
           + '"><title>' + escape(label) + '</title><style>' + SVG_STYLE + '</style>' + content + '</svg>')
    encoded = base64.b64encode(svg.encode('utf-8')).decode('ascii')
    return ('<img class="vex-chart-asset" src="data:image/svg+xml;base64,' + encoded
            + '" width="740" height="' + str(height) + '" role="img" alt="'
            + escape(label, quote=True) + '" style="width:100%;height:auto;display:block"/>')


def _number(value, *, r2=False):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        return "—"
    return f"{value:.6f}" if r2 else f"{value:.6g}"


def overview_html(review, lang="ko", *, animate=True):
    source=review.get("source",{})
    return STYLE + '<section class="vex-review" data-animate="' + str(bool(animate)).lower() + '"><div class="vex-intro"><div><h3>' + _t(lang,"Excel 밸리데이션","Excel validation") + '</h3><p>' + escape(str(source.get("filename",""))) + '</p></div><strong>' + str(review.get("usable_points",0)) + '<small style="font-size:.7rem;font-weight:400;color:#799087"> / ' + str(review.get("expected_points",0)) + _t(lang,"점"," points") + '</small></strong></div></section>'


def regression_metrics_html(series, lang="ko", *, animate=True):
    regression=series.get("regression",{})
    values=[(f'{series.get("usable_points",0)} / {series.get("expected_points",0)}',_t(lang,"원문 숫자점","Literal source points")),
            (_number(regression.get("r2"),r2=True),"R²"),(_number(regression.get("slope")),_t(lang,"기울기","Slope")),
            (_number(regression.get("intercept")),_t(lang,"절편","Intercept"))]
    body=''.join('<div class="vex-metric"><small>'+escape(label)+'</small><b>'+escape(value)+'</b></div>' for value,label in values)
    steps=(_t(lang,"원문 셀","Source cells"),"X / Y",_t(lang,"회귀 계산","OLS fit"),_t(lang,"근거 확인","Evidence"))
    flow='<i aria-hidden="true"></i>'.join('<span>'+escape(s)+'</span>' for s in steps)
    return '<section class="vex-review" data-animate="'+str(bool(animate)).lower()+'"><div class="vex-metrics">'+body+'</div><div class="vex-source-flow" aria-label="'+_t(lang,"회귀 데이터의 근거 연결","Regression source chain")+'">'+flow+'</div></section>'


def source_status_html(statements, lang="ko"):
    seen=set();items=[]
    for statement in statements:
        key=statement.get("key")
        if key in seen or key not in {"linearity","accuracy","repeatability","intermediate","loq","overall"}:
            continue
        seen.add(key)
        value=statement.get("value")
        label=statement.get("label","")
        text=_t(lang,"입력 대기","Awaiting input") if value in (None,"") else str(value)
        held=not statement.get("available") or any(word in text for word in ("부족","대기","미충족","초과","부적합","필요","Hold","Review"))
        suffix=_t(lang,"저장값","saved") if statement.get("role")=="formula_cache_unverified" and value not in (None,"") else _t(lang,"원문","source")
        items.append('<span class="'+('hold' if held else '')+'" title="'+escape(str(statement.get("source",{}).get("coordinate","")),quote=True)+'">'+escape(str(label))+': '+escape(text)+' <small>('+suffix+')</small></span>')
    return '<div class="vex-source-status">'+''.join(items)+'</div>'


def regression_chart_html(series, lang="ko", *, animate=True, residuals=False):
    points=[p for p in series.get("points",[]) if p.get("usable")]
    if not points:
        text=_t(lang,"보정 농도와 응답의 원문 숫자 셀을 입력하면 회귀선이 표시됩니다.","Enter literal corrected concentration and response cells to view the fit.")
        image = _svg_image('<path class="vex-axis" d="M65 30V225H710"/><text x="380" y="130" text-anchor="middle">'+escape(text)+'</text>',text,height=280,animate=False)
        return '<section class="vex-review" data-animate="false"><div class="vex-chart">'+image+'</div></section>'
    width,height=740,300;left,right,top,bottom=70,710,25,245
    xs=[p["x"] for p in points];ys=[p["y"] for p in points]
    if not math.isfinite(max(xs)-min(xs)) or not math.isfinite(max(ys)-min(ys)):
        return '<div class="vex-chart">'+_t(lang,"숫자 범위가 너무 큽니다. 원문 단위와 값을 확인하세요.","The numeric range is too large. Check source units and values.")+'</div>'
    reg=series.get("regression",{});slope,intercept=reg.get("slope"),reg.get("intercept")
    has_fit=isinstance(slope,(float,int)) and isinstance(intercept,(float,int)) and math.isfinite(slope) and math.isfinite(intercept)
    xmin,xmax=min(xs),max(xs); ymin,ymax=min(ys),max(ys)
    if has_fit:
        ymin=min(ymin,slope*xmin+intercept,slope*xmax+intercept);ymax=max(ymax,slope*xmin+intercept,slope*xmax+intercept)
    xp=max(abs(xmax-xmin)*.06,abs(xmax)*.01,1e-9);yp=max(abs(ymax-ymin)*.1,abs(ymax)*.01,1e-9)
    xmin-=xp;xmax+=xp;ymin-=yp;ymax+=yp
    if not all(math.isfinite(v) for v in (xmin,xmax,ymin,ymax,xmax-xmin,ymax-ymin)) or xmax <= xmin or ymax <= ymin:
        return '<div class="vex-chart">'+_t(lang,"숫자 범위가 너무 큽니다. 원문 단위와 값을 확인하세요.","The numeric range is too large. Check source units and values.")+'</div>'
    sx=lambda x:left+(x-xmin)/(xmax-xmin)*(right-left)
    sy=lambda y:bottom-(y-ymin)/(ymax-ymin)*(bottom-top)
    svg=['<path class="vex-axis" d="M70 25V245H710"/>']
    for i in range(5):
        x=xmin+(xmax-xmin)*i/4;y=ymin+(ymax-ymin)*i/4
        svg += [f'<path class="vex-grid" d="M70 {sy(y):.4f}H710"/>',f'<text x="60" y="{sy(y)+4:.4f}" text-anchor="end">{escape(_number(y))}</text>',
                f'<text x="{sx(x):.4f}" y="265" text-anchor="middle">{escape(_number(x))}</text>']
    if has_fit:
        svg.append(f'<path class="vex-fit" pathLength="1" d="M{sx(min(xs)):.4f} {sy(slope*min(xs)+intercept):.4f}L{sx(max(xs)):.4f} {sy(slope*max(xs)+intercept):.4f}"/>')
    for index,p in enumerate(points):
        if residuals and has_fit:
            svg.append(f'<path d="M{sx(p["x"]):.4f} {sy(p["y"]):.4f}V{sy(slope*p["x"]+intercept):.4f}" stroke="#ccd7d1" stroke-dasharray="3 3"/>')
        title=f'{p["x_source"]["coordinate"]} / {p["y_source"]["coordinate"]}: {p["x"]} / {p["y"]}'
        svg.append(f'<circle class="vex-point" cx="{sx(p["x"]):.4f}" cy="{sy(p["y"]):.4f}" r="5" style="--delay:{min(index,12)*50}ms"><title>{escape(title)}</title></circle>')
    x_label=str(series.get("x_label","X")) + (" ("+str(series["x_unit"])+")" if series.get("x_unit") else "")
    svg.append('<text x="390" y="290" text-anchor="middle">'+escape(x_label)+'</text>')
    svg.append('<text x="13" y="135" text-anchor="middle" transform="rotate(-90 13 135)">'+escape(str(series.get("y_label","Y")))+'</text>')
    legend='<div class="vex-legend"><span><i></i>'+_t(lang,"원문 숫자점","Literal source point")+'</span><span><i class="line"></i>'+_t(lang,"독립 OLS 계산","Independent OLS fit")+'</span></div>'
    image = _svg_image(''.join(svg),str(series.get("name",""))+_t(lang," 회귀 그래프"," regression graph"),animate=animate)
    return '<section class="vex-review" data-animate="'+str(bool(animate)).lower()+'"><div class="vex-chart">'+image+legend+'</div></section>'
