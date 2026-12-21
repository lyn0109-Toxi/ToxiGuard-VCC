"""NORA's paired stability view. HTML exports use the same script-free chart."""
from __future__ import annotations

from base64 import b64encode
from html import escape
import math

from stability_pair import EXAMPLE_CSV, EXAMPLE_LIMIT, compare_pair, csv_batches

MINT, BLUE, GOLD = "#72f2c6", "#a7c7ff", "#ffd376"
STYLE = """
.vcc-pair {container-type:inline-size; overflow-wrap:anywhere; font:15px/1.45 system-ui,sans-serif;
 font-variant-numeric:tabular-nums; color:#f3fffc; background:radial-gradient(ellipse at 15% 0%,#164657,transparent 62%),#0b223a;
 border-radius:20px; margin:0 0 12px; padding:clamp(14px,2vw,26px); print-color-adjust:exact}
.vcc-pair * {box-sizing:border-box}
.vcc-pair .vp-top,.vcc-pair .vp-row,.vcc-pair .vp-key {display:flex; align-items:center; flex-wrap:wrap; gap:6px 16px; justify-content:space-between}
.vcc-pair .vp-top {border-bottom:1px solid #ffffff26; padding-bottom:14px}
.vcc-pair .vp-title {font-size:22px;font-weight:750;letter-spacing:-.03em;color:#f5fffd}
.vcc-pair .vp-count {color:#72f2c6;background:#72f2c613;padding:7px 14px;border-radius:10px;font-size:17px;font-weight:700}
.vcc-pair .vp-alert {color:#ffbeaa;background:#ff946522}
.vcc-pair .vp-layout {display:grid;grid-template-columns:minmax(0,1.55fr) minmax(0,1fr);align-items:center;gap:16px 28px;padding:15px 0}
.vcc-pair .vp-key {justify-content:flex-start;font-size:14px;font-weight:650}
.vcc-pair .vp-chart {display:block;width:100%;height:auto;margin:6px auto 0;max-height:340px}
.vcc-pair .vp-sub {font-size:13px;color:#c3d7e9;line-height:1.6}
.vcc-pair .vp-big {font-size:clamp(38px,6cqw,65px);font-weight:850;line-height:1.08;color:#ffd376;letter-spacing:-.04em}
.vcc-pair .vp-statement {font-size:18px;font-weight:700;margin:4px 0 12px;word-break:keep-all}
.vcc-pair .vp-row {margin-top:9px}
.vcc-pair .vp-track {height:9px;background:#ffffff16;border-radius:12px;margin:5px 0 10px}
.vcc-pair .vp-bar {display:block;height:100%;border-radius:12px;transform-origin:left}
.vcc-pair .vp-note {border-top:1px solid #ffffff26;padding-top:12px;display:flex;gap:10px;align-items:center;font-size:14px}
.vcc-pair .vp-note img {flex:none;width:62px;height:62px;object-fit:contain}
.vcc-pair .vp-values {display:flex;gap:5px 16px;flex-wrap:wrap;align-items:center;margin:4px 0;font-weight:650}
.vcc-pair .vp-quiz {display:flex;align-items:center;justify-content:space-evenly;gap:12px;flex-wrap:wrap;padding:20px 0 8px;text-align:center}
.vcc-pair .vp-circle {width:clamp(86px,21cqw,152px);aspect-ratio:1;border:3px solid;border-radius:50%;display:grid;align-content:center;font-size:clamp(16px,3cqw,23px);font-weight:700}
.vcc-pair .vp-circle strong {color:#f3fffc;font-size:clamp(19px,4cqw,32px)}
.vcc-pair .vp-quiz img {width:clamp(75px,14cqw,134px)}
.vcc-pair .vp-ask {text-align:center;font-size:clamp(19px,3cqw,26px);font-weight:750;color:#ffd376;word-break:keep-all}
@container(max-width:440px){.vcc-pair .vp-quiz img{display:none}}
@container(max-width:710px){.vcc-pair .vp-layout{grid-template-columns:minmax(0,1fr)}.vcc-pair .vp-title{font-size:19px}.vcc-pair .vp-chart{max-height:280px}}
@media(prefers-reduced-motion:no-preference){.vcc-pair.vp-motion .vp-bar{animation:vccSlopeIn .75s ease-out both}}
@keyframes vccSlopeIn {from{transform:scaleX(0)} to{transform:scaleX(1)}}
@media print{.vcc-pair{break-inside:avoid}}
"""


