"""Read public FDA DMF listings without treating them as quality specifications."""

import csv
from dataclasses import dataclass
from io import BytesIO, StringIO
import re

import pandas as pd

DMF_LIST = "https://www.fda.gov/drugs/drug-master-files-dmfs/list-drug-master-files-dmfs"
DMF_REFERENCE = "https://www.fda.gov/media/85138/download?attachment="
DMF_MAX_MB = 64

_HEADERS = {
    "number": {"dmf", "dmfnumber", "dmfno", "dmfnum", "appltypenumber"},
    "status": {"status", "activitystatus", "dmfstatus"},
    "type": {"type", "dmftype"},
    "holder": {"holder", "holdername", "dmfholder", "dmfholdername", "company", "companyname"},
    "subject": {"subject", "title", "dmfsubject", "dmftitle", "drugsubstance"},
}


@dataclass(frozen=True)
class DmfRecord:
    number: str
    holder: str
    subject: str
    status: str


def _number(value: str) -> str:
    match = re.fullmatch(r"(?:(?:DMF|MF)\s*#?\s*)?([0-9]{1,6})(?:\.0+)?", value.strip(), re.I)
    return match[1].zfill(6) if match else ""


def _read_rows(data: bytes):
    if not data or len(data) > DMF_MAX_MB * 1024**2:
        raise ValueError("Invalid DMF file size")
    if data.startswith((b"PK", bytes.fromhex("D0CF11E0A1B11AE1"))):
        frame = pd.read_excel(BytesIO(data), header=None, keep_default_na=False, dtype=str)
        yield from frame.itertuples(index=False, name=None)
    else:
        yield from csv.reader(StringIO(data.decode("utf-8-sig")))


def parse_dmf_file(data: bytes, *, reference_list: bool = False) -> dict[str, DmfRecord] | set[str]:
    rows = iter(_read_rows(data))
    required = {"number"} if reference_list else set(_HEADERS)
    for index, row in enumerate(rows):
        if index >= 40:
            break
        normalized = [re.sub(r"[^a-z0-9]", "", value.casefold()) for value in row]
        columns = {field: position for position, name in enumerate(normalized)
                   for field, aliases in _HEADERS.items() if name in aliases}
        if required <= columns.keys():
            break
    else:
        raise ValueError("Missing DMF headers")
    if not required <= columns.keys():
        raise ValueError("Missing DMF headers")
    if reference_list and {"type", "status"} <= columns.keys():
        raise ValueError("Use the separate FDA list of DMFs available for reference")
    records = {}
    for row in rows:
        values = {field: row[i].strip() if i < len(row) else "" for field, i in columns.items()}
        number = _number(values["number"])
        if not number:
            continue
        if reference_list:
            records[number] = None
        elif re.fullmatch(r"(?:type\s*)?(?:2(?:\.0+)?|ii)", values["type"], re.I):
            if values["holder"] and values["subject"]:
                records[number] = DmfRecord(number, values["holder"], values["subject"], values["status"].casefold())
    if not records:
        raise ValueError("No matching DMF records")
    return set(records) if reference_list else records


def search_dmfs(records, terms):
    """Match whole terms in the FDA title, or look up a DMF number."""
    queries = [set(re.findall(r"[^\W_]+", value.casefold())) for value in terms if value.strip()]
    numbers = {_number(value) for value in terms}
    for row in records:
        words = set(re.findall(r"[^\W_]+", row.subject.casefold()))
        if row.number in numbers or any(query and query <= words for query in queries):
            yield row
