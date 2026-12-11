"""Presentation-only process diagrams; calculation values come from the core."""
from base64 import b64encode
from html import escape
from typing import Any

from analytical_workspace import label

UI_BUILD = "analytical-design-2026-12-11-v5"

STYLE = """
<style>
.am-heading, .am-status-grid, .am-flow, .am-section, .am-facts, .am-missing {
 --am-ink:#173d46; --am-muted:#5b747c; --am-line:#dce8e3; --am-teal:#168a7b;
}
.am-heading {display:flex; align-items:center; gap:16px; padding:20px 22px; border:1px solid #d9e8e4;
             border-radius:16px; background:linear-gradient(110deg,#f0f8f5,#fff 80%); box-shadow:0 4px 18px #183d3a04;}
.am-heading h2 {font-size:clamp(1.4rem,2.5vw,1.82rem); line-height:1.25; color:var(--am-ink); margin:0 0 5px; padding:0; letter-spacing:-.035em;}
.am-heading p {font-size:.87rem; line-height:1.6; color:#5b737d; margin:0;}
.am-icon {display:inline-grid; place-items:center; flex:none; width:34px; height:34px; border:1px solid #deece7; border-radius:10px; background:#edf6f2;}
.am-icon img {width:21px; height:21px;}
.am-heading .am-icon {width:50px; height:50px; border:1px solid #d4e9e0; border-radius:14px; background:#e5f3ed;}
.am-heading .am-icon img {width:28px; height:28px;}
.am-section p {margin:0; font-size:.83rem; color:var(--am-muted); line-height:1.65;}
.am-status-grid {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin:12px 0 20px;}
.am-status {padding:15px 16px; border:1px solid var(--am-line); border-top:2px solid #6faaa0;
            border-radius:14px; background:#fff; min-width:0; box-shadow:0 3px 12px #193e3a04;}
.am-status.am-pending {border-top-color:#c39754;}
.am-status.am-pending .am-icon {background:#fbf4e8; border-color:#f0e3cc;}
.am-status h4 {display:flex; align-items:center; gap:9px; color:#4b6471; font-size:.8rem; margin:0 0 11px; padding:0; font-weight:600;}
.am-status strong {display:block; color:var(--am-ink); font-size:1.12rem; line-height:1.45; font-variant-numeric:tabular-nums; letter-spacing:-.015em;}
.am-status small {display:block; color:var(--am-muted); font-size:.76rem; margin-top:5px; line-height:1.5;}
.am-status-content {display:grid;grid-template-columns:62px minmax(0,1fr);align-items:center;gap:13px;}
.am-state-orbit {position:relative;width:62px;height:62px;display:grid;place-items:center;border:1px dashed #d3b17c;border-radius:50%;background:#fcf7ee;color:#986a29;flex:none;}
.am-state-orbit.am-recorded {border-style:solid;border-color:#9dcabe;background:#e7f4ef;color:#168a7b;}
.am-state-orbit .am-icon {border:0;background:transparent!important;}
.am-input-orbit {border:0!important;background:conic-gradient(#168a7b var(--am-count-angle),#e5eeea 0)!important;}
.am-input-orbit::before {content:"";position:absolute;inset:6px;border-radius:50%;background:#fff;}
.am-input-orbit b {position:relative;color:#173d46;font-size:1.5rem;line-height:1;font-variant-numeric:tabular-nums;}
.am-status progress {appearance:none; display:block; width:100%; height:5px; margin:12px 0 5px;
                      border:0; border-radius:20px; overflow:hidden; background:#edf3f1; color:#28877c;}
.am-status progress::-webkit-progress-bar {background:#edf3f1;}
.am-status progress::-webkit-progress-value {background:#28877c; border-radius:20px;}
.am-status progress::-moz-progress-bar {background:#28877c; border-radius:20px;}
.am-facts {display:flex; flex-wrap:wrap; gap:7px; margin:5px 0 12px;}
.am-fact {padding:5px 9px; border:1px solid #dce8e4; border-radius:7px; color:#45636d; background:#f6faf8; font-size:.75rem; line-height:1.45;}
.am-fact.am-pending {border-color:#ecddc3; background:#fcf6ec; color:#7b5b2b;}
.am-missing {border:1px solid #ecddc3; border-left:3px solid #c39754; background:#fcf8ef; border-radius:11px; padding:13px 16px; color:#765a32; font-size:.85rem; line-height:1.65; margin:10px 0 16px; overflow-wrap:anywhere;}
[data-testid="stMarkdownContainer"] ol.am-flow {display:grid; gap:16px; padding:0; margin:10px 0 16px; list-style:none;}
.am-node {position:relative; display:grid; grid-template-columns:auto minmax(0,1fr); align-items:center;
          gap:12px; min-width:0; margin:0; border:1px solid var(--am-line); border-radius:13px; padding:12px 14px; background:#fff; box-shadow:0 2px 7px #183b3a03;}
.am-node:not(:last-child)::after {content:''; position:absolute; left:31px; bottom:-17px; width:2px; height:16px; background:#c4dbd5; transform-origin:top;}
.am-node:not(:last-child)::before {content:''; position:absolute; left:29px; bottom:-7px; width:6px; height:6px; border-radius:50%; background:#28877c; opacity:0; z-index:1;}
.am-node.final {border-color:#bcdacf; background:linear-gradient(110deg,#edf7f1,#f7fbf9); box-shadow:0 3px 10px #1c6b5f06;}
.am-node.final .am-icon {background:#dfefe7; border-color:#cde3d8;}
.am-node small {font-size:.75rem; color:#607984; display:block; line-height:1.4;}
.am-node strong {display:block; font-size:1.3rem; color:#173d46; margin:4px 0; line-height:1.35; overflow-wrap:anywhere; font-variant-numeric:tabular-nums;letter-spacing:-.035em;}
.am-node.final strong {font-size:1.55rem;color:#146b5d;}
.am-node-index {display:inline-flex;align-items:center;justify-content:center;min-width:22px;height:22px;margin-right:7px;border-radius:6px;background:#e7f4ef;color:#168a7b;font-size:.64rem;font-weight:750;letter-spacing:.02em;}
.am-node.final .am-node-index {background:#168a7b;color:#fff;}
.am-flow-context {margin-top:7px;border-top:1px solid #e3ece8;padding-top:6px;}
.am-flow-context summary {font-size:.7rem;color:#5b747c;cursor:pointer;}
.am-flow-context summary:focus-visible {outline:2px solid #168a7b;outline-offset:3px;}
.am-flow-context .am-node-detail {margin-top:7px;}
.am-node .am-node-detail {font-size:.76rem; line-height:1.5; color:#607984; display:block; overflow-wrap:anywhere;}
.st-key-am_preparation_sample [data-testid="stMetric"], .st-key-am_preparation_reference [data-testid="stMetric"] {
 padding:14px 16px; border:1px solid #cde3d8; border-radius:13px; background:#eff8f3;
}
.st-key-am_workspace_tabs [role="tablist"] {gap:5px; border-bottom:1px solid #dbe4e6; overflow-x:auto;}
.st-key-am_workspace_tabs [role="tab"] {padding:10px 11px; height:auto; font-size:.87rem; white-space:nowrap; flex:0 0 auto;}
.st-key-am_workspace_tabs [role="tab"][aria-selected="true"] {background:#e8f3ef; color:#245c52; border-radius:8px 8px 0 0;}
@media(max-width:760px) {
 .am-status-grid {grid-template-columns:1fr; gap:8px;}
 .am-status {padding:13px 15px;}
 .am-heading {padding:16px; gap:12px;}
 .am-heading .am-icon {width:44px; height:44px;}
}

.am-section {display:block; margin:12px 0 14px; padding:0; border:1px solid #dce6e8; border-radius:13px; background:#fff; overflow:hidden;}
.am-section summary {list-style:none; cursor:pointer; display:flex; gap:12px; align-items:center; padding:13px 15px;}
.am-section summary::-webkit-details-marker {display:none;}
.am-section summary:hover {background:#f5faf8;}
.am-section summary:focus-visible {outline:2px solid #19796f;outline-offset:-3px;}
.am-section summary::after {content:"›";font-size:1.45rem;line-height:1;color:#67838c;margin-left:auto; flex:none;}
.am-section[open] summary::after {transform:rotate(90deg);}
.am-section .am-section-extra {margin:0;padding:12px 16px 14px 62px;border-top:1px solid #e5edeb;background:#f8fbf9;font-size:.85rem;line-height:1.65;}
.am-section-title {font-weight:650;display:block;color:#233b4b;line-height:1.4; font-size:.9rem;}
.st-key-am_test_catalog .stButton button {
 min-height:81px; padding:6px 5px; border:1px solid #dbe6ed; border-radius:12px; background:#fff; color:#203942; line-height:1.13; width:100%;
}
.st-key-am_test_catalog .stButton button > div,
.st-key-am_test_catalog .stButton button [data-has-shortcut] {flex-direction:column;gap:4px;align-items:center;min-width:0;}
.st-key-am_test_catalog button [data-testid="stIconMaterial"] {
 display:grid;place-items:center;width:30px;height:30px;border-radius:8px;
 background:var(--am-card-tint,#edf0f5);color:var(--am-card-ink,#4e5a69);font-size:21px;
}
.st-key-am_test_catalog button p {color:#203942;margin:0;font-size:.75rem;font-weight:650;line-height:1.15;overflow-wrap:anywhere;}
.st-key-am_test_catalog .stButton button:hover {background:#f6fafc;border-color:var(--am-card-ink,#4e5a69);}
.st-key-am_test_catalog .stButton button[data-testid="stBaseButton-primary"] {border-color:var(--am-card-ink,#4e5a69);background:var(--am-card-tint,#edf0f5);box-shadow:inset 0 -3px var(--am-card-ink,#4e5a69);}
.st-key-am_test_catalog .stButton button:focus-visible {outline:2px solid #19796f;outline-offset:2px;}
@media (hover:hover) {
 .am-node:hover {border-color:#b6d3ca; box-shadow:0 5px 16px #183d3a09;}
 .am-status:hover {border-color:#c1d8d1; box-shadow:0 5px 16px #183d3a08;}
 .st-key-am_test_catalog .stButton button:hover {transform:translateY(-2px); box-shadow:0 5px 12px #183d3a09;}
}
@media (prefers-reduced-motion:no-preference) {
 @keyframes am-enter {from {opacity:0; transform:translateY(7px);} to {opacity:1; transform:translateY(0);}}
 @keyframes am-path {from {transform:scaleY(0);} to {transform:scaleY(1);}}
 @keyframes am-signal {0% {opacity:0; transform:translateY(-4px);} 25% {opacity:.85;} 100% {opacity:0; transform:translateY(8px);}}
 .am-heading, .am-status, .am-node, .am-state-orbit {animation:am-enter 380ms cubic-bezier(.22,.7,.25,1) both;}
 .am-status:nth-child(2) {animation-delay:65ms;}
 .am-status:nth-child(3) {animation-delay:130ms;}
 .am-node {animation-delay:calc(var(--am-step,0) * 75ms);}
 .am-node:not(:last-child)::after {animation:am-path 260ms ease-out both; animation-delay:calc(var(--am-step,0) * 75ms + 150ms);}
 .am-node:not(:last-child)::before {animation:am-signal 430ms ease-out both; animation-delay:calc(var(--am-step,0) * 75ms + 210ms);}
 .am-node, .am-status, .am-section summary, .st-key-am_test_catalog .stButton button {transition:border-color 180ms ease, background 180ms ease, box-shadow 180ms ease, transform 180ms ease;}
 .am-section summary::after {transition:transform 180ms ease;}
}
@media (prefers-reduced-motion:reduce) {
 .am-heading, .am-status, .am-node, .am-state-orbit, .am-node::before, .am-node::after, .am-section summary, .am-section summary::after, .st-key-am_test_catalog .stButton button {animation:none!important; transition:none!important; transform:none!important;}
 .am-node:not(:last-child)::before {display:none;}
}
</style>
"""

