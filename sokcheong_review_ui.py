"""Read-only private Sokcheong dossier view, isolated from VCC example profiles."""
from __future__ import annotations

import os
import re
import math
from copy import deepcopy
from hashlib import sha256
from html import escape
from urllib.parse import quote
import streamlit as st
from sokcheong_dossier import DossierError, MAX_BYTES, compare_validation, label, load_live, load_private_path, load_snapshot_bytes

STATE_PREFIX = "sokcheong_method_review_"
SESSION_KEY = STATE_PREFIX + "session"
MAX_SESSION_PACKETS = 16


def _session():
    return st.session_state.setdefault(SESSION_KEY, {"entries": {}, "active": "", "upload": "", "mode": ""})


def _remember_note(fingerprint, variant_id, widget_key):
    entry = _session()["entries"].get(fingerprint)
    if entry is not None:
        entry["notes"][variant_id] = str(st.session_state.get(widget_key, ""))


def _remember_variant(fingerprint):
    entry = _session()["entries"].get(fingerprint)
    if entry is not None:
        entry["variant"] = st.session_state.get(STATE_PREFIX + "variant", entry["variant"])


def _clear_session():
    """Clear only this desk, including uploaded-widget state, before rerender."""
    epoch_key = STATE_PREFIX + "upload_epoch"
    epoch = st.session_state.get(epoch_key, 0)
    for key in list(st.session_state):
        if str(key).startswith(STATE_PREFIX):
            del st.session_state[key]
    st.session_state[epoch_key] = epoch + 1
    st.session_state[SESSION_KEY] = {"entries": {}, "active": "", "upload": "", "mode": "upload"}


def _activate_package(package, mode):
    """A validated package is cached inertly; no verification is inferred."""
    state = _session()
    fingerprint = sha256((mode + ":" + package["contentHash"]).encode()).hexdigest()
    if fingerprint not in state["entries"]:
        if len(state["entries"]) >= MAX_SESSION_PACKETS:
            raise DossierError("Session packet limit reached. Clear this review desk before importing more packets.")
        state["entries"][fingerprint] = {"package": deepcopy(package), "variant": package["dossier"]["variants"][0]["id"], "notes": {}}
    entry = state["entries"][fingerprint]
    # Live/file modes still execute their original loader on every run. Their
    # current verification is retained exactly; only upload snapshots fall back
    # to an already validated cached package when the upload widget is absent.
    entry["package"] = deepcopy(package)
    if state["active"] != fingerprint:
        st.session_state[STATE_PREFIX + "variant"] = entry["variant"]
    state["active"] = fingerprint
    if mode == "upload":
        state["upload"] = fingerprint
    return fingerprint, entry


def _md(value):
    """Render dossier text literally; it must not create remote images or embeds."""
    return re.sub(r"([\\`*_{}\[\]()#+.!<>|~\-])", r"\\\1", str(value))


def safe_label(value, language="ko"):
    return _md(label(value, language))


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def _field_label(value, lang, kind):
    if isinstance(value, dict):
        return safe_label(value, lang)
    key = re.sub(r"[^a-z0-9]", "", str(value).lower())
    terms = {"characteristic": {
        "specificity": ("특이성", "Specificity"), "linearity": ("직선성", "Linearity"),
        "accuracy": ("정확성 · 회수율", "Accuracy · recovery"),
        "repeatability": ("반복정밀성", "Repeatability"),
        "intermediateprecision": ("실험실 내 정밀성", "Intermediate precision")},
        "group": {"botanicalmarker": ("생약 지표성분", "Botanical marker"),
                  "chemical": ("화학 성분", "Chemical"),
                  "chemicalcomponent": ("화학 성분", "Chemical component")}}
    translated = terms.get(kind, {}).get(key)
    return _t(lang, *translated) if translated else safe_label(value, lang)


def _number(value):
    return format(value, ".8g") if isinstance(value, (int, float)) and not isinstance(value, bool) else "—"


