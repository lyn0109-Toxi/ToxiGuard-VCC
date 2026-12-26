"""Bilingual early warnings for the reading desk and isolated demonstration."""
from __future__ import annotations

from html import escape

import streamlit as st

from document_risk import screen_documents


# Name, potential consequence and a question for the owner of the evidence.
QUESTIONS = {
    "outside": (
        ("기준 범위 밖 수치", "결과를 그대로 인용하면 배치 평가가 달라질 수 있습니다.",
         "해당 배치에 적용한 기준과 단위, 환산 방식이 원시험기록과 일치하나요?"),
        ("Value outside the stated range", "Using this value could change the batch assessment.",
         "Do the applicable limits, units and calculation basis agree with the original batch record?")),
    "identity": (
        ("문서 간 식별 정보 차이", "다른 품목이나 함량의 근거가 섞일 수 있습니다.",
         "각 문서가 같은 물질과 품목, 함량, 판본에 적용되나요?"),
        ("Different identity details", "The evidence may refer to different products or strengths.",
         "Do these sources cover the same substance, product, strength and version?")),
    "validation": (
        ("밸리데이션 근거 확인", "현재 시험법에 기존 검증 결과를 적용하기 어려울 수 있습니다.",
         "현재 시험법 판본에 해당하는 밸리데이션 보고서와 정확성·정밀성 원자료가 있나요?"),
        ("Validation evidence", "The validation results may not cover the current method.",
         "Which validation report and accuracy and precision records cover the current method version?")),
    "stability": (
        ("안정성 추세 변화", "보관 중 측정값이 기준에 가까워져 추가 검토가 필요할 수 있습니다.",
         "같은 배치와 보관 조건에서 시점별 실측값과 적용 기준을 대조했나요?"),
        ("Changing stability trend", "A result may be moving closer to a limit during storage.",
         "Have the observations at each time point been checked against the applicable limits for the same batch and conditions?")),
    "investigation": (
        ("일탈 조사·후속 조치", "원인과 조치 결과가 불분명하면 같은 문제가 반복될 수 있습니다.",
         "최초 결과와 재시험 이력, 원인 조사 및 조치 완료 근거를 확인할 수 있나요?"),
        ("Investigation and follow-up", "An unresolved cause may allow a problem to recur.",
         "Can you confirm the original result, retest history, investigation and evidence of closure?")),
    "evidence": (
        ("자료 확보 지연 가능성", "필요한 자료가 늦어지면 검토 일정에 영향을 줄 수 있습니다.",
         "해당 자료의 최신본을 누가 언제까지 제공할 수 있나요?"),
        ("Evidence may be delayed", "Late supporting material may delay review.",
         "Who can provide the current version of this evidence, and when?")),
    "gap": (
        ("미제출·후속 제출 관련 문구", "문서 작성 당시의 보완 계획이 아직 남아 있을 수 있습니다.",
         "이 문구가 현재도 유효한가요? 후속 자료의 위치와 제출일을 확인해 주세요."),
        ("Missing or forthcoming material", "A follow-up mentioned in the source may still be open.",
         "Does this statement still apply? Confirm where and when the follow-up was provided.")),
}


# Display the review task separately from the machine's similarity score.
ACTIONS = {
    "validation": ("현재 시험법의 검증 기록과 최초 사용 예정일 대조", "Obtain validation records and check the planned first use date"),
    "evidence": ("누락 자료의 담당자와 최초 마감일 확인 · D-7 요청 추적", "Confirm the owner and original deadline in the D-7 tracker"),
    "investigation": ("조사 종결 근거 확인 · 30일 후 미종결 여부 재점검", "Verify investigation closure and recheck open cases in 30 days"),
    "stability": ("실측값·상한 대조 및 향후 6개월 내 다음 시험일 확인", "Compare measurements with limits and check the next scheduled test within six months"),
}


def _copy(category, lang):
    return QUESTIONS[category][lang != "ko"]


def _summary(screen, lang):
    ko = lang == "ko"
    counts = screen["counts"]
    ml = sum(counts.get(c, 0) for c in ("validation", "stability", "investigation", "evidence"))
    rules = sum(counts.values()) - ml
    units = sum(doc["units"] for doc in screen["coverage"])
    ocr = sum(doc["ocr_units"] for doc in screen["coverage"])
    parts = [f"추출 구간 {units:,}개" if ko else f"{units:,} extracted units",
             (f"ML 후보 {ml:,}건" if ko else f"{ml:,} ML " + ("match" if ml == 1 else "matches")) if screen["ml_available"] and units else
             ("ML 미실행" if ko else "ML unavailable"),
             f"규칙 대조 {rules:,}건" if ko else f"{rules:,} rule " + ("flag" if rules == 1 else "flags")]
    if ocr:
        parts.append(f"OCR 원문 확인 {ocr:,}개" if ko else f"{ocr:,} OCR units to verify")
    if screen["limited"]:
        parts.append("일부 범위 제한" if ko else "Partial coverage")
    return "  ·  ".join(parts)


