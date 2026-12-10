"""Session-only CTD import, reading, comparison and evidence-gap workspace."""
from __future__ import annotations

from hashlib import sha256
from html import escape
import json

import pandas as pd
import streamlit as st

from ctd_metrics import extract_ctd_metrics
from ctd_review import build_ctd_review
from ctd_visuals import STYLE, checklist_map, identity_cards, metric_range
from document_insights import MAX_FILE_BYTES, extract_document


STATE_KEY = "ctd_reading_documents"
MAX_DOCUMENTS = 10
MAX_TOTAL_BYTES = 100 * 1024 * 1024
SCOPES = {
    "quality": ("품질 전체 · 원료 + 완제", "Quality · substance + product"),
    "substance": ("원료의약품 · 3.2.S", "Drug substance · 3.2.S"),
    "product": ("완제의약품 · 3.2.P", "Drug product · 3.2.P"),
    "full": ("전체 CTD · 모듈 1–5", "Full CTD · modules 1–5"),
}
REASONS = {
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
    st.session_state["ctd_upload_epoch"] = st.session_state.get("ctd_upload_epoch", 0) + 1


def _source(item: dict) -> None:
    name = item.get("document_name", "")
    location = item.get("location", "")
    st.html(f'<div class="ctd-trace">{escape(str(name))} · {escape(str(location))}</div>')
    st.code(item.get("excerpt", item.get("text", "")), language=None, wrap_lines=True)
    if item.get("source_ref"):
        st.code(json.dumps(item["source_ref"], ensure_ascii=False), language=None, wrap_lines=True)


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
                        "result": extract_document(item["name"], item["content"], pdf_layout=True)})
    return records


def summary_memo(report: dict, metrics: list[dict], lang: str = "ko") -> str:
    """Readable export in source order; every summary retains its locator."""
    bi = lambda ko, en: ko if lang == "ko" else en
    lines = ["# VCC · CTD", bi("원문 발췌 요약 · 검토 전", "Extractive source summary · unconfirmed"), ""]
    for field, candidates in report.get("identity", {}).items():
        if isinstance(candidates, list):
            for candidate in candidates:
                if isinstance(candidate, dict):
                    lines.append(f"- {field}: {candidate.get('value', '')} [{candidate.get('document_name', '')} · {candidate.get('location', '')}]")
    for section in report.get("sections", []):
        lines += ["", f"## {section.get('code', '')} {section.get('title', '')}",
                  f"{section.get('document_name', '')} · {section.get('location', '')} · {section.get('kind', '')}"]
        lines += [f"- {text}" for text in section.get("summary", [])]
    lines += ["", "## " + bi("기준·결과 원문", "Source criteria and results")]
    for metric in metrics:
        lines.append(f"- {metric.get('test', '')} · {metric.get('batch', '')}: {metric.get('criterion', '')} / {metric.get('result', '')} [{metric.get('document_name', '')} · {metric.get('location', '')}]")
    lines += ["", "## " + bi("다음 확인", "Next checks")]
    for risk in report.get("risks", []):
        lines += [f"- {risk.get('title', '')}: {risk.get('reason', '')}", f"  {risk.get('action', '')}"]
        code = risk.get("id", "").removeprefix("coverage_")
        if _follow_up(code):
            lines.append("  " + _follow_up(code))
    lines += ["", bi("미식별은 가져온 범위에서 근거를 찾지 못했다는 뜻이며 규제 누락 확정이 아닙니다.",
                       "Not identified means evidence was not located in the imported scope; it is not a regulatory missing-item conclusion."),
              "ICH M4Q(R1): https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf"]
    return "\n".join(lines)


