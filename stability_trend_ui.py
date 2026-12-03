"""Interactive stability panel, separate from analytical method validation."""
from html import escape
import json

import numpy as np
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from stability_trend import DEMO, PB, SOURCE, compare, model, parse, study

EXTRA = {"Ridge (quadratic)":"#9154a2","Random Forest":"#1a8567"}

def observation_table(groups, batch, limit, direction, horizon, lang):
    """Preserve every observed value; comparisons mirror study's strict OOS rule."""
    ko = lang == "ko"
    columns = (["배치", "시점 (개월)", "실측값", "입력 기준 비교", "공통 관측 구간"] if ko else
               ["Batch", "Time (months)", "Observed value", "Entered criterion comparison", "Common observation window"])
    x, y = groups[batch]
    rows = []
    for month, value in zip(x, y):
        outside = direction * (value - limit) > 0
        comparison = ("기준 밖" if outside else "기준 이내") if ko else ("Outside criterion" if outside else "Within criterion")
        window = ("구간 이내" if month <= horizon else "구간 이후") if ko else ("Within window" if month <= horizon else "After window")
        rows.append([batch, float(month), float(value), comparison, window])
    return pd.DataFrame(rows, columns=columns)

def graph(groups, fits, batch, limit, selected, h, lang, unit, direction):
    x,y=groups[batch]
    f=fits[batch]
    z=np.linspace(0,h,141)
    mean=f["intercept"]+z*f["slope"]
    bound=f["bound"](z)
    curves=[(model(n,x,y)(z),EXTRA[n],n) for n in selected]
    lo=min(0.0,float(min(y.min(),mean.min(),bound.min(),*(a.min() for a,c,n in curves)))) if curves else min(0.,float(min(y.min(),mean.min(),bound.min())))
    hi=max(float(max(y.max(),mean.max(),bound.max())),limit,*[float(a.max()) for a,c,n in curves])
    hi=lo+(hi-lo)*1.14
    L,R,T,B=96,850,25,306
    X=lambda q:L+(R-L)*q/x.max()
    Y=lambda q:B-(B-T)*(q-lo)/(hi-lo)
    y0=Y(limit)
    seg=lambda xx,yy:" ".join(f"{X(a):.2f},{Y(b):.2f}" for a,b in zip(xx,yy))
    marker=f["crossing"]
    shade=f'<polygon points="{seg(z,bound)} {seg(z[::-1],mean[::-1])}" fill="#d8eafb"/>'
    dot=''.join(f'<circle cx="{X(a)}" cy="{Y(b)}" r="5.5" fill="#0d507d" stroke="white" stroke-width="2"><title>{a:g} m · {b:.4g} {escape(unit)}</title></circle>' for a,b in zip(x,y))
    grid=''.join(f'<path d="M {L} {Y(v):.2f} H {R}" stroke="#dbe5ee"/><text x="{L-9}" y="{Y(v)+3:.2f}" text-anchor="end">{v:.4g}</text>' for v in np.linspace(lo,hi,5))
    ticks=''.join(f'<text x="{X(a):.2f}" y="328" text-anchor="middle">{a:g}</text>' for a in x[::max(1,int(np.ceil(len(x)/9)))])
    ml=''.join(f'<polyline points="{seg(z,a)}" stroke="{c}" stroke-width="2.5" stroke-dasharray="4 6" fill="none"/>' for a,c,n in curves)
    marker_label="교차" if lang=="ko" else "crossing"
    hit=(f'<path d="M {X(marker):.2f} {y0:.2f} V {B}" stroke="#a93435" stroke-width="2" stroke-dasharray="3 5"/>'
         f'<circle id="crossing" cx="{X(marker):.2f}" cy="{y0:.2f}" r="7" fill="#b62b39" stroke="white" stroke-width="2"/>'
         f'<text x="{max(L+88,min(X(marker)-10,R-85)):.2f}" y="{max(15,y0-12):.2f}" text-anchor="end" fill="#a93435">{marker:.1f} m {marker_label}</text>') if marker is not None else ""
    payload=json.dumps({"x":x.tolist(),"y":y.tolist(),"h":float(h),"xmax":float(x.max()),"lo":float(lo),"hi":float(hi),"a":float(f["intercept"]),"b":float(f["slope"]),"limit":limit,
        "unit":unit,"words":["개월","관측값","회귀 추정","기준까지 여유"] if lang=="ko" else ["months","Observed","Fitted mean","Distance to limit"],
        "dir":direction,"crossing":marker},ensure_ascii=False,allow_nan=False).replace("<","\\u003c")
    play,pause=("시간 흐름 재생","일시정지") if lang=="ko" else ("Play time trend","Pause")
    modes=("모션 설정","부드럽게","천천히","끄기","다음 관측 시점","기준 교차로 이동") if lang=="ko" else ("Motion","Gentle","Slow","Off","Next observed time","Go to crossing")
    legend=(["관측값","선형 회귀","단측 95% 평균 신뢰한계","안정성 기준"] if lang=="ko" else ["Observed","Linear fit","One-sided 95% mean confidence limit","Stability criterion"])
    swatches=[("#0d507d",legend[0]),("#1373b8",legend[1]),("#6194b6",legend[2]),("#b62b39",legend[3])]+[(c,n) for a,c,n in curves]
    leg="".join(f'<span><i style="background:{c}"></i>{escape(n)}</span>' for c,n in swatches)
    chart_label = (f"배치 {batch} 안정성 그래프. 실측값, 선형 회귀, 단측 95% 평균 신뢰한계 및 기준을 표시합니다. "
                   f"단위 {unit}. 관측값 표가 그래프 아래에 있습니다." if lang == "ko" else
                   f"Stability chart for batch {batch}. Shows observations, linear fit, one-sided 95% mean confidence limit and criterion. "
                   f"Unit: {unit}. An observation table follows the chart.")
    if selected:
        chart_label += (" 탐색용 모델: " if lang == "ko" else " Exploratory models: ") + ", ".join(selected) + "."
    components.html(f"""<!doctype html><html lang="{lang}"><meta charset="utf-8"><style>
    *{{box-sizing:border-box}}body{{font:14px system-ui;color:#17344b;margin:0}} main{{border:1px solid #cddde9;border-radius:14px;padding:12px 12px 8px;background:#f7fbff}}
    svg{{display:block;width:100%;height:clamp(245px,48vw,360px);background:white;border-radius:10px}} svg text{{font:13px system-ui}} .legend,.ctrl{{display:flex;gap:9px 17px;align-items:center;flex-wrap:wrap;margin-top:8px}}.legend span{{display:inline-flex;align-items:center;gap:5px}}i{{width:10px;height:10px;border-radius:100%;display:inline-block}}button{{color:white;background:#185676;border:0;border-radius:7px;padding:7px 10px;font:inherit;cursor:pointer}}button:focus-visible,input:focus-visible{{outline:3px solid #a03869}}input{{flex:1;min-width:90px}}output{{display:block;min-height:24px;font-weight:650;margin-top:7px}} @media(max-width:520px){{.legend{{font-size:12px;gap:5px 10px}}}}
    select{{font:inherit;color:#17344b;background:white;border:1px solid #8ca8bc;border-radius:7px;padding:5px}}
    #crossing.crossing-flash{{animation:crossingFlash 680ms ease-out 1}}
    @keyframes crossingFlash{{0%,100%{{stroke:white;stroke-width:2}}50%{{stroke:#f1b367;stroke-width:12}}}}
    @media(prefers-reduced-motion:reduce){{#crossing.crossing-flash{{animation:none}}}}
    </style><main><svg viewBox="0 0 900 348" role="img" aria-label="{escape(chart_label, quote=True)}">
    <g fill="#455f73">{grid}{ticks}<text x="10" y="15">{escape(unit)}</text><text x="885" y="328" text-anchor="end">mo</text></g>
    {shade}<line x1="{L}" x2="{R}" y1="{y0}" y2="{y0}" stroke="#b62b39" stroke-width="2.5"/>
    <polyline points="{seg(z,bound)}" fill="none" stroke="#6194b6" stroke-width="2" stroke-dasharray="6 4"/>
    <polyline points="{seg(z,mean)}" fill="none" stroke="#1373b8" stroke-width="3"/>{ml}{dot}{hit}
    <line id="cursor" y1="{T}" y2="{B}" stroke="#122e41" stroke-width="1.5"/><circle id="current" r="6" fill="#122e41" stroke="white" stroke-width="2"/>
    </svg><div class="legend">{leg}</div><div class="ctrl"><button id="play">{play}</button><input id="time" aria-label="Time / 시점" type="range" min="0" max="{h}" step="any" value="0"><label for="time">{'시점' if lang=='ko' else 'Month'}</label><label for="motion">{modes[0]}</label><select id="motion"><option value="6500">{modes[1]}</option><option value="11000">{modes[2]}</option><option value="off">{modes[3]}</option></select>{'<button id="jump">'+modes[5]+'</button>' if marker is not None else ''}</div><output id="read" for="time"></output></main>
    <script>
    const d={payload}, q=id=>document.getElementById(id), slider=q('time'), btn=q('play'), read=q('read');
    const play={json.dumps(play)}, pause={json.dumps(pause)}, reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
    const motion=q('motion'), marker=q('crossing'), nextLabel={json.dumps(modes[4])};
    if(reduced) motion.value='off';
    const still=()=>reduced||motion.value==='off';
    let running=false, id, ts, flashed=false;
    function flash(){{if(!marker||still())return;marker.classList.remove('crossing-flash');void marker.getBoundingClientRect();marker.classList.add('crossing-flash');}}
    function resetLabel(){{btn.textContent=still()?nextLabel:play;}}
    motion.onchange=()=>{{stop();if(marker)marker.classList.remove('crossing-flash');}};
    if(q('jump'))q('jump').onclick=()=>{{stop();slider.value=d.crossing;display(d.crossing);flash();}};
    function display(m){{const k=d.x.findIndex(a=>Math.abs(a-m)<1e-5), pred=d.a+d.b*m, xp={L}+({R}-{L})*m/d.xmax,
    yp={B}-({B}-{T})*(pred-d.lo)/(d.hi-d.lo);
    q('cursor').setAttribute('x1',xp);q('cursor').setAttribute('x2',xp);q('current').setAttribute('cx',xp);q('current').setAttribute('cy',yp);
    read.value=m.toFixed(1)+' '+d.words[0]+' · '+d.words[1]+': '+(k>=0?d.y[k].toFixed(3)+' '+d.unit:'—')+
    ' · '+d.words[2]+': '+pred.toFixed(3)+' '+d.unit+' · '+d.words[3]+': '+(d.dir*(d.limit-pred)).toFixed(3)+' '+d.unit;
    }}
    function stop(){{running=false;cancelAnimationFrame(id);resetLabel();}}
    function frame(t){{if(!running)return;if(ts===null)ts=t;const prev=Number(slider.value);let m=prev+Math.min(t-ts,100)*d.h/Number(motion.value);ts=t;
    m=Math.min(m,d.h);slider.value=m;display(m);
    if(!flashed&&d.crossing!==null&&prev<=d.crossing&&m>=d.crossing){{flash();flashed=true;}}
    if(m<d.h)id=requestAnimationFrame(frame);else stop();}}
    slider.oninput=()=>{{stop();display(Number(slider.value));}};
    btn.onclick=()=>{{if(running){{stop();return;}}if(still()){{const next=d.x.find(a=>a>Number(slider.value)&&a<=d.h);slider.value=next??0;display(Number(slider.value));return;}}
    if(Number(slider.value)>=d.h)slider.value=0;running=true;flashed=false;ts=null;btn.textContent=pause;id=requestAnimationFrame(frame);}};
    resetLabel();display(0);
    </script></html>""",height=515,scrolling=False)

