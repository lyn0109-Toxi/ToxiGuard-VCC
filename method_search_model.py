"""Read-only ingredient/product discovery with scoped analytical references.

Product identity, a general monograph and a brand's approved specification are
different evidence. This module only assembles a comparison; it never seeds an
analytical workspace or upgrades a live identity response to method evidence.
"""
from __future__ import annotations

from copy import deepcopy
from dataclasses import replace
from functools import lru_cache
from itertools import chain
import re
from unicodedata import normalize

from fda_reference_catalog import (
    STARTER_CATALOG, ProductReference, cited_api_form_references, related_compendial_references, related_ingredient_references,
    search_ingredients, search_references,
)
from method_reference_defaults import SUPPLEMENTS, profile_from_reference


_SUPPLEMENT_KEYS = frozenset(record.key for record in SUPPLEMENTS)
_AUDITED_RECORDS = {record.key: record for record in (*STARTER_CATALOG, *SUPPLEMENTS)}
_REFERENCE_FIELDS = ("id", "name", "material_type", "market", "form", "strength", "tests", "provenance", "status")
MAX_PRODUCT_INSPECTIONS = 200
MAX_IDENTITY_CANDIDATES = 50


def _name(value: str) -> str:
    return re.sub(r"[\s·()\-–]+", "", normalize("NFKC", str(value or "")).casefold())


def _active_aliases():
    aliases = {}
    for record in (*STARTER_CATALOG, *SUPPLEMENTS):
        for known in record.ingredients:
            for label in (known.ko, known.en):
                aliases.setdefault(_name(label), set()).add(_name(known.en))
    return {label: frozenset(values) for label, values in aliases.items()}


_ACTIVE_ALIASES = _active_aliases()


@lru_cache(maxsize=2048)
def _active_name(item) -> str:
    # MFDS identities may contain Korean in both language fields. Use only
    # exact bilingual names already paired in the audited local references;
    # this does not translate or remove chemical-form words.
    options = _ACTIVE_ALIASES.get(_name(item.en), frozenset()) | _ACTIVE_ALIASES.get(_name(item.ko), frozenset())
    return next(iter(options)) if len(options) == 1 else _name(item.en)


def _actives(record: ProductReference) -> frozenset[str]:
    # Do not strip salt, ester or hydrate terms. Different chemical forms need
    # their own cited identity instead of a substring-based conversion.
    return frozenset(_active_name(item) for item in record.ingredients if _active_name(item))


def _compendial(record: ProductReference) -> bool:
    return record.reference_type == "compendial" or record.key in _SUPPLEMENT_KEYS


def merged_method_catalog(catalog) -> tuple[ProductReference, ...]:
    """Retain caller identities while adding the existing audited supplements."""
    records = {record.key: record for record in catalog if isinstance(record, ProductReference)}
    for record in SUPPLEMENTS:
        records.setdefault(record.key, record)
    return tuple(records.values())


def _identity_match(query: str, record: ProductReference) -> bool:
    # Ingredient search also returns brands. Removing ingredient fields allows
    # a brand query to be distinguished without guessing from substrings.
    return bool(search_references(query, (replace(record, ingredients=()),)))


def _form(record: ProductReference) -> str:
    text = _name(record.dosage_form.en + " " + record.dosage_form.ko + " " + record.name.en + " " + record.name.ko)
    exclusions = ("extended", "modified", "delayed", "sustained", "prolonged", "서방", "장용", "이알", "suspension", "현탁", "powder", "산제", "chewable", "츄어블", "orallydisintegrating", "구강붕해")
    if any(token in text for token in exclusions):
        return "special:" + _name(record.dosage_form.en)
    if "tablet" in _name(record.dosage_form.en):
        return "conventional_tablet"
    return "other:" + _name(record.dosage_form.en)


def _reference(record: ProductReference, lang: str) -> dict | None:
    # The default reader accepts numeric facts only from its audited catalog.
    # A live/imported identity with arbitrary MethodReference values cannot
    # become a verified limit just because its ingredient matches.
    primary = profile_from_reference(record, lang)
    if not primary.get("tests"):
        return None
    return {key: deepcopy(primary[key]) for key in _REFERENCE_FIELDS}


