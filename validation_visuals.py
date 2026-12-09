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
    border: 1px solid #dce6e8;
    border-radius: 15px;
    background: #fff;
    color: #233b4b;
    box-shadow: 0 3px 14px #183d3a04;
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
    gap: 15px;
    margin-top: 20px;
}
.vc-measure {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 7px 14px;
    color: #5a7380;
    font-size: .85rem;
    line-height: 1.5;
}
.vc-measure > span { min-width: 0; overflow-wrap: anywhere; }
.vc-measure strong { color: #233b4b; font-size: 1rem; font-variant-numeric: tabular-nums; overflow-wrap: anywhere; text-align: right; letter-spacing: -.015em; }
.vc-rail {
    grid-column: 1 / -1;
    display: flex;
    height: 6px;
    border-radius: 9px;
    overflow: hidden;
    background: #edf3f1;
}
.vc-rail > span { display: block; height: 100%; }
.vc-fill-actual, .vc-segment-pass { background: #268576; }
.vc-fill-target { background: #8099aa; }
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
    .vc-measure { grid-template-columns: minmax(0, 1fr); gap: 3px; }
    .vc-measure strong { text-align: left; }
    .vc-measure .vc-rail { margin-top: 4px; }
}
@media (hover:hover) {
    .st-key-vcc_validation_picker button:hover { border-color: #a7cbc0; box-shadow: 0 5px 16px #183d3a09; transform: translateY(-2px); }
    .vc-flow-node:hover { border-color: #b6d3ca; box-shadow: 0 5px 16px #183d3a09; }
}
@media (prefers-reduced-motion: no-preference) {
    @keyframes vc-enter { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
    @keyframes vc-bar-in { from { transform: scaleX(.04); } to { transform: scaleX(1); } }
    @keyframes vc-signal { from { opacity: .15; } 55% { opacity: 1; color: #268576; } to { opacity: 1; } }
    .vc-panel, .vc-flow-node { animation: vc-enter 400ms cubic-bezier(.22,.7,.25,1) both; }
    .vc-flow-node:nth-child(2) { animation-delay: 90ms; }
    .vc-flow-node:nth-child(3) { animation-delay: 180ms; }
    .vc-flow-node:not(:last-child)::after { animation: vc-signal 430ms ease-out both; animation-delay: 230ms; }
    .vc-flow-node:nth-child(2)::after { animation-delay: 320ms; }
    .vc-measure .vc-rail > span, .vc-panel > .vc-rail > span { transform-origin: left; animation: vc-bar-in 560ms cubic-bezier(.22,.7,.25,1) both; animation-delay: 110ms; }
    .vc-measure:nth-child(2) .vc-rail > span { animation-delay: 180ms; }
    .vc-flow-node, .st-key-vcc_validation_picker button { transition: border-color 180ms ease, box-shadow 180ms ease, transform 180ms ease; }
}
@media (prefers-reduced-motion: reduce) {
    .vc-panel, .vc-flow-node, .vc-flow-node::after, .vc-rail > span, .st-key-vcc_validation_picker button { animation: none!important; transition: none!important; transform: none!important; }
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


def render_result_counts(counts: dict[str, int], korean: bool, icon: Callable[[str], str]) -> None:
    total = sum(counts.values())
    if not total:
        st.info("검토할 결과를 입력하세요." if korean else "Enter a result to start reviewing.")
        return
    statuses = (
        ("Pass", "통과" if korean else "Pass", "shield"),
        ("Review", "검토 필요" if korean else "Review", "alert"),
        ("Info", "참고·미입력" if korean else "Informational / no result", "file_pen"),
    )
    segments = "".join(
        f'<span class="vc-segment-{state.lower()}" style="width:{100 * counts.get(state, 0) / total:.6f}%"></span>'
        for state, _, _ in statuses
    )
    labels = "".join(
        f'<span class="vc-status vc-status-{state.lower()}">{icon(symbol)}{escape(label)} <strong>{counts.get(state, 0)}</strong></span>'
        for state, label, symbol in statuses
    )
    st.markdown(
        f'<div class="vc-panel"><div class="vc-rail" aria-hidden="true">{segments}</div>'
        f'<div class="vc-gate-labels">{labels}</div></div>',
        unsafe_allow_html=True,
    )
