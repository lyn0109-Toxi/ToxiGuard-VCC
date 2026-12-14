"""Preview/map/apply local Excel cells to one active validation result table."""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json

import pandas as pd
import streamlit as st

import validation_excel_import as excel

IMPORTS_KEY = "validation_excel_imports"
HISTORY_KEY = "validation_excel_import_history"


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def refresh_import_context(context: dict) -> list[str]:
    """Downgrade stale import criteria even when visiting a report directly.

    Call from app initialization/report refresh as well as this import panel.
    Raw rows, limits and cell evidence remain in the immutable source packet.
    """
    imports = deepcopy(st.session_state.get(IMPORTS_KEY, {}))
    tables = dict(st.session_state.get("validation_ext_tables", {}))
    stale = []
    for profile_key, record in imports.items():
        expected = excel.context_fingerprint(profile_key, context)
        if not record.get("stale") and record["packet"]["context_fingerprint"] != expected:
            record["stale"] = True
            record["stale_reason"] = "Product/batch/profile context changed; applicability must be reviewed again"
            if profile_key in tables:
                frame = tables[profile_key].copy(deep=True)
                frame["Rule"] = "info"
                frame["Import status"] = "Context changed · Info only · source applicability unconfirmed"
                tables[profile_key] = frame
            st.session_state.pop(f"vcc_ext_editor_{profile_key}", None)
            stale.append(profile_key)
    if stale:
        st.session_state[IMPORTS_KEY] = imports
        st.session_state["validation_ext_tables"] = tables
    return stale


def apply_packet(packet: dict, profile_key: str, context: dict) -> dict:
    """Explicit application only; active context cannot be replaced by preview."""
    if st.session_state.get("validation_test_item", profile_key) != profile_key:
        raise excel.ExcelImportError("The active validation test changed; preview the mapping again")
    tables = excel.apply_to_tables(st.session_state.get("validation_ext_tables", {}), packet, profile_key, context)
    imports = deepcopy(st.session_state.get(IMPORTS_KEY, {}))
    previous = imports.get(profile_key)
    record = {"packet": deepcopy(packet), "stale": False,
              "applied_at": datetime.now(timezone.utc).isoformat(), "review_status": "Unconfirmed source snapshot"}
    if previous and previous["packet"]["import_id"] == packet["import_id"] and not previous.get("stale"):
        raise excel.ExcelImportError("This exact preview is already applied; change the mapping or select a new workbook")
    history = list(st.session_state.get(HISTORY_KEY, []))
    if previous:
        history.append(previous)
    st.session_state[HISTORY_KEY] = history[-10:]
    imports[profile_key] = record
    st.session_state[IMPORTS_KEY] = imports
    st.session_state["validation_ext_tables"] = tables
    st.session_state.pop(f"vcc_ext_editor_{profile_key}", None)
    return record


def _preview_frame(sheet: dict, headers: list[dict], header_row: int, end_row: int | None = None) -> pd.DataFrame:
    rows = []
    stop = min(header_row + 50, end_row if end_row is not None else len(sheet["rows"]))
    for number, cells in enumerate(sheet["rows"][header_row:stop], header_row + 1):
        row = {"Excel row": number}
        for header in headers:
            cell = cells[header["index"]]
            raw = cell["raw"]
            if cell["kind"] == "formula" and raw is None:
                raw = cell.get("formula")
            row[f"{header['column']} · {header['header']}"] = "" if raw is None else str(raw)
        rows.append(row)
    return pd.DataFrame(rows)


def provenance_rows(packet: dict) -> list[dict]:
    result = []
    for row in packet["provenance"]:
        for field, cell in row["source_cells"].items():
            result.append({"Field": field, "Sheet": cell["sheet"], "Cell": cell["coordinate"],
                           "Type": cell["kind"], "Raw": cell["raw"], "Number format": cell["number_format"],
                           "Formula": cell.get("formula"), "Cached snapshot": cell.get("cached"),
                           "Cache status": cell.get("cache_status"), "Cell SHA256": cell["cell_hash"]})
    return result


