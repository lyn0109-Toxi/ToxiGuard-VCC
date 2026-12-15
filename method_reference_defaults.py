"""Scoped source defaults; documentary references never approve a method or batch.

The shared reference catalog remains the source of product identities and method
text. Small audited supplements add units/bases and public USP definitions.
All seed operations return a copy, fill only untouched fields, and retain
per-field provenance. No preparation, dose, experimental result or approval is
invented. Public definition previews are identified as previews, not a current
complete monograph or a local product's approved release specification.
"""
from __future__ import annotations

from copy import deepcopy
import re
from unicodedata import normalize
from typing import Any

from analytical_intake import Q6A_URL
from analytical_workspace import CATALOG, blank_test, refresh_reviews, select_tests
from fda_reference_catalog import (
    AMLODIPINE, ASSAY, Localized, MethodReference, ProductReference, ReferenceSource,
    STARTER_CATALOG, TABLET, TELMISARTAN, cited_api_form_references,
)
from dp_method_sources import ADDITIONAL_DP_REFERENCES, ADDITIONAL_DP_AUDITS
from who_dp_source import WHO_DP_REFERENCES, WHO_DP_AUDITS

MARKER_KEY = "reference_default_markers"
TEST_KEYS = {"identification": "identity", "assay": "assay", "relatedsubstances": "related_substances",
             "degradationproducts": "related_substances", "lossondrying": "water", "dissolution": "dissolution",
             "dosageunituniformity": "uniformity", "appearance": "appearance", "disintegration": "disintegration",
             "microbiologicalquality": "microbiology"}


def _t(lang: str, ko: str, en: str) -> str:
    return ko if lang == "ko" else en


def _norm(value: Any) -> str:
    return re.sub(r"[\s·()\-–]+", "", normalize("NFC", str(value or "")).casefold())


def _dose_name(value: Any) -> str:
    return _norm(value).replace("밀리그램", "").replace("밀리그람", "").replace("mg", "")


def _market(value: Any) -> str:
    token = _norm(value)
    for market, aliases in {"KR": ("kr", "한국", "대한민국", "korea", "southkorea", "republicofkorea"),
                            "US": ("us", "usa", "미국", "unitedstates"), "EU": ("eu", "유럽", "europeanunion")}.items():
        if token in aliases:
            return market
    return str(value or "").strip()


def _form(value: Any) -> str:
    token = _norm(value)
    if token in {"", "unknown", "미확인"}:
        return ""
    if token in {"oralsolid", "tablet", "tablets", "정제", "이중정", "필름코팅정", "bilayertablet", "filmcoatedtablet"}:
        return "oral_solid"
    if token in {"api", "drugsubstance", "원료의약품"}:
        return "api"
    return token


USP_TABLETS = ReferenceSource(
    Localized("USP–NF 텔미사르탄 정 각조 공개 정의", "USP–NF Telmisartan Tablets public definition"),
    "https://doi.usp.org/USPNF/USPNF_M80815_07_01.html", "USPNF_M80815_07_01",
    Localized("DEFINITION 공개 미리보기", "DEFINITION public preview"), "2023 (cited edition)",
)
USP_COMBINATION = ReferenceSource(
    Localized("USP–NF 텔미사르탄·암로디핀 정 각조 공개 정의", "USP–NF Telmisartan and Amlodipine Tablets public definition"),
    "https://doi.usp.org/USPNF/USPNF_M5502_07_01.html", "USPNF_M5502_07_01",
    Localized("DEFINITION 공개 미리보기", "DEFINITION public preview"), "2020 (cited edition)",
)
SUPPLEMENTS = (
    ProductReference("us-telmisartan-tablets-usp", Localized("텔미사르탄 정 · USP–NF", "Telmisartan Tablets · USP–NF"),
                     (TELMISARTAN,), "", TABLET, "US", "product", ("Telmisartan Tablets", "텔미사르탄정"), "", USP_TABLETS,
                     (MethodReference(ASSAY, None, Localized("표시량 기준 90.0–110.0%", "90.0–110.0% of label claim"),
                                      Localized("미국 정제 각조 공개 정의", "US tablet monograph public definition"), USP_TABLETS),), reference_type="compendial"),
    ProductReference("us-telmisartan-amlodipine-tablets-usp", Localized("텔미사르탄·암로디핀 정 · USP–NF", "Telmisartan and Amlodipine Tablets · USP–NF"),
                     (TELMISARTAN, AMLODIPINE), "", TABLET, "US", "product",
                     ("Telmisartan and Amlodipine Tablets", "텔미사르탄암로디핀정"), "", USP_COMBINATION,
                     (MethodReference(ASSAY, None, Localized("텔미사르탄·암로디핀 각각 표시량 기준 90.0–110.0% (암로디핀은 유리염기 기준)", "Each of telmisartan and amlodipine: 90.0–110.0% of label claim (amlodipine as free base)"),
                                      Localized("미국 복합정 각조 공개 정의", "US combination-tablet monograph public definition"), USP_COMBINATION),), reference_type="compendial"),
)
SUPPLEMENTS = (*SUPPLEMENTS, *ADDITIONAL_DP_REFERENCES, *WHO_DP_REFERENCES)