def purpose(lang):
    return ("Nora · ML은 밸리데이션 미완료, 자료 누락, 열린 조사와 안정성 추세를 언급한 구절을 찾습니다. "
            "원문과 후속 조치 기록으로 현재 상태를 확인하세요." if lang == "ko" else
            "Nora · ML locates wording about incomplete validation, missing evidence, open investigations and stability trends. "
            "Check the source and follow-up records to determine the current status.")


def _scope(screen, lang):
    ko = lang == "ko"
    lines = [
        ("한국어·영어 가상 예문으로 학습한 TF-IDF 최근접 이웃 모델이 추출된 본문·표의 유사 문구를 선별합니다. "
         "짧은 문장에서는 대상과 상태 표현을 함께 확인해 후보를 보완합니다. 수치·식별 정보·제출 문구는 규칙으로 대조합니다." if ko else
         "A TF-IDF nearest-neighbour model trained on synthetic Korean and English examples screens extracted text and tables. "
         "Short statements also use subject and status cues. Rules check values, identity and submission wording."),
        ("오탐과 누락이 있을 수 있습니다. 실제 사고 발생 확률이나 허가 가능성은 예측하지 않습니다." if ko else
         "False alarms and missed signals are possible. This screen does not predict incident or approval probabilities."),
    ]
    if screen["limited"]:
        lines.append("추출 또는 구조화 범위에 제한이 있습니다. 원본과 읽지 못한 구간을 확인하세요." if ko else
                     "Extraction or structured checks were limited. Check the original and any unread sections.")
    if not screen["ml_available"]:
        lines.append("ML 모델을 불러오지 못해 규칙 대조만 표시합니다." if ko else
                     "The ML model could not load. Only rule checks are shown.")
    if not screen["signals"]:
        lines.append("표시할 후보가 없습니다. 원문과 적용 범위를 별도로 확인하세요." if ko else
                     "No candidates to display. Verify the source and its applicability.")
    if sum(screen["counts"].values()) > len(screen["signals"]):
        limit = screen["max_examples_per_category"]
        lines.append(f"유형별로 처음 {limit}건까지 근거를 표시합니다. 집계에는 나머지도 포함합니다." if ko else
                     f"Evidence is shown for the first {limit} per category. Counts include all matches.")
    return lines


def _origin(signal, lang):
    if signal["method"] == "ml":
        if signal.get("route") == "context":
            return "ML + 대상·상태 확인" if lang == "ko" else "ML + subject and status"
        return "ML 문구 유사도" if lang == "ko" else "ML text similarity"
    return "규칙 대조" if lang == "ko" else "Rule check"


def _locator(source):
    return " · ".join(str(source.get(k) or "") for k in ("document_name", "location"))


def _details(signal, lang):
    if signal["category"] == "outside":
        unit = signal["unit"]
        def amount(value):
            return f"{value} {unit}" if unit and str(unit) not in str(value) else str(value)
        return " · ".join(str(value) for value in (
            signal["test"], signal["batch"], ("기준 " if lang == "ko" else "Criterion ") + amount(signal["criterion"]),
            ("결과 " if lang == "ko" else "Result ") + amount(signal["result"])) if value)
    if signal["category"] == "identity":
        return " / ".join(map(str, signal["values"]))
    return ""


def alert_memo(screen, lang):
    """Keep untrusted locators and values in indented Markdown code blocks."""
    ko = lang == "ko"
    lines = ["## " + ("위험 사전 경고 · 확인 전" if ko else "Early warnings · unconfirmed"),
             "", purpose(lang), "", _summary(screen, lang), "", *_scope(screen, lang)]
    for index, s in enumerate(screen["signals"], 1):
        title, impact, question = _copy(s["category"], lang)
        lines += ["", f"### {index}. {title} · {_origin(s, lang)}", "", impact, "", question, ""]
        if s["method"] == "ml":
            lines += ["Nora · " + ACTIONS[s["category"]][not ko], ""]
        if s["ocr_unverified"]:
            lines.append("OCR 원문 확인 필요\n" if ko else "Verify against the original OCR source\n")
        # Keep each quotation adjacent to its own locator.
        if s.get("cue"):
            lines.extend(["    " + ("검토 단서 · " if ko else "Wording to check · ") + s["cue"]])
        lines.extend("    " + line for line in _details(s,lang).splitlines())
        for src in s["sources"]:
            for value in (_locator(src), src.get("excerpt", "")):
                lines.extend("    " + line for line in value.splitlines())
    return "\n".join(lines)


