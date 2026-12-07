"""Load official medicine lists as product identities with source links."""

import json
import re
from urllib.parse import urlsplit
from urllib.request import urlopen

from fda_product_import import MAX_UPLOAD_BYTES, parse_fda_products
from fda_reference_catalog import Localized, ProductReference, ReferenceSource

FDA_FILE_URL = "https://www.fda.gov/media/89850/download?attachment="
EMA_FILE_URL = "https://www.ema.europa.eu/en/documents/report/medicines-output-medicines_json-report_en.json"
EMA_DATA_URL = "https://www.ema.europa.eu/en/about-us/about-website/download-website-data-json-data-format"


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