def render_stability(lang):
    k=lang=="ko"
    def L(ko,en): return ko if k else en
    st.subheader(L("안정성 추세 · 유연물질 증가","Stability trends · impurity growth"))
    st.caption(L("기준과 교차 시점은 위에, 회귀 검정은 아래에. 제품별 허가 유효기간·분석법 밸리데이션 판정은 아닙니다.","See the criterion and crossing first, then regression checks. Not a marketing shelf-life or analytical-method validation decision."))
    demo=st.toggle(L("가상 배치 예시","Synthetic batch example"),value=True,key="stability_demo")
    if demo:
        st.info(L("가상 데이터와 예시 기준입니다. 실제 제품이나 허가 자료가 아닙니다.","Fictional data and criterion; not a real product or filing."))
        st.caption("25 °C / 60% RH · DEMO pack · Related substance A · %")
        groups=parse(DEMO); unit="%"; limit=.475; direction=1
        st.caption(L("예시 기준 출처: 가상 사례 설정. 실제 설정 근거는 없음.","Criterion source: synthetic example setup; no real justification."))
    else:
        st.warning(L("공개 앱입니다. 가상 데이터 또는 공개가 허용된 비기밀 자료만 입력하세요.", "Public app. Use only synthetic data or non-confidential data cleared for public use."))
        st.caption(L("한 제품·함량·포장·보관조건·시험항목만 입력하세요. 장기·가속 자료, 다른 단위 또는 정량한계 미만 결과를 섞지 마세요. 반복 측정은 원자료를 보존한 뒤 프로토콜에 정한 배치·시점값을 입력하세요.","Use one product, strength, pack, condition and attribute. Do not mix long-term/accelerated data, units or below-quantification values. Preserve replicates; use the protocol-defined batch/time result."))
        identity=st.text_input(L("제품·함량 / 포장 / 장기 보관조건 / 시험항목","Product & strength / pack / long-term condition / attribute"),key="stb_scope")
        unit=st.text_input(L("결과와 기준의 공통 단위","Common unit for values and criterion"),key="stb_unit")
        source=st.text_input(L("안정성 기준 출처 (문서·버전·쪽)","Stability criterion source (document, version, page)"),key="stb_src")
        rationale=st.text_input(L("기준 설정 근거 (별도 문서 또는 설명)","Criterion rationale (separate reference or explanation)"),key="stb_why")
        direction=1 if st.selectbox(L("기준 방향","Criterion direction"),[L("상한 (유연물질 증가)","Upper (impurity growth)"),L("하한 (함량 감소)","Lower (assay decrease)")],key="stb_dir").startswith(("상한","Upper")) else -1
        limit=st.number_input(L("안정성 기준값","Stability criterion"),min_value=0.0,value=None,format="%.6f",key="stb_limit")
        pasted=st.text_area(L("CSV 붙여넣기","Paste CSV"),placeholder=PB,key="stb_csv")
        confirm=st.checkbox(L("결과와 기준의 단위·시험조건·적용 범위를 확인했습니다.","I checked matching units, test conditions and scope."),key="stb_confirm")
        if not all(v.strip() for v in (identity,unit,source,pasted)) or limit is None or not confirm:
            st.warning(L("조건·단위·기준 출처·실측값을 확인하기 전에는 계산을 보류합니다.","Calculation held until scope, units, criterion source and measurements are confirmed."))
            return
        if not rationale.strip():
            st.warning(L("기준 설정 근거 미확인. 그래프는 탐색용이며 유효기간 근거로 사용할 수 없습니다.","Criterion rationale unverified. Exploratory review only; not shelf-life support."))
        try:
            groups=parse(pasted)
        except ValueError as e:
            st.error(str(e));return
    try:
        horizon,fits,earliest,oos=study(groups,limit,direction)
    except ValueError as e:
        st.error(str(e));return
    cards=st.columns(3)
    cards[0].metric(L("안정성 기준","Stability criterion"),f"{'≤' if direction==1 else '≥'} {limit:g} {unit}")
    cards[1].metric(L("첫 신뢰한계 교차","First confidence-limit crossing"),f"{earliest[0]:.1f} mo" if earliest else L("관측 구간 내 없음","None in common window"),help=earliest[1] if earliest else None)
    cards[2].metric(L("공통 관측 종료","Common observed horizon"),f"{horizon:g} mo")
    if oos:
        st.error(L("기준 밖 실측값: ", "Observed outside criterion: ")+f"{oos[1]} · {oos[0]:g} mo. "+L("사용기간 판정 보류. 원자료와 OOS 조사 확인.","Hold shelf-life conclusion. Verify raw data and OOS investigation."))
    if len(groups)<3:
        st.warning(L("3배치 미만. 단일/소수 배치 탐색 결과로, 사용기간 확정에 사용하지 마세요.","Fewer than three batches. Exploratory only; not for assigning shelf life."))
    st.caption(L("배치별 단측 95% 평균 신뢰한계. 가장 이른 교차를 표시하되 장기자료 공통 관측 범위를 넘겨 외삽하지 않습니다. 교차 없음은 유효기간 확정이 아닙니다.","One-sided 95% mean confidence limit by batch. Earliest crossing within common long-term observations only; no extrapolation. No crossing does not establish shelf life."))
    batches=list(groups)
    batch=st.selectbox(L("그래프 배치","Chart batch"),batches,index=batches.index(earliest[1]) if earliest else 0,key="stb_batch_demo" if demo else "stb_batch_data")
    x,y=groups[batch]
    names=st.multiselect(L("탐색용 회귀 비교 (기준 판정과 무관)","Exploratory models (never used for the criterion)"),list(EXTRA),key="stb_models",disabled=len(x)<6)
    if len(x)<6:
        names=[]
    graph(groups,fits,batch,limit,names,horizon,lang,unit,direction)
    st.markdown(L("**선택 배치 관측값**", "**Selected batch observations**"))
    st.caption(L(
        f"입력 기준: {'상한 ≤' if direction == 1 else '하한 ≥'} {limit:g} {unit} · 공통 관측 구간: 0–{horizon:g}개월. 등호는 기준 이내입니다.",
        f"Entered criterion: {'upper ≤' if direction == 1 else 'lower ≥'} {limit:g} {unit} · Common observation window: 0–{horizon:g} months. Equality is within the criterion."
    ))
    st.caption(L("실측값과 입력 기준의 비교입니다. 신뢰한계 교차, OOS 조사 또는 유효기간·밸리데이션 판정과는 별개입니다. 공통 구간 이후의 실측값도 보존합니다.",
                 "Comparison of observations with the entered criterion only. This is separate from confidence-limit crossing, OOS investigation, shelf-life and validation decisions. Observations after the common window are retained."))
    st.dataframe(observation_table(groups,batch,limit,direction,horizon,lang),hide_index=True,width="stretch")
    st.markdown(L(f"[ICH Q1 Step 4 · 안정성 자료의 통계적 평가]({SOURCE}) · 현지 채택 및 적용 요건 별도 확인.",f"[ICH Q1 Step 4 · statistical evaluation]({SOURCE}) · Verify local adoption and applicability separately."))
    summaries=[]
    for b,f in fits.items():
        summaries.append({L("배치","Batch"):b,L("기울기 / 월","Slope / month"):round(float(f["slope"]),6),
            L("기울기 p값 (양측)","Slope p-value (two-sided)"):f["p_value"],
            "R²":round(float(f["r2"]),4) if f["r2"] is not None else None,
            L("교차 (개월)","Crossing (mo)"):round(f["crossing"],2) if f["crossing"] is not None else None,
            L("첫 기준 밖 실측 (개월)","First observed out-of-limit (mo)"):f["observed_oos"]})
    with st.expander(L("배치별 회귀 결과 · 잔차 · 시계열 검증","Batch regression · residuals · time-ordered validation")):
        st.dataframe(pd.DataFrame(summaries),hide_index=True)
        x,y=groups[batch]
        st.caption(L("선택 배치의 잔차: 실측값 − 선형 적합값. p값과 R²만으로 모델 적합성을 판단하지 않습니다.","Selected-batch residuals: observed minus fitted. A p-value and R² alone do not establish model adequacy."))
        st.scatter_chart(pd.DataFrame({"Month":x,"Residual":fits[batch]["residual"]}),x="Month",y="Residual",height=220)
        st.caption(L("잔차에서 곡률·분산 변화·이상치를 확인하세요. 높은 R²만으로 안정성 모델 또는 분석법을 검증할 수 없습니다.","Check residuals for curvature, changing variance and outliers. A high R² alone does not validate the stability model or analytical method."))
        cv=compare(x,y,["OLS",*names])
        if cv:
            st.dataframe(pd.DataFrame(cv),hide_index=True)
            st.caption(L("시간순 검증: 최근 최대 12개 시점을 검증하고 각 예측은 이전 시점만 학습. MAE·RMSE 단위는 입력과 동일. 한 배치 내 탐색이며 별도 배치 외부 검증이 아닙니다.","Rolling-origin check: up to 12 recent holdouts, each trained on earlier time points only. MAE/RMSE use original units. This is within-batch and not external validation."))
        else:
            st.info(L("시간순 모델 비교는 배치에 시점이 6개 이상일 때 표시됩니다.","Time-ordered model comparison needs at least six observations per batch."))
