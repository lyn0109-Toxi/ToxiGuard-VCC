"""Versioned primary-source crosswalk. No external calls or compliance scoring."""
from dataclasses import dataclass
import csv
from io import StringIO

REVIEWED = "2026-12-31"
FDA = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/"
ICH = "https://database.ich.org/sites/default/files/"
KOREA = "https://www.law.go.kr/admRulLsInfoP.do?admRulSeq="
KR_RULE = KOREA + "2100000287980"
E6 = ICH + "ICH_E6%28R3%29_Step4_FinalGuideline_2025_0106_ErrorCorrections_2025_1024.pdf"
TOPICS = {
    "structure": ("CTD 구성·품질요약", "CTD and quality summary"),
    "method": ("시험방법·밸리데이션", "Methods and validation"),
    "impurity": ("원료·완제 유연물질", "Organic impurities"),
    "element": ("원소불순물", "Elemental impurities"),
    "special": ("변이원성·니트로사민·잔류용매", "Mutagens, nitrosamines and solvents"),
    "stability": ("안정성·유효기간", "Stability and shelf life"),
    "clinical": ("CTA·IND·IB", "CTA, IND and IB"),
    "risk": ("위험 신호·근거 수준", "Risk signals and evidence"),
}
# Only body locations. A heading, a matching number or a file name proves no requirement.
SECTIONS = {
    "structure": ("2.3", "3.2.S", "3.2.P"),
    "method": ("3.2.S.4", "3.2.P.5", "3.2.P.2"),
    "impurity": ("3.2.S.3.2", "3.2.S.4", "3.2.P.5", "3.2.P.8"),
    "element": ("3.2.S.3.2", "3.2.P.2", "3.2.P.5"),
    "special": ("3.2.S.2", "3.2.S.3.2", "3.2.P.5", "3.2.P.8"),
    "stability": ("3.2.S.7", "3.2.P.8", "2.3.S.7", "2.3.P.8"),
}

@dataclass(frozen=True)
class Source:
    key: str
    topics: str
    authority: str
    title: str
    edition: str
    section: str
    url: str
    ko: str
    en: str
    status: str = "reference"


