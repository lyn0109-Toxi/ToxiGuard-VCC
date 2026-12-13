"""Compact API/product navigation graphics and honest source-link motion.

The paths describe retained source references, not test equivalence, numerical
conformance or completed verification. Missing results and locators stay open.
"""
from __future__ import annotations

from html import escape
from base64 import b64encode

from ctd_comparison_board import is_planned as planned_record, verification_required as requires_verification, usable_source

BUILD = "compact-comparison-visuals-2026-12-13.2"

STYLE = """<style>
.vcc-pair,.vcc-evidence-flow{color:#244c52;margin:10px 0 16px}.vcc-pair-head{display:flex;align-items:center;gap:9px;margin:0 0 10px;font-size:.84rem;font-weight:650}.vcc-pair-head span{font-size:.62rem;font-weight:400;color:#7c8e91;margin-left:auto}.vcc-pair-grid{display:grid;grid-template-columns:1fr 1fr;gap:10px}.vcc-pair-cell{--entity:#4f9393;border:1px solid #dbe7e6;background:linear-gradient(135deg,#fff,#f5f9f8);border-radius:17px;padding:14px 17px;min-width:0}.vcc-pair-cell[data-entity=product]{--entity:#8b7caf;background:linear-gradient(135deg,#fff,#f8f6fb)}.vcc-pair-cell[data-empty=true]{background:#f8faf9;border-style:dashed}.vcc-pair-title{display:flex;align-items:center;gap:8px;color:var(--entity);font-size:.72rem}.vcc-pair-title img{width:23px;height:23px;stroke:currentColor;fill:none;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}.vcc-pair-numbers{display:grid;grid-template-columns:repeat(3,1fr);margin-top:11px;gap:8px}.vcc-pair-number{min-width:0;display:flex;align-items:center;gap:7px}.vcc-pair-number img{width:18px;height:18px;flex:none;stroke:#90a6a8;fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}.vcc-pair-number b{color:#355d65;font-size:1.3rem;font-weight:650;line-height:1.2;font-variant-numeric:tabular-nums}.vcc-pair-number small{display:block;color:#8a9a9d;font-size:.59rem;line-height:1.45}.vcc-pair-hold{display:inline-block;font-size:.59rem;color:#aa8250;background:#fffaf0;border:1px solid #eadfc8;border-radius:20px;padding:2px 7px;margin-top:9px}.vcc-pair-empty{font-size:.68rem;color:#8b9b9e;margin-top:12px}.vcc-pair-note{font-size:.61rem;color:#8a999c;margin:8px 0 0}
.vcc-pair-cell{padding:10px 14px}.vcc-pair-title img{width:19px;height:19px}.vcc-pair-criterion{font-size:.86rem;color:#355d65;font-weight:600;line-height:1.4;margin:8px 0 2px;overflow-wrap:anywhere}.vcc-pair-context{font-size:.57rem;color:#8b9da3;min-height:.8em;line-height:1.5}.vcc-pair-footprint{display:flex;gap:10px;margin-top:6px;align-items:center;flex-wrap:wrap}.vcc-pair-footprint span{font-size:.58rem;color:#84999f;display:flex;align-items:center;gap:4px}.vcc-pair-footprint img{width:13px;height:13px;stroke:currentColor;fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}.vcc-pair-footprint .vcc-pair-hold{margin:0;padding:0 5px;font-size:.55rem;color:#aa8250}.vcc-pair-head{margin-bottom:7px}.vcc-pair-empty{margin:9px 0 0}
.vcc-evidence-flow{--flow:#5f91a5;border:1px solid #dce7eb;background:linear-gradient(130deg,#fff,#f7fafb);border-radius:18px;padding:16px 18px 12px}.vcc-flow-head{display:flex;align-items:center;gap:8px;margin:0 0 14px;font-size:.73rem;color:#52727d}.vcc-flow-head small{margin-left:auto;font-size:.6rem;color:#91a0a5}.vcc-flow-stage{position:relative;padding-bottom:6px;min-height:110px}.vcc-flow-lines{position:absolute;width:100%;height:130px;top:0;left:0;overflow:visible}.vcc-flow-route{fill:none;stroke:var(--flow);stroke-width:1.7;vector-effect:non-scaling-stroke;opacity:.45}.vcc-flow-route.missing{stroke:#cbd6d9;stroke-dasharray:.018 .026;opacity:.75}.vcc-flow-route.hold{stroke:#b3915a;stroke-dasharray:.018 .026}.vcc-flow-route.bypass{stroke:#90a9b6;opacity:.7}.vcc-flow-packet{fill:var(--flow);opacity:0}.vcc-flow-nodes{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));position:relative;gap:3px}.vcc-flow-node{text-align:center;min-width:0}.vcc-flow-disc{width:48px;height:48px;border:1px solid #bed5df;background:#f2f8fa;border-radius:50%;display:grid;place-items:center;margin:0 auto 8px;color:#638da0;box-shadow:0 0 0 5px #fff}.vcc-flow-disc img{width:22px;height:22px;stroke:currentColor;fill:none;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}.vcc-flow-node[data-state=missing] .vcc-flow-disc{border:1px dashed #cad7db;background:#fafcfc;color:#b2c0c4}.vcc-flow-node[data-state=hold] .vcc-flow-disc{color:#b4915b;border-color:#deccaa;background:#fffcf5}.vcc-flow-node[data-state=planned] .vcc-flow-disc{color:#8f99af;border-color:#ced5e3;background:#f7f8fc}.vcc-flow-node b{font-size:.66rem;font-weight:600;color:#53717b;display:block;white-space:nowrap}.vcc-flow-node small{font-size:.61rem;line-height:1.5;color:#8b9ca2;display:block;margin-top:4px;overflow-wrap:anywhere}.vcc-flow-node[data-state=missing] small{color:#a4b2b7}.vcc-flow-node[data-state=hold] small{color:#aa8751}.vcc-flow-node[data-state=planned] small{color:#8792aa}.vcc-flow-subtle{font-size:.59rem;color:#8da0a7;text-align:right;margin-top:4px}.vcc-flow-bypass-note{color:#8299a2;font-size:.59rem;margin:0;text-align:center}
@keyframes vcc-flow-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}@keyframes vcc-flow-travel{0%{opacity:0;transform:translateX(var(--from))}16%{opacity:.85}84%{opacity:.85}100%{opacity:0;transform:translateX(var(--to))}}@keyframes vcc-flow-arrive{from{opacity:.35;transform:translateY(3px)}to{opacity:1;transform:translateY(0)}}
@media(prefers-reduced-motion:no-preference){.vcc-evidence-flow[data-animate=true] .vcc-flow-route.linked:not(.hold){stroke-dasharray:1;stroke-dashoffset:1;animation:vcc-flow-draw .7s ease-out both;animation-delay:var(--delay,0ms)}.vcc-evidence-flow[data-animate=true] .vcc-flow-packet{animation:vcc-flow-travel .8s ease-in-out 1 both;animation-delay:var(--delay,0ms)}.vcc-evidence-flow[data-animate=true] .vcc-flow-disc{animation:vcc-flow-arrive .3s ease-out both}}
.vcc-evidence-flow[data-animate=false] *,.vcc-pair[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.vcc-evidence-flow *,.vcc-pair *{animation:none!important;transition:none!important}}
@media(max-width:600px){.vcc-pair-cell{padding:12px}.vcc-pair-grid{gap:8px}.vcc-pair-numbers{gap:4px}.vcc-pair-number{gap:4px}.vcc-pair-number b{font-size:1.1rem}.vcc-pair-number img{display:none}.vcc-pair-head span{display:none}.vcc-evidence-flow{padding:14px 10px 10px}.vcc-flow-disc{width:39px;height:39px;box-shadow:0 0 0 4px #fff}.vcc-flow-disc img{width:19px;height:19px}.vcc-flow-node b{font-size:.6rem}.vcc-flow-node small{font-size:.58rem}.vcc-flow-lines{height:104px}.vcc-flow-head small{display:none}}
</style>"""