def _display_frame(records) -> pd.DataFrame:
    """Display mixed source types consistently without mutating typed records."""
    frame = pd.DataFrame(records)
    for column in frame.columns:
        if frame[column].dtype == object:
            present = [value for value in frame[column] if value is not None]
            if any(isinstance(value, str) for value in present) and any(not isinstance(value, str) for value in present):
                frame[column] = frame[column].map(lambda value: "" if value is None else str(value))
    return frame


def _render_review_journey(review, sheet, lang, prefix, animate, *, characteristic, series_id=None, group_id=None):
    from validation_journey import journey_html
    counter_key = prefix + "_replay_count"
    count = st.session_state.get(counter_key, 0)
    def replay():
        st.session_state[counter_key] = st.session_state.get(counter_key, 0) + 1
    flow, action = st.columns([5, 1], vertical_alignment="center")
    with flow:
        st.html(journey_html(review, lang, animate=animate, sheet_name=sheet["name"], characteristic=characteristic,
                             series_id=series_id, group_id=group_id, replay_token=count))
    action.button(_t(lang, "흐름 다시 보기", "Replay flow"), icon=":material/replay:",
                  key=prefix + "_replay", on_click=replay, disabled=not animate, width="stretch")
    return count


def _render_regression_review(review: dict, sheet: dict, lang: str, prefix: str, animate: bool) -> None:
    from validation_excel_visuals import regression_metrics_html, regression_chart_html, source_status_html
    selected = sheet["name"]
    options = [s["id"] for s in sheet["series"]]
    if not options:
        st.info(_t(lang, "이 시트에는 연결 가능한 회귀 X/Y 자료가 없습니다.", "No labelled regression X/Y data are connected in this worksheet."))
        return
    default = next((s["id"] for s in sheet["series"] if s["usable_points"]), options[0])
    chosen = st.pills(_t(lang, "회귀 세트", "Calibration series"), options, default=default,
                      format_func=lambda value: next(s["name"] for s in sheet["series"] if s["id"] == value),
                      key=prefix + "_series_" + sha256(selected.encode()).hexdigest()[:10]) or default
    series = next(s for s in sheet["series"] if s["id"] == chosen)
    replay = _render_review_journey(review, sheet, lang, prefix, animate, characteristic="linearity", series_id=chosen)
    st.html(regression_metrics_html(series, lang, animate=animate))
    plot, criteria = st.columns([2.8, 1], gap="medium")
    with plot:
        st.html(regression_chart_html(series, lang, animate=animate, residuals=True))
    with criteria:
        from validation_comparison_visuals import comparison_html
        st.html(comparison_html(series, lang, animate=animate, replay_token=replay))
    st.caption(_t(lang, "원문 X/Y의 OLS 회귀 · R² 단독 판정 안 함. 저장 수식값은 근거에서 확인합니다.",
                      "OLS from source X/Y. R² alone does not establish acceptance. Saved formula values are in the evidence."))
    if series["usable_points"] < series["expected_points"]:
        st.info(_t(lang, f"입력 대기·보류 {series['expected_points'] - series['usable_points']}점. 공란·수식·정성값을 0으로 바꾸지 않았습니다.",
                          f"{series['expected_points'] - series['usable_points']} points await input or review. Blanks, formulas and qualitative values were not replaced with zero."))
    with st.expander(_t(lang, "원문 셀과 계산 근거", "Source cells and calculation evidence"), expanded=False):
        st.html(source_status_html(sheet.get("statements", []), lang))
        rows = [{"Level": p["level"], "X": p["x_source"]["raw"], "Y": p["y_source"]["raw"],
                 "X cell": p["x_source"]["coordinate"], "Y cell": p["y_source"]["coordinate"],
                 "X type": p["x_source"]["kind"], "Y type": p["y_source"]["kind"], "Hold": ", ".join(p["hold_reasons"])} for p in series["points"]]
        st.dataframe(_display_frame(rows), hide_index=True, width="stretch")
        if series["source_metrics"]:
            st.dataframe(_display_frame([{"Metric": m["key"], "Workbook snapshot": m["value"], "Role": m["role"],
                                         "Cell": m["source"]["coordinate"], "Formula": m["source"].get("formula"),
                                         "Independent calculation matches snapshot": m["independent_calculation_matches_snapshot"]}
                                        for m in series["source_metrics"]]), hide_index=True, width="stretch")
        st.caption(f"{review['source']['filename']} · {selected} · SHA256 {review['source']['sha256']}")
        st.json({"regression_method": series["regression"].get("method"), "metadata": sheet["metadata"]}, expanded=False)


