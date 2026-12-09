"""Scope an initial method review without inferring a product or its acceptance criteria."""
from dataclasses import dataclass

Q6A_URL = "https://www.fda.gov/regulatory-information/search-fda-guidance-documents/q6a-specifications-test-procedures-and-acceptance-criteria-new-drug-substances-and-new-drug-products"

TYPES = ("api", "excipient", "starting_material", "finished_product")
FORMS = ("unknown", "oral_solid", "modified_release", "sterile", "other")
CORE = ("appearance", "identity", "assay", "related_substances")

# These are review candidates, not required tests or numeric acceptance criteria.
TEST_CRITERIA = {
    "appearance": ("Approved description and relevant attributes", "허용 성상 및 관찰 항목"),
    "identity": ("Specific identity response against the relevant standard", "해당 표준과 비교한 확인 판정"),
    "assay": ("Reporting basis, unit and accepted range", "보고 기준·단위·허용 범위"),
    "related_substances": ("Specified, unspecified and total limits where applicable", "해당 시 개별·미지정·총 불순물 한도"),
    "residual_solvents": ("Relevant solvents, limit basis and reporting units", "대상 용매·한도 기준·보고 단위"),
    "water": ("Method and limit for water or loss on drying", "수분 또는 건조감량의 시험법·한도"),
    "dissolution": ("Apparatus, media sequence, time points and acceptance criteria", "장치·매질 전환 순서·시간점·판정 기준"),
    "disintegration": ("Applicability, conditions and time limit", "적용 여부·시험 조건·허용 시간"),
    "uniformity": ("Applicable method and acceptance rule", "적용 시험법 및 판정 기준"),
    "sterility": ("Method suitability and acceptance criteria", "시험법 적합성과 판정 기준"),
    "endotoxin": ("Route-specific applicability, limit basis and units", "투여 경로별 적용 여부·한도 기준·단위"),
    "other": ("Material function, source and justified criteria", "원료의 기능·출처·기준 설정 근거"),
}

@dataclass(frozen=True)
class GuidedPlan:
    kind: str
    chemical_name: str
    product_name: str
    manufacturer: str
    form: str
    market: str
    candidates: tuple[str, ...]

    @property
    def identified(self) -> bool:
        # For a finished product, a company alone can't establish an individual product.
        return bool(self.product_name if self.kind == "finished_product" else self.chemical_name)

    @property
    def context(self) -> dict[str, str]:
        if self.kind == "finished_product":
            return {"material_type": self.kind, "name": self.product_name, "manufacturer": self.manufacturer,
                    "market": self.market, "dosage_form": "" if self.form == "unknown" else self.form}
        fields = {"material_type": self.kind, "name": self.chemical_name, "market": self.market}
        if self.kind == "api":
            fields["api_name"] = self.chemical_name
        return fields

def build_plan(kind: str, chemical_name: str = "", product_name: str = "",
               manufacturer: str = "", form: str = "unknown", market: str = "") -> GuidedPlan:
    if kind not in TYPES or form not in FORMS:
        raise ValueError("scope")
    chemical_name, product_name, manufacturer, market = (v.strip() for v in (chemical_name, product_name, manufacturer, market))
    if kind == "finished_product":
        if not (product_name or manufacturer):
            raise ValueError("product_or_manufacturer")
        chemical_name = ""
        tests = CORE + {
            "oral_solid": ("dissolution", "disintegration", "uniformity"),
            "modified_release": ("dissolution", "uniformity"),
            "sterile": ("sterility", "endotoxin"),
        }.get(form, ())
    else:
        if not chemical_name:
            raise ValueError("chemical_name")
        product_name = manufacturer = ""
        form = "unknown"
        tests = CORE + ("residual_solvents", "water") if kind == "api" else ("appearance", "identity", "water", "other")
    return GuidedPlan(kind, chemical_name, product_name, manufacturer, form, market, tests)


