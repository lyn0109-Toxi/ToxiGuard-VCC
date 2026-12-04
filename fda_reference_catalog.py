"""Search cited analytical references without applying them to a project."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
import re
from unicodedata import normalize


@dataclass(frozen=True)
class Localized:
    ko: str
    en: str

    def text(self, lang: str) -> str:
        return self.ko if lang == "ko" else self.en


@dataclass(frozen=True)
class ReferenceSource:
    title: Localized
    url: str
    identifier: str = ""
    locator: Localized | None = None
    version: str = ""


@dataclass(frozen=True)
class MethodReference:
    test: Localized
    method: Localized | None
    criterion: Localized | None
    scope: Localized
    source: ReferenceSource


@dataclass(frozen=True)
class ProductReference:
    key: str
    name: Localized
    ingredients: tuple[Localized, ...]
    strength: str
    dosage_form: Localized
    jurisdiction: str
    kind: str
    aliases: tuple[str, ...]
    identifier: str
    identity_source: ReferenceSource
    methods: tuple[MethodReference, ...] = ()
    applicability: Localized | None = None
    product_number: str = ""
    route: Localized | None = None
    marketing_status: tuple[Localized, ...] = ()


# Values and source boundaries come from the documented KR-001 review and the
# identity citations in data/telmisartan_case.json. Each market stays distinct.
TELMISARTAN = Localized("텔미사르탄", "Telmisartan")
AMLODIPINE = Localized("암로디핀", "Amlodipine")
INDAPAMIDE = Localized("인다파미드", "Indapamide")
DRUG_SUBSTANCE = Localized("원료의약품", "Drug substance")
TABLET = Localized("정제", "Tablet")
ORAL = Localized("경구", "Oral")
IDENTIFICATION = Localized("확인", "Identification")
ASSAY = Localized("함량", "Assay")
DISSOLUTION = Localized("용출", "Dissolution")

KP = ReferenceSource(
    Localized("대한민국약전 텔미사르탄 각조", "Korean Pharmacopoeia Telmisartan monograph"),
    "https://www.mfds.go.kr/brd/m_211/view.do?seq=14975",
    "MFDS 2026-44",
    Localized("별표 3, 인쇄면 1166–1167쪽", "Annex 3, printed pp. 1166–1167"),
    "2026-06-29",
)
USP = ReferenceSource(
    Localized("USP–NF 텔미사르탄 각조 공개 미리보기", "USP–NF Telmisartan monograph preview"),
    "https://doi.usp.org/USPNF/USPNF_M80812_05_01.html",
    "USPNF_M80812_05_01",
    Localized("정의", "Definition"),
)
KR_TWYNSTA = ReferenceSource(
    Localized("식약처 트윈스타정 40/5 변경 검토서 보관본", "Archived MFDS Twynsta 40/5 review"),
    "https://common.health.kr/shared/docs/healthkr/approval_result/%ED%8A%B8%EC%9C%88%EC%8A%A4%ED%83%8040%2C5%20.pdf",
    "20120159459",
    Localized("1–2쪽", "pp. 1–2"),
    "2012",
)
EU_TWYNSTA = ReferenceSource(
    Localized("EMA 트윈스타 공개 심사보고서", "EMA Twynsta public assessment report"),
    "https://www.ema.europa.eu/en/documents/assessment-report/twynsta-epar-public-assessment-report_en.pdf#page=8",
    "EMA/576613/2010",
    Localized("§2.2, 8쪽", "§2.2, p. 8"),
    "2010",
)
US_TWYNSTA = ReferenceSource(
    Localized("FDA 트윈스타 과거 처방정보", "FDA historical Twynsta label"),
    "https://www.accessdata.fda.gov/drugsatfda_docs/label/2011/022401s010lbl.pdf",
    "NDA 022401/S-010",
    version="2011",
)
US_MICARDIS = ReferenceSource(
    Localized("DailyMed 미카르디스 처방정보", "DailyMed Micardis prescribing information"),
    "https://dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=cfb9309f-e0df-4a55-9542-0e869fce05fb",
    version="2022-12",
)
US_WIDAPLIK = ReferenceSource(
    Localized("FDA 위다플릭 최초 처방정보", "FDA initial Widaplik label"),
    "https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/219423s000lbl.pdf",
    "NDA 219423",
    version="2025",
)

KP_SCOPE = Localized("대한민국약전 원료 각조", "Korean Pharmacopoeia drug substance monograph")
EMA_SCOPE = Localized("EU 완제 공개 심사 요약", "EU finished-product public assessment summary")
KP_TESTS = (
    MethodReference(
        IDENTIFICATION,
        Localized("IR 표준품 비교 및 유연물질법의 주피크 유지시간 비교",
                  "IR comparison to the reference standard and main-peak retention time comparison in the related-substances method"),
        None, KP_SCOPE, KP,
    ),
    MethodReference(
        ASSAY,
        Localized("공시험을 보정하는 비수 전위차적정", "Nonaqueous potentiometric titration with blank correction"),
        Localized("건조물 기준 98.0–101.0%", "98.0–101.0% on the dried basis"), KP_SCOPE, KP,
    ),
    MethodReference(
        Localized("유연물질", "Related substances"),
        Localized("LC–UV로 지정·미지정·총 유연물질 구분", "LC–UV for specified, unspecified and total related substances"),
        Localized("총 유연물질 ≤1.0%. 제외 기준 ≤0.05%. 개별 한도는 각조 참조",
                  "Total related substances ≤1.0%. Disregard threshold ≤0.05%. See the monograph for individual limits"),
        KP_SCOPE, KP,
    ),
    MethodReference(
        Localized("건조감량", "Loss on drying"),
        Localized("1 g, 105 °C에서 건조", "Dry 1 g at 105 °C"),
        Localized("≤1.5%", "≤1.5%"), KP_SCOPE, KP,
    ),
)
EU_TESTS = (
    MethodReference(IDENTIFICATION, Localized("HPLC / TLC", "HPLC / TLC"), None, EMA_SCOPE, EU_TWYNSTA),
    MethodReference(ASSAY, Localized("HPLC", "HPLC"), None, EMA_SCOPE, EU_TWYNSTA),
    MethodReference(Localized("분해산물", "Degradation products"), Localized("HPLC", "HPLC"), None, EMA_SCOPE, EU_TWYNSTA),
    MethodReference(Localized("제제균일성", "Dosage-unit uniformity"), Localized("HPLC", "HPLC"), None, EMA_SCOPE, EU_TWYNSTA),
    MethodReference(
        DISSOLUTION, None, None,
        Localized("EU 완제 규격·안정성에서 확인한 시험항목", "Test reported in EU finished-product specifications and stability"),
        EU_TWYNSTA,
    ),
)


STARTER_CATALOG = (
    ProductReference(
        "kr-telmisartan-api", Localized("텔미사르탄 원료 · 대한민국약전", "Telmisartan drug substance · Korean Pharmacopoeia"),
        (TELMISARTAN,), "", DRUG_SUBSTANCE, "KR", "api", ("Telmisartan API", "텔미사르탄 원료"),
        "", KP, KP_TESTS,
        Localized("실제 공급원·로트에 적용되는 허가 규격과 시험실 적용성을 확인하세요.",
                  "Confirm the approved specification for the actual supplier and lot and verify suitability in the laboratory."),
    ),
    ProductReference(
        "us-telmisartan-api-usp", Localized("텔미사르탄 원료 · USP–NF", "Telmisartan drug substance · USP–NF"),
        (TELMISARTAN,), "", DRUG_SUBSTANCE, "US", "api", ("Telmisartan API", "텔미사르탄 원료"),
        "", USP,
        (MethodReference(
            ASSAY, None, Localized("건조물 기준 98.0–102.0%", "98.0–102.0% on the dried basis"),
            Localized("미국 공정서 공개 정의", "Published US compendial definition"), USP,
        ),),
        Localized("미국 공정서 참고값입니다. 적용할 품목과 관할의 승인 자료를 확인하세요.",
                  "US compendial reference. Confirm the approved documentation applicable to the product and jurisdiction."),
    ),
    ProductReference(
        "kr-twynsta-40-5", Localized("트윈스타정", "Twynsta"), (TELMISARTAN, AMLODIPINE),
        "40 mg / 5 mg", Localized("이중정", "Bilayer tablet"), "KR", "product",
        ("트윈스타", "트윈스타 정"), "201005081", KR_TWYNSTA,
        applicability=Localized("국내 40/5 품목은 공개 변경 검토서로 식별했습니다. 현재 출하·유효기간 규격과 시험법은 미확인입니다.",
                                "The public change review identifies the Korean 40/5 product. Current release and shelf-life specifications and methods are unverified."),
        route=ORAL,
    ),
    ProductReference(
        "eu-twynsta", Localized("트윈스타", "Twynsta"), (TELMISARTAN, AMLODIPINE), "", TABLET, "EU", "product",
        ("트윈스타정", "트윈스타 정"), "", EU_TWYNSTA, EU_TESTS,
        Localized("EU 공개 심사자료에서 확인한 시험 종류입니다. 적용 함량과 현행 판정값은 해당 품목의 승인 자료에서 확인하세요.",
                  "Test types reported in the EU public assessment. Verify the applicable strength and current acceptance criteria in the product's approved documentation."),
        route=ORAL,
    ),
    ProductReference(
        "us-twynsta-022401", Localized("트윈스타", "Twynsta"), (TELMISARTAN, AMLODIPINE), "", TABLET, "US", "product",
        ("트윈스타정", "트윈스타 정", "NDA022401"), "NDA 022401", US_TWYNSTA,
        applicability=Localized("과거 FDA 라벨로 미국 품목을 식별했습니다. 현행 처방정보·시판 상태 및 품목별 시험규격은 별도 확인이 필요합니다.",
                                "Historical FDA label used for US product identification. Current labeling, marketing status and product-specific specifications require separate confirmation."),
        route=ORAL,
    ),
    ProductReference(
        "us-micardis", Localized("미카르디스", "Micardis"), (TELMISARTAN,), "", TABLET, "US", "product",
        ("미카르디스정", "미카르디스 정"), "", US_MICARDIS,
        applicability=Localized("미국 처방정보로 성분과 품목을 식별했습니다. 공개 라벨에서 품목별 시험규격을 확인하지 않았습니다.",
                                "US prescribing information identifies the ingredient and product. Product-specific analytical specifications were not established from the public label."),
        route=ORAL,
    ),
    ProductReference(
        "us-widaplik-219423", Localized("위다플릭", "Widaplik"), (TELMISARTAN, AMLODIPINE, INDAPAMIDE),
        "", TABLET, "US", "product", ("GMRx2",), "NDA 219423", US_WIDAPLIK,
        applicability=Localized("최초 FDA 라벨로 미국 3제 복합제를 식별했습니다. 현재 시판 상태와 품목별 시험규격은 별도 확인이 필요합니다.",
                                "The initial FDA label identifies the US triple combination. Current marketing status and product-specific analytical specifications require separate confirmation."),
        route=ORAL,
    ),
)


_AMOUNT = r"\d+(?:\.\d+)?"
_UNIT = r"(?:mcg|mg|g|ml|l|iu|units?)\b"
_DOSE = rf"(?:eq\s*)?{_AMOUNT}(?:\s*{_UNIT})?(?:\s+base\b)?"
_TERM = re.compile(rf"{_AMOUNT}|[^\W\d_]+")
_DOSE_PART = re.compile(rf"(?:eq\s*)?({_AMOUNT})(?:\s*({_UNIT}))?(?:\s+base\b)?")
_RATIO = re.compile(rf"{_DOSE}(?:\s*[/+;\-–]\s*{_DOSE})+")
_MARKET_ALIASES = {
    "KR": "KR 한국 대한민국 Korea",
    "US": "US 미국 USA United States",
    "EU": "EU 유럽 유럽연합 European Union",
}


def _normalized(value: str) -> str:
    return normalize("NFKC", value).casefold().replace("밀리그램", "mg").replace("μg", "mcg").strip()


def _numeric_token(value: str) -> str:
    return value.rstrip("0").rstrip(".") if "." in value else value


def _terms(value: str) -> tuple[str, ...]:
    return tuple(_numeric_token(term) for term in _TERM.findall(_normalized(value)))


def _doses(value: str) -> tuple[tuple[str, str], ...]:
    return tuple((_numeric_token(amount), unit) for amount, unit in _DOSE_PART.findall(value))


def _ratios(value: str) -> tuple[tuple[tuple[str, str], ...], ...]:
    return tuple(_doses(part) for part in _RATIO.findall(_normalized(value)))


def _with_shared_unit(ratio: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    units = {unit for _, unit in ratio if unit}
    if len(units) != 1:
        return ratio
    shared_unit = next(iter(units))
    return tuple((amount, unit or shared_unit) for amount, unit in ratio)


def _matches_ratio(ratio: tuple[tuple[str, str], ...], record: ProductReference, combined_id: str) -> bool:
    for candidate in (*_ratios(record.strength), *_ratios(combined_id)):
        if len(candidate) == len(ratio) and all(
            amount == listed_amount and (not unit or unit == listed_unit)
            for (amount, unit), (listed_amount, listed_unit) in zip(ratio, candidate)
        ):
            return True

    # FDA product-file strengths are semicolon-separated in ingredient listing
    # order, which can differ from a brand's familiar numeric shorthand.
    strength = _normalized(record.strength)
    parts = strength.split(";")
    if (record.jurisdiction != "US" or not record.product_number or len(parts) < 2
            or not all(_DOSE_PART.fullmatch(part.strip()) for part in parts)):
        return False
    listed = _doses(strength)
    return (Counter(amount for amount, _ in listed) == Counter(amount for amount, _ in ratio)
            and Counter(dose for dose in ratio if dose[1]) <= Counter(listed))


def search_references(
    query: str, catalog: Iterable[ProductReference] = STARTER_CATALOG,
) -> tuple[ProductReference, ...]:
    """Find exact or prefix name matches without merging formulations or markets."""
    query_terms = _terms(query)
    if not query_terms:
        return ()
    normalized_query = _normalized(query)
    ratios = tuple(_with_shared_unit(ratio) for ratio in _ratios(query))
    results = []
    for record in catalog:
        names = (record.name.ko, record.name.en, *record.aliases)
        ingredients = tuple(text for ingredient in record.ingredients for text in (ingredient.ko, ingredient.en))
        combined_id = f"{record.identifier}/{record.product_number}" if record.product_number else record.identifier
        if not all(_matches_ratio(ratio, record, combined_id) for ratio in ratios):
            continue
        fields = (
            *names, *ingredients, record.strength, record.dosage_form.ko, record.dosage_form.en,
            combined_id, _MARKET_ALIASES.get(record.jurisdiction, record.jurisdiction),
            *((record.route.ko, record.route.en) if record.route else ()),
        )
        terms = set(_terms(" ".join(fields)))
        if not all(term in terms or (len(term) > 1 and term.isalpha() and
                                     any(candidate.startswith(term) for candidate in terms))
                   for term in query_terms):
            continue
        exact_name = any(normalized_query == _normalized(value) for value in names)
        exact_ingredient = any(normalized_query == _normalized(value) for value in ingredients)
        results.append((0 if exact_name else 1 if exact_ingredient else 2, record))
    return tuple(record for _, record in sorted(results, key=lambda result: result[0]))