SECTION_ART = {
    "workspace": '<path d="M8 3h8m-6 0v7l-5 8a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-8V3M8 15h8"/>',
    "product": '<path d="m3 8 9-5 9 5v9l-9 5-9-5zM3 8l9 5 9-5m-9 5v9"/>',
    "dose": '<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M8 7h8M8 11h2m4 0h2m-8 4h2m4 0h2"/>',
    "selection": '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="m8 12 3 3 5-6"/>',
    "method": '<path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6m-6 4h6"/>',
    "sample": '<path d="M10 3h4m-3 0v7l-5 9h12l-5-9V3M8 16h8"/>',
    "reference": '<rect x="7" y="8" width="10" height="13" rx="2"/><path d="M9 3h6v5H9zm1 11h4m-4 3h4"/>',
    "dilution": '<path d="m14 4 6 6m-8-4 6 6m-4-4-9 9-1 3 3-1 9-9M9 14l2 2"/>',
    "limit": '<path d="M12 3v18m-5 0h10M4 7h16M7 7l-4 8h8l-4-8zm10 0-4 8h8l-4-8z"/>',
    "export": '<path d="M5 13v7h14v-7M12 3v12m-4-4 4 4 4-4"/>',
}

def icon_html(name: str) -> str:
    artwork = SECTION_ART[name]
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="#285d6b" '
           f'stroke-width="1.7" stroke-linejoin="round" stroke-linecap="round">{artwork}</svg>')
    data = b64encode(svg.encode("utf-8")).decode("ascii")
    return f'<span class="am-icon" aria-hidden="true"><img src="data:image/svg+xml;base64,{data}" alt=""></span>'