def _criterion(value, lang):
    if value is None:
        return _t(lang, "원문 기준 미확인", "Source criterion unconfirmed")
    rule = value.get("rule")
    if rule == "gte":
        return "≥ " + _number(value.get("min"))
    if rule == "lte":
        return "≤ " + _number(value.get("max"))
    if rule == "between":
        return _number(value.get("min")) + " – " + _number(value.get("max"))
    return safe_label(value.get("text"), lang) or _t(lang, "정성 기준 미확인", "Qualitative criterion unconfirmed")


def _result(value, lang):
    if value.get("value") is not None:
        return _number(value["value"])
    if value.get("min") is not None and value.get("max") is not None:
        return _number(value["min"]) + " – " + _number(value["max"])
    return safe_label(value.get("text"), lang) or _t(lang, "결과 미확인", "Result unconfirmed")


def _evidence(records, package, lang):
    sources = {source["id"]: source for source in package["dossier"]["sources"]}
    verification = {record["documentId"]: record for record in package["verification"]["sources"]}
    if not records:
        st.caption(_t(lang, "연결된 원문 근거 미확인", "Linked source evidence unconfirmed"))
        return
    with st.expander(_t(lang, "원문 근거와 위치", "Source evidence and locations")):
        for evidence in records:
            source = sources[evidence["documentId"]]
            location = (_t(lang, "페이지 ", "Page ") + str(evidence["page"])) if evidence.get("page") else safe_label(evidence.get("locator"), lang)
            if not location and evidence.get("locator"):
                st.json(evidence["locator"], expanded=False)
            st.write(safe_label(source["label"], lang) + " · " + location)
            st.caption("SHA-256: " + evidence["sha256"])
            proof = verification.get(evidence["documentId"], {})
            current = proof.get("status") == "current" and proof.get("actualHash") == evidence["sha256"]
            st.caption(_t(lang, "원문 해시 확인", "Source hash verified") if current else _t(lang, "현재 원문 버전 재확인 필요", "Current source version needs verification"))
            if current and package.get("origin"):
                url = package["origin"] + "/api/work-materials/" + quote(evidence["documentId"], safe="") + "/file"
                if evidence.get("page"):
                    url += "#page=" + str(evidence["page"])
                st.link_button(_t(lang, "로컬 원문 열기", "Open local source"), url)


def _numeric_state(row):
    # Conflicts are a separate flag; a numeric comparison never resolves them.
    return compare_validation({**row, "criterionConflict": False})["status"]


def _dashboard_stats(variant):
    rows = [row for row in variant["validationRows"] if row["resultScope"] == "summary"]
    states = [_numeric_state(row) for row in rows]
    return {"rows": len(rows), "numeric": sum(state in {"within-entered-criterion", "outside-entered-criterion"} for state in states),
            "within": states.count("within-entered-criterion"), "outside": states.count("outside-entered-criterion"),
            "qualitative": states.count("qualitative-record"), "unassessed": sum(state not in {"within-entered-criterion", "outside-entered-criterion", "qualitative-record"} for state in states),
            "conflicts": sum(row.get("criterionConflict") is True for row in rows)}


