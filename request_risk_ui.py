"""Bilingual D-7 register shared by document review and intake."""
from datetime import datetime, timedelta, timezone

import streamlit as st

import request_risk as risk
import request_backup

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


def _alert_review(rows, view, t):
    counts = view["counts"]
    cases = view["cases"]
    hit, known = view["matched"]
    missed = counts["no"]["missed"]
    unknown = counts["unknown"]["missed"]
    pending = len(cases["pending"])
    early = view["early_only"]
    st.markdown("**" + t("미완비된 요청 중 몇 건에 D-7 경고가 있었나요?",
                         "How many missed deadlines had a D-7 alert?") + "**")
    scope = (t("결과·마감 전 입력만", "Before outcome and deadline only") if early else
             t("전체 입력 · 사후 입력과 시각 미상 포함", "All entries · includes later and undated entries"))
    st.caption(scope + "  ·  " + view["build"])
    if known:
        pct = hit / known
        summary = t(f"경고가 확인된 미완비 {hit} / {known}건 ({pct:.1%})",
                    f"Misses with a recorded alert  {hit} / {known} ({pct:.1%})")
        flagged = t(f"경고 있음 {hit}건", f"Flagged {hit}")
        silent = t(f"경고 없음 {missed}건", f"Unflagged {missed}")
        st.html(f'<div style="padding:14px 16px;background:#f1f7f8;border-radius:12px;color:#16374a">'
                f'<b>{summary}</b><div aria-hidden="true" style="display:flex;overflow:hidden;'
                f'border-radius:6px;height:12px;margin:10px 0 6px">'
                f'<div style="width:{pct:.5%};background:#087969"></div>'
                f'<div style="flex:1;background:#c57529"></div></div>'
                f'<div style="display:flex;flex-wrap:wrap;justify-content:space-between;font-size:.9rem">'
                f'<span style="color:#066554">{flagged}</span><span style="color:#854510">{silent}</span>'
                f'</div></div>')
    else:
        st.info(t("경고 여부와 미완비가 모두 확인된 요청이 없어 비율을 계산하지 않았습니다.",
                  "No confirmed misses with known alert status. A fraction cannot be calculated."))
    st.caption(t(f"경고 여부 미상인 미완비 {unknown}건과 결과 확인 대기 {pending}건은 비율에서 제외했습니다. 소수 사례의 비율은 크게 변할 수 있습니다.",
                 f"The fraction excludes {unknown} misses with unknown alert status and {pending} pending outcomes. Small counts can move the fraction sharply."))
    bounds = view["pending_range"]
    if bounds and bounds[0] != bounds[1]:
        low, high = bounds
        st.caption(t(f"경고 여부가 알려진 대기 건의 결과에 따라 비율은 {low:.1%}~{high:.1%}가 될 수 있습니다. 미확정 건의 결과를 달리 가정한 범위입니다.",
                     f"Depending on pending outcomes with known alert status, the fraction could range from {low:.1%} to {high:.1%}. These are what-if scenarios."))
    if not early and missed:
        before = sum(risk.entry_timing(rows[i]) == "early" for i in cases["unflagged"])
        st.caption(t(f"경고 없이 미완비된 {missed}건 중 {before}건이 결과와 마감보다 먼저 입력됐습니다. ‘결과·마감 전 입력 건만 비교’로 다시 확인하세요.",
                     f"Of {missed} unflagged misses, {before} were entered before outcome and deadline. Use the early-entry filter to check them separately."))
    st.caption(t("D-7 자료 미비 신호와 최초 기한의 결과를 대조한 값입니다. 이후 조치로 기한을 지켰을 수 있어 경고 후 완비를 오탐으로 단정하지 않습니다.",
                 "This compares evidence alerts with observed deadlines. A flagged request may have been completed after follow-up. An on-time outcome alone does not establish a false alarm."))
    names = {
        "unflagged":t("경고 없이 미완비","Missed without an alert"),
        "pending":t("결과 확인 대기","Pending outcome"),
        "unknown":t("경고 여부 미상 · 결과 확정","Unknown alert · confirmed outcome"),
        "flagged_on_time":t("경고 후 기한 내 완비","Flagged and on time"),
        "flagged_missed":t("경고 후 미완비","Flagged and missed"),
    }
    options = [k for k in names if cases[k]]
    if options:
        # Remount the browser control when its labels change or a new batch
        # lands. Clearing Python state alone can leave the old browser label.
        batch = st.session_state.get("vcc_d7_slot", 0)
        groups = "_".join(f"{k}{len(cases[k])}" for k in options)
        scope_key = f"{batch}_{view['build']}_{int(early)}_{t('ko', 'en')}"
        group = st.selectbox(t("노라와 대조할 요청", "Review requests with Nora"), options,
                             format_func=lambda k:f"{names[k]} ({len(cases[k])})",
                             key=f"vcc_d7_review_group_{scope_key}_{groups}")
        hints = {
            "unflagged":t("D-7 당시 문서에 누락 단서가 있었는지, 이후에 새 지연 사유가 생겼는지 원기록으로 구분하세요.",
                          "Check whether D-7 documents contained a gap or a new delay arose later."),
            "pending":t("위의 ‘조치·결과 확인’에서 해당 ID의 접수·취소 기록을 확인하세요.",
                        "Open Follow-up and outcomes above to verify receipt or cancellation for these IDs."),
            "unknown":t("당시 경고 로그를 확인하세요. 기록이 없으면 미상으로 유지하세요.",
                        "Check the original alert log. Leave missing information unknown."),
            "flagged_on_time":t("첫 후속 조치와 완비 접수 시각을 대조하세요. 조치가 지연을 막았는지는 별도 확인이 필요합니다.",
                                "Compare first follow-up and complete receipt. These records alone cannot establish whether follow-up prevented a delay."),
            "flagged_missed":t("첫 후속 조치 시각과 최초 기한을 비교하고 당시 남은 자료를 확인하세요.",
                               "Compare first follow-up with the original deadline and check which items remained open."),
        }
        st.caption(hints[group])
        timings = {"early":t("결과·마감 전","Before both"),"late":t("동시·사후","At or after"),"unknown":t("미상","Unknown")}
        flags = {"yes":t("있음","Present"),"no":t("없음","Absent"),"unknown":t("미상","Unknown")}
        outcomes = {"missed":t("미완비","Missed"),"on_time":t("완비","On time"),"unknown":t("확인 대기","Pending")}
        def local(value):
            return risk.stamp(value).astimezone(KST).strftime("%Y-%m-%d %H:%M") if value else "—"
        selected = sorted((rows[i] for i in cases[group]),
                          key=lambda r: (risk.stamp(r["original_due_at"]), r["project_key"], r["request_id"]))
        st.dataframe([{
            t("프로젝트","Project"):r["project_key"], t("요청","Request"):r["request_id"],
            t("구역","Section"):r["ctd_section"], t("최초 입력","First entry"):timings[risk.entry_timing(r)],
            t("자료 미비 경고","Evidence alert"):flags[r["evidence_candidate"]],
            t("결과","Outcome"):outcomes[risk.outcome(r)],
            t("최초 마감 (KST)","Original due (KST)"):local(r["original_due_at"]),
            t("첫 후속 조치 (KST)","First follow-up (KST)"):local(r["first_action_at"]),
            t("완비 접수 (KST)","Complete receipt (KST)"):local(r["first_complete_receipt_at"]),
        } for r in selected], hide_index=True, width="stretch")
    prefix = "VCC_DEMO_ONLY" if view["demo"] else "VCC"
    suffix = "early" if early else "all"
    st.download_button(t("경고별 집계 CSV 저장 · ID 제외","Save alert counts CSV · no IDs"),
                       risk.alert_summary_csv(view), f"{prefix}_D7_alerts_{suffix}.csv", "text/csv",
                       key="vcc_d7_summary", on_click="ignore")


