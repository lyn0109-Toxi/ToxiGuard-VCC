"""Conservative, source-linked final formulations in CTD P.2 PDF tables.

Development formulations are not marketed composition confirmations. A terminal
header may continue on the next page only when a repeated product/P.2 identity,
an explicit final-formulation caption and a complete headerless table agree.
This module performs no I/O and never derives amounts from batch inputs.
"""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from hashlib import sha256
import json
import re


_NUMBER = re.compile(r"^(?:\d+(?:\.\d*)?|\.\d+)$")
_IDENTITY = re.compile(r"^(?P<product>[^\n\t]{2,180})\t(?P<ctd>3\.2\.P\.2(?:_[A-Za-z0-9.]+)?)$", re.I)
_STRENGTH_FORM = re.compile(r"\d\s*(?:mg|mcg|[u\u00b5\u03bc]g|g)\b.*\b(?:tablets?|capsules?)\b", re.I)
_DEVELOPMENT = re.compile(r"^3\.2\.P\.2\s+Pharmaceutical\s+Development\b", re.I)
_CAPTION = re.compile(r"^Table\s+(?P<label>3\.2\.P\.2[.\d-]*)[.:]?\s+(?:The\s+)?final\s+(?:formulation|formula|composition)\s+of\s+[^\n]{2,180}$", re.I)
_AMOUNT = re.compile(r"^(?:amount|quantity)\s*\(\s*(?P<unit>mg|mcg|[u\u00b5\u03bc]g|g)\s*\)\s*/\s*(?P<basis>tablets?|capsules?)$", re.I)
_FLAT_HEADER = re.compile(r"^(?P<amount>(?:amount|quantity)\s*\(\s*(?:mg|mcg|[u\u00b5\u03bc]g|g)\s*\)\s*/\s*(?:tablets?|capsules?))\s+Content\s+Ratio\s*\(\s*%\s*\)\s+Function$", re.I)
_RATIO = re.compile(r"^Content\s+Ratio\s*\(\s*%\s*\)$", re.I)
_ROLE = re.compile(r"^(?:drug substance|active (?:ingredient|substance)|API|excipient|binder|disintegrant|lubricant|coating agent|filler|diluent|glidant|colorant|colourant|plasticizer|plasticiser|solubilizer|solubiliser|surfactant|preservative|antioxidant|buffer|vehicle|solvent)$", re.I)
_TOTAL = re.compile(r"^(?:total(?: weight)?|sum)$", re.I)
_NON_COMPONENT = re.compile(r"^(?:reference(?:\s+(?:drug|product|formula))?|test(?:\s+(?:drug|product|formula))?|formula\s*#?\s*\d+|time(?:\s*\([^)]*\))?)$", re.I)
_FOOTER = re.compile(r"^CTD[-\s]*Module\s+3\b", re.I)
_EXCLUDED = {"toc_only", "heading_only", "cross_reference_only"}


def _norm(value):
    return re.sub(r"\s+", " ", value).strip().casefold()


def _evidence(source, text=None):
    return {"text": source["text"] if text is None else text,
            "location": source.get("location", ""),
            "source_ref": deepcopy(source.get("source_ref", {}))}


def _complete(source):
    return (isinstance(source.get("text"), str) and not source.get("truncated")
            and not source.get("trailing_line_incomplete") and source.get("complete") is not False)


def _collect(sections):
    documents = defaultdict(list)
    seen = set()
    for section in sections[:2000]:
        if (not isinstance(section, dict) or section.get("kind") == "toc"
                or section.get("evidence_status") in _EXCLUDED):
            continue
        for source in section.get("source_units", []):
            ref = source.get("source_ref", {}) if isinstance(source, dict) else {}
            if not isinstance(ref, dict) or ref.get("format") != "pdf" or type(ref.get("page")) is not int or not _complete(source):
                continue
            token = (section.get("document_id"), json.dumps(ref, sort_keys=True), source["text"])
            if token in seen:
                continue
            seen.add(token)
            document = documents[section.get("document_id", "")]
            document.append({**source, "section": section, "_order": len(document)})
    return documents


def _page_identity(sources):
    identities, developments = [], []
    for source in sources:
        ref = source["source_ref"]
        box = ref.get("bbox", [])
        if len(box) != 4 or box[3] > 100:
            continue
        match = _IDENTITY.fullmatch(source["text"].strip())
        if match and _STRENGTH_FORM.search(match["product"]):
            identities.append((_norm(match["product"]), _norm(match["ctd"]), source))
        if _DEVELOPMENT.match(source["text"].strip()):
            developments.append(source)
    keys = {(product, ctd) for product, ctd, _ in identities}
    if len(keys) != 1 or len(developments) != 1:
        return None
    product, ctd = next(iter(keys))
    return {"key": (product, ctd, _norm(developments[0]["text"])),
            "identity": identities[0][2], "development": developments[0]}