def section_html(title: str, detail: str = "", *, icon: str = "method", action: str = "Show details", expanded: str = "") -> str:
    return (f'<details class="am-section"><summary aria-label="{escape(title)} · {escape(action)}">{icon_html(icon)}'
            f'<strong class="am-section-title">{escape(title)}</strong></summary>'
            f'<p class="am-section-extra">{escape(detail)}{" " if detail and expanded else ""}{escape(expanded)}</p></details>')

def status_html(recorded: int, total: int, evidence_reviewed: bool, experiment_reviewed: bool, applicability: str, lang: str) -> str:
    ko = lang == "ko"
    input_title = "입력 항목" if ko else "Input fields"
    count = f"{total}개 중 {recorded}개 기록" if ko else f"{recorded} of {total} recorded"
    angle = 360 * max(0, min(recorded / total, 1)) if total > 0 else 0
    cards = [f'<article class="am-status"><h4>{input_title}</h4><div class="am-status-content">'
             f'<span class="am-state-orbit am-input-orbit" style="--am-count-angle:{angle:.6g}deg" aria-hidden="true"><b>{recorded}</b></span>'
             f'<div><strong>{count}</strong><small>{"입력 기록 수 · 검토 상태와 별도" if ko else "Recorded fields · review tracked separately"}</small></div></div></article>']
    for title, icon, reviewed, detail in (
        (("근거 확인" if ko else "Source verification"), "method", evidence_reviewed, label(applicability, lang)),
        (("실험적 뒷받침" if ko else "Experimental support"), "workspace", experiment_reviewed,
         "QC 사용 승인 아님" if ko else "Not QC use approval"),
    ):
        state = "" if reviewed else " am-pending"
        cards.append(f'<article class="am-status{state}"><h4>{title}</h4><div class="am-status-content">'
                     f'<span class="am-state-orbit{" am-recorded" if reviewed else ""}" aria-hidden="true">{icon_html(icon)}</span>'
                     f'<div><strong>{escape(label("reviewed" if reviewed else "pending", lang))}</strong>'
                     f'<small>{escape(detail)}</small></div></div></article>')
    return '<div class="am-status-grid">' + ''.join(cards) + '</div>'