def render_alerts(screen, lang, key, *, demo=False):
    ko = lang == "ko"
    signals = screen["signals"]
    categories = " · ".join(f"{_copy(k, lang)[0]} ({n})" for k, n in screen["counts"].items())
    heading = ("위험 사전 경고" if ko else "Early risk alerts") if signals else ("문서 위험 점검" if ko else "Document risk screen")
    if demo:
        heading = ("가상 예시 · " if ko else "Synthetic example · ") + heading
    tone = "#8a511f" if signals or screen["limited"] else "#355e64"
    background = "#fff8eb" if signals or screen["limited"] else "#eef6f5"
    note = categories or ("표시할 후보가 없습니다. 원문을 별도로 확인하세요." if ko else
                          "No candidates to display. Check the original source.")
    if not screen["ml_available"]:
        note += " · " + ("ML 모델을 불러오지 못했습니다." if ko else "The ML model could not load.")
    st.html(f'<section style="background:{background};border-left:4px solid {tone};padding:13px 18px;border-radius:10px;line-height:1.6">'
            f'<strong style="color:{tone}">{heading}</strong> &nbsp; <small>{_summary(screen, lang)}</small>'
            f'<div style="font-size:.87rem;color:#314e53">{escape(note)}</div></section>')
    st.caption(purpose(lang))
    with st.expander("위험 근거·예상 영향·확인 질문" if ko else "Evidence, potential impact and follow-up questions", expanded=demo):
        if signals:
            if not demo and len({s["method"] for s in signals}) > 1:
                mode = st.radio("검토 범위" if ko else "Review focus", ["all","ml","rule"], horizontal=True,
                                format_func=lambda v: {"all":("전체","All"), "ml":("ML 검토 후보","ML candidates"),
                                    "rule":("규칙 대조","Rule checks")}[v][not ko], key=key+"_mode")
                if mode != "all":
                    signals = [s for s in signals if s["method"] == mode]
                    key += "_" + mode
                    st.caption("메모는 모든 검토 항목을 포함합니다." if ko else "The memo includes every review category.")
            def label(i):
                item = signals[i]
                return f"{i+1:02d} · {_copy(item['category'], lang)[0]} · {_origin(item, lang)} · {_locator(item['sources'][0])}"
            initial = next((i for i, s in enumerate(signals) if s["method"] == "ml"), 0) if demo else 0
            selected = st.selectbox("확인할 신호" if ko else "Signal to inspect", range(len(signals)),
                                    index=initial, key=key, format_func=label)
            signal = signals[selected]
            _, impact, question = _copy(signal["category"], lang)
            if signal["method"] == "ml":
                st.markdown("**Nora · " + ACTIONS[signal["category"]][not ko] + "**")
            if detail := _details(signal, lang):
                st.text(detail)
            st.markdown(("**예상 영향**  \n" if ko else "**Potential impact**  \n") + impact)
            st.markdown(("**확인 질문**  \n" if ko else "**Question to resolve**  \n") + question)
            if signal["ocr_unverified"]:
                st.warning("OCR로 읽은 문구입니다. 원본을 대조하세요." if ko else "OCR text requires verification against the original.")
            if signal["method"] == "ml":
                if signal.get("cue"):
                    st.text(("검토 단서 · " if ko else "Wording to check · ") + signal["cue"])
                st.caption("검토 후보입니다. 앞뒤 문장과 해결 여부를 확인하세요. 문구 유사도는 발생 확률이 아닙니다." if ko else
                           "Check the surrounding text and whether the issue was resolved. Text similarity is not event probability.")
            for source in signal["sources"]:
                st.text(_locator(source))
                st.code(source["excerpt"], language=None, wrap_lines=True)
            if not demo:
                st.download_button("사전 경고 메모 받기" if ko else "Download alert memo",
                                   alert_memo(screen, lang), "VCC_early_warnings.md", "text/markdown",
                                   key="ctd_alert_memo", on_click="ignore", icon=":material/download:")
        for line in _scope(screen, lang):
            st.caption(line)
        for doc in screen["coverage"]:
            suffix = (" · 부분 추출" if ko else " · partial") if doc["partial"] else ""
            st.text(f"{doc['name']} · {doc['units']:,} " + ("구간" if ko else "units") + suffix)


