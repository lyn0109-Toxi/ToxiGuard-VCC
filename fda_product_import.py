"""Read product identity from an uploaded copy of the Drugs@FDA data files."""

from __future__ import annotations

import csv
from io import BytesIO, StringIO
from pathlib import PurePosixPath
import re
from stat import S_ISLNK
from typing import Iterator
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as ZlibError

from fda_reference_catalog import Localized, ProductReference, ReferenceSource


MAX_UPLOAD_BYTES = 32 * 1024 * 1024
MAX_TABLE_BYTES = 16 * 1024 * 1024
MAX_ROWS = 200_000
MAX_ARCHIVE_ENTRIES = 64
MAX_COLUMNS = 64
MAX_FIELD_LENGTH = 4096

_TABLES = {
    "products.txt": ("ApplNo", "ProductNo", "Form", "Strength", "DrugName", "ActiveIngredient"),
    "applications.txt": ("ApplNo", "ApplType"),
    "marketingstatus.txt": ("MarketingStatusID", "ApplNo", "ProductNo"),
    "marketingstatus_lookup.txt": ("MarketingStatusID", "MarketingStatusDescription"),
}
_CONTROL_CHARS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]")
_APPLICATION_NUMBER = re.compile(r"[0-9]{6}")
_PRODUCT_NUMBER = re.compile(r"[0-9]{3}")
_APPLICATION_TYPES = {"NDA", "ANDA", "BLA"}
_APPLICATION_OVERVIEW = "https://www.accessdata.fda.gov/scripts/cder/daf/index.cfm?event=overview.process&ApplNo="
_PRODUCT_SOURCE = Localized("업로드한 Drugs@FDA 제품 데이터", "Uploaded Drugs@FDA product data")
_STATUS_LABELS = {
    "Prescription": "처방의약품",
    "Over-the-counter": "일반의약품",
    "Discontinued": "판매 중단",
    "None (Tentative Approval)": "잠정 승인",
}


