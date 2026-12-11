"""Presentation for the calculation and validation workbench."""

from html import escape
from math import isfinite
from typing import Any, Callable

import streamlit as st


STYLE = """
<style>
.st-key-vcc_validation_picker [data-testid="stHorizontalBlock"] {
    display: grid;
    grid-template-columns: repeat(5, minmax(0, 1fr));
    gap: 10px;
}
.st-key-vcc_validation_picker [data-testid="stColumn"] {
    min-width: 0 !important;
    width: 100% !important;
}
.st-key-vcc_validation_picker button {
    min-height: 68px;
    border: 1px solid #dce6e8;
    border-radius: 13px;
    color: #334f60;
    background: #fff;
    box-shadow: 0 2px 7px #183d3a03;
}
.st-key-vcc_validation_picker button[data-testid="stBaseButton-primary"] {
    border: 1px solid #75b2a4;
    color: #17695e;
    background: #edf7f2;
    box-shadow: inset 0 -2px #268576, 0 3px 10px #19736606;
}
.st-key-vcc_validation_picker button:focus-visible {
    outline: 2px solid #19796f;
    outline-offset: 3px;
}
.st-key-vcc_validation_picker button :is([data-testid="stMarkdownContainer"], p) {
    white-space: normal;
    text-overflow: clip;
    overflow-wrap: anywhere;
    line-height: 1.25;
}
.vc-panel, .vc-flow-node {
    border: 1px solid #dce8e3;
    border-radius: 17px;
    background: #fff;
    color: #173d46;
    box-shadow: 0 4px 18px #173d4605;
}
.vc-panel { padding: 20px; }
.vc-statuses, .vc-gate-labels {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 9px;
}
.vc-status {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    border: 1px solid #e0e9eb;
    border-radius: 8px;
    padding: 5px 9px;
    color: #536e7b;
    background: #f4f7f8;
    font-size: .78rem;
    line-height: 1.45;
    font-weight: 600;
}
.vc-status-pass { color: #17685a; background: #edf7f0; border-color: #d1e8d9; }
.vc-status-review { color: #85531b; background: #fcf4e7; border-color: #efdfc3; }
.vc-status-hold { color: #953f34; background: #fcf0ed; border-color: #efd8d2; }
.vc-status-info { color: #536e7b; background: #f1f5f7; border-color: #dce6eb; }
.vc-status .tg-icon { width: 16px; height: 16px; }
.vc-comparison {
    display: grid;
    grid-template-columns:repeat(2,minmax(0,1fr));
    gap: 15px;
    margin-top: 20px;
}
.vc-measure {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 7px 14px;
    color: #5a7380;
    font-size: .85rem;
    line-height: 1.5;
    padding:17px 18px;
    border:1px solid #cfe4db;
    border-radius:13px;
    background:#f0f8f4;
}
.vc-measure:nth-child(2) {background:#f6f4fa;border-color:#e1ddec;}
.vc-measure > span { min-width: 0; overflow-wrap: anywhere; }
.vc-measure strong { color: #173d46; font-size:clamp(1.35rem,2.5vw,1.9rem); font-variant-numeric: tabular-nums; overflow-wrap: anywhere; text-align: left; letter-spacing: -.035em; }
.vc-rail {
    grid-column: 1 / -1;
    display: flex;
    height: 6px;
    border-radius: 9px;
    overflow: hidden;
    background: #edf3f1;
}
.vc-rail > span { display: block; height: 100%; }
.vc-fill-actual, .vc-segment-pass { background: #168a7b; }
.vc-fill-target { background: #8878b6; }
.vc-segment-review { background: #bd8844; }
.vc-segment-info { background: #8298a7; }
.vc-flow { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 24px; margin: 17px 0; }
.vc-flow-node {
    display: grid;
    grid-template-columns: 34px minmax(0, 1fr);
    align-items: center;
    gap: 11px;
    position: relative;
    min-width: 0;
    padding: 16px 14px;
    font-size: .88rem;
    line-height: 1.5;
    font-variant-numeric: tabular-nums;
}
.vc-flow-node:not(:last-child)::after {
    content: "→";
    position: absolute;
    right: -21px;
    top: calc(50% - .75em);
    color: #85aaa1;
    font-size: 1rem;
}
.vc-flow-node .tg-icon {
    width: 34px;
    height: 34px;
    padding: 7px;
    border: 1px solid #dbece4;
    border-radius: 10px;
    color: #19796f;
    background: #edf6f1;
}
.vc-flow-node span { display: block; overflow-wrap: anywhere; }
.vc-flow-node strong { color: #607984; display: block; font-size: .74rem; font-weight: 600; margin-bottom: 5px; }
.vc-gate-labels { margin-top: 14px; }
.vc-gate-labels strong { font-variant-numeric: tabular-nums; }
.vc-result-board {display:grid;grid-template-columns:130px minmax(0,1fr);gap:25px;align-items:center;}
.vc-result-donut {position:relative;width:128px;height:128px;border-radius:50%;display:grid;place-items:center;flex:none;}
.vc-result-donut::before {content:"";position:absolute;inset:13px;background:#fff;border-radius:50%;}
.vc-result-total {position:relative;text-align:center;color:#5b747c;font-size:.7rem;line-height:1.5;}
.vc-result-total b {display:block;color:#173d46;font-size:2.15rem;font-weight:750;line-height:1.1;font-variant-numeric:tabular-nums;}
.vc-result-heading {margin:0 0 12px;font-size:.86rem;font-weight:650;color:#4c6a72;}
.vc-result-counts {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;}
.vc-result-count {padding:10px 12px;border-left:3px solid var(--vc-count-tone);background:#f7faf8;border-radius:0 9px 9px 0;min-width:0;}
.vc-result-count b {display:block;font-size:1.7rem;color:#173d46;font-variant-numeric:tabular-nums;line-height:1.1;font-weight:750;}
.vc-result-count span {display:block;margin-top:7px;color:#54717a;font-size:.73rem;line-height:1.5;overflow-wrap:anywhere;}
.vc-result-note {color:#687e84;font-size:.7rem;margin:12px 0 0;line-height:1.6;}
@media (max-width: 680px) {
    .st-key-vcc_validation_picker [data-testid="stHorizontalBlock"] {
        grid-template-columns: repeat(3, minmax(0, 1fr));
    }
    .st-key-vcc_validation_picker button { padding-inline: 4px; min-height: 58px; }
    .st-key-vcc_validation_picker button > div { flex-wrap: wrap; gap: 3px; }
    .st-key-vcc_validation_picker button p { font-size: .75rem; }
}
@media (max-width: 760px) {
    .vc-flow { grid-template-columns: 1fr; gap: 16px; }
    .vc-flow-node:not(:last-child)::after {
        content: "↓";
        inset: auto 50% -20px auto;
    }
}
@media (max-width: 500px) {
    .vc-panel { padding: 15px; }
    .vc-comparison {grid-template-columns:1fr;gap:9px;}
    .vc-measure { grid-template-columns: minmax(0, 1fr); gap: 3px; }
    .vc-measure strong { text-align: left; }
    .vc-measure .vc-rail { margin-top: 4px; }
    .vc-result-board {grid-template-columns:1fr;gap:16px;}
    .vc-result-donut {margin:auto;width:112px;height:112px;}
    .vc-result-count {padding:10px 9px;}
    .vc-result-count b {font-size:1.5rem;}
}
@media (hover:hover) {
    .st-key-vcc_validation_picker button:hover { border-color: #a7cbc0; box-shadow: 0 5px 16px #183d3a09; transform: translateY(-2px); }
    .vc-flow-node:hover { border-color: #b6d3ca; box-shadow: 0 5px 16px #183d3a09; }
}
@media (prefers-reduced-motion: no-preference) {
    @keyframes vc-enter { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
    @keyframes vc-bar-in { from { transform: scaleX(.04); } to { transform: scaleX(1); } }
    @keyframes vc-signal { from { opacity: .15; } 55% { opacity: 1; color: #268576; } to { opacity: 1; } }
    .vc-panel, .vc-flow-node, .vc-result-donut, .vc-result-count { animation: vc-enter 400ms cubic-bezier(.22,.7,.25,1) both; }
    .vc-result-count:nth-child(2) {animation-delay:60ms;}
    .vc-result-count:nth-child(3) {animation-delay:120ms;}
    .vc-flow-node:nth-child(2) { animation-delay: 90ms; }
    .vc-flow-node:nth-child(3) { animation-delay: 180ms; }
    .vc-flow-node:not(:last-child)::after { animation: vc-signal 430ms ease-out both; animation-delay: 230ms; }
    .vc-flow-node:nth-child(2)::after { animation-delay: 320ms; }
    .vc-measure .vc-rail > span, .vc-panel > .vc-rail > span { transform-origin: left; animation: vc-bar-in 560ms cubic-bezier(.22,.7,.25,1) both; animation-delay: 110ms; }
    .vc-measure:nth-child(2) .vc-rail > span { animation-delay: 180ms; }
    .vc-flow-node, .st-key-vcc_validation_picker button { transition: border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease; }
}
@media (prefers-reduced-motion: reduce) {
    .vc-panel, .vc-flow-node, .vc-result-donut, .vc-result-count, .vc-flow-node::after, .vc-rail > span, .st-key-vcc_validation_picker button { animation: none!important; transition: none!important; transform: none!important; }
}
</style>
"""


