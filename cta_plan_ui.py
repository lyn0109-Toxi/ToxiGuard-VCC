"""Bilingual CTA protocol views, shared by Streamlit and offline HTML."""
from __future__ import annotations

import re
from ctd_qos_ui import CSS as QUALITY_CSS, _e, _img, _loc, _num, _table, _text

VIEWS = {
    "overview": ("시험 개요","Overview"),
    "allocation": ("배정·방문","Allocation & visits"),
    "analysis": ("평가변수·통계","Endpoints & statistics"),
    "safety": ("참여자 보호","Participant protection"),
    "evidence": ("심사 근거","Evidence"),
}
COLORS = ("#16699C", "#00816D", "#93569f", "#AF640F", "#5252A3", "#5B753C")
REF = "https://database.ich.org/sites/default/files/ICH_E6%28R3%29_Step4_FinalGuideline_2025_0106.pdf#page=68"
CSS = QUALITY_CSS + """
.cta{--blue:#155e8c;--ink:#143954;--muted:#516b7b;--line:#dce7ec;color:var(--ink);font-size:15px}
.cta .q-card{padding:18px 20px;border-color:#d2e2eb;box-shadow:0 2px 4px #14395405}
.cta .q-k{color:var(--blue);letter-spacing:.045em;margin-bottom:5px}
.cta .q-h{margin:0 0 11px;color:var(--ink)}
.cta .ct-band{border-radius:12px;padding:13px 18px;margin-bottom:12px;background:linear-gradient(100deg,#103e5d,#125575 72%,#106668);color:white}
.cta .ct-band b{font-size:18px;line-height:1.38;color:white}
.cta .ct-band small{font-size:13px;line-height:1.4;color:#d4ecf4}
.cta .ct-band .q-tag{background:#dcf6ef;color:#12594c;letter-spacing:0}
.cta .ct-title{font-size:14px;color:#e4f2fa;margin-top:4px}
.cta .ct-label{font-weight:650;font-size:13px;color:var(--blue)}
.cta .ct-sum{display:grid;grid-template-columns:repeat(var(--count,4),minmax(0,1fr));gap:12px;margin:0 0 14px}
.cta .ct-sum>div{background:#f3f8fb;padding:11px 16px;border:1px solid #e0eaf0;border-radius:10px}
.cta .ct-num{font-size:25px;letter-spacing:-.03em;font-weight:740;line-height:1.32;color:#104d74;margin:2px 0}
.cta .ct-src{font-size:12px;color:var(--muted);font-weight:450;line-height:1.45;margin-top:2px}
.cta .ct-f{border-top:1px solid var(--line);padding:9px 0 7px;line-height:1.5}
.cta .ct-f .ct-label{margin-bottom:3px}
.cta .ct-f:last-child{padding-bottom:0}
.cta .ct-f .ct-src{margin-left:5px}
.cta .ct-split{display:flex;align-items:stretch;overflow:hidden;border-radius:7px;margin:13px 0 8px}
.cta .ct-split>div{height:23px;min-width:0}
.cta .ct-legend{display:flex;gap:5px 18px;flex-wrap:wrap;justify-content:space-between;margin-bottom:7px}
.cta .ct-legend .q-key{font-size:14px;margin:0}
.cta .ct-cue{background:#edf6fb;border-radius:9px;padding:10px 13px;margin:9px 0;color:#174d70;font-size:14px}
.cta .ct-flag{background:#fff1e6;color:#95401a}
.cta .q-muted,.cta .q-note{color:var(--muted)}
.cta table.q-table{font-size:14px;line-height:1.45;color:var(--ink)}
.cta table.q-table th{background:#edf5fa;color:#285575}
.cta .ct-flow{display:flex;gap:0;list-style:none;margin:12px 0 16px;padding:0}
.cta .ct-stop{display:grid;grid-template-columns:1fr 30px 1fr;align-items:center;flex:1;text-align:center}
.cta .ct-stop:before,.cta .ct-stop:after{content:"";height:2px;background:#95c5ce}
.cta .ct-stop:before{grid-area:1/1}.cta .ct-stop span{grid-area:1/2}.cta .ct-stop:after{grid-area:1/3}
.cta .ct-stop:first-child:before,.cta .ct-stop:last-child:after{background:transparent}
.cta .ct-stop span{font-size:13px;line-height:30px;font-weight:750;border-radius:50%;color:white;background:#146588}
.cta .ct-stop:last-child span{background:#00816d}
.cta .ct-stop b{grid-column:1/4;color:#244a61;font-size:14px;margin:5px 2px 0;align-self:start}
.cta .ct-analysis .q-text td:first-child{width:32%}
.cta .ct-analysis .q-text td:last-child{min-width:66px}
.cta .ct-check{display:grid;grid-template-columns:minmax(100px,1fr) auto;align-items:center;gap:8px;border-top:1px solid var(--line);padding:9px 0}
.cta .ct-check .ct-src{margin-top:2px}
.cta .q-tag{display:inline-block;white-space:normal}
.cta .ct-code{padding:3px 8px;border-radius:5px;background:#e9f1f6;color:#345568;font-size:12px;font-weight:600}
.cta .ct-rule{border-left:3px solid #158875;padding:6px 12px;margin:12px 0 4px;font-size:14px;background:#eff9f6;color:#174a4b}
.cta .ct-matrix{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px;margin:10px 0}
.cta .ct-matrix>div{background:#edf6fa;border-radius:8px;padding:10px 12px}
.cta .ct-matrix b{font-size:19px;color:var(--blue);display:block}
.cta .ct-matrix small{color:var(--muted);font-size:13px}
.cta .q-scroll{margin-bottom:4px}
@container(max-width:680px){.cta .ct-sum{grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}.cta .ct-band{padding:12px}.cta .ct-sum>div{padding:9px 10px}.cta .q-card{padding:14px}.cta .ct-num{font-size:21px}.cta .ct-stop b{font-size:12px}}
"""


