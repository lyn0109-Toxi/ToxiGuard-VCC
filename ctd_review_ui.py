"""Session-only CTD import, reading, comparison and evidence-gap workspace."""
from __future__ import annotations

from hashlib import sha256
from html import escape
import json

import pandas as pd
import streamlit as st

from ctd_metrics import extract_ctd_metrics
from ctd_review import build_ctd_review
from ctd_digest import build_section_digest
from ctd_overview import build_document_overview, overview_memo
from ctd_visuals import STYLE, checklist_map, identity_cards, metric_range, observation_timeline, results_overview, risk_overview, section_lane, section_summary, similarity_factor_overview
from document_insights import EXTRACTION_BUILD, MAX_FILE_BYTES, extract_document
from document_insights_ui import pdf_needs_refresh, refresh_pdf_record, render_pdf_reading_status
from document_intelligence import build_document_intelligence
from document_intelligence_ui import render as render_document_intelligence
from document_comparison_ui import render as render_document_comparison
from ctd_test_catalog_ui import render as render_test_catalog
from document_data_inventory import build_document_inventory
from document_data_inventory_ui import render as render_document_data
from ctd_visual_dashboard import category_cards, review_passport, empty_review_header
from ctd_outcomes import SCHEMA_VERSION as OUTCOMES_BUILD, build_ctd_outcomes, outcomes_memo
from ctd_outcomes_ui import render as render_outcomes
from ctd_qos import BUILD as QOS_BUILD, build_qos
from ctd_qos_ui import render as render_qos, review_memo
from cta_plan import BUILD as CTA_PLAN_BUILD, build_cta
from cta_plan_ui import render as render_cta
from clinical_document import BUILD as CLINICAL_BUILD, build_clinical_documents, clinical_memo
from clinical_document_ui import profile_strip, render as render_clinical_documents
from document_summary_ui import render_category_details
from document_summary_model import BUILD as SUMMARY_BUILD
from document_risk import BUILD as RISK_BUILD, screen_documents
from document_risk_ui import alert_memo, render_alerts


STATE_KEY = "ctd_reading_documents"
MAX_DOCUMENTS = 10
MAX_TOTAL_BYTES = 100 * 1024 * 1024
ANALYSIS_BUILD = "2026-12-14.2-detailed-document-summary"
SCOPES = {
    "quality": ("품질 전체 · 원료 + 완제", "Quality · substance + product"),
    "substance": ("원료의약품 · 3.2.S", "Drug substance · 3.2.S"),
    "product": ("완제의약품 · 3.2.P", "Drug product · 3.2.P"),
    "full": ("전체 CTD · 모듈 1–5", "Full CTD · modules 1–5"),
}
REASONS = {
    "criterion_not_linked_to_observation": ("시점별 기재값입니다. 해당 결과와 기준의 적용 관계는 검토 전이며, 다른 표의 기준을 자동 연결하지 않았습니다.", "Reported time-point observation. Criterion applicability is unreviewed; limits from other tables were not joined automatically."),
    "ambiguous_units": ("단위 표기가 여러 가지입니다.", "Several units are declared."),
    "unit_not_declared": ("단위가 명시되지 않았습니다.", "No explicit unit is declared."),
    "unit_mismatch": ("기준과 결과의 단위가 다릅니다.", "Criterion and result units differ."),
    "ambiguous_reporting_basis": ("환산 기준이 여러 가지입니다.", "Several reporting bases are declared."),
    "basis_not_declared": ("건조물·현물·표시량 등의 환산 기준을 확인하세요.", "Check the dry, as-is or label-claim basis."),
    "reporting_basis_mismatch": ("기준과 결과의 환산 기준이 다릅니다.", "Criterion and result reporting bases differ."),
    "criterion_not_a_simple_numeric_limit": ("이 기준은 단순 수치 범위로 비교하기 어렵습니다.", "This criterion is not a simple numeric limit."),
    "missing_censored_or_qualitative_result": ("미기재·ND·한계값·정성 결과는 원문으로 확인하세요.", "Inspect missing, ND, censored or qualitative results in the source."),
    "same_row_numeric_comparison_only": ("같은 표 행의 단위와 환산 기준을 확인해 수치만 대조했습니다.", "Only the same-row numeric values with matching units and basis were compared."),
    "ambiguous_row_source_location": ("결과 행의 정확한 원문 위치를 확인하세요.", "Confirm the exact source location of the result row."),
    "ambiguous_batch_identity": ("결과 열과 배치 번호의 연결을 확인하세요.", "Confirm the link between result column and batch identity."),
    "truncated_source_row": ("행이 중간에서 잘렸습니다. 전체 원문으로 확인하세요.", "The source row was cut off. Inspect the complete source."),
    "ocr_source_unverified": ("자동 인식한 값입니다. 숫자·단위·표 연결을 원문에서 확인하기 전에는 수치 판정을 보류합니다.", "OCR values await source verification of numbers, units and table alignment before numeric comparison."),
}
FOLLOW_UPS = {
    "3.2.S.4.1": "규격 원본의 승인 판본·시험항목·한계값·단위·건조물/현물 환산 기준을 대조하세요. 전사 오류와 기준 적용 오류를 구분하는 출발점입니다.",
    "3.2.P.5.1": "규격 원본의 승인 판본·시험항목·한계값·단위·표시량 환산 기준을 대조하세요. 다른 함량·제품의 기준을 가져왔는지도 확인하세요.",
    "3.2.S.4.2": "방법번호·개정판·검액 조제·희석배수·계산식을 연결하세요. 기준과 결과가 다른 방법판본에서 나온 것인지 확인하세요.",
    "3.2.P.5.2": "방법번호·개정판·검액 조제·희석배수·계산식을 연결하세요. 기준과 결과가 다른 방법판본에서 나온 것인지 확인하세요.",
    "3.2.S.4.3": "밸리데이션의 방법판본·검체·농도범위와 정확성·정밀성 원자료를 요청하세요. 적용 시험법의 신뢰성을 판단할 근거가 필요합니다.",
    "3.2.P.5.3": "밸리데이션의 방법판본·제형·농도범위와 정확성·정밀성 원자료를 요청하세요. 다른 제품이나 시험조건의 결과를 적용했는지 확인하세요.",
    "3.2.S.4.4": "배치번호·제조규모·시험일·시험법 판본과 기준·결과 원본을 연결하세요. 규격과 배치 시험의 적용 범위가 같은지 확인하세요.",
    "3.2.P.5.4": "배치번호·제조규모·시험일·시험법 판본과 기준·결과 원본을 연결하세요. 다른 배치의 값이나 단위가 전사되었는지 확인하세요.",
    "3.2.S.4.5": "약전 판본·개발자료·배치/안정성 결과와 규격 설정 근거를 연결하세요. 한계값이 바뀐 이유와 적용 시점을 확인하세요.",
    "3.2.P.5.6": "약전 판본·개발자료·배치/안정성 결과와 규격 설정 근거를 연결하세요. 한계값이 바뀐 이유와 적용 시점을 확인하세요.",
}