def _number(v, decimals=2):
    if v and (abs(v) < 10**-decimals or abs(v) >= 1e6):
        return format(v, ".4g")
    if round(v, decimals) != round(v, 10):
        return format(v, ".8g")
    return format(v, f".{decimals}f")


def _chart(pair, focus, animate):
    """Scale by elapsed month. The two paths join observations, not predictions."""
    x = pair["months"]
    a, b = pair["values"]
    limit = pair["limit"]
    ys = a + b + ([limit] if limit is not None else [])
    lo, hi = min(ys), max(ys)
    span = hi - lo or abs(hi) * .1 or 1
    step = 10 ** math.floor(math.log10(span / 4))
    step *= next(n for n in (1, 2, 2.5, 5, 10) if n * step >= span / 4)
    lo, hi = math.floor(lo / step) * step, math.ceil(hi / step) * step
    if hi <= lo:
        lo, hi = lo - step, hi + step
    X = lambda m: 86 + 436 * (m - x[0]) / (x[-1] - x[0])
    Y = lambda y: 232 - 202 * (y - lo) / (hi - lo)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 548 270" font-family="system-ui,sans-serif" font-size="16" fill="#c3d7e9">']
    for i in range(round((hi - lo) / step) + 1):
        v = lo + step * i
        color = GOLD if limit is not None and math.isclose(v, limit) else "#c3d7e9"
        svg.append(f'<path d="M86 {Y(v)}H522" stroke="#36546a"/><text x="76" y="{Y(v)+5}" fill="{color}" text-anchor="end">{_number(v)}</text>')
    last = -100
    for m in x:
        if m == x[-1] or (X(m)-last >= 43 and X(x[-1])-X(m) >= 43):
            last = X(m)
            svg.append(f'<text x="{last}" y="258" text-anchor="middle">{m:g}</text>')
    if limit is not None:
        svg.append(f'<path d="M86 {Y(limit)}H522" stroke="{GOLD}" stroke-width="2.4" stroke-dasharray="10 6"/>')
    svg.append(f'<path d="M{X(focus)} 22V232" stroke="#c4e4ff" stroke-opacity=".6" stroke-dasharray="3 4"/>')
    if animate:
        svg.append('<style>@media(prefers-reduced-motion:no-preference){g{animation:reveal .8s ease-out both}@keyframes reveal{from{clip-path:inset(0 100% 0 0)}to{clip-path:inset(0)}}}</style>')
    svg.append('<g>')
    for index, (values, color) in enumerate(zip((a,b), (MINT,BLUE))):
        coords = " ".join(f"{X(m):.2f},{Y(v):.2f}" for m,v in zip(x,values))
        dash = 'stroke-dasharray="9 6"' if index else ""
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="3.5" {dash}/>')
        for m,v in zip(x,values):
            if len(x)>60 and m not in (focus,x[0],x[-1]):
                continue
            px, py = X(m), Y(v)
            if m == focus:
                svg.append(f'<circle cx="{px}" cy="{py}" r="11" fill="none" stroke="{GOLD}" stroke-width="2"/>')
            if index:
                svg.append(f'<rect x="{px-4.5}" y="{py-4.5}" width="9" height="9" fill="{color}" stroke="#102a40"/>')
            else:
                svg.append(f'<circle cx="{px}" cy="{py}" r="7" fill="{color}" stroke="#102a40"/>')
    return "data:image/svg+xml;base64," + b64encode(("".join(svg)+"</g></svg>").encode()).decode()