_ICONS = {
    "substance": '<path d="M9 3h6M10 3v7L5 18a2.5 2.5 0 0 0 2 4h10a2.5 2.5 0 0 0 2-4l-5-8V3M8 16h8"/>',
    "product": '<path d="M7 5a5 5 0 0 1 7 0l5 5a5 5 0 0 1-7 7l-5-5a5 5 0 0 1 0-7M9 7l8 8"/>',
    "test": '<path d="M8 3h8v4H8zM7 5H5v16h14V5h-3M8 12h8M8 16h5"/>',
    "criterion": '<path d="M4 8h16M4 16h16M7 5v6M17 13v6"/>',
    "result": '<path d="M4 19V5M4 19h16M7 15l4-6 4 3 5-7"/><circle cx="11" cy="9" r="1.3"/>',
    "source": '<path d="M13 3H6v18h13V9l-6-6v6h6M9 13h7M9 17h5"/>',
}


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _present(value):
    return value is not None and str(value).strip() != ""


def _integer(value):
    return max(0, value) if type(value) is int else 0


def _svg_image(svg, css_class=""):
    """Keep SVG geometry intact through Streamlit's HTML sanitiser."""
    encoded = b64encode(svg.encode("utf-8")).decode("ascii")
    return '<img class="' + escape(css_class, quote=True) + '" alt="" aria-hidden="true" src="data:image/svg+xml;base64,' + encoded + '"/>'