def _collection(rows, build, t, now):
    current = [r for r in rows if r["detector_build"] == build]
    timing = [risk.entry_timing(r) for r in current]
    st.markdown("**" + t("최초 입력 시점과 결과 확인", "First entry and outcome checks") + "**")
    st.caption(t("마감·완비·취소 중 가장 이른 시점과 최초 입력 시각을 비교합니다. 이전 양식에 없는 시각은 추정하지 않습니다.",
                 "First entry is compared with the earliest of the original deadline, complete receipt and cancellation. Missing entry times stay unknown."))
    st.caption(f"{build}  ·  " + "  /  ".join(f"{label} {timing.count(key)}" for key,label in (
        ("early",t("그 전 입력","Before")), ("late",t("동시·사후 입력","At or after")),
        ("unknown",t("시각 미상","Unknown time")))))
    early = st.checkbox(t("결과·마감 전 입력 건만 비교", "Only compare entries made before outcome and deadline"),
                        key="vcc_d7_early_only")
    view = risk.alert_review(rows, now, build, early_only=early)
    if early:
        st.caption(t("선택한 버전에서 조건에 맞는 기록만 아래 집계와 예측력 점검에 사용합니다. 가져온 시각은 원기록으로 확인하세요.",
                     "All counts and tests below use only qualifying entries for this version. Verify imported timestamps against source records."))
    overview = view["counts"]
    table = []
    for signal,label in (("yes",t("있음","Present")), ("no",t("없음","Absent")), ("unknown",t("미상","Unknown"))):
        g = overview[signal]
        confirmed = g["on_time"] + g["missed"]
        table.append({
            t("D-7 경고","D-7 alert"):label, t("기한 내 완비","On time"):g["on_time"],
            t("미완비","Missed"):g["missed"], t("확인 대기","Pending"):g["pending"],
            t("확정 건 중 미완비율","Missed among confirmed"):f"{g['missed']/confirmed:.1%}" if confirmed else "—",
        })
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(t("선택한 버전에서 최초 기한이 지난 필수 요청을 집계합니다. 기한 내 취소와 상충 기록은 제외합니다. 확인 대기는 비율에 넣지 않습니다. 비율은 과거 관측값입니다.",
                 "Counts cover required requests due by now for this version. Cancellations by the deadline and conflicts are excluded. Observed rates use confirmed outcomes only."))
    _alert_review(rows, view, t)
    return [r for r in current if risk.entry_timing(r) == "early"] if early else rows