def _flow_chart(table, lang):
    """Render a crossover only for two exact, reversed treatment sequences."""
    ko = lang == "ko"
    rows = table["rows"]
    # The tabular source remains visible on the allocation page for long labels.
    if any(len(label)>13 for row in rows for label in row["cells"][2:]) or any(len(row["cells"][0])>9 for row in rows):
        return ""
    svg = _text(42,16,"순서" if ko else "Sequence",bold=True)
    for x,heading in zip((182,456),table["header"][2:]):
        svg += _text(x,16,_e(heading),bold=True)
    for j,row in enumerate(rows):
        group,_,p1,p2=row["cells"]
        color=COLORS[j]
        y=50+j*65
        z=115-j*65
        svg+=_text(43,y+5,_e(group),color=color,bold=True)
        path=f'M261 {y} C314 {y},324 {z},377 {z}'
        svg+=f'<path d="{path}" fill="none" stroke="white" stroke-width="8"/>'
        svg+=f'<path d="{path}" fill="none" stroke="{color}" stroke-width="3"/>'
        svg+=f'<path d="M367 {z-5}l11 5 -11 5Z" fill="{color}"/>'
        for x,v,label in ((182,y,p1),(456,z,p2)):
            svg+=f'<rect x="{x-76}" y="{v-20}" width="152" height="40" rx="9" fill="{color}" fill-opacity=".09" stroke="{color}"/>'
            svg+=_text(x,v+5,_e(label),color=color,bold=True)
    alt=" · ".join(r["cells"][0]+"　"+" → ".join(r["cells"][2:]) for r in rows)
    return _img(svg,143,_e(alt))


def _card(label,title,body):
    return '<article class="q-card"><div class="q-k">'+label+'</div><div class="q-h">'+title+'</div>'+body+'</article>'


def _grid(*cards):
    return '<div class="q-grid">'+"".join(cards)+'</div>'


def _cue(txt,warn=False):
    return '<div class="ct-cue'+(' ct-flag' if warn else '')+'">'+txt+'</div>'