def _numeric(value: Any) -> bool:
    return isinstance(value, (int, float)) and isfinite(value)


def _value(value: Any, unit: str) -> str:
    return f"{value:.6g} {unit}" if _numeric(value) else "—"


def render_preparation(
    calc: dict[str, Any], korean: bool, icon: Callable[[str], str], gate_label: str,
) -> None:
    actual, target = calc["final_conc"], calc["target_conc"]
    comparable = calc["unit_comparable"] and _numeric(actual) and _numeric(target)
    gate = calc["gate"].lower()
    source_confirmed = calc["evidence_status"] != "Unconfirmed"
    source_label = (
        ("출처 검토 기록됨" if korean else "Source review recorded") if source_confirmed
        else ("출처 미확인" if korean else "Source unconfirmed")
    )
    compare_label = "농도 비교" if korean else "Concentration check"
    if comparable and _numeric(calc["diff_pct"]):
        difference = f'<span class="vc-status">{escape("목표 대비" if korean else "Vs. target")} {calc["diff_pct"]:+.2f}%</span>'
    else:
        difference = ""

    measures = (
        ("계산된 최종 농도" if korean else "Calculated final concentration", actual, calc["output_unit"], "actual"),
        ("목표 농도" if korean else "Target concentration", target, calc["unit"], "target"),
    )
    scale = (max(actual, target) or 1) if comparable else 1
    rows = []
    for label, amount, unit, tone in measures:
        rail = (
            f'<span class="vc-rail" aria-hidden="true"><span class="vc-fill-{tone}" style="width:{100 * (amount / scale):.4f}%"></span></span>'
            if comparable else ""
        )
        rows.append(f'<div class="vc-measure"><span>{escape(label)}</span><strong>{escape(_value(amount, unit))}</strong>{rail}</div>')
    st.markdown(
        f'<div class="vc-panel"><div class="vc-statuses">'
        f'<span class="vc-status vc-status-{gate}">{icon("target")}{escape(compare_label)} · {escape(gate_label)}</span>'
        f'<span class="vc-status{" vc-status-pass" if source_confirmed else ""}">{icon("file_pen")}{escape(source_label)}</span>'
        f'{difference}</div><div class="vc-comparison">{"".join(rows)}</div></div>',
        unsafe_allow_html=True,
    )

    if not _numeric(calc["stock_conc"]) or not _numeric(actual):
        return
    steps = (
        ("칭량 → 원액" if korean else "Weigh → stock", "vial",
         f'{_value(calc["weighed_mg"], "mg")} → {_value(calc["stock_volume_ml"], "mL")} '
         f'({_value(calc["stock_conc"], calc["output_unit"])})'),
        ("분취 → 정용" if korean else "Aliquot → final volume", "dissolution",
         f'{_value(calc["aliquot_ml"], "mL")} → {_value(calc["final_volume_ml"], "mL")}'),
        ("추가 희석" if korean else "Additional dilution", "calculator", f'÷ {calc["dilution_factor"]:g}'),
    )
    flow = "".join(
        f'<div class="vc-flow-node">{icon(symbol)}<div><strong>{escape(label)}</strong><span>{escape(value)}</span></div></div>'
        for label, symbol, value in steps
    )
    st.markdown(f'<div class="vc-flow">{flow}</div>', unsafe_allow_html=True)


