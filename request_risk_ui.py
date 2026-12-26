"""Session-only, bilingual D-7 register shared by document review and intake."""
from datetime import datetime, timedelta, timezone

import streamlit as st

import request_risk as risk

KEY="_vcc_request_history"
KST=timezone(timedelta(hours=9))


def _clear():
    for key in list(st.session_state):
        if key==KEY or key.startswith("vcc_d7_"):
            st.session_state.pop(key,None)


def _save_event(idx,kind):
    now=datetime.now(KST)
    state=st.session_state
    try:
        if not state["vcc_d7_checked"]:
            raise ValueError
        at=now if kind in ("missing","confirm") else datetime.combine(
            state["vcc_d7_event_day"],state["vcc_d7_event_time"],KST)
        updated=list(state[KEY])
        updated[idx]=risk.follow_up(updated[idx],kind,at,now)
        state[KEY]=updated
    except (ValueError,TypeError):
        state["vcc_d7_bad_event"]=True


def _readiness(info, total, t):
    st.markdown("**" + t("D-7 평가 준비 상태", "D-7 evaluation readiness") + "**")
    titles = (t("학습", "Training"), t("확률 보정", "Calibration"), t("평가", "Evaluation"))
    st.caption(t("사용 가능 / 입력", "Usable / entered") + f"  {info['eligible']} / {total}  ·  " + info["build"])
    blocks = []
    for title, b in zip(titles, info["blocks"]):
        blocks.append({
            t("구간", "Block"): title,
            t("프로젝트", "Projects"): b["projects"],
            t("완비", "On time"): b["on_time"],
            t("미완비", "Missed"): b["missed"],
            t("경고 있음", "Flagged"): b["signals"],
            t("경고 없음", "Unflagged"): b["no_signal"],
            t("상태", "Status"): t("비교 가능", "Ready") if b["ready"] else t("이력 부족", "Insufficient"),
        })
    st.dataframe(blocks, hide_index=True, width="stretch")
    reasons = {
        "version": t("다른 버전 또는 버전 미상", "Other or unverified detector version"),
        "scope": t("취소·대상 외", "Cancelled or outside scope"),
        "conflict": t("기록 간 모순", "Conflicting records"),
        "unconfirmed": t("결과 미확정", "Outcome unconfirmed"),
        "missing_inputs": t("경과일·누락 수 확인 필요", "Check days open or missing count"),
        "unknown_signal": t("당시 경고 여부 미상", "Unknown alert at D-7"),
        "overlap": t("이후 구간과 프로젝트 중복", "Project reused in a later block"),
        "late": t("다음 구간 시작 후 결과 확정", "Outcome not locked before next block"),
    }
    excluded = [f"{reasons[k]} ({n})" for k, n in info["excluded"].items() if n]
    if excluded:
        st.caption(t("제외 사유", "Reasons for exclusion") + " · " + "  /  ".join(excluded))
    st.caption(t("요청은 시간순으로 나누며 각 구간에서 프로젝트 2개 이상, 완비·미완비 각 5건 이상, 경고가 있는 요청과 없는 요청을 모두 확인합니다. 이는 시험 계산을 위한 최소 조건입니다.",
                 "Each time block needs at least two projects, five of each outcome, and requests both with and without alerts. These checks only enable an exploratory comparison."))