class _Plan:
    def __init__(self,doc,lang):
        self.doc=doc
        self.lang="ko" if lang=="ko" else "en"
        self.fields=doc["fields"]
        self.tables=doc["tables"]
        self.a=doc["allocation"]
        self.n=doc["target_n"]
        self.ci=doc["planned_ci_pct"]
        self.people=self.t("명","")
        self.na=self.t("미식별","Unresolved")

    def t(self,ko,en):
        return ko if self.lang=="ko" else en

    def vals(self,k):
        return self.fields.get(k,{}).get("values",[])

    def one(self,k):
        values=self.vals(k)
        return _e(values[0]["text"]) if len(values)==1 else ""

    def loc(self,source):
        v=_loc(source,self.lang)
        return re.sub(r"^Paragraph (\d+)$", r"문단 \1",v) if self.lang=="ko" else v

    def ref(self,k):
        if k in self.tables:
            return self.loc(self.tables[k]["source"])
        return self.loc(self.vals(k)[0]["source"]) if self.vals(k) else ""

    def line(self,k,label=None,*,compact=False):
        title=label or self.fields.get(k,{}).get(self.lang)
        if not title:
            return ""
        out='<div class="ct-f"><div class="ct-label">'+_e(title)+'</div>'
        vals=self.vals(k)
        for item in vals[:1 if compact else 5]:
            ref=self.loc(item["source"])
            out+='<div>'+_e(item["text"])+(' <span class="ct-src">'+ref+'</span>' if ref else '')+'</div>'
        if not vals:
            out+='<span class="ct-src">'+self.t("이 문서에서 해당 항목을 구분하지 못했습니다.","No distinct statement identified in this file.")+'</span>'
        elif len(vals)>(1 if compact else 5):
            out+='<div class="ct-src">'+self.t(f"원문 기재 {len(vals)}건 중 일부만 표시합니다.",f"Showing a selection of {len(vals)} source statements.")+'</div>'
        return out+'</div>'

    def excerpt(self,k):
        item=self.doc["excerpts"].get(k)
        if not item:
            return ""
        return '<div class="ct-rule">'+_e(item["text"])+' <span class="ct-src">'+self.loc(item["source"])+'</span></div>'

    def data_table(self,k):
        tab=self.tables.get(k)
        if not tab:
            return ""
        h=[_e(v) for v in tab["header"]]
        rows=[[_e(v) for v in r["cells"]] for r in tab["rows"]]
        if k=="allocation":
            h.insert(2,self.t("구성비","Share"))
            for row,pct in zip(rows,self.a["shares_pct"]):
                row.insert(2,_num(pct,1)+"%")
        return _table(h,rows,True)+'<div class="ct-src">'+self.t("원문　","Source　")+self.ref(k)+'</div>'

    def header(self):
        t=self.t
        bits=[self.one("study_id") or _e(self.doc["name"])]
        if self.one("version"):
            bits.append(t("판본 ","Version ")+self.one("version"))
        if self.one("phase"):
            phase=self.one("phase")
            bits.append(t(phase+"상","Phase "+phase) if re.fullmatch(r"[1-4IV]+",phase) else phase)
        badge=t("시험계획","Protocol plan")
        if self.doc["marked_fictional"]:
            badge+=t(" · 가상 사례"," · Fictional")
        subtitle=self.one("objective") or self.one("study_title") or self.one("design")
        if len(subtitle)>185:
            subtitle=self.one("product")
        out='<div class="ct-band"><div class="q-row"><b>'+"　·　".join(bits)+'</b><span class="q-tag">'+badge+'</span></div>'
        if subtitle:
            out+='<div class="ct-title">'+subtitle+'</div>'
        out+='</div>'
        if self.a and self.a["difference"] not in (0,None):
            out+=_cue(t(f'계획 인원 불일치　등록 목표 {self.n}명과 배정표 합계 {self.a["total"]}명의 차이는 {abs(self.a["difference"])}명입니다. ',
                        f'Allocation mismatch　Target {self.n}, allocation total {self.a["total"]}, absolute difference {abs(self.a["difference"])}. ')+self.ref("sample_size")+"　/　"+self.ref("allocation"),True)
        if self.doc["partial"] or self.doc["multiple_versions"]:
            out+=_cue(t("일부 추출이 제한되었거나 시험 번호·판본이 여러 개입니다. 표 합산을 보류했습니다.",
                        "Partial extraction or multiple identifiers/versions. Table totals withheld."),True)
        if self.doc.get("mixed_allocation"):
            rows = " · ".join(_e(" / ".join(row["cells"])) + " (" + self.loc(row["source"]) + ")"
                              for row in self.doc["mixed_allocation"])
            out += _cue(t("다른 시험이나 실적이 포함됐을 수 있습니다. 현재 시험의 계획 인원을 확인할 때까지 배정 합계와 비율을 보류합니다. ",
                          "Check for historical or observed counts. Allocation totals and ratios are on hold until the planned population is verified. ") + rows, True)
        if self.doc["withheld"]:
            labels={"allocation":t("배정표","Allocation"),"sample_size":t("등록 목표","Target"),
                    "visits":t("방문표","Visits"),"analysis":t("분석표","Analysis table"),"confidence":t("신뢰수준","Confidence level")}
            items=[]
            for k in self.doc["withheld"]:
                refs=self.doc["withheld_refs"].get(k,[])
                source=", ".join(self.loc(r) for r in refs) or self.ref("statistics" if k=="confidence" else k)
                items.append(labels[k]+(" ("+source+")" if source else ""))
            out+=_cue(t("수치 요약 보류　","Summary withheld　")+" · ".join(items)+t("　원문의 범위, 중복과 판독 상태를 확인하세요.","　Check scope, duplicates and source quality."),True)
        return out

    def stats(self):
        t=self.t
        data=[]
        if self.n:
            data.append((t("등록 목표","Enrollment target"),str(self.n)+self.people,self.ref("sample_size")))
        if self.a and len(self.a["sizes"])>=2:
            ratio=" : ".join(map(str,self.a["ratio"]))
            if len(ratio)<=13:
                data.append((t("계획 배정 비율","Planned ratio"),ratio,self.ref("allocation")))
        if "visits" in self.tables:
            n=len(self.tables["visits"]["rows"])
            data.append((t("예정 방문","Listed visits"),str(n)+t("회",""),self.ref("visits")))
        if self.ci:
            data.append((t("계획 신뢰수준","Planned CI level"),_num(self.ci)+"%",self.ref("statistics")))
        if not data:
            return ""
        return '<div class="ct-sum" style="--count:'+str(len(data))+'">'+''.join(
            f'<div><div class="ct-label">{label}</div><div class="ct-num">{n}</div><div class="ct-src">{src}</div></div>'
            for label,n,src in data)+'</div>'

    def distribution(self,detail=False):
        a,t=self.a,self.t
        if not a:
            return self.line("sample_size",t("대상자 수 기재","Sample size as stated"))+self.line("arms",t("군 구성","Groups"))
        rows=self.tables["allocation"]["rows"]
        body=""
        if len(rows)<=6:
            bars,legend="",""
            for j,(row,n,pct) in enumerate(zip(rows,a["sizes"],a["shares_pct"])):
                bars+=f'<div style="flex:{n};background:{COLORS[j]}"></div>'
                legend+=f'<span class="q-key"><i style="background:{COLORS[j]}"></i>'+_e(row["cells"][0])+f'　{n}{self.people} · '+_num(pct,1)+'%</span>'
            body+='<div class="ct-split">'+bars+'</div><div class="ct-legend">'+legend+'</div>'
        if a["difference"]==0:
            body+='<div class="ct-src">'+t(f'배정표 합계 {a["total"]}명과 등록 목표가 일치합니다.',f'Planned allocation total {a["total"]} matches the enrollment target.')+'</div>'
        else:
            body+='<div class="ct-src">'+t(f'구성비의 분모는 배정표 합계 {a["total"]}명입니다.',f'Shares use the listed total of {a["total"]}.')+'</div>'
        chart=_flow_chart(self.tables["allocation"],self.lang) if a["two_way_switch"] else ""
        body+=chart
        if detail or not chart:
            body+=self.data_table("allocation")
        if detail and a["planned_period_slots"]:
            body+=_cue(t(f'모두 완료할 경우 {self.n}명 × {a["period_count"]}기간 = {a["planned_period_slots"]}건의 참여자별 기간 기록을 예상합니다. 한 사람이 여러 기간에 참여합니다.',
                          f'If all complete, {self.n} participants × {a["period_count"]} periods = {a["planned_period_slots"]} planned participant-periods. The same participants contribute repeatedly.'))
        return body

    def visits(self,detail=False):
        t=self.t
        tab=self.tables.get("visits")
        body=self.line("duration")
        if tab and len(tab["rows"])<=6:
            body+='<div class="ct-flow">'+''.join('<div class="ct-stop"><span>'+str(i)+'</span><b>'+_e(row["cells"][0])+'</b></div>' for i,row in enumerate(tab["rows"],1))+'</div>'
        if tab:
            body+='<div class="ct-src">'+t("방문표 순서로 표시했습니다. 간격은 실제 일수를 뜻하지 않습니다.","Source order only. Spacing does not represent elapsed days.")+'</div>'
        if tab and (detail or len(tab["rows"])>6):
            body+=self.data_table("visits")
        else:
            body+=self.line("visits",t("방문 일정","Visit schedule"),compact=True)
        return body

    def overview(self):
        t=self.t
        first=self.line("design",t("설계","Design"),compact=True)+self.distribution()
        second=self.visits()+self.line("primary_endpoint",t("일차 평가변수","Primary endpoints"),compact=True)
        if not self.ci:
            second+=self.line("statistics",compact=True)
        return self.stats()+_grid(_card(t("01　/　참여자 배정","01　/　Allocation"),t("두 순서군의 교차 설계","Two-sequence crossover") if self.a and self.a["two_way_switch"] else t("시험 설계와 인원","Design and sample size"),first),
                                 _card(t("02　/　시험 절차","02　/　Study procedures"),t("방문 일정과 평가 목표","Visits and endpoints"),second))

    def allocation(self):
        t=self.t
        first=self.distribution(True)+self.line("sample_size")+self.line("arms")
        second=self.visits(True)+self.line("dose")+self.line("route")+self.line("schedule")
        if "batch" in self.doc["excerpts"]:
            first+='<div class="ct-label">'+t("시험제 관련 원문","Investigational product statement")+'</div>'+self.excerpt("batch")
        return _grid(_card("B.4　/　"+t("시험 설계","Trial design"),t("배정 인원과 순서","Planned groups and sequence"),first),
                     _card(t("방문표와 투여 계획","Visit and treatment plan"),t("방문별 확인 사항","Assessments by visit"),second))

    def analysis(self):
        t=self.t
        a=self.line("objective",t("시험 목적","Objective"))+self.line("primary_endpoint",t("일차 평가변수","Primary endpoints"))+self.line("secondary_endpoint",t("이차 평가변수","Secondary endpoints"))
        a+=self.line("statistics",t("분석 방법","Statistical methods"))
        b=""
        if self.ci:
            b+='<div class="ct-matrix"><div><b>'+_num(self.ci)+'%</b><small>'+t("계획된 신뢰구간의 신뢰수준","Planned confidence level")+'</small></div><div><b>'+t("계획 단계","Planned")+'</b><small>'+t("추정치·구간 경계 산출 보류","No estimate or interval computed")+'</small></div></div>'
        b+='<div class="ct-analysis">'+self.data_table("analysis")+'</div>'
        b+=_cue(t("신뢰수준은 분석에 사용할 설정입니다. 이 계획 요약에서는 관찰값을 이용한 효과 추정이나 동등성 판정을 하지 않습니다.",
                  "A confidence level specifies a planned method. This review does not estimate effects or assess equivalence."))
        b+=self.line("sample_size",t("표본 수 기재","Planned sample size"))
        b+=self.excerpt("size_basis") or _cue(t("표본 수 산출 근거가 되는 가정과 검정력 계산을 원문 또는 별도 통계분석계획서에서 확인하세요.","Check sample size assumptions and power in the protocol or statistical analysis plan."))
        return _grid(_card("B.3–4　/　"+t("목적과 설계","Purpose and design"),t("무엇을 어떻게 비교하나","What will be compared?"),a),
                     _card("B.10　/　"+t("통계적 고려사항","Statistical considerations"),t("예정 분석표와 해석 범위","Planned analyses and interpretation"),b))

    def safety(self):
        t=self.t
        a="".join(self.line(key,t(ko,en)) for key,ko,en in [
            ("population","모집 대상","Population"),("indication","대상 질환","Indication"),("inclusion","선정 기준","Inclusion"),
            ("exclusion","제외 기준","Exclusion"),("consent","설명과 동의","Informed consent")])
        b=self.line("safety_monitoring",t("안전성 평가","Safety monitoring"))+self.line("stopping_rules",t("중단·탈락 기준","Stopping and withdrawal"))
        for key,ko,en in [("reporting","이상사례를 누가, 언제, 어떤 절차로 보고합니까?","Who reports adverse events, when and how?"),
                          ("followup","이상사례 발생 후 추적 관찰 방법과 기간은 어디에 정의되어 있습니까?","Where are adverse event follow-up methods and duration defined?")]:
            b+=self.excerpt(key) or _cue(t(ko,en))
        b+='<div class="ct-src">'+t("안전성 평가 항목과 보고 계획을 검토합니다. 이상사례 발생률은 산출하지 않습니다.","Review of planned monitoring and reporting only. No adverse event rate is derived.")+'</div>'
        return _grid(_card(t("대상자 선정과 동의","Selection and consent"),t("누가 참여할 수 있나","Who may participate?"),a),
                     _card("B.9　/　"+t("안전성 평가","Safety assessment"),t("안전 확인과 참여 중단","Monitoring and withdrawal"),b))

    def evidence(self):
        t=self.t
        a=self.line("study_title")+self.line("study_id")+self.line("version")+self.line("product")+self.line("phase")+self.line("design")
        a+=self.excerpt("batch")
        checks=[
            ("size_basis","목표 인원 산출 근거","Sample size rationale"),
            ("population_set","통계 분석 대상군","Analysis populations"),
            ("missing_data","결측 자료 처리 방법","Handling missing data"),
            ("decision","통계적 판단 기준","Decision criteria"),
            ("reporting","이상사례 보고 절차","Adverse event reporting"),
            ("followup","이상사례 추적 관찰","Adverse event follow-up")]
        if (self.a and self.a["two_way_switch"]) or re.search(r"교차|cross.?over",self.one("design"),re.I):
            checks.append(("washout","기간 사이 휴약기","Washout between periods"))
        b=""
        for k,ko,en in checks:
            hit=self.doc["excerpts"].get(k)
            status='<span class="q-tag">'+t("관련 문구","Related text")+'</span>' if hit else '<span class="ct-code">'+t("원문 확인","Verify source")+'</span>'
            b+='<div class="ct-check"><b>'+t(ko,en)+'</b>'+status+'</div>'+self.excerpt(k)
        b+=_cue(t("관련 문구는 원문을 찾기 위한 단서입니다. 미식별 항목은 계획서 본문과 별첨을 대조하세요. 제출자료의 완전성이나 승인 여부를 판정하지 않습니다.",
                  "Matches locate source language. Check the protocol and annexes for unresolved items. Neither dossier completeness nor authorization is determined."))
        return _grid(_card(t("시험 식별","Identification"),t("시험 번호와 판본 대조","Trial identifiers and version"),a or _e(self.doc["name"])),
                     _card(t("심사 질문","Review questions"),t("근거를 더 확인할 항목","Items to verify"),b))

    def body(self,key):
        t=self.t
        footer=t("계획서에 기재된 설계와 예정 인원입니다. 실제 등록·투여·효과·안전성 결과는 이 요약에서 집계하지 않습니다.",
                 "Protocol design and planned enrollment only. Actual enrollment, dosing, efficacy and safety outcomes are not aggregated here.")
        if self.doc["excluded_facts"]:
            footer+=t(f'　출처나 상태 확인이 필요한 기재 {self.doc["excluded_facts"]}건을 제외했습니다.',f'　{self.doc["excluded_facts"]} statements held for source or status review.')
        content=getattr(self,key)()
        return '<div class="qos cta">'+self.header()+content+'<div class="q-note">'+footer+'</div></div>'