def _row_plot_html(row, lang):
    """A row-local axis, preserving metric, range and the row's own criterion."""
    criterion, result = row.get("criterion"), row.get("result", {})
    finite = lambda value: isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if not criterion or criterion.get("rule") not in {"gte", "lte", "between"}:
        return ""
    vals = [result["value"]] if finite(result.get("value")) else [result.get("min"), result.get("max")]
    if not all(finite(value) for value in vals) or len(vals) == 2 and vals[0] > vals[1]:
        return ""
    rule = criterion["rule"]
    bounds = [criterion.get("min")] if rule == "gte" else [criterion.get("max")] if rule == "lte" else [criterion.get("min"), criterion.get("max")]
    if not all(finite(value) for value in bounds) or len(bounds) == 2 and bounds[0] > bounds[1]:
        return ""
    points = vals + bounds
    lo, hi = min(points), max(points)
    metric = label(row.get("metric", ""), lang)
    if rule == "lte" and metric in {"%RSD", "RSD %"}: lo = 0
    if rule == "gte" and metric in {"R", "R2"}: hi = max(1, hi)
    pad = max((hi - lo) * .16, abs(hi) * .002, .00001)
    lo, hi = lo - pad, hi + pad
    if metric in {"R", "R2"}:
        floor = -1 if metric == "R" else 0
        if any(value < floor or value > 1 for value in points): return ""
        lo, hi = max(floor, lo), min(1, hi)
    if metric in {"%RSD", "RSD %"}:
        if any(value < 0 for value in points): return ""
        lo = max(0, lo)
    span = hi - lo
    if not math.isfinite(span) or span <= 0:
        return ""
    x = lambda value: 14 + 252 * ((value - lo) / span)
    start = x(bounds[0]) if rule in {"gte", "between"} else 14
    end = x(bounds[-1]) if rule in {"lte", "between"} else 266
    color = "#9b7725" if row.get("criterionConflict") else "#b85e41" if _numeric_state(row) == "outside-entered-criterion" else "#297e73"
    caption = _t(lang, "해당 행 자체 축 · 회색: 기준 범위 · 선/점: 보고 결과", "This row's own axis · gray: criterion · line/dot: reported result")
    title = escape(label(row.get("analyte"), lang) + " / " + metric + " / " + caption, quote=True)
    return (f'<svg viewBox="0 0 280 34" role="img" aria-label="{title}" style="display:block;width:100%;max-width:340px;height:42px">'
            f'<title>{title}</title><line x1="14" y1="17" x2="266" y2="17" stroke="#dfe7ed" stroke-width="2"/>'
            f'<rect x="{start:.3f}" y="10" width="{max(0,end-start):.3f}" height="14" rx="5" fill="#dde9e6"/>'
            f'<line x1="{x(min(vals)):.3f}" y1="17" x2="{x(max(vals)):.3f}" y2="17" stroke="{color}" stroke-width="4"/>'
            + ''.join(f'<circle cx="{x(value):.3f}" cy="17" r="4" fill="{color}"/>' for value in {min(vals), max(vals)}) + '</svg>')


def _heatmap_html(variant, lang):
    rows = [row for row in variant["validationRows"] if row["resultScope"] == "summary"]
    analytes = list(dict.fromkeys(label(row["analyte"], lang) for row in rows))
    keys = list(dict.fromkeys(label(row["characteristic"], lang) for row in rows))
    colors = {"within-entered-criterion": ("#e3f1eb", "#256b5c", "●"), "outside-entered-criterion": ("#fff0e8", "#a44d2e", "!"),
              "criterion-conflict": ("#fff5d9", "#8b661d", "≠"), "qualitative-record": ("#edf2f8", "#657d94", "○")}
    headings = ''.join('<th style="padding:8px;font-size:11px;font-weight:600;color:#596e80">'+escape(label(_field_label(key, lang, "characteristic"), lang))+'</th>' for key in keys)
    body = []
    for analyte in analytes:
        cells = []
        for key in keys:
            matching = [row for row in rows if label(row["analyte"], lang) == analyte and label(row["characteristic"], lang) == key]
            if not matching: cells.append('<td style="text-align:center;color:#97a5b2">—</td>'); continue
            row = matching[0]; status = "criterion-conflict" if row.get("criterionConflict") else _numeric_state(row)
            bg, ink, symbol = colors.get(status, ("#f0f2f4", "#76808a", "—"))
            title = escape(_result(row["result"], lang) + " / " + _criterion(row["criterion"], lang) + " / " + str(row["metric"]), quote=True)
            cells.append(f'<td style="padding:5px;text-align:center"><span title="{title}" style="display:block;background:{bg};color:{ink};padding:7px;border-radius:5px;font-weight:700;font-size:15px">{symbol}</span></td>')
        body.append('<tr><th style="text-align:left;font-size:12px;padding:6px 12px 6px 0;font-weight:500;max-width:240px">'+escape(analyte)+'</th>'+''.join(cells)+'</tr>')
    return '<div style="overflow-x:auto"><table style="width:100%;min-width:520px;border-collapse:collapse"><thead><tr><th></th>'+headings+'</tr></thead><tbody>'+''.join(body)+'</tbody></table></div>'