# Audited document facts. These do not establish applicability to a supplier,
# batch, laboratory or an approved product. Historical dissolution test variants
# are deliberately excluded from automatic defaults.
AUDITS = {
    "kr-telmisartan-api": {"edition": "MFDS 2026-44 (2026-06-29)", "basis": {"assay": "dried_basis", "related_substances": "monograph_external_reference_ratio", "water": "loss_on_drying_mass_fraction"},
        "criteria": {"assay": [{"analyte": "telmisartan", "lower": 98.0, "upper": 101.0, "unit": "%", "basis": "dried_basis"}],
                     "water": [{"analyte": "loss_on_drying", "upper": 1.5, "unit": "%", "basis": "loss_on_drying_mass_fraction"}],
                     "related_substances": [{"analyte": "total_related_substances", "upper": 1.0, "unit": "%", "basis": "monograph_external_reference_ratio"},
                                            {"analyte": "disregard_threshold", "upper": 0.05, "unit": "%", "basis": "monograph_external_reference_ratio"}]},
        "sst": {"related_substances": ("분리도 ≥3.0; 유연물질 II 대칭계수 0.9–1.5; 표준액 6회 주입 RSD ≤5.0%. 방법 정밀성 검증과 별도.",
                                         "Resolution ≥3.0; related substance II symmetry 0.9–1.5; six standard injections RSD ≤5.0%. Separate from method-precision validation.")}},
    "us-telmisartan-api-usp": {"edition": "2020 (cited edition; public definition preview)", "basis": {"assay": "dried_basis"},
        "criteria": {"assay": [{"analyte": "telmisartan", "lower": 98.0, "upper": 102.0, "unit": "%", "basis": "dried_basis"}]}},
    "us-amlodipine-besylate-api-usp": {"edition": "2023 (cited edition; public definition preview)", "basis": {"assay": "anhydrous_basis"},
        "criteria": {"assay": [{"analyte": "amlodipine_besylate", "lower": 97.0, "upper": 102.0, "unit": "%", "basis": "anhydrous_basis"}]}},
    "us-amlodipine-besylate-tablets-usp": {"edition": "2020 (cited edition; public definition preview)", "basis": {"assay": "amlodipine_free_base_label_claim"},
        "criteria": {"assay": [{"analyte": "amlodipine", "lower": 90.0, "upper": 110.0, "unit": "%", "basis": "amlodipine_free_base_label_claim"}]}},
    "us-acetaminophen-api-usp": {"edition": "2022 (cited edition; public definition preview)", "basis": {"assay": "dried_basis"},
        "criteria": {"assay": [{"analyte": "acetaminophen", "lower": 98.0, "upper": 102.0, "unit": "%", "basis": "dried_basis"}]}},
    "us-acetaminophen-tablets-usp": {"edition": "2021 (cited edition; public definition preview)", "basis": {"assay": "label_claim"},
        "criteria": {"assay": [{"analyte": "acetaminophen", "lower": 90.0, "upper": 110.0, "unit": "%", "basis": "label_claim"}]}},
    "us-telmisartan-tablets-usp": {"basis": {"assay": "label_claim"}, "criteria": {"assay": [{"analyte": "telmisartan", "lower": 90.0, "upper": 110.0, "unit": "%", "basis": "label_claim"}]}},
    "us-telmisartan-amlodipine-tablets-usp": {"basis": {"assay": "label_claim_per_active"}, "criteria": {"assay": [
        {"analyte": "telmisartan", "lower": 90.0, "upper": 110.0, "unit": "%", "basis": "label_claim_per_active"},
        {"analyte": "amlodipine", "lower": 90.0, "upper": 110.0, "unit": "%", "basis": "amlodipine_free_base_label_claim"}]}},
}
AUDITS.update(ADDITIONAL_DP_AUDITS)
AUDITS.update(WHO_DP_AUDITS)


