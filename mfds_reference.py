"""Search MFDS Korean authorisation metadata from the public Service08 API."""

import json
import re
from urllib.error import HTTPError
from urllib.parse import unquote, urlencode
from urllib.request import urlopen

from fda_reference_catalog import Localized, ProductReference, ReferenceSource


MFDS_DATA_URL = "https://www.data.go.kr/data/15095677/openapi.do"
_MFDS_LIST_URL = "https://apis.data.go.kr/1471000/DrugPrdtPrmsnInfoService08/getDrugPrdtPrmsnInq08"
_MFDS_ITEM_URL = "https://nedrug.mfds.go.kr/pbp/CCBBB01/getItemDetail?itemSeq="
_RESULT_LIMIT = 30
_RESPONSE_LIMIT = 1024 * 1024
_TIMEOUT = 4
_SOURCE_TITLE = Localized("식약처 의약품 제품 허가정보", "MFDS drug product authorisation information")
_APPLICABILITY = Localized(
    "국내 품목 허가정보입니다. 함량·제형과 시험방법·판정기준은 별도 원문에서 확인하세요.",
    "Korean product authorisation information. Confirm strength, dosage form, test methods and acceptance criteria in their source documents.",
)


class MfdsLookupError(RuntimeError):
    """A failed or unrecognised response from the MFDS search service."""


def _request_rows(field: str, value: str, service_key: str) -> list:
    query = urlencode({
        "serviceKey": service_key, "type": "json", "pageNo": 1, "numOfRows": _RESULT_LIMIT, field: value,
    })
    try:
        with urlopen(f"{_MFDS_LIST_URL}?{query}", timeout=_TIMEOUT) as response:
            data = response.read(_RESPONSE_LIMIT + 1)
        if len(data) > _RESPONSE_LIMIT:
            raise MfdsLookupError("The MFDS response exceeded the supported size.")
        result = json.loads(data)
    except (OSError, ValueError) as error:
        if isinstance(error, HTTPError):
            error.close()
        raise MfdsLookupError("The MFDS search service did not return a usable response.") from None

    if not isinstance(result, dict):
        raise MfdsLookupError("The MFDS response did not contain a list of items.")
    if isinstance(result.get("response"), dict):
        result = result["response"]
    header = result.get("header")
    code = str(header.get("resultCode", "")) if isinstance(header, dict) else ""
    if code in {"03", "3"}:
        return []
    if code not in {"00", "0"}:
        raise MfdsLookupError("The MFDS search service did not accept the request.")

    body = result.get("body")
    rows = body.get("items") if isinstance(body, dict) else None
    if isinstance(rows, dict):
        rows = rows.get("item")
        if isinstance(rows, dict):
            rows = [rows]
    if isinstance(rows, list):
        return rows[:_RESULT_LIMIT]
    if isinstance(body, dict) and str(body.get("totalCount")) == "0":
        return []
    raise MfdsLookupError("The MFDS response did not contain a list of items.")


def _text(row: dict, field: str) -> str:
    value = row.get(field)
    return value.strip() if isinstance(value, str) else ""


def _product(row: dict) -> ProductReference | None:
    item_seq = _text(row, "ITEM_SEQ")
    if not item_seq and isinstance(row.get("ITEM_SEQ"), int):
        item_seq = str(row["ITEM_SEQ"])
    if not re.fullmatch(r"[0-9]{9}", item_seq):
        return None

    name_ko = _text(row, "ITEM_NAME")
    name_en = _text(row, "ITEM_ENG_NAME")
    names = dict.fromkeys(part.strip() for part in _text(row, "ITEM_INGR_NAME").split("/") if part.strip())
    if not (name_ko or name_en) or not names:
        return None

    identifier = item_seq
    company = _text(row, "ENTP_NAME")
    applicability = _APPLICABILITY
    if company:
        applicability = Localized(
            f"허가정보의 업체명은 {company}입니다. {_APPLICABILITY.ko}",
            f"The authorisation record lists {company} as the company. {_APPLICABILITY.en}",
        )
    status = _text(row, "CANCEL_NAME")
    return ProductReference(
        key=f"mfds-permit-{item_seq}",
        name=Localized(name_ko or name_en, name_en or name_ko),
        ingredients=tuple(Localized(name, name) for name in names),
        strength="",
        dosage_form=Localized("", ""),
        jurisdiction="KR",
        kind="product",
        aliases=(),
        identifier=identifier,
        identity_source=ReferenceSource(_SOURCE_TITLE, f"{_MFDS_ITEM_URL}{item_seq}", identifier),
        applicability=applicability,
        marketing_status=(Localized(status, status),) if status else (),
    )


def search_mfds_products(query: str, service_key: str) -> tuple[ProductReference, ...]:
    """Find identity candidates by Korean product name or English ingredient name."""
    query = query.strip()
    if not query:
        return ()
    if not service_key.strip():
        raise MfdsLookupError("The MFDS search service key is missing.")

    # The portal supplies encoded and decoded forms of the same key.
    service_key = unquote(service_key.strip())
    # The ingredient filter is case-sensitive. Preserve casing when the input
    # supplies it, and capitalise ordinary lowercase search terms.
    ingredient_query = query.title() if query.isascii() and query.islower() else query
    rows = _request_rows("item_name", query, service_key)
    rows += _request_rows("item_ingr_name", ingredient_query, service_key)

    products = {}
    for row in rows:
        if isinstance(row, dict) and (record := _product(row)) is not None:
            products.setdefault(record.key, record)
    return tuple(products.values())