def _running_table(rows):
    return (len(rows) <= 6 and any(_IDENTITY.fullmatch(row["text"].strip()) for row in rows)
            and all(len(row["source_ref"].get("bbox", [])) == 4
                    and row["source_ref"]["bbox"][3] <= 100 for row in rows))


def _regions(row):
    ref = row["source_ref"]
    cells, grid, boxes = row["text"].split("\t"), ref.get("grid_cells", []), ref.get("cell_bboxes", [])
    if len(cells) != 4 or len(grid) != 4 or len(boxes) != 4 or len(ref.get("cells", [])) != 4:
        return None
    regions, horizontal = [], []
    for cell, box in zip(grid, boxes):
        column, span = cell.get("column"), cell.get("span")
        if (type(column) is not int or type(span) is not int or column < 1 or span < 1
                or cell.get("vertical_merge") not in {None, ""} or not isinstance(box, list)
                or len(box) != 4 or not all(isinstance(x, (int, float)) for x in box)
                or box[0] >= box[2] or box[1] >= box[3]):
            return None
        regions.append((column, column + span))
        horizontal.append((box[0], box[2]))
    if any(left[1] != right[0] for left, right in zip(regions, regions[1:])):
        return None
    return regions, horizontal


def _same_regions(first, second):
    return (first is not None and second is not None and first[0] == second[0]
            and all(abs(x - y) <= 1 for a, b in zip(first[1], second[1]) for x, y in zip(a, b)))


def _structured_header(row):
    cells = [value.strip() for value in row["text"].split("\t")]
    if len(cells) != 4 or cells[0].casefold() not in {"", "component", "components", "ingredient", "ingredients"}:
        return None
    amount = _AMOUNT.fullmatch(cells[1])
    if not amount or not _RATIO.fullmatch(cells[2]) or cells[3].casefold() != "function" or not _regions(row):
        return None
    return {"unit": amount["unit"], "basis": amount["basis"], "source": row, "text": row["text"], "structured": True}


def _terminal_header(page_sources):
    """Require a final-table caption directly before the last layout header."""
    candidates = []
    for index, source in enumerate(page_sources):
        if source["source_ref"].get("table") is not None:
            continue
        lines = [line.strip() for line in source["text"].splitlines() if line.strip()]
        for number, line in enumerate(lines):
            match = _FLAT_HEADER.fullmatch(line)
            if not match or number == 0 or not _CAPTION.fullmatch(lines[number - 1]):
                continue
            if any(not _FOOTER.match(tail) for tail in lines[number + 1:]):
                continue
            if any(item["text"].strip() and not _FOOTER.match(item["text"].strip()) for item in page_sources[index + 1:]):
                continue
            amount = _AMOUNT.fullmatch(match["amount"])
            candidates.append({"unit": amount["unit"], "basis": amount["basis"], "source": source,
                               "text": line, "structured": False,
                               "caption": _evidence(source, lines[number - 1])})
    return candidates[0] if len(candidates) == 1 else None


def _validated_body(rows):
    """All rows and the explicit closing total must occupy the same four cells."""
    if not 3 <= len(rows) <= 100:
        return None
    first = _regions(rows[0])
    if first is None or [row["source_ref"].get("row") for row in rows] != list(range(rows[0]["source_ref"].get("row", 0), rows[0]["source_ref"].get("row", 0) + len(rows))):
        return None
    components = []
    for index, row in enumerate(rows):
        if not _same_regions(first, _regions(row)):
            return None
        name, amount, ratio, function = [cell.strip() for cell in row["text"].split("\t")]
        if not _NUMBER.fullmatch(amount) or not _NUMBER.fullmatch(ratio) or not 0 <= float(ratio) <= 100:
            return None
        if index == len(rows) - 1:
            if not _TOTAL.fullmatch(name) or float(ratio) != 100 or function:
                return None
            return components, row
        if (_TOTAL.fullmatch(name) or _NON_COMPONENT.fullmatch(name)
                or not 2 <= len(name) <= 160 or not re.search(r"[A-Za-z]", name)
                or not _ROLE.fullmatch(function)):
            return None
        components.append((row, name, amount, ratio, function))
    return None