def _render_performance_review(panel: dict, lang: str, prefix: str, animate: bool, *, statements=(), review=None, sheet=None) -> None:
    from validation_performance_visuals import performance_chart_html
    from validation_excel_visuals import source_status_html
    groups = panel.get("groups", [])
    ids = [group["id"] for group in groups]
    group_id = ids[0] if ids else None
    if len(ids) > 1:
        def group_label(value):
            item = next(group for group in groups if group["id"] == value)
            unit = item.get("unit") or _t(lang, "단위 확인", "Unit pending")
            row = str(item.get("section", "")).rsplit(":", 1)[-1]
            location = _t(lang, f"원문 {row}행", f"Source row {row}") if row.isdigit() else str(item.get("section", ""))
            return " · ".join(str(part) for part in (item["label"], unit, location) if part)
        group_id = st.selectbox(_t(lang, "데이터 그룹", "Data group"), ids,
            format_func=group_label,
            key=prefix + "_group_" + sha256("|".join(ids).encode()).hexdigest()[:10])
    group = next((group for group in groups if group["id"] == group_id), {})
    replay = _render_review_journey(review, sheet, lang, prefix, animate, characteristic=panel["kind"], group_id=group_id) if review is not None and sheet is not None else 0
    plot, criteria = st.columns([2.8, 1], gap="medium")
    with plot:
        st.html(performance_chart_html(panel, lang, animate=animate, group_id=group_id, show_snapshots=False))
    with criteria:
        from validation_comparison_visuals import comparison_html
        st.html(comparison_html(group or panel, lang, animate=animate, replay_token=replay))
    signals = [{**signal, "reference_label": signal.get("reference_label") or item.get("metrics", {}).get("reference_label"),
                "source_group": item.get("label", ""), "source_group_id": item.get("id", "")}
               for item in groups if item.get("analyte", "") == group.get("analyte", "")
               for signal in item.get("signals", [])]
    seen_signals = set()
    for signal in signals:
        if signal.get("code") in {"confirmed_loq_above_reporting", "confirmed_loq_above_required_concentration", "confirmed_loq_above_quantitation_requirement"}:
            value, reference, unit = signal["value"], signal["reference"], signal.get("unit", "")
            reference_label = signal.get("reference_label") or _t(lang, "보고수준", "Reporting level")
            identity = (signal["code"], value, reference, unit, reference_label)
            if identity in seen_signals:
                continue
            seen_signals.add(identity)
            scope_note = (_t(lang, f"동일 분석대상 다른 그룹({signal['source_group']}): ", f"Other group for this analyte ({signal['source_group']}): ")
                          if signal.get("source_group_id") != group_id else "")
            st.warning(scope_note + _t(lang, f"원문 실험 확인 LOQ {value:g} {unit} > {reference_label} {reference:g} {unit}. 저농도 정량 근거를 확인하세요.",
                                            f"Source-reported confirmed LOQ {value:g} {unit} exceeds {reference_label}: {reference:g} {unit}. Review the low-level quantitation evidence."))
    with st.expander(_t(lang, "원문 셀과 계산 근거", "Source cells and calculation evidence"), expanded=False):
        st.html(source_status_html(statements, lang))
        evidence = []
        seen = set()
        def add(source, role, scope_label=None):
            identity = (source.get("sheet"), source.get("coordinate"), role, scope_label)
            if identity not in seen:
                seen.add(identity)
                evidence.append({"Group": scope_label or group.get("label", ""), "Sheet": source.get("sheet"), "Cell": source.get("coordinate"),
                    "Raw": source.get("raw"), "Type": source.get("kind"), "Role": role,
                    "Formula": source.get("formula"), "Cached snapshot": source.get("cached"),
                    "Number format": source.get("number_format"), "Source SHA256": source.get("source_sha256")})
        for point in group.get("points", []):
            for source in point.get("sources", []):
                add(source, "calculation_input" if point.get("usable") else "held_input")
        for snapshot in group.get("source_values", []) if group else panel.get("source_values", []):
            if snapshot.get("source"):
                add(snapshot["source"], snapshot.get("role", "source_literal"))
        for hold in group.get("holds", []) if group else panel.get("holds", []):
            for source in hold.get("sources", []):
                add(source, hold.get("reason", "held"))
        for signal in signals:
            for source in signal.get("sources", []):
                add(source, "source_comparison", signal.get("source_group"))
        for check in group.get("checks", []):
            for source in check.get("sources", []):
                add(source, "criterion_comparison")
        if evidence:
            st.dataframe(_display_frame(evidence), hide_index=True, width="stretch")
        st.json({"characteristic": panel.get("kind"), "group": group.get("label"), "unit": group.get("unit"),
                 "metrics": group.get("metrics", {}), "notes": group.get("notes", panel.get("notes", [])),
                 "checks": group.get("checks", []), "holds": group.get("holds", [])}, expanded=False)