def _results(rows, t, now):
    builds = [v for v in risk.SUPPORTED_BUILDS if any(r["detector_build"] == v for r in rows)]
    build = builds[0] if builds else risk.BUILD
    if len(builds) > 1:
        build = st.radio(t("평가할 탐지기 버전", "Detector to evaluate"), builds,
                         horizontal=True, key="vcc_d7_eval_build")
    if builds:
        rows = _collection(rows, build, t, now)
    elif rows:
        st.info(t("확인된 탐지기 버전이 없어 경고와 마감 결과를 비교할 수 없습니다. D-7 당시의 버전 기록을 확인하세요.",
                  "No verified detector version to compare. Check which detector ran at D-7."))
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


def _mixed_warning(t):
    st.error(t("시연용과 업무용 이력을 합칠 수 없습니다. 시연 전용 ID는 프로젝트 DEMO- 또는 요청 SIM-으로 시작합니다. 파일을 분리하세요.",
               "Keep demo and operational histories separate. Project IDs starting with DEMO- or request IDs starting with SIM- are reserved for demos."))


def _apply_import(previous, updated, slot, summary):
    # Apply only the matching preview, before building the next widget tree.
    if st.session_state.get(KEY, []) != previous or st.session_state.get("vcc_d7_slot", 0) != slot:
        st.session_state["vcc_d7_stale"] = True
        return
    st.session_state[KEY] = updated
    st.session_state["vcc_d7_slot"] = slot + 1
    st.session_state["vcc_d7_message"] = summary