SOURCES = (
    Source("M4", "structure", "ICH", "M4(R4)", "Step 4 · 2016-06-15", "Modules 1–5",
           ICH+"M4_R4__Guideline.pdf", "지역별 1부와 공통 2~5부를 구분합니다. 목차만으로 제출 충족을 판정하지 않습니다.",
           "Separate regional Module 1 from Modules 2–5. A table of contents cannot confirm evidence."),
    Source("M4Q", "structure method impurity element stability", "ICH", "M4Q(R1)", "Step 4 · 2002-09-12",
           "2.3.S/P ↔ 3.2.S/P", ICH+"M4Q_R1_Guideline.pdf", "품질요약 수치와 3부의 배치·시험법·규격·안정성 원자료를 대조하세요.",
           "Reconcile the quality summary with batches, methods, specifications and stability in Module 3."),
    Source("KR-CTD", "structure", "MFDS", "의약품의 품목허가·신고·심사 규정", "제2026-74호", "제6조, 제7조", KR_RULE,
           "신청 유형별 작성 대상과 예외, 해당 제출자료의 범위를 먼저 확인하세요.",
           "Check Korean CTD applicability, exceptions and evidence for this filing category."),
    Source("M4Q-DRAFT", "structure", "FDA", "M4Q(R2)", "Draft · 2026-01", "Quality",
           FDA+"m4qr2-common-technical-document-registration-pharmaceuticals-human-use-quality",
           "개정안의 구성을 현행 R1 누락 판정에 사용하지 않습니다.", "Keep proposed headings out of R1 gap checks.", "draft"),
    Source("KR-METHOD", "method impurity element special", "MFDS", "의약품의 품목허가·신고·심사 규정", "제2026-74호",
           "제31조 제1항 제5호·제7호", KR_RULE, "대한민국약전·인정 공정서 등 검증 방법과 규격기준 수재법 예외를 확인하세요. 제품에 적용하는 근거를 남깁니다.",
           "Check the applicable pharmacopoeial basis, exceptions for official methods and the product rationale."),
    Source("KR-GUIDE", "method", "MFDS", "의약품 등 시험방법 밸리데이션 가이드라인 해설서", "2017-06-01", "민원인 안내서",
           "https://www.mfds.go.kr/brd/m_1060/view.do?seq=12697", "등록 당시의 해설 자료입니다. 현행 고시·약전과 개정 여부를 다시 확인하세요.",
           "Explanatory material. Recheck the effective notice and pharmacopoeial edition.", "background"),
    Source("Q2", "method impurity element special", "ICH", "Q2(R2)", "Step 4 · 2023-11-01 · corr. 2025-04-04",
           "Tables 1–2 · §3.2.3.5", "https://ich.org/wp-content/uploads/2026/10/ICH_Q2R2_Guideline_2023_1130_ErrorCorrection_2025.pdf",
           "정량·한도·확인시험의 검증 항목을 구분합니다. 정량 불순물의 QL은 보고기준과 같은 단위로 대조합니다.",
           "Distinguish quantitative, limit and identity tests. Compare impurity QL and reporting on the same basis."),
    Source("US-Q2", "method impurity element special", "FDA", "Q2(R2)", "Final · 2024-03",
           "Tables 1–2 · §3.2.3.5", "https://www.fda.gov/media/161201/download",
           "시험목적과 사전 기준을 확인하세요. 불순물 정량한계는 보고기준 이하여야 하며, 범위 예시는 고정된 제품 규격이 아닙니다.",
           "Review the protocol. Impurity QL should be at or below reporting. Justify the range for this method."),
    Source("Q14", "method", "ICH", "Q14", "Step 4 · 2023-11-01", "§2.1", "https://ich.org/guidelines/q14/",
           "개발 접근법을 확인하고 분석 목적·성능·변경 이력을 연결하세요.", "Link analytical purpose, procedure performance and change history."),
    Source("US-Q14", "method", "FDA", "Q14", "Final · 2024-03", "§2.1 · development", "https://www.fda.gov/media/161202/download",
           "최소 접근법도 가능합니다. 실험계획법 미사용만으로 결함을 확정하지 않습니다.", "Minimal development is possible. Absence of a DoE alone cannot establish a deficiency."),
    Source("Q6A", "method impurity structure", "FDA", "ICH Q6A", "Final · 2000-12", "§§3.2–3.3",
           FDA+"q6a-specifications-test-procedures-and-acceptance-criteria-new-drug-substances-and-new-drug-products",
           "신규 화학의약품의 시험항목과 허용기준을 허가 규격과 대조하세요. 생물의약품은 적용 범위를 별도로 검토합니다.",
           "Review chemical new-drug tests and criteria against the specification. Assess biologics separately."),
    Source("Q3A", "impurity", "ICH", "Q3A(R2)", "Step 4 · 2006-10-25", "Attachment 1", ICH+"Q3A_R2__Guideline.pdf",
           "신물질 원료 유기불순물에 대해 최대일일복용량과 1일 섭취량을 대조하세요.", "Use the substance-specific thresholds and daily intake for new chemical drug substances."),
    Source("Q3B", "impurity", "ICH", "Q3B(R2)", "Step 4 · 2006-06-02", "§5 · Attachment 1", ICH+"Q3B_R2__Guideline.pdf",
           "완제 분해생성물의 보고·구조확인·안전성 입증 기준을 분리하세요. 규격 설정은 안정성 추세와 안전성 근거까지 검토합니다.",
           "Separate reporting, identification and qualification. Assess stability trends and safety support for specifications."),
    Source("Q3D", "element", "ICH", "Q3D(R2)", "Step 4 · 2022", "Tables 5.1, A.2.1 · §5.6",
           ICH+"Q3D-R2_Guideline_Step4_2022_0308.pdf", "의도적 첨가·경로별 유입원·총노출·변동성을 검토합니다. 30% PDE와 시험법의 LOQ 기준을 구분하세요.",
           "Check intentional additions, route, total exposure and variability. Separate the 30% PDE control threshold from the LOQ criterion."),
    Source("Q3C", "special", "ICH", "Q3C(R9)", "Step 4 · 2024-01-24", "Residual solvents", "https://ich.org/guidelines/q3c/",
           "실제 사용 용매·잔류량·노출 경로와 해당 분류를 확인하세요. R10 공개초안은 계산에서 제외합니다.",
           "Check solvent use, class and exposure. Keep the R10 consultation draft out of calculations."),
    Source("M7", "special impurity", "ICH", "M7(R2)", "Step 4 · 2023-04-03", "Scope · Addendum", "https://ich.org/guidelines/m7/",
           "DNA 반응성 불순물은 물질별 독성 근거와 노출기간을 확인합니다. 일반 Q3A/B 값만으로 판단하지 않습니다.",
           "Assess DNA-reactive impurities by compound and exposure duration. Ordinary Q3A/B comparisons alone are insufficient."),
    Source("US-AI", "special impurity", "FDA", "CDER nitrosamine AI", "Living tables", "Tables 1–2",
           FDA+"cder-nitrosamine-impurity-acceptable-intake-limits",
           "대상 물질, 구조, 최신 허용섭취량과 단위·갱신일을 원문에서 대조하세요. 고정된 수치를 제공하지 않습니다.",
           "Verify identity, structure, current acceptable intake, units and update date in the live tables.", "live"),
    Source("Q1E", "stability", "FDA", "Q1E", "Final · 2004-06", "§§2.4.1, 2.5.1.1 · Appendix A", "https://www.fda.gov/media/71722/download",
           "가속 유의변화가 없고 냉장 자료에 변동이 있으며 통계분석을 하지 않은 경우, 보조자료를 확인한 뒤 최대 3개월 추가를 검토합니다.",
           "For refrigerated variable data without analysis and no significant accelerated change, review support for at most three additional months."),
    Source("Q1", "stability", "ICH", "Q1", "Step 4 · 2026-11-17", "§13.3.1 · Annex 2 A2-2.4",
           ICH+"ICH_Q1_Step4_FinalGuideline_2026_1711.pdf", "합성물질의 조건별 외삽 흐름을 확인하세요. 국가별 시행 시점과 제품 범위를 별도로 확인합니다.",
           "Check the conditional decision tree for synthetics. Verify regional adoption and product scope separately."),
    Source("Q1-DRAFT", "stability", "FDA", "Q1", "Draft · 2025-06", "Stability testing",
           FDA+"q1-stability-testing-drug-substances-and-drug-products", "FDA 초안은 ICH Step 4와 별개로 표시합니다. 계산 근거에서 제외합니다.",
           "Keep the FDA draft separate from ICH Step 4 and out of calculations.", "draft"),
    Source("KR-STAB", "stability", "MFDS", "의약품등의 안정성시험 기준", "제2019-132호", "제3조·제5조",
           KOREA+"2100000189416", "보관조건·배치·시험시점·사용기간 설정 근거를 확인하세요.", "Review storage, batches, schedule and shelf-life basis."),
    Source("KR-PERIOD", "stability", "MFDS", "의약품의 품목허가·신고·심사 규정", "제2026-74호", "제7조 제3호 나목 1)", KR_RULE,
           "국내 신약의 해당 경로에서 장기 12개월·가속 6개월·가혹시험을 검토합니다. 24개월은 해당 경로의 조건부 상한입니다.",
           "For the applicable new-drug pathway review 12 months long-term, 6 accelerated and stress evidence. The 24-month bound is conditional."),
    Source("E6", "clinical", "ICH", "E6(R3) · Annex 1", "Step 4 · 2025-01-06 · corr. 2025-10-24", "Appendices A, B", E6,
           "A는 임상시험자 자료집, B는 계획서와 변경계획서입니다. 문서별 버전·일자와 근거를 구분하세요.",
           "A covers the investigator’s brochure. B covers the protocol and amendments. Check dates and versions separately."),
    Source("M3", "clinical", "ICH", "M3(R2)", "Step 4 · 2009-06-11", "Scope · Tables 1, 3", ICH+"M3_R2__Guideline.pdf",
           "개발 단계와 임상 노출에 맞는 비임상 근거를 검토하고 특수 품목 예외를 확인하세요.",
           "Reconcile nonclinical evidence with study stage and exposure. Check applicable exceptions."),
    Source("US-IND", "clinical", "FDA", "21 CFR 312.23", "US regulation · eCFR", "(a)(5)–(8)",
           "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-D/part-312/subpart-B/section-312.23",
           "미국 IND의 해당 자료집, 계획서, CMC, 약리·독성 근거를 구분하세요. 계획서만으로 IND 전체를 평가할 수 없습니다.",
           "Separate applicable IB, protocols, CMC and pharmacology/toxicology. A protocol alone cannot establish IND completeness."),
    Source("US-GCP", "clinical", "FDA", "E6(R3) GCP", "Final · 2025-09", "Principles · Annex 1",
           FDA+"e6r3-good-clinical-practice-gcp", "대상자 보호와 자료 신뢰성을 검토하고 미국 제출 규정을 별도로 확인하세요.",
           "Review participant protection and data reliability alongside US filing regulations."),
    Source("KR-CTA", "clinical", "MFDS", "의약품 임상시험 계획 승인에 관한 규정", "제2025-53호", "제4조·제5조, 별표 1",
           KOREA+"2100000263204", "국내 승인·변경승인 유형별 제출범위와 자료요건을 대조하세요.",
           "Check Korean evidence requirements for the application or amendment type."),
    Source("Q9", "risk", "ICH", "Q9(R1)", "Step 4 · 2023-01-18", "§§3–4", "https://ich.org/guidelines/q9/",
           "위해의 근거·불확실성·조치 이력을 남기세요. 문서 유사도와 D-7 사례 비율은 제품 위험의 발생 확률을 입증하지 않습니다.",
           "Record evidence, uncertainty and action. Neither similarity nor D-7 counts establish a probability of product harm."),
)


