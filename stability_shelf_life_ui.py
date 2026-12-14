"""Compact, evidence-led CTD shelf-life review. The model owns all decisions.

Measured coverage, a conditional scenario and a document-stated period are
different lanes. This view never converts a drawn extension into approval.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
from html import escape
import json
import math

import pandas as pd
import streamlit as st

from stability_shelf_life import build_stability_assessment


STYLE = """<style>
.stbl{--mint:#5f9e8e;--lav:#9583b4;--ink:#284f4b;color:var(--ink);margin:12px 0 17px;font-family:inherit}.stbl-head{display:flex;align-items:baseline;justify-content:space-between;gap:12px;margin:0 0 12px}.stbl h3{font-size:1.05rem!important;letter-spacing:-.025em;margin:0!important;padding:0!important;color:var(--ink)}.stbl-status{font-size:.68rem;color:#6c617e;padding:3px 9px;border:1px solid #ded6e8;border-radius:20px;background:#faf7fd;white-space:nowrap}.stbl-status[data-state=held]{color:#9d604c;border-color:#ead3c9;background:#fff8f4}.stbl-status[data-state=conditional_candidate]{color:#367e6d;border-color:#cfe2da;background:#f1f8f4}
.stbl-metrics{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));margin:0 0 16px}.stbl-metric{padding:3px 16px;min-width:0}.stbl-metric:first-child{padding-left:0}.stbl-metric+.stbl-metric{border-left:1px solid #e4ebe7}.stbl-metric small{display:block;font-size:.68rem;line-height:1.6;color:#61796f}.stbl-metric b{display:block;margin:4px 0 3px;color:#3e8576;font-size:1.55rem;line-height:1.2;letter-spacing:-.03em;font-variant-numeric:tabular-nums}.stbl-metric:nth-child(2) b{color:#8875a5}.stbl-metric:nth-child(3) b{color:#697f82}.stbl-metric em{font-size:.64rem;line-height:1.6;color:#61796f;font-style:normal;display:block}
.stbl-chart{background:linear-gradient(105deg,#f4f9f6,#faf8fc);border:1px solid #e0e8e2;border-radius:15px;padding:16px 18px 11px}.stbl-lane{display:grid;grid-template-columns:135px minmax(80px,1fr) 92px;gap:10px;align-items:center;min-height:43px}.stbl-lane-label{font-size:.71rem;color:#516f64;line-height:1.5}.stbl-lane-label small{display:block;font-size:.61rem;color:#6b8076}.stbl-lane-value{text-align:right;font-size:.76rem;font-weight:600;font-variant-numeric:tabular-nums;color:#3e7369}.stbl-track{height:9px;border-radius:6px;background:#e5ede8;position:relative;min-width:0}.stbl-solid{position:absolute;left:0;top:0;height:9px;width:var(--extent);border-radius:6px;background:linear-gradient(90deg,#acd6c6,#5f9e8e);transform-origin:left}.stbl-extension{position:absolute;left:var(--start);top:0;box-sizing:border-box;width:var(--extent);height:9px;border:1px dashed #9a85b9;border-radius:5px;background:repeating-linear-gradient(120deg,#e9e1f2 0,#e9e1f2 4px,#f9f6fc 4px,#f9f6fc 8px);transform-origin:left}.stbl-point{position:absolute;top:-2px;left:var(--point);width:12px;height:12px;border:2px solid #789094;background:white;border-radius:50%;box-sizing:border-box;transform:translateX(-50%)}.stbl-axis{display:flex;justify-content:space-between;margin:1px 102px 0 145px;font-size:.58rem;color:#6b8178}.stbl-no-track{font-size:.66rem;color:#75867e}.stbl-note{font-size:.67rem;line-height:1.7;color:#63786f;margin:11px 0 0}.stbl-legend{display:flex;gap:15px;flex-wrap:wrap;font-size:.62rem;color:#64786e;margin:11px 0 0}.stbl-legend span{display:flex;align-items:center;gap:5px}.stbl-legend i{display:inline-block;width:15px;height:5px;border-radius:3px;background:#79b5a0}.stbl-legend .scenario{background:#ece4f3;border:1px dashed #9a85b9}.stbl-legend .claim{background:white;border:1px solid #789094;width:7px;height:7px;border-radius:50%}
.stbl-studies{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));border-bottom:1px solid #e3ebe6;margin:13px 0 11px;padding-bottom:11px}.stbl-study{display:flex;gap:9px;align-items:center;min-width:0;padding:0 12px}.stbl-study:first-child{padding-left:0}.stbl-study+.stbl-study{border-left:1px solid #e5ece7}.stbl-study i{display:block;flex:none;width:8px;height:8px;background:#b3c8be;border-radius:50%;box-shadow:0 0 0 4px #edf4ef}.stbl-study[data-found=true] i{background:#68a38f;box-shadow:0 0 0 4px #e9f3ed}.stbl-study b{display:block;font-size:.72rem;font-weight:600;color:#466c5e}.stbl-study small{display:block;font-size:.63rem;line-height:1.6;color:#687e72}.stbl-gaps{display:flex;align-items:center;gap:6px;flex-wrap:wrap}.stbl-gaps span{display:inline-block;font-size:.64rem;line-height:1.6;border:1px solid #e7dfcc;background:#fdfaf3;color:#8b734c;border-radius:16px;padding:3px 8px}.stbl-gaps .stbl-gap-title{border:0;background:transparent;padding-left:0;color:#6e7d70}.stbl-empty{padding:19px 20px;border:1px dashed #cfddd3;border-radius:15px;background:linear-gradient(115deg,#f3f8f4,#faf8fc)}.stbl-empty h3{font-size:1rem!important}.stbl-empty p{font-size:.75rem;line-height:1.75;color:#637c6d;margin:8px 0 0}.stbl-route{display:flex;gap:10px;align-items:center;margin-top:16px;font-size:.67rem;color:#6d8275}.stbl-route i{height:1px;background:#ccdcd0;flex:1;max-width:55px}
.stbl-study[data-state=unverified] i{background:#bc9159;box-shadow:0 0 0 4px #f9f1e5}.stbl-study[data-state=conditions_only] i,.stbl-study[data-state=missing] i{background:#b3c2b9;box-shadow:0 0 0 4px #f0f4f1}
.stbl-extension.stbl-candidate{border:1px dashed #4d8d79;background:repeating-linear-gradient(120deg,#dceee5 0,#dceee5 4px,#f5faf7 4px,#f5faf7 8px)}.stbl-legend .candidate{background:#dceee5;border:1px dashed #4d8d79}.stbl-metric[data-kind=candidate] b{color:#3e8576}
@keyframes stbl-enter{from{opacity:0;transform:translateY(5px)}to{opacity:1;transform:none}}@keyframes stbl-grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}.stbl[data-animate=true] .stbl-head{animation:stbl-enter .4s ease-out 1 both}.stbl[data-animate=true] .stbl-solid{animation:stbl-grow .65s ease-out 1 both}.stbl[data-animate=true] .stbl-extension{animation:stbl-grow .7s ease-out .18s 1 both}.stbl[data-animate=false] *{animation:none!important;transition:none!important}@media(prefers-reduced-motion:reduce){.stbl *{animation:none!important;transition:none!important}}@media(max-width:650px){.stbl-lane{grid-template-columns:95px minmax(40px,1fr) 70px;gap:7px}.stbl-lane-label{font-size:.63rem}.stbl-lane-label small{font-size:.57rem}.stbl-lane-value{font-size:.68rem}.stbl-axis{margin-left:102px;margin-right:77px}.stbl-chart{padding:12px}.stbl-metric{padding:3px 9px}.stbl-metric b{font-size:1.22rem}.stbl-metric small{font-size:.62rem}.stbl-metric em{font-size:.58rem}.stbl-study{padding:0 8px}.stbl-study b{font-size:.66rem}.stbl-study small{font-size:.58rem}.stbl-head{align-items:flex-start}.stbl-status{font-size:.6rem}.stbl-legend{gap:9px}}
</style>"""


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _text(value):
    return "" if value is None else str(value).strip()


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0


def _months(value, lang):
    return (f"{value:g} " + _t(lang, "개월", "mo")) if _number(value) else "—"


def _scope_label(scope, lang):
    entity = {"product": ("완제", "Drug product"), "substance": ("원료", "API")}.get(scope.get("entity"), ("대상 확인", "Verify entity"))[lang != "ko"]
    return entity + " · " + _text(scope.get("label") or scope.get("id"))


def _claims(scope):
    statuses = {"proposed", "document_stated", "approved_as_stated"}
    return [c for c in scope.get("claims", []) if _number(c.get("months"))
            and c.get("claim_status") in statuses
            and c.get("entity_role") not in {"reference_standard", "reagent", "excipient", "packaging"}
            and c.get("claim_kind") in {"shelf_life", "retest_period"}]


def _scope_unverified(scope):
    return any(study.get("status")=="unverified" for study in scope.get("studies",{}).values() if isinstance(study,dict))


def _gaps(scope, lang):
    items, seen = [], set()
    if _scope_unverified(scope):
        items.append(_t(lang,"OCR 수치·표 연결 확인","Verify OCR values and table links"))
        seen.add("verified_sources")
    candidates=[*scope.get("issues", []), *scope.get("assessment", {}).get("conditions", [])]
    ranks={"blocked":0,"error":0,"warning":1,"missing":2,"info":3}
    candidates.sort(key=lambda c:(ranks.get(c.get("severity",c.get("status")),2),
                                  0 if c.get("code",c.get("key"))=="long_term_schedule_review" else 1))
    for item in candidates:
        if item.get("status") == "met":
            continue
        key = item.get("code", item.get("key"))
        label = _text(item.get("label_ko" if lang == "ko" else "label_en") or key)
        if label and key not in seen:
            items.append(label); seen.add(key)
    return items


def _has_ocr(record):
    stack,seen=[record],set()
    while stack:
        item=stack.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item,dict):
            if item.get("ocr") is True or item.get("verification_required") is True or item.get("verification_status")=="ocr_unverified" or item.get("verification")=="ocr_unverified" or _text(item.get("text_mode")).startswith("ocr"):
                return True
            stack.extend(v for v in item.values() if isinstance(v,(dict,list,tuple)))
        elif isinstance(item,(list,tuple)):
            stack.extend(item)
    return False


def _study_chips(scope, lang):
    output = []
    for key, ko, en in (("long_term", "장기", "Long-term"), ("accelerated", "가속", "Accelerated"), ("stress", "가혹", "Stress")):
        study = scope.get("studies", {}).get(key, {})
        count = study.get("source_count", len(study.get("records", []))) or 0
        months = study.get("observed_months")
        state="unverified" if _has_ocr(study) else study.get("status","results_present" if _number(months) else "conditions_only" if count else "missing")
        labels={"results_present":("결과 기재","Results reported"),"conditions_only":("조건만 확인","Conditions only"),"unverified":("OCR 대조 필요","OCR verification needed"),"missing":("미식별","Not identified")}
        status_label=labels.get(state,labels["missing"])[lang!="ko"]
        detail=(_months(months,lang)+" · "+status_label) if _number(months) and key!="stress" else status_label+(_t(lang,f" · {count}건",f" · {count} records") if count else "")
        output.append('<div class="stbl-study" data-state="'+escape(state,quote=True)+'" data-found="'+str(state=="results_present").lower()+'"><i aria-hidden="true"></i><div><b>'+_t(lang,ko,en)+'</b><small>'+escape(detail)+'</small></div></div>')
    return '<div class="stbl-studies">'+''.join(output)+'</div>'


def _signature(outcomes):
    # The default, derived assessment is not evidence and must not recursively
    # alter review identity when the parent adds it to an outcomes projection.
    payload={k:v for k,v in outcomes.items() if k!="stability_assessment"}
    return sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,default=str).encode()).hexdigest()


def _remember(preference_key, widget_key, field):
    values=dict(st.session_state.get(preference_key,{}))
    values[field]=st.session_state[widget_key]
    st.session_state[preference_key]=values


def _saved(preference_key, field, default):
    return st.session_state.get(preference_key,{}).get(field,default)


def _options(value, options):
    return options.index(value) if value in options else 0


def timeline_html(scope, lang="ko", *, animate=True):
    """Keep reported endpoints, shared coverage and conditional limits separate."""
    assessment = scope.get("assessment", {})
    status = assessment.get("status", "insufficient")
    common = scope.get("common_months", assessment.get("common_months"))
    common = common if _number(common) else None
    long_max = scope.get("studies", {}).get("long_term", {}).get("observed_months")
    if not _number(long_max):
        long_max = scope.get("observed_months")
    long_max = long_max if _number(long_max) else None
    reported = long_max
    if reported is None:
        reported = scope.get("max_observed_months")
    reported = reported if _number(reported) else None
    candidate = assessment.get("candidate_months") if status == "conditional_candidate" else None
    candidate = candidate if _number(candidate) else None
    scenario = assessment.get("scenario_months") if status in {"scenario_only", "conditional_candidate"} else None
    scenario = scenario if _number(scenario) else None
    scenario_basis = assessment.get("scenario_basis_months", long_max)
    scenario_basis = scenario_basis if _number(scenario_basis) else None
    candidate_basis = assessment.get("candidate_basis_months", common)
    candidate_basis = candidate_basis if _number(candidate_basis) else None
    if scenario_basis is None or scenario is not None and scenario < scenario_basis:
        scenario = None
    if candidate_basis is None or candidate is not None and candidate < candidate_basis:
        candidate = None
    distinct_candidate = candidate is not None and scenario is not None and abs(candidate - scenario) > 1e-9
    claims = _claims(scope)
    max_month = max([v for v in [reported, common, candidate, scenario, *[c["months"] for c in claims]] if _number(v)], default=1) or 1
    state_labels = {"insufficient": ("자료 연결 필요", "Evidence needed"), "scenario_only": ("조건 확인 필요", "Conditions unverified"),
                    "conditional_candidate": ("조건부 예측 후보", "Conditional candidate"), "held": ("예측 보류", "Projection held"),
                    "not_applicable": ("별도 평가 대상", "Separate evaluation")}
    headline = state_labels.get(status, state_labels["insufficient"])[lang != "ko"]
    schedule_note = _t(lang,"일부 항목 후속시점·시험일정 확인","Review follow-up times and test schedules")
    measured_note = _t(lang,"추출 항목 공통 ","Shared extracted coverage ")+_months(common,lang) if common is not None and common > 0 else schedule_note
    if _scope_unverified(scope):
        measured_note += " · " + _t(lang,"OCR 원문 대조 전","OCR source verification pending")
    measured_label = _t(lang,"장기 최대 기재시점","Latest reported long-term point") if long_max is not None else _t(lang,"최대 실측 기재시점","Latest reported observation")
    if candidate is not None and not distinct_candidate:
        forecast = candidate
        forecast_label = _t(lang,"조건부 예측 후보","Conditional candidate")
        forecast_note = _t(lang,"공통 확보 ","Shared coverage ")+_months(candidate_basis,lang)+" · "+_t(lang,"허가기간 미확정","Approval not established")
    else:
        forecast = scenario
        forecast_label = _t(lang,"조건 충족 가정 상한","Hypothetical rule ceiling")
        forecast_note = (_t(lang,"장기 최대 ","Latest long-term ")+_months(scenario_basis,lang)+" · " if scenario is not None else "")+_t(lang,"미확정 · 예측 채택 전","Unconfirmed · not a prediction")
    stat_values = [(measured_label,_months(reported,lang),measured_note,"reported"),
                   (forecast_label,_months(forecast,lang),forecast_note,"scenario")]
    if distinct_candidate:
        stat_values.append((_t(lang,"검토 조건부 상한","Reviewed conditional ceiling"),_months(candidate,lang),
                            _t(lang,"공통 확보 ","Shared coverage ")+_months(candidate_basis,lang)+" · "+_t(lang,"허가기간 미확정","Approval not established"),"candidate"))
    else:
        stat_values.append((_t(lang,"문서 명시기간","Document-stated periods"),_t(lang,f"{len(claims)}건",str(len(claims))),
                            _t(lang,"제안·승인 기재 구분","Source proposal/approval distinguished"),"claims"))
    metrics = ''.join('<div class="stbl-metric" data-kind="'+kind+'"><small>'+escape(label)+'</small><b>'+escape(value)+'</b><em>'+escape(note)+'</em></div>' for label,value,note,kind in stat_values)

    def solid(end):
        return '<span class="stbl-solid" style="--extent:'+f'{100*(end/max_month):.4f}'+'%"></span>'

    def lane(kind,label,track,end,note=""):
        label_html = escape(label)+('<small>'+escape(note)+'</small>' if note else '')
        return '<div class="stbl-lane" data-lane="'+kind+'"><div class="stbl-lane-label">'+label_html+'</div>'+track+'<div class="stbl-lane-value">'+escape(_months(end,lang))+'</div></div>'

    def extension_lane(kind,label,basis,end,note):
        extension_class = "stbl-extension stbl-candidate" if kind=="candidate" else "stbl-extension"
        extension = '<span class="'+extension_class+'" style="--start:'+f'{100*(basis/max_month):.4f}'+'%;--extent:'+f'{100*((end-basis)/max_month):.4f}'+'%"></span>'
        track = '<div class="stbl-track" aria-hidden="true">'+solid(basis)+extension+'</div>'
        return lane(kind,label,track,end,note)

    if reported is not None:
        reported_track = '<div class="stbl-track" aria-hidden="true">'+solid(reported)+'</div>'
        source_note = _t(lang,"항목별 관찰범위는 다를 수 있음","Attribute coverage may differ")
        if _scope_unverified(scope):
            source_note = _t(lang,"OCR 원문 대조 전","OCR source verification pending")
        lanes = lane("reported",measured_label,reported_track,reported,source_note)
    else:
        lanes = lane("reported",measured_label,'<div class="stbl-no-track">'+_t(lang,"시점별 기재값 미확인","Reported time points unverified")+'</div>',None)
    if common is not None and common > 0 and (reported is None or abs(common-reported)>1e-9):
        lanes += lane("common",_t(lang,"추출 항목 공통기간","Shared extracted coverage"),
                      '<div class="stbl-track" aria-hidden="true">'+solid(common)+'</div>',common)
    if candidate is not None:
        lanes += extension_lane("candidate",_t(lang,"검토 조건부 상한","Reviewed conditional ceiling"),candidate_basis,candidate,
                                _t(lang,"공통 관찰기간 기준 · 승인 아님","Based on shared coverage · not approval"))
    if scenario is not None and (candidate is None or distinct_candidate):
        lanes += extension_lane("scenario",_t(lang,"조건부 외삽 가정","Conditional extrapolation scenario"),scenario_basis,scenario,
                                _t(lang,"조건 충족 가정 · 미확정","Conditions assumed · unconfirmed"))
    claim_status = {"proposed": ("문서 제안", "Source proposal"), "document_stated": ("문서 기재", "Source-stated"), "approved_as_stated": ("문서상 승인 기재 · 미검증", "Source states approval · unverified")}
    for claim in claims[:4]:
        label = claim_status[claim["claim_status"]][lang != "ko"]
        if claim["claim_kind"] == "retest_period":
            label += _t(lang," · 재시험"," · retest")
        marker = '<span class="stbl-point" style="--point:'+f'{100*(claim["months"]/max_month):.4f}'+'%"></span>'
        lanes += lane("claim",label,'<div class="stbl-track" aria-hidden="true">'+marker+'</div>',claim["months"])
    axis = '<div class="stbl-axis" aria-hidden="true"><span>0</span><span>'+escape(_months(max_month,lang))+'</span></div>' if reported is not None or claims else ''
    legend = '<div class="stbl-legend"><span><i></i>'+_t(lang,"기재 관찰시점","Reported endpoint")+'</span><span><i class="scenario"></i>'+_t(lang,"조건부 가정","Conditional assumption")+'</span>'
    if candidate is not None:
        legend += '<span><i class="candidate"></i>'+_t(lang,"검토 조건부 상한","Reviewed conditional ceiling")+'</span>'
    legend += '<span><i class="claim"></i>'+_t(lang,"문서 명시","Document-stated")+'</span></div>'
    gaps = _gaps(scope, lang)
    gap_html = '<div class="stbl-gaps"><span class="stbl-gap-title">'+_t(lang,f"확인 필요 {len(gaps)}",f"{len(gaps)} checks needed")+'</span>'+''.join('<span>'+escape(label)+'</span>' for label in gaps[:3])+('<span>+'+str(len(gaps)-3)+'</span>' if len(gaps)>3 else '')+'</div>' if gaps else ''
    note = _t(lang,"최대 기재시점과 전체 항목의 공통 확보범위는 구분합니다. 가정 상한은 조건을 모두 충족한다고 가정한 값이며, 검토 조건부 상한·문서 명시기간·승인 유효기간과 다릅니다.",
              "The latest reported point differs from coverage shared across attributes. A hypothetical ceiling assumes all conditions are met; it differs from the reviewed conditional ceiling, source-stated period and approved shelf life.")
    unassigned_count=len(scope.get("studies",{}).get("unassigned",{}).get("series_ids",[]))
    unassigned_note='<p class="stbl-note stbl-unassigned">'+_t(lang,f"시험유형 연결 전 {unassigned_count}개 항목",f"{unassigned_count} tests await study-type linkage")+'</p>' if unassigned_count else ''
    return STYLE+'<section class="stbl" data-animate="'+str(bool(animate)).lower()+'" data-status="'+escape(status,quote=True)+'"><div class="stbl-head"><h3>'+_t(lang,"안정성 · 유효기간 한눈에","Stability and shelf life at a glance")+'</h3><span class="stbl-status" data-state="'+escape(status,quote=True)+'">'+escape(headline)+'</span></div><div class="stbl-metrics">'+metrics+'</div><div class="stbl-chart" role="group" aria-label="'+_t(lang,"실측과 조건부 외삽 비교","Measured and conditional projection comparison")+'">'+lanes+axis+legend+'</div>'+_study_chips(scope,lang)+unassigned_note+gap_html+'<p class="stbl-note">'+note+'</p></section>'


def empty_html(lang="ko", *, animate=True):
    return STYLE+'<section class="stbl" data-animate="'+str(bool(animate)).lower()+'"><div class="stbl-empty"><h3>'+_t(lang,"CTD 안정성 자료를 연결하세요","Connect CTD stability evidence")+'</h3><p>'+_t(lang,"3.2.P.8 완제 · 3.2.S.7 원료의 장기·가속·가혹 결과를 연결하면 실측기간, 조건부 외삽과 부족한 자료를 구분해 보여줍니다.","Connect long-term, accelerated and stress results in 3.2.P.8 or 3.2.S.7 to distinguish measured coverage, conditional extrapolation and evidence gaps.")+'</p><div class="stbl-route"><span>'+_t(lang,"CTD 자료","CTD evidence")+'</span><i aria-hidden="true"></i><span>'+_t(lang,"실측기간","Measured coverage")+'</span><i aria-hidden="true"></i><span>'+_t(lang,"조건 확인","Condition review")+'</span></div></div></section>'


def _review_controls(scope, all_scopes, lang, key, preference_key):
    review = {"scope_id": scope["id"]}
    def select(field,label,options,labels):
        widget=key+"_"+field
        return st.selectbox(label,options,index=_options(_saved(preference_key,field,options[0]),options),format_func=lambda v:labels[v][lang!="ko"],key=widget,on_change=_remember,args=(preference_key,widget,field))
    with st.expander(_t(lang,"외삽 조건 확인","Review extrapolation conditions"),expanded=False):
        links={s["id"]:s for s in all_scopes if s["id"]!=scope["id"]}
        if links:
            widget=key+"_linked_scope_ids"
            defaults=[v for v in _saved(preference_key,"linked_scope_ids",[]) if v in links]
            review["linked_scope_ids"]=st.multiselect(_t(lang,"동일 제품 추가자료 연결","Link additional evidence for the same product"),list(links),default=defaults,format_func=lambda v:_scope_label(links[v],lang),key=widget,on_change=_remember,args=(preference_key,widget,"linked_scope_ids"))
        else:
            review["linked_scope_ids"]=[]
        groups={};blank_conditions=0
        related={scope["id"],*review["linked_scope_ids"]}
        for related_scope in all_scopes:
            if related_scope["id"] not in related:
                continue
            for suggestion in related_scope.get("study_suggestions",[]):
                if suggestion.get("needs_type_review"):
                    condition=_text(suggestion.get("condition"))
                    if not condition:
                        blank_conditions+=1
                        continue
                    source_type=_text(suggestion.get("source_type"))
                    groups.setdefault((condition,source_type),[]).append(suggestion)
        mappings={}
        if groups:
            st.caption(_t(lang,"보관조건이 같은 표를 묶어 시험유형을 연결합니다. 제안 분류는 확인 전까지 적용하지 않습니다.","Group tables with the same storage condition to link study roles. Suggested roles are not applied until reviewed."))
        if blank_conditions:
            st.caption(_t(lang,f"보관조건 미기재 {blank_conditions}개 표/항목은 원문 조건을 먼저 확인해야 합니다. 서로 다른 자료를 일괄 분류하지 않습니다.",f"{blank_conditions} tables/tests lack storage conditions; verify the source conditions before linking their study roles."))
        role_labels={"unassigned":("미확인","Unverified"),"long_term":("장기보존","Long-term"),"accelerated":("가속","Accelerated"),"intermediate":("중간조건","Intermediate"),"stress":("가혹","Stress")}
        for (condition,source_type),suggestions in groups.items():
            token=sha256(json.dumps([condition,source_type],ensure_ascii=False).encode()).hexdigest()[:12]
            label=(condition or _t(lang,"보관조건 미기재","Storage condition not stated"))+_t(lang,f" · {len(suggestions)}개 표/항목",f" · {len(suggestions)} tables/tests")
            role=select("mapping_"+token,label,list(role_labels),role_labels)
            if role!="unassigned":
                for suggestion in suggestions:
                    mappings[suggestion["series_id"]]=role
        review["study_mappings"]=mappings
        left, right = st.columns(2)
        with left:
            review["product_type"] = select("product_type",_t(lang,"의약품 유형","Product type"),["unknown","synthetic","biological"],{"unknown":("미확인","Unverified"),"synthetic":("합성의약품","Synthetic chemical"),"biological":("생물의약품","Biological")})
        with right:
            review["storage"] = select("storage",_t(lang,"장기 보관 구분","Long-term storage"),["unknown","room","refrigerated","frozen"],{"unknown":("미확인","Unverified"),"room":("실온","Room temperature"),"refrigerated":("냉장","Refrigerated"),"frozen":("냉동","Frozen")})
        review["region"] = select("region",_t(lang,"적용 평가기준","Evaluation framework"),["ich","mfds_new_drug","mfds_other"],{"ich":("ICH 외삽 원칙","ICH extrapolation principles"),"mfds_new_drug":("국내 신약","MFDS new drug"),"mfds_other":("국내 기타 허가유형 · 별도 평가","Other MFDS category · separate review")})
        labels = [("scope_confirmed","동일 제품·함량·처방·포장의 연결 범위 확인","Same product, strength, formulation and packaging scope verified"),
                  ("packaging_confirmed","시판 예정 포장과 대표 배치 확인","Market packaging and representative batches verified"),
                  ("all_attributes_confirmed","필요한 전체 시험항목·배치·시점 확인","Required tests, batches and time points verified"),
                  ("conditions_confirmed","장기·가속 보관조건과 시험기록 확인","Long-term/accelerated conditions and records verified"),
                  ("accelerated_no_change","가속 6개월 결과의 유의한 변화 없음 확인","No significant change in six-month accelerated results verified"),
                  ("supporting_data_confirmed","추세·통계평가를 뒷받침하는 자료 확인","Supporting trend/statistical evaluation evidence verified"),
                  ("commitment_confirmed","제안기간까지 장기시험 지속 계획 확인","Long-term study commitment through proposed period verified")]
        for field,ko,en in labels:
            widget=key+"_"+field
            review[field] = st.checkbox(_t(lang,ko,en),value=bool(_saved(preference_key,field,False)),key=widget,on_change=_remember,args=(preference_key,widget,field))
        review["trend_support"] = select("trend_support",_t(lang,"변화·변동성 평가","Trend and variability assessment"),["unknown","little_change","statistical_support","unanalysed_change"],{"unknown":("미확인","Unverified"),"little_change":("변화·변동 작음 · 근거 확인","Little change/variability · evidence reviewed"),"statistical_support":("통계분석·보조자료로 뒷받침","Supported by statistical analysis and supporting data"),"unanalysed_change":("변화·변동 있음 · 통계평가 미실시","Change/variability without statistical analysis")})
        for field,ko,en in (("reviewer_source","확인 근거 위치 · 문서/판본/쪽","Review source · document/version/page"),("reviewer_note","평가 근거 · 연결 및 추세 판단 이유","Review rationale · linkage and trend assessment")):
            widget=key+"_"+field
            kwargs={"value":_text(_saved(preference_key,field,"")),"key":widget,"on_change":_remember,"args":(preference_key,widget,field)}
            review[field]=st.text_input(_t(lang,ko,en),**kwargs) if field=="reviewer_source" else st.text_area(_t(lang,ko,en),height=90,**kwargs)
        st.caption(_t(lang,"확인값은 현재 자료 범위에만 적용합니다. 기준 밖 결과·미검증 OCR·범위 모호성은 확인 선택만으로 해제되지 않습니다.","Review entries apply only to the current evidence scope. Checkboxes cannot clear out-of-specification results, unverified OCR or ambiguous scope."))
    return review


def _details(scope, assessment, lang):
    with st.expander(_t(lang,"부족한 자료 · 근거 위치","Evidence gaps and source locations"),expanded=False):
        conditions = scope.get("assessment",{}).get("conditions",[])
        issues = scope.get("issues",[])
        if conditions:
            status_labels={"met":("확인","Confirmed"),"missing":("미확인","Unverified"),"blocked":("보류","Held")}
            st.dataframe(pd.DataFrame([{_t(lang,"확인 항목","Check"):c.get("label_ko" if lang=="ko" else "label_en",c.get("key","")),_t(lang,"상태","Status"):status_labels.get(c.get("status"),("확인 필요","Review needed"))[lang!="ko"]} for c in conditions]),hide_index=True,width="stretch")
        if issues:
            for issue in issues:
                st.text(_text(issue.get("label_ko" if lang=="ko" else "label_en") or issue.get("code")))
        sources=scope.get("sources",[])
        if sources:
            st.dataframe(pd.DataFrame([{_t(lang,"문서","Document"):_text(r.get("document_name")),_t(lang,"위치","Location"):_text(r.get("location")) or json.dumps(r.get("source_ref",{}),ensure_ascii=False),_t(lang,"시험항목","Test"):_text(r.get("test")),_t(lang,"배치","Batch"):_text(r.get("batch")),_t(lang,"조건","Condition"):_text(r.get("condition",r.get("raw",""))),_t(lang,"시점","Time point"):_text(r.get("timepoint")),_t(lang,"확인","Verification"):_text(r.get("verification_status",r.get("source_verification","")))} for r in sources[:500]]),hide_index=True,width="stretch")
        formula=scope.get("assessment",{}).get("formula")
        if formula:
            st.text(_t(lang,"적용식: ","Rule: ")+_text(formula))
        for ref in assessment.get("references",[]):
            url=_text(ref.get("url"))
            if url.startswith("https://"):
                st.markdown('['+escape(_text(ref.get("label") or ref.get("id")))+']('+url+')')
        if assessment.get("limitations"):
            for limitation in assessment["limitations"]:
                st.text(_text(limitation))


def render(outcomes, lang="ko", prefix="stability_projection", *, animate=True):
    """Show one source scope; retain review state only for identical evidence."""
    signature=_signature(outcomes)
    key=prefix+"_"+signature[:16]
    base=build_stability_assessment(outcomes)
    scopes=base.get("scopes",[])
    if not scopes:
        st.html(empty_html(lang,animate=animate))
        st.session_state[prefix+"_result"]={"input_signature":signature,"assessment":deepcopy(base)}
        return base
    ids=[s["id"] for s in scopes]
    lookup={s["id"]:s for s in scopes}
    selected=st.selectbox(_t(lang,"안정성 검토 범위","Stability evidence scope"),ids,index=_options(_saved(key+"_navigation","scope",ids[0]),ids),format_func=lambda v:_scope_label(lookup[v],lang),key=key+"_scope",on_change=_remember,args=(key+"_navigation",key+"_scope","scope"))
    # The placeholder keeps the main visual above the closed controls while
    # ensuring that a widget rerun rebuilds the model with its current choices.
    visual=st.empty()
    scope_token=sha256(selected.encode()).hexdigest()[:10]
    review=_review_controls(lookup[selected],scopes,lang,key+"_"+scope_token,key+"_saved_"+scope_token)
    assessed=build_stability_assessment(outcomes,review)
    scope=next((s for s in assessed.get("scopes",[]) if s.get("id")==selected),lookup[selected])
    visual.html(timeline_html(scope,lang,animate=animate))
    _details(scope,assessed,lang)
    st.session_state[prefix+"_result"]={"input_signature":signature,"assessment":deepcopy(assessed)}
    return assessed


def get_reviewed_assessment(outcomes, prefix="stability_projection"):
    """Return only a review made against this exact source payload."""
    stored=st.session_state.get(prefix+"_result",{})
    if stored.get("input_signature")==_signature(outcomes) and isinstance(stored.get("assessment"),dict):
        return deepcopy(stored["assessment"])
    return build_stability_assessment(outcomes)


__all__=["STYLE","timeline_html","empty_html","render","get_reviewed_assessment"]
