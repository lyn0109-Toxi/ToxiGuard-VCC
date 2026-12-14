"""Cited WHO tablet references, distinct from a brand or another pharmacopoeia.

The legacy HTML identifies its text as the twelfth edition. The general-chapter
PDFs identify themselves as the thirteenth edition. Their references and method
variants therefore remain separate. General tests with form/content conditions
start with an applicability check, not an automatically selected numeric limit.
"""
from __future__ import annotations

from fda_reference_catalog import (
    ACETAMINOPHEN, ASSAY, IDENTIFICATION, ORAL, TABLET,
    Localized, MethodReference, ProductReference, ReferenceSource,
)

MONOGRAPH_ID = "who-paracetamol-tablets-phint12"
GENERAL_ID = "who-paracetamol-tablets-general-phint13"
MONOGRAPH_URL = "https://digicollections.net/phint/en/d/Jb/6.2.2.110.html"
TABLETS_URL = "https://digicollections.net/phint/pdf/b/6.2.1.8.Tablets.pdf"
MASS_URL = "https://digicollections.net/phint/pdf/b/7.5.3.5.2-Uniformity-of-mass-for-single-dose-preparations.pdf"
CONTENT_URL = "https://digicollections.net/phint/pdf/b/7.5.2.5.1-Uniformity-of-content-for-single-dose-preparations.pdf"
DISINTEGRATION_URL = "https://digicollections.net/phint/pdf/b/7.5.4.5.3-Disintegration-test-for-tablets-and-capsules.pdf"
EDITION12 = "Ph.Int. Twelfth Edition, 2025 (cited HTML text)"
EDITION13 = "Ph.Int. Thirteenth Edition, 2025 (cited PDF)"


MONOGRAPH = ReferenceSource(
    Localized("WHO 국제약전 파라세타몰 정 · 2025 인용판", "WHO International Pharmacopoeia Paracetamol tablets · cited 2025 edition"),
    MONOGRAPH_URL, "Ph.Int. 6.2.2.110", Localized("Identity tests; 4-Aminophenol; Related substances; Assay", "Identity tests; 4-Aminophenol; Related substances; Assay"), EDITION12,
)
TABLETS = ReferenceSource(
    Localized("WHO 국제약전 정제 일반시험 · 조건부 참고", "WHO International Pharmacopoeia general tablet tests · conditional reference"),
    TABLETS_URL, "Ph.Int. Tablets", Localized("2쪽 성상·균일성; 3–5쪽 붕해", "p.2 visual inspection/uniformity; pp.3–5 disintegration"), EDITION13,
)
MASS = ReferenceSource(Localized("WHO 5.2 질량균일성", "WHO 5.2 Uniformity of mass"), MASS_URL,
                       "Ph.Int. 5.2", Localized("1쪽 · Tablets", "p.1 · Tablets"), EDITION13)
CONTENT = ReferenceSource(Localized("WHO 5.1 함량균일성", "WHO 5.1 Uniformity of content"), CONTENT_URL,
                          "Ph.Int. 5.1", Localized("1쪽 · 적용 범위·정제", "p.1 · scope and tablets"), EDITION13)
DISINTEGRATION = ReferenceSource(Localized("WHO 5.3 붕해시험", "WHO 5.3 Disintegration"), DISINTEGRATION_URL,
                                 "Ph.Int. 5.3", Localized("1–2쪽 · 장치 A/B 및 절차", "pp.1–2 · apparatus A/B and procedure"), EDITION13)
SCOPE = Localized("WHO 각조 참고 · 브랜드 승인규격 아님", "WHO monograph reference · not a brand-approved specification")
CONDITIONAL_SCOPE = Localized("정제 일반시험 · 코팅·함량·질량 및 개별각조 적용성 확인", "General tablet tests · confirm coating, content, mass and individual-monograph applicability")

