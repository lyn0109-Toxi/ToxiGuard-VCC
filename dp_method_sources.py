"""Audited, source-scoped finished-product references beyond public definitions.

The 2017 USP bulletin is a historical reference, not the current full monograph.
Its three dissolution tests remain separate and require an explicit test choice.
FDA combination-product conditions stay component-specific and contain no Q.
No record establishes a brand's approved release specification.
"""
from __future__ import annotations

from copy import deepcopy

from fda_reference_catalog import (
    AMLODIPINE_BESYLATE, ASSAY, DISSOLUTION, IDENTIFICATION, TABLET, TELMISARTAN,
    Localized, MethodReference, ProductReference, ReferenceSource,
)

USP_TELMISARTAN_2017_ID = "usp-telmisartan-tablets-2017-reference"
FDA_COMBINATION_ID = "fda-amlodipine-besylate-telmisartan-dissolution-2010-reference"
USP_TELMISARTAN_2017_URL = "https://www.uspnf.com/sites/default/files/usp_pdf/EN/USPNF/revisions/telmisartan-tablets-rb-notice.pdf"
FDA_DISSOLUTION_URL = "https://www.accessdata.fda.gov/scripts/cder/dissolution/dsp_getallData.cfm"
FDA_DISSOLUTION_DISCLAIMER = "https://www.accessdata.fda.gov/scripts/cder/dissolution/disclaimer.cfm"

USP_VERSION = "Revision Bulletin; official 2017-11-01; historical reference"
FDA_VERSION = "FDA dissolution database; row updated 2010-08-05"
USP_NOTE = Localized(
    "2017년 공개 개정 공고의 참고값입니다. 현행 완전 각조·제품 라벨과 적용성을 대조해야 합니다. 용출 Test 1·2·3의 조건과 Q를 섞지 않습니다.",
    "Historical 2017 bulletin. Confirm the current complete monograph, product labelling and applicability. Do not combine conditions or Q values from Dissolution Tests 1, 2 and 3.",
)
FDA_NOTE = Localized(
    "FDA 공개 DB의 성분별 권장 방법입니다. 브랜드 승인규격이나 강제 방법이 아닙니다. 행 수정일은 2010-08-05이며, Q와 분석 파장은 해당 행에 없습니다.",
    "Component-specific FDA database recommendations, not a brand-approved or mandatory specification. Row updated 2010-08-05; no Q or analytical wavelength is given.",
)
USP_SOURCE = ReferenceSource(
    Localized("USP 텔미사르탄 정 공개 개정 공고 (2017 참고판)", "USP Telmisartan Tablets public revision bulletin (2017 reference)"),
    USP_TELMISARTAN_2017_URL + "#page=2", "C188253-M80815-CHM22015 Rev.0 20171027",
    Localized("인쇄 1–2쪽 / PDF 2–3쪽", "Printed pp.1–2 / PDF pp.2–3"), USP_VERSION,
)
FDA_SOURCE = ReferenceSource(
    Localized("FDA 공개 용출시험법 · 암로디핀베실산염/텔미사르탄", "FDA public dissolution methods · Amlodipine Besylate/Telmisartan"),
    FDA_DISSOLUTION_URL, "Amlodipine Besylate/Telmisartan · Tablet · 08/05/2010",
    Localized("Amlodipine Besylate/Telmisartan, Tablet 행", "Amlodipine Besylate/Telmisartan, Tablet row"), FDA_VERSION,
)

_USP_SCOPE = Localized("2017년 USP 일반 정제 각조 참고 · 브랜드 승인규격 아님", "Historical USP conventional-tablet reference; not a brand approval")
_FDA_SCOPE = Localized("FDA 성분별 권장 용출 방법 · 승인규격 아님", "FDA component-specific dissolution recommendations; not an approved specification")
_USP_ASSAY_SST = ("분리도 ≥3; 테일링 ≤2.0; 머무름인자 ≥1.5; RSD ≤2.0%",
                  "Resolution ≥3; tailing ≤2.0; capacity factor ≥1.5; RSD ≤2.0%")

