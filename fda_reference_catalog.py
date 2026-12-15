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
    reference_type: str = "identity"


# Values and source boundaries come from the documented KR-001 review and the
# identity citations in data/telmisartan_case.json. Each market stays distinct.
TELMISARTAN = Localized("텔미사르탄", "Telmisartan")
AMLODIPINE = Localized("암로디핀", "Amlodipine")
AMLODIPINE_BESYLATE = Localized("암로디핀베실산염", "Amlodipine besylate")
INDAPAMIDE = Localized("인다파미드", "Indapamide")
ACETAMINOPHEN = Localized("아세트아미노펜", "Acetaminophen")
DRUG_SUBSTANCE = Localized("원료의약품", "Drug substance")
TABLET = Localized("정제", "Tablet")
ORAL = Localized("경구", "Oral")
IDENTIFICATION = Localized("확인", "Identification")
ASSAY = Localized("함량", "Assay")
DISSOLUTION = Localized("용출", "Dissolution")

KP = ReferenceSource(
    Localized("대한민국약전 텔미사르탄 각조", "Korean Pharmacopoeia Telmisartan monograph"),
    "https://www.mfds.go.kr/brd/m_211/down.do?brd_id=data0005&data_tp=A&file_seq=7&seq=14975#page=1167",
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
USP_AMLODIPINE_BESYLATE = ReferenceSource(
    Localized("USP–NF 암로디핀베실산염 원료 각조 공개 정의", "USP–NF Amlodipine Besylate public definition"),
    "https://doi.usp.org/USPNF/USPNF_M3570_06_01.html", "USPNF_M3570_06_01",
    Localized("DEFINITION 공개 미리보기", "DEFINITION public preview"),
    "2023 (cited edition; public definition preview)",
)
USP_AMLODIPINE_TABLETS = ReferenceSource(
    Localized("USP–NF 암로디핀베실산염 정 각조 공개 정의", "USP–NF Amlodipine Besylate Tablets public definition"),
    "https://doi.usp.org/USPNF/USPNF_M3575_08_01.html", "USPNF_M3575_08_01",
    Localized("DEFINITION 공개 미리보기", "DEFINITION public preview"),
    "2020 (cited edition; public definition preview)",
)
FDA_NORVASC = ReferenceSource(
    Localized("FDA · Norvasc 품목정보", "FDA · Norvasc product identity"),
    "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo=019787",
    "NDA 019787", Localized("Products on NDA 019787", "Products on NDA 019787"),
    "2026-12-14 (accessed; identity only)",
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
FDA_PRODUCT_ARCHIVE = (
    "https://github.com/FDA/openfda/blob/00d287604ab53a84a75bb0840f04b1d0c189052a/"
    "openfda/drugsfda/tests/drugsatfda.zip"
)
US_WIDAPLIK = ReferenceSource(
    Localized("FDA 위다플릭 최초 처방정보", "FDA initial Widaplik label"),
    "https://www.accessdata.fda.gov/drugsatfda_docs/label/2025/219423s000lbl.pdf",
    "NDA 219423",
    version="2025",
)

USP_ACETAMINOPHEN = ReferenceSource(
    Localized("USP–NF 아세트아미노펜 각조 공개 미리보기", "USP–NF Acetaminophen monograph preview"),
    "https://doi.usp.org/USPNF/USPNF_M150_05_01.html",
    "USPNF_M150_05_01",
    Localized("정의", "Definition"),
    "2022",
)
TYLENOL_LABEL = ReferenceSource(
    Localized("DailyMed · 타이레놀 엑스트라 스트렝스 라벨", "DailyMed · Tylenol Extra Strength label"),
    "https://www.dailymed.nlm.nih.gov/dailymed/drugInfo.cfm?setid=103d109d-f520-409c-8da2-eb6b0fbec891",
    "NDC 50580-937",
    version="2026-07-22",
)
KR_TYLENOL_LABEL = ReferenceSource(
    Localized("식약처 · 타이레놀정500밀리그람 품목정보", "MFDS · Tylenol 500 mg product identity"),
    "https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq=202106092",
    "202106092", Localized("기본정보·원료약품 및 분량", "Product identity and ingredient amount"),
    "2026-12-10 (accessed; identity only)",
)
USP_ACETAMINOPHEN_TABLETS = ReferenceSource(
    Localized("USP–NF 아세트아미노펜 정 각조 공개 정의", "USP–NF Acetaminophen Tablets public definition"),
    "https://doi.usp.org/USPNF/USPNF_M200_05_01.html", "USPNF_M200_05_01",
    Localized("DEFINITION 공개 미리보기 · 2026-12-10 확인", "DEFINITION public preview · checked 2026-12-10"),
    "2021 (cited edition; public definition preview)",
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


def _archived_us_tablets(
    key: str, name: Localized, ingredients: tuple[Localized, ...], aliases: tuple[str, ...],
    application: str, strengths: tuple[tuple[str, str], ...],
) -> tuple[ProductReference, ...]:
    # Products.txt supplies historical product identity and exact strength text.
    identifier = f"NDA {application}"
    return tuple(
        ProductReference(
            key if product_number == "001" else f"{key}-{product_number}", name, ingredients, strength, TABLET, "US", "product",
            (*aliases, f"NDA{application}", application, f"{application}-{product_number}"), identifier,
            ReferenceSource(
                Localized("FDA 공개 품목 데이터 보관본", "Archived FDA product data"),
                FDA_PRODUCT_ARCHIVE, identifier,
                Localized(f"Products.txt · 품목 {product_number}", f"Products.txt · product {product_number}"),
                "2020-10-12 GitHub",
            ),
            applicability=Localized(
                "과거 FDA 품목 데이터의 제품 식별 정보입니다. 현행 품목별 시험법·기준은 승인 원문에서 확인해야 합니다.",
                "Historical FDA product identification. Confirm the current product method and criterion in the approved source.",
            ),
            product_number=product_number, route=ORAL,
        )
        for product_number, strength in strengths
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
        "us-amlodipine-besylate-api-usp", Localized("암로디핀베실산염 원료 · USP–NF", "Amlodipine besylate drug substance · USP–NF"),
        (AMLODIPINE_BESYLATE,), "", DRUG_SUBSTANCE, "US", "api",
        ("Amlodipine Besylate API", "Amlodipine Besilate", "암로디핀베실산염 원료", "암로디핀 베실산염", "111470-99-6"),
        "USPNF_M3570_06_01", USP_AMLODIPINE_BESYLATE,
        (MethodReference(ASSAY, None, Localized("암로디핀베실산염 무수물 기준 97.0–102.0%", "97.0–102.0% amlodipine besylate on the anhydrous basis"),
                         Localized("미국 원료 각조 공개 정의 · 염형·수화상태 별도 확인", "US drug-substance public definition · verify salt and hydration form"),
                         USP_AMLODIPINE_BESYLATE),),
        applicability=Localized("베실산염 원료의 공개 정의입니다. 암로디핀 유리염기·다른 염·S-암로디핀의 규격으로 대체하지 않습니다. 상세 시험법과 현행 완전 각조는 미확인입니다.",
                                "Public definition for the besylate substance. Not a substitute for free-base, other salts or S-amlodipine specifications. Detailed procedures and the current full monograph are unconfirmed."),
    ),
    ProductReference(
        "us-amlodipine-besylate-tablets-usp", Localized("암로디핀베실산염 정 · USP–NF", "Amlodipine Besylate Tablets · USP–NF"),
        (AMLODIPINE_BESYLATE,), "", TABLET, "US", "product",
        ("Amlodipine Besylate Tablets", "Amlodipine Tablets", "Amlodipine Besilate Tablets", "암로디핀정", "암로디핀베실산염정", "암로디핀 베실산염 정"),
        "USPNF_M3575_08_01", USP_AMLODIPINE_TABLETS,
        (MethodReference(ASSAY, None, Localized("암로디핀 유리염기 표시량 기준 90.0–110.0%", "90.0–110.0% of the labeled amount of amlodipine free base"),
                         Localized("미국 단일 정제 각조 공개 정의 · 브랜드 승인규격 아님", "US single-active tablet public definition · not a brand's approved specification"),
                         USP_AMLODIPINE_TABLETS),),
        applicability=Localized("베실산염으로 공급되는 암로디핀의 표시량 기준입니다. 염 원료 칭량량과 구분합니다. 상세 시험법·국내 승인규격은 미확인입니다.",
                                "The label claim is amlodipine supplied as besylate, distinct from salt mass weighed. Detailed procedures and local approved specifications are unconfirmed."),
        route=ORAL, reference_type="compendial",
    ),
    *(ProductReference(
        f"us-norvasc-019787-{strength.replace('.', '-')}", Localized("노바스크", "Norvasc"), (AMLODIPINE_BESYLATE,),
        f"EQ {strength}MG BASE", TABLET, "US", "product", ("노바스크정", "노바스크 정"), "NDA 019787", FDA_NORVASC,
        applicability=Localized("FDA 미국 품목 식별 정보입니다. 표시량은 암로디핀 유리염기 등가량이며 베실산염 칭량량이 아닙니다. 국내 동일명 품목의 허가나 출하 시험규격을 확인한 자료가 아닙니다.",
                                "US FDA identity. Strength is the amlodipine free-base equivalent, not besylate mass. This does not establish Korean product approval or release specifications."),
        route=ORAL, marketing_status=(Localized("처방의약품 · 2026-12-14 조회", "Prescription · accessed 2026-12-14"),),
    ) for strength in ("2.5", "5", "10")),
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
    *_archived_us_tablets(
        "us-twynsta-022401", Localized("트윈스타", "Twynsta"), (AMLODIPINE_BESYLATE, TELMISARTAN),
        ("트윈스타정", "트윈스타 정"), "022401",
        (("001", "EQ 5MG BASE;40MG"), ("002", "EQ 10MG BASE;40MG"),
         ("003", "EQ 5MG BASE;80MG"), ("004", "EQ 10MG BASE;80MG")),
    ),
    *_archived_us_tablets(
        "us-micardis", Localized("미카르디스", "Micardis"), (TELMISARTAN,),
        ("미카르디스정", "미카르디스 정"), "020850", (("001", "40MG"), ("002", "80MG"), ("003", "20MG")),
    ),
    ProductReference(
        "us-widaplik-219423", Localized("위다플릭", "Widaplik"), (TELMISARTAN, AMLODIPINE, INDAPAMIDE),
        "", TABLET, "US", "product", ("GMRx2",), "NDA 219423", US_WIDAPLIK,
        applicability=Localized("최초 FDA 라벨로 미국 3제 복합제를 식별했습니다. 현재 시판 상태와 품목별 시험규격은 별도 확인이 필요합니다.",
                                "The initial FDA label identifies the US triple combination. Current marketing status and product-specific analytical specifications require separate confirmation."),
        route=ORAL,
    ),
    ProductReference(
        "us-acetaminophen-api-usp", Localized("아세트아미노펜 원료 · USP–NF", "Acetaminophen drug substance · USP–NF"),
        (ACETAMINOPHEN,), "", DRUG_SUBSTANCE, "US", "api", ("Paracetamol", "파라세타몰", "103-90-2"), "",
        USP_ACETAMINOPHEN,
        (MethodReference(
            ASSAY, None, Localized("건조물 기준 98.0–102.0%", "98.0–102.0% on the dried basis"),
            Localized("미국 공정서 공개 정의", "Published US compendial definition"), USP_ACETAMINOPHEN,
        ),),
    ),
    ProductReference(
        "us-tylenol-extra-strength-50580-937",
        Localized("타이레놀 엑스트라 스트렝스", "Tylenol Extra Strength"),
        (ACETAMINOPHEN,), "500 mg", Localized("필름코팅정", "Film-coated tablet"), "US", "product",
        ("Tylenol", "타이레놀"), "NDC 50580-937", TYLENOL_LABEL, route=ORAL,
        applicability=Localized(
            "미국 라벨의 포장업체는 Kenvue Brands LLC입니다. 완제 시험방법과 허용기준은 이 라벨에서 미확인입니다.",
            "The US label lists Kenvue Brands LLC as packager. Finished product methods and criteria are unconfirmed in this label.",
        ),
    ),
    ProductReference(
        "kr-tylenol-500-202106092", Localized("타이레놀정500밀리그람(아세트아미노펜)", "Tylenol Tablet 500 mg"),
        (ACETAMINOPHEN,), "500 mg", Localized("필름코팅정", "Film-coated tablet"), "KR", "product",
        ("타이레놀", "타이레놀정", "타이레놀 정", "Tylenol"), "202106092", KR_TYLENOL_LABEL,
        applicability=Localized(
            "식약처 품목정보의 500 mg 필름코팅정입니다. 이 품목의 승인 기시법·출하규격은 해당 페이지에서 미확인입니다.",
            "The MFDS identity describes a 500 mg film-coated tablet. Its approved analytical procedure and release specification are unconfirmed on this page."),
        route=ORAL,
    ),
    ProductReference(
        "us-acetaminophen-tablets-usp", Localized("아세트아미노펜 정 · USP–NF 일반 각조", "Acetaminophen Tablets · USP–NF general monograph"),
        (ACETAMINOPHEN,), "", TABLET, "US", "product", ("Acetaminophen Tablets", "Paracetamol Tablets", "아세트아미노펜정", "파라세타몰정"),
        "USPNF_M200_05_01", USP_ACETAMINOPHEN_TABLETS,
        (MethodReference(ASSAY, None, Localized("표시량 기준 90.0–110.0%", "90.0–110.0% of label claim"),
                         Localized("미국 정제 일반 각조 공개 정의 · 브랜드 승인규격 아님", "US tablet monograph public definition · not a brand's approved specification"),
                         USP_ACETAMINOPHEN_TABLETS),),
        applicability=Localized(
            "공개 정의에서 함량 기준만 확인했습니다. 상세 시험법·현행 완전 각조와 국내 품목 적용성은 별도 확인합니다. 서방정·현탁액·산제에는 연결하지 않습니다.",
            "Only the assay criterion is available in the public definition. Confirm the detailed procedure, current full monograph and local product applicability. Not linked to extended-release tablets, suspensions or powders."),
        route=ORAL, reference_type="compendial",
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
    return normalize("NFKC", value).casefold().replace("밀리그램", "mg").replace("밀리그람", "mg").replace("μg", "mcg").strip()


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


def _matches_terms(query: tuple[str, ...], terms: set[str]) -> bool:
    return all(term in terms or (len(term) > 1 and term.isalpha() and
                                any(candidate.startswith(term) for candidate in terms))
               for term in query)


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
        if not _matches_terms(query_terms, terms):
            continue
        exact_name = any(normalized_query == _normalized(value) for value in names)
        exact_ingredient = any(normalized_query == _normalized(value) for value in ingredients)
        results.append((0 if exact_name else 1 if exact_ingredient else 2, record))
    return tuple(record for _, record in sorted(results, key=lambda result: result[0]))


@dataclass(frozen=True)
class IngredientMatch:
    name: Localized
    references: tuple[ProductReference, ...]
    products: tuple[ProductReference, ...]


def search_ingredients(
    query: str, catalog: Iterable[ProductReference], *, from_product: bool,
) -> dict[str, IngredientMatch]:
    """Return individual ingredients, with source scope kept at the record level."""
    catalog = tuple(catalog)
    query_terms = _terms(query)
    raw_sources: dict[str, list[ProductReference]] = {}
    for record in catalog:
        if record.kind == "api" and len(record.ingredients) == 1:
            raw_sources.setdefault(_normalized(record.ingredients[0].en), []).append(record)

    labels: dict[str, Localized] = {}
    products: dict[str, list[ProductReference]] = {}
    for record in search_references(query, catalog):
        if from_product:
            if record.kind != "product":
                continue
            product_fields = (
                record.name.ko, record.name.en, *record.aliases, record.identifier, record.product_number,
                record.strength, record.dosage_form.ko, record.dosage_form.en,
                _MARKET_ALIASES.get(record.jurisdiction, record.jurisdiction),
            )
            if not _matches_terms(query_terms, set(_terms(" ".join(product_fields)))):
                continue
        for item in record.ingredients:
            if not from_product and record.kind != "api":
                if not _matches_terms(query_terms, set(_terms(f"{item.ko} {item.en}"))):
                    continue
            key = _normalized(item.en)
            if key not in labels or labels[key].en == labels[key].ko:
                labels[key] = item
            if record.kind == "product":
                products.setdefault(key, []).append(record)

    return {
        key: IngredientMatch(
            raw_sources[key][0].ingredients[0] if key in raw_sources else label,
            tuple(raw_sources.get(key, ())), tuple(products.get(key, ())),
        )
        for key, label in labels.items()
    }


def related_ingredient_references(
    query: str, matches: tuple[ProductReference, ...], catalog: Iterable[ProductReference],
) -> tuple[ProductReference, ...]:
    """Find separate raw-material sources for a matched product name or application."""
    query_terms = _terms(query)
    direct_keys = {record.key for record in matches}
    ingredients = set()
    for record in matches:
        if record.kind != "product":
            continue
        labels = (*record.aliases, record.name.ko, record.name.en, record.identifier)
        if any(
            name_terms and all(any(
                query_term == term or (len(query_term) > 1 and query_term.isalpha() and term.startswith(query_term))
                for query_term in query_terms
            ) for term in name_terms)
            for name_terms in map(_terms, labels)
        ):
            ingredients.update(_normalized(value) for item in record.ingredients for value in (item.ko, item.en))
    if not ingredients:
        return ()
    return tuple(
        record for record in catalog
        if record.key not in direct_keys and record.kind == "api"
        and any(_normalized(value) in ingredients for item in record.ingredients for value in (item.ko, item.en))
    )


# These are documentary cross-references, not chemical-name normalization.
# Twynsta's cited product sources identify amlodipine as besylate while the
# USP combination definition expresses its claim as amlodipine and lists the
# besylate reference standard. Keep the separate API's salt/basis visible.
_BESYLATE_API = "us-amlodipine-besylate-api-usp"
_TWYNSTA_KEYS = frozenset(("kr-twynsta-40-5", "eu-twynsta", "us-twynsta-022401",
                           "us-twynsta-022401-002", "us-twynsta-022401-003", "us-twynsta-022401-004"))
_BESYLATE_SOURCE_KEYS = _TWYNSTA_KEYS | frozenset(("us-telmisartan-amlodipine-tablets-usp",))


def cited_api_form_references(
    matches: Iterable[ProductReference], catalog: Iterable[ProductReference],
) -> tuple[ProductReference, ...]:
    """Compare a separately cited salt API after the caller audits the source.

    No imported identity, arbitrary amlodipine-containing product, other salt,
    stereoisomer or third-active combination receives this relationship.
    The caller must restrict ``matches`` to its unchanged audited records.
    It does not assert a brand specification or supply a salt-to-base factor.
    """
    if not any(record.key in _BESYLATE_SOURCE_KEYS for record in matches):
        return ()
    return tuple(record for record in catalog if record.key == _BESYLATE_API and record.kind == "api")


def related_compendial_references(
    matches: Iterable[ProductReference], catalog: Iterable[ProductReference],
) -> tuple[ProductReference, ...]:
    """Offer a separate tablet monograph, never a brand's approved method.

    Ingredient sets must agree exactly. Modified-release and non-tablet forms
    cannot borrow a conventional tablet reference. This is read-only discovery;
    a user must explicitly open the monograph as its own review subject.
    """
    matches = tuple(matches)
    direct_keys = {record.key for record in matches}

    def tablet(record):
        text = _normalized(f"{record.name.en} {record.name.ko} {record.dosage_form.en} {record.dosage_form.ko}")
        excluded = ("extended", "modified", "delayed", "sustained", "서방", "장용", "suspension", "현탁", "powder", "산제", "chewable", "츄어블", "구강붕해", "orally disintegrating")
        return "tablet" in _normalized(record.dosage_form.en) and not any(token in text for token in excluded)

    products = [record for record in matches if record.kind == "product" and record.reference_type != "compendial" and tablet(record)]
    ingredient_sets = {frozenset(_normalized(item.en) for item in record.ingredients) for record in products}
    # FDA lists the actual besylate salt; the combination monograph expresses
    # the same two label-claim moieties. Only the unchanged cited Twynsta
    # records have this cross-reference. Never strip salt words generically.
    audited = {record.key: record for record in STARTER_CATALOG}
    if any(record.key in _TWYNSTA_KEYS and audited.get(record.key) == record for record in products):
        ingredient_sets.add(frozenset((_normalized(TELMISARTAN.en), _normalized(AMLODIPINE.en))))
        ingredient_sets.add(frozenset((_normalized(TELMISARTAN.en), _normalized(AMLODIPINE_BESYLATE.en))))
    return tuple(record for record in catalog if record.key not in direct_keys and record.reference_type == "compendial"
                 and tablet(record) and frozenset(_normalized(item.en) for item in record.ingredients) in ingredient_sets)