def offline_report(doc,lang="ko"):
    view=_Plan(doc,lang)
    t=view.t
    title=t("CTA 임상시험계획 검토","CTA protocol review")
    links,panels,active=[],[],[]
    for k,labels in VIEWS.items():
        label=t(*labels)
        links.append(f'<a href="#{k}">{label}</a>')
        panels.append(f'<section id="{k}"><h2>{label}</h2>'+view.body(k)+'</section>')
        active.append(f'body:has(#{k}:target) nav a[href="#{k}"]')
    active.append('body:not(:has(section:target)) nav a:first-child')
    style=CSS+"""
    body{margin:0;background:#f4f8fb;color:#143954;font:16px/1.45 -apple-system,BlinkMacSystemFont,"Apple SD Gothic Neo","Malgun Gothic",sans-serif}
    header div,main,nav div,footer{width:min(94%,1350px);margin:auto}
    header{padding:18px 0;color:white;background:#10334c}header div{display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center}
    header b{color:#94dddb;letter-spacing:.1em}header span{color:#cde0eb;font-size:15px;overflow-wrap:anywhere}
    h1{font-size:24px;margin:0}nav{position:sticky;top:0;z-index:5;background:white;border-bottom:1px solid #d3e3eb}
    nav div{display:flex;gap:24px;overflow:auto}nav a{display:block;color:#155e8c;font-weight:650;white-space:nowrap;padding:14px 0;text-decoration:none}
    section{margin:20px 0 14px;scroll-margin-top:66px}h2{font-size:21px;letter-spacing:-.03em;margin:0 0 12px}
    footer{font-size:13px;color:#516b7b;padding:0 0 18px}footer a{color:#155e8c}
    @media screen{
      @supports selector(body:has(section:target)){
        section{scroll-margin-top:100vh}
        main:has(section:target) section:not(:target),main:not(:has(section:target)) section:not(:first-child){display:none}
        """+",".join(active)+"""{box-shadow:inset 0 -3px #167d8a;color:#10334c}
      }
    }
    @media(min-width:1600px) and (min-height:960px){
      header div,main,nav div,footer{width:min(92%,1500px)}
      .cta .q-grid{gap:20px}.cta .q-card{padding:21px 24px}.cta .q-h{font-size:21px}
      .cta .ct-label,.cta .ct-cue,.cta .ct-title,.cta .ct-legend .q-key,.cta .q-table th,.cta .q-k{font-size:15px}
      .cta .ct-src,.cta .q-note,.cta .q-tag{font-size:14px}.cta,.cta table.q-table,.cta .ct-rule{font-size:16px}
    }
    @media(max-width:700px){nav div{gap:14px}h1{font-size:19px}nav a{font-size:14px}}
    @media print{nav{display:none}section+section{break-before:page}tr,.ct-f,.ct-rule,.ct-cue{break-inside:avoid}
      .cta .q-grid{display:block}.cta .q-card{margin-bottom:12px;overflow:visible}
      .cta .q-scroll{overflow:visible}.cta,.cta table.q-table{font-size:12px}*{print-color-adjust:exact}}
    """
    return ('<!doctype html><html lang="'+view.lang+'"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src data:; style-src \'unsafe-inline\'">'
            '<title>'+title+'　/　'+_e(doc["name"])+'</title><style>'+style+'</style></head><body>'
            '<header><div><b>VCC　/　PROTOCOL</b><h1>'+title+'</h1><span>'+_e(doc["name"])+'</span></div></header>'
            '<nav><div>'+"".join(links)+'</div></nav><main>'+"".join(panels)+'</main><footer>'+
            t("구성 참고　","Structure　")+'<a href="'+REF+'">ICH E6(R3) · Appendix B</a></footer></body></html>')


def render(bundle,lang,signature):
    import streamlit as st
    docs=bundle["documents"]
    if not docs:
        return
    prefix="cta_plan_"+signature[:12]
    idx=0
    if len(docs)>1:
        idx=st.selectbox("분석할 임상시험계획서" if lang=="ko" else "Protocol for analysis",range(len(docs)),
                         format_func=lambda i:f'{i+1}. {docs[i]["name"]}',key=prefix+"_source")
    doc=docs[idx]
    view=_Plan(doc,lang)
    col,save=st.columns([3.7,1],vertical_alignment="center")
    key=col.pills(view.t("CTA 임상시험계획 검토","CTA protocol review"),list(VIEWS),
                  format_func=lambda k:view.t(*VIEWS[k]),default="overview",key=prefix+"_"+str(idx)) or "overview"
    save.download_button(view.t("계획 요약 저장","Save plan review"),offline_report(doc,lang),
                         file_name="VCC_CTA_Plan_"+doc["document_id"][:10]+".html",mime="text/html",
                         key=prefix+"_save_"+str(idx),on_click="ignore",width="stretch")
    st.html("<style>"+CSS+"</style>"+view.body(key))