def _results(rows, t):
    builds = [v for v in risk.SUPPORTED_BUILDS if any(r["detector_build"] == v for r in rows)]
    build = builds[0] if builds else risk.BUILD
    if len(builds) > 1:
        build = st.radio(t("평가할 탐지기 버전", "Detector to evaluate"), builds,
                         horizontal=True, key="vcc_d7_eval_build")
    info = risk.readiness(rows, build)
    _readiness(info, len(rows), t)
    if not rows or not st.button(t("과거 결과로 예측력 점검", "Test on historical outcomes"), key="vcc_d7_evaluate"):
        return
    report = risk.evaluate(rows, build)
    if report is None:
        st.info(t("평가할 수 있는 이력이 부족합니다. 부족한 구간의 원기록과 제외 사유를 확인하세요. 누락된 경고 정보는 ‘없음’으로 바꾸지 마세요.",
                  "Insufficient history. Check incomplete blocks and exclusions. Keep unknown alerts separate from confirmed absences."))
        return
    st.caption(t("과거 자료의 탐색적 비교입니다. 운영 확률 검증은 별도로 필요합니다. Brier 점수는 작을수록 좋습니다.",
                 "Exploratory comparison with historical outcomes. Deployment needs separate validation. Lower Brier scores are better."))
    st.text(t("학습 · 보정 · 평가 · 제외", "Train · calibrate · test · excluded")+"  "+
            " / ".join(str(report[k]) for k in ("train","calibration","test","unused")))
    st.dataframe([{t("입력", "Inputs"):label,"Brier":round(report[k],4)} for k,label in (
        ("baseline",t("이전 미완비율","Historical miss rate")),
        ("workflow",t("경과일·누락 수","Days open and missing count")),
        ("brier",t("경과일·누락 수 + 문서 신호","Workflow plus document signal")))],
        hide_index=True,width="stretch")
    st.caption(t("문서 신호 포함 모델의 평균 정밀도", "Average precision with document signal")+f"  {report['average_precision']:.3f}")
    delta = report["workflow"] - report["brier"]
    if abs(delta) < 0.00005:
        st.caption(t("문서 신호 추가 전후 Brier 점수가 표시 정밀도에서 같습니다.",
                     "Brier scores with and without document signals agree at the displayed precision."))
    else:
        change = t("낮아졌습니다", "lower") if delta > 0 else t("높아졌습니다", "higher")
        st.caption(t(f"이 평가 자료에서 문서 신호를 추가한 뒤 Brier 점수가 {abs(delta):.4f}만큼 {change}.",
                     f"With document signals the Brier score was {abs(delta):.4f} {change} on this evaluation set."))
    st.markdown("**" + t("과거 예측과 실제 미완비율", "Historical estimates and observed miss rates") + "**")
    # Numeric aggregate bins only. No customer IDs, documents or individual predictions.
    predicted, observed = t("예측 평균", "Predicted"), t("관측 비율", "Observed")
    for b in report["bins"]:
        st.caption(t(f"평가 요청 {b['n']}건", f"{b['n']} evaluation requests"))
        for label, key, color in ((predicted, "predicted", "#4274aa"), (observed, "observed", "#008373")):
            val = b[key]
            st.html(f'<div style="display:grid;grid-template-columns:6em 1fr 4.5em;align-items:center;gap:8px;font-size:.9rem">'
                    f'<span>{label}</span><div style="background:#8292a329;border-radius:4px">'
                    f'<div style="height:12px;background:{color};width:{val:.4%};border-radius:4px"></div></div>'
                    f'<b style="text-align:right">{val:.1%}</b></div>')