ADDITIONAL_DP_REFERENCES = (
    ProductReference(
        USP_TELMISARTAN_2017_ID,
        Localized("텔미사르탄 정 · USP 2017 참고 각조", "Telmisartan Tablets · USP 2017 reference"),
        (TELMISARTAN,), "", TABLET, "US", "product",
        ("Telmisartan Tablets USP 2017", "텔미사르탄정 2017 참고"), "USP RB 2017-11-01", USP_SOURCE,
        (
            MethodReference(IDENTIFICATION,
                Localized("용출 Test 1의 UV 스펙트럼 및 함량시험의 주피크 유지시간을 표준품과 비교합니다.", "Compare the dissolution-Test-1 UV spectrum and assay peak retention time with the reference."),
                Localized("각 확인 조건에 부합", "Conforms to the stated identification conditions"), _USP_SCOPE, USP_SOURCE),
            MethodReference(ASSAY,
                Localized("LC–UV 298 nm; L1 4.0 mm × 4 cm, 5 µm; 40 °C; 0.7 mL/min; 5 µL. 조제·SST는 같은 2017 원문을 따릅니다.", "LC–UV 298 nm; L1 4.0 mm × 4 cm, 5 µm; 40 °C; 0.7 mL/min; 5 µL. Preparation and SST remain source-specific."),
                Localized("표시량 기준 90.0–110.0%", "90.0–110.0% of label claim"), _USP_SCOPE, USP_SOURCE),
            MethodReference(DISSOLUTION,
                Localized("라벨·적용 각조를 확인한 뒤 Test 1·2·3을 개별 선택합니다. 장치·매질·시간·측정법·Q는 선택한 시험에서만 가져옵니다.", "Select Test 1, 2 or 3 after checking labelling and the applicable monograph. Keep apparatus, medium, time, measurement and Q within that test."),
                Localized("Test 1: Q 75% / 30분; Test 2: Q 80% / 45분; Test 3: Q 80% / 20분. 약전 단계별 판정은 별도 적용.", "Test 1: Q 75% / 30 min; Test 2: Q 80% / 45 min; Test 3: Q 80% / 20 min. Apply compendial stage rules separately."), _USP_SCOPE, USP_SOURCE),
            MethodReference(Localized("제제균일성", "Dosage-unit uniformity"),
                Localized("해당 판본의 USP 일반시험법 제제균일성 조항을 적용합니다. 함량균일성·질량편차 적용 경로와 시료 수는 별도 확인합니다.", "Use the referenced USP dosage-unit-uniformity chapter. Confirm the content-uniformity or mass-variation route and sample requirements separately."),
                Localized("해당 일반시험법 요건 충족", "Meets the referenced general-chapter requirements"), _USP_SCOPE, USP_SOURCE),
            MethodReference(Localized("유기불순물", "Related substances"),
                Localized("2017 함량시험의 희석액·완충액·이동상·검액·LC·SST를 사용하고, 검액 주성분 피크 대비 개별 불순물 비율을 계산합니다.", "Use the 2017 assay diluent, buffer, mobile phase, sample, LC and SST. Calculate each impurity relative to the sample's telmisartan peak."),
                Localized("개별 유기불순물 각각 ≤0.2%", "Each individual organic impurity: NMT 0.2%"), _USP_SCOPE, USP_SOURCE),
        ), applicability=USP_NOTE, reference_type="compendial",
    ),
    ProductReference(
        FDA_COMBINATION_ID,
        Localized("암로디핀베실산염·텔미사르탄 정 · FDA 용출 참고", "Amlodipine Besylate/Telmisartan Tablets · FDA dissolution reference"),
        (AMLODIPINE_BESYLATE, TELMISARTAN), "", TABLET, "US", "product",
        ("Amlodipine Besylate/Telmisartan FDA dissolution", "암로디핀베실산염 텔미사르탄 FDA 용출"),
        "FDA dissolution row 2010-08-05", FDA_SOURCE,
        (MethodReference(DISSOLUTION,
            Localized("Paddle II 75 rpm. 텔미사르탄은 pH 7.5 인산완충액 900 mL, 암로디핀은 0.01 N HCl pH 2 / 500 mL. 각 성분의 권장 채취 시점은 10·15·20·30·45분입니다.",
                      "Paddle II, 75 rpm. Telmisartan: pH 7.5 phosphate buffer, 900 mL. Amlodipine: 0.01 N HCl, pH 2, 500 mL. Sample each component at 10, 15, 20, 30 and 45 min."),
            None, _FDA_SCOPE, FDA_SOURCE),),
        applicability=FDA_NOTE, reference_type="compendial",
    ),
)

