"""Interactive, bounded API/DP navigation. Uploaded text only uses textContent."""
from __future__ import annotations

import streamlit as st

CSS = """
.quality-board{font:13px/1.4 var(--st-font,sans-serif);color:#244a50;border:1px solid #dbe7e4;border-radius:19px;background:#fff;padding:14px 16px;box-sizing:border-box;width:100%}
.qb-head,.qb-row{display:grid;grid-template-columns:minmax(75px,1fr) minmax(90px,1.45fr) minmax(90px,1.45fr);gap:10px;align-items:center}
.qb-head{padding:0 0 9px;border-bottom:1px solid #e4eeeb}.qb-head small{color:#82938e;font-size:10px}.qb-head strong{font-size:13px;display:block}.qb-head .api{color:#238878}.qb-head .dp{color:#8972ae}
.qb-row{padding:4px 0;border-bottom:1px solid #f0f4f2}.qb-row:last-child{border-bottom:0}.qb-label{font-size:12px;font-weight:550;overflow-wrap:anywhere}.qb-cell{border:1px solid transparent;border-radius:10px;min-width:0;background:#f3f8f6;min-height:37px;padding:5px 9px;text-align:left;cursor:pointer;color:#2c6056;display:flex;gap:7px;justify-content:space-between;align-items:center;font:inherit;transition:background .18s,box-shadow .18s}
.qb-cell.dp{background:#f6f3fa;color:#7e699e}.qb-cell:hover,.qb-cell:focus-visible{outline:2px solid #7faeaa;outline-offset:1px;background:#eaf5ef}.qb-cell.dp:hover{background:#eee7f7}.qb-cell[aria-pressed=true]{border-color:currentColor;box-shadow:inset 3px 0 currentColor}.qb-cell:disabled{background:#fafcfc;color:#aab7b3;cursor:default}.qb-cell:disabled:hover{outline:0;background:#fafcfc}
.qb-limit{font-size:11px;font-weight:600;overflow-wrap:anywhere;max-width:62%}.qb-context{display:block;font-size:8px;font-weight:400;opacity:.75;margin-top:1px}.qb-marks{display:flex;gap:7px;white-space:nowrap;align-items:center}.qb-mark{display:inline-flex;align-items:center;gap:2px;opacity:.3;font-size:12px}.qb-mark.on{opacity:.92}.qb-mark sup{font-size:9px;font-weight:500}.qb-hold{width:5px;height:5px;border-radius:50%;background:#b38b47;flex:none}.qb-legend{display:flex;gap:13px;align-items:center;flex-wrap:wrap;font-size:10px;color:#7a8e87;padding-top:11px}.qb-legend b{font-weight:600;color:#486f63}.qb-unassigned{margin-top:7px;width:100%;border:1px dashed #d9c9aa;border-radius:9px;background:#fffaf2;color:#937443;font:inherit;font-size:11px;padding:7px;cursor:pointer}
@keyframes qb-choose{from{box-shadow:0 0 0 0 #7baa9b55}to{box-shadow:0 0 0 6px #7baa9b00}}
@media(prefers-reduced-motion:no-preference){.quality-board[data-motion=true] .qb-cell[aria-pressed=true]{animation:qb-choose .6s ease-out}}
@media(prefers-reduced-motion:reduce){.quality-board *{animation:none!important;transition:none!important}}.quality-board[data-motion=false] *{animation:none!important;transition:none!important}
@media(max-width:520px){.quality-board{padding:10px}.qb-head,.qb-row{gap:6px;grid-template-columns:70px minmax(78px,1fr) minmax(78px,1fr)}.qb-cell{padding:5px 6px}.qb-limit{font-size:10px}.qb-marks{gap:4px}.qb-mark sup{font-size:8px}.qb-label{font-size:11px}}
"""

