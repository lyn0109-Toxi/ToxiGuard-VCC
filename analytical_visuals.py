"""Presentation-only process diagrams; calculation values come from the core."""
from base64 import b64encode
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
.am-heading {display:flex; align-items:center; gap:14px; padding:16px 18px; border:1px solid #d6e7e3;
             border-radius:12px; background:linear-gradient(115deg,#ecf6f3,#f9fcfb 72%);}
.am-heading h2 {font-size:clamp(1.4rem,2.5vw,1.82rem); line-height:1.25; color:var(--vcc-ink); margin:0 0 4px; padding:0;}
.am-heading p {font-size:.86rem; line-height:1.55; color:#455f68; margin:0;}
.am-icon {display:inline-grid; place-items:center; flex:none; width:32px; height:32px; border-radius:9px; background:#e3f0ee;}
.am-icon img {width:21px; height:21px;}
.am-heading .am-icon {width:48px; height:48px; border:1px solid #d2e7e1;}
.am-heading .am-icon img {width:28px; height:28px;}
.am-section p {margin:0; font-size:.83rem; color:var(--vcc-muted); line-height:1.65;}
.am-status-grid {display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; margin:8px 0 18px;}
.am-status {padding:12px 14px; border:1px solid var(--vcc-line); border-top:2px solid #599189;
            border-radius:11px; background:#fff; min-width:0;}
.am-status.am-pending {border-top-color:#b68a40;}
.am-status.am-pending .am-icon {background:#fbf1df;}
.am-status h4 {display:flex; align-items:center; gap:8px; color:#365360; font-size:.82rem; margin:0 0 7px; padding:0;}
.am-status strong {display:block; color:var(--vcc-ink); font-size:.99rem; line-height:1.4; font-variant-numeric:tabular-nums;}
.am-status small {display:block; color:var(--vcc-muted); font-size:.76rem; margin-top:4px; line-height:1.45;}
.am-status progress {appearance:none; display:block; width:100%; height:6px; margin:9px 0 5px;
                      border:0; border-radius:20px; overflow:hidden; background:#e8f0ef; color:#398378;}
.am-status progress::-webkit-progress-bar {background:#e8f0ef;}
.am-status progress::-webkit-progress-value {background:#398378;}
.am-status progress::-moz-progress-bar {background:#398378;}
.am-facts {display:flex; flex-wrap:wrap; gap:6px; margin:3px 0 8px;}
.am-fact {padding:4px 8px; border:1px solid #dae6e4; border-radius:6px; color:#365360; background:#f5faf9; font-size:.75rem; line-height:1.4;}
.am-fact.am-pending {border-color:#ebd9b9; background:#fbf3e5; color:#684f25;}
.am-missing {border-left:3px solid #b68a40; background:#fbf6ec; border-radius:0 8px 8px 0; padding:12px 15px; color:#6d532c; font-size:.85rem; line-height:1.65; margin:8px 0 15px; overflow-wrap:anywhere;}
[data-testid="stMarkdownContainer"] ol.am-flow {display:grid; gap:9px; padding:0; margin:6px 0 13px; list-style:none;}
.am-node {position:relative; display:grid; grid-template-columns:auto minmax(0,1fr); align-items:center;
          gap:9px; min-width:0; margin:0; border:1px solid var(--vcc-line); border-radius:9px; padding:8px 10px; background:#fff;}
.am-node:not(:last-child)::after {content:''; position:absolute; left:25px; bottom:-10px; height:9px; border-left:2px solid #9fbfb9;}
.am-node.final {border-color:#aac8c0; background:#edf7f4;}
.am-node small {font-size:.76rem; color:#526970; display:block; line-height:1.35;}
.am-node strong {display:block; font-size:.92rem; color:#203942; margin:1px 0; line-height:1.35; overflow-wrap:anywhere;}
.am-node .am-node-detail {font-size:.76rem; line-height:1.4; color:#526970; display:block; overflow-wrap:anywhere;}
.st-key-am_preparation_sample [data-testid="stMetric"], .st-key-am_preparation_reference [data-testid="stMetric"] {
 padding:10px 12px; border:1px solid #cdE3dc; border-radius:10px; background:#eef7f3;
}
[data-testid="stVerticalBlockBorderWrapper"] {border-color:#dbe4e6; border-radius:12px; background:#fff;}
[data-testid="stWidgetLabel"] p {font-size:.82rem; color:#415761;}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input {font-variant-numeric:tabular-nums;}
[data-testid="stMetricLabel"] p {font-size:.76rem; white-space:normal;}
[data-testid="stMetricValue"] {font-size:1.4rem; color:#294955; font-variant-numeric:tabular-nums;}
.st-key-am_workspace_tabs [role="tablist"] {gap:5px; border-bottom:1px solid #dbe4e6; overflow-x:auto;}
.st-key-am_workspace_tabs [role="tab"] {padding:10px 11px; height:auto; font-size:.87rem; white-space:nowrap; flex:0 0 auto;}
.st-key-am_workspace_tabs [role="tab"][aria-selected="true"] {background:#e8f3ef; color:#245c52; border-radius:8px 8px 0 0;}
@media(max-width:760px) {
 .am-status-grid {grid-template-columns:1fr; gap:7px;}
 .am-status {padding:11px 13px;}
 .tg-app-hero-inner {padding:14px 18px!important;}
 .st-key-vcc_workflow [data-testid="stHorizontalBlock"] {flex-wrap:wrap; gap:6px;}
 .st-key-vcc_workflow [data-testid="stColumn"] {min-width:calc(33.33% - 8px)!important; flex:1 1 30%!important; width:auto!important;}
}

.am-section {display:block; margin:10px 0 12px; padding:0; border:1px solid #dbe6ed; border-radius:13px; background:#fff; overflow:hidden;}
.am-section summary {list-style:none; cursor:pointer; display:flex; gap:12px; align-items:center; padding:11px 14px;}
.am-section summary::-webkit-details-marker {display:none;}
.am-section summary:hover {background:#f0f7fa;}
.am-section summary:focus-visible {outline:2px solid #174b85;outline-offset:-3px;}
.am-section summary::after {content:"›";font-size:1.45rem;line-height:1;color:#496779;margin-left:auto; flex:none;}
.am-section[open] summary::after {transform:rotate(90deg);}
.am-section .am-section-extra {margin:0;padding:9px 15px 12px 63px;border-top:1px solid #e3ebf1;background:#f7fafc;font-size:.85rem;line-height:1.5;}
.am-section-title {font-weight:760;display:block;color:#203942;line-height:1.28;}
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
    cards = [f'<article class="am-status"><h4>{icon_html("selection")}{input_title}</h4><strong>{count}</strong>'
             f'<progress value="{recorded}" max="{total}" aria-hidden="true"></progress></article>']
    for title, icon, reviewed, detail in (
        (("근거 확인" if ko else "Source verification"), "method", evidence_reviewed, label(applicability, lang)),
        (("실험적 뒷받침" if ko else "Experimental support"), "workspace", experiment_reviewed,
         "QC 사용 승인 아님" if ko else "Not QC use approval"),
    ):
        state = "" if reviewed else " am-pending"
        cards.append(f'<article class="am-status{state}"><h4>{icon_html(icon)}{title}</h4>'
                     f'<strong>{escape(label("reviewed" if reviewed else "pending", lang))}</strong>'
                     f'<small>{escape(detail)}</small></article>')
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
    for icon, title, value, detail, final in nodes:
        note = f'<span class="am-node-detail">{escape(detail)}</span>' if detail else ""
        items.append(f'<li class="am-node{" final" if final else ""}">{icon_html(icon)}'
                     f'<div><small>{escape(title)}</small><strong>{escape(value)}</strong>{note}</div></li>')
    return '<ol class="am-flow" role="list">' + ''.join(items) + '</ol>'
