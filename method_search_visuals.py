"""Source-scoped method lookup graphics; display does not establish applicability.

Only retained document text is shown. Blank procedures never acquire settings
from an API, another source or a numeric acceptance criterion.
"""
from __future__ import annotations

from base64 import b64encode
from html import escape
import re
from urllib.parse import urlsplit

from analytical_workspace import CATALOG

BUILD = "method-search-visuals-2026-12-13.1"

STYLE = '''<style>
.msv-matrix,.msv-settings,.msv-identity{color:#28545a;font-family:inherit;box-sizing:border-box}.msv-matrix{border:1px solid #dce8e4;background:#fff;border-radius:18px;padding:13px 16px;margin:7px 0 14px}.msv-row{display:grid;grid-template-columns:minmax(80px,.82fr) minmax(105px,1.4fr) minmax(105px,1.4fr);gap:9px;align-items:center;border-bottom:1px solid #eef3f0;padding:6px 0}.msv-row:last-of-type{border-bottom:0}.msv-row.msv-head{padding:0 0 10px;border-bottom:1px solid #e0eae6}.msv-head strong{font-size:.77rem;display:block}.msv-head small{display:block;font-size:.61rem;font-weight:400;color:#7e9390;overflow-wrap:anywhere;margin-top:3px}.msv-head .api{color:#368c7c}.msv-head .dp{color:#8a75a7}.msv-test{font-size:.74rem;font-weight:550;overflow-wrap:anywhere}.msv-cell{border-radius:10px;background:#f0f8f4;padding:8px 11px;min-width:0}.msv-cell.dp{background:#f5f1fa}.msv-cell.empty{background:#f8faf9;color:#94a6a1}.msv-value{font-size:.78rem;font-weight:600;line-height:1.5;overflow-wrap:anywhere}.msv-context{font-size:.61rem;color:#7e9490;margin-top:3px;overflow-wrap:anywhere}.msv-coverage{font-size:.59rem;display:flex;gap:8px;flex-wrap:wrap;color:#7a928b;margin-top:5px}.msv-coverage span{display:inline-flex;align-items:center;gap:3px}.msv-coverage i{width:4px;height:4px;border-radius:50%;background:#449a84}.msv-coverage i.open{background:#c9d6d1}.msv-foot{font-size:.61rem;color:#81958f;margin:10px 0 0;line-height:1.6}.msv-record{border-top:1px dashed #d8e5df;margin-top:7px;padding-top:6px}.msv-record small{font-size:.59rem;color:#8c9b94;display:block;overflow-wrap:anywhere}.msv-settings{border:1px solid #dce7e9;background:linear-gradient(135deg,#fff,#f5f9fa);border-radius:18px;padding:15px 17px 12px;margin:8px 0 14px}.msv-setting-head{font-size:.8rem;font-weight:650;display:flex;gap:9px;align-items:baseline;justify-content:space-between;margin-bottom:12px}.msv-setting-head small{font-size:.59rem;color:#8a9da0;font-weight:400}.msv-route{position:relative;padding-top:4px}.msv-route-asset{position:absolute;width:100%;height:106px;left:0;top:0;pointer-events:none}.msv-nodes{position:relative;display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:4px}.msv-node{text-align:center;min-width:0}.msv-disc{height:36px;width:36px;display:grid;place-items:center;margin:0 auto 8px;border:1px solid #bcd7d8;border-radius:50%;background:#f0f8f8;box-shadow:0 0 0 4px #fff;color:#588b91;font-size:16px}.msv-node[data-known=false] .msv-disc{border-style:dashed;border-color:#d0dcda;background:#fbfcfc;color:#a3b5af}.msv-node b{font-size:.66rem;font-weight:550;display:block;overflow-wrap:anywhere}.msv-node small{font-size:.57rem;color:#8ba09a;display:block;line-height:1.6;margin-top:3px;overflow-wrap:anywhere}.msv-setting-values{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:16px}.msv-setting-value{border:1px solid #e1ebe8;background:#fff;border-radius:11px;padding:10px 12px;min-width:0}.msv-setting-value small{font-size:.6rem;color:#849b93;display:block;margin-bottom:5px}.msv-setting-value p{font-size:.75rem;margin:0;line-height:1.6;color:#416a66;overflow-wrap:anywhere}.msv-setting-value.missing{border-style:dashed;background:#fbfcfc}.msv-facts{display:flex;gap:6px;flex-wrap:wrap;margin-top:10px}.msv-facts span{font-size:.66rem;color:#628b81;background:#eef6f1;border:1px solid #dce9e2;border-radius:8px;padding:5px 8px;overflow-wrap:anywhere}.msv-identity{display:flex;gap:7px;align-items:center;flex-wrap:wrap;margin:4px 0 12px;font-size:.73rem}.msv-identity span{background:#f3f7f5;border:1px solid #dfe8e3;border-radius:10px;padding:6px 10px;overflow-wrap:anywhere}.msv-identity i{font-style:normal;color:#93aaa0}.msv-identity span:last-child{background:#edf6f2;color:#3d8e78}
.msv-identity[data-connected=false] span:last-child{border-style:dashed;background:#f7f9f8;color:#8c9e96}
.msv-matrix{max-height:450px;overflow-y:auto}.msv-matrix .msv-head{position:sticky;top:-13px;background:#fff;z-index:1}
@media(max-width:600px){.msv-matrix{padding:10px}.msv-row{grid-template-columns:76px minmax(85px,1fr) minmax(85px,1fr);gap:5px}.msv-cell{padding:7px}.msv-value{font-size:.7rem}.msv-context{font-size:.55rem}.msv-node b{font-size:.59rem}.msv-node small{font-size:.52rem}.msv-disc{width:29px;height:29px;font-size:13px}.msv-setting-values{grid-template-columns:1fr}.msv-settings{padding:12px}.msv-setting-head{font-size:.75rem}}
@media(prefers-reduced-motion:reduce){.msv-matrix *,.msv-settings *,.msv-identity *{animation:none!important;transition:none!important}}
</style>'''