def build_method_lookup(query, catalog, lang="ko", selected_product=None) -> dict:
    """Build a source-scoped overview, with no automatic workspace changes.

    ``selected_product`` is an identity candidate key, never a free-form product
    name. Invalid or stale selections produce no analytical references.
    ``profile.references`` contains only the selected records' primary facts;
    the default reader's broad related-reference list is deliberately not used.
    """
    if lang not in {"ko", "en"}:
        raise ValueError("Language must be ko or en")
    query = normalize("NFKC", str(query or "")).strip()
    catalog = merged_method_catalog(catalog)
    matched = list(search_references(query, catalog))
    matched_keys = {record.key for record in matched}
    product_pool = [record for record in matched if record.kind == "product" and not _compendial(record)]
    # Name-only candidate inspection is bounded separately from the existing
    # linear catalog search. Retain method-bearing matches first; do not create
    # thousands of formatted dropdown options from broad imported searches.
    identities = []
    inspected = 0
    inspection_order = chain((record for record in product_pool if record.methods),
                             (record for record in product_pool if not record.methods))
    for record in inspection_order:
        if inspected >= MAX_PRODUCT_INSPECTIONS or len(identities) >= MAX_IDENTITY_CANDIDATES:
            break
        inspected += 1
        if _identity_match(query, record):
            identities.append(record)
    partial = inspected < len(product_pool)
    by_key = {record.key: record for record in identities}
    invalid = selected_product is not None and selected_product not in by_key
    products = [by_key[selected_product]] if selected_product in by_key else identities
    selected = selected_product if selected_product in by_key else None

    # A chemical-name query uses the single API's active set. It must not take
    # the union of every combination product that happens to contain that API.
    api_matches = [record for record in matched if record.kind == "api"]
    direct_monographs = [record for record in matched if record.kind == "product" and _compendial(record)]
    ingredient_matches = search_ingredients(query, catalog, from_product=False) if matched and not products and not api_matches else {}
    labels = [record.ingredients for record in (products or api_matches)]
    if not labels and ingredient_matches:
        labels = [(match.name,) for match in ingredient_matches.values()]
    if not labels:
        labels = [record.ingredients for record in direct_monographs]
    groups = {frozenset(_active_name(item) for item in group if _active_name(item)) for group in labels}
    groups.discard(frozenset())
    active_names = frozenset(name for group in groups for name in group)
    related_api = related_ingredient_references(query, tuple(matched), catalog) if matched else ()
    # A cited brand/source can point to a separately named API salt without
    # treating a neutral ingredient name as that salt during exact seeding.
    source_records = [record for record in (products or direct_monographs)
                      if _actives(record) in groups and _AUDITED_RECORDS.get(record.key) == record]
    form_api_keys = {record.key for record in cited_api_form_references(source_records, catalog)}
    candidates = []
    if matched and not invalid:
        for record in (*catalog, *related_api):
            actives = _actives(record)
            if record.kind == "api" and len(actives) == 1 and (actives <= active_names or record.key in form_api_keys):
                candidates.append(record)
        # Existing compendial discovery enforces exact ingredient sets and
        # conventional-tablet compatibility for each product independently.
        product_monographs = related_compendial_references(products, catalog)
        permitted = {record.key for record in product_monographs}
        for record in catalog:
            if record.kind != "product" or (_actives(record) not in groups and record.key not in permitted):
                continue
            if _compendial(record):
                if products:
                    if record.key in permitted:
                        candidates.append(record)
                elif _form(record) == "conventional_tablet":
                    candidates.append(record)
            elif record.methods and record.key in matched_keys:
                # A direct public product assessment stays its own source. An
                # explicit different product selection does not inherit it.
                if selected is not None:
                    if record.key == selected:
                        candidates.append(record)
                elif not products or any(_form(record) == _form(product) for product in products):
                    candidates.append(record)
    # The downstream reader accepts only these same audited records. Filter
    # before calling it so imported fabricated methods cannot multiply costly
    # profile resolution work in a large catalog.
    unique = {record.key: record for record in candidates if record.methods and _AUDITED_RECORDS.get(record.key) == record}
    references = []
    linked = []
    # Prefer a cited general monograph over identity-only brand cards. Preserve
    # every source as a separate record rather than joining numeric limits.
    ordered = sorted(unique.values(), key=lambda record: (record.kind != "api", not _compendial(record)))
    for record in ordered:
        primary = _reference(record, lang)
        if primary is not None:
            linked.append(record)
            references.append(primary)
    ingredient_labels = {}
    for group in labels:
        for item in group:
            ingredient_labels.setdefault(_active_name(item), {"ko": item.ko, "en": item.en})
    issues = ["invalid_product_selection"] if invalid else []
    if not matched:
        issues.append("no_source_identity_match")
    elif products and not any(reference["material_type"] == "finished_product" for reference in references):
        issues.append("no_compatible_finished_product_method_reference")
    profile = {"id": "unresolved", "name": query, "material_type": "finished_product" if identities else "api",
               "market": "", "tests": {}, "provenance": [], "status": "comparison_only", "seed_allowed": False,
               "scope_issues": issues, "references": references, "lang": lang, "applicability": "pending"}
    return {"query": query, "matched": matched, "identity_candidates": identities, "selected_product": selected,
            "linked_references": linked, "profile": profile,
            "discovery_status": "partial_candidates" if partial else "complete_candidates",
            "matched_product_count": len(product_pool), "inspected_count": inspected,
            "candidate_limit": MAX_IDENTITY_CANDIDATES, "inspection_limit": MAX_PRODUCT_INSPECTIONS,
            "relationship": {"query_type": "product" if identities else "ingredient" if matched else "unknown",
                             "ingredients": list(ingredient_labels.values()), "selected_product": selected,
                             "products": [{"key": record.key, "name": record.name.text(lang), "market": record.jurisdiction,
                                           "form": record.dosage_form.text(lang), "strength": record.strength} for record in identities]}}
