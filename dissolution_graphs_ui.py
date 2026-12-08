"""Bilingual diagnostic graphics for VCC, separate from submission decisions."""
from hashlib import sha256

import altair as alt
import pandas as pd
import streamlit as st

from dissolution_graphs import DISSOLUTION, VALIDATION, compare, diagnose_grid, parse_csv, validation

Q2 = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q2r2-validation-analytical-procedures"
DEMO_D = ",".join(DISSOLUTION) + "\n" + "\n".join(
    f"DEMO,pH4.5,{role},{lot},{run},U{i},{h},{v+i-2}"
    for role, lot, run, vals in (
        ("reference", "R", "01", [29, 51, 71, 89]), ("reference", "R", "02", [31, 53, 72, 88]),
        ("test", "T", "02", [22, 44, 69, 88]))
    for i in range(1, 4) for h,v in zip((1, 2, 4, 24), vals))
DEMO_V = ",".join(VALIDATION) + "\n" + "\n".join(
    f"DEMO,pH4.5,{level},{run},P{i},I1,{measured},{target}"
    for level, target in (("Low", 5), ("Mid", 10), ("High", 15))
    for run in ("01", "02")
    for i, measured in enumerate((target*0.985, target, target*(1.015 if run=="01" else 1.045)), 1))

def show_grid_issue(rows, method, condition, run, ref, test, lang):
    """Explain why no comparison is calculated without inferring a protocol."""
    ko = lang == 'ko'
    diagnostic = diagnose_grid(rows, method, condition, run, ref, test)
    reason = diagnostic['reason']
    if reason == 'missing_group':
        st.warning('선택한 대조약 또는 시험약 로트의 자료가 없습니다. 비교를 보류합니다.' if ko else
                   'The selected reference or test lot has no data. Comparison is withheld.')
    elif reason == 'insufficient_points':
        st.warning('모든 프로필에 같은 관측 시점이 하나뿐입니다. 비교에는 두 시점 이상이 필요합니다.' if ko else
                   'All profiles have the same single observed time point. At least two are required for comparison.')
    elif reason == 'grid':
        st.warning('프로필의 관측 시점이 일치하지 않습니다. 보간하거나 차이를 계산하지 않습니다.' if ko else
                   'Observed time points differ across profiles. No interpolation or difference is calculated.')
    else:
        raise ValueError('Unexpected comparison failure: ' + reason)
    if reason != 'grid':
        return
    st.caption('아래 미관측 시점은 선택한 모든 프로필에서 실제 관측된 시점의 합집합과 비교한 것입니다. 계획된 시점의 누락이라고 판단하지 않습니다. 최대 20개 예시를 표시하며 건수는 전체입니다.' if ko else
               'Not observed is relative to the union of time points actually observed across the selected profiles; it does not establish a missing planned sample. Up to 20 examples are shown; counts are complete.')
    labels = (['구분','로트','단위체','관측 시점 (h)','합집합 대비 미관측 건수','합집합 대비 미관측 시점 예시 (h)'] if ko else
              ['Role','Lot','Unit','Observed time points (h)','Not observed vs union (count)','Not observed vs union: examples (h)'])
    values = []
    for profile in diagnostic['profiles']:
        role = ({'reference':'대조약','test':'시험약'} if ko else {'reference':'Reference','test':'Test'})[profile['role']]
        values.append([role, profile['lot'], profile['unit'], ', '.join(map(str, profile['observed'])),
                       profile['missing_count'], ', '.join(map(str, profile['missing_examples'])) or '—'])
    st.dataframe(pd.DataFrame(values, columns=labels), hide_index=True, width='stretch')