SVG_STYLE = '''.route{fill:none;stroke:#7fa9a8;stroke-width:1.4;opacity:.7}.route.open{stroke:#c9d6d1;stroke-dasharray:4 5}.packet{fill:#5d9e91;opacity:0}.source-branch{fill:none;stroke:#a9bfbc;stroke-width:1.2}.source-branch.open{stroke:#d5dfdb;stroke-dasharray:4 5}
@keyframes msv-packet{0%{offset-distance:0%;opacity:0}15%,80%{opacity:.8}100%{offset-distance:100%;opacity:0}}
@media(prefers-reduced-motion:no-preference){svg[data-animate=true] .packet{animation:msv-packet 1.1s ease-out 1 both;animation-delay:var(--delay,0s)}}
svg[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){svg *{animation:none!important;transition:none!important}}
'''

_BASES = {
    "dried_basis": ("건조물 기준", "Dried basis"),
    "label_claim": ("표시량 기준", "Label claim"),
    "label_claim_per_active": ("각 성분 표시량 기준", "Label claim per active"),
    "monograph_external_reference_ratio": ("각조 표준액 대비", "Monograph reference ratio"),
    "loss_on_drying_mass_fraction": ("건조감량 질량비", "Loss-on-drying mass fraction"),
}


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _text(value):
    return "" if value is None else str(value)


def _has(value):
    return bool(_text(value).strip())


def _basis(value, lang):
    raw = _text(value).strip()
    if raw.casefold() in {"", "unknown", "unspecified", "unconfirmed", "not stated", "reporting basis unconfirmed", "미확인"}:
        return ""
    return _BASES[raw][0 if lang == "ko" else 1] if raw in _BASES else raw


def _method(reference, key):
    tests = reference.get("tests", {}) if isinstance(reference, dict) else {}
    value = tests.get(key, {}) if isinstance(tests, dict) else {}
    return value if isinstance(value, dict) else {}


def _fields(method):
    value = method.get("fields", {})
    return value if isinstance(value, dict) else {}


def _source_known(method):
    for source in method.get("provenance", []):
        if not isinstance(source, dict):
            continue
        try:
            url = urlsplit(_text(source.get("source_url")))
        except ValueError:
            continue
        if url.scheme in {"https", "http"} and url.netloc and any(_has(source.get(k)) for k in ("location", "identifier")):
            return True
    return False