def workbook_coverage_rows(review: dict, lang="ko") -> list[dict]:
    """Describe connected analytical blocks, without claiming every cell was checked."""
    from validation_performance_visuals import characteristic_label
    sheets = {sheet["name"]: sheet for sheet in review.get("sheets", [])}
    inventory = review.get("source_sheets") or [{"name": name} for name in sheets]
    rows = []
    for source in inventory:
        name = source["name"]
        sheet = sheets.get(name, {})
        series = sheet.get("series", [])
        row = {_t(lang,"시험 시트","Worksheet"): name,
               _t(lang,"회귀","Regression"): str(sum(s.get("regression", {}).get("status") == "calculated" for s in series))+" / "+str(len(series)) if series else "—"}
        for kind in ("accuracy", "precision", "robustness", "lod", "loq"):
            panel = sheet.get("panels", {}).get(kind, {})
            groups = panel.get("groups", [])
            count = sum(bool(group.get("metrics", {}).get("n")) for group in groups)
            status = panel.get("status", "waiting")
            row[characteristic_label(kind, lang)] = (str(count)+_t(lang,"그룹"," groups") if count else _t(lang, {"source_only":"원문 기록","held":"확인 필요","not_applicable":"해당 없음"}.get(status,"—"), {"source_only":"Source record","held":"Review needed","not_applicable":"N/A"}.get(status,"—")))
        rows.append(row)
    return rows


def _render_coverage(review, lang, prefix, names):
    rows = workbook_coverage_rows(review, lang)
    if len(rows) < 2:
        return
    matrix_key = prefix + "_coverage"
    def select_sheet():
        selection = st.session_state.get(matrix_key, {}).get("selection", {}).get("rows", [])
        if selection and 0 <= selection[0] < len(rows):
            name = list(rows[selection[0]].values())[0]
            if name in names:
                st.session_state[prefix + "_sheet"] = name
    with st.expander(_t(lang,"전체 시트 연결 현황", "Workbook coverage"), expanded=False):
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=min(360, 36+35*len(rows)),
                     on_select=select_sheet, selection_mode="single-row", key=matrix_key)
        st.caption(_t(lang,"행을 선택하면 시험 시트로 이동합니다. 숫자는 연결된 계산 세트·그룹 수이며, 전체 셀 검증이나 적합 승인을 뜻하지 않습니다.",
                          "Select a row to open its worksheet. Counts identify connected calculation sets and groups; they do not certify every cell or approve validation."))
        if review.get("unreviewed_sections"):
            st.json({"unreviewed_sections": review["unreviewed_sections"]}, expanded=False)