def _dashboard(variant, package, lang):
    stats = _dashboard_stats(variant)
    columns = st.columns(4)
    for column, key, title in zip(columns, ["numeric", "outside", "conflicts", "qualitative"],
        [_t(lang,"요약 수치 대조","Numeric comparisons"),_t(lang,"기준 밖 수치","Outside criterion"),_t(lang,"기준 불일치 행","Conflicting-criterion rows"),_t(lang,"정성 서술","Qualitative records")]):
        column.metric(title, stats[key])
    st.caption(_t(lang, f"요약 {stats['rows']}행 · 미대조 {stats['unassessed']}행 · 기준 불일치는 별도 표시 · 최종 적합 판정 아님", f"{stats['rows']} summary rows · {stats['unassessed']} unassessed · conflicts are a separate flag · not a final conformity decision"))
    if stats["rows"]:
        st.markdown(_heatmap_html(variant, lang), unsafe_allow_html=True)
    else:
        st.caption(_t(lang,"요약표 결과 미기재","No summary results supplied"))
    st.caption(_t(lang, "● 수치 기준 내  ·  ! 수치 기준 밖  ·  ≠ 적용 기준 불일치  ·  ○ 정성 서술  ·  — 대조 미확정", "● Within numeric criterion  ·  ! Outside  ·  ≠ Conflicting criteria  ·  ○ Qualitative  ·  — Unassessed"))
    candidates = [row for row in variant["validationRows"] if row["resultScope"] == "summary" and (_numeric_state(row) == "outside-entered-criterion" or row.get("criterionConflict"))]
    if candidates:
        st.subheader(_t(lang,"먼저 확인할 결과","Results to review first"))
        for row in candidates:
            a, b, c = st.columns([2.5, 2, 3])
            a.write("**"+safe_label(row["analyte"],lang)+"**")
            a.caption(_field_label(row["characteristic"],lang,"characteristic")+" · "+safe_label(row["metric"],lang))
            b.write(_result(row["result"],lang)); b.caption(_t(lang,"문서 기준 ","Source criterion ")+_criterion(row["criterion"],lang))
            c.markdown(_row_plot_html(row, lang), unsafe_allow_html=True)
            if row.get("criterionConflict"): c.caption(_t(lang,"≠ 적용 기준 재확인","≠ Confirm applicable criterion"))
        st.caption(_t(lang,"각 그래프는 해당 행의 자체 축입니다. 서로 다른 지표·단위의 크기를 비교하지 않습니다.","Each graphic has its own row-local axis. Do not compare magnitudes across metrics or units."))
    else:
        st.caption(_t(lang,"요약표 기준 밖 수치·기준 불일치 없음. 승인·제품 동일성은 별도 확인합니다.","No outside-criterion values or criterion conflicts in the summary. Approval and product identity remain separate checks."))
    attention = [item for item in variant["interpretation"] if item["priority"] == "attention"]
    if attention:
        st.subheader(_t(lang,"검토 체크포인트","Review checkpoints"))
        st.dataframe([{_t(lang,"확인사항","Checkpoint"):label(item["title"],lang), _t(lang,"구분","Type"):_t(lang,"미확인","Unresolved") if item["kind"]=="unresolved" else _t(lang,"원문 사실","Source fact") if item["kind"]=="document-fact" else _t(lang,"검토 해석","Interpretation")} for item in attention], hide_index=True, width="stretch")