def render_demo(lang):
    """Exercise the same screen without loading a case into a user's workspace."""
    ko = lang == "ko"
    if not st.toggle("가상 문서로 사전 경고 체험하기" if ko else "Try early warnings on a synthetic document",
                     key="vcc_alert_demo"):
        return
    from ctd_metrics import extract_ctd_metrics
    from ctd_review import build_ctd_review
    from document_insights import analyse_units
    from document_intelligence import build_document_intelligence

    st.caption("초안·보완본과 한·영 문장에서 노라가 표시한 근거를 확인하세요. 실제 문서와 검토 메모는 바뀌지 않습니다." if ko else
               "Compare two fictional versions or inspect the bilingual examples. Your documents and review memo stay unchanged.")
    versions = {
        "first": ("초안", "Draft"),
        "revised": ("근거 보완 후", "With follow-up evidence"),
        "context": ("한·영 경고 4건", "Four bilingual alerts"),
        "indirect": ("간접 표현과 부정문 6건", "Six indirect and negated statements"),
    }
    version = st.radio("예시 판본" if ko else "Example version", list(versions), horizontal=True,
                       format_func=lambda v: versions[v][not ko], key="vcc_demo_version")
    first = version == "first"
    change = (("시험방법 변경 후 재밸리데이션이 아직 완료되지 않았습니다." if ko else
               "The revised method has not yet been validated.") if first else
              ("시험법 변경 후 재밸리데이션을 완료했습니다." if ko else "The revised method has been validated."))
    trend = ("장기 안정성 시험에서 유연물질이 지속적으로 증가하고 있습니다." if ko else
             "Impurity levels increased during long term storage.")
    lines = ["3.2.P.5.3 Validation", change, "3.2.P.5.4 Batch analyses",
             "Test\tAcceptance criteria (% label claim)\tResult (% label claim)\tBatch",
             "Assay\t95.0–105.0\t94.6\tDEMO-01", "3.2.P.8.1 Stability summary", trend]
    if version == "context":
        lines = ["배치 성적서 첨부를 다음 개정판으로 미뤘다.",
                 "일탈 조사는 여전히 진행 중이며 최종 결론을 기다리고 있다.",
                 "The signed batch certificate was omitted from this package.",
                 "Validation of the revised method is still incomplete."]
        st.info("노라와 각 문장의 대상과 상태를 확인하세요. 성적서 제출 예정일, 조사 종결 기록, 시험법 검증 기록을 대조하세요." if ko else
                "Check each subject and its status with Nora. Verify certificate due dates, investigation closure and validation records.")
    if version == "indirect":
        lines = ["신청 시 제출해야 하는 독성시험 보고서를 아직 받지 못했다.",
                 "품질팀은 편차 원인을 아직 찾지 못했습니다.",
                 "신규 분석법은 확인 시험 이외의 검증이 남아 있다.",
                 "The manufacturer has yet to send the chromatograms requested for this filing.",
                 "Impurity B levels increased throughout the stability study.",
                 "The new method validation is neither incomplete nor pending."]
    units = [{"text": line, "location": f"Line {n}", "source_ref": {"format": "txt", "line": n}}
             for n, line in enumerate(lines, 1)]
    records = [{"file_id": "demo-" + version, "name": f"DEMO-{version}.txt", "result": analyse_units(units)}]
    report = build_ctd_review(records)
    metrics = extract_ctd_metrics(report["sections"])
    screen = screen_documents(records, report, metrics, build_document_intelligence(report, metrics))
    if version == "revised":
        st.info("보완본에는 재밸리데이션을 마쳤다고 기재돼 있습니다. 실제 완료 여부는 보고서로 확인하세요. 함량 수치와 안정성 추세는 그대로입니다." if ko else
                "The revision states that revalidation is complete. Verify it against the report. The assay result and stability trend are unchanged.")
    if version == "indirect":
        st.caption("서로 독립적인 예문입니다. 6번은 미완료와 대기 상태를 모두 부정합니다. 부정문만으로 검증 완료를 확정할 수 없습니다." if ko else
                   "These statements are independent. Line 6 denies both incomplete and pending status. Confirm completion against the actual record.")
        flagged = {src["unit_index"] for hit in screen["signals"] for src in hit["sources"] if "unit_index" in src}
        if screen["ml_available"] and 5 not in flagged:
            st.info(("노라 · 경고에서 제외한 문장 ⑥" if ko else "Nora · No alert for line 6") + "  \n" + lines[5])
    render_alerts(screen, lang, "vcc_example_signal_" + version, demo=True)
    with st.expander("가상 문서 원문" if ko else "Synthetic source"):
        st.code("\n".join(lines), language=None, wrap_lines=True)