def _render_method_review(review: dict, lang: str = "ko", *, profile_key: str = "assay", prefix: str = "vex_review") -> None:
    """Choose one worksheet and validation characteristic with exact source evidence."""
    from validation_design import design_style, workbook_header_html
    animate = st.session_state.get("vcc_motion_preference", True)
    st.html(design_style())
    st.html(workbook_header_html(review, lang, animate=animate))
    if review.get("coverage_status") == "resource_limit_exceeded":
        limits = review.get("review_limits", {})
        sets, points = limits.get("max_series", 200), limits.get("max_point_slots", 10000)
        st.warning(_t(lang, f"자동 회귀 한도({sets:,}세트 / {points:,}점)를 초과해 분석을 보류했습니다. 부분 결과는 표시하지 않습니다. 파일을 나눠 다시 가져오세요.",
                            f"Automatic regression exceeded its limit ({sets:,} sets / {points:,} point slots). Analysis is held and partial results are not shown. Split the file and import again."))
    elif review.get("detection_holds"):
        st.info(_t(lang, f"X/Y 연결이 모호한 {len(review['detection_holds'])}개 구간은 자동 회귀에서 제외했습니다. 원문 셀을 확인하세요.",
                          f"{len(review['detection_holds'])} ambiguous X/Y blocks were excluded from automatic regression. Check their source cells."))
    if review.get("performance", {}).get("status") == "resource_limit_exceeded":
        st.warning(_t(lang, "밸리데이션 자료가 자동 검토 한도를 초과했습니다. 파일을 나눠 다시 가져오세요.", "Validation data exceed the automatic review limit. Split the file and import again."))
    sheets = review.get("sheets", [])
    if not sheets:
        return
    names = [sheet["name"] for sheet in sheets]
    aliases = {"assay": ("함량","assay"), "dissolution": ("용출","dissolution"), "related_substances": ("분해","유연","related"), "elemental_impurities": ("금속","원소","element"), "nitrosamines": ("니트로","nitros")}
    preferred = next((name for name in names if any(word in name.casefold() for word in aliases.get(profile_key, ()))), names[0])
    _render_coverage(review, lang, prefix, names)
    sheet_control, characteristic_control = st.columns([1, 2.4], vertical_alignment="bottom")
    selected = sheet_control.selectbox(_t(lang, "시험 시트", "Test worksheet"), names, index=names.index(preferred), key=prefix + "_sheet")
    sheet = next(s for s in sheets if s["name"] == selected)
    scope_info = next((entry for entry in review.get("source_sheets", []) if entry["name"] == selected), {})
    unreviewed = scope_info.get("unreviewed_sections", [])
    if unreviewed:
        labels = ", ".join(str(entry.get("label", "")) for entry in unreviewed)
        coa_linked = any(item.get("sheet") == selected for item in review.get("coa", {}).get("items", []))
        st.caption(_t(lang, ("COA 요약에서 시료 결과 확인: " if coa_linked else "추가 확인 영역: ")+labels+". 아래는 연결된 시험법 성능의 계산·기준 비교입니다.",
                           ("Sample results in the COA summary: " if coa_linked else "Additional source review: ")+labels+". The graphics below cover the connected method-performance calculations and criteria."))
    panels = sheet.get("panels", {})
    characteristic = "linearity"
    sheet_key = prefix + "_" + sha256(selected.encode()).hexdigest()[:10]
    if panels:
        from validation_performance_visuals import performance_overview_html, characteristic_label
        choices = (["linearity"] if sheet.get("series") else []) + ["accuracy", "precision", "robustness", "lod", "loq"]
        characteristic = characteristic_control.pills(_t(lang, "밸리데이션 항목", "Validation characteristic"), choices, default=choices[0],
            format_func=lambda key: _t(lang, "회귀", "Regression") if key == "linearity" else characteristic_label(key, lang), key=sheet_key + "_characteristic") or choices[0]
        st.html(performance_overview_html(panels, lang, animate=animate))
    if characteristic == "linearity":
        _render_regression_review(review, sheet, lang, prefix, animate)
    else:
        panel = panels.get(characteristic, {"kind": characteristic, "status": "waiting", "groups": []})
        _render_performance_review(panel, lang, sheet_key + "_" + characteristic, animate, statements=sheet.get("statements", []), review=review, sheet=sheet)
    st.download_button(_t(lang, "밸리데이션·근거 데이터 받기", "Download validation and source data"),
                       json.dumps(review, ensure_ascii=False, indent=2), file_name="VCC_validation_workbook_review.json", mime="application/json", key=prefix + "_download", on_click="ignore")


def render_workbook_review(review: dict, lang: str = "ko", *, profile_key: str = "assay", prefix: str = "vex_review") -> None:
    """Open sample-level COA review first when supported source records exist."""
    coa = review.get("coa") or {}
    if coa.get("items"):
        from validation_coa_ui import render_coa_review
        summary, method = st.tabs([_t(lang,"COA 요약","COA summary"), _t(lang,"시험법 밸리데이션","Method validation")])
        with summary:
            render_coa_review(coa,lang,prefix=prefix + "_coa")
        with method:
            _render_method_review(review,lang,profile_key=profile_key,prefix=prefix)
    else:
        _render_method_review(review,lang,profile_key=profile_key,prefix=prefix)