def _specifications(variant, package, lang):
    if not variant["specificationItems"]:
        st.caption(_t(lang,"기시법 항목 미기재","No specification items supplied"))
        return
    st.caption(_t(lang,"제품 규격 · MV 성능 기준과 구분","Product specifications · separate from MV performance criteria"))
    statuses = {"documented": _t(lang,"기재","Documented"),"partial":_t(lang,"일부 기재","Partial"),"not-documented":_t(lang,"미확인","Unconfirmed")}
    st.dataframe([{_t(lang,"항목","Item"):label(item["name"],lang),_t(lang,"제품 허용기준","Product acceptance criterion"):label(item["criterion"],lang),_t(lang,"설정 근거","Rationale"):statuses[item["rationale"]["status"]]} for item in variant["specificationItems"]],hide_index=True,width="stretch")
    with st.expander(_t(lang,"항목별 설정 근거·원문 펼치기","Explore item rationale and sources")):
        items = variant["specificationItems"]
        chosen = st.selectbox(_t(lang,"시험 항목","Test item"),[item["id"] for item in items],format_func=lambda key:label(next(item["name"] for item in items if item["id"]==key),lang),key=STATE_PREFIX+variant["id"]+"_spec_item")
        item = next(item for item in items if item["id"]==chosen); rationale=item["rationale"]
        st.write("**"+_t(lang,"제품 시험법","Product test method")+"**");st.write(safe_label(item["method"],lang))
        st.write("**"+_t(lang,"제품 허용기준","Product acceptance criterion")+"**");st.write(safe_label(item["criterion"],lang))
        st.write("**"+_t(lang,"항목을 확인하는 목적","Purpose of checking this item")+"**");st.write(safe_label(item["purpose"],lang))
        st.caption(statuses[rationale["status"]])
        st.write("**"+_t(lang,"문서에 기재된 근거 사실","Rationale stated in the document")+"**");st.write(safe_label(rationale.get("documented"),lang) or _t(lang,"현재 문서에서 확인하지 못했습니다.","Not established in the current document."))
        st.write("**"+_t(lang,"검토자의 해석 · 원문 사실과 구분","Reviewer interpretation · separate from source facts")+"**");st.write(safe_label(rationale["interpretation"],lang))
        st.write("**"+_t(lang,"미확인·추가 확보할 근거","Unconfirmed points and evidence needed")+"**");st.write(safe_label(rationale["missing"],lang))
        _evidence(item["evidence"],package,lang)


def _validation(variant, package, lang):
    if not variant["validationRows"]:
        st.caption(_t(lang,"밸리데이션 결과 미기재","No validation results supplied"))
        return
    st.caption(_t(lang,"각 행의 자체 기준으로 대조 · 기준 누락·불일치는 재확인","Each row uses its own criterion · missing or conflicting criteria require review"))
    labels={"criterion-conflict":_t(lang,"기준 불일치","Criteria conflict"),"criterion-unconfirmed":_t(lang,"기준 미확인","Criterion unconfirmed"),"qualitative-record":_t(lang,"정성 서술","Qualitative"),"result-missing":_t(lang,"결과 미확인","Result unconfirmed"),"invalid-range":_t(lang,"범위 재확인","Check range"),"within-entered-criterion":_t(lang,"수치 기준 내","Within criterion"),"outside-entered-criterion":_t(lang,"수치 기준 밖","Outside criterion")}
    scopes={"summary":_t(lang,"요약표","Summary"),"detail-mean":_t(lang,"상세 평균","Detail mean"),"detail-individual":_t(lang,"상세 개별","Detail individual"),"qualitative":_t(lang,"정성","Qualitative")}
    scope=st.radio(_t(lang,"결과 범위","Result scope"),["summary","attention","all"],format_func=lambda key:{"summary":_t(lang,"요약","Summary"),"attention":_t(lang,"확인 필요","Needs review"),"all":_t(lang,"상세 포함","Include detail")}[key],horizontal=True,key=STATE_PREFIX+variant["id"]+"_scope")
    rows=[row for row in variant["validationRows"] if scope=="all" or scope=="summary" and row["resultScope"]=="summary" or scope=="attention" and (row.get("criterionConflict") or _numeric_state(row)=="outside-entered-criterion")]
    st.dataframe([{_t(lang,"성분","Analyte"):label(row["analyte"],lang),_t(lang,"특성","Characteristic"):_field_label(row["characteristic"],lang,"characteristic"),_t(lang,"지표","Metric"):label(row["metric"],lang),_t(lang,"기준","Criterion"):_criterion(row["criterion"],lang),_t(lang,"결과","Result"):_result(row["result"],lang),_t(lang,"대조","Comparison"):labels[compare_validation(row)["status"]],_t(lang,"범위","Scope"):scopes[row["resultScope"]]} for row in rows],hide_index=True,width="stretch")
    with st.expander(_t(lang,"행별 수치·설명·원문 펼치기","Explore a result, note and source")):
        all_rows=variant["validationRows"]
        chosen=st.selectbox(_t(lang,"결과 행","Result row"),[row["id"] for row in all_rows],format_func=lambda key:next(label(row["analyte"],lang)+" · "+_field_label(row["characteristic"],lang,"characteristic")+" · "+scopes[row["resultScope"]] for row in all_rows if row["id"]==key),key=STATE_PREFIX+variant["id"]+"_validation_row")
        row=next(row for row in all_rows if row["id"]==chosen)
        st.subheader(_field_label(row["characteristic"],lang,"characteristic"));st.caption(_field_label(row["group"],lang,"group"))
        a,b=st.columns(2);a.write("**"+_t(lang,"이 행의 MV 기준","MV criterion for this row")+"**");a.write(_criterion(row["criterion"],lang));b.write("**"+_t(lang,"문서에 기재된 결과","Reported result")+"**");b.write(_result(row["result"],lang))
        st.caption(labels[compare_validation(row)["status"]]);st.markdown(_row_plot_html(row,lang),unsafe_allow_html=True)
        st.write(safe_label(row["note"],lang));_evidence(row["evidence"],package,lang)


