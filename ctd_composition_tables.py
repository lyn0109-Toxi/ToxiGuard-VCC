"""Read sparse Excel formulation matrices without inferring ingredient roles."""
from copy import deepcopy
from hashlib import sha256
import re

_COMPONENT = re.compile(r"^(?:components?|ingredients?|성분명?|원료명|배합성분)$", re.I)
_STRENGTH = re.compile(r"^\d+(?:\.\d+)?\s*(?:mg|mcg|µg|μg|g|mL)(?:\s*/\s*\d*\s*(?:mL|L))?$", re.I)
_UNIT = re.compile(r"^(?:mg|mcg|µg|μg|g|mL)\s*/\s*(?:T|tab(?:let)?s?|caps?(?:ules?)?|unit|정|캡슐|개)$", re.I)
_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
_TOTAL = re.compile(r"^(?:total(?: weight)?|sum|합계|총량|소계|합)$", re.I)


def _cells(source):
    ref = source.get("source_ref", {})
    cells = ref.get("cells", [])
    values = source.get("text", "").split("\t")
    if ref.get("format") != "xlsx" or source.get("truncated") or source.get("complete") is False or len(cells) != len(values):
        return {}
    if not all(isinstance(cell, str) and re.fullmatch(r"[A-Z]+[1-9]\d*", cell) for cell in cells):
        return {}
    return {re.sub(r"\d+$", "", cell): (value.strip(), cell) for cell, value in zip(cells, values)}


def extract_composition_matrices(sections):
    """Each amount retains its strength column, cell, explicit unit and status.

    A component header plus at least two strength columns and a separate
    per-unit row are required. Unknown functions remain blank. Formula caches
    are labelled and never represented as confirmed formulation amounts.
    """
    result, seen = [], set()
    for section in sections:
        if section.get("kind") == "toc" or section.get("evidence_status") in {"toc_only", "heading_only", "cross_reference_only"}:
            continue
        header = None
        for source in section.get("source_units", []):
            ref = source.get("source_ref", {})
            cells = _cells(source)
            row = ref.get("row")
            namespace = (ref.get("sheet"), ref.get("part"))
            if not cells or not isinstance(row, int):
                continue
            component = [col for col, (value, _) in cells.items() if _COMPONENT.fullmatch(value)]
            strengths = {col: pair for col, pair in cells.items() if _STRENGTH.fullmatch(pair[0])}
            if len(component) == 1 and len(strengths) >= 2:
                process = next((col for col,(value,_) in cells.items() if re.fullmatch(r"manufacturing process|process|제조공정|공정",value,re.I)),None)
                header = {"component": component[0], "strengths": strengths, "units": {}, "row": row,
                          "last": row, "namespace": namespace, "source": source,"process":process}
                continue
            if not header or namespace != header["namespace"] or row - header["last"] > 4:
                header = None
                continue
            header["last"] = row
            if row <= header["row"] + 2:
                for col in header["strengths"]:
                    if col in cells and _UNIT.fullmatch(cells[col][0]):
                        header["units"][col] = (cells[col][0], cells[col][1])
            name = cells.get(header["component"], ("", ""))[0]
            if not name or _TOTAL.fullmatch(name) or len(name) > 120 or any(mark in name for mark in ("<", ">", "\n")):
                continue
            for col, (strength, strength_cell) in header["strengths"].items():
                value, cell = cells.get(col, ("", ""))
                if col not in header["units"] or not _NUMBER.fullmatch(value):
                    continue
                unit, unit_cell = header["units"][col]
                token = (section.get("document_id"), namespace, cell)
                if token in seen:
                    continue
                seen.add(token)
                formula = cell in ref.get("formula_cells", [])
                source_ref = deepcopy(ref)
                source_ref["cell"] = cell
                result.append({"id": "composition_matrix_" + sha256(repr(token).encode()).hexdigest()[:20],
                               "component": name, "amount": value + " " + unit, "function": "",
                               "strength": strength, "amount_basis": "per_unit", "amount_unit": unit,
                               "composition_context": "manufacturing_formula" if header['process'] else "formulation_matrix",
                               "process_as_stated": cells.get(header['process'],('', ''))[0] if header['process'] else '',
                               "amount_raw": value, "record_kind": "composition_matrix",
                               "evidence_status": "formula_cache" if formula else "source_amount",
                               "document_id": section.get("document_id", ""), "document_name": section.get("document_name", ""),
                               "section_id": section.get("id", ""), "section_code": section.get("code", ""),
                               "location": source.get("location", ""), "source_ref": source_ref,
                               "header_evidence": {"source_ref": deepcopy(header["source"].get("source_ref", {})),
                                                   "component_cell": cells[header["component"]][1],
                                                   "strength_cell": strength_cell, "unit_cell": unit_cell},
                               "excerpt": source.get("text", "")})
                if len(result) >= 500:
                    return result
    return result