def _import_history(rows, now, t):
    slot = st.session_state.get("vcc_d7_slot", 0)
    upload = st.file_uploader(t("VCC 이력 CSV 복원·병합","Restore or merge VCC history CSV"),
                              type=["csv"], key=f"vcc_d7_upload_{slot}", max_upload_size=4)
    practice = False
    final_step = False
    if upload is None:
        if not rows:
            prompt = t("시연 1단계 · 파일 없이 가상 요청 4건으로 연습", "Demo step 1 · Try four synthetic requests without a file")
        elif rows == risk.demo_history():
            prompt = t("시연 2단계 · 후속 이력 병합 연습", "Demo step 2 · Practice merging follow-ups")
        elif rows == risk.demo_history(followups=True):
            final_step = True
            prompt = t("시연 3단계 · SIM-4의 실제 접수 시각 확인", "Demo step 3 · Verify the receipt time for SIM-4")
        else:
            return
        practice = st.checkbox(prompt, key=f"vcc_d7_practice_{slot}")
        if not practice:
            return
        if final_step:
            st.caption(t("시연용 접수 대장에서 SIM-4의 완비 접수가 최초 마감 6시간 뒤로 확인됐습니다. 병합하면 이 요청의 결과만 갱신됩니다.",
                         "The demo receipt log shows SIM-4 was complete six hours late. Only this outcome will change."))
    try:
        raw = (risk.history_csv(risk.demo_history(followups=bool(rows), resolved=final_step))
               if practice else upload.getvalue())
        incoming = risk.load_history(raw, now)
        if not incoming:
            st.info(t("빈 양식입니다. 요청을 먼저 기록하세요.", "Empty template. Record a request first."))
            return
        if upload is not None and "DEMO_ONLY" in upload.name.upper() and not risk.is_demo(incoming):
            raise risk.MixedHistory
        plan = risk.merge_history(rows, incoming)
    except risk.MixedHistory:
        _mixed_warning(t)
        return
    except ValueError:
        st.error(t("변경하지 않았습니다. CSV 열, 시간대, 가명 ID, 중복 및 총 행 수(최대 5,000)를 확인하세요.",
                   "Nothing changed. Check CSV columns, time zones, coded IDs, duplicates and total row count (max 5,000)."))
        return
    if risk.is_demo(incoming):
        st.warning(t("시연 전용 파일입니다. 가상 이력으로만 사용하세요.", "Demo file. Use for simulation only."))
    if plan["conflicts"]:
        st.error(t("기준값이나 기존 이력과 충돌해 전체 병합을 중단했습니다. 아래 ID의 원기록을 확인하세요.",
                   "Conflicting snapshots or events. Nothing merged. Check the source records for these IDs."))
        st.dataframe([{t("프로젝트","Project"):p, t("요청","Request"):r} for p,r in plan["conflicts"]],
                     hide_index=True, width="stretch")
        return
    summary = "  ·  ".join(f"{label} {plan[k]}" for k,label in (
        ("added", t("신규","New")), ("updated", t("후속 기록","Updates")),
        ("duplicate", t("중복","Duplicates")), ("older", t("이전 기록","Older"))))
    st.caption(summary)
    if not (plan["added"] or plan["updated"]):
        st.info(t("추가할 변경이 없습니다.", "No changes to apply."))
        return
    st.caption(t("프로젝트·요청 ID로 대조합니다. 중복과 이전 기록은 건너뛰고 확정된 결과는 유지합니다.",
                 "Matched by project and request ID. Duplicates and older entries are skipped. Confirmed outcomes are preserved."))
    label = t("병합 적용","Apply merge") if rows else t("이력 복원","Restore history")
    st.button(label, key="vcc_d7_restore", on_click=_apply_import,
              args=(rows, plan["rows"], slot, summary))


def _clear_option(t):
    if st.checkbox(t("저장 후 세션 이력 비우기","Clear the register after saving"),key="vcc_d7_ack"):
        st.button(t("요청 이력 비우기","Clear request history"),on_click=_clear,key="vcc_d7_clear")