def _context(subject: Any) -> dict:
    if isinstance(subject, str):
        return {"material_type": "api", "name": subject, "api_name": subject, "market": "", "dosage_form": ""}
    if isinstance(subject, dict):
        return deepcopy(subject)
    if hasattr(subject, "context"):
        context = dict(subject.context)
        if getattr(subject, "kind", "") == "finished_product":
            context["dosage_form"] = getattr(subject, "form", "")
        return context
    raise ValueError("Use a guided plan, product context or exact lookup term")


def _names(record: ProductReference) -> set[str]:
    values = (record.name.en, record.name.ko, *record.aliases)
    if record.kind == "api":
        values += tuple(name for ingredient in record.ingredients for name in (ingredient.en, ingredient.ko))
    result = {_dose_name(value) for value in values}
    if record.strength:
        strength = _dose_name(record.strength)
        result.update(_dose_name(value) + strength for value in values)
    return result


def _name_matches(context: dict, record: ProductReference, explicit: bool = False) -> bool:
    names = [context.get("name") or context.get("product_name") or context.get("chemical_name")]
    if record.kind == "api" and context.get("api_name"):
        names.append(context["api_name"])
    names = [name for name in names if name]
    if not names or any(_dose_name(name) not in _names(record) for name in names):
        return False
    # A brand without an exact strength does not identify a fixed-strength item.
    if record.kind == "product" and record.strength and not explicit:
        return any(re.search(r"\d", str(name)) for name in names) or _dose_name(context.get("reference_strength")) == _dose_name(record.strength)
    return True


def _source(source: ReferenceSource, record: ProductReference, lang: str) -> dict:
    audit = AUDITS.get(record.key, {})
    preview = "doi.usp.org" in source.url
    return {"source": source.title.text(lang), "source_url": source.url, "version": audit.get("edition", source.version),
            "edition": audit.get("edition", source.version), "location": source.locator.text(lang) if source.locator else "",
            "identifier": source.identifier, "status": "source_verified" if record.methods and record in (*STARTER_CATALOG, *SUPPLEMENTS) else "identity_only",
            "applicability": "pending", "preview_only": preview, "historical": bool(audit.get("historical")),
            "source_note": audit.get("source_note" if lang == "ko" else "source_note_en", audit.get("source_note", "")),
            "applicability_note": _t(lang, "해당 공급원·배치·시험실의 승인 규격과 적용성을 별도로 확인합니다. 공개 미리보기는 현행 완전 각조 확인을 대신하지 않습니다." if preview else "해당 공급원·배치·시험실의 승인 규격, 시행 시점 및 적용성을 별도로 확인합니다.",
                                     "Confirm the approved specification and applicability for the supplier, batch and laboratory. A public preview does not establish the current complete monograph." if preview else "Confirm the approved specification, effective date and applicability for the supplier, batch and laboratory.")}


def _reference(record: ProductReference, lang: str) -> dict:
    tests = {}
    # Live product identities and caller-created MethodReference objects are not
    # evidence that an arbitrary numeric limit was verified for this catalog.
    trusted = record in (*STARTER_CATALOG, *SUPPLEMENTS)
    for method in record.methods if trusted else ():
        key = TEST_KEYS.get(_norm(method.test.en))
        if not key:
            continue
        source = _source(method.source, record, lang)
        audit = AUDITS.get(record.key, {})
        criteria = deepcopy(audit.get("criteria", {}).get(key, []))
        source_text = f"{source['source']} [{source['identifier']}]\n{source['source_url']}"
        fields = {"source": source_text, "version": source["version"], "location": source["location"], "scope": method.scope.text(lang),
                  "specification": method.criterion.text(lang) if method.criterion else "", "procedure": method.method.text(lang) if method.method else ""}
        if key in audit.get("sst", {}):
            fields["sst"] = audit["sst"][key][0 if lang == "ko" else 1]
        units = {entry.get("unit") for entry in criteria if entry.get("unit")}
        unit = audit.get("unit", {}).get(key) or (next(iter(units)) if len(units) == 1 else "")
        tests[key] = {"fields": fields, "criteria": criteria, "unit": unit, "basis": audit.get("basis", {}).get(key, "unknown"),
                      "status": "source_verified", "applicability": "pending", "provenance": [source]}
    return {"id": record.key, "name": record.name.text(lang), "material_type": "api" if record.kind == "api" else "finished_product",
            "market": record.jurisdiction, "form": record.dosage_form.text(lang), "strength": record.strength, "tests": tests,
            "provenance": [_source(record.identity_source, record, lang)], "status": "source_verified" if tests else "identity_only"}