WHO_DP_REFERENCES = (
    ProductReference(
        MONOGRAPH_ID, Localized("파라세타몰 정 · WHO 참고 각조 (2025 인용판)", "Paracetamol Tablets · WHO reference (cited 2025 edition)"),
        (ACETAMINOPHEN,), "", TABLET, "WHO", "product",
        ("Paracetamol Tablets WHO", "Acetaminophen Tablets WHO", "파라세타몰정 WHO", "아세트아미노펜정 WHO"),
        "Ph.Int. 6.2.2.110", MONOGRAPH,
        (
            MethodReference(IDENTIFICATION,
                Localized("정제에서 추출한 잔류물의 IR 대조 또는 TLC 주반점 대조와 정색반응을 조합", "Compare the extracted residue by IR, or use the specified TLC identity and colour reaction together"),
                Localized("IR 확인 A 또는 TLC·정색 확인 B+C", "Identity A (IR) or identities B+C (TLC and colour)"), SCOPE, MONOGRAPH),
            MethodReference(Localized("유연물질", "Related substances"),
                Localized("4-아미노페놀 정색 비교와 별도의 TLC 불순물 대조 시험", "4-Aminophenol colour comparison and a separate TLC impurity comparison"),
                Localized("4-아미노페놀 ≤0.05 mg/g; TLC 불순물은 각조 대조액 반점 기준", "4-Aminophenol ≤0.05 mg/g; compare TLC impurities with the specified reference spots"), SCOPE, MONOGRAPH),
            MethodReference(ASSAY,
                Localized("분말 정제를 알칼리성 용액으로 추출·희석한 뒤 UV 약 257 nm에서 정량", "Extract and dilute powdered tablets in the specified alkaline system; determine content by UV at about 257 nm"),
                Localized("표시량 기준 95.0–105.0%", "95.0–105.0% of label claim"), SCOPE, MONOGRAPH),
        ),
        applicability=Localized("인용한 WHO 제12판 본문입니다. 현행 각조·지역 허가·제형 적용성을 따로 확인합니다. 용출 수치 조건은 이 본문에 없습니다.", "This is the cited WHO twelfth-edition text. Verify the current monograph, local approval and formulation applicability. This text provides no product-specific numeric dissolution conditions."),
        route=ORAL, reference_type="compendial",
    ),
    ProductReference(
        GENERAL_ID, Localized("파라세타몰 정 · WHO 일반시험 참고 (조건부)", "Paracetamol Tablets · WHO general-test reference (conditional)"),
        (ACETAMINOPHEN,), "", TABLET, "WHO", "product",
        ("Paracetamol Tablets WHO general", "Acetaminophen Tablets WHO general"), "Ph.Int. Tablets", TABLETS,
        (
            MethodReference(Localized("성상", "Appearance"),
                Localized("20정 이상을 개봉하여 손상·색상·표면과 물리적 불안정 징후를 관찰", "Inspect at least 20 tablets for damage, colour, surfaces and physical instability"),
                Localized("손상·물리적 불안정 징후 확인", "Assess damage and signs of physical instability"), CONDITIONAL_SCOPE, TABLETS),
            MethodReference(Localized("제제균일성", "Dosage-unit uniformity"),
                Localized("질량균일성(5.2) 또는 적용 범위에 해당하는 함량균일성(5.1)을 구분", "Distinguish uniformity of mass (5.2) from content uniformity (5.1) within its stated scope"),
                Localized("함량비·정제질량·코팅 및 개별각조 확인 후 시험·기준 선택", "Choose the test and limits after checking content fraction, tablet mass, coating and individual monograph"), CONDITIONAL_SCOPE, MASS),
            MethodReference(Localized("붕해", "Disintegration"),
                Localized("WHO 5.3 장치와 절차; 제형별 시간은 Tablets 일반각조에서 확인", "WHO 5.3 apparatus and procedure; use the form-specific time in the Tablets general monograph"),
                Localized("코팅·방출형태 및 개별각조의 용출 요구 여부 확인 후 조건 선택", "Choose conditions after checking coating, release type and whether the individual monograph requires dissolution"), CONDITIONAL_SCOPE, DISINTEGRATION),
        ),
        applicability=Localized("제13판 일반시험의 조건부 참고자료입니다. 500 mg 제품에 저함량 함량균일성 조건을 일괄 적용하거나 붕해를 용출 대신 자동 적용하지 않습니다.", "Conditional references from the thirteenth-edition general tests. Do not automatically apply low-content content-uniformity conditions to a 500 mg product, or substitute disintegration for required dissolution."),
        route=ORAL, reference_type="compendial",
    ),
)