def render(lang, screen=None, section=None, due_date=None):
    t=lambda ko,en: ko if lang=="ko" else en
    rows=st.session_state.get(KEY,[])
    if not st.toggle(t("노라 · D-7 자료 요청 추적", "Nora · D-7 request tracker"),
                     key="vcc_d7_toggle",value=bool(rows)):
        return
    now=datetime.now(KST)
    labels={
        "due":t("기한 임박","Due soon"),"verify":t("기한 경과 · 접수 확인","Past due · check receipt"),
        "confirm":t("기한 후 재확인","Recheck after deadline"),"on_time":t("기한 내 완비","On time"),
        "missed":t("기한 내 미완비","Missed deadline"),"excluded_cancelled":t("취소 제외","Cancelled"),
        "excluded_ineligible":t("대상 외","Ineligible"),"review_conflict":t("기록 대조","Conflicting dates"),
        "unknown":t("미확정","Unconfirmed")}
    with st.container(border=True):
        st.markdown("**"+t("최초 마감 7일 전 미완비였던 필수 자료", "Required evidence still open seven days before the original deadline")+"**")
        st.caption(t("현재 세션에서만 유지됩니다. 종료 전에 CSV로 저장하세요. 원문과 분리해 관리하며 CTD 분석을 비워도 이력은 유지됩니다. 시간 입력은 한국 시간입니다.",
                     "Session only. Save the CSV before leaving. Clearing CTD documents does not clear this separate register. Enter times in Korea Standard Time."))
        st.caption(t("노라 · 문서 유사도는 발생 확률이 아닙니다. 실제 이력에 대한 별도 검증 전까지 개별 미완비 확률은 표시하지 않습니다.",
                     "Nora · Similarity is not an event probability. Individual risk estimates are withheld pending independent validation."))
        states=[risk.status(r,now) for r in rows]
        if rows:
            col=st.columns(3)
            col[0].metric(t("기한 임박","Due soon"),states.count("due"))
            col[1].metric(t("접수 대조 필요","Check receipt"),states.count("verify")+states.count("confirm"))
            col[2].metric(t("확정 미완비 / 전체 확정","Missed / confirmed"),
                          f"{states.count('missed')} / {states.count('missed')+states.count('on_time')}")
            st.dataframe([{t("프로젝트","Project"):r["project_key"],t("요청","Request"):r["request_id"],
                           t("구역","Section"):r["ctd_section"],
                           t("최초 마감 (KST)","Original due (KST)"):risk.stamp(r["original_due_at"]).astimezone(KST).strftime("%Y-%m-%d %H:%M"),
                           t("상태","Status"):labels[s],t("누락 수","Missing"):r["n_missing"] or "—"}
                          for r,s in zip(rows,states)],hide_index=True,width="stretch")
            if "verify" in states:
                st.warning(t("기한이 지난 요청의 실제 접수 기록을 확인하세요. 확인 전에는 지연 건수에 넣지 않습니다.",
                             "Check the original receipt log for overdue requests. They are not counted as missed until verified."))
            elif "due" in states:
                st.info(t("담당자에게 누락 자료와 제출 예정일을 확인하고 첫 조치 시각을 남기세요.",
                          "Confirm missing items and expected delivery with the owner. Record the first follow-up time."))
        with st.expander(t("D-7 기준 기록 추가","Add a D-7 snapshot"),expanded=not rows):
            st.caption(t("모든 필수 요청을 포함하세요. 당시의 자료와 가명 ID만 사용하세요. ID는 영문·숫자로 시작하고 점, 밑줄, 하이픈을 사용할 수 있습니다.",
                         "Include requests with and without alerts. Use only evidence known at D-7 and coded IDs starting with a letter or digit. Dots, underscores and hyphens are allowed."))
            signals={"unknown":t("확인 불가","Unknown"),"yes":t("있음","Present"),"no":t("없음","Absent")}
            if screen:
                st.caption(t("현재 문서 전체에서 자료 미비 후보 ", "Missing-evidence candidate in current documents · ")+signals[risk.evidence_hint(screen)]+
                           t(" · 당시 기록과 대조한 후 직접 선택하세요."," · Check the historical source before selecting a status."))
            with st.form("vcc_d7_new",clear_on_submit=True):
                a,b=st.columns(2)
                project=a.text_input(t("프로젝트 ID","Project ID"),max_chars=64,key="vcc_d7_project")
                req=b.text_input(t("요청 ID","Request ID"),max_chars=64,key="vcc_d7_request")
                sec=st.selectbox(t("문서 구역","Document section"),risk.SECTIONS,
                                 index=risk.SECTIONS.index(section or "CTD.3.2.P.5"),key="vcc_d7_section")
                a,b=st.columns(2)
                due=a.date_input(t("최초 마감일","Original deadline"),value=due_date,key="vcc_d7_due")
                clock=b.time_input(t("마감 시각 (KST)","Due time (KST)"),value=None,key="vcc_d7_time")
                a,b=st.columns(2)
                days=a.number_input(t("D-7 당시 요청 경과일","Days open at D-7"),0,99999,value=None,key="vcc_d7_days")
                n=b.number_input(t("D-7 당시 누락 항목 수","Missing items at D-7"),1,99999,value=None,key="vcc_d7_n")
                alert=st.selectbox(t("D-7 자료 미비 후보","Evidence alert at D-7"),list(signals),format_func=signals.get,key="vcc_d7_alert")
                build=st.selectbox(t("D-7 당시 탐지기 버전", "Detector version at D-7"),
                    ["unverified", *risk.SUPPORTED_BUILDS],
                    format_func=lambda v: t("확인 불가 · 평가에서 제외", "Unknown · excluded from evaluation") if v == "unverified" else v,
                    key="vcc_d7_detector")
                verified=st.checkbox(t("최초 마감 168시간 전에 열려 있던 필수 요청임을 확인했습니다.",
                                        "I verified this required request was open 168 hours before its original deadline."),key="vcc_d7_verified")
                save=st.form_submit_button(t("기준 기록 추가","Add snapshot"))
            if save:
                try:
                    if not verified or None in (due,clock,days,n):
                        raise ValueError
                    r=risk.snapshot(project,req,datetime.combine(due,clock,KST),sec,days,n,alert,now,build=build)
                    st.session_state[KEY]=risk.append(rows,r)
                    st.rerun()
                except ValueError:
                    st.error(t("입력값과 ID 중복을 확인하세요. D-7 시점이 도래한 요청만 기록할 수 있습니다.",
                               "Check the fields and duplicate IDs. Only requests that have reached D-7 can be entered."))
        pending=[i for i,state in enumerate(states) if state in ("due","verify","confirm")]
        if pending:
            with st.expander(t("조치·결과 확인", "Follow-up and outcomes")):
                idx=st.selectbox(t("확인할 요청","Select request"),pending,
                                 format_func=lambda i: rows[i]["project_key"]+" / "+rows[i]["request_id"],key="vcc_d7_select")
                r=rows[idx]
                events={"action":t("첫 후속 조치","First follow-up"),"extended":t("연장 기한 기록","Record extended deadline"),
                        "received":t("완비 접수","Complete receipt"),"cancelled":t("요청 취소","Cancelled"),
                        "missing":t("최초 마감까지 미완비 확인","Confirmed missing at original deadline"),
                        "confirm":t("기존 접수·취소 기록 확정","Confirm previous receipt or cancellation")}
                choices=["confirm"] if states[idx]=="confirm" else ["received","cancelled","missing"]
                if not r["first_action_at"]:
                    choices.append("action")
                if not r["extended_due_at"]:
                    choices.append("extended")
                kind=st.selectbox(t("기록할 사항","Event"),choices,format_func=events.get,key=f"vcc_d7_event_{idx}")
                st.caption(t("완비 접수는 필요한 모든 자료를 받은 첫 시각입니다. 연장해도 최초 기한을 기준으로 판정합니다. 조기 접수·취소는 마감 후 확정하세요.",
                             "Use the first complete receipt time. Extensions preserve the original deadline. Recheck early receipts and cancellations after that deadline."))
                with st.form(f"vcc_d7_log_{idx}_{kind}",clear_on_submit=True):
                    if kind not in ("missing","confirm"):
                        a,b=st.columns(2)
                        a.date_input(t("해당 일자","Event date"),value=None,key="vcc_d7_event_day")
                        b.time_input(t("해당 시각 (KST)","Event time (KST)"),value=None,key="vcc_d7_event_time")
                    st.checkbox(t("원기록을 대조했습니다.","I checked the source records."),key="vcc_d7_checked")
                    st.form_submit_button(t("조치·결과 저장","Save follow-up"),on_click=_save_event,args=(idx,kind))
                if st.session_state.pop("vcc_d7_bad_event",False):
                    st.error(t("시각과 확인 여부를 점검하세요. 미완비나 기존 기록은 최초 마감 후 확정하세요.",
                               "Check the time and acknowledgement. Confirm misses or prior entries only after the original deadline."))
        with st.expander(t("이력 저장·복원 및 예측력 점검", "Save, restore and test outcomes")):
            st.download_button(t("이력 CSV 저장" if rows else "빈 CSV 양식", "Save history CSV" if rows else "Blank CSV template"),
                               risk.history_csv(rows),"VCC_D7_history.csv","text/csv",key="vcc_d7_download",on_click="ignore")
            if not rows:
                file=st.file_uploader(t("VCC 이력 CSV 복원","Restore VCC history CSV"),type=["csv"],key="vcc_d7_upload",max_upload_size=2)
                if file is not None and st.button(t("이력 복원","Restore history"),key="vcc_d7_restore"):
                    try:
                        restored=risk.load_history(file.getvalue(),now)
                        if not restored:
                            raise ValueError
                        st.session_state[KEY]=restored
                        st.rerun()
                    except ValueError:
                        st.error(t("CSV 열, 시간대, 가명 ID, 중복 및 행 수(최대 5,000)를 확인하세요.",
                                   "Check CSV columns, time zones, coded IDs, duplicates and row count (max 5,000)."))
            _results(rows,t)
            if rows:
                if st.checkbox(t("저장 후 세션 이력 비우기","Clear the register after saving"),key="vcc_d7_ack"):
                    st.button(t("요청 이력 비우기","Clear request history"),on_click=_clear,key="vcc_d7_clear")