def _icon(key, tone="#638da0"):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="' + tone + '" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">' + _ICONS[key] + '</svg>'
    return _svg_image(svg, "vcc-compare-icon")


def _source_known(record):
    return usable_source(record)


def entity_comparison_html(row, lang="ko", *, animate=True):
    """Selected-family criteria, without merging source-scoped variants."""
    row = row if isinstance(row, dict) else {}
    cells = row.get("cells", {})
    panels = []
    for entity in ("substance", "product"):
        cell = cells.get(entity, {}) if isinstance(cells, dict) else {}
        count = _integer(cell.get("entry_count"))
        title = _t(lang, "원료 · API", "Substance · API") if entity == "substance" else _t(lang, "완제 · DP", "Product · DP")
        if count:
            variants = cell.get("criterion_variants", [])
            variant = variants[0] if isinstance(variants, list) and len(variants) == 1 and isinstance(variants[0], dict) else {}
            raw = str(variant.get("criterion", ""))
            declared_context = " · ".join(str(variant.get(k)) for k in ("unit", "basis") if _present(variant.get(k)))
            numeric = any(ch.isdigit() for ch in raw)
            numeric_context = not numeric or (all(_present(variant.get(k)) for k in ("unit", "basis")) and len(declared_context) <= 38 and "\n" not in declared_context)
            single = _integer(cell.get("variant_count")) == 1
            literal = single and 0 < len(raw) <= 64 and "\n" not in raw and numeric_context
            held_numeric = single and numeric and not numeric_context
            value = raw if literal else _t(lang, "기준 보기", "View criterion") if held_numeric else _t(lang, f"기준 {_integer(cell.get('variant_count'))}건", f"{_integer(cell.get('variant_count'))} criterion records") if _integer(cell.get("variant_count")) else _t(lang, "기준 미식별", "Criterion not identified")
            context = _t(lang, "단위·환산기준 확인", "Check unit / reporting basis") if held_numeric else declared_context if literal else _t(lang, "세부 자료에서 확인", "Inspect source variants")
            if len(context) > 38 and not held_numeric:
                context = _t(lang, "단위·환산 기준은 상세에서 확인", "Unit / basis in source detail")
            content = '<div class="vcc-pair-criterion">' + escape(value) + '</div><div class="vcc-pair-context">' + escape(context) + '</div><div class="vcc-pair-footprint">'
            content += '<span>' + _icon("result") + str(_integer(cell.get("result_count"))) + ' ' + _t(lang, "기재값", "stated") + '</span><span>' + _icon("source") + str(_integer(cell.get("evidence_count"))) + ' ' + _t(lang, "위치", "anchors") + '</span>'
            held = _integer(cell.get("unverified_count"))
            if held:
                content += '<span class="vcc-pair-hold">' + escape(_t(lang, f"대조 {held}", f"Verify {held}")) + '</span>'
            elif _integer(cell.get("planned_count")):
                planned = _integer(cell["planned_count"])
                content += '<span>' + escape(_t(lang, f"계획 {planned}", f"{planned} planned")) + '</span>'
            content += '</div>'
        else:
            content = '<p class="vcc-pair-empty">' + _t(lang, "현재 범위에서 미식별", "Not identified in this scope") + '</p>'
        panels.append('<div class="vcc-pair-cell" data-entity="' + entity + '" data-empty="' + str(not count).lower() + '"><div class="vcc-pair-title">' + _icon(entity, "#4f9393" if entity == "substance" else "#8b7caf") + '<span>' + title + '</span></div>' + content + '</div>')
    label = str(row.get("label_ko" if lang == "ko" else "label_en", ""))
    return STYLE + '<section class="vcc-pair" data-animate="' + str(bool(animate)).lower() + '"><div class="vcc-pair-head">' + escape(label) + '<span>' + _t(lang, '원문 기준 · 적용성 별도', 'Source criteria · applicability unassessed') + '</span></div><div class="vcc-pair-grid">' + ''.join(panels) + '</div></section>'