def _archive_tables(data: bytes) -> dict[str, bytes]:
    tables = {}
    try:
        with ZipFile(BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ARCHIVE_ENTRIES:
                raise ValueError("The archive contains too many entries.")
            for entry in entries:
                path = PurePosixPath(entry.filename)
                if (entry.orig_filename != entry.filename or path.is_absolute() or ".." in path.parts or "\\" in entry.filename
                        or ":" in entry.filename or S_ISLNK(entry.external_attr >> 16)):
                    raise ValueError("The archive contains an unsafe entry.")
                name = path.name.casefold()
                if entry.is_dir() or name not in _TABLES:
                    continue
                if name in tables:
                    raise ValueError("The archive contains duplicate data files.")
                if entry.file_size > MAX_TABLE_BYTES:
                    raise ValueError("A data file in the archive is too large.")
                if entry.flag_bits & 1 or entry.compress_type not in {ZIP_STORED, ZIP_DEFLATED}:
                    raise ValueError("An archived data file uses encryption or unsupported compression.")
                with archive.open(entry) as stream:
                    contents = stream.read(MAX_TABLE_BYTES + 1)
                if len(contents) > MAX_TABLE_BYTES:
                    raise ValueError("A data file in the archive is too large.")
                tables[name] = contents
    except (BadZipFile, EOFError, OSError, ZlibError) as exc:
        raise ValueError("The Drugs@FDA ZIP archive is invalid.") from exc
    return tables


def _rows(data: bytes, table: str) -> Iterator[dict[str, str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        try:
            text = data.decode("cp1252")
        except UnicodeDecodeError as exc:
            raise ValueError("A Drugs@FDA data file has unsupported text encoding.") from exc
    if _CONTROL_CHARS.search(text):
        raise ValueError("A Drugs@FDA data file contains invalid text.")

    reader = csv.reader(StringIO(text, newline=""), delimiter="\t", quoting=csv.QUOTE_NONE)
    try:
        headers = [value.strip() for value in next(reader, ())]
        if (len(headers) > MAX_COLUMNS or not all(headers) or not set(_TABLES[table]).issubset(headers)
                or len(headers) != len(set(headers))):
            raise ValueError("A Drugs@FDA data file has unexpected columns.")
        width = len(headers)
        for index, row in enumerate(reader, 1):
            if index > MAX_ROWS:
                raise ValueError("A Drugs@FDA data file has too many rows.")
            if not row:
                continue
            # Some historical FDA rows have an extra empty trailing column.
            if (len(row) < width or len(row) > MAX_COLUMNS or any(value.strip() for value in row[width:])
                    or any(len(value) > MAX_FIELD_LENGTH for value in row)):
                raise ValueError("A Drugs@FDA data row has unexpected columns.")
            yield {key: value.strip() for key, value in zip(headers, row)}
    except csv.Error as exc:
        raise ValueError("A Drugs@FDA data row could not be read.") from exc


def _identity(row: dict[str, str]) -> tuple[str, str]:
    application, product = row["ApplNo"], row["ProductNo"]
    if not _APPLICATION_NUMBER.fullmatch(application) or not _PRODUCT_NUMBER.fullmatch(product):
        raise ValueError("A Drugs@FDA application or product number is invalid.")
    return application, product


def _application_types(tables: dict[str, bytes]) -> dict[str, str]:
    name = "applications.txt"
    if name not in tables:
        return {}
    applications = {}
    for row in _rows(tables[name], name):
        application, kind = row["ApplNo"], row["ApplType"]
        if not _APPLICATION_NUMBER.fullmatch(application):
            raise ValueError("A Drugs@FDA application number is invalid.")
        if kind not in _APPLICATION_TYPES:
            continue
        if application in applications and applications[application] != kind:
            raise ValueError("The Drugs@FDA data have conflicting application types.")
        applications[application] = kind
    return applications


def _marketing_statuses(tables: dict[str, bytes]) -> dict[tuple[str, str], tuple[Localized, ...]]:
    names = ("marketingstatus.txt", "marketingstatus_lookup.txt")
    if not all(name in tables for name in names):
        return {}
    status_table, lookup_table = names
    labels = {}
    for row in _rows(tables[lookup_table], lookup_table):
        key, text = row["MarketingStatusID"], row["MarketingStatusDescription"]
        if key and text:
            if key in labels and labels[key].en != text:
                raise ValueError("The Drugs@FDA data have conflicting marketing status labels.")
            labels[key] = Localized(_STATUS_LABELS.get(text, text), text)
    statuses: dict[tuple[str, str], dict[str, Localized]] = {}
    for row in _rows(tables[status_table], status_table):
        identity = _identity(row)
        key = row["MarketingStatusID"]
        if key in labels:
            statuses.setdefault(identity, {})[key] = labels[key]
    return {identity: tuple(labels.values()) for identity, labels in statuses.items()}


def parse_fda_products(data: bytes, *, official_download: bool = False) -> tuple[ProductReference, ...]:
    """Parse an FDA data ZIP or standalone Products.txt as identity candidates."""
    if not data or len(data) > MAX_UPLOAD_BYTES:
        raise ValueError("The FDA product upload is empty or exceeds the size limit.")
    filename = "products.txt"
    if data.startswith(b"PK"):
        tables = _archive_tables(data)
    elif len(data) <= MAX_TABLE_BYTES:
        tables = {filename: data}
    else:
        raise ValueError("The standalone FDA product file exceeds the size limit.")
    if filename not in tables:
        raise ValueError("The FDA archive does not contain Products.txt.")

    application_types = _application_types(tables)
    marketing_statuses = _marketing_statuses(tables)
    source_title = (Localized("FDA 공식 품목 데이터", "Official Drugs@FDA product data")
                    if official_download else _PRODUCT_SOURCE)
    products = {}
    for row in _rows(tables[filename], filename):
        application, product = identity = _identity(row)
        if identity in products:
            raise ValueError("The Drugs@FDA data contain duplicate product numbers for an application.")
        name = row["DrugName"]
        ingredients = tuple(Localized(item.strip(), item.strip()) for item in row["ActiveIngredient"].split(";") if item.strip())
        if not name or not ingredients:
            if official_download:
                continue
            raise ValueError("A Drugs@FDA product is missing its name or active ingredient.")

        form = row["Form"]
        route = ""
        if form.count(";") == 1:
            form, route = (part.strip() for part in form.split(";"))
        application_type = application_types.get(application, "")
        identifier = f"{application_type} {application}".strip()
        locator = Localized(f"Products.txt · 신청 {identifier} · 품목 {product}", f"Products.txt · application {identifier} · product {product}")
        products[identity] = ProductReference(
            key=f"fda-upload-{application}-{product}",
            name=Localized(name, name), ingredients=ingredients, strength=row["Strength"],
            dosage_form=Localized(form, form), jurisdiction="US", kind="product",
            aliases=(application, f"{application_type}{application}", f"{application}-{product}"),
            identifier=identifier,
            identity_source=ReferenceSource(title=source_title, url=f"{_APPLICATION_OVERVIEW}{application}",
                                            identifier=identifier, locator=locator),
            product_number=product, route=Localized(route, route) if route else None,
            marketing_status=marketing_statuses.get(identity, ()),
        )
    if not products:
        raise ValueError("Products.txt has no product records.")
    return tuple(products.values())