def _make_records(header, rows, continuation=None):
    validated = _validated_body(rows)
    if not validated:
        return []
    components, total = validated
    result = []
    for row, component, amount, ratio, function in components:
        section, ref = row["section"], deepcopy(row["source_ref"])
        refs = ref["cells"]
        ref.update(component_cell=refs[0], amount_cell=refs[1], content_ratio_cell=refs[2], function_cell=refs[3])
        token = (section.get("document_id"), ref.get("page"), ref.get("table"), ref.get("row"))
        item = {"id": "development_composition_" + sha256(repr(token).encode()).hexdigest()[:20],
                "component": component, "amount": amount + " " + header["unit"] + "/" + header["basis"],
                "function": function, "amount_raw": amount, "amount_unit": header["unit"] + "/" + header["basis"],
                "amount_basis": "per_unit", "content_ratio_raw": ratio, "content_ratio_unit": "%",
                "composition_context": "development_final_formula", "record_kind": "development_composition",
                "evidence_status": "source_amount", "document_id": section.get("document_id", ""),
                "document_name": section.get("document_name", ""), "section_id": section.get("id", ""),
                "section_code": section.get("code", ""), "location": row.get("location", ""),
                "source_ref": ref, "excerpt": row["text"],
                "header_evidence": _evidence(header["source"], header["text"]),
                "development_context_evidence": deepcopy(header["caption"]),
                "formula_total_evidence": _evidence(total)}
        if continuation:
            item["page_continuation_evidence"] = deepcopy(continuation)
        if any(source.get("source_ref", {}).get("ocr") or source.get("source_ref", {}).get("verification") == "ocr_unverified"
               for source in (row, header["source"], total)):
            item.update(source_verification="ocr_unverified", verification_required=True,
                        verification_reason="OCR formulation requires source verification")
        result.append(item)
    return result


def extract_development_compositions(sections: list[dict]) -> list[dict]:
    """Extract explicit final P.2 per-unit formulas, retaining their development stage."""
    result = []
    for sources in _collect(sections).values():
        pages, tables = defaultdict(list), defaultdict(list)
        for source in sources:
            ref = source["source_ref"]
            pages[ref["page"]].append(source)
            if type(ref.get("table")) is int and type(ref.get("row")) is int:
                tables[(ref["page"], ref["table"])].append(source)
        for rows in tables.values():
            rows.sort(key=lambda source: source["source_ref"]["row"])
        for page, page_sources in pages.items():
            identity = _page_identity(page_sources)
            if not identity:
                continue
            page_tables = [(key, rows) for key, rows in tables.items() if key[0] == page and not _running_table(rows)]
            page_tables.sort(key=lambda pair: pair[1][0]["_order"])
            for _, rows in page_tables:
                header = _structured_header(rows[0])
                if not header:
                    continue
                prior = page_sources[:page_sources.index(rows[0])]
                captions = [(source, line.strip()) for source in prior[-2:] for line in source["text"].splitlines()
                            if _CAPTION.fullmatch(line.strip())]
                if len(captions) == 1:
                    header["caption"] = _evidence(captions[0][0], captions[0][1])
                    result.extend(_make_records(header, rows[1:]))
            header = _terminal_header(page_sources)
            next_identity = _page_identity(pages.get(page + 1, []))
            if not header or not next_identity or identity["key"] != next_identity["key"]:
                continue
            next_tables = [(key, rows) for key, rows in tables.items() if key[0] == page + 1 and not _running_table(rows)]
            next_tables.sort(key=lambda pair: pair[1][0]["_order"])
            if not next_tables or _structured_header(next_tables[0][1][0]):
                continue
            rows = next_tables[0][1]
            preceding = pages[page + 1][:pages[page + 1].index(rows[0])]
            if any(source["source_ref"].get("table") is None and source["text"].strip() for source in preceding):
                continue
            continuation = {
                "status": "adjacent_page_headerless_final_formula", "header_page": page, "data_page": page + 1,
                "identity_evidence": [_evidence(identity["identity"]), _evidence(next_identity["identity"])],
                "development_evidence": [_evidence(identity["development"]), _evidence(next_identity["development"])],
                "checks": ["same_document", "adjacent_pages", "matching_repeated_product_and_ctd_version",
                           "terminal_final_formula_caption_and_unit_header", "first_nonrunning_table_on_next_page",
                           "four_consistent_data_columns", "explicit_functions", "closing_total"],
                "header_geometry": "unavailable_for_layout_text_header"}
            result.extend(_make_records(header, rows, continuation))
            if len(result) >= 500:
                return result[:500]
    return result