def missing_preparation(prep: dict[str, Any], product: dict[str, Any], reference: bool) -> list[str]:
    fields = ["amount", "basis_factor", "stock_ml"]
    if not reference:
        fields.append("extraction")
    if prep["correction_mode"] != "none":
        fields.append("potency")
    if prep["correction_mode"] == "dry":
        fields.append("water")
    missing = [field for field in fields if prep.get(field) is None]
    if prep["basis"] in {"product_mass", "product_volume"}:
        missing += [field for field in ("strength", "whole_unit") if product.get(field) is None]
    for step in prep.get("steps", []):
        missing += [field for field in ("aliquot_ml", "final_ml") if step.get(field) is None]
    return list(dict.fromkeys(missing))

def flow_html(prep: dict[str, Any], calc: dict[str, Any] | None, lang: str, *, include_final: bool = True) -> str:
    """No intermediate concentration is displayed until the core validates every step."""
    ko = lang == "ko"
    matrix = prep["basis"] == "whole_matrix"
    def word(en: str, kr: str) -> str:
        return kr if ko else en
    def fmt(value: Any, unit: str) -> str:
        return word("Unknown", "미확인") if value is None else f"{value:.12g} {unit}"
    original_detail = label(prep["basis"], lang)
    if calc:
        if matrix:
            original_detail += " · " + word("total matrix ", "전체 매트릭스 ") + fmt(calc["nominal_mg"], "mg")
        else:
            original_detail += " · " + word("nominal analyte ", "명목 분석대상 ") + fmt(calc["nominal_mg"], "mg") + " · " + word("corrected ", "보정 후 ") + fmt(calc["corrected_mg"], "mg")
    concentration_unit = word("µg matrix/mL", "µg 매트릭스/mL") if matrix else "µg/mL"
    nodes = [("limit", word("Original amount", "원래 채취량"), fmt(prep.get("amount"), prep["amount_unit"]), original_detail, False),
             ("reference", word("Stock solution", "원액"), fmt(prep.get("stock_ml"), "mL"),
              fmt(calc["stock_ug_ml"], concentration_unit) if calc else "", False)]
    for index, step in enumerate(prep.get("steps", []), 1):
        concentration = fmt(calc["steps"][index - 1]["concentration_ug_ml"], concentration_unit) if calc else ""
        volumes = f'{fmt(step.get("aliquot_ml"), "mL")} → {fmt(step.get("final_ml"), "mL")}'
        nodes.append(("dilution", word(f"Dilution {index}", f"희석 {index}"), volumes, concentration, False))
    if include_final:
        final_title = word("Whole-matrix concentration", "전체 매트릭스 농도") if matrix else word("Final concentration", "최종 농도")
        final_value = fmt(calc["matrix_g_ml"], "g/mL") if matrix and calc else fmt(calc["final_ug_ml"], "µg/mL") if calc else word("Not calculated", "계산 미완료")
        final_detail = word("Matrix basis · not analyte concentration", "매트릭스 기준 · 분석대상 농도와 별도") if matrix else word("Calculated · review separate", "계산값 · 검토 상태 별도")
        nodes.append(("selection", final_title, final_value, final_detail if calc else word("Complete missing inputs", "누락 입력 확인 필요"), True))
    items = []
    for index, (icon, title, value, detail, final) in enumerate(nodes):
        note = f'<span class="am-node-detail">{escape(detail)}</span>' if detail else ""
        if index == 0 and detail:
            note = (f'<details class="am-flow-context"><summary>{word("Calculation basis", "계산 기준")}</summary>'
                    + note + '</details>')
        items.append(f'<li class="am-node{" final" if final else ""}" style="--am-step:{index}">{icon_html(icon)}'
                     f'<div><small><span class="am-node-index">{index + 1:02}</span>{escape(title)}</small><strong>{escape(value)}</strong>{note}</div></li>')
    return '<ol class="am-flow" role="list">' + ''.join(items) + '</ol>'