def pair_html(pair, lang, title, unit, *, focus=None, animate=False, nora=False):
    def L(ko,en):
        return ko if lang == "ko" else en
    months, values, slopes = pair["months"], pair["values"], pair["slopes"]
    focus = focus if focus in months else (pair["ties"] or months)[-1]
    i = months.index(focus)
    names = [escape(n) for n in pair["names"]]
    if set(names) == {"LY-01-P01","LY-01-P02"}:
        names = [n.removeprefix("LY-01-") for n in names]
    colors = (MINT, BLUE)
    u = "%" if unit == "%" else " " + escape(unit)
    du = L("%p", " pp") if unit == "%" else u
    limit, count = "", ""
    if pair["limit"] is not None:
        op = "≤" if pair["direction"] == 1 else "≥"
        limit = f'<span style="color:{GOLD}">┄ {L("기준","Limit")} {op} {_number(pair["limit"])}{u}</span>'
        alert = " vp-alert" if pair["within"] != pair["total"] else ""
        count = f'<span class="vp-count{alert}">{pair["within"]}/{pair["total"]} {L("기준 이내","within limit")}</span>'
    legend, bars, readout = "", "", ""
    max_rate = max(map(abs, slopes)) or 1
    for j, (name, c) in enumerate(zip(names, colors)):
        legend += f'<span style="color:{c}">{"●" if j==0 else "■"} {name}</span>'
        readout += f'<span style="color:{c}">{name}　{_number(values[j][i])}{u}</span>'
        rate = format(slopes[j], "+.5f") if 1e-5 <= abs(slopes[j]) < 1e5 else format(slopes[j], "+.4g")
        bars += (f'<div class="vp-row" style="color:{c}"><b>{name}</b><b>{rate}</b></div>'
                 f'<div class="vp-track"><span class="vp-bar" style="background:{c};width:{100*abs(slopes[j])/max_rate:.4f}%"></span></div>')
        bars += f'<div class="vp-sub">{_number(values[j][0])}{u} → {_number(values[j][-1])}{u}'
        if pair["end_margins"] is not None:
            bars += f'　{L("마지막 여유","Final margin")} {_number(pair["end_margins"][j])}{du}'
        bars += '</div>'
    faster = pair["faster"]
    headline = L("두 배치의 월별 기울기", "Monthly slopes by batch")
    badge = ""
    if faster is not None:
        r = pair["relative_pct"]
        pct = f"{r:.0f}" if 1 <= r < 10000 else f"{r:.2g}"
        badge = f'<div class="vp-big">{pct}%</div>'
        a, b = names[faster], names[1-faster]
        headline = (L(f"{a}의 증가 속도가 {b}보다 빠릅니다",f"Steeper rise in {a} vs {b}")
                    if slopes[faster] > 0 else L(f"{a}의 감소 속도가 {b}보다 빠릅니다",f"Steeper decline in {a} vs {b}"))
    per_month = L("퍼센트포인트/월","percentage points per month") if unit=="%" else u + L("/월","/month")
    label = L(f"{focus:g}개월", f"Month {focus:g}")
    if focus in pair["ties"]:
        label += L(" · 동률", " · Tie")
    note = L("두 배치의 관측 기간 내 추세입니다. 이후 기준 이탈 여부와 유효기간은 별도 검토가 필요합니다.",
             "The slopes describe the observed period. They cannot predict a future excursion or establish shelf life.")
    if faster is not None:
        j = faster
        if values[j][0] < values[1-j][0] and values[j][-1] > values[1-j][-1] and slopes[j] > 0:
            note = L(f"{names[j]}은 더 낮게 시작해 더 높게 끝났습니다. ",f"{names[j]} started lower and finished higher. ") + note
    if nora:
        # Observed differences and limit checks are arithmetic, never ML predictions.
        gap = abs(values[0][-1] - values[1][-1])
        final = L(f"{months[-1]:g}개월의 배치 간 차이는 {_number(gap)}{du}입니다.",
                  f"At month {months[-1]:g} the batches differ by {_number(gap)}{du}.")
        ties = [m for m in pair["ties"] if m < months[-1]]
        if ties and gap:
            final = L(f"{ties[-1]:g}개월에는 값이 같았습니다. ",f"The values matched at month {ties[-1]:g}. ") + final
        if pair["within"] is not None and pair["within"] < pair["total"]:
            task = L("기준 밖 시점의 원자료와 적용 한도부터 확인하세요.",
                     "Check the original measurements and applicable limit for each excursion first.")
        elif pair["limit"] is None:
            task = L("안정성 기준과 출처를 확인한 뒤 대조하세요.",
                     "Check the stability limit and its source before comparing against it.")
        else:
            task = L("시험법 버전과 정밀성 기록을 대조하세요.",
                     "Compare the method versions and precision records.")
        note = f"<b>Nora · {final}</b> {task} {note}"
    portrait = ""
    if nora:
        from nora_character import _asset_uri
        portrait = f'<img alt="NORA" src="{_asset_uri("nora-point.png")}"/>'
    motion = " vp-motion" if animate else ""
    return (f'<style>{STYLE}</style><div class="vcc-pair{motion}"><div class="vp-top">'
            f'<div><div class="vp-sub">VCC　/　{L("안정성 추세","STABILITY TRENDS")}　·　{months[0]:g}–{months[-1]:g} {L("개월","months")}</div>'
            f'<div class="vp-title">{escape(title)}</div></div>{count}</div>'
            f'<div class="vp-layout"><div><div class="vp-key">{legend}{limit}</div>'
            f'<img class="vp-chart" alt="{L("경과 개월별 실측값","Measurements by month")} ({escape(unit)})" src="{_chart(pair,focus,animate)}"/>'
            f'<div class="vp-values"><span style="color:{GOLD}">{label}</span>{readout}</div></div>'
            f'<div>{badge}<div class="vp-statement">{headline}</div><div class="vp-sub">OLS · {per_month} · {L("배치당 ","n = ")}{len(months)}{L("개 시점"," per batch")}</div>'
            f'{bars}</div></div><div class="vp-note">{portrait}<div>{note}</div></div></div>')