def _related(context: dict, catalog: tuple[ProductReference, ...]) -> tuple[ProductReference, ...]:
    # Read-only discovery may show all strengths for an exact brand alias. The
    # independent primary matcher still requires the strength before seeding.
    exact = [record for record in catalog if _name_matches(context, record, explicit=True)]
    ingredient_sets = {frozenset(_norm(ingredient.en) for ingredient in record.ingredients) for record in exact if record.ingredients}
    ingredient_names = set().union(*ingredient_sets) if ingredient_sets else set()
    if not ingredient_names:
        return ()
    related = [record for record in catalog if record.ingredients and
               (frozenset(_norm(ingredient.en) for ingredient in record.ingredients) in ingredient_sets
                if record.kind == "product" else
                len(record.ingredients) == 1 and _norm(record.ingredients[0].en) in ingredient_names)]
    trusted = [record for record in exact if record in (*STARTER_CATALOG, *SUPPLEMENTS)]
    for record in cited_api_form_references(trusted, catalog):
        if record not in related:
            related.append(record)
    selected = [record for record in related if record.methods or record in exact or record.jurisdiction == "KR"]
    if not any(record.kind == "product" for record in selected):
        selected += [record for record in related if record.kind == "product"][:1]
    return tuple(selected)


def _resolve(context: dict, catalog: tuple[ProductReference, ...], lang: str, explicit_record: ProductReference | None = None) -> dict:
    kind = context.get("material_type", "api")
    if kind == "product":
        kind = "finished_product"
    market = _market(context.get("market"))
    related = _related(context, catalog)
    expected_kind = "api" if kind == "api" else "product" if kind == "finished_product" else ""
    explicit_key = context.get("reference_key", "")
    matches = [record for record in catalog if record.kind == expected_kind and _name_matches(context, record, explicit=explicit_key == record.key)
               and (not explicit_key or record.key == explicit_key) and (not market or record.jurisdiction == market)]
    record = explicit_record or (matches[0] if len(matches) == 1 and market else None)
    issues = []
    if not market:
        issues.append("market_required")
    if record:
        if record.kind != expected_kind or not _name_matches(context, record, explicit=bool(explicit_key)):
            issues.append("subject_or_material_type_mismatch")
        if market and record.jurisdiction != market:
            issues.append("market_mismatch")
        form = _form(context.get("dosage_form")) if kind == "finished_product" else _form(context.get("form"))
        if kind == "finished_product" and not form:
            issues.append("dosage_form_required")
        elif kind == "finished_product" and form != _form(record.dosage_form.en):
            issues.append("dosage_form_mismatch")
        elif kind == "api" and form not in {"", "api"}:
            issues.append("substance_form_requires_review")
    elif related:
        issues.append("exact_reference_not_selected")
    else:
        issues.append("no_exact_source_match")
    result = _reference(record, lang) if record else {"id": "unresolved", "name": str(context.get("name", "")), "material_type": kind, "market": market, "tests": {}, "provenance": [], "status": "unmatched"}
    result.update({"context": deepcopy(context), "seed_allowed": bool(record and not issues), "scope_issues": issues,
                   "references": [_reference(item, lang) for item in related], "lang": lang, "applicability": "pending"})
    if issues:
        result["status"] = "scope_incomplete" if related else "unmatched"
    return result


def resolve_catalog(subject: Any, lang: str = "ko") -> dict:
    """Resolve a guided plan/product; a bare lookup string is comparison-only."""
    if lang not in {"ko", "en"}:
        raise ValueError("Language must be ko or en")
    return _resolve(_context(subject), (*STARTER_CATALOG, *SUPPLEMENTS), lang)