def body_locations(topic, sections):
    prefixes = SECTIONS.get(topic, ())
    for section in sections:
        code = str(section.get("code") or "")
        if section.get("kind") != "content" or not any(code == p or code.startswith(p + ".") for p in prefixes):
            continue
        yield (code, section.get("document_name") or "—", section.get("location") or "—")


def source_csv(lang="ko"):
    buf = StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(("reviewed", "id", "authority", "title", "edition", "section", "status", "topics", "review", "url"))
    for s in SOURCES:
        writer.writerow((REVIEWED, s.key, s.authority, s.title, s.edition, s.section, s.status,
                         s.topics, s.ko if lang == "ko" else s.en, s.url))
    return buf.getvalue().encode("utf-8-sig")


def document_crosswalk(sections, lang="ko"):
    """Keep reference status and original section IDs separate from any finding."""
    return {
        "reviewed": REVIEWED, "applicability": "unconfirmed",
        "references": [{"id": s.key, "authority": s.authority, "title": s.title, "edition": s.edition,
                        "section": s.section, "url": s.url, "status": s.status,
                        "topics": s.topics.split(), "review": s.ko if lang == "ko" else s.en}
                       for s in SOURCES],
        "body_section_ids": {
            topic: [s["id"] for s in sections if s.get("id") and any(body_locations(topic, [s]))]
            for topic in SECTIONS
        },
    }