WHO_DP_AUDITS = {
    MONOGRAPH_ID: {
        "edition": EDITION12,
        "basis": {"assay": "label_claim", "related_substances": "impurity_specific_and_TLC_reference_comparison"},
        "unit": {"assay": "%", "related_substances": "mg/g (4-aminophenol only)"},
        "criteria": {
            "assay": [{"analyte": "acetaminophen", "lower": 95.0, "upper": 105.0, "unit": "%", "basis": "label_claim"}],
            "related_substances": [{"analyte": "4-aminophenol", "upper": 0.05, "unit": "mg/g", "basis": "4-aminophenol in the specified paracetamol residue"}],
        },
        "source_note": "Cited twelfth-edition HTML; no numeric dissolution conditions; preserve WHO limits separately from USP and brand-approved specifications.",
    },
    GENERAL_ID: {
        "edition": EDITION13,
        "basis": {"uniformity": "test_and_form_conditional", "disintegration": "dosage_form_conditional"},
        "criteria": {},
        "source_note": "General tests are conditional. Select the coating/content/mass branch and check the individual monograph; no universal acceptance limit is seeded.",
    },
}


def _condition(key, title, parameters, body, source=MONOGRAPH, *, location=None, specification="", **extra):
    return {"key": key, "title": title, "parameters": parameters, "body": body,
            "specification": specification,
            "source": source.title.ko, "source_url": source.url, "version": source.version,
            "location": location or (source.locator.ko if source.locator else ""),
            "applicability": "pending", **extra}


def _p(label, value, unit=""):
    return {"label": label, "value": value, "unit": unit}