def render(lang: str, profile_key: str, context: dict) -> dict | None:
    """Called before validation result widgets; applies only after explicit click."""
    refresh_import_context(context)
    scope = excel.context_fingerprint(profile_key, context)
    prefix = "vex_" + scope[:16]
    with st.container(key=prefix + "_workspace"):
        active = st.session_state.get(IMPORTS_KEY, {}).get(profile_key)
        if active:
            source = active["packet"]["source"]
            st.caption(f"{source['filename']} · {source['sheet']}")
            if active.get("stale"):
                st.warning(_t(lang, "제품·배치 맥락이 바뀐 가져오기입니다. 원수치는 보존하고 판정은 Info로 돌렸습니다. 현재 적용 근거를 다시 확인하세요.",
                                   "Imported context changed. Source values are retained and rules downgraded to Info. Review applicability again."))
            with st.expander(_t(lang, "적용된 원문 셀과 수식·캐시 확인", "Applied cell, formula and cache provenance")):
                st.caption(f"SHA256 {source['sha256']}")
                st.dataframe(_display_frame(provenance_rows(active["packet"])), hide_index=True, width="stretch")
                st.download_button(_t(lang, "가져오기 근거 JSON", "Import provenance JSON"),
                                   json.dumps(active, ensure_ascii=False, indent=2), file_name="validation_import_provenance.json",
                                   mime="application/json", key=prefix + "_download")
        intro = st.empty()
        uploaded = st.file_uploader(_t(lang, "Excel 파일 (.xlsx / .xls)", "Excel workbook (.xlsx / .xls)"),
                                    type=["xlsx", "xls"], max_upload_size=10, key=prefix + "_file")
        if uploaded is None:
            from validation_design import design_style, upload_intro_html
            st.html(design_style())
            intro.html(upload_intro_html(lang, animate=st.session_state.get("vcc_motion_preference", True)))
            st.session_state.pop("_validation_excel_review", None)
            return None
        blob = uploaded.getvalue()
        digest = sha256(blob).hexdigest()
        try:
            cached = st.session_state.get("_validation_excel_preview", {})
            if cached.get("sha256") != digest or cached.get("scope") != scope or cached.get("reader_build") != excel.REVIEW_BUILD:
                workbook = excel.read_workbook(blob, uploaded.name)
                st.session_state["_validation_excel_preview"] = {"sha256": digest, "scope": scope, "reader_build": excel.REVIEW_BUILD, "workbook": workbook}
            else:
                workbook = cached["workbook"]
            review = excel.build_validation_review(workbook)
            st.session_state["_validation_excel_review"] = {"context_fingerprint": scope, "review": review, "profile_key": profile_key}
            if review["sheets"] or review.get("detection_holds") or review.get("coa", {}).get("items"):
                render_workbook_review(review, lang, profile_key=profile_key, prefix=prefix + "_review_" + digest[:12])
            with st.expander(_t(lang, "결과표 적용과 수동 셀 매핑", "Apply result table and map cells manually"), expanded=not bool(review["sheets"] or review.get("coa", {}).get("items"))):
                st.caption(_t(lang, "가져오기 한도: 파일 10 MB · 20시트 · 시트당 2,000행/64열 · 전체 60,000셀", "Import limits: 10 MB · 20 sheets · 2,000 rows/64 columns per sheet · 60,000 cells total"))
                # Mapping widget identity follows the file, not just the profile.
                key = prefix + "_" + digest[:12]
                sheet_name = st.selectbox(_t(lang, "시트", "Sheet"), [s["name"] for s in workbook["sheets"]], key=key + "_sheet")
                sheet = next(s for s in workbook["sheets"] if s["name"] == sheet_name)
                if not sheet["rows"]:
                    st.info(_t(lang, "이 시트는 비어 있습니다.", "This sheet is empty."))
                    return None
                # Sheet-specific keys prevent mapping a previous sheet accidentally.
                key += "_" + sha256(sheet_name.encode()).hexdigest()[:8]
                layout = st.selectbox(_t(lang, "가져올 영역 형태", "Source layout"), ["table", "block"],
                                      format_func=lambda mode: _t(lang, "헤더가 있는 표" if mode == "table" else "셀 블록 직접 지정 (헤더 없음)",
                                                                 "Table with a header" if mode == "table" else "Explicit cell block (no header)"), key=key + "_layout")
                start_row, item_mode = None, "column"
                if layout == "table":
                    header = st.number_input(_t(lang, "헤더 행 (Excel 1부터)", "Header row (Excel starts at 1)"),
                                             min_value=1, max_value=len(sheet["rows"]), value=1, step=1, key=key + "_header")
                    headers = excel.sheet_headers(workbook, sheet_name, int(header))
                    if int(header) >= len(sheet["rows"]):
                        st.info(_t(lang, "헤더 다음에 데이터 행이 없습니다.", "There are no data rows after this header."))
                        return None
                    start_row = int(header) + 1
                    row_key = key + f"_h{header}"
                else:
                    st.caption(_t(lang, "시작·끝 행과 원문 열을 직접 지정합니다. 선택한 병합셀은 자동으로 풀거나 값을 이어받지 않습니다.",
                                       "Choose first/last rows and original columns. Selected merged cells are never filled or inferred."))
                    start_row = int(st.number_input(_t(lang, "첫 데이터 행", "First data row"), min_value=1, max_value=len(sheet["rows"]), value=1, step=1, key=key + "_start"))
                    header = None
                    headers = [{"column": excel.column_letter(i + 1), "index": i, "header": ""} for i in range(sheet["max_column"])]
                    row_key = key + f"_block_s{start_row}"
                    item_mode = st.selectbox(_t(lang, "행 식별 기준", "Row identifier basis"), ["column", "coordinate"],
                        format_func=lambda mode: _t(lang, "원문 항목 열 매핑" if mode == "column" else "결과 셀 좌표를 식별자로 사용",
                                                   "Mapped source Item column" if mode == "column" else "Use Result cell coordinates as identifiers"), key=row_key + "_item_mode")
                    if item_mode == "coordinate":
                        st.caption(_t(lang, "좌표는 원문 위치입니다. 검체명·실험 ID·독립 시험 수를 뜻하지 않습니다. 선택 범위의 공란도 Info로 보존합니다.",
                                           "Coordinates identify source cells, not samples, run IDs or independent tests. Selected blanks remain Info."))
                end_row = st.number_input(_t(lang, "마지막 데이터 행 (서명·주석 행 제외)", "Last data row (exclude signatures/footnotes)"),
                                          min_value=start_row, max_value=len(sheet["rows"]), value=len(sheet["rows"]), step=1,
                                          key=row_key + "_end")
                st.dataframe(_preview_frame(sheet, headers, start_row - 1, int(end_row)), hide_index=True, width="stretch")
                st.caption(_t(lang, "미리보기는 원문 셀 값입니다. 퍼센트 서식의 저장 소수와 표시 백분율을 구분하세요. 첫 50행만 표시합니다.",
                                   "Preview shows raw cells, including stored percent fractions. First 50 rows only."))
                key = row_key + ("_coords" if item_mode == "coordinate" else "")
                options = ["", *[h["column"] for h in headers]]
                names = {h["column"]: f"{h['column']} · {h['header'] or '(blank header)'}" for h in headers}
                labels = {"Item": ("항목/행 식별자", "Item / row identifier"), "Result": ("결과", "Result"), "Unit": ("단위", "Unit"),
                          "Rule": ("비교 규칙", "Rule"), "Lower": ("하한", "Lower limit"), "Upper": ("상한", "Upper limit"), "Note": ("비고", "Note")}
                mapping = {}
                suggested = excel.suggest_mapping(headers)
                st.caption(_t(lang, "정확히 일치하는 고유 헤더만 매핑을 제안합니다. 사용자 선택을 덮지 않으며 아래 미리보기와 적용 확인이 필요합니다.",
                                   "Only exact unique header aliases are suggested. User choices are retained; preview and explicit confirmation are still required."))
                columns = st.columns(2)
                for index, field in enumerate(excel.FIELDS):
                    if field == "Item" and item_mode == "coordinate":
                        mapping[field] = ""
                        continue
                    mapping[field] = columns[index % 2].selectbox(_t(lang, *labels[field]), options,
                        index=options.index(suggested.get(field, "")),
                        format_func=lambda col: names.get(col, _t(lang, "매핑 안 함", "Not mapped")), key=key + "_map_" + field)
                unit_mode = st.selectbox(_t(lang, "단위 근거", "Unit basis"), ["column", "constant", "unitless"],
                                        format_func=lambda mode: _t(lang, {"column": "단위 열 매핑", "constant": "일정 단위 명시", "unitless": "전체 행 무차원 명시"}[mode],
                                                                   {"column": "Mapped unit column", "constant": "Declared constant unit", "unitless": "All rows declared dimensionless"}[mode]), key=key + "_unit_mode")
                unit_constant = st.text_input(_t(lang, "일정 단위", "Constant unit"), key=key + "_unit_constant") if unit_mode == "constant" else ""
                unitless_blanks = st.checkbox(_t(lang, "매핑된 단위 열의 공란은 무차원으로 명시", "Declare blanks in the mapped unit column dimensionless"), key=key + "_unitless")
                numeric_text = st.checkbox(_t(lang, "숫자 텍스트를 숫자로 변환 (쉼표·단위 포함 문자는 제외)", "Explicitly convert numeric text (no commas or embedded units)"), key=key + "_numeric_text")
                cached_formulas = st.checkbox(_t(lang, "수식의 저장 캐시를 미검증 스냅샷으로 가져오기 (판정 Info 유지)", "Import formula caches as unverified snapshots (Info only)"), key=key + "_cached")
                percent_mode = st.selectbox(_t(lang, "퍼센트 서식 숫자의 기준", "Percent-formatted number basis"), ["reject", "stored", "display"],
                                           format_func=lambda mode: _t(lang, {"reject": "미선택 · % 서식 적용 보류", "stored": "저장된 소수 그대로", "display": "표시 백분율 (×100)"}[mode],
                                                                      {"reject": "Not selected · block percent formatting", "stored": "Stored fraction", "display": "Displayed percent (×100)"}[mode]), key=key + "_percent")
                if unit_mode != "column":
                    mapping["Unit"] = ""
                packet = excel.map_sheet(workbook, sheet_name, int(header) if header is not None else None, mapping, profile_key=profile_key, context=context,
                                         unit_mode=unit_mode, unit_constant=unit_constant, unitless_blanks=unitless_blanks,
                                         numeric_text=numeric_text, cached_formulas=cached_formulas, percent_mode=percent_mode, end_row=int(end_row),
                                         start_row=start_row, item_mode=item_mode)
                st.markdown("**" + _t(lang, "적용할 결과표", "Result table to apply") + "**")
                st.dataframe(_display_frame(packet["rows"]), hide_index=True, width="stretch")
                st.caption(_t(lang, "누락 규칙은 info, 한도는 공란입니다. 수식·공란·대시·정성 결과는 Info로 남습니다. 실제 시험 실행·밸리데이션 승인과 구분합니다.",
                                   "Missing rules remain info and limits blank. Formulas, blanks, dashes and qualitative results stay Info; no run or validation approval is created."))
                with st.expander(_t(lang, "적용 전 셀 출처·원문 타입 확인", "Cell provenance and original types before apply")):
                    st.dataframe(_display_frame(provenance_rows(packet)), hide_index=True, width="stretch")
                confirmed = st.checkbox(_t(lang, "매핑·단위·기준과 현재 제품/배치 범위를 확인하고 이 시험 결과표를 교체합니다", "Confirm mapping, units, criteria and current product/batch scope; replace this test table"), key=key + "_confirm")
                already = active and not active.get("stale") and active["packet"]["import_id"] == packet["import_id"]
                if st.button(_t(lang, "현재 시험 결과표에 적용", "Apply to this validation test"), disabled=not confirmed or bool(already), type="primary", key=key + "_apply"):
                    record = apply_packet(packet, profile_key, context)
                    st.success(_t(lang, "현재 시험의 결과표와 셀 출처를 저장했습니다. 출처 적용 근거와 승인 여부는 별도 검토하세요.",
                                      "Result table and cell provenance saved for this test. Review applicability and approval separately."))
                    return record
        except excel.ExcelImportError as exc:
            st.info(_t(lang, "가져오기 전 확인: ", "Before importing: ") + str(exc))
    return None