def pair_report(pair, lang, title, unit, source, *, focus=None):
    """A static snapshot of this selection, including any user-entered limit source."""
    ko = lang == "ko"
    heading = "배치별 안정성 비교" if ko else "Batch stability comparison"
    name_cols = "".join(f'<th>{escape(n)} ({escape(unit)})</th>' for n in pair["names"])
    rows = "".join(f'<tr><td>{m:g}</td><td>{_number(a)}</td><td>{_number(b)}</td></tr>'
                   for m,a,b in zip(pair["months"], *pair["values"]))
    return (f'<!DOCTYPE html><html lang="{"ko" if ko else "en"}"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
            f'<title>VCC · {escape(title)}</title><style>body{{max-width:1080px;margin:auto;padding:20px;color:#163c46;'
            'font:15px/1.5 system-ui;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #dce6eb;'
            'padding:8px;text-align:right}th{background:#edf5f6}h1{font-size:22px}</style>'
            f'<body><h1>VCC　/　{heading}</h1><p>{escape(source)}</p>'
            + pair_html(pair,lang,title,unit,nora=True,focus=focus)
            + f'<table><thead><tr><th>{"개월" if ko else "Month"}</th>{name_cols}</tr></thead><tbody>{rows}</tbody></table></body></html>')


def show_pair(pair, lang, key, title, unit, source):
    import streamlit as st
    ko = lang == "ko"
    if not pair:
        st.info("서로 다른 두 배치에서 확인한 측정 시점이 3개 이상이고 일정이 동일해야 비교할 수 있습니다."
                if ko else "Select two distinct batches with the same schedule and at least three verified time points each.")
        return
    months = pair["months"]
    focus = (pair["ties"] or months)[-1]
    chart = st.empty()
    focus = st.select_slider("실측 시점 선택 (개월)" if ko else "Inspect an observed month",
                             options=months, value=None if key+"_month" in st.session_state else focus, format_func=lambda v: f"{v:g}", key=key+"_month")
    chart.html(pair_html(pair, lang, title, unit, focus=focus, nora=True,
                         animate=st.session_state.get("vcc_motion_preference", True) and focus==(pair["ties"] or months)[-1]))
    if pair["within"] is not None and pair["within"] < pair["total"]:
        for name, values in zip(pair["names"], pair["values"]):
            outside = [f"{m:g}" for m, v in zip(months, values) if pair["direction"]*(v-pair["limit"])>0]
            if outside:
                st.error(("기준 밖 실측값 (개월) · " if ko else "Outside limit at month(s) · ") + name + " · " + ", ".join(outside))
    details, save = st.columns([3,1])
    save.download_button("비교표 저장" if ko else "Save comparison",pair_report(pair,lang,title,unit,source,focus=focus),
                         file_name=f"VCC_stability_{lang}.html",mime="text/html",key=key+"_save",on_click="ignore",width="stretch")
    with details.expander("시점별 실측값과 계산 방법" if ko else "Measurements and calculation"):
        st.text(source)
        st.dataframe([{"개월" if ko else "Month": m, **{f"{j+1} · {name} ({unit})": pair["values"][j][i]
                      for j,name in enumerate(pair["names"])}} for i,m in enumerate(months)], hide_index=True)
        st.caption("각 배치의 실측값을 경과 개월에 대해 최소제곱법으로 적합했습니다. 기울기의 부호가 같고 0이 아닐 때, 절댓값이 큰 기울기와 작은 기울기의 차이를 작은 쪽으로 나눠 백분율로 표시합니다. 반올림 전 값으로 계산합니다."
                   if ko else "Each line connects measurements. OLS uses the actual months. For nonzero slopes of the same sign, the relative difference is 100 × (larger magnitude − smaller magnitude) / smaller magnitude, using unrounded slopes.")
    return focus