WHO_DP_CONDITIONS = {
    MONOGRAPH_ID: {
        "identity": [
            _condition("ir_A", "확인 A · IR 대조", [_p("추출 대상", "1", "g API 상당량"), _p("아세톤", "40", "mL")],
                       "정제 추출·여과·증발 잔류물의 IR을 각조의 대조물질 또는 기준 스펙트럼과 비교합니다. A 단독 또는 B+C 조합입니다.", location="Identity tests · preparation and A",
                       specification="추출 잔류물의 IR 스펙트럼이 파라세타몰 대조 스펙트럼과 일치 (확인 A)"),
            _condition("tlc_colour_BC", "확인 B+C · TLC와 정색", [_p("정색 잔류물", "0.1", "g"), _p("염산(~250 g/L)", "2", "mL"), _p("끓임", "1", "min")],
                       "B는 유연물질 TLC의 A/B 주반점을 비교합니다. C는 염산 처리 뒤 각조의 물·중크롬산칼륨 조작으로 색을 대조합니다. B만으로 확인 완료를 표시하지 않습니다.", location="Identity tests · B and C",
                       specification="B: A/B 주반점 위치·외관·강도 일치, C: 서서히 보라색 발색·적색으로 변하지 않음 (B+C 모두 충족)"),
        ],
        "related_substances": [
            _condition("four_aminophenol", "4-아미노페놀 · 정색 비교", [_p("잔류물", "0.5", "g"), _p("용매", "메탄올:물 1:1"), _p("최종 부피", "10", "mL"), _p("발색 후 대기", "30", "min"), _p("한도", "0.05", "mg/g")],
                       "각조의 알칼리성 니트로프루시드나트륨 시액을 사용하여 지정 대조액과 색의 강도를 비교합니다. 수치 한도는 4-아미노페놀에만 해당합니다.", location="4-Aminophenol", analyte="4-aminophenol",
                       specification="4-아미노페놀 ≤0.05 mg/g: 검액의 색이 지정 대조액보다 진하지 않음 (총불순물 기준 아님)"),
            _condition("tlc_impurities", "유연물질 · TLC 대조", [_p("고정상", "Silica gel R4"), _p("이동상", "클로로포름:아세톤:톨루엔 65:25:10"), _p("전개 거리", "14", "cm"), _p("관찰", "254", "nm"), _p("분말 조제", "최소 10정")],
                       "각조의 A–F 용액·점적량을 구분합니다. C/D의 비주반점은 지정 F 대조 반점과 비교하며, E의 두 반점 분리로 시험 유효성을 확인합니다. 별도의 총불순물 백분율은 만들지 않습니다.", location="Related substances · TLC, solutions A–F and comparisons",
                       specification="C의 비주반점은 동일 Rf의 F 반점 이하, D의 비주반점은 F 반점 이하; E의 두 반점이 분리되어야 시험 유효"),
        ],
        "assay": [
            _condition("uv_assay", "함량 · UV 정량", [_p("분말화", "20", "정"), _p("API 상당량", "약 0.15", "g"), _p("NaOH", "0.1", "mol/L"), _p("초기 NaOH", "50", "mL"), _p("진탕", "15", "min"), _p("파장", "약 257", "nm"), _p("광로", "1", "cm")],
                       "물로 200 mL까지 조제한 뒤 여과액 10→100 mL, 이어서 그 용액 10 mL와 NaOH 10 mL를 100 mL로 희석합니다. 각조의 흡광계수를 따르며 표시량 95.0–105.0% 기준은 WHO 인용판의 기준입니다.", location="Definition and Assay",
                       specification="표시량 기준 95.0–105.0% (WHO 제12판 인용 기준)"),
        ],
    },
    GENERAL_ID: {
        "appearance": [
            _condition("visual", "성상 · 물리적 불안정 관찰", [_p("관찰 수", "최소 20", "정")],
                       "손상·표면·색상과 분말화, 균열, 팽윤, 변색, 결정 등 물리적 불안정 징후를 관찰합니다.", TABLETS, location="PDF p.2 · Visual inspection",
                       specification="손상·표면·색상 및 물리적 불안정 징후를 관찰·기록 (보편적 수치 판정 기준 없음)"),
        ],
        "uniformity": [
            _condition("applicability_check", "균일성 · 시험 방식 먼저 확인", [_p("필수 확인", "함량비·정제질량·코팅·개별각조")],
                       "질량균일성과 함량균일성을 같은 시험으로 취급하지 않습니다. 저함량 기준은 500 mg 제품에 자동 적용하지 않습니다.", TABLETS, location="PDF p.2 · Uniformity of mass/content", conditional=True),
            _condition("mass", "질량균일성 · WHO 5.2", [_p("검체 수", "20", "정")],
                       "5.2의 나정·필름코팅정 및 주성분 5% 이상 적용 범위를 확인합니다. 평균질량 <80 mg: 18정 이상 ±10%, 나머지 최대 2정 ±20%; 80–250 mg: ±7.5%/±15%; >250 mg: ±5%/±10%. 각조 예외와 코팅에 따른 대체 경로를 확인합니다.", MASS, conditional=True,
                       specification="WHO 5.2 적용성 확인 후 선택한 평균질량 구간의 20정 편차 기준으로 판정",
                       condition="Only where the 5.2 tablet scope and relevant mass band apply; not sugar-coated or delayed-release tablets by default."),
            _condition("content", "함량균일성 · WHO 5.1 (조건부)", [_p("초기 검체 수", "10", "개 단위")],
                       "표시량 ≤5 mg 또는 전체 제제의 ≤5% 등 각조가 정한 적용 범위에서만 선택합니다. 정제는 평균 함량 ±15%; 한 단위만 이를 벗어나되 ±25% 이내이면 20단위를 추가합니다. 최종 30단위 중 ±15% 초과는 최대 1단위, ±25% 초과는 없어야 합니다.", CONTENT, conditional=True,
                       specification="WHO 5.1 적용성 확인 후 정제의 초기 10단위·필요 시 총 30단위 기준으로 판정 (저함량 경로 자동 적용 안 함)",
                       condition="Confirm the low-content or other expressly stated 5.1 applicability; do not apply indiscriminately to 500 mg paracetamol tablets."),
        ],
        "disintegration": [
            _condition("applicability_check", "붕해 · 코팅과 각조 요구 확인", [_p("필수 확인", "코팅·방출형태·개별각조의 용출 요구")],
                       "각조에서 용출을 요구하면 일반 붕해 조건을 대신 적용하지 않습니다. 제형이 확인되기 전에는 나정·필름코팅정의 시간을 자동 선택하지 않습니다.", TABLETS, location="PDF p.2 · Dissolution/disintegration; pp.3–5 · form-specific tests", conditional=True),
            _condition("uncoated", "나정 · 일반 붕해 (조건부)", [{**_p("시험 시간", "15", "min"), "source_url": TABLETS_URL, "version": EDITION13, "location": "PDF p.3 · Uncoated tablets"}, _p("매질 온도", "35–39", "°C"), _p("초기 검체", "6", "정"), _p("장치 왕복", "29–32", "cycles/min")],
                       "나정의 각조 예외를 확인한 뒤 WHO 5.3 절차를 적용합니다. 물이 기본 매질이나 각조 지정액이 우선합니다. 18 mm 이하에는 장치 A, 더 큰 단위에는 B를 사용합니다. 재시험·판정은 각 장치 절차를 확인합니다.", DISINTEGRATION, location="Tablets PDF p.3 · Uncoated tablets; 5.3 PDF pp.1–2", conditional=True,
                       supporting_sources=[{"source_url": TABLETS_URL, "version": EDITION13, "location": "PDF p.3 · Uncoated tablets"}],
                       specification="나정·개별각조 적용성 확인 시 15분 이내 붕해; WHO 5.3 장치별 절차·판정 적용",
                       condition="Uncoated conventional tablets only; individual-monograph exceptions and specified dissolution requirements take precedence."),
            _condition("film_coated", "필름코팅정 · 일반 붕해 (조건부)", [{**_p("시험 시간", "30", "min"), "source_url": TABLETS_URL, "version": EDITION13, "location": "PDF p.5 · Film-coated tablets"}, _p("매질 온도", "35–39", "°C"), _p("초기 검체", "6", "정"), _p("장치 왕복", "29–32", "cycles/min")],
                       "필름코팅정임을 확인한 뒤 WHO 5.3 절차를 적용합니다. 일반 정제 시간을 서방정·장용정에 옮기지 않습니다. 각조가 용출을 요구하는 경우 대체 시험으로 자동 적용하지 않습니다.", DISINTEGRATION, location="Tablets PDF p.5 · Film-coated tablets; 5.3 PDF pp.1–2", conditional=True,
                       supporting_sources=[{"source_url": TABLETS_URL, "version": EDITION13, "location": "PDF p.5 · Film-coated tablets"}],
                       specification="필름코팅정·개별각조 적용성 확인 시 30분 이내 붕해; WHO 5.3 장치별 절차·판정 적용",
                       condition="Film-coated conventional tablets only; individual-monograph exceptions and specified dissolution requirements take precedence."),
        ],
    },
}

__all__ = ["WHO_DP_REFERENCES", "WHO_DP_AUDITS", "WHO_DP_CONDITIONS"]