def profile_from_reference(record: ProductReference, lang: str = "ko") -> dict:
    """Use an explicitly selected source record without crossing API/DP scope."""
    if not isinstance(record, ProductReference) or lang not in {"ko", "en"}:
        raise ValueError("Select a valid product reference and language")
    context = {"reference_key": record.key, "material_type": "api" if record.kind == "api" else "finished_product",
               "name": record.name.text(lang), "api_name": record.ingredients[0].en if record.kind == "api" and record.ingredients else "",
               "market": record.jurisdiction, "dosage_form": record.dosage_form.text(lang), "reference_strength": record.strength}
    catalog = tuple({item.key: item for item in (*STARTER_CATALOG, *SUPPLEMENTS, record)}.values())
    return _resolve(context, catalog, lang, explicit_record=record)


def comparison_rows(profile: dict, lang: str = "ko") -> list[dict[str, str]]:
    """Pair API and finished-product references without equating their limits."""
    references = profile.get("references", [])
    keys = list(dict.fromkeys(key for reference in references for key in reference["tests"]))
    if references and "assay" not in keys:
        keys.append("assay")
    rows = []
    for key in keys:
        cells = {"api": [], "finished_product": []}
        citations = []
        for reference in references:
            display_name = reference["name"] + (" · " + reference["strength"] if reference["strength"] else "")
            method = reference["tests"].get(key)
            if method:
                criterion = method["fields"].get("specification") or _t(lang, "수치 기준 미확인", "Numeric criterion unconfirmed")
                cells[reference["material_type"]].append(f"{display_name} [{reference['market']}]\n{criterion}\n{method['unit'] or '—'} · {method['basis']}")
                sources = method["provenance"]
            elif reference["material_type"] == "finished_product":
                cells["finished_product"].append(f"{display_name} [{reference['market']}]\n" + _t(lang, "해당 품목의 기준·방법 미확인", "Product criterion and procedure unconfirmed"))
                sources = reference["provenance"]
            else:
                continue
            for source in sources:
                citation = f"{source['source']} · {source['edition'] or _t(lang, '판본 미확인', 'Edition unconfirmed')} · {source['location']}\n{source['source_url']}"
                if citation not in citations:
                    citations.append(citation)
        rows.append({_t(lang, "시험", "Test"): CATALOG[key][1 if lang == "ko" else 0],
                     _t(lang, "원료 API", "Drug substance / API"): "\n\n".join(cells["api"]) or _t(lang, "확인된 기준 없음", "No verified criterion"),
                     _t(lang, "완제", "Finished drug product"): "\n\n".join(cells["finished_product"]) or _t(lang, "확인된 기준 없음", "No verified criterion"),
                     _t(lang, "근거·판본·위치", "Sources, editions and locations"): "\n\n".join(citations),
                     _t(lang, "적용 상태", "Applicability"): _t(lang, "문서 근거와 실제 품목 적용성은 별도 · 승인 규격 대조 대기", "Documentary evidence is separate from actual product applicability · approved specification comparison pending")})
    return rows


def _draft(key: str, lang: str) -> dict:
    title = CATALOG[key][1 if lang == "ko" else 0]
    return {"purpose": _t(lang, f"해당 제품·원료에서 {title} 시험의 목적과 필요성을 검토합니다.", f"Review the purpose and need for {title.lower()} for this specific material or product."),
            "verification_plan": _t(lang, "제품·원료, 승인 규격, 시료·시험실 범위와 적용 가이드라인을 먼저 확인합니다. ICH Q6A는 화학물질 신약의 규격 설정 참고이며, 생물학적·특수 제제의 개별 기준을 대신하지 않습니다.",
                                      "First confirm the material/product, approved specification, sample/laboratory scope and applicable guidance. ICH Q6A is a planning reference for chemical new drugs; it does not replace modality-specific or biological specifications.")}


