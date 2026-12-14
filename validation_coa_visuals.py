"""Compact COA candidate summary; comparable ranges and separate study times."""
from __future__ import annotations

import base64
from html import escape
import math

from validation_coa import coa_groups

LABELS = {"assay":("함량", "Assay"), "related_substances":("유연물질", "Related substances"),
          "dissolution":("용출", "Dissolution"), "elemental_impurities":("금속불순물", "Elemental impurities"),
          "nitrosamines":("니트로사민", "Nitrosamines")}
STYLE = '''<style>
.vcoa{font-family:inherit;color:#294e54;margin:5px 0 14px}.vcoa *{box-sizing:border-box}.vcoa-head{display:flex;justify-content:space-between;gap:15px;align-items:center;margin:4px 0 13px}.vcoa-kicker{font-size:.6rem;letter-spacing:.13em;color:#637f79}.vcoa h3{font-size:1.25rem!important;margin:4px 0!important;font-weight:650!important}.vcoa-file{font-size:.65rem;color:#6c817a;overflow-wrap:anywhere}.vcoa-draft{white-space:nowrap;border:1px solid #e6dcca;border-radius:25px;padding:6px 10px;color:#917750;font-size:.65rem}.vcoa-stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));background:linear-gradient(110deg,#eef7f4,#f5f4fa);border:1px solid #e0e9e5;border-radius:13px;margin:9px 0 14px;padding:12px 0}.vcoa-stat{padding:0 17px;border-right:1px solid #dce7e2}.vcoa-stat:last-child{border:0}.vcoa-stat small{display:block;font-size:.64rem;color:#647f75}.vcoa-stat b{display:block;font-size:1.35rem;font-weight:600;line-height:1.5;font-variant-numeric:tabular-nums}.vcoa-stat.warn b{color:#a16145}.vcoa-stat.pending b{color:#927b54}.vcoa-table-wrap{overflow-x:auto}.vcoa-table{border-collapse:collapse;width:100%;min-width:620px;font-size:.7rem}.vcoa-table th{text-align:left;font-size:.63rem;color:#647e75;font-weight:500;padding:9px 10px;background:#f0f5f2;border-bottom:1px solid #dce7e1}.vcoa-table td{padding:10px;border-bottom:1px solid #e7eee9;vertical-align:middle}.vcoa-table td:first-child{width:21%}.vcoa-name{font-weight:600;display:block;line-height:1.5}.vcoa-sub{display:block;font-size:.61rem;color:#75867d;line-height:1.5}.vcoa-value{font-size:.83rem;display:block;font-weight:550;font-variant-numeric:tabular-nums;white-space:nowrap}.vcoa-unit{font-size:.6rem;font-weight:400;color:#6b8178}.vcoa-status{display:block;font-size:.65rem;line-height:1.65;color:#5c786c}.vcoa-status.outside{color:#a25d46}.vcoa-status.held{color:#927a50}.vcoa-band{display:block;width:100%;min-width:120px;max-width:240px;height:44px;object-fit:fill}.vcoa-legend{display:flex;gap:13px;flex-wrap:wrap;color:#718276;font-size:.6rem;line-height:1.7;margin:8px 0}.vcoa-legend span:before{content:"";display:inline-block;width:6px;height:6px;border-radius:50%;margin-right:5px;background:#5f9887}.vcoa-legend .outside:before{background:#b06a50}.vcoa-legend .held:before{background:#b79a65}.vcoa-note{font-size:.64rem;color:#6c8076;line-height:1.65;margin-top:9px}.vcoa-empty{padding:22px;border:1px dashed #d3dfd7;border-radius:12px;color:#78897c;font-size:.78rem}
@keyframes vcoa-enter{from{opacity:.4;transform:translateY(4px)}to{opacity:1;transform:none}}
@media(prefers-reduced-motion:no-preference){.vcoa[data-animate=true] .vcoa-row{animation:vcoa-enter .45s ease-out 1 both;animation-delay:var(--delay,0ms)}}
.vcoa[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.vcoa *{animation:none!important;transition:none!important}}
@media(max-width:650px){.vcoa-stats{padding:9px 0}.vcoa-stat{padding:0 9px}.vcoa-stat b{font-size:1.12rem}.vcoa-stat small{font-size:.58rem}.vcoa-head{align-items:flex-start}.vcoa h3{font-size:1.1rem!important}.vcoa-draft{font-size:.58rem}}
</style>'''


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def category_label(key, lang="ko"):
    return LABELS.get(key, (str(key), str(key)))[0 if lang == "ko" else 1]


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def fmt(value):
    return f"{value:.6g}" if _finite(value) else "—"