def result_counts_html(counts: dict[str, int], korean: bool, icon: Callable[[str], str]) -> str:
    """Visualise supplied result counts, never a readiness or approval score."""
    total = sum(counts.values())
    if not total:
        return ''
    statuses = (
        ("Pass", "통과" if korean else "Pass", "#168a7b"),
        ("Review", "검토 필요" if korean else "Review", "#c9924e"),
        ("Info", "참고·미입력" if korean else "Informational / no result", "#8878b6"),
    )
    unknown = total - sum(counts.get(state, 0) for state, _, _ in statuses)
    if unknown:
        statuses += (("Other", "기타" if korean else "Other", "#a1b2b1"),)
    start = 0.; stops = []; cards = []; descriptions = []
    for state, label, color in statuses:
        count = unknown if state == 'Other' else counts.get(state, 0)
        end = start + 360 * count / total
        stops.append(f'{color} {start:.6f}deg {end:.6f}deg'); start = end
        cards.append(f'<div class="vc-result-count" data-result-state="{state}" style="--vc-count-tone:{color}">'
                     f'<b>{count}</b><span>{escape(label)}</span></div>')
        descriptions.append(f'{label}: {count}')
    return (f'<section class="vc-panel vc-result-board" aria-label="{escape("입력 결과 분포" if korean else "Entered result distribution")}">'
            f'<div class="vc-result-donut" style="background:conic-gradient({",".join(stops)})" role="img" aria-label="{escape(" · ".join(descriptions))}">'
            f'<div class="vc-result-total"><b>{total}</b>{"입력 항목" if korean else "Input records"}</div></div><div>'
            f'<p class="vc-result-heading">{"항목별 수치 대조" if korean else "Item-level numeric checks"}</p>'
            f'<div class="vc-result-counts">{"".join(cards)}</div>'
            f'<p class="vc-result-note">{"입력된 결과의 분포 · 검증 완료·출하 판정과 별도" if korean else "Distribution of entered results · validation and release decisions are separate"}</p></div></section>')


def render_result_counts(counts: dict[str, int], korean: bool, icon: Callable[[str], str]) -> None:
    output = result_counts_html(counts, korean, icon)
    if not output:
        st.info("검토할 결과를 입력하세요." if korean else "Enter a result to start reviewing.")
        return
    st.markdown(output, unsafe_allow_html=True)