def seed_defaults(state: dict, key: str, profile: dict, lang: str = "ko") -> dict:
    """Return a copy with untouched fields seeded once; never overwrite an edit.

    Assign the return value to persist it. A marker is also retained for already
    populated fields, so deleting a value later does not silently restore it.
    Sample/reference preparations, product quantities and applicability/review
    states are never defaulted. Per-field provenance does not overwrite a user's
    existing provenance. Non-numeric Q6A planning text is explicitly a proposal.
    """
    if key not in CATALOG or lang not in {"ko", "en"}:
        raise ValueError("Select a supported test and language")
    result = deepcopy(state)
    if key not in result["tests"]:
        select_tests(result, [*result["selected"], key])
    record = result["tests"][key]
    product = result.get("product", {})
    has_subject = any(product.get(field) for field in ("name", "api_name", "reference_key"))
    actual_profile = resolve_catalog(product, lang) if has_subject else profile
    workspace_matches = not has_subject or (actual_profile.get("seed_allowed") and actual_profile.get("id") == profile.get("id"))
    context = actual_profile.get("context", {})
    current_scope = {"material_type": actual_profile.get("material_type", ""), "market": _market(context.get("market")),
                     "reference_id": actual_profile.get("id", "unresolved"),
                     "name": "" if actual_profile.get("id") not in {None, "unresolved"} else _dose_name(context.get("name") or context.get("api_name")),
                     "form": _form(context.get("dosage_form")) if actual_profile.get("material_type") == "finished_product" else _form(context.get("form"))}
    method = profile.get("tests", {}).get(key) if profile.get("seed_allowed") and workspace_matches else None
    fields = _draft(key, lang)
    if method:
        fields.update({field: value for field, value in method["fields"].items() if value != ""})
    markers = record.setdefault(MARKER_KEY, {})
    origins = record.setdefault("input_sources", [])
    owned = {origin.get("field") for origin in origins}
    content = ("specification", "procedure", "preparation", "sst")
    mixed_existing = any(record.get(field) not in (None, "") and record.get(field) != fields.get(field) for field in content)
    changed = False
    source_seeded = False
    for field, value in fields.items():
        if field in markers:
            continue
        current = record.get(field)
        blocked = current not in (None, "") or field in owned or (mixed_existing and field in {"source", "version", "location", "scope"})
        markers[field] = {"profile_id": profile.get("id", "unresolved"), "action": "preserved_existing" if blocked else "seeded"}
        if blocked:
            continue
        record[field] = value
        generated = field in {"purpose", "verification_plan"}
        source = {"source": "ICH Q6A · scope-dependent planning", "source_url": Q6A_URL, "version": "ICH Q6A", "location": "Specifications; scope", "edition": "ICH Q6A", "status": "planning_only", "applicability": "pending"} if generated else method["provenance"][0]
        origins.append({"field": field, "value_kind": "proposal" if generated else "source_derived", "source": source["source"], "source_url": source["source_url"],
                        "version": source["version"], "edition": source["edition"], "location": source["location"], "status": source["status"], "applicability": "pending",
                        "unit": method["unit"] if method and not generated else "", "basis": method["basis"] if method and not generated else "scope_pending",
                        "basis_note": _t(lang, "출처 기반 참고값; 실제 품목 적용·실험 검증·QC 사용 승인은 별도입니다.", "Source-based reference; actual applicability, experimental verification and QC approval remain separate.")})
        changed = True
        source_seeded = source_seeded or not generated
    # A generic planning proposal is not evidence of an old numeric/source
    # context. Bind the context only when documentary fields are first seeded.
    if source_seeded and not record.get("reference_default_context"):
        record["reference_default_context"] = current_scope
    saved_scope = record.get("reference_default_context")
    has_source_values = any(origin.get("value_kind") == "source_derived" and record.get(origin.get("field")) not in (None, "") for origin in origins)
    scope_changed = bool(saved_scope and has_source_values and saved_scope != current_scope)
    record["reference_default_scope_changed"] = scope_changed
    record["reference_default_profile_mismatch"] = bool(profile.get("seed_allowed") and not workspace_matches)
    record["reference_default_scope_warning"] = _t(lang, "기본값을 채운 원래 대상·시장·제형과 현재 범위가 다릅니다. 보존된 값의 적용성을 다시 확인하세요.",
                                                      "The current subject, market or form differs from the original default context. Recheck the applicability of retained values.") if scope_changed else ""
    if record["reference_default_profile_mismatch"] and not scope_changed:
        record["reference_default_scope_warning"] = _t(lang, "선택한 출처와 현재 작업공간의 범위가 달라 출처 기본값을 채우지 않았습니다.",
                                                       "The selected source does not match the current workspace scope; source defaults were not applied.")
    if changed:
        refresh_reviews(result)
    return result