def criterion_text(criterion, lang="ko"):
    op, low, high = criterion.get("operator"), criterion.get("lower"), criterion.get("upper")
    if op == "between" and _finite(low) and _finite(high) and low <= high:
        text = fmt(low)+"–"+fmt(high)
    elif op in {"lte", "<="} and _finite(high):
        text = "≤ "+fmt(high)
    elif op in {"gte", ">="} and _finite(low):
        text = "≥ "+fmt(low)
    else:
        return _t(lang,"제품 규격 미연결","Product specification pending")
    return text+(" "+str(criterion["unit"]) if criterion.get("unit") else "")


def _image(body, label, animate, token):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="240" height="44" viewBox="0 0 240 44" role="img" aria-label="'+escape(label,quote=True)+'" data-animate="'+str(bool(animate)).lower()+'" data-replay="'+str(int(token))+'"><title>'+escape(label)+'</title>'
           '<style>text{font:9px Arial,sans-serif;fill:#627b70}.coa-dot{transform-box:fill-box;transform-origin:center}@keyframes coa-pop{from{opacity:0;transform:scale(.3)}to{opacity:1;transform:scale(1)}}@media(prefers-reduced-motion:no-preference){svg[data-animate=true] .coa-dot{animation:coa-pop .45s ease-out 1 both;animation-delay:var(--delay,0ms)}}svg[data-animate=false] *{animation:none!important}@media(prefers-reduced-motion:reduce){svg *{animation:none!important}}</style>'+body+'</svg>')
    return '<img class="vcoa-band" src="data:image/svg+xml;base64,'+base64.b64encode(svg.encode()).decode()+'" alt="'+escape(label,quote=True)+'" width="240" height="44"/>'