def _title(key, lang):
    return CATALOG.get(key, (key, key))[1 if lang == "ko" else 0]


def _cell(references, key, entity, lang):
    records = [(ref, _method(ref, key)) for ref in references if ref.get("material_type") == entity and _method(ref, key)]
    kind = "api" if entity == "api" else "dp"
    if not records:
        return '<div class="msv-cell '+kind+' empty"><span class="msv-value">—</span><div class="msv-context">'+_t(lang, "이 각조에 수록된 자료 없음", "Not retained in this source")+'</div></div>'
    body = []
    for ref, method in records:
        fields = _fields(method)
        criterion = _text(fields.get("specification")).strip()
        unit, basis = _text(method.get("unit")).strip(), _basis(method.get("basis"), lang)
        numeric = any(ch.isdigit() for ch in criterion)
        context = " · ".join(s for s in (unit, basis) if s)
        can_show = bool(criterion) and len(criterion) <= 80 and "\n" not in criterion and (not numeric or bool(unit and basis)) and len(context) <= 75
        value = criterion if can_show else _t(lang, "기준 보기", "View criterion") if criterion else _t(lang, "방법 근거", "Procedure reference") if _has(fields.get("procedure")) else "—"
        detail = context if can_show else _t(lang, "원문 기준·단위·환산기준 확인", "Inspect criterion, unit and reporting basis") if criterion else ""
        marks = []
        for known, title in ((_has(criterion), _t(lang, "기준", "Criterion")), (_has(fields.get("procedure")), _t(lang, "방법", "Procedure")), (_source_known(method), _t(lang, "근거", "Source"))):
            marks.append('<span><i'+('' if known else ' class="open"')+'></i>'+title+'</span>')
        label = '<small>'+escape(_text(ref.get("name")))+' · '+escape(_text(ref.get("market")))+'</small>' if len(records) > 1 else ''
        body.append('<div class="'+('msv-record' if body else 'msv-record-first')+'" data-reference="'+escape(_text(ref.get("id")), quote=True)+'">'+label+'<div class="msv-value">'+escape(value)+'</div><div class="msv-context">'+escape(detail)+'</div><div class="msv-coverage">'+''.join(marks)+'</div></div>')
    return '<div class="msv-cell '+kind+'">'+''.join(body)+'</div>'


def criteria_matrix_html(references, lang="ko", *, animate=True, planning_keys=()):
    """Compare each retained source's literal criterion without equating bases."""
    references = [ref for ref in references if isinstance(ref, dict)]
    keys = list(dict.fromkeys(key for ref in references for key in ref.get("tests", {})))
    keys += [key for key in planning_keys if key in CATALOG and key not in keys]
    headings = ['<div class="msv-test">'+_t(lang, "시험항목", "Test")+'</div>']
    for entity, title, cls in (("api", _t(lang, "원료 · API", "Substance · API"), "api"), ("finished_product", _t(lang, "완제 · DP", "Product · DP"), "dp")):
        refs = [ref for ref in references if ref.get("material_type") == entity]
        names = " / ".join(" · ".join(s for s in (_text(ref.get("name")), _text(ref.get("market"))) if s) for ref in refs)
        headings.append('<div class="'+cls+'"><strong>'+title+'</strong><small>'+escape(names or _t(lang, "연결 자료 없음", "No linked source"))+'</small></div>')
    rows = ['<div class="msv-row msv-head">'+''.join(headings)+'</div>']
    for key in keys:
        pending = '<small class="msv-context">'+_t(lang,"근거 대기","Source pending")+'</small>' if key in planning_keys else ''
        rows.append('<div class="msv-row" data-test="'+escape(_text(key), quote=True)+'"><div class="msv-test">'+escape(_title(key, lang))+pending+'</div>'+_cell(references,key,"api",lang)+_cell(references,key,"finished_product",lang)+'</div>')
    empty = '<p class="msv-foot">'+_t(lang, "연결된 시험 원문을 선택하면 기준과 조건이 표시됩니다.", "Select a linked analytical source to view criteria and conditions.")+'</p>' if not keys else ''
    foot = _t(lang, "● 문서 수록 여부 · 원료와 완제의 기준·단위·환산기준은 각각 유지합니다.", "● Document coverage · substance and product limits, units and reporting bases remain distinct.")
    return STYLE+'<section class="msv-matrix" aria-label="'+_t(lang,"원료 완제 기준 비교표","Substance and product criteria matrix")+'" data-animate="'+str(bool(animate)).lower()+'">'+''.join(rows)+empty+'<p class="msv-foot">'+foot+'</p></section>'