def render(lang, screen=None, section=None, due_date=None):
    t=lambda ko,en: ko if lang=="ko" else en
    rows=st.session_state.get(KEY,[])
    # Active sessions may predate the first-entry field.
    if any("recorded_at" not in r for r in rows):
        rows = st.session_state[KEY] = [dict(r,recorded_at=r.get("recorded_at","")) for r in rows]
    if not st.toggle(t("노라 · D-7 자료 요청 추적", "Nora · D-7 request tracker"),
                     key="vcc_d7_toggle",value=bool(rows)):
        return
    now=datetime.now(KST)
    try:
        demo = risk.is_demo(rows)
    except risk.MixedHistory:
        _mixed_warning(t)
        st.download_button(t("원본 이력 저장","Save original register"), risk.history_csv(rows),
                           "VCC_D7_MIXED.csv","text/csv",on_click="ignore")
        _clear_option(t)
        return
    labels={
        "waiting":t("조기 접수·취소 · 마감 대기","Early receipt or cancellation · awaiting deadline"),
        "due":t("기한 임박","Due soon"),"verify":t("기한 경과 · 접수 확인","Past due · check receipt"),
        "confirm":t("기한 후 재확인","Recheck after deadline"),"on_time":t("기한 내 완비","On time"),
        "missed":t("기한 내 미완비","Missed deadline"),"excluded_cancelled":t("취소 제외","Cancelled"),
        "excluded_ineligible":t("대상 외","Ineligible"),"review_conflict":t("기록 대조","Conflicting dates"),
        "unknown":t("미확정","Unconfirmed")}
    with st.container(border=True):
        st.markdown("**"+t("최초 마감 7일 전 미완비였던 필수 자료", "Required evidence still open seven days before the original deadline")+"**")
        st.caption(t("기본은 세션 보관입니다. 브라우저 자동 저장을 켜거나 종료 전 CSV를 받으세요. CTD 문서와 이력은 별도로 관리됩니다. 시각은 한국 시간입니다.",
                     "Session only by default. Enable browser autosave or download a CSV before leaving. The register is separate from CTD documents. Enter times in Korea Standard Time."))
        restored = request_backup.render(rows, lang, now)
        if restored is not None:
            st.session_state[KEY] = restored
            st.session_state["vcc_d7_message"] = t("브라우저 저장본을 복원했습니다.", "Restored the browser copy.")
            st.rerun()
        st.caption(t("노라 · 문서 유사도는 발생 확률이 아닙니다. 실제 이력에 대한 별도 검증 전까지 개별 미완비 확률은 표시하지 않습니다.",
                     "Nora · Similarity is not an event probability. Individual risk estimates are withheld pending independent validation."))
        states=[risk.status(r,now) for r in rows]
        if demo:
            st.warning(t("시연 전용 · 아래 수치는 가상 자료입니다.", "Demo only · All figures below use synthetic data."))
            if rows == risk.demo_history():
                st.info(t("아래 ‘이력 저장·복원 및 예측력 점검’에서 시연 2단계를 선택하고 병합을 적용하세요.",
                          "Open Save, restore and test outcomes below. Select demo step 2 and apply the merge."))
            elif rows == risk.demo_history(followups=True):
                st.info(t("확정 4건 중 2건이 미완비이고 1건은 확인 대기입니다. ‘결과·마감 전 입력 건만 비교’로 사후 등록한 SIM-5를 제외하고, 시연 3단계에서 SIM-4의 접수 기록을 병합하세요.",
                          "Two of four confirmed requests missed the deadline. One awaits review. Filter to early entries to exclude the backfilled SIM-5, then merge the SIM-4 receipt in step 3."))
            elif rows == risk.demo_history(resolved=True):
                st.info(t("SIM-4는 D-7에 경고가 없었고 기한보다 6시간 늦게 완비됐습니다. 사후 입력한 SIM-5를 제외하면 미완비 2건 중 1건에 경고가 있었습니다.",
                          "SIM-4 had no D-7 alert and was complete six hours late. Excluding the backfilled SIM-5, one of two missed deadlines had an alert."))
        message = st.session_state.pop("vcc_d7_message", None)
        notice = st.empty()
        if st.session_state.pop("vcc_d7_stale", False):
            notice.warning(t("이력이 변경됐습니다. 미리보기를 다시 확인하세요.",
                             "The register changed. Check the preview again."))
        elif message:
            notice.success(t("이력을 적용했습니다. ", "Register updated. ") + message)
        if rows:
            st.download_button(t("최신 이력 CSV 저장","Save latest history CSV"),
                               risk.history_csv(rows),"VCC_DEMO_ONLY_D7_history.csv" if demo else "VCC_D7_history.csv",
                               "text/csv",key="vcc_d7_download",on_click="ignore")
            col=st.columns(3)
            col[0].metric(t("기한 임박","Due soon"),states.count("due"))
            col[1].metric(t("접수 대조 필요","Check receipt"),states.count("verify")+states.count("confirm"))
            col[2].metric(t("확정 미완비 / 전체 확정","Missed / confirmed"),
                          f"{states.count('missed')} / {states.count('missed')+states.count('on_time')}")
            ordered = sorted(range(len(rows)), key=lambda i: (
                {"verify":0,"confirm":0,"due":1,"waiting":2}.get(states[i],3),risk.stamp(rows[i]["original_due_at"])))
            timings = {"early":t("결과·마감 전","Before outcome and deadline"),
                       "late":t("동시·사후","At or after"), "unknown":t("미상","Unknown")}
            st.dataframe([{t("프로젝트","Project"):r["project_key"],t("요청","Request"):r["request_id"],
                           t("구역","Section"):r["ctd_section"],
                           t("최초 마감 (KST)","Original due (KST)"):risk.stamp(r["original_due_at"]).astimezone(KST).strftime("%Y-%m-%d %H:%M"),
                           t("상태","Status"):labels[s],t("누락 수","Missing"):r["n_missing"] or "—",
                           t("최초 입력","First entry"):timings[risk.entry_timing(r)]}
                          for r,s in ((rows[i],states[i]) for i in ordered)],hide_index=True,width="stretch")
            if "verify" in states or "confirm" in states:
                st.warning(t("기한이 지난 요청의 실제 접수 기록을 확인하세요. 확인 전에는 지연 건수에 넣지 않습니다.",
                             "Check the original receipt log for overdue requests. They are not counted as missed until verified."))
            elif "due" in states:
                st.info(t("담당자에게 누락 자료와 제출 예정일을 확인하고 첫 조치 시각을 남기세요.",
                          "Confirm missing items and expected delivery with the owner. Record the first follow-up time."))
        else:
            ordered = []
        with st.expander(t("D-7 기준 기록 추가","Add a D-7 snapshot"),expanded=not rows):
            st.caption(t("최초 입력 시각은 자동 기록됩니다. 시연용은 프로젝트 ID에 DEMO- 또는 요청 ID에 SIM-을 붙이세요.",
                         "First entry time is recorded automatically. For demos, use a DEMO- project ID or a SIM- request ID."))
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
                except risk.MixedHistory:
                    _mixed_warning(t)
                except ValueError:
                    st.error(t("입력값과 ID 중복을 확인하세요. D-7 시점이 도래한 요청만 기록할 수 있습니다.",
                               "Check the fields and duplicate IDs. Only requests that have reached D-7 can be entered."))
        pending=[i for i in ordered if states[i] in ("due","verify","confirm")]
        if pending:
            with st.expander(t("조치·결과 확인", "Follow-up and outcomes")):
                idx=st.selectbox(t("확인할 요청","Select request"),pending,
                                 format_func=lambda i: rows[i]["project_key"]+" / "+rows[i]["request_id"]+" · "+labels[states[i]],key="vcc_d7_select")
                r=rows[idx]
                events={"action":t("첫 후속 조치","First follow-up"),"extended":t("연장 기한 기록","Record extended deadline"),
                        "received":t("완비 접수","Complete receipt"),"cancelled":t("요청 취소","Cancelled"),
                        "missing":t("최초 마감까지 미완비 확인","Confirmed missing at original deadline"),
                        "confirm":t("기존 접수·취소 기록 확정","Confirm previous receipt or cancellation")}
                choices=["confirm"] if states[idx]=="confirm" else ["received","cancelled"]
                if states[idx]=="verify":
                    choices.append("missing")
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
            if not rows:
                st.download_button(t("빈 CSV 양식", "Blank CSV template"), risk.history_csv(rows),
                                   "VCC_D7_history.csv","text/csv",key="vcc_d7_template",on_click="ignore")
            else:
                st.caption(t("세션을 비워도 브라우저 저장본은 유지됩니다. 별도 백업은 상단의 ‘최신 이력 CSV 저장’을 이용하세요.",
                             "Clearing the session keeps the browser copy. Use Save latest history CSV above for a separate backup."))
            _import_history(rows, now, t)
            if rows:
                _clear_option(t)
        if rows:
            with st.expander(t("노라 · 경고와 실제 마감 결과", "Nora · Alerts and actual deadlines"), expanded=True):
                _results(rows,t,now)
