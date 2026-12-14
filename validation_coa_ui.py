"""COA review summary and explicit per-sample evidence navigation."""
from __future__ import annotations

import json
import pandas as pd
import streamlit as st

from validation_coa import CATEGORIES, coa_groups
from validation_coa_visuals import category_label, coa_summary_html, criterion_text


def _t(lang, ko, en):
    return ko if lang == "ko" else en


def review_reason(item, lang="ko"):
    labels = {
        "product_assay_specification_missing":("제품 함량 규격 미연결","Product assay specification missing"),
        "product_impurity_specification_missing":("제품 불순물 규격 미연결","Product impurity specification missing"),
        "product_dissolution_release_criterion_missing":("제품 용출 Q 규격 미연결","Product dissolution Q criterion missing"),
        "confirmed_loq_above_reporting_concentration":("확인 LOQ가 보고 수준 초과","Confirmed LOQ exceeds reporting level"),
        "below_lod":("검출한계 미만","Below LOD"),"below_loq":("정량한계 미만","Below LOQ"),
        "above_range":("검량 범위 초과","Above calibration range"),"above_calibration_range":("검량 범위 초과","Above calibration range"),
        "above_validated_range":("검증한 정량 범위 초과","Above validated quantitation range"),
        "missing_or_extra_vessel_observations":("계획 용기 수와 입력 불일치","Vessel observations do not match plan"),
        "previous_concentration_timepoint_incomplete":("이전 시점 농도 누락","Earlier concentration time point incomplete"),
        "unsupported_or_incomplete_dissolution_conversion":("누적 용출 환산 근거 확인","Cumulative dissolution conversion needs review"),
        "loq_confirmation_recovery_outside_limits":("LOQ 확인 회수율 기준 밖","LOQ recovery outside criteria"),
        "loq_confirmation_precision_unresolved_or_outside_limits":("LOQ 정밀성 근거·기준 확인","LOQ precision evidence or criterion needs review"),
        "insufficient_loq_confirmation_preparations":("LOQ 확인 조제 수 부족","Insufficient LOQ preparations"),
        "incomplete_loq_confirmation_observation":("LOQ 확인 입력 누락","LOQ observation incomplete"),
        "confirmed_detection_quantitation_limits_unresolved":("LOD·LOQ 근거 확인","LOD/LOQ evidence pending"),
        "reporting_range_unresolved":("보고 범위 확인","Reporting range pending"),
        "reporting_percentage_concentration_mismatch":("보고 농도와 백분율 불일치","Reporting concentration and percent mismatch"),
        "impurity_factor_path_unresolved":("불순물 보정계수 경로 확인","Impurity correction path pending"),
        "main_component_concentration_or_units_unresolved":("주성분 농도·단위 확인","Main-component concentration or unit pending"),
        "incomplete_sample_response_or_nominal_concentration":("시료 응답·기준농도 입력 확인","Sample response or nominal concentration missing"),
        "coa_basis_or_water_correction_unresolved":("표준품 역가·수분 보정 확인","Standard potency/water correction pending"),
        "invalid_standard_preparation":("표준액 조제 입력 확인","Standard preparation needs review"),
        "missing_standard_coa_identifier":("표준품 COA 식별자 미확인","Standard COA identifier missing"),
        "batch_not_identified":("배치 미확인","Batch not identified"),
        "missing_sample_identifier":("시료 식별자 미확인","Sample identifier missing"),
        "duplicate_sample_identifier":("시료 식별자 중복","Duplicate sample identifier"),
        "missing_or_duplicate_sample_or_raw_record_identifier":("시료·원자료 식별자 확인","Sample or raw-record identifier pending"),
        "missing_or_duplicate_sample_or_preparation_identifier":("시료·조제 식별자 확인","Sample or preparation identifier pending"),
        "invalid_lod_loq_order":("LOD·LOQ 순서 확인","LOD/LOQ order invalid"),
        "loq_outside_calibration_range":("LOQ가 검량 범위 밖","LOQ outside calibration range"),
    }
    informational={"single_point_method_applicability_unconfirmed","source_exposure_comparison_not_approved_specification", "method_applicability_and_release_unconfirmed","vessel_variability_is_not_release_or_equivalence_acceptance"}
    result=[]
    for code in [*item.get("reasons",[]), *item.get("limitations",[])]:
        if code in informational:
            continue
        label = _t(lang,*labels[code]) if code in labels else _t(lang,"원문 입력·환산 근거 확인","Source input or conversion needs review")
        if label not in result:
            result.append(label)
    return "; ".join(result)