def _follow_up(code: str) -> str:
    if code in FOLLOW_UPS:
        return FOLLOW_UPS[code]
    if code.startswith(("3.2.S.7", "3.2.P.8")):
        return "보관조건·배치·측정 시점·시험법 판본과 결과 표를 연결하세요. 미확보 시점이나 추세를 확인한 뒤 사용기간·재시험기간 근거를 검토하세요."
    return ""


def _clear() -> None:
    st.session_state.pop(STATE_KEY, None)
    st.session_state.pop("_ctd_analysis_cache", None)
    st.session_state.pop("_vcc_comparison_choices", None)
    st.session_state.pop("_vcc_intelligence_choices", None)
    for key in list(st.session_state):
        if key.startswith(("ctd_overview_", "ctd_test_catalog_", "ctd_document_data_", "ctd_outcomes_", "ctd_clinical_", "ctd_signal_", "ctd_qos_", "cta_plan_")):
            st.session_state.pop(key, None)
    st.session_state["ctd_upload_epoch"] = st.session_state.get("ctd_upload_epoch", 0) + 1


def _analysis(records, scope):
    """Reuse source analysis within this session, never in a shared cache."""
    from pdf_semantic_data import SEMANTIC_BUILD
    signature = sha256(json.dumps([ANALYSIS_BUILD, SEMANTIC_BUILD, OUTCOMES_BUILD, QOS_BUILD, CLINICAL_BUILD, CTA_PLAN_BUILD, SUMMARY_BUILD, RISK_BUILD, scope, [(record["file_id"],record["name"],record["result"]) for record in records]],
                                  ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    cached = st.session_state.get("_ctd_analysis_cache", {})
    if cached.get("signature") != signature:
        report = build_ctd_review(records, scope)
        supporting_ids = {d["id"] for d in report["documents"] if d.get("profile", {}).get("family") in {"amendment", "template"}}
        analytical_report = {**report, "sections": [s for s in report["sections"] if s["document_id"] not in supporting_ids],
                             "documents": [d for d in report["documents"] if d["id"] not in supporting_ids]}
        analytical_records = [r for r in records if r["file_id"] not in supporting_ids]
        metrics = extract_ctd_metrics(analytical_report.get("sections", []))
        intelligence = build_document_intelligence(analytical_report, metrics)
        document_data = build_document_inventory(records, composition=intelligence['quality'].get('composition', []))
        analytical_data = build_document_inventory(analytical_records, composition=intelligence['quality'].get('composition', [])) if supporting_ids else document_data
        from pdf_semantic_data import merge_pdf_quality
        intelligence['quality'] = merge_pdf_quality(intelligence['quality'], analytical_data)
        outcomes = build_ctd_outcomes(analytical_report, metrics=metrics, intelligence=intelligence,
                                      document_data=analytical_data)
        clinical_documents = build_clinical_documents(report, intelligence)
        cached = {"signature": signature, "report": report, "metrics": metrics,
                  "risk_screen": screen_documents(records, report, metrics, intelligence),
                  "intelligence": intelligence, "document_data": document_data, "outcomes": outcomes,
                  "quality_summary": build_qos(analytical_report, outcomes),
                  "protocol_summary": build_cta(report, clinical_documents),
                  "clinical_documents": clinical_documents, "supporting_document_ids": sorted(supporting_ids),
                  "digests": {}, "exports": {}, "overviews": {}}
        st.session_state["_ctd_analysis_cache"] = cached
    return cached


def _source(item: dict) -> None:
    name = item.get("document_name", "")
    location = item.get("location", "")
    st.html(f'<div class="ctd-trace">{escape(str(name))} · {escape(str(location))}</div>')
    st.code(item.get("excerpt", item.get("text", "")), language=None, wrap_lines=True)
    if item.get("source_ref"):
        st.code(json.dumps(item["source_ref"], ensure_ascii=False), language=None, wrap_lines=True)


def _risk_brief(risk: dict, lang: str) -> str:
    key = str(risk.get("id", ""))
    messages = (
        ("reported_gap_", "미제출 또는 후속 제출을 언급한 내용이 확인되었습니다. 해당 자료의 적용 범위와 제출 계획을 확인하세요.", "The source mentions missing or forthcoming evidence. Confirm its applicability and submission plan."),
        ("identity_", "문서의 명시된 식별 정보에 서로 다른 표기가 있습니다. 제품·성분·함량과 문서 판본의 적용 범위를 대조하세요.", "Explicit identity wording differs. Compare product, ingredient, strength and document-version scope."),
        ("extraction_", "일부 내용을 읽지 못했거나 분석 범위가 제한되었습니다. 원본과 나머지 파일을 확인하세요.", "Some content was unreadable or outside analysis limits. Check the original and remaining files."),
        ("coverage_", "선택한 범위에서 이 항목의 본문이 미식별이거나 일부만 확인되었습니다. 다른 파일과 상호참조를 함께 확인하세요.", "Body evidence is unidentified or partial in this scope. Check other files and cross-references."),
    )
    return next((ko if lang == "ko" else en for prefix, ko, en in messages if key.startswith(prefix)),
                "자료의 적용 범위와 분석 결과를 추가로 확인할 항목입니다." if lang == "ko" else "Review the applicability and analysis scope for this item.")


def import_documents(files: list[dict], progress=None) -> list[dict]:
    """Validate the whole set before extraction; return records in input order."""
    if not files or len(files) > MAX_DOCUMENTS:
        raise ValueError("1–10개 파일을 선택하세요. / Select 1–10 files.")
    if any(not item["content"] or len(item["content"]) > MAX_FILE_BYTES for item in files):
        raise ValueError("빈 파일은 제외하고 파일당 20 MB 이내로 나눠 주세요. / Nonempty files, 20 MB each.")
    if sum(len(item["content"]) for item in files) > MAX_TOTAL_BYTES:
        raise ValueError("전체 100 MB 이내로 나눠 주세요. / The set must be at most 100 MB.")
    records, seen = [], set()
    for index, item in enumerate(files):
        digest = sha256(item["content"]).hexdigest()
        if digest in seen:
            continue
        seen.add(digest)
        if progress:
            progress(index + 1, len(files), item["name"])
        records.append({"file_id": digest, "name": item["name"], "content": item["content"],
                        "result": extract_document(item["name"], item["content"], pdf_layout=True),
                        "extraction_build": EXTRACTION_BUILD})
    return records


def summary_memo(report: dict, metrics: list[dict], lang: str = "ko", *, intelligence: dict | None = None) -> str:
    """Readable structured summaries in source order, with source locators."""
    bi = lambda ko, en: ko if lang == "ko" else en
    lines = ["# VCC · CTD", bi("핵심 정보 요약 · 검토 전", "Structured information summary · unconfirmed"), ""]
    intelligence = intelligence or build_document_intelligence(report, metrics)
    for field, candidates in intelligence["quality"].get("identity", {}).items():
        if isinstance(candidates, list):
            for candidate in candidates:
                if isinstance(candidate, dict):
                    lines.append(f"- {field}: {candidate.get('value', '')} [{candidate.get('document_name', '')} · {candidate.get('location', '')}]")
    lines += ["", "## " + bi("원료·완제품 관리", "Substance and product controls")]
    for row in intelligence["quality"].get("controls", []):
        lines.append(f"- {row.get('entity', '')} · {row.get('test', '')}: {row.get('criterion') or '—'} / {row.get('result') or '—'} · {row.get('method', '')} [{row.get('document_name', '')} · {row.get('location', '')}]")
    lines += ["", "## " + bi("전임상 독성", "Nonclinical toxicology")]
    for study in intelligence["nonclinical"].get("studies", []):
        lines += [f"- {study.get('study_id', '')} · {study.get('study_type', '')} · {study.get('status', '')}",
                  f"  {study.get('species', '')} / {study.get('route', '')} / {study.get('duration', '')} / NOAEL {study.get('noael', '')}",
                  f"  {study.get('outcome', '')} [{study.get('document_name', '')} · {study.get('location', '')}]"]
    lines += ["", "## " + bi("이슈 해결·보완 근거", "Issue resolution and supporting evidence")]
    for issue in intelligence["resolution"].get("issues", []):
        lines += [f"- {issue.get('issue', '')} · {issue.get('status', '')}",
                  f"  {issue.get('cause', '')} → {issue.get('action', '')}",
                  f"  {issue.get('evidence', '')} / {issue.get('outcome', '')} · unverified [{issue.get('document_name', '')} · {issue.get('location', '')}]"]
    for section in report.get("sections", []):
        digest = build_section_digest(section, metrics, lang)
        lines += ["", f"## {section.get('code', '')} {digest['title']}",
                  f"{section.get('document_name', '')} · {section.get('location', '')} · {section.get('kind', '')}"]
        lines += [digest["overview"], *[f"- {point}" for point in digest.get("points", [])],
                  *[f"- {fact['label']}: {fact['value']}" for fact in digest.get("facts", [])]]
    lines += ["", "## " + bi("기준·결과 원문", "Source criteria and results")]
    for metric in metrics:
        lines.append(f"- {metric.get('test', '')} · {metric.get('batch', '')}: {metric.get('criterion', '')} / {metric.get('result', '')} [{metric.get('document_name', '')} · {metric.get('location', '')}]")
    lines += ["", "## " + bi("다음 확인", "Next checks")]
    for risk in report.get("risks", []):
        lines += [f"- {risk.get('title', '')}: {_risk_brief(risk, lang)}", f"  {risk.get('action', '')}"]
        code = risk.get("id", "").removeprefix("coverage_")
        if _follow_up(code):
            lines.append("  " + _follow_up(code))
    lines += ["", bi("미식별은 가져온 범위에서 근거를 찾지 못했다는 뜻이며 규제 누락 확정이 아닙니다.",
                       "Not identified means evidence was not located in the imported scope; it is not a regulatory missing-item conclusion."),
              "ICH M4Q(R1): https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf"]
    return "\n".join(lines)


def _import_panel(lang: str, *, expanded: bool) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    label = bi("CTD·CTA·IB 가져오기 · 파일 선택", "Import CTD / CTA / IB · choose files") if expanded else bi("문서 다시 가져오기 · 파일 선택", "Replace documents · choose files")
    with st.expander(label, expanded=expanded):
        uploads = st.file_uploader(bi("CTD·CTA·IB 문서 · 선택한 파일 순서대로 정리", "CTD / CTA / IB · arranged in selected file order"),
                                  type=["pdf", "docx", "xlsx", "txt"], accept_multiple_files=True,
                                  max_upload_size=20, key=f"ctd_upload_{st.session_state.get('ctd_upload_epoch', 0)}")
        st.caption(bi("최대 10개 · 파일당 20 MB · 합계 100 MB. 문서 안의 순서는 유지됩니다. PDF는 파일당 최대 120쪽이며, 큰 CTD는 섹션별로 나눠 주세요.",
                      "Up to 10 files · 20 MB each · 100 MB total. Source order is retained. PDFs are read up to 120 pages each; split large dossiers by section."))
        st.caption(bi("PDF의 본문·표와 스캔된 쪽을 자동으로 읽습니다. 자동 인식한 숫자와 표의 연결은 원문 확인 전입니다.",
                      "PDF text, tables and scanned pages are read automatically. OCR numbers and table alignment await source verification."))
        st.caption(bi("안정성: 문서 요약 → 안정성 결과에서 장기·가속·가혹 근거, 실측기간과 조건부 외삽·부족한 자료를 확인하세요.",
                      "Stability: Document summary → Stability results shows long-term, accelerated and stress evidence, measured coverage, conditional extrapolation and gaps."))
        st.caption(bi("본문으로 문서 유형을 구분합니다. IB 본문과 변경대비표는 따로 정리합니다. 구형 .doc·보호된 .symdocx는 PDF 또는 일반 DOCX로 저장해 가져오세요.",
                      "Document types are identified from content. IB bodies and change tables stay separate. Save legacy .doc or protected .symdocx as PDF or standard DOCX before importing."))
        run = st.button(bi("문서 요약·위험 점검하기", "Summarise and screen for risks"), type="primary",
                        key="ctd_import", icon=":material/auto_stories:", disabled=not uploads)
        registered = st.session_state.get("customer_document_intake", {}).get("files", {})
        # Receipt records are reused only after an explicit selection and action.
        selected = []
        if registered:
            selected = st.multiselect(bi("접수한 문서에서 선택", "Choose registered documents"), list(registered),
                                      format_func=lambda value: registered[value]["name"], key="ctd_registered")
            reuse = st.button(bi("선택한 접수 문서 요약하기", "Summarise selected registered files"),
                              key="ctd_import_registered", disabled=not selected)
        else:
            reuse = False
        if run or reuse:
            files = ([{"name": upload.name, "content": upload.getvalue()} for upload in uploads]
                     if run else [{"name": registered[key]["name"], "content": registered[key]["content"]} for key in selected])
            reader = st.empty()
            try:
                from nora_character import nora_status_html
                reader.html(nora_status_html(lang,state='reading',animate=st.session_state.get('vcc_motion_preference',True)))
                try:
                    with st.status(bi("문서 구조와 근거를 읽고 있습니다…", "Reading structure and evidence…"), expanded=True) as status:
                        records = import_documents(files, lambda i, n, name: st.text(f"{i}/{n} · {name}"))
                        st.session_state[STATE_KEY] = records
                        st.session_state.pop("_ctd_analysis_cache", None)
                        status.update(label=bi("가져오기 완료", "Import complete"), state="complete", expanded=False)
                finally:
                    reader.empty()
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        st.caption(bi("파일과 분석 내용은 현재 세션에만 보관됩니다. 문서에서 식별한 정보를 요약·시각화하며, 외부 AI 서비스로 전송하지 않습니다.",
                      "Files and analysis remain in this session. Identified source information is summarised and visualised without sending documents to external AI services."))


def _outline(report: dict, records: list[dict], metrics: list[dict], lang: str, *, digests=None) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    sections = report.get("sections", [])
    if not sections:
        st.info(bi("자동 인식 후에도 읽을 수 있는 본문이 없습니다. 원본과 읽지 못한 쪽을 확인하세요.", "No readable body was recovered after recognition. Check the source and unread pages."))
        return
    ids = [record["file_id"] for record in records]
    names = {record["file_id"]: record["name"] for record in records}
    fingerprint = sha256("|".join(ids).encode()).hexdigest()[:12]
    file_id = st.selectbox(bi("불러올 문서", "Open document"), ids, format_func=names.get, key=f"ctd_document_{fingerprint}")
    document_sections = [section for section in sections if section["document_id"] == file_id]
    if not document_sections:
        st.warning(bi("이 파일에서 읽을 수 있는 텍스트를 찾지 못했습니다.", "No readable text was found in this file."))
        return
    digests = digests or {section["id"]: build_section_digest(section, metrics, lang) for section in document_sections}
    rows = [{bi("순서", "Order"): i, "CTD": section.get("code") or "—", bi("내용", "Content"): digests[section["id"]]["title"],
             bi("핵심 요약", "Summary"): digests[section["id"]]["overview"]}
            for i, section in enumerate(document_sections, 1)]
    with st.expander(bi(f"문서 순서대로 전체 요약 보기 · {len(rows)}개 구간", f"All summaries in source order · {len(rows)} sections")):
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    by_id = {section["id"]: section for section in document_sections}
    labels = {section["id"]: f"{i:02d}  {digests[section['id']]['title']}"
              for i, section in enumerate(document_sections, 1)}
    section_id = st.selectbox(bi("섹션을 선택해 내용 불러오기", "Choose a section to read"), list(by_id),
                              format_func=labels.get, key=f"ctd_section_{file_id}",
                              index=next((i for i, section in enumerate(document_sections) if section.get("code") and section.get("kind") == "content"), 0))
    section = by_id[section_id]
    st.html(section_lane(document_sections, section_id, lang))
    st.html(section_summary(digests[section_id], lang))
    section_metrics = [metric for metric in metrics if metric.get("section_id") == section_id]
    if section_metrics:
        st.html(results_overview(section_metrics, lang))
        graph = next((metric_range(metric, lang) for metric in section_metrics if metric.get("comparison") in {"within", "outside"}), "")
        if graph:
            st.html(graph)
    st.caption(bi("식별한 주제·조건·표 데이터를 구조화한 요약입니다. 식별하지 못한 정보는 추정하지 않습니다.",
                  "The summary structures identified topics, conditions and table data. Unidentified information is not inferred."))
    with st.expander(bi("이 섹션의 근거 원문·출처 상세", "Section source and evidence details"), expanded=False):
        if section.get("source_units"):
            for item in section["source_units"]:
                _source({**item, "document_name": names[file_id]})
        else:
            _source(section)
    record = next(record for record in records if record["file_id"] == file_id)
    st.download_button(bi("선택 문서 원본 받기", "Download original document"), record["content"],
                       file_name=record["name"], key="ctd_original", icon=":material/download:", on_click="ignore")


def _data(metrics: list[dict], lang: str) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    if not metrics:
        st.info(bi("기준·결과 열이 함께 있는 표를 아직 인식하지 못했습니다. 문서 순서 탭에서 원문 표를 확인하세요. 표가 인식되지 않아도 데이터가 없는 것은 아닙니다.",
                   "No table with explicit criterion and result columns was recognised. Inspect source tables in Document order; unrecognised does not mean absent."))
        return
    st.html(results_overview(metrics, lang))
    labels = {"within": bi("기준 범위 안", "Within range"), "outside": bi("기준 범위 밖 · 우선 확인", "Outside range · review first"),
              "unassessed": bi("수치 대조 보류", "Numeric comparison pending")}
    rows = [{"CTD": m.get("section_code", ""), bi("시험항목", "Test"): m.get("test", ""),
             bi("배치", "Batch"): m.get("batch", ""), bi("기준", "Criterion"): m.get("criterion", ""),
             bi("결과", "Result"): m.get("result", ""), bi("시점", "Time point"): m.get("timepoint", ""), bi("수치 대조", "Comparison"): labels[m["comparison"]],
             bi("출처", "Source"): f"{m.get('document_name', '')} · {m.get('location', '')}"} for m in metrics]
    with st.expander(bi("기준·결과 전체표", "All criteria and results"), expanded=False):
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    metric = metrics[st.selectbox(bi("근거와 그래프로 볼 항목", "Choose a result to inspect"), list(range(len(metrics))),
                                  format_func=lambda i: f"{i+1}. {metrics[i].get('test', '')} · {metrics[i].get('batch', '')} · {metrics[i].get('timepoint', '')}", key="ctd_metric")]
    timeline = observation_timeline(metrics, metric, lang)
    if timeline:
        st.html(timeline)
    if metric.get("comparison") == "outside":
        st.warning(bi("원문 기준과 단순 수치 대조에서 범위를 벗어났습니다. 시험법·배치·단위·환산·전사 오류부터 확인하세요.",
                      "The numeric value falls outside the source criterion. Check method, batch, units, conversion and transcription."))
    graph = metric_range(metric, lang)
    if graph:
        st.html(graph)
    else:
        facts = []
        for key, ko, en in (("criterion", "기준", "Criterion"), ("result", "결과", "Result"), ("batch", "배치", "Batch")):
            value = str(metric.get(key, ""))
            if not value:
                value = bi("미기재", "Not stated")
            elif len(value) > 100:
                value = bi("설명형 정보 · 상세 확인", "Narrative information · inspect details")
            facts.append({"label": bi(ko, en), "value": value})
        st.html(section_summary({"title": metric.get("test", ""), "status_label": labels["unassessed"],
                                 "overview": bi("조건을 먼저 확인할 결과입니다. 값의 의미를 유지해 요약했습니다.", "Review the conditions before comparison; reported values keep their meaning."),
                                 "facts": facts, "points": [], "topics": []}, lang))
        st.info(bi("단위·환산 기준 또는 결과 형태가 충분하지 않아 범위 그래프를 만들지 않았습니다.",
                   "Units, calculation basis or result form are insufficient for a range chart."))
    if metric.get("reason"):
        st.caption(REASONS.get(metric["reason"], ("원문과 조건을 확인하세요.", "Check the source and conditions."))[lang != "ko"])
    with st.expander(bi("이 결과의 근거 원문·출처 상세", "Result source and evidence details"), expanded=False):
        _source(metric)
    st.caption(bi("원문 표의 참고 결과입니다. 출하 적합 판정이나 OOS 확정은 아닙니다. 최대 1,000개 결과를 표시하며, 비정형·이미지 표는 원문 확인이 필요합니다.",
                  "Source-table reference values; release suitability and OOS require review. At most 1,000 results are shown. Inspect unstructured and image tables in the original."))


def _gaps(report: dict, metrics: list[dict], lang: str) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    rows = report.get("checklist", [])
    ctd_applicable = report.get("ctd_checklist_applicable", True)
    if ctd_applicable:
        st.caption(bi("ICH M4 / M4Q(R1) 구조와 가져온 본문을 대조합니다. 미식별은 현재 파일에서 근거를 찾지 못했다는 뜻입니다. 신청 유형·지역별 적용성, 별도 파일과 상호참조를 확인해야 합니다.",
                      "The imported body is mapped to ICH M4 / M4Q(R1). Not identified means no evidence located in these inputs. Confirm applicability, regional requirements, other files and cross-references."))
        st.html(checklist_map([row for row in rows if len(row["code"].split(".")) <= 4], lang))
    else:
        st.info(bi("이 자료는 IB·기시법·품질자료 등 원문 구조로 검토합니다. CTD 전체 모듈의 미식별을 이 파일의 누락으로 표시하지 않습니다.",
                   "These documents use their source structure. Unidentified CTD modules are not treated as missing from this IB or quality document."))
    details = [row for row in rows if len(row["code"].split(".")) > 4] if ctd_applicable else []
    if details:
        with st.expander(bi("규격·시험법·배치·안정성 세부 항목 확인", "Inspect detailed specifications, methods, batches and stability")):
            st.html(checklist_map(details, lang))
    outside = [m for m in metrics if m.get("comparison") == "outside"]
    if outside:
        st.warning(bi(f"기준 범위 밖 수치 {len(outside)}건: 기준·결과 탭에서 원문과 계산 기준을 먼저 확인하세요.",
                      f"{len(outside)} numeric results outside source ranges. Review source and basis in Criteria and results."))
    risks = report.get("risks", [])
    if risks:
        st.html(risk_overview(risks, lang))
        risk_index = st.selectbox(bi("확인할 항목", "Choose a review item"), list(range(len(risks))),
                                  format_func=lambda i: f"{i+1:02d} · {risks[i].get('title', '')}", key="ctd_risk_select")
        risk = risks[risk_index]
        points = [risk.get("action", "")]
        focus = _follow_up(risk.get("id", "").removeprefix("coverage_"))
        if focus and lang == "ko":
            points.append(focus)
        st.html(section_summary({"title": risk.get("title", ""), "status_label": bi("다음 확인", "Next check"),
                                 "overview": _risk_brief(risk, lang), "points": points, "facts": [], "topics": []}, lang))
        with st.expander(bi("이 확인 항목의 근거 원문·출처 상세", "Review-item source and evidence details"), expanded=False):
            if risk.get("excerpt"):
                _source(risk)
            else:
                st.text(risk.get("reason", ""))
            linked = [section for section in report.get("sections", []) if section["id"] in risk.get("section_ids", [])]
            for section in linked[:5]:
                st.text(f"{section['document_name']} · {section.get('code', '')} · {section.get('location', '')}")
        with st.expander(bi(f"확인할 항목 전체 · {len(risks)}개", f"All review items · {len(risks)}"), expanded=False):
            st.dataframe(pd.DataFrame([{bi("확인 항목", "Item"): risk.get("title", ""),
                                        bi("요약", "Summary"): _risk_brief(risk, lang),
                                        bi("다음 확인", "Next check"): risk.get("action", "")} for risk in risks]),
                         hide_index=True, width="stretch")
    st.info(bi("누락·모순·범위 밖 수치는 보완 지연이나 판단 오류로 이어질 수 있는 검토 신호입니다. 발생 확률이나 허가 가능성은 계산하지 않습니다.",
               "Missing evidence, conflicts and out-of-range values flag possible review delays or decision errors. No event probability or approval likelihood is calculated."))
    with st.expander(bi("적용 지침과 구조", "Guidelines and structure")):
        st.markdown("[ICH CTD](https://ich.org/ctd/) · [M4(R4)](https://database.ich.org/sites/default/files/M4_R4__Guideline.pdf) · [M4Q(R1)](https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf)")
        st.caption(bi("M4Q(R2)는 별도 초안으로 현행 R1 구조와 혼합하지 않았습니다. M4는 개별 신청에서 필요한 시험 자체를 결정하는 지침은 아닙니다.",
                      "M4Q(R2) draft is kept separate from the R1 structure. M4 does not determine the studies needed for a particular application."))


def _overview(report, metrics, lang, overview):
    bi = lambda ko, en: ko if lang == "ko" else en
    fingerprint = sha256('|'.join(str(d.get('id',d.get('file_id',''))) for d in report.get('documents',[])).encode()).hexdigest()[:10]
    choices={item['key']:item for item in overview['categories']}
    st.markdown('### '+bi('문서 핵심정보','Key document information'))
    key=st.selectbox(bi("자세히 볼 항목", "Category to inspect"),list(choices),format_func=lambda value:choices[value]['title'],key="ctd_overview_category")
    item=choices[key]
    st.html('<p class="vcc-summary-prose">'+escape(str(item['summary']))+'</p>')
    render_category_details(item,report,lang,prefix='ctd_summary_'+key)
    with st.expander(bi('7개 영역 요약 함께 보기','Compare all seven summary areas'),expanded=False):
        st.html(category_cards(overview,lang))
    factors = next((item['records'] for item in overview['categories'] if item['key']=='equivalence'), [])
    factor_chart = similarity_factor_overview(factors,lang)
    if factor_chart and key=='equivalence':
        st.html(factor_chart)
    with st.expander(bi("항목별 세부 요약·근거 위치", "Category details and source locations"), expanded=False):
        if item['records']:
            st.dataframe(pd.DataFrame([{bi('내용','Content'):row['text'],bi('문서','Document'):row.get('document_name',''),bi('위치','Location'):row.get('location','')} for row in item['records']]),hide_index=True,width='stretch')
        sources=item['sources']
        if sources:
            index=st.selectbox(bi('연결된 섹션·위치','Linked section / location'),list(range(len(sources))),format_func=lambda n:f"{sources[n]['document_name']} · {sources[n].get('section_code') or '—'} · {sources[n]['location']}",key='ctd_overview_source_'+key+'_'+fingerprint)
            source=sources[index]
            section=next((s for s in report.get('sections',[]) if s['id']==source['section_id']),None)
            if section:
                st.html(section_summary(build_section_digest(section,metrics,lang),lang))
            st.caption(bi('숫자·조건의 원문 위치입니다. 기준 적용·시험 성공·자료 완전성을 확정하지 않습니다.','Source locations support inspection; they do not establish applicability, successful tests or completeness.'))
    st.download_button(bi('핵심 요약 받기','Download concise overview'),overview_memo(overview),file_name='VCC_CTD_overview.txt',mime='text/plain',key='ctd_overview_download',on_click='ignore')


def render(lang: str = "ko") -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    loaded = bool(st.session_state.get(STATE_KEY))
    if loaded:
        st.html(STYLE)
    else:
        header = st.empty()
        with st.container(horizontal=True, vertical_alignment="center"):
            demo = st.toggle(bi("LY-01 · 노라와 유연물질 추세 비교하기", "LY-01 · Compare impurity trends with Nora"),
                             value=st.query_params.get("demo") == "ly01", key="ctd_qos_demo")
            quiz = demo and st.toggle(bi("노라와 퀴즈 풀기", "Take Nora’s quiz"), key="ctd_qos_quiz")
        if demo:
            from stability_pair_ui import show_example
            header.html(STYLE + '<div aria-hidden="true" style="height:12px"></div>')
            show_example(lang, quiz)
            return
        header.html(STYLE + empty_review_header(lang,animate=st.session_state.get('vcc_motion_preference',True)))
        _import_panel(lang, expanded=True)
        from regulatory_basis import render_basis
        render_basis(lang, "ctd", "structure")
        from request_risk_ui import render as render_requests_d7
        render_requests_d7(lang)
    records = st.session_state.get(STATE_KEY, [])
    if not records:
        st.info(bi("CTD·CTA·IB에서 제품·성분, 시험항목·기준, 독성·임상·안전성 정보를 정리합니다. 본문·변경표·계획은 구분해서 보여줍니다.",
                   "Organise product, test criteria, toxicology, clinical and safety information from CTD / CTA / IB. Bodies, amendments and plans stay distinct."))
        return
    if any(pdf_needs_refresh(record) for record in records):
        from nora_character import nora_status_html
        reader = st.empty()
        reader.html(nora_status_html(lang,state='reading',animate=st.session_state.get('vcc_motion_preference',True)))
        try:
            with st.spinner(bi("PDF 본문·표와 스캔된 쪽을 다시 읽고 있습니다…", "Reading PDF text, tables and scanned pages…")):
                records = [refresh_pdf_record(record) for record in records]
                st.session_state[STATE_KEY] = records
                st.session_state.pop("_ctd_analysis_cache", None)
        finally:
            reader.empty()
    with st.sidebar.expander(bi("문서 검토 범위", "Document review scope"), expanded=False):
        scope = st.selectbox(bi("누락을 확인할 범위", "Scope for evidence-gap review"), list(SCOPES),
                             format_func=lambda value: SCOPES[value][lang != "ko"], key="ctd_scope")
    analysis = _analysis(records, scope)
    report, metrics, intelligence = analysis["report"], analysis["metrics"], analysis["intelligence"]
    if lang not in analysis["digests"]:
        analysis["digests"][lang] = {section["id"]:build_section_digest(section, metrics, lang) for section in report.get("sections", [])}
    if lang not in analysis["overviews"]:
        analysis["overviews"][lang] = build_document_overview(report, metrics, intelligence, lang, document_data=analysis["document_data"], clinical_documents=analysis['clinical_documents'])
    overview = analysis["overviews"][lang]
    clinical = analysis["clinical_documents"]
    has_clinical = any(d.get("profile", {}).get("family") in {"ib", "protocol", "amendment", "template"} for d in clinical["documents"])
    if has_clinical:
        profile_strip(report, lang)
    st.html(review_passport(overview,report,intelligence['quality'],lang,animate=st.session_state.get('vcc_motion_preference',True),compact=True))
    has_plan = bool(analysis["protocol_summary"]["documents"])
    has_quality = bool(analysis["quality_summary"]["documents"])
    show_plan = has_plan
    if has_plan and has_quality:
        show_plan = st.segmented_control(
            bi("분석할 자료", "Review scope"), ["ctd", "cta"], default="ctd",
            format_func=lambda v: bi("CTD 품질", "CTD quality") if v == "ctd" else bi("CTA 시험계획", "CTA protocol"),
            key="cta_plan_scope_"+analysis["signature"][:12]) == "cta"
    from regulatory_basis import REVIEWED, document_crosswalk, render_basis
    primary_sections = [s for s in report.get("sections", [])
                        if s.get("document_id") not in analysis["supporting_document_ids"]]
    render_basis(lang, "ctd_review", "clinical" if show_plan or (has_clinical and not has_quality) else "structure",
                 primary_sections)
    reviewed_pair = None
    if show_plan:
        render_cta(analysis["protocol_summary"], lang, analysis["signature"])
    elif has_quality:
        reviewed_pair = render_qos(analysis["quality_summary"], lang, analysis["signature"],
                                   protocols=analysis["protocol_summary"]["documents"], records=records)
    render_alerts(analysis["risk_screen"], lang, "ctd_signal_" + analysis["signature"][:16])
    from request_risk_ui import render as render_requests_d7
    render_requests_d7(lang, analysis["risk_screen"])
    display_report = {**report, "conflicts": intelligence["profile_conflicts"],
                      "risks": [risk for risk in report.get("risks", []) if risk.get("id") not in intelligence["excluded_identity_conflict_ids"]]}
    first_tabs=[bi("시험항목·기준", "Tests and criteria"),bi("문서 요약", "Document summary")]
    if has_clinical:first_tabs.reverse()
    tabs = st.tabs(first_tabs+[bi("전체 문서 데이터", "All document data"), bi("문서 비교", "Document comparison"), bi("문서 순서 · 섹션 요약", "Document order · summaries"), bi("누락 · 검토 신호", "Gaps · review signals")])
    tests_tab,summary_tab=(tabs[1],tabs[0]) if has_clinical else (tabs[0],tabs[1])
    stability_assessment = analysis["outcomes"].get("stability_assessment", {})
    with tests_tab:
        render_test_catalog(intelligence['quality'],lang)
        with st.expander(bi('추출한 수치 전체','All extracted numeric records'),expanded=False):
            _data(metrics,lang)
    with summary_tab:
        if not has_clinical or intelligence["quality"].get("controls") or metrics:
            stability_assessment = render_outcomes(analysis["outcomes"], lang, prefix="ctd_outcomes",
                                                  animate=st.session_state.get('vcc_motion_preference', True))
        _overview(report, metrics, lang, overview)
        if has_clinical:
            with st.expander(bi('CTA·IB 문서별 상세 읽기','Detailed reading by CTA / IB document'),expanded=False):
                render_clinical_documents(clinical,lang,animate=st.session_state.get('vcc_motion_preference',True))
    with tabs[2]:
        render_document_data(analysis["document_data"], lang, records=records)
        with st.expander(bi("제품·품질·독성·보완 전략 세부 검토", "Detailed product, quality, toxicology and follow-up review"), expanded=False):
            render_document_intelligence(report, metrics, lang, prefix="ctd_intelligence", intelligence=intelligence)
    with tabs[3]:
        render_document_comparison(report, metrics, intelligence, lang)
    with tabs[4]:
        _outline(report, records, metrics, lang, digests=analysis["digests"][lang])
    with tabs[5]:
        _gaps(display_report, metrics, lang)
    _import_panel(lang, expanded=False)
    pdf_records = [record for record in records if record["result"].get("pdf_pages")]
    for record in pdf_records:
        if len(pdf_records) > 1:
            st.caption(record["name"])
        render_pdf_reading_status(record["result"], lang)
    stats = ((len(records), bi("가져온 문서", "Imported documents")),
             (sum(section.get("kind") == "content" for section in report.get("sections", [])), bi("식별한 본문 구간", "Located body sections")),
             (len(metrics), bi("표에서 읽은 결과", "Results read from tables")))
    with st.expander(bi("제품 세부정보·가져오기 현황", "Product details and import status"), expanded=False):
        st.html(identity_cards(intelligence["quality"].get("identity", {}), lang))
        st.html('<div class="ctd-stats">' + ''.join(f'<span><b>{count}</b>{escape(label)}</span>' for count, label in stats) + '</div>')
    clinical_identity = any(f["key"] in {"product", "ingredient"} for d in clinical["documents"] for f in d["metadata"])
    if not clinical_identity and not intelligence["quality"].get("identity", {}).get("product") and not intelligence["quality"].get("identity", {}).get("ingredient"):
        st.warning(bi("이 문서의 제품·성분을 아직 식별하지 못했습니다. 표기와 문서 유형·양식 여부를 확인하세요. 섹션 식별은 제품의 실제 근거 확보와 별개입니다.",
                      "Product / ingredient information has not been identified. Check wording and document type. Located headings do not establish product-specific evidence."))
    if report.get("limited"):
        st.warning(bi("추출되지 않았거나 일부만 읽은 내용이 있습니다. 미식별 항목은 원본·OCR·나머지 분할 파일에서 확인하세요.",
                      "Some input is unreadable or only partly extracted. Check unidentified items in the originals, OCR text and remaining parts."))
    with st.expander(bi("제품 정보의 근거·상충 후보 확인", "Inspect identity evidence and conflicting candidates")):
        for field, candidates in intelligence["quality"].get("identity", {}).items():
            if isinstance(candidates, list):
                for candidate in candidates:
                    if isinstance(candidate, dict):
                        st.text(f"{field} · {candidate.get('value', '')}")
                        _source(candidate)
        for conflict in intelligence["profile_conflicts"]:
            st.warning(bi("서로 다른 원문 표기를 확인하세요.", "Review different source wordings."))
            st.text(f"{conflict.get('field', '')} · " + " / ".join(map(str, conflict.get("values", []))))
        for record in records:
            st.text(f"{record['name']} · {record['result'].get('status', 'error')} · SHA-256 {record['file_id'][:16]}…")
    if report.get("composition"):
        with st.expander(bi("제품 조성 · 원문 표", "Product composition · source table")):
            st.dataframe(pd.DataFrame([{bi("성분", "Component"): row.get("component", ""),
                                        bi("함량", "Amount"): row.get("amount", ""),
                                        bi("역할", "Function"): row.get("function", ""),
                                        bi("출처", "Source"): f"{row.get('document_name', '')} · {row.get('location', '')}"}
                                       for row in report["composition"]]), hide_index=True, width="stretch")
            st.caption(bi("원문에 명시된 역할만 사용합니다. 첨가제를 유효성분으로 추정하지 않습니다.",
                          "Only explicitly stated functions are used to identify active ingredients."))
    st.divider()
    download, clear = st.columns([3, 1])
    projection_signature = sha256(json.dumps([REVIEWED, stability_assessment, reviewed_pair], ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()
    if lang not in analysis["exports"] or analysis["exports"][lang].get("projection_signature") != projection_signature:
        snapshot = {**report, "metrics": metrics, "document_intelligence": intelligence, "document_data": analysis["document_data"], "outcomes": analysis["outcomes"], "clinical_documents": clinical,
                    "risk_screen": analysis["risk_screen"], "quality_summary": analysis["quality_summary"],
                    "protocol_summary": analysis["protocol_summary"],
                    "regulatory_crosswalk": document_crosswalk(primary_sections, lang),
                    "supporting_document_ids": analysis["supporting_document_ids"], "section_digests": list(analysis["digests"][lang].values()),
                    "stability_assessment": stability_assessment, "reviewed_stability": reviewed_pair,
                    "document_overview": overview, "summary_method": "source_linked_category_summary", "review_status": "unconfirmed"}
        analysis["exports"][lang] = {"projection_signature": projection_signature,
                                     "memo":review_memo(reviewed_pair, lang)+alert_memo(analysis["risk_screen"], lang)+"\n\n"+clinical_memo(clinical, lang)+"\n\n"+outcomes_memo(analysis["outcomes"], lang, stability_assessment=stability_assessment)+"\n\n"+overview_memo(overview)+"\n\n"+summary_memo(display_report, metrics, lang, intelligence=intelligence),
                                     "json":json.dumps(snapshot, ensure_ascii=False, indent=2)}
    download.download_button(bi("섹션 요약·확인 메모 받기", "Download summaries and review memo"),
                             analysis["exports"][lang]["memo"], file_name="VCC_CTD_summary.md",
                             mime="text/markdown", key="ctd_memo_download", icon=":material/download:", on_click="ignore")
    clear.button(bi("CTD 분석 비우기", "Clear CTD analysis"), key="ctd_clear", on_click=_clear)
    with st.expander(bi("구조화한 분석 데이터 받기", "Download structured analysis data")):
        st.download_button(bi("근거·확인목록 JSON", "Evidence and checklist JSON"),
                           analysis["exports"][lang]["json"], file_name="VCC_CTD_review.json",
                           mime="application/json", key="ctd_download", on_click="ignore")