def _band(group, lang, animate, token):
    items = group["items"]
    if not group.get("comparable"):
        body = ['<path d="M10 16H230" stroke="#e1e9e4"/>']
        for index, item in enumerate(items[:24]):
            x = 120 if len(items) == 1 else 10+220*index/(min(len(items),24)-1)
            outside = any(d.get("status") == "outside" for d in item.get("diagnostics", []))
            color = "#b06a50" if outside else "#b79a65"
            value_known = _finite(item.get("result"))
            body.append(f'<circle class="coa-dot" cx="{x:.4f}" cy="16" r="4" fill="{color if value_known else "white"}" stroke="{color}" style="--delay:{min(index,12)*45}ms"><title>'+escape(str(item.get("timepoint", item.get("name", ""))))+'</title></circle>')
        body.append('<text x="120" y="37" text-anchor="middle">'+_t(lang,"시점별 결과 확인","Separate time-point records")+'</text>')
        return _image(''.join(body),_t(lang,"용출 시점별 자료 연결","Dissolution time-point coverage"),animate,token)
    values = group.get("values", [])
    c = group.get("criterion") or {}
    same_unit = bool(c.get("unit")) and c.get("unit") == group.get("unit")
    low = c.get("lower") if same_unit and c.get("operator") in {"between", "gte", ">="} and _finite(c.get("lower")) else None
    high = c.get("upper") if same_unit and c.get("operator") in {"between", "lte", "<="} and _finite(c.get("upper")) else None
    nums = [v for v in [*values, low, high] if _finite(v)]
    if not values or not nums:
        return _image('<path d="M10 16H230" stroke="#d8e2da" stroke-dasharray="3 4"/><text x="120" y="36" text-anchor="middle">'+_t(lang,"정량 결과 확인 필요","Quantitative results pending")+'</text>',_t(lang,"정량 보류","Quantitation held"),False,token)
    lower, upper = min(nums), max(nums)
    padding = max((upper-lower)*.15, abs(upper)*.02, 1e-9)
    lower, upper = lower-padding, upper+padding
    if not all(_finite(v) for v in (lower, upper, upper-lower)) or upper <= lower:
        return _image('<path d="M10 16H230" stroke="#d8e2da"/>',_t(lang,"수치 범위 확인","Numeric range needs review"),False,token)
    sx = lambda v: 10+220*(v-lower)/(upper-lower)
    body = ['<path d="M10 16H230" stroke="#e7ece8" stroke-width="7" stroke-linecap="round"/>']
    if low is not None or high is not None:
        a, b = sx(low) if low is not None else 10, sx(high) if high is not None else 230
        body.append(f'<path d="M{a:.4f} 16H{b:.4f}" stroke="#d5eae1" stroke-width="7"/>')
        for limit in (low, high):
            if limit is not None:
                x=sx(limit)
                body.append(f'<path d="M{x:.4f} 8V24" stroke="#92aba0"/><text x="{x:.4f}" y="38" text-anchor="middle">{fmt(limit)}</text>')
    plot_items = sorted((i for i in items if _finite(i.get("result"))),key=lambda i:{"outside":0,"held":1,"within":2}.get(i.get("status"),1))
    for index, item in enumerate(plot_items):
        if index >= 24:
            break
        color = {"within":"#5f9887", "outside":"#b06a50"}.get(item.get("status"), "#b79a65")
        body.append(f'<circle class="coa-dot" cx="{sx(item["result"]):.4f}" cy="16" r="3.6" fill="{color}" stroke="white" stroke-width="1.2" style="--delay:{min(index,12)*45}ms"><title>'+escape(str(item.get("sample_id") or item.get("name") or "")+": "+fmt(item["result"])+" "+str(group.get("unit", "")))+'</title></circle>')
    return _image(''.join(body),_t(lang,"개별 시료 결과와 원문 비교 기준","Individual sample results and source criterion"),animate,token)