def connection_html(query, ingredient_names, lang="ko", *, animate=True, scopes=None):
    names = list(dict.fromkeys(_text(name).strip() for name in ingredient_names if _has(name)))
    destination = " / ".join(names) or _t(lang, "성분 연결 확인", "Confirm ingredient identity")
    scopes = {"api", "finished_product"} if scopes is None else set(scopes).intersection({"api", "finished_product"})
    linked = bool(scopes)
    if scopes == {"api", "finished_product"}:
        target = _t(lang, "원료·완제 참고 각조", "Substance / product monographs")
    elif scopes == {"api"}:
        target = _t(lang, "원료 참고 각조", "Substance monographs")
    elif scopes == {"finished_product"}:
        target = _t(lang, "완제 참고 각조", "Product monographs")
    else:
        target = _t(lang, "시험 근거 확인", "Confirm analytical evidence")
    arrow = "→" if linked else "···"
    return STYLE+'<div class="msv-identity" data-connected="'+str(linked).lower()+'" data-animate="'+str(bool(animate and linked)).lower()+'" aria-label="'+_t(lang,"검색어 성분 약전 연결","Search ingredient and monograph connection")+'"><span>'+escape(_text(query))+'</span><i aria-hidden="true">'+arrow+'</i><span>'+escape(destination)+'</span><i aria-hidden="true">'+arrow+'</i><span>'+target+'</span></div>'


lookup_path_html = connection_html


def _route_asset(known, source_known, lang, animate):
    # Nodes 0..4: test, criterion, procedure, preparation/SST, source.
    routes = []
    for i in range(4):
        x1, x2 = 70 + i*140, 70 + (i+1)*140
        connected = bool(known[i] and known[i+1])
        path = f"M{x1} 24H{x2}"
        routes.append('<path class="route'+('' if connected else ' open')+'" d="'+path+'" data-connected="'+str(connected).lower()+'"/>')
        if connected:
            routes.append('<circle class="packet" r="2.5" style="offset-path:path(\''+path+'\');--delay:'+str(i*.18)+'s"/>')
    # Documentary provenance belongs to the individual populated field, even
    # when a later procedure or preparation is absent in the public definition.
    for i in range(1,4):
        if known[i] and source_known:
            path = f"M{70+i*140} 32Q{70+i*140} {85-i*5} 630 32"
            routes.append('<path class="source-branch" d="'+path+'" data-field-index="'+str(i)+'" data-connected="true"/>')
            routes.append('<circle class="packet source-packet" r="2" style="offset-path:path(\''+path+'\');--delay:'+str(.4+i*.12)+'s"/>')
    title = _t(lang, "선택한 시험의 문서 근거 연결", "Documentary source connections for the selected test")
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="700" height="106" viewBox="0 0 700 106" preserveAspectRatio="none" role="img" aria-label="'+escape(title, quote=True)+'" data-animate="'+str(bool(animate)).lower()+'"><title>'+escape(title)+'</title><style>'+SVG_STYLE+'</style>'+''.join(routes)+'</svg>'
    return '<img class="msv-route-asset" src="data:image/svg+xml;base64,'+b64encode(svg.encode()).decode()+'" alt="" aria-hidden="true" width="700" height="106"/>'


def _literal_parameters(procedure):
    # Copy literal, unit-bearing strings only. Do not classify an unlabelled
    # number or extract instrument settings from the acceptance criterion.
    pattern = r"(?<![\w.])(?:C(?:8|18)|\d+(?:\.\d+)?\s*(?:nm|°\s*C|℃|mL\s*/\s*min|µL|μL|uL))(?![\w])"
    return list(dict.fromkeys(match.group(0) for match in re.finditer(pattern, procedure, flags=re.I)))[:6]


