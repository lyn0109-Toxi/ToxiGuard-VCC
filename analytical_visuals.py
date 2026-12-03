"""Presentation-only process diagrams; calculation values come from the core."""
from html import escape
from typing import Any

from analytical_workspace import label

UI_BUILD = "analytical-design-2026-10-11-v3"

STYLE = """
<style>
:root {--vcc-ink:#203942; --vcc-muted:#61737b; --vcc-line:#dbe4e6; --vcc-accent:#315e70;}
[data-testid="stAppViewContainer"] {background:#f6f8f9;}
[data-testid="stSidebar"] {background:#edf2f4; border-right:1px solid #dbe4e6;}
.block-container {max-width:1260px; padding-top:3.8rem;}
.tg-app-hero {min-height:0!important; box-shadow:none!important; margin-bottom:8px!important; border-radius:14px!important;}
.tg-app-hero-inner {min-height:0!important; padding:18px 24px!important;}
.tg-app-hero h1 {font-size:1.35rem!important; line-height:1.3!important; margin:0!important; color:#fff!important;}
.tg-app-hero p {display:none;}
.tg-eyebrow {font-size:.65rem!important; letter-spacing:.09em; color:#b7d3de!important; margin-bottom:5px!important;}
.st-key-vcc_workflow button {white-space:normal; height:auto; min-height:40px; font-size:.8rem; line-height:1.35;}
.st-key-vcc_workflow {margin-bottom:8px;}
.am-heading {padding:10px 0 14px;}
.am-kicker {font-size:.7rem; font-weight:700; letter-spacing:.12em; color:#617b88; margin-bottom:7px;}
.am-heading h2 {font-size:clamp(1.65rem,2.5vw,2.1rem); line-height:1.25; letter-spacing:-.035em; color:var(--vcc-ink); margin:0 0 9px; padding:0;}
.am-heading p {font-size:.94rem; line-height:1.65; color:var(--vcc-muted); margin:0; max-width:780px;}
.am-legend {display:flex; flex-wrap:wrap; gap:8px; margin-top:14px;}
.am-tag {border:1px solid #d7e1e5; background:#fff; color:#526a75; border-radius:6px; padding:4px 9px; font-size:.72rem; line-height:1.5;}
.am-tag.source {background:#edf3f8; color:#355d7a;}
.am-tag.calc {background:#edf1f2; color:#304e59;}
.am-section {display:flex; gap:12px; align-items:flex-start; padding:17px 0 10px;}
.am-section b {display:grid; place-items:center; width:30px; height:30px; flex:0 0 30px; background:#e6eef2; color:#315e70; border-radius:8px; font-size:.76rem;}
.am-section h3 {font-size:1.15rem; line-height:1.45; padding:0; margin:0 0 3px; color:var(--vcc-ink);}
.am-section p {margin:0; font-size:.83rem; color:var(--vcc-muted); line-height:1.65;}
.am-status-grid {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; margin:8px 0 18px;}
.am-status {padding:14px 16px; border:1px solid var(--vcc-line); border-radius:10px; background:#fff; min-width:0;}
.am-status small {display:block; color:var(--vcc-muted); font-size:.73rem; margin-bottom:5px;}
.am-status strong {display:block; color:#365360; font-size:.9rem; line-height:1.5;}
.am-status span {display:block; color:var(--vcc-muted); font-size:.75rem; margin-top:4px; line-height:1.5;}
.am-missing {border-left:3px solid #b68a40; background:#fbf6ec; border-radius:0 8px 8px 0; padding:12px 15px; color:#6d532c; font-size:.85rem; line-height:1.65; margin:8px 0 15px; overflow-wrap:anywhere;}
.am-flow {display:flex; flex-direction:column; gap:14px; margin:8px 0 18px;}
.am-node {position:relative; min-width:0; border:1px solid var(--vcc-line); border-radius:10px; padding:11px 14px 11px 48px; background:#fff;}
.am-node:not(:last-child)::after {content:'↓'; position:absolute; right:50%; bottom:-17px; color:#6b8591; font-size:1rem; z-index:1;}
.am-node.final {border-color:#9bb2be; background:#edf3f6;}
.am-node svg {width:23px; height:23px; color:#587c8d; position:absolute; left:14px; top:17px;}
.am-node small {font-size:.72rem; color:#61737b; display:block; line-height:1.5;}
.am-node strong {display:block; font-size:.94rem; color:#203942; margin:4px 0; line-height:1.45; overflow-wrap:anywhere;}
.am-node span {font-size:.75rem; line-height:1.5; color:#61737b; display:block;}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#dbe4e6; border-radius:12px; background:#fff;}
[data-testid="stWidgetLabel"] p {font-size:.82rem; color:#415761;}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input {font-variant-numeric:tabular-nums;}
[data-testid="stMetricLabel"] p {font-size:.76rem; white-space:normal;}
[data-testid="stMetricValue"] {font-size:1.4rem; color:#294955; font-variant-numeric:tabular-nums;}
[data-testid="stTabs"] [role="tablist"] {gap:8px; border-bottom:1px solid #dbe4e6;}
[data-testid="stTabs"] [role="tab"] {padding:9px 12px; height:auto; font-size:.85rem;}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {background:#e8eff3; color:#294f62; border-radius:8px 8px 0 0;}
@media(max-width:760px) {
 .am-status-grid {grid-template-columns:1fr; gap:7px;}
 .am-status {padding:11px 13px;}
 .am-flow {flex-direction:column; gap:14px;}
 .am-node {flex:0 0 auto; padding:12px 14px 12px 48px;}
 .am-node svg {position:absolute; left:14px; top:17px;}
 .am-node:not(:last-child)::after {content:'↓'; top:auto; bottom:-17px; right:50%;}
 .am-heading h2 {font-size:1.55rem;}
 .tg-app-hero-inner {padding:14px 18px!important;}
 .st-key-vcc_workflow [data-testid="stHorizontalBlock"] {flex-wrap:wrap; gap:6px;}
 .st-key-vcc_workflow [data-testid="stColumn"] {min-width:calc(33.33% - 8px)!important; flex:1 1 30%!important; width:auto!important;}
 [data-testid="stTabs"] [role="tablist"] {overflow-x:auto;}
 [data-testid="stTabs"] [role="tab"] {white-space:nowrap; flex:0 0 auto;}
}

.am-heading .am-section {margin:0 0 8px;}
.am-section {display:block; margin:10px 0 12px; padding:0; border:1px solid #dbe6ed; border-radius:13px; background:#fff; overflow:hidden;}
.am-section summary {list-style:none; cursor:pointer; display:flex; gap:12px; align-items:center; padding:11px 14px;}
.am-section summary::-webkit-details-marker {display:none;}
.am-section summary:hover {background:#f0f7fa;}
.am-section summary:focus-visible {outline:2px solid #174b85;outline-offset:-3px;}
.am-section summary::after {content:"›";font-size:1.45rem;line-height:1;color:#496779;margin-left:auto; flex:none;}
.am-section[open] summary::after {transform:rotate(90deg);}
.am-section b {width:37px;height:37px;flex:0 0 37px;background:#e8f1fb;color:#1e5483;}
.am-section b svg {width:23px;height:23px;}
.am-section .am-section-extra {margin:0;padding:9px 15px 12px 63px;border-top:1px solid #e3ebf1;background:#f7fafc;font-size:.85rem;line-height:1.5;}
.am-section-title {font-weight:760;display:block;color:#203942;line-height:1.28;}
.am-heading .am-section-title {font-size:clamp(1.25rem,2.25vw,1.8rem);}
.am-section-summary-note {display:block;color:#61737b;font-size:.76rem;margin-top:4px;}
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
.st-key-am_test_catalog .stButton button:focus-visible {outline:2px solid #174b85;outline-offset:2px;}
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
    "limit": '<path d="M12 3v18m-5 0h10M4 7h16M7 7l-4 8h8l-4-8zm10 0-4 8h8l-4-8z"/>',
    "export": '<path d="M5 13v7h14v-7M12 3v12m-4-4 4 4 4-4"/>',
}

def section_html(number: str, title: str, detail: str = "", *, icon: str = "method", action: str = "Show details", expanded: str = "") -> str:
    artwork = SECTION_ART.get(icon, SECTION_ART["method"])
    svg = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linejoin="round" stroke-linecap="round">' + artwork + '</svg>'
    return (f'<details class="am-section"><summary><b aria-hidden="true">{svg}</b><span>'
            f'<strong class="am-section-title">{escape(title)}</strong>'
            f'<span class="am-section-summary-note">{escape(number)} · {escape(action)}</span></span></summary>'
            f'<p class="am-section-extra">{escape(detail)}{" " if detail and expanded else ""}{escape(expanded)}</p></details>')

def status_html(items: list[tuple[str, str, str]]) -> str:
    return '<div class="am-status-grid">' + ''.join(f'<article class="am-status"><small>{escape(title)}</small><strong>{escape(value)}</strong><span>{escape(detail)}</span></article>' for title, value, detail in items) + '</div>'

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

def flow_html(prep: dict[str, Any], calc: dict[str, Any] | None, lang: str) -> str:
    """No intermediate concentration is displayed until the core validates every step."""
    ko = lang == "ko"
    matrix = prep["basis"] == "whole_matrix"
    def word(en: str, kr: str) -> str:
        return kr if ko else en
    def fmt(value: Any, unit: str) -> str:
        return word("Unknown", "미확인") if value is None else f"{value:.12g} {unit}"
    flask = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3M8 15h8"/></svg>'
    original_detail = label(prep["basis"], lang)
    if calc:
        if matrix:
            original_detail += " · " + word("total matrix ", "전체 매트릭스 ") + fmt(calc["nominal_mg"], "mg")
        else:
            original_detail += " · " + word("nominal analyte ", "명목 분석대상 ") + fmt(calc["nominal_mg"], "mg") + " · " + word("corrected ", "보정 후 ") + fmt(calc["corrected_mg"], "mg")
    concentration_unit = word("µg matrix/mL", "µg 매트릭스/mL") if matrix else "µg/mL"
    nodes = [(word("Original amount", "원래 채취량"), fmt(prep.get("amount"), prep["amount_unit"]), original_detail, False),
             (word("Stock solution", "원액"), fmt(prep.get("stock_ml"), "mL"), fmt(calc["stock_ug_ml"], concentration_unit) if calc else word("Concentration pending", "농도 계산 대기"), False)]
    for index, step in enumerate(prep.get("steps", []), 1):
        concentration = calc["steps"][index-1]["concentration_ug_ml"] if calc else None
        nodes.append((word(f"Dilution {index}", f"희석 {index}"), f'{fmt(step.get("aliquot_ml"), "mL")} → {fmt(step.get("final_ml"), "mL")}', fmt(concentration, concentration_unit) if calc else word("Concentration pending", "농도 계산 대기"), False))
    final_title = word("Whole-matrix concentration", "전체 매트릭스 농도") if matrix else word("Final concentration", "최종 농도")
    final_value = fmt(calc["matrix_g_ml"], "g/mL") if matrix and calc else fmt(calc["final_ug_ml"], "µg/mL") if calc else word("Not calculated", "계산 미완료")
    final_detail = word("Matrix basis · not analyte concentration", "매트릭스 기준 · 분석대상 농도와 별도") if matrix else word("Calculated · review separate", "계산값 · 검토 상태 별도")
    nodes.append((final_title, final_value, final_detail if calc else word("Complete missing inputs", "누락 입력 확인 필요"), True))
    return '<div class="am-flow">' + ''.join(f'<article class="am-node{" final" if final else ""}">{flask}<small>{escape(title)}</small><strong>{escape(value)}</strong><span>{escape(detail)}</span></article>' for title, value, detail, final in nodes) + '</div>'