def _interpretation(variant, package, lang):
    kinds={"document-fact":_t(lang,"원문 사실","Source fact"),"reviewer-interpretation":_t(lang,"검토 해석","Interpretation"),"unresolved":_t(lang,"미확인","Unresolved")}
    items=variant["interpretation"]
    if items:
        st.dataframe([{_t(lang,"확인사항","Checkpoint"):label(item["title"],lang),_t(lang,"구분","Type"):kinds[item["kind"]]} for item in items],hide_index=True,width="stretch")
        with st.expander(_t(lang,"검토 의견·근거 펼치기","Explore review opinion and evidence")):
            chosen=st.selectbox(_t(lang,"검토 쟁점","Review point"),[item["id"] for item in items],format_func=lambda key:next(label(item["title"],lang) for item in items if item["id"]==key),key=STATE_PREFIX+variant["id"]+"_opinion")
            item=next(item for item in items if item["id"]==chosen);st.caption(kinds[item["kind"]]);st.write(safe_label(item["text"],lang));_evidence(item["evidence"],package,lang)
    else:
        st.caption(_t(lang,"검토 의견 미기재","No review observations supplied"))
    with st.expander(_t(lang,"추가 질문","Open questions")):
        for question in variant["questions"]:
            st.write("• "+safe_label(question["text"],lang));_evidence(question["evidence"],package,lang)