def method_settings_html(reference, key, lang="ko", *, animate=True):
    """Show only selected-source fields; blank preview fields stay disconnected."""
    reference = reference if isinstance(reference, dict) else {}
    method = _method(reference, key)
    fields = _fields(method)
    criterion, procedure, preparation, sst = (_text(fields.get(field)).strip() for field in ("specification", "procedure", "preparation", "sst"))
    located = _source_known(method)
    known = [bool(method), bool(criterion), bool(procedure), bool(preparation or sst), located]
    labels = [_t(lang,"선택 시험","Selected test"),_t(lang,"시험기준","Criterion"),_t(lang,"분석조건","Procedure"),_t(lang,"조제·SST","Preparation / SST"),_t(lang,"원문 근거","Source")]
    captions = [_title(key,lang),_t(lang,"수록","Retained") if criterion else _t(lang,"별도 확인","Confirm separately"),
                _t(lang,"수록","Retained") if procedure else _t(lang,"상세 원문 필요","Full procedure needed"),
                _t(lang,"수록","Retained") if preparation or sst else _t(lang,"별도 확인","Confirm separately"),
                _t(lang,"위치 연결","Source located") if located else _t(lang,"위치 확인","Locate source")]
    glyphs = ["◉","≡","⌁","⚗","↗"]
    nodes = ['<div class="msv-node" data-known="'+str(bool(present)).lower()+'"><div class="msv-disc" aria-hidden="true">'+glyph+'</div><b>'+label+'</b><small>'+escape(caption)+'</small></div>' for present,label,caption,glyph in zip(known,labels,captions,glyphs)]
    unit, basis = _text(method.get("unit")).strip(), _basis(method.get("basis"),lang)
    context = " · ".join(s for s in (unit,basis) if s)
    show_criterion = criterion if criterion and len(criterion)<=120 and "\n" not in criterion and (not any(ch.isdigit() for ch in criterion) or bool(unit and basis)) else _t(lang,"기준·단위·환산기준은 원문에서 확인","Inspect criterion, unit and reporting basis in the source") if criterion else _t(lang,"이 출처에 수록된 기준 없음","No criterion retained in this source")
    preview = any(source.get("preview_only") for source in method.get("provenance",[]) if isinstance(source,dict))
    no_procedure = _t(lang,"공개 정의 · 상세조건은 각조 원문 확인","Public definition · inspect the full monograph for conditions") if preview else _t(lang,"상세 분석조건은 별도 원문 확인","Inspect the original procedure for detailed conditions")
    procedure_text = _t(lang,"분석조건 원문 연결","Procedure text connected") if procedure else no_procedure
    boxes = '<div class="msv-setting-value"><small>'+labels[1]+'</small><p>'+escape(show_criterion)+'</p><div class="msv-context">'+escape(context)+'</div></div>'
    boxes += '<div class="msv-setting-value'+('' if procedure else ' missing')+'"><small>'+labels[2]+'</small><p>'+escape(procedure_text)+'</p></div>'
    facts = ''.join('<span>'+escape(value)+'</span>' for value in _literal_parameters(procedure))
    source_note = " · ".join(s for s in (_text(reference.get("market")),_text(fields.get("version")),_text(fields.get("location"))) if s) if located else _t(lang,"원문 위치 확인 대기","Source location pending")
    heading = _t(lang,"기시법 설정","Method settings")
    return STYLE+'<section class="msv-settings" data-reference="'+escape(_text(reference.get("id")),quote=True)+'" data-test="'+escape(_text(key),quote=True)+'" data-animate="'+str(bool(animate)).lower()+'"><div class="msv-setting-head">'+heading+'<small>'+_t(lang,"선택 원문 · 적용성 별도","Selected source · applicability pending")+'</small></div><div class="msv-route">'+_route_asset(known,located,lang,animate)+'<div class="msv-nodes">'+''.join(nodes)+'</div></div><div class="msv-setting-values">'+boxes+'</div>'+('<div class="msv-facts" aria-label="'+_t(lang,"원문 분석조건 표기","Literal procedure parameter strings")+'">'+facts+'</div>' if facts else '')+'<p class="msv-foot">'+escape(source_note)+'</p></section>'