ADDITIONAL_DP_AUDITS = {
    USP_TELMISARTAN_2017_ID: {
        "edition": USP_VERSION, "historical": True, "source_note": USP_NOTE.ko, "source_note_en": USP_NOTE.en,
        "basis": {"assay": "label_claim", "dissolution": "label_claim", "related_substances": "sample_main_peak_ratio"},
        "criteria": {
            "assay": [{"analyte": "telmisartan", "lower": 90.0, "upper": 110.0, "unit": "%", "basis": "label_claim"}],
            "related_substances": [{"analyte": "each_individual_organic_impurity", "upper": 0.2, "unit": "%", "basis": "sample_main_peak_ratio"}],
        },
        "sst": {"assay": _USP_ASSAY_SST, "related_substances": _USP_ASSAY_SST},
        "variant_selection_required": ["dissolution"],
    },
    FDA_COMBINATION_ID: {
        "edition": FDA_VERSION, "historical": True, "source_note": FDA_NOTE.ko, "source_note_en": FDA_NOTE.en,
        "basis": {}, "criteria": {}, "variant_selection_required": ["dissolution"],
        "disclaimer_url": FDA_DISSOLUTION_DISCLAIMER,
    },
}


def _provenance(source, location):
    url = source.url
    if source == USP_SOURCE and location == _USP_P2:
        url = USP_TELMISARTAN_2017_URL + "#page=3"
    return {"source_url": url, "version": source.version, "location": location,
            "historical": True, "value_kind": "source_derived", "applicability": "pending"}


def _parameter(key, ko, en, value, source, location, *, numeric=None, unit=""):
    result = {"key": key, "label": ko, "label_en": en, "value": value, "unit": unit, **_provenance(source, location)}
    if numeric is not None:
        result["numeric_value"] = numeric
    return result


def _variant(key, title, title_ko, analyte, parameters, source, location, *, criterion=None, selection=False, note=""):
    result = {"key": key, "title": title, "title_ko": title_ko, "analyte": analyte,
              "parameters": parameters, "selection_required": selection, "source_note": note, **_provenance(source, location)}
    if criterion is not None:
        result["criterion"] = criterion
    return result


_USP_P1 = "USP RB 2017-11-01 · printed p.1 / PDF p.2"
_USP_P2 = "USP RB 2017-11-01 · printed p.2 / PDF p.3"
_FDA_ROW = "Amlodipine Besylate/Telmisartan · Tablet · row updated 08/05/2010"


def _dissolution_variant(number, medium, time, q, *, lc=False):
    location = _USP_P1 if number == 1 else _USP_P1 + "–" + _USP_P2 if number == 2 else _USP_P2
    p = lambda key, ko, en, value, **kw: _parameter(key, ko, en, value, USP_SOURCE, location, **kw)
    parameters = [p("apparatus", "장치", "Apparatus", "USP 2 · Paddle"),
                  p("speed", "회전수", "Speed", "75 rpm", numeric=75, unit="rpm"),
                  p("medium", "용출액", "Medium", medium),
                  p("volume", "용출액 부피", "Medium volume", "900 mL", numeric=900, unit="mL"),
                  p("time", "시험 시간", "Test time", f"{time} min", numeric=time, unit="min"),
                  p("measurement", "측정법", "Measurement", "LC–UV" if lc else "UV"),
                  p("wavelength", "측정 파장", "Wavelength", "298 nm" if lc else "296 nm", numeric=298 if lc else 296, unit="nm"),
                  p("q", "용출 Q", "Dissolution Q", f"{q}%", numeric=q, unit="%")]
    if lc:
        parameters += [p("column", "컬럼", "Column", "L1 · 4.6 mm × 25 cm · 5 µm"),
                       p("flow", "유속", "Flow rate", "1 mL/min", numeric=1, unit="mL/min"),
                       p("injection", "주입량", "Injection volume", "20 µL", numeric=20, unit="µL"),
                       p("mobile_phase", "이동상", "Mobile phase", "Acetonitrile:buffer 40:60; buffer pH 2.4"),
                       p("sst", "시스템적합성", "SST", "Tailing ≤2.0; RSD ≤2.0%")]
    return _variant(f"test_{number}", f"Dissolution Test {number}", f"용출 Test {number}", "telmisartan", parameters,
                    USP_SOURCE, location, criterion={"lower": q, "unit": "%", "basis": "label_claim", "is_q": True, "time_min": time},
                    selection=True, note="2017 reference. Verify the applicable test and product label; Q is not an automatic individual-unit pass rule.")