def reference_memo():
    lines = ["", "### Regulatory references · " + REVIEWED, "",
             "Review aids only. Verify jurisdiction, version, scope and primary product records. Drafts excluded.", ""]
    for s in SOURCES:
        if s.status == "reference" and set(s.topics.split()) & {"method", "impurity", "element", "stability"}:
            lines.append(f"- [{s.authority} · {s.title} · {s.edition}]({s.url}) · {s.section}")
    return "\n".join(lines) + "\n"


def render_basis(lang, key, default, sections=()):
    import streamlit as st
    ko = lang == "ko"
    t = lambda kr, en: kr if ko else en
    if not st.toggle(t("규제 근거 · 원문과 적용 범위", "Regulatory sources and applicability"),
                     key="basis_open_" + key):
        return
    with st.container(border=True):
        st.caption(t("공식 자료 대조일 ", "Sources reviewed on ") + REVIEWED +
                   t(" · 제출국 시행일과 품목별 적용 여부를 확인하세요. 예시값과 문서 탐지 신호만으로 적합을 판정하지 않습니다.",
                     " · Verify local implementation and product scope. Examples and screening signals alone cannot establish compliance."))
        left, right = st.columns(2)
        topic = left.selectbox(t("검토 항목", "Review topic"), list(TOPICS), index=list(TOPICS).index(default),
                               format_func=lambda item: TOPICS[item][not ko], key="basis_topic_" + key + "_" + default)
        area = right.selectbox(t("제출 지역", "Filing region"), ["all", "MFDS", "FDA", "ICH"],
                               format_func=lambda v: {"all":t("전체","All"), "MFDS":"MFDS + ICH", "FDA":"FDA + ICH", "ICH":"ICH"}[v],
                               key="basis_region_" + key)
        entries = [s for s in SOURCES if topic in s.topics.split() and (area == "all" or s.authority in ("ICH", area))]
        if area in ("FDA", "MFDS") and not any(s.authority == area and s.status == "reference" for s in entries):
            st.warning(t("이 항목의 해당 지역 원문 연결이 부족합니다. 지역별 추가 검토가 필요합니다.",
                         "Local coverage is incomplete for this topic. Review regional sources separately."))
        if sections and topic in SECTIONS:
            rows = list(body_locations(topic, sections))
            st.markdown(t("**업로드한 문서에서 대조할 본문**", "**Body locations to review in the uploaded files**"))
            if rows:
                st.dataframe([{"CTD": code, t("문서", "Document"): name, t("위치", "Location"): loc}
                              for code, name, loc in rows], hide_index=True, width="stretch")
            st.caption(t("번호가 일치하는 본문 위치만 표시합니다. 미식별 시 별첨과 상호참조도 확인하세요.",
                         "Only matching body locations are shown. Check annexes and cross-references if none are located."))
        for s in sorted(entries, key=lambda entry: entry.status != "reference"):
            st.markdown(f"**{s.authority}** · [{s.title}]({s.url}) · {s.edition}")
            qualifier = {"draft":t("초안 · 계산 제외", "Draft · excluded"),
                         "background":t("해설 자료", "Background"),
                         "live":t("최신값 재확인", "Recheck live values")}.get(s.status, "")
            st.caption(" · ".join(filter(None, (qualifier, s.section, s.ko if ko else s.en))))
        st.download_button(t("전체 근거 목록 CSV · 고객자료 제외", "All references CSV · no customer data"),
                           source_csv(lang), f"VCC_sources_{REVIEWED}_{lang}.csv", "text/csv",
                           key="basis_csv_" + key, on_click="ignore")
