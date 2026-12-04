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
    gap: 8px;
}
.st-key-vcc_validation_picker [data-testid="stColumn"] {
    min-width: 0 !important;
    width: 100% !important;
}
.st-key-vcc_validation_picker button {
    min-height: 64px;
    border: 1px solid #d1e0df;
    border-radius: 12px;
    color: #234652;
    background: #fff;
}
.st-key-vcc_validation_picker button[data-testid="stBaseButton-primary"] {
    border: 2px solid #267a73;
    color: #14534d;
    background: #e6f4f0;
}
.st-key-vcc_validation_picker button :is([data-testid="stMarkdownContainer"], p) {
    white-space: normal;
    text-overflow: clip;
    overflow-wrap: anywhere;
    line-height: 1.25;
}
.vc-panel, .vc-flow-node {
    border: 1px solid #d5e3e2;
    border-radius: 14px;
    background: #fff;
    color: #183642;
}
.vc-panel { padding: 16px; }
.vc-statuses, .vc-gate-labels {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 8px;
}
.vc-status {
    display: inline-flex;
    align-items: center;
    gap: 5px;
    border-radius: 8px;
    padding: 4px 8px;
    color: #31545d;
    background: #edf3f5;
    font-size: .82rem;
    line-height: 1.3;
    font-weight: 650;
}
.vc-status-pass { color: #13564e; background: #e3f3ec; }
.vc-status-review { color: #834810; background: #fff1dc; }
.vc-status-hold { color: #8a3428; background: #fae9e4; }
.vc-status .tg-icon { width: 16px; height: 16px; }
.vc-comparison {
    display: grid;
    gap: 10px;
    margin-top: 14px;
}
.vc-measure {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    gap: 4px 12px;
    font-size: .9rem;
}
.vc-measure strong { font-variant-numeric: tabular-nums; overflow-wrap: anywhere; text-align: right; }
.vc-rail {
    grid-column: 1 / -1;
    display: flex;
    height: 9px;
    border-radius: 9px;
    overflow: hidden;
    background: #e8efee;
}
.vc-rail > span { display: block; height: 100%; }
.vc-fill-actual, .vc-segment-pass { background: #267a73; }
.vc-fill-target { background: #718fa4; }
.vc-segment-review { background: #b7651f; }
.vc-segment-info { background: #718797; }
.vc-flow { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 22px; margin: 10px 0; }
.vc-flow-node {
    display: grid;
    grid-template-columns: 30px minmax(0, 1fr);
    align-items: start;
    gap: 8px;
    position: relative;
    padding: 12px;
    font-size: .84rem;
}
.vc-flow-node:not(:last-child)::after {
    content: "→";
    position: absolute;
    right: -19px;
    top: calc(50% - .8em);
    color: #587b84;
}
.vc-flow-node .tg-icon {
    width: 29px;
    height: 29px;
    padding: 5px;
    border-radius: 7px;
    color: #19645d;
    background: #e5f2ef;
}
.vc-flow-node span { display: block; overflow-wrap: anywhere; }
.vc-flow-node strong { color: #24505c; display: block; font-size: .77rem; }
.vc-gate-labels { margin-top: 11px; }
.vc-gate-labels strong { font-variant-numeric: tabular-nums; }
@media (max-width: 680px) {
    .st-key-vcc_validation_picker [data-testid="stHorizontalBlock"] {
        grid-template-columns: repeat(3, minmax(0, 1fr));
    }
    .st-key-vcc_validation_picker button { padding-inline: 4px; min-height: 58px; }
    .st-key-vcc_validation_picker button > div { flex-wrap: wrap; gap: 3px; }
    .st-key-vcc_validation_picker button p { font-size: .75rem; }
}
@media (max-width: 500px) {
    .vc-flow { grid-template-columns: 1fr; gap: 16px; }
    .vc-flow-node:not(:last-child)::after {
        content: "↓";
        inset: auto 50% -19px auto;
    }
    .vc-panel { padding: 12px; }
}
@media (prefers-reduced-motion: no-preference) {
    @keyframes vc-bar-in { from { transform: scaleX(.04); } to { transform: scaleX(1); } }
    .vc-measure .vc-rail > span { transform-origin: left; animation: vc-bar-in 430ms ease-out both; }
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