_FLOW_ASSET_STYLE = """svg{--flow:#5f91a5;overflow:visible}.vcc-flow-route{fill:none;stroke:var(--flow);stroke-width:1.7;vector-effect:non-scaling-stroke;opacity:.45}.vcc-flow-route.missing{stroke:#cbd6d9;stroke-dasharray:.018 .026;opacity:.75}.vcc-flow-route.hold{stroke:#b3915a;stroke-dasharray:.018 .026}.vcc-flow-route.bypass{stroke:#90a9b6;opacity:.7}.vcc-flow-packet{fill:var(--flow);opacity:0}
@keyframes vcc-flow-draw{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}@keyframes vcc-flow-travel{0%{opacity:0;transform:translateX(var(--from))}16%{opacity:.85}84%{opacity:.85}100%{opacity:0;transform:translateX(var(--to))}}
@media(prefers-reduced-motion:no-preference){svg[data-animate=true] .vcc-flow-route.linked:not(.hold){stroke-dasharray:1;stroke-dashoffset:1;animation:vcc-flow-draw .7s ease-out both;animation-delay:var(--delay,0ms)}svg[data-animate=true] .vcc-flow-packet{animation:vcc-flow-travel .8s ease-in-out 1 both;animation-delay:var(--delay,0ms)}}
svg[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){svg *{animation:none!important;transition:none!important}}
"""


def _flow_image(elements, animate):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="130" viewBox="0 0 800 130" preserveAspectRatio="none" data-animate="' + str(bool(animate)).lower() + '"><style>' + _FLOW_ASSET_STYLE + '</style>' + ''.join(elements) + '</svg>'
    return _svg_image(svg, "vcc-flow-lines")