def coa_summary_html(packet, lang="ko", *, animate=True, category=None, replay_token=0):
    if not isinstance(replay_token, int) or isinstance(replay_token, bool) or replay_token < 0:
        raise ValueError("Replay token must be a nonnegative integer")
    all_groups = coa_groups(packet)
    groups = [g for g in all_groups if category is None or g["category"] == category]
    selected = [item for group in groups for item in group["items"]]
    counts = {key:sum(item.get("status") == key for item in selected) for key in ("within","outside","held")}
    e = lambda value: escape(str(value), quote=True)
    file = packet.get("source", {}).get("filename", "")
    head = '<header class="vcoa-head"><div><span class="vcoa-kicker">COA REVIEW</span><h3>'+_t(lang,"COA 항목별 요약","COA item summary")+'</h3><span class="vcoa-file">'+e(file)+'</span></div><span class="vcoa-draft">'+_t(lang,"출하 판정 미확정","Release not confirmed")+'</span></header>'
    stat = ((len(groups),_t(lang,"원문 시험항목","Source test groups"),""),(len(selected),_t(lang,"개별 결과 기록","Individual records"),""),(counts["outside"],_t(lang,"기준 밖 결과","Outside source criteria"),"warn"),(counts["held"],_t(lang,"추가 확인 결과","Results needing review"),"pending"))
    head += '<div class="vcoa-stats">'+''.join('<div class="vcoa-stat '+cls+'"><small>'+label+'</small><b>'+str(number)+'</b></div>' for number,label,cls in stat)+'</div>'
    rows = []
    for index, group in enumerate(groups):
        values, c = group["values"], group["criterion"]
        name = group.get("analyte") or group.get("sheet") or category_label(group["category"],lang)
        category_name = category_label(group["category"],lang)
        value = (_t(lang, f"{len(group['items'])}개 시점", f"{len(group['items'])} time points") if not group["comparable"] else
                 fmt(min(values))+("–"+fmt(max(values)) if min(values) != max(values) else "") if values else "—")
        count_label = _t(lang, f"수치 확인 {len(values)}/{len(group['items'])}", f"Numeric results {len(values)}/{len(group['items'])}")
        plot_count = len(values) if group["comparable"] else len(group["items"])
        if plot_count > 24:
            count_label += _t(lang,f" / 그래프 24/{plot_count}",f" / plot 24/{plot_count}")
        criteria = criterion_text(c,lang)
        origin = _t(lang,"원문 노출기준 환산","Converted source exposure limit") if c.get("origin") == "derived_exposure_limit" else _t(lang,"원문 제품 규격","Source product specification") if c.get("origin") == "source_product_specification" else ""
        original_limit = c.get("original_limit") or {}
        if c.get("origin") == "derived_exposure_limit" and _finite(original_limit.get("value")):
            origin += " / "+fmt(original_limit["value"])+" "+str(original_limit.get("unit", ""))
        status = []
        for code,label in (("outside",_t(lang,"기준 밖","Outside")),("held",_t(lang,"확인 필요","Review needed")),("within",_t(lang,"수치 범위 내","Within source limits"))):
            number=group["counts"].get(code,0)
            if number:
                status.append('<span class="vcoa-status '+code+'">'+label+' '+str(number)+'</span>')
        if group["diagnostic_outside"]:
            status.append('<span class="vcoa-status outside">'+_t(lang,"추가 지표 주의","Additional metric alert")+' '+str(group["diagnostic_outside"])+'</span>')
        unit = group.get("unit", "") if group["comparable"] and values else ""
        rows.append('<tr class="vcoa-row" data-group="'+e(group["id"])+'" style="--delay:'+str(min(index,12)*40)+'ms"><td><span class="vcoa-name">'+e(name)+'</span><span class="vcoa-sub">'+e(category_name)+' / '+str(group["record_count"])+_t(lang,"기록"," records")+'</span></td><td><span class="vcoa-value">'+e(value)+' <small class="vcoa-unit">'+e(unit)+'</small></span><span class="vcoa-sub">'+e(count_label)+'</span></td><td>'+e(criteria)+'<span class="vcoa-sub">'+e(origin)+'</span></td><td>'+_band(group,lang,animate,replay_token)+'</td><td>'+''.join(status)+'</td></tr>')
    if rows:
        headers=(_t(lang,"COA 항목","COA item"),_t(lang,"시료 결과 범위 / 시점","Sample range / study times"),_t(lang,"연결 기준","Linked criterion"),_t(lang,"개별 결과 위치","Individual result positions"),_t(lang,"검토 현황","Review status"))
        content='<div class="vcoa-table-wrap"><table class="vcoa-table"><thead><tr>'+''.join('<th>'+text+'</th>' for text in headers)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    else:
        content='<div class="vcoa-empty">'+_t(lang,"원문에서 연결 가능한 시료 결과를 확인하지 못했습니다.","No supported source-linked sample results were found.")+'</div>'
    legend='<div class="vcoa-legend"><span>'+_t(lang,"원문 수치 기준 내","Within source numeric criteria")+'</span><span class="outside">'+_t(lang,"기준 밖 / 추가 지표 주의","Outside / additional metric alert")+'</span><span class="held">'+_t(lang,"규격·정량 근거 확인","Specification / quantitation review")+'</span></div>'
    note=_t(lang,"동일한 기준·단위의 개별 시료 범위입니다. 서로 다른 시료를 한 배치 결과로 합치지 않으며, 용출 시점은 별도로 유지합니다.","Ranges retain individual samples with matching criteria and units. They do not combine samples into a single batch result; dissolution time points stay separate.")
    return STYLE+'<section class="vcoa" data-animate="'+str(bool(animate)).lower()+'" data-replay="'+str(replay_token)+'">'+head+content+legend+'<div class="vcoa-note">'+note+'</div></section>'


__all__ = ["coa_summary_html", "category_label", "criterion_text", "fmt"]