# Curated reading paths: source links are not approved specifications.
CASE_LINKS = {
    "kp": ("대한민국약전 · 식약처 고시 제2026-44호", "https://www.mfds.go.kr/brd/m_211/view.do?seq=14975"),
    "kp26_api": ("대한민국약전 별표 3 · 텔미사르탄 원료 (인쇄면 1166–1167)", "https://www.mfds.go.kr/brd/m_211/down.do?brd_id=data0005&data_tp=A&file_seq=7&seq=14975"),
    "tw_mfds": ("의약품안전나라 · 트윈스타정 40/5 품목 검색 (201005081)", "https://nedrug.mfds.go.kr/searchDrug?searchYn=true&itemName=%ED%8A%B8%EC%9C%88%EC%8A%A4%ED%83%80%EC%A0%95"),
    "tw_review": ("트윈스타 40/5 식약처 심사자료 · 약학정보원 보관본", "https://common.health.kr/shared/docs/healthkr/approval_result/%ED%8A%B8%EC%9C%88%EC%8A%A4%ED%83%8040%2C5%20.pdf"),
    "be": ("식약처 · 의약품동등성시험기준 개정고시 제2026-36호 (비교용출 검토)", "https://www.law.go.kr/LSW/admRulInfoP.do?admRulSeq=2100000278420"),
    "usp_api": ("USP–NF · Telmisartan 원료 각조 (보조 참고)", "https://doi.usp.org/USPNF/USPNF_M80812_05_01.html"),
    "usp_combo": ("USP–NF · Telmisartan and Amlodipine Tablets 복합제 각조 (보조 참고)", "https://doi.usp.org/USPNF/USPNF_M5502_07_01.html"),
    "q6a": ("ICH Q6A · 규격 설정 원칙", "https://ich.org/guidelines/q6a/"),
    "q14": ("ICH Q14 · 분석법 개발", "https://ich.org/guidelines/q14/"),
    "q2": ("ICH Q2(R2) · 분석법 밸리데이션", "https://ich.org/guidelines/q2/"),
}

def case_preview(plan: GuidedPlan) -> str | None:
    """Select only an explicitly scoped example, never by manufacturer alone."""
    norm = lambda value: "".join(c for c in value.casefold() if not c.isspace())
    if norm(plan.market) not in {"", "한국", "대한민국", "korea", "southkorea", "kr", "republicofkorea"}:
        return None
    if plan.kind == "api" and norm(plan.chemical_name) in {"telmisartan", "텔미사르탄"}:
        return "telmisartan"
    if plan.kind == "finished_product":
        name = norm(plan.product_name)
        if name in {"twynsta40/5", "twynsta40/5mg", "twinstar40/5", "twinstar40/5mg", "트윈스타정40/5", "트윈스타정40/5mg", "트윈스타정40/5밀리그램", "트윈스타40/5", "트윈스타40/5mg"} and plan.form in {"unknown", "oral_solid"}:
            return "twynsta_40_5"
        if name in {"twynsta", "twinstar", "트윈스타", "트윈스타정"}:
            return "twynsta_strength_needed"
    return None

def existing_conflicts(plan: GuidedPlan, workspace: dict) -> bool:
    """Do not relabel existing evidence as a different product or market."""
    product = workspace["product"]
    normalize = lambda v: " ".join(str(v or "").split()).casefold()
    has_records = bool(workspace["tests"] or workspace.get("product_sources") or
                       any(product.get(k) for k in ("name", "api_name", "manufacturer", "identifier", "batch")))
    if not has_records:
        return False
    old_name = product.get("name") or (product.get("api_name") if plan.kind == "api" else "")
    new_name = plan.product_name if plan.kind == "finished_product" else plan.chemical_name
    if product.get("material_type") != plan.kind or normalize(old_name) != normalize(new_name):
        return True
    return any(normalize(product.get(k)) and normalize(v) and normalize(product.get(k)) != normalize(v)
               for k, v in plan.context.items())