def _import_panel(lang: str, *, expanded: bool) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    label = bi("CTD 가져오기 · 파일 선택", "Import CTD · choose files") if expanded else bi("CTD 다시 가져오기 · 파일 선택", "Replace CTD · choose files")
    with st.expander(label, expanded=expanded):
        uploads = st.file_uploader(bi("CTD 문서 · 선택한 파일 순서대로 정리", "CTD documents · arranged in selected file order"),
                                  type=["pdf", "docx", "xlsx", "txt"], accept_multiple_files=True,
                                  max_upload_size=20, key=f"ctd_upload_{st.session_state.get('ctd_upload_epoch', 0)}")
        st.caption(bi("최대 10개 · 파일당 20 MB · 합계 100 MB. 문서 안의 순서는 유지됩니다. PDF는 파일당 최대 120쪽이며, 큰 CTD는 섹션별로 나눠 주세요.",
                      "Up to 10 files · 20 MB each · 100 MB total. Source order is retained. PDFs are read up to 120 pages each; split large dossiers by section."))
        st.caption(bi("스캔 PDF는 OCR 텍스트가 필요합니다. 회전 문자와 병합·비정형 표는 원문으로 확인하세요.",
                      "Scanned PDFs need OCR text. Check rotated text and merged or unstructured tables in the original."))
        run = st.button(bi("CTD 가져와 요약하기", "Import and summarise CTD"), type="primary",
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
            try:
                with st.status(bi("문서 구조와 근거를 읽고 있습니다…", "Reading structure and evidence…"), expanded=True) as status:
                    records = import_documents(files, lambda i, n, name: st.text(f"{i}/{n} · {name}"))
                    st.session_state[STATE_KEY] = records
                    status.update(label=bi("가져오기 완료", "Import complete"), state="complete", expanded=False)
                st.rerun()
            except ValueError as exc:
                st.error(str(exc))
        st.caption(bi("파일과 분석 내용은 VCC 서버의 현재 세션에만 보관됩니다. 원문 발췌를 짧게 정리하는 방식이며, 외부 AI 서비스로 전송하지 않습니다.",
                      "Files and analysis remain in this VCC server session. Summaries use selected source excerpts; no external AI service receives the documents."))


def _outline(report: dict, records: list[dict], lang: str) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    sections = report.get("sections", [])
    if not sections:
        st.info(bi("읽을 수 있는 본문이 없습니다. OCR 텍스트와 원본을 확인하세요.", "No readable body. Check the source and OCR text."))
        return
    ids = [record["file_id"] for record in records]
    names = {record["file_id"]: record["name"] for record in records}
    fingerprint = sha256("|".join(ids).encode()).hexdigest()[:12]
    file_id = st.selectbox(bi("불러올 문서", "Open document"), ids, format_func=names.get, key=f"ctd_document_{fingerprint}")
    document_sections = [section for section in sections if section["document_id"] == file_id]
    if not document_sections:
        st.warning(bi("이 파일에서 읽을 수 있는 텍스트를 찾지 못했습니다.", "No readable text was found in this file."))
        return
    rows = [{bi("순서", "Order"): i, "CTD": section.get("code") or "—", bi("제목", "Heading"): section.get("title", ""),
             bi("원문 위치", "Location"): section.get("location", ""),
             bi("주요 내용 · 원문 발췌", "Key source excerpts"): " / ".join(section.get("summary", [])[:2])}
            for i, section in enumerate(document_sections, 1)]
    with st.expander(bi(f"문서 순서대로 전체 요약 보기 · {len(rows)}개 구간", f"All summaries in source order · {len(rows)} sections")):
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    by_id = {section["id"]: section for section in document_sections}
    labels = {section["id"]: f"{i:02d}  {section.get('code') or '—'}  {section.get('title', '')[:100]}"
              for i, section in enumerate(document_sections, 1)}
    section_id = st.selectbox(bi("섹션을 선택해 내용 불러오기", "Choose a section to read"), list(by_id),
                              format_func=labels.get, key=f"ctd_section_{file_id}")
    section = by_id[section_id]
    st.html(f'<div class="ctd-trace">{escape(names[file_id])} → {escape(str(section.get("code") or "미분류"))} → {escape(str(section.get("location", "")))}</div>')
    if section.get("kind") == "toc":
        st.info(bi("목차 구간입니다. 본문이 확보된 것으로 계산하지 않습니다.", "This is a contents entry; it does not establish body evidence."))
    evidence = section.get("summary_evidence", [])
    if evidence:
        for item in evidence:
            st.html(f'<div class="ctd-evidence">{escape(item.get("text", ""))}</div>')
            st.html(f'<div class="ctd-trace">{escape(str(item.get("location", "")))}</div>')
    else:
        for text in section.get("summary", []):
            st.html(f'<div class="ctd-evidence">{escape(text)}</div>')
    st.caption(bi("주요 문장 발췌 요약입니다. 조건·예외와 표의 맥락은 아래 원문에서 확인하세요.",
                  "These are selected source sentences. Check conditions, exceptions and table context below."))
    with st.expander(bi("이 섹션 원문·근거 펼치기", "Expand section source and evidence")):
        if section.get("source_units"):
            for item in section["source_units"]:
                _source({**item, "document_name": names[file_id]})
        else:
            _source(section)
    record = next(record for record in records if record["file_id"] == file_id)
    st.download_button(bi("선택 문서 원본 받기", "Download original document"), record["content"],
                       file_name=record["name"], key="ctd_original", icon=":material/download:")


def _data(metrics: list[dict], lang: str) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    if not metrics:
        st.info(bi("기준·결과 열이 함께 있는 표를 아직 인식하지 못했습니다. 문서 순서 탭에서 원문 표를 확인하세요. 표가 인식되지 않아도 데이터가 없는 것은 아닙니다.",
                   "No table with explicit criterion and result columns was recognised. Inspect source tables in Document order; unrecognised does not mean absent."))
        return
    counters = ((len(metrics), bi("추출한 결과", "Extracted results")),
                (sum(m["comparison"] == "outside" for m in metrics), bi("범위 밖 · 우선 확인", "Outside range · review first")),
                (sum(m["comparison"] == "unassessed" for m in metrics), bi("수치 대조 보류", "Comparison pending")))
    st.html('<div class="ctd-stats">' + ''.join(f'<span><b>{count}</b>{escape(label)}</span>' for count, label in counters) + '</div>')
    labels = {"within": bi("기준 범위 안", "Within range"), "outside": bi("기준 범위 밖 · 우선 확인", "Outside range · review first"),
              "unassessed": bi("수치 대조 보류", "Numeric comparison pending")}
    rows = [{"CTD": m.get("section_code", ""), bi("시험항목", "Test"): m.get("test", ""),
             bi("배치", "Batch"): m.get("batch", ""), bi("원문 기준", "Source criterion"): m.get("criterion", ""),
             bi("원문 결과", "Source result"): m.get("result", ""), bi("수치 대조", "Comparison"): labels[m["comparison"]],
             bi("출처", "Source"): f"{m.get('document_name', '')} · {m.get('location', '')}"} for m in metrics]
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    metric = metrics[st.selectbox(bi("근거와 그래프로 볼 항목", "Choose a result to inspect"), list(range(len(metrics))),
                                  format_func=lambda i: f"{i+1}. {metrics[i].get('test', '')} · {metrics[i].get('batch', '')}", key="ctd_metric")]
    if metric.get("comparison") == "outside":
        st.warning(bi("원문 기준과 단순 수치 대조에서 범위를 벗어났습니다. 시험법·배치·단위·환산·전사 오류부터 확인하세요.",
                      "The numeric value falls outside the source criterion. Check method, batch, units, conversion and transcription."))
    graph = metric_range(metric, lang)
    if graph:
        st.html(graph)
    else:
        st.info(bi("단위·환산 기준 또는 결과 형태가 충분하지 않아 범위 그래프를 만들지 않았습니다.",
                   "Units, calculation basis or result form are insufficient for a range chart."))
    if metric.get("reason"):
        st.caption(REASONS.get(metric["reason"], ("원문과 조건을 확인하세요.", "Check the source and conditions."))[lang != "ko"])
    _source(metric)
    st.caption(bi("원문 표의 숫자를 대조한 참고 결과입니다. 출하 적합 판정이나 OOS 확정은 아닙니다. 최대 100개 결과를 표시하며, 비정형·이미지 표는 원문 확인이 필요합니다.",
                  "A numeric comparison of source-table values; release suitability and OOS require review. At most 100 results are shown. Inspect unstructured and image tables in the original."))


def _gaps(report: dict, metrics: list[dict], lang: str) -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    rows = report.get("checklist", [])
    st.caption(bi("ICH M4 / M4Q(R1) 구조와 가져온 본문을 대조합니다. 미식별은 현재 파일에서 근거를 찾지 못했다는 뜻입니다. 신청 유형·지역별 적용성, 별도 파일과 상호참조를 확인해야 합니다.",
                  "The imported body is mapped to ICH M4 / M4Q(R1). Not identified means no evidence located in these inputs. Confirm applicability, regional requirements, other files and cross-references."))
    st.html(checklist_map([row for row in rows if len(row["code"].split(".")) <= 4], lang))
    details = [row for row in rows if len(row["code"].split(".")) > 4]
    if details:
        with st.expander(bi("규격·시험법·배치·안정성 세부 항목 확인", "Inspect detailed specifications, methods, batches and stability")):
            st.html(checklist_map(details, lang))
    outside = [m for m in metrics if m.get("comparison") == "outside"]
    if outside:
        st.warning(bi(f"기준 범위 밖 수치 {len(outside)}건: 기준·결과 탭에서 원문과 계산 기준을 먼저 확인하세요.",
                      f"{len(outside)} numeric results outside source ranges. Review source and basis in Criteria and results."))
    risks = report.get("risks", [])
    if risks:
        for index, risk in enumerate(risks[:10], 1):
            with st.expander(f"{index:02d} · {risk.get('title', '')}", expanded=index <= 2):
                st.text(risk.get("reason", ""))
                st.markdown("**" + bi("다음 확인", "Next check") + "**")
                st.text(risk.get("action", ""))
                focus = _follow_up(risk.get("id", "").removeprefix("coverage_"))
                if focus and lang == "ko":
                    st.info(focus)
                if risk.get("section_ids"):
                    linked = [section for section in report.get("sections", []) if section["id"] in risk["section_ids"]]
                    for section in linked[:5]:
                        st.text(f"{section['document_name']} · {section.get('code', '')} · {section.get('location', '')}")
        if len(risks) > 10:
            with st.expander(bi(f"나머지 확인 항목 {len(risks)-10}개", f"Remaining review items · {len(risks)-10}")):
                st.dataframe(pd.DataFrame([{bi("확인 항목", "Item"): risk.get("title", ""),
                                            bi("근거", "Reason"): risk.get("reason", ""),
                                            bi("다음 확인", "Next check"): risk.get("action", "")} for risk in risks[10:]]),
                             hide_index=True, width="stretch")
    st.info(bi("누락·모순·범위 밖 수치는 보완 지연이나 판단 오류로 이어질 수 있는 검토 신호입니다. 발생 확률이나 허가 가능성은 계산하지 않습니다.",
               "Missing evidence, conflicts and out-of-range values flag possible review delays or decision errors. No event probability or approval likelihood is calculated."))
    with st.expander(bi("적용 지침과 구조", "Guidelines and structure")):
        st.markdown("[ICH CTD](https://ich.org/ctd/) · [M4(R4)](https://database.ich.org/sites/default/files/M4_R4__Guideline.pdf) · [M4Q(R1)](https://database.ich.org/sites/default/files/M4Q_R1_Guideline.pdf)")
        st.caption(bi("M4Q(R2)는 별도 초안으로 현행 R1 구조와 혼합하지 않았습니다. M4는 개별 신청에서 필요한 시험 자체를 결정하는 지침은 아닙니다.",
                      "M4Q(R2) draft is kept separate from the R1 structure. M4 does not determine the studies needed for a particular application."))


def render(lang: str = "ko") -> None:
    bi = lambda ko, en: ko if lang == "ko" else en
    st.html(STYLE + '<header class="ctd-hero"><div class="ctd-eyebrow">VCC / CTD READING DESK</div>'
            f'<h2>{bi("한 문서에서, 제품부터 근거까지.", "From product identity to evidence.")}</h2>'
            f'<p>{bi("제품과 성분을 확인하고, 문서 순서대로 읽고, 빠진 근거를 찾아보세요.", "Identify the product, read in source order and locate evidence gaps.")}</p>'
            f'<div class="ctd-flow"><span>01 · {bi("제품 파악", "Identity")}</span><span>02 · {bi("섹션 요약", "Section summaries")}</span><span>03 · {bi("수치 대조", "Compare results")}</span><span>04 · {bi("보완 신호", "Review signals")}</span></div></header>')
    _import_panel(lang, expanded=not st.session_state.get(STATE_KEY))
    records = st.session_state.get(STATE_KEY, [])
    if not records:
        st.info(bi("CTD 파일을 가져오면 제품 정보와 실제 원문 기반 요약이 여기에 표시됩니다.",
                   "Import CTD files to see product information and source-based summaries here."))
        return
    scope = st.selectbox(bi("누락을 확인할 범위", "Scope for evidence-gap review"), list(SCOPES),
                         format_func=lambda value: SCOPES[value][lang != "ko"], key="ctd_scope")
    report = build_ctd_review(records, scope)
    metrics = extract_ctd_metrics(report.get("sections", []))
    st.html(identity_cards(report.get("identity", {}), lang))
    stats = ((len(records), bi("가져온 문서", "Imported documents")),
             (sum(section.get("kind") == "content" for section in report.get("sections", [])), bi("식별한 본문 구간", "Located body sections")),
             (len(metrics), bi("표에서 읽은 결과", "Results read from tables")))
    st.html('<div class="ctd-stats">' + ''.join(f'<span><b>{count}</b>{escape(label)}</span>' for count, label in stats) + '</div>')
    if not report.get("identity", {}).get("product") and not report.get("identity", {}).get("ingredient"):
        st.warning(bi("이 문서가 어떤 제품의 CTD인지 아직 식별하지 못했습니다. 제품·성분 표기와 가이드라인·서식 여부를 확인하세요. 섹션 식별은 제품의 실제 제출 근거 확보와 별개입니다.",
                      "The CTD product has not been identified. Check product/ingredient wording and whether the source is guidance or a template. Located headings do not establish product-specific submission evidence."))
    if report.get("limited"):
        st.warning(bi("추출되지 않았거나 일부만 읽은 내용이 있습니다. 미식별 항목은 원본·OCR·나머지 분할 파일에서 확인하세요.",
                      "Some input is unreadable or only partly extracted. Check unidentified items in the originals, OCR text and remaining parts."))
    with st.expander(bi("제품 정보의 근거·상충 후보 확인", "Inspect identity evidence and conflicting candidates")):
        for field, candidates in report.get("identity", {}).items():
            if isinstance(candidates, list):
                for candidate in candidates:
                    if isinstance(candidate, dict):
                        st.text(f"{field} · {candidate.get('value', '')}")
                        _source(candidate)
        for conflict in report.get("conflicts", []):
            st.warning(bi("서로 다른 원문 표기를 확인하세요.", "Review different source wordings."))
            st.text(f"{conflict.get('field', '')} · " + " / ".join(map(str, conflict.get("values", []))))
        for record in records:
            st.text(f"{record['name']} · {record['result'].get('status', 'error')} · SHA-256 {record['file_id'][:16]}…")
            result = record["result"]
            if result.get("pdf_pages"):
                pages_read = {unit.get("source_ref", {}).get("page") for unit in result.get("units", [])} - {None}
                st.text(bi(f"전체 {result['pdf_pages']}쪽 중 텍스트가 있는 {len(pages_read)}쪽을 읽었습니다.",
                           f"Read {len(pages_read)} pages with text out of {result['pdf_pages']} pages."))
            if result.get("textless_pages"):
                st.text(bi("추출 텍스트가 없는 페이지 · 빈 쪽 또는 OCR 여부 확인: ",
                           "Pages with no extracted text · check blanks or OCR: ") + ", ".join(map(str, result["textless_pages"])))
    if report.get("composition"):
        with st.expander(bi("제품 조성 · 원문 표", "Product composition · source table")):
            st.dataframe(pd.DataFrame([{bi("성분", "Component"): row.get("component", ""),
                                        bi("함량", "Amount"): row.get("amount", ""),
                                        bi("역할", "Function"): row.get("function", ""),
                                        bi("출처", "Source"): f"{row.get('document_name', '')} · {row.get('location', '')}"}
                                       for row in report["composition"]]), hide_index=True, width="stretch")
            st.caption(bi("원문에 명시된 역할만 사용합니다. 첨가제를 유효성분으로 추정하지 않습니다.",
                          "Only explicitly stated functions are used to identify active ingredients."))
    tabs = st.tabs([bi("문서 순서 · 섹션 요약", "Document order · summaries"), bi("기준 · 결과", "Criteria · results"), bi("누락 · 검토 신호", "Gaps · review signals")])
    with tabs[0]:
        _outline(report, records, lang)
    with tabs[1]:
        _data(metrics, lang)
    with tabs[2]:
        _gaps(report, metrics, lang)
    st.divider()
    download, clear = st.columns([3, 1])
    snapshot = {**report, "metrics": metrics, "summary_method": "extractive_source_sentences", "review_status": "unconfirmed"}
    download.download_button(bi("섹션 요약·확인 메모 받기", "Download summaries and review memo"),
                             summary_memo(report, metrics, lang), file_name="VCC_CTD_summary.md",
                             mime="text/markdown", key="ctd_memo_download", icon=":material/download:")
    clear.button(bi("CTD 분석 비우기", "Clear CTD analysis"), key="ctd_clear", on_click=_clear)
    with st.expander(bi("구조화한 분석 데이터 받기", "Download structured analysis data")):
        st.download_button(bi("근거·확인목록 JSON", "Evidence and checklist JSON"),
                           json.dumps(snapshot, ensure_ascii=False, indent=2), file_name="VCC_CTD_review.json",
                           mime="application/json", key="ctd_download")