def evidence_flow_html(cell, selected_entry, lang="ko", *, animate=True, selected_record=None):
    """Animate only retained connections for the exact selected source entry.

    If a particular record is selected, it must equal a retained member. A
    criterion-only row can link directly to its source while the result node
    stays disconnected. No locator creates no source edge.
    """
    cell = cell if isinstance(cell, dict) else {}
    entry = selected_entry if isinstance(selected_entry, dict) else {}
    membership = cell.get("entry_ids")
    valid = bool(entry) and (not isinstance(membership, list) or entry.get("id") in membership)
    retained = entry.get("records", []) if isinstance(entry.get("records"), list) else []
    records = retained if valid else []
    if selected_record is not None:
        records = [selected_record] if valid and isinstance(selected_record, dict) and any(selected_record == r for r in retained) else []
        valid = valid and bool(records)
    records = [r for r in records if isinstance(r, dict)]
    criterion = any(_present(r.get("criterion")) for r in records) or (valid and _present(entry.get("criterion")))
    observed = [r for r in records if _present(r.get("result")) and not planned_record(r)]
    planned = [r for r in records if planned_record(r)]
    anchored = [r for r in records if _source_known(r)]
    known = bool(anchored)
    # A mixed collection cannot imply that all results have usable provenance.
    all_anchored = bool(records) and len(anchored) == len(records)
    held = any(requires_verification(r) for r in records)
    result_known = bool(observed)
    criterion_source = known and criterion
    states = ["known" if valid else "missing", "hold" if criterion and held else "known" if criterion else "missing",
              "hold" if result_known and held else "known" if result_known else "planned" if planned else "missing",
              "hold" if known and (held or not all_anchored) else "known" if known else "missing"]
    test_label = str(entry.get("test", "")) if valid else ""
    value_label = _t(lang, f"{len(observed)}개 기재값", f"{len(observed)} stated") if observed else _t(lang, f"계획 {len(planned)}", f"{len(planned)} planned") if planned else _t(lang, "결과 미식별", "No result located")
    source_label = _t(lang, f"대조 필요 · {len(anchored)}곳", f"Verify · {len(anchored)} anchors") if known and held else _t(lang, f"일부 위치 · {len(anchored)}곳", f"Partial · {len(anchored)} anchors") if known and not all_anchored else _t(lang, f"{len(anchored)}개 위치", f"{len(anchored)} anchors") if known else _t(lang, "위치 미연결", "Locator unlinked")
    labels = [(_t(lang, "선택 항목", "Selected test"), _t(lang, "선택됨", "Selected") if valid else _t(lang, "항목 선택", "Select a test")),
              (_t(lang, "시험기준", "Criterion"), _t(lang, "원문 기재", "Source-stated") if criterion else _t(lang, "미식별", "Not identified")),
              (_t(lang, "기재 결과", "Reported value"), value_label),
              (_t(lang, "원문 근거", "Source evidence"), source_label)]
    # All straight paths are visible, but absent relationships stay dashed and
    # receive neither a connected-edge attribute nor a travelling packet.
    relations = [valid and criterion, valid and criterion and result_known, result_known and all_anchored]
    routes, packets = [], []
    for index, linked in enumerate(relations):
        left, right = 100 + 200 * index, 300 + 200 * index
        tone = "hold" if linked and held else "linked" if linked else "missing"
        routes.append(f'<path class="vcc-flow-route {tone}" data-connected="{str(bool(linked)).lower()}" pathLength="1" style="--delay:{index*120}ms" d="M{left} 27H{right}"/>')
        if linked and not held:
            packets.append(f'<circle class="vcc-flow-packet" r="2.6" cx="0" cy="27" style="--from:{left}px;--to:{right}px;--delay:{index*160+160}ms"/>')
    bypass = criterion_source and not result_known
    if bypass:
        routes.append('<path class="vcc-flow-route bypass ' + ('hold' if held else 'linked') + '" data-connected="true" data-route="criterion-source" pathLength="1" d="M300 27C300 130 700 130 700 27"/>')
    result_bypass = valid and not criterion and result_known
    if result_bypass:
        routes.append('<path class="vcc-flow-route bypass ' + ('hold' if held else 'linked') + '" data-connected="true" data-route="test-result" pathLength="1" d="M100 27C100 130 500 130 500 27"/>')
    names = ("test", "criterion", "result", "source")
    source_title = " · ".join(str(anchored[0].get(k, "")) for k in ("document_name", "location")) if len(anchored) == 1 else _t(lang, "보존한 원문 위치", "Retained source locators")
    titles = [test_label, str(entry.get("criterion", "")) if valid else "", "", source_title]
    nodes = ''.join('<div class="vcc-flow-node" data-state="' + state + '" title="' + escape(title[:2000], quote=True) + '"><div class="vcc-flow-disc">' + _icon(icon, {"missing": "#b2c0c4", "hold": "#b4915b", "planned": "#8f99af"}.get(state, "#638da0")) + '</div><b>' + escape(label) + '</b><small>' + escape(value) + '</small></div>' for icon, state, (label, value), title in zip(names, states, labels, titles))
    note = '<p class="vcc-flow-bypass-note">' + _t(lang, "기준의 원문 위치 연결", "Criterion linked to source") + '</p>' if bypass else '<p class="vcc-flow-bypass-note">' + _t(lang, "기재값의 원문 경로", "Reported-value source path") + '</p>' if result_bypass else ''
    return STYLE + '<section class="vcc-evidence-flow" data-animate="' + str(bool(animate)).lower() + '" data-selection-valid="' + str(bool(valid)).lower() + '" data-link-kind="source-navigation"><div class="vcc-flow-head">' + _t(lang, '근거 연결', 'Evidence link') + '<small>' + _t(lang, '기재값과 출처의 경로', 'Source-reference path') + '</small></div><div class="vcc-flow-stage">' + _flow_image(routes + packets, animate) + '<div class="vcc-flow-nodes">' + nodes + '</div></div>' + note + '<div class="vcc-flow-subtle">' + _t(lang, '실선: 보존한 연결 · 점선: 미연결·대조 대상', 'Solid: retained link · dashed: unlinked / verify') + '</div></section>'