def render(lang, scope):
    def t(ko,en):
        return ko if lang=="ko" else en
    prefix="dgraph_" + scope
    color=alt.Scale(range=["#0D63AB","#C45120","#38836D","#8553A6","#726034"])
    names={"reference":t("대조약","Reference"),"test":t("시험약","Test")}
    data_source=st.radio(t("그래프 데이터","Chart data"), ("none","demo","own"),
                         format_func=lambda k: {"none":t("선택 안 함","None"),"demo":t("가상 예시","Synthetic example"),"own":t("비기밀 CSV","Non-confidential CSV")}[k],
                         horizontal=True,key=prefix+"_mode")
    if data_source=="none":
        st.info(t("가상 예시를 선택하면 두 그래프를 바로 볼 수 있습니다.","Select the synthetic example to preview the charts."))
        return
    if data_source=="demo":
        st.warning(t("가상 데이터입니다. 일본 제품의 실측값이나 허가 근거가 아닙니다.",
                     "Synthetic data. Not Japanese product measurements or submission evidence."))
    else:
        st.warning(t("공개 앱에는 비기밀 데이터만 입력하세요. 고객 원자료는 승인된 환경에서만 처리하세요.",
                     "Use only non-confidential data in a public app. Handle customer records only in an approved environment."))

    def dataset(kind, fields, demo):
        if data_source=="demo":
            content=demo
        else:
            help_text = (t("포맷: 동일 method/condition은 실제로 같은 시험 조건일 때만 부여합니다. role은 reference 또는 test입니다.",
                           "Use identical method/condition IDs only for genuinely matched methods. Role is reference or test.")
                         if kind=="d" else
                         t("measured와 expected는 동일 단위로, 필요한 공시료·기존 농도 보정을 완료한 값을 넣으세요. prep은 독립 조제, replicate는 반복 주입입니다.",
                           "Use the same units for measured/expected; apply any justified blank or baseline correction before entry. Prep means independent preparation; replicate means repeat injection."))
            st.caption(help_text)
            st.download_button(t("빈 CSV 양식","Blank CSV template"), ",".join(fields)+"\n", f"vcc_{kind}_template.csv", "text/csv",key=prefix+kind+"_template")
            col = st.file_uploader(t("비기밀 CSV 파일","Non-confidential CSV file"),type=["csv"],key=prefix+kind+"_csv",max_upload_size=20)
            if not col:
                return []
            if col.size>400000:
                st.error(t("CSV는 400 KB 이하만 사용할 수 있습니다.","CSV exceeds 400 KB."))
                return []
            try:
                content=col.getvalue().decode("utf-8-sig")
            except UnicodeError:
                st.error(t("UTF-8 CSV만 읽을 수 있습니다.","Use UTF-8 CSV."))
                return []
        try:
            return parse_csv(content, fields)
        except ValueError as exc:
            st.error(t("CSV 확인 필요: ","Check CSV: ") + str(exc))
            return []

    def restrict(rows, key):
        method_condition=sorted({(r["method"], r["condition"]) for r in rows})
        method, condition=st.selectbox(t("시험법 · 조건","Method · condition"),method_condition,
                                      format_func=lambda p: " · ".join(p),key=prefix+key+"_condition")
        return [r for r in rows if (r["method"],r["condition"])==(method,condition)],method,condition

    def graph(chart):
        st.altair_chart(chart, width="stretch")

    xhour=alt.X("hour:Q",title=t("시간 (h)","Time (h)"))
    yd=alt.Y("released_pct:Q", title=t("용출률 (%)","Released (%)"),scale=alt.Scale(zero=True))
    tabs=st.tabs([t("용출 곡선 비교","Dissolution curves"),t("정밀성 · 정확성","Precision · accuracy")])
    with tabs[0]:
        rows=dataset("d",DISSOLUTION,DEMO_D)
        if rows:
            rows,method,condition=restrict(rows,"d")
            refs=[r for r in rows if r["role"]=="reference"]
            if refs:
                lot=st.selectbox(t("반복시험 대조약 로트","Reference lot for repeat runs"),sorted({r["lot"] for r in refs}),key=prefix+"_repeat_lot")
                vals=[dict(r,line=f'{r["run"]} / {r["unit"]}') for r in refs if r["lot"]==lot]
                st.markdown(t("**동일 대조약 로트의 반복 곡선**","**Repeated curves from one reference lot**"))
                if len({r["run"] for r in vals})<2:
                    st.info(t("독립 반복 회차가 아직 하나뿐입니다.","Only one independent run is available."))
                graph(alt.Chart(pd.DataFrame(vals)).mark_line(point=True,opacity=.7).encode(
                      x=xhour,y=yd,color=alt.Color("run:N",title=t("회차","Run"),scale=color),detail="line:N",
                      tooltip=["run:N","unit:N","hour:Q","released_pct:Q"]).properties(height=220))
            runs=sorted({r["run"] for r in refs}&{r["run"] for r in rows if r["role"]=="test"})
            st.markdown(t("**같은 회차의 시험약과 대조약**","**Test and reference in the same run**"))
            if not runs:
                st.info(t("동일 시험법·조건·회차에 두 제품이 있어야 비교할 수 있습니다.",
                          "A comparison requires both products in the same method, condition and run."))
            else:
                run=st.selectbox(t("비교 회차","Matched run"),runs,key=prefix+"_run")
                ref=st.selectbox(t("대조약 로트","Reference lot"),sorted({r["lot"] for r in refs if r["run"]==run}),key=prefix+"_ref")
                test=st.selectbox(t("시험약 로트","Test lot"),sorted({r["lot"] for r in rows if r["run"]==run and r["role"]=="test"}),key=prefix+"_test")
                try:
                    vals,counts=compare(rows,method,condition,run,ref,test)
                except ValueError as exc:
                    if str(exc) not in ('grid', 'missing_group'):
                        raise
                    show_grid_issue(rows,method,condition,run,ref,test,lang)
                else:
                    frame=pd.DataFrame(vals)
                    st.caption(f'{names["reference"]} n={counts["reference"]} · {names["test"]} n={counts["test"]}')
                    raw=pd.DataFrame([dict(r,product=names[r["role"]],line=f'{r["role"]} / {r["unit"]}')
                                      for r in rows if r["run"]==run and (r["role"],r["lot"]) in {("reference",ref),("test",test)}])
                    average=frame.melt(id_vars="hour",value_vars=["reference","test"],var_name="role",value_name="released_pct")
                    average["product"]=average["role"].map(names)
                    cmap=alt.Color("product:N",title=t("제품","Product"),scale=alt.Scale(domain=[names["reference"],names["test"]],range=["#0D63AB","#C45120"]))
                    individual=alt.Chart(raw).mark_line(opacity=.22).encode(x=xhour,y=yd,color=cmap,detail="line:N",tooltip=["product:N","unit:N","hour:Q","released_pct:Q"])
                    avg=alt.Chart(average).mark_line(point=True,strokeWidth=3).encode(x=xhour,y=yd,color=cmap,tooltip=["product:N","hour:Q","released_pct:Q"])
                    graph((individual+avg).properties(height=230))
                    zero=alt.Chart(pd.DataFrame({"baseline":[0]})).mark_rule(color="#727C89",strokeDash=[4,3]).encode(y="baseline:Q")
                    delta=alt.Chart(frame).mark_line(point=True,color="#79439E").encode(x=xhour,y=alt.Y("delta:Q",title=t("시험약 − 대조약 (%p)","Test − reference (pp)")),tooltip=["hour:Q","reference:Q","test:Q","delta:Q"])
                    graph((zero+delta).properties(height=190))
                    st.caption(t("가는 선: 개별 캡슐 · 굵은 선: 평균. 관측 차이이며 f₂, 생동성 또는 허가 판정이 아닙니다.",
                                 "Thin: individual units. Thick: means. Observed differences only, not f₂, BE or a filing decision."))
    with tabs[1]:
        st.link_button(t("ICH Q2(R2) 공식 지침","ICH Q2(R2) official guidance"),Q2)
        rows=dataset("v",VALIDATION,DEMO_V)
        if not rows:
            return
        rows,method,condition=restrict(rows,"v")
        vscope = prefix + "_" + sha256(repr((data_source, method, condition)).encode()).hexdigest()[:12]
        try:
            detail,summary=validation(rows)
        except ValueError:
            st.error(t("같은 수준·회차의 기준값이 일치하지 않습니다.","Expected values differ within a level and run."))
            return
        st.caption(t("반복 주입은 조제별로 평균한 뒤 집계합니다. RSD는 회차 내 독립 조제의 반복정밀성입니다. 회차 간 결과는 진단용이며 중간정밀성의 공식 판정을 계산하지 않습니다.",
                     "Repeat injections are averaged by preparation. RSD shows within-run repeatability of independent preparations. Run-to-run graphics are diagnostic, not a formal intermediate-precision result."))
        a,b,c=st.columns(3)
        source=st.text_input(t("허용범위 출처 (문서·위치)","Acceptance limits source (document and location)"),key=vscope+"_v_source")
        rsd=a.number_input(t("RSD 상한 (%)","RSD limit (%)"),min_value=0.,value=None,key=vscope+"_rsd")
        low=b.number_input(t("회수율 하한 (%)","Recovery lower limit (%)"),min_value=0.,value=None,key=vscope+"_rlo")
        high=c.number_input(t("회수율 상한 (%)","Recovery upper limit (%)"),min_value=0.,value=None,key=vscope+"_rhi")
        limits_allowed=data_source=="own" and bool(source.strip())
        show_rsd=limits_allowed and rsd is not None
        show_rec=limits_allowed and low is not None and high is not None and low<=high
        if not (show_rsd and show_rec):
            st.info(t("기준값·출처가 모두 있는 항목만 입력 기준과 비교합니다. 가상 예시로는 판정하지 않습니다.",
                      "Criteria comparisons require documented numerical limits. Synthetic examples never produce a verdict."))
        frame=pd.DataFrame(summary)
        levels=alt.X("level:N",title=t("농도 수준","Level"))
        run_color=alt.Color("run:N",title=t("회차","Run"),scale=color)
        st.markdown(t("**정밀성: 회차별 RSD**","**Precision: within-run RSD**"))
        bars=alt.Chart(frame).mark_bar().encode(x=levels,xOffset="run:N",y=alt.Y("rsd:Q",title="RSD (%)"),color=run_color,tooltip=["level:N","run:N","n:Q","rsd:Q"])
        guide=lambda val: alt.Chart(pd.DataFrame({"limit":[val]})).mark_rule(color="#C45120",strokeDash=[4,3]).encode(y="limit:Q")
        if show_rsd: bars=bars+guide(rsd)
        graph(bars.properties(height=200))
        st.markdown(t("**정확성: 조제별 회수율**","**Accuracy: recovery per preparation**"))
        scatter=alt.Chart(pd.DataFrame(detail)).mark_circle(size=75,opacity=.8).encode(x=levels,xOffset="run:N",y=alt.Y("recovery:Q",title=t("회수율 (%)","Recovery (%)"),scale=alt.Scale(zero=False)),color=run_color,tooltip=["level:N","run:N","prep:N","expected:Q","measured:Q","recovery:Q"])
        center=alt.Chart(pd.DataFrame({"target":[100]})).mark_rule(color="#727C89",strokeDash=[4,3]).encode(y="target:Q")
        scatter=scatter+center
        if show_rec: scatter=scatter+guide(low)+guide(high)
        graph(scatter.properties(height=210))
        for row in summary:
            if show_rsd:
                row["RSD limit check"]=(t("판정 보류","Pending") if row["rsd"] is None else
                    t("입력 기준 이내","Within entered limit") if row["rsd"]<=rsd else t("입력 기준 벗어남","Outside entered limit"))
            if show_rec:
                row["Mean recovery check"]=(t("입력 기준 이내","Within entered limit") if low<=row["mean_recovery"]<=high else t("입력 기준 벗어남","Outside entered limit"))
        if show_rsd or show_rec:
            st.caption(t("비교 대상: 회차 내 RSD 및 회차별 평균 회수율. 전체 밸리데이션 적합 판정이 아닙니다.",
                         "Checks cover within-run RSD and mean recovery only. No overall validation status is assigned."))
        st.dataframe(pd.DataFrame(summary).drop(columns=["method","condition"]),hide_index=True)