def render_coa_review(packet, lang="ko", *, prefix="vcoa"):
    animate = st.session_state.get("vcc_motion_preference", True)
    counter = prefix + "_replay_count"
    def replay():
        st.session_state[counter] = st.session_state.get(counter, 0) + 1
    groups = coa_groups(packet)
    available = [kind for kind in CATEGORIES if any(group["category"] == kind for group in groups)]
    choose, action = st.columns([5, 1], vertical_alignment="bottom")
    selected = choose.pills(_t(lang,"COA 항목", "COA items"), ["all", *available], default="all",
        format_func=lambda key: _t(lang,"전체", "All") if key == "all" else category_label(key,lang), key=prefix + "_category") or "all"
    action.button(_t(lang,"요약 다시 보기", "Replay summary"), icon=":material/replay:", key=prefix + "_replay",
                  on_click=replay, disabled=not animate, width="stretch")
    category = None if selected == "all" else selected
    st.html(coa_summary_html(packet,lang,animate=animate,category=category,replay_token=st.session_state.get(counter,0)))
    contexts = list(dict.fromkeys(str(entry["value"]) for entry in packet.get("contexts", []) if entry.get("value")))
    if contexts:
        st.caption(_t(lang,"원문 제품 정보: ","Source product context: ")+" / ".join(contexts))
    options = [group for group in groups if category is None or group["category"] == category]
    if options:
        with st.expander(_t(lang,"개별 시료·시점과 계산 근거", "Individual samples, study times and evidence"), expanded=False):
            def label(key):
                group = next(g for g in options if g["id"] == key)
                return " / ".join(str(v) for v in (category_label(group["category"],lang),group.get("sheet"),group.get("unit")) if v)
            selected_group = st.selectbox(_t(lang,"검토할 시험항목", "Test group to inspect"), [g["id"] for g in options],
                format_func=label, key=prefix + "_group_" + selected)
            group = next(g for g in options if g["id"] == selected_group)
            rows=[]
            status_labels = {"within":_t(lang,"원문 수치 기준 내","Within source numeric criterion"),
                             "outside":_t(lang,"원문 기준 밖","Outside source criterion"),
                             "held":_t(lang,"추가 확인","Review needed")}
            for item in group["items"]:
                diagnostic = item.get("diagnostics", [])
                identity = item.get("sample_id") or item.get("name") or _t(lang,"식별자 미확인","Identifier pending")
                if item.get("timepoint") is not None:
                    identity = str(identity)+" / "+str(item["timepoint"])+" "+str(item.get("time_unit") or "")
                qualifiers = {"below_lod":"<LOD", "below_loq":"<LOQ", "above_range":_t(lang,"검량 범위 초과","Above calibration range"),
                              "missing":_t(lang,"미입력","Missing input"), "invalid":_t(lang,"확인 필요","Review needed")}
                result = item.get("result_text") or (item.get("result") if item.get("result") is not None else qualifiers.get(item.get("qualifier"),_t(lang,"확인 필요","Review needed")))
                row = {_t(lang,"원문 시료 / 시점","Source sample / time"):identity,
                       _t(lang,"배치","Batch"):item.get("batch") or _t(lang,"미확인","Unconfirmed"),
                       _t(lang,"결과","Result"):result,
                       _t(lang,"단위","Unit"):item.get("unit"),
                       _t(lang,"기준","Criterion"):criterion_text(item.get("criterion") or {},lang),
                       _t(lang,"수치 검토","Numeric review"):status_labels.get(item.get("status"),status_labels["held"]),
                       _t(lang,"확인 사유","Reason for review"):review_reason(item,lang),
                       _t(lang,"추가 지표","Additional metrics"):"; ".join(str(d.get("metric", ""))+": "+str(d.get("value", "—"))+" / "+status_labels.get(d.get("status"),status_labels["held"]) for d in diagnostic),
                       _t(lang,"근거 셀","Source cells"): ", ".join(dict.fromkeys(str(s.get("sheet", ""))+"!"+str(s.get("coordinate", "")) for s in item.get("sources",[]) if s.get("coordinate")))}
                rows.append(row)
            frame=pd.DataFrame(rows)
            for column in frame.columns:
                if frame[column].dtype == object:
                    frame[column] = frame[column].map(lambda value:"" if value is None else str(value))
            st.dataframe(frame,hide_index=True,width="stretch")
            st.caption(_t(lang,"용출의 RSD 확인은 용기 간 변동성 평가입니다. 제품 Q 규격이나 의약품동등성 판정으로 바꾸지 않습니다. 노출기준 환산 한도는 승인 COA 규격과 별도로 표시합니다.",
                              "Dissolution RSD checks assess vessel variability. They do not establish a product Q specification or equivalence. Converted exposure limits remain separate from approved COA specifications."))
            st.json({"items":group["items"],"product_context":packet.get("contexts",[]),"release_status":"unconfirmed"},expanded=False)
    st.download_button(_t(lang,"COA 요약·근거 데이터", "COA summary and evidence data"),json.dumps(packet,ensure_ascii=False,indent=2),
        file_name="VCC_COA_source_review.json",mime="application/json",key=prefix + "_download",on_click="ignore")


__all__ = ["render_coa_review"]
