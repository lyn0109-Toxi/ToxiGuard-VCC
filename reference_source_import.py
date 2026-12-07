"""Load official medicine lists as product identities with source links."""

from dataclasses import replace
import json
from pathlib import Path
import re
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import urlopen

from fda_product_import import MAX_UPLOAD_BYTES, parse_fda_products
from fda_reference_catalog import FDA_PRODUCT_ARCHIVE, Localized, ProductReference, ReferenceSource, search_references

FDA_FILE_URL = "https://www.fda.gov/media/89850/download?attachment="
EMA_FILE_URL = "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"
EMA_DATA_URL = "https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format"

FDA_SEARCH_API = "https://api.fda.gov/drug/drugsfda.json"
FDA_APPLICATION_URL = "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo="
FDA_RESPONSE_LIMIT = 4 * 1024**2


def _read_file(url: str) -> bytes:
    with urlopen(url, timeout=12) as response:
        data = response.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The medicine file exceeds the size limit.")
    return data


def load_fda_catalog() -> tuple[ProductReference, ...]:
    return parse_fda_products(_read_file(FDA_FILE_URL), official_download=True)


def _text(row: dict, key: str) -> str:
    value = row.get(key)
    return value.strip() if isinstance(value, str) else ""


def parse_ema_catalog(data: bytes) -> tuple[ProductReference, ...]:
    """Read the EMA human medicine page feed at authorisation level."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The EMA medicine file exceeds the size limit.")
    rows = json.loads(data)
    if isinstance(rows, dict):
        rows = rows.get("data")
    if not isinstance(rows, list):
        raise ValueError("The EMA medicine file has an unexpected structure.")
    records = {}
    for row in rows:
        if not isinstance(row, dict) or _text(row, "category").casefold() != "human":
            continue
        name = _text(row, "name_of_medicine")
        identifier = _text(row, "ema_product_number")
        url = _text(row, "medicine_url")
        parsed = urlsplit(url)
        if not (name and identifier and parsed.scheme == "https"
                and parsed.netloc == "www.ema.europa.eu" and "/medicines/human/" in parsed.path):
            continue
        active = _text(row, "active_substance")
        inn = _text(row, "international_non_proprietary_name_common_name")
        if not (active or inn):
            continue
        ingredients = tuple(Localized(part, part) for item in re.split(r"[;\n]", active or inn)
                            if (part := item.strip()))
        if not ingredients:
            continue
        status = _text(row, "medicine_status")
        key = f"ema-medicine-{identifier}"
        records[key] = ProductReference(
            key=key, name=Localized(name, name), ingredients=ingredients, strength="",
            dosage_form=Localized("EMA 허가 단위", "EMA authorisation entry"),
            jurisdiction="EU", kind="product", aliases=(inn,) if inn else (),
            identifier=identifier,
            identity_source=ReferenceSource(
                Localized("EMA 의약품 페이지 · 공개 심사자료", "EMA medicine page and public assessment documents"),
                url, identifier, version=_text(row, "last_updated_date"),
            ),
            marketing_status=(Localized(status, status),) if status else (),
            applicability=Localized(
                "함량·제형별 품목 정보는 EMA 원문을 확인하세요.",
                "See the EMA source for individual strengths and pharmaceutical forms.",
            ),
        )
    if not records:
        raise ValueError("The EMA file contains no identifiable human medicines.")
    return tuple(records.values())


def load_ema_catalog() -> tuple[ProductReference, ...]:
    return parse_ema_catalog(_read_file(EMA_FILE_URL))


def load_fda_archive() -> tuple[ProductReference, ...]:
    """Load the unchanged FDA Products and Applications tables from July 2019."""
    data = Path(__file__).resolve().parent / "data" / "drugsatfda-2019-07-02.zip"
    return parse_fda_products(data.read_bytes(), official_download=True)


def search_fda_archive(
    query: str, catalog: tuple[ProductReference, ...],
) -> tuple[ProductReference, ...]:
    source_title = Localized("FDA 품목 목록 보관본", "Archived FDA product list")
    scope = Localized(
        "2019년 FDA 품목 보관본입니다. 현재 허가·시판 상태와 품목별 시험규격은 원문에서 확인하세요.",
        "FDA product archive from 2019. Check current authorisation, marketing status, and specifications in the applicable source.",
    )
    return tuple(
        replace(record, key=record.key.replace("fda-upload-", "fda-archive-", 1),
                identity_source=replace(record.identity_source, title=source_title, url=FDA_PRODUCT_ARCHIVE,
                                        version="2019-07-02"),
                applicability=scope)
        for record in search_references(query, catalog)[:60]
    )


_FDA_DOSE = r"\d+(?:\.\d+)?(?:\s*(?:mcg|mg|g|ml|iu|units?))?"
_FDA_TRAILING_STRENGTH = re.compile(rf"\s+{_FDA_DOSE}(?:\s*[/+;]\s*{_FDA_DOSE})*\s*$", re.I)


def _fda_name_queries(query: str) -> tuple[str, ...]:
    # Preserve the exact phrase for numbered names and try the name without
    # trailing strengths, which are separate fields in Drugs@FDA.
    terms = dict.fromkeys((query, _FDA_TRAILING_STRENGTH.sub("", query).strip()))
    return tuple(term.replace("\\", "\\\\").replace('"', '\\"') for term in terms if term)


def _fda_api_records(payload: dict) -> tuple[ProductReference, ...]:
    applications = payload.get("results")
    if not isinstance(applications, list):
        raise ValueError("The Drugs@FDA response has an unexpected format.")
    metadata = payload.get("meta")
    updated = _text(metadata, "last_updated") if isinstance(metadata, dict) else ""
    records = {}
    for application in applications:
        if not isinstance(application, dict):
            continue
        identifier = _text(application, "application_number").upper()
        number = re.fullmatch(r"(?:NDA|ANDA|BLA)([0-9]{6})", identifier)
        products = application.get("products")
        if not (number and isinstance(products, list)):
            continue
        for product in products:
            if not isinstance(product, dict):
                continue
            name = _text(product, "brand_name")
            product_no = _text(product, "product_number")
            active = product.get("active_ingredients")
            if not (name and re.fullmatch(r"[0-9]{3}", product_no) and isinstance(active, list)):
                continue
            ingredients, strengths = [], []
            for item in active:
                if isinstance(item, dict) and (ingredient := _text(item, "name")):
                    ingredients.append(Localized(ingredient, ingredient))
                    strengths.append(_text(item, "strength"))
            if not ingredients:
                continue
            form = _text(product, "dosage_form")
            route = _text(product, "route")
            status = _text(product, "marketing_status")
            key = f"drugsfda-{identifier}-{product_no}"
            records[key] = ProductReference(
                key=key, name=Localized(name, name), ingredients=tuple(ingredients),
                strength="; ".join(strengths) if all(strengths) else "",
                dosage_form=Localized(form, form), jurisdiction="US", kind="product",
                aliases=(identifier, number[1], f"{number[1]}-{product_no}"),
                identifier=identifier, product_number=product_no,
                identity_source=ReferenceSource(
                    Localized("FDA · 의약품 허가·공개 심사자료", "FDA · Drug approval and public review records"),
                    f"{FDA_APPLICATION_URL}{number[1]}", identifier, version=updated,
                ),
                marketing_status=(Localized(status, status),) if status else (),
                route=Localized(route, route) if route else None,
                applicability=Localized(
                    "FDA 품목 식별 정보입니다. 시험방법과 허용기준은 품목별 근거 원문에서 확인하세요.",
                    "FDA product identity. Confirm testing procedures and acceptance criteria in the applicable product documents.",
                ),
            )
    return tuple(records.values())


def search_fda_products(query: str) -> tuple[ProductReference, ...]:
    """Find public FDA product identities by ingredient, product name or application."""
    query = query.strip()
    if not query:
        return ()
    app_no = re.fullmatch(r"(?:(NDA|ANDA|BLA)\s*)?([0-9]{6})", query, flags=re.I)
    if app_no:
        types = (app_no[1].upper(),) if app_no[1] else ("NDA", "ANDA", "BLA")
        clauses = [f'application_number:"{kind}{app_no[2]}"' for kind in types]
    else:
        clauses = [
            f'{field}:"{term}"'
            for term in _fda_name_queries(query)
            for field in ("products.active_ingredients.name", "products.brand_name")
        ]
    url = f"{FDA_SEARCH_API}?{urlencode({'search': ' OR '.join(clauses), 'limit': 25})}"
    try:
        with urlopen(url, timeout=5) as response:
            data = response.read(FDA_RESPONSE_LIMIT + 1)
    except HTTPError as exc:
        if exc.code == 404:
            with exc:
                payload = json.loads(exc.read(4096))
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict) and error.get("code") == "NOT_FOUND":
                return ()
        raise
    if len(data) > FDA_RESPONSE_LIMIT:
        raise ValueError("The Drugs@FDA response exceeds the size limit.")
    payload = json.loads(data)
    if not isinstance(payload, dict):
        raise ValueError("The Drugs@FDA response is invalid.")
    return search_references(query, _fda_api_records(payload))