def choose_pair(batches, lang, key):
    import streamlit as st
    if len(batches) == 2:
        return batches
    a, b = st.columns(2)
    first = a.selectbox("첫 번째 배치" if lang == "ko" else "First batch", range(len(batches)),
                        format_func=lambda i: batches[i]["batch"], key=key+"_a")
    second = b.selectbox("비교 배치" if lang == "ko" else "Second batch",
                         [j for j in range(len(batches)) if j != first],
                         format_func=lambda i: batches[i]["batch"], key=key+"_b")
    return [batches[first], batches[second]]


def show_example(lang, quiz=False):
    """Self-contained training mode. Never merge with an uploaded CTD or receipt."""
    import streamlit as st
    from stability_trend import parse, study
    from nora_character import _asset_uri
    ko = lang == "ko"
    raw = EXAMPLE_CSV.read_text(encoding="utf-8")
    groups = parse(raw)
    _, fits, _, _ = study(groups, EXAMPLE_LIMIT)
    batches = csv_batches(groups, fits)
    pair = compare_pair(*batches, limit=EXAMPLE_LIMIT)
    names = [name.removeprefix("LY-01-") for name in pair["names"]]
    title = "LY-01 · " + ("유연물질 A" if ko else "Impurity A")
    source = (("가상 데이터 · 장기 안정성" if ko else "Simulated data · Long-term stability") +
              " · 25 °C / 60% RH · 3.2.P.8.3 · " + ("예시 상한" if ko else "Example limit") + f" ≤ {EXAMPLE_LIMIT:.2f}%")
    st.caption(source)
    if quiz:
        m = pair["ties"][-1]
        v = pair["values"][0][pair["months"].index(m)]
        question = ("24개월 동안 어느 배치에서 더 빠르게 증가했을까요?" if ko else
                    "Which batch rose faster over 24 months?")
        prompt = st.empty()
        if not st.session_state.get("ctd_qos_guess"):
            tie = f"{m:g}개월 · 동률" if ko else f"Month {m:g} · It’s a tie!"
            circles = [f'<div class="vp-circle" style="color:{color}">{escape(name)}<strong>{v:.2f}%</strong></div>'
                       for name,color in zip(names,(MINT,BLUE))]
            prompt.html(f'<style>{STYLE}'
                        '.st-key-ctd_qos_guess button{min-width:110px;font-size:18px;font-weight:700;min-height:44px;color:#0b223a}'
                        '.st-key-ctd_qos_guess button:first-child{background:#72f2c6}'
                        '.st-key-ctd_qos_guess button:last-child{background:#a7c7ff}'
                        '</style><div class="vcc-pair"><div class="vp-top">'
                        f'<div class="vp-title">{title}　/　{tie}</div>'
                        f'<span class="vp-count">{pair["within"]}/{pair["total"]} {"기준 이내" if ko else "within limit"}</span></div>'
                        f'<div class="vp-quiz">{circles[0]}<img src="{_asset_uri("nora-talk.png")}" alt="NORA"/>{circles[1]}</div>'
                        f'<div class="vp-ask">{question}</div></div>')
        guess = st.pills("배치 선택" if ko else "Pick a batch", names, key="ctd_qos_guess")
        if not guess:
            return
        if guess == names[pair["faster"]]:
            st.success("맞아요! 두 배치의 기울기를 비교해 보세요." if ko else "You got it! Compare the slopes below.")
        else:
            st.info(("더 빠르게 증가한 배치는 " if ko else "The faster rise was in ") + names[pair["faster"]] + ".")
    show_pair(pair, lang, "ctd_qos_example", title, "%",source+" · "+EXAMPLE_CSV.name)
    st.download_button("LY-01 예시 CSV 받기" if ko else "Download LY-01 sample CSV", raw,
                       file_name=EXAMPLE_CSV.name, mime="text/csv", on_click="ignore", key="ctd_qos_sample_csv")