def render(lang="ko", section_header=None):
    lang = "en" if lang == "en" else "ko"
    title = _t(lang, "속청 기시법 · 원문 근거 검토", "Sokcheong methods · source-grounded review")
    subtitle = _t(lang, "외부 검토용 초안 형식 · 로컬 비공개 자료 · 공식 승인 아님", "External-review draft format · local private materials · not an approval")
    if section_header:
        section_header(title, subtitle, "clipboard_check", "teal")
    else:
        st.title(title)
        st.caption(subtitle)
    live_url, private_path = os.environ.get("VCC_NORA_REVIEW_URL", "").strip(), os.environ.get("VCC_METHOD_REVIEW_PATH", "").strip()
    choices = (["live-api"] if live_url else []) + (["private-file"] if private_path else []) + ["upload"]
    session = _session()
    clear_rendered = bool(session["entries"])
    if clear_rendered:
        st.button(_t(lang, "이 세션의 검토자료·메모 지우기", "Clear this session's dossier and notes"),
                  key=STATE_PREFIX + "clear", on_click=_clear_session)
    choice_labels = {"live-api": _t(lang, "NORA 로컬 API · 현재 원문 확인", "NORA local API · current-source check"), "private-file": _t(lang, "설정된 비공개 JSON · 미검증 스냅샷", "Configured private JSON · unverified snapshot"), "upload": _t(lang, "로컬 JSON 직접 불러오기 · 미검증 스냅샷", "Open local JSON · unverified snapshot")}
    if not live_url and not private_path:
        st.info(_t(lang, "현재 연결 설정이 없습니다. 로컬 실행 환경에 VCC_NORA_REVIEW_URL(허용된 loopback API) 또는 VCC_METHOD_REVIEW_PATH(비공개 JSON 절대 경로)를 설정하거나 아래에서 검토 JSON을 선택하세요. 자료는 공개 앱 폴더에 복사하지 마세요.", "No source is configured. Set VCC_NORA_REVIEW_URL (an allowed loopback API) or VCC_METHOD_REVIEW_PATH (an absolute private JSON path) in the local runtime, or select a review JSON below. Keep materials outside public app assets."))
    with st.expander(_t(lang,"자료 연결 설정","Dossier connection")):
        choice = st.radio(_t(lang, "자료 연결 방식", "Dossier source"), choices, index=choices.index(session["mode"]) if session["mode"] in choices else 0,
                          format_func=lambda key: choice_labels[key], horizontal=True, key=STATE_PREFIX + "source")
    session["mode"] = choice
    try:
        if choice == "live-api":
            with st.spinner(_t(lang, "원문 해시와 근거를 다시 확인합니다…", "Rechecking source hashes and evidence…")):
                package = load_live(live_url)
        elif choice == "private-file":
            package = load_private_path(private_path)
        else:
            st.caption(_t(lang, "이 기능은 로컬 VCC 서버에서 사용하세요. 선택한 JSON은 현재 세션에서만 읽으며 원문이나 다른 서버로 전송하지 않습니다.", "Use this feature on the local VCC server. The selected JSON is read in the current session; it is not forwarded with original documents to another server."))
            epoch = st.session_state.get(STATE_PREFIX + "upload_epoch", 0)
            upload_key = STATE_PREFIX + "upload" + ("_" + str(epoch) if epoch else "")
            uploaded = st.file_uploader(_t(lang, "NORA 비공개 검토 JSON", "NORA private review JSON"), type=["json"], key=upload_key, max_upload_size=2)
            if uploaded is None:
                cached = session["entries"].get(session["upload"])
                if cached is None:
                    return
                package = cached["package"]
                st.caption(_t(lang, "이 세션에 불러온 미검증 스냅샷을 표시합니다. 다른 자료를 선택하면 별도로 보관합니다.",
                              "Showing the unverified snapshot loaded in this session. Selecting different material keeps its notes separate."))
            else:
                if uploaded.size > MAX_BYTES:
                    raise DossierError("Dossier exceeds the 2 MiB input limit")
                package = load_snapshot_bytes(uploaded.getvalue())
        fingerprint, entry = _activate_package(package, choice)
    except (DossierError, ValueError, TypeError) as exc:
        st.error(_t(lang, "검토 자료를 확인하지 못했습니다. 경로·API 실행 상태·JSON 형식을 확인하세요. 기존 프로파일과 검토 자료는 바꾸지 않았습니다.", "The review dossier could not be read. Check the path, local API and JSON format. Existing profiles and review data were not changed."))
        with st.expander(_t(lang, "오류 정보", "Error details")):
            st.code(str(exc))
        return
    if not clear_rendered:
        st.button(_t(lang, "이 세션의 검토자료·메모 지우기", "Clear this session's dossier and notes"),
                  key=STATE_PREFIX + "clear", on_click=_clear_session)
    dossier = package["dossier"]
    with st.expander(_t(lang,"검토 범위와 설명","Review scope and explanation")):
        st.subheader(safe_label(dossier["title"], lang))
        st.write(safe_label(dossier["summary"], lang))
    verification = package["verification"]
    if verification["status"] == "current":
        verified_count = sum(record.get("status") == "current" for record in verification["sources"])
        st.info(_t(lang, f"원문 {verified_count}/{len(dossier['sources'])} 확인 · 제품 동일성·분석법 승인 미확인", f"Sources {verified_count}/{len(dossier['sources'])} verified · product identity and method approval unconfirmed"))
    else:
        st.warning(_t(lang, "현재 원문 검증 미완료 · 스냅샷/변경 자료를 현재 원문으로 간주하지 마세요. 문서의 수치와 검토 해석을 확인 전 초안으로 읽으세요.", "Current-source verification is incomplete. Do not treat a snapshot or changed source as verified current evidence. Read the reported values and interpretations as an unconfirmed draft."))
    st.button(_t(lang, "자료·원문 상태 다시 읽기", "Reload dossier and source status"), key=STATE_PREFIX + "reload")
    with st.expander(_t(lang, "자료 버전과 검증 상태", "Dossier version and source verification")):
        st.write(_t(lang, "개정", "Revision") + ": " + _md(dossier["revision"]))
        st.caption("SHA-256: " + package["contentHash"])
        st.json(verification, expanded=False)
        if package["evidenceIssues"]:
            st.warning(_t(lang, "근거 인용 해시와 dossier의 원문 버전이 다릅니다. 재확인해야 합니다.", "Some cited hashes differ from the dossier source version and need rechecking."))
    variants = dossier["variants"]
    variant_ids = [variant["id"] for variant in variants]
    selected_id = st.radio(_t(lang, "제품 변형별 검토", "Review by product variant"), variant_ids,
                           index=variant_ids.index(entry["variant"]) if entry["variant"] in variant_ids else 0,
                           format_func=lambda key: safe_label(next(variant["title"] for variant in variants if variant["id"] == key), lang),
                           horizontal=True, key=STATE_PREFIX + "variant", on_change=_remember_variant, args=(fingerprint,))
    entry["variant"] = selected_id
    variant = next(item for item in variants if item["id"] == selected_id)
    identity = variant["identity"]
    st.caption(_t(lang,"제품명 매핑 미확인 · 미승인 검토 초안","Product-name mapping unconfirmed · unapproved review draft"))
    with st.expander(_t(lang,"기시법 ↔ MV 제품명 대응 확인","Confirm specification ↔ MV product-name mapping")):
        st.warning(_t(lang, "기시법 문서와 MV 문서의 제품명 매핑은 미확인입니다.", "The product-name mapping between the specification and MV documents is unconfirmed."))
        st.write(_t(lang, "기시법 제품명: ", "Specification product label: ") + _md(identity["specificationProductLabel"]))
        st.write(_t(lang, "MV 제품명: ", "MV product label: ") + _md(identity["validationProductLabel"]))
        st.write(safe_label(identity["note"], lang))
    dashboard, specs, validation, interpretation = st.tabs([_t(lang,"한눈에 보기","At a glance"),_t(lang, "항목·제품 기준과 선정 이유", "Items, product limits and rationale"), _t(lang, "MV 결과와 해당 기준", "MV results and their criteria"), _t(lang, "검토 의견·미확인 사항", "Review observations and open points")])
    with dashboard:
        _dashboard(variant, package, lang)
    with specs:
        _specifications(variant, package, lang)
    with validation:
        _validation(variant, package, lang)
    with interpretation:
        _interpretation(variant, package, lang)
    with st.expander(_t(lang, "참고 가이드 · 제품별 허용기준과 구분", "Guidance · separate from product-specific limits")):
        for guidance in dossier.get("guidance", []):
            st.link_button(safe_label(guidance["title"], lang), guidance["url"])
            st.write(safe_label(guidance.get("scopeNote"), lang))
    note_key = STATE_PREFIX + fingerprint + "_" + selected_id + "_note"
    entry["notes"][selected_id] = st.text_area(
        _t(lang, "이 세션의 검토 메모 · 원문 사실을 변경하지 않음", "Session review note · does not change source facts"),
        value=entry["notes"].get(selected_id, ""), key=note_key, max_chars=12000,
        on_change=_remember_note, args=(fingerprint, selected_id, note_key))
    st.caption(_t(lang, "독립적인 세션 검토 화면입니다. 기존 VCC 예시 결과·제품 프로파일을 채우거나 수정하지 않습니다. 자동 공유·공개·원문 저장은 수행하지 않습니다.", "An isolated session review. Existing VCC examples and product profiles are not populated or edited. No automatic sharing, publication or original-document storage is performed."))