_assay_params = [
    _parameter("mode", "분석법", "Technique", "LC–UV", USP_SOURCE, _USP_P1),
    _parameter("wavelength", "검출 파장", "Detection wavelength", "298 nm", USP_SOURCE, _USP_P1, numeric=298, unit="nm"),
    _parameter("column", "컬럼", "Column", "L1 · 4.0 mm × 4 cm · 5 µm", USP_SOURCE, _USP_P1),
    _parameter("temperature", "컬럼 온도", "Column temperature", "40 °C", USP_SOURCE, _USP_P1, numeric=40, unit="°C"),
    _parameter("flow", "유속", "Flow rate", "0.7 mL/min", USP_SOURCE, _USP_P1, numeric=0.7, unit="mL/min"),
    _parameter("injection", "주입량", "Injection volume", "5 µL", USP_SOURCE, _USP_P1, numeric=5, unit="µL"),
    _parameter("mobile_phase", "이동상", "Mobile phase", "Methanol:buffer 70:30; buffer pH 3.0", USP_SOURCE, _USP_P1),
    _parameter("sample", "검액 조제", "Sample preparation", "NLT 20 tablets; 0.005 N methanolic NaOH; sonicate about 10 min; final 0.11 mg/mL", USP_SOURCE, _USP_P1),
    _parameter("sst", "시스템적합성", "SST", "Resolution ≥3; tailing ≤2.0; capacity ≥1.5; RSD ≤2.0%", USP_SOURCE, _USP_P1),
]


def _fda_component(analyte, medium, volume):
    p = lambda key, ko, en, value, **kw: _parameter(key, ko, en, value, FDA_SOURCE, _FDA_ROW, **kw)
    return _variant(analyte, f"FDA · {analyte}", "FDA · " + ("텔미사르탄" if analyte == "telmisartan" else "암로디핀"), analyte,
                    [p("apparatus", "장치", "Apparatus", "USP II · Paddle"),
                     p("speed", "회전수", "Speed", "75 rpm", numeric=75, unit="rpm"),
                     p("medium", "용출액", "Medium", medium),
                     p("volume", "용출액 부피", "Medium volume", f"{volume} mL", numeric=volume, unit="mL"),
                     p("sampling", "권장 채취 시점", "Recommended sampling times", "10, 15, 20, 30, 45 min")],
                    FDA_SOURCE, _FDA_ROW, selection=True,
                    note="Component-specific method. No Q, analytical wavelength or temperature is stated in this database row; do not borrow another component's medium or volume.")


DP_METHOD_CONDITIONS = {
    USP_TELMISARTAN_2017_ID: {
        "identity": [_variant("identity", "Identification", "확인", "telmisartan",
                              [_parameter("uv", "UV 확인", "UV identification", "Spectrum comparison using Dissolution Test 1", USP_SOURCE, _USP_P1),
                               _parameter("retention", "유지시간 확인", "Retention identification", "Main assay peak versus reference", USP_SOURCE, _USP_P1)], USP_SOURCE, _USP_P1)],
        "assay": [_variant("assay", "LC assay", "LC 함량", "telmisartan", _assay_params, USP_SOURCE, _USP_P1)],
        "dissolution": [_dissolution_variant(1, "Phosphate buffer pH 7.5", 30, 75),
                        _dissolution_variant(2, "0.1 N hydrochloric acid", 45, 80, lc=True),
                        _dissolution_variant(3, "Phosphate buffer pH 7.5 (same as Test 1)", 20, 80)],
        "uniformity": [_variant("uniformity", "Dosage-unit uniformity", "제제균일성", "telmisartan",
                                 [_parameter("chapter", "참조 일반시험법", "Referenced general chapter", "USP <905>", USP_SOURCE, _USP_P2)], USP_SOURCE, _USP_P2,
                                 note="Confirm the applicable chapter route and acceptance calculation. No universal numerical AV or sample count is inferred from this bulletin.")],
        "related_substances": [_variant("organic_impurities", "Organic impurities", "유기불순물", "each_individual_organic_impurity",
                                        deepcopy(_assay_params) + [_parameter("limit", "개별 불순물 한도", "Each impurity limit", "≤0.2% of the sample main-peak response", USP_SOURCE, _USP_P2, numeric=0.2, unit="%")],
                                        USP_SOURCE, _USP_P2, criterion={"upper": 0.2, "unit": "%", "basis": "sample_main_peak_ratio"})],
    },
    FDA_COMBINATION_ID: {
        "dissolution": [_fda_component("telmisartan", "Phosphate buffer pH 7.5", 900),
                        _fda_component("amlodipine", "0.01 N HCl, pH 2", 500)],
    },
}