JS = r"""
export default function(component) {
  const {data,parentElement,setStateValue}=component;
  const root=parentElement.querySelector('[data-board-root]');
  root.replaceChildren();
  const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=String(text);return e;};
  const ko=data.lang==='ko';
  const choose=cellId=>setStateValue('pick',{context:data.context,cell_id:cellId,selection_id:crypto.randomUUID()});
  const shell=make('section','quality-board');shell.dataset.motion=data.animate?'true':'false';shell.setAttribute('aria-label',ko?'원료와 완제 시험항목 비교':'Substance and product test comparison');
  const header=make('div','qb-head');header.append(make('small','',ko?'시험 영역':'TEST AREA'));
  ['substance','product'].forEach((entity,i)=>{const cell=make('div',i?'dp':'api');cell.append(make('strong','',i?(ko?'완제 · DP':'Product · DP'):(ko?'원료 · API':'Substance · API')));cell.append(make('small','',data.totals[entity]+(ko?'개 자료':' source entries')));header.append(cell);});shell.append(header);
  function button(cell,label) {
    const b=make('button','qb-cell '+(cell.entity==='product'?'dp':'api'));b.type='button';b.disabled=!cell.entries;b.dataset.cell=cell.id;b.setAttribute('aria-pressed',data.selected_cell===cell.id?'true':'false');
    b.setAttribute('aria-label',label+' · '+(cell.entity==='product'?(ko?'완제':'Product'):(ko?'원료':'Substance'))+' · '+cell.entries+(ko?'개 자료':' source entries'));
    b.title=cell.tooltip;const labelBox=make('span','qb-limit',cell.preview);if(cell.context_label)labelBox.append(make('small','qb-context',cell.context_label));b.append(labelBox);
    const marks=make('span','qb-marks');[['□',cell.criteria],['●',cell.results],['↗',cell.sources]].forEach(([symbol,n])=>{const mark=make('span','qb-mark'+(n?' on':''));mark.setAttribute('aria-hidden','true');mark.append(document.createTextNode(symbol));if(n)mark.append(make('sup','',n));marks.append(mark);});
    if(cell.held){const hold=make('i','qb-hold');hold.title=ko?'원문 확인 필요':'Source verification required';marks.append(hold);}b.append(marks);
    b.onclick=()=>{shell.querySelectorAll('.qb-cell').forEach(item=>item.setAttribute('aria-pressed','false'));b.setAttribute('aria-pressed','true');choose(cell.id);};
    return b;
  }
  data.rows.forEach(row=>{const line=make('div','qb-row');line.append(make('div','qb-label',row.label));line.append(button(row.cells.substance,row.label));line.append(button(row.cells.product,row.label));shell.append(line);});
  if(data.unassigned.entries){const un=make('button','qb-unassigned',(ko?'대상 확인':'Scope unassigned')+' · '+data.unassigned.entries+(ko?'개 자료':' entries'));un.type='button';un.onclick=()=>choose(data.unassigned.id);shell.append(un);}
  const legend=make('div','qb-legend');[["□",ko?'기준':'Criteria'],['●',ko?'기재 결과':'Results'],['↗',ko?'근거 위치':'Sources']].forEach(([icon,label])=>{const x=make('span','');x.append(make('b','',icon+' '));x.append(document.createTextNode(label));legend.append(x);});legend.append(make('span','',ko?'항목을 눌러 연결 보기':'Select a cell to follow its sources'));shell.append(legend);root.append(shell);
  return ()=>root.replaceChildren();
}
"""

def _board_renderer():
    # Re-register the same immutable definition when a new Streamlit runtime
    # starts (including AppTest). No upload changes the component code.
    return st.components.v2.component("vcc_quality_comparison", html='<div data-board-root></div>', css=CSS, js=JS)


def cell_payload(cell, lang="ko"):
    variants = cell.get("criterion_variants", [])
    candidates = {(str(v.get("criterion", "")), str(v.get("unit", "")), str(v.get("basis", "")), str(v.get("analyte", "")), str(v.get("strand", ""))) for v in variants if str(v.get("criterion", "")).strip()}
    preview = "—"
    display_context = ""
    if len(variants) == 1 and len(candidates) == 1:
        literal, unit, basis, _, _ = next(iter(candidates))
        context = " · ".join(v for v in (unit, basis) if v)
        numeric_context = not any(ch.isdigit() for ch in literal) or (unit and basis and len(context) <= 38)
        if len(literal) <= 32 and "\n" not in literal and numeric_context:
            preview = literal
            display_context = context
        else:
            preview = "기준 보기" if lang == "ko" else "View criterion"
        tooltip = literal + ("\n" + unit if unit else "") + (" · " + basis if basis else "")
    else:
        preview = (f"자료 {cell.get('entry_count', 0)}" if lang == "ko" else f"{cell.get('entry_count', 0)} entries") if cell.get("entry_count") else "—"
        tooltip = "기준·단위·환산 기준은 세부 근거에서 각각 확인하세요." if lang == "ko" else "Inspect each criterion, unit and reporting basis in its source."
    if cell.get("planned_count") and not cell.get("result_count"):
        preview = "계획자료" if lang == "ko" else "Planned"
        display_context = ""
    return {"id": cell["id"], "entity": cell.get("entity", "unassigned"), "entries": cell.get("entry_count", 0),
            "criteria": cell.get("criterion_count", 0), "results": cell.get("result_count", 0), "sources": cell.get("evidence_count", 0),
            "held": cell.get("unverified_count", 0), "planned": cell.get("planned_count", 0), "preview": preview, "context_label": display_context, "tooltip": tooltip}


def board_payload(board, context, lang="ko", *, selected_cell=None, animate=True):
    rows = [{"id": row["id"], "label": row["label_ko" if lang == "ko" else "label_en"],
             "cells": {entity: cell_payload(row["cells"][entity], lang) for entity in ("substance", "product")}} for row in board["rows"]]
    return {"rows": rows, "unassigned": cell_payload(board["unassigned"], lang), "lang": lang, "context": context,
            "selected_cell": selected_cell, "animate": bool(animate),
            "totals": {entity: sum(row["cells"][entity]["entries"] for row in rows) for entity in ("substance", "product")}}


def render_board(board, context, lang="ko", *, key, selected_cell=None, animate=True, on_pick=None):
    return _board_renderer()(data=board_payload(board, context, lang, selected_cell=selected_cell, animate=animate),
                  key=key, default={"pick": None}, on_pick_change=on_pick or (lambda: None), width="stretch", height="content")


def picked_cell(board, event, context):
    """Only current board IDs are accepted; frontend data never alters evidence."""
    if not isinstance(event, dict) or event.get("context") != context or not isinstance(event.get("cell_id"), str):
        return None
    from ctd_comparison_board import lookup_cell
    cell = lookup_cell(board, event["cell_id"])
    return cell if cell and cell.get("entry_ids") else None
