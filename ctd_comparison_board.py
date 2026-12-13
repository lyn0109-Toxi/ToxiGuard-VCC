"""Compact API/product navigation without joining their specifications.

Rows are broad reading topics. Sharing a row never establishes the same test,
method, unit, criterion, version or applicability. Every catalogue entry and
member record remains separate, including sources whose entity is unassigned.
This module performs no I/O and never changes its inputs.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import re
import unicodedata

BUILD = "ctd-comparison-board-2026-12-12.1"

# The final bucket keeps unknown labels as separate child groups. Ten broad
# topics limit overview height without limiting the data a user can select.
FAMILIES = (
    ("identity", "확인", "Identity", r"identification|identity|확인(?:시험)?"),
    ("assay", "함량", "Assay", r"(?:(?:AS|SS|AS/S)\s*)?(?:assay|content|함량(?:시험)?|정량(?:법|시험)?)"),
    ("impurities", "순도·불순물", "Purity / impurities", r"(?:related\s+substances?|organic\s+impurities|impurities|purity|residual\s+solvents?|heavy\s+metals?|elemental\s+impurities|(?:총\s*|개개\s*|개별\s*)?유연\s*물질(?:의\s*합)?(?:\s*확인)?(?:시험)?|유연\s+[A-Z]|순도(?:시험)?|잔류\s*용매|중금속|원소\s*불순물)"),
    ("water", "수분·건조", "Water / drying", r"water(?:\s+content)?|moisture(?:\s+content)?|loss\s+on\s+drying|수분(?:함량|시험)?|건조\s*감량"),
    ("dissolution", "용출", "Dissolution", r"dissolution(?:\s+test)?|(?:비교\s*)?용출(?:시험)?"),
    ("uniformity", "균일성", "Uniformity", r"content\s+uniformity|uniformity\s+of\s+dosage\s+units|(?:dosage\s+unit\s+)?uniformity|함량\s*균일성(?:시험)?|제제\s*균일성(?:시험)?|질량\s*편차(?:시험)?"),
    ("microbial", "미생물·무균", "Microbial / sterility", r"microbial\s+(?:limits?|count)|bioburden|sterility|(?:bacterial\s+)?endotoxins?|미생물\s*한도(?:시험)?|무균(?:시험)?|(?:세균성\s*)?엔도톡신(?:시험)?"),
    ("physical", "물성", "Physical properties", r"appearance|description|pH(?:\s+measurement)?|viscosity|particle\s+size|particulate\s+matter|hardness|thickness|disintegration|residue\s+on\s+ignition|성상(?:시험)?|pH\s*측정(?:시험)?|점도|입도|불용성\s*(?:이물|미립자)(?:시험)?|경도|두께|붕해(?:시험)?|강열\s*잔분"),
    ("biological", "역가·활성", "Potency / activity", r"potency|biological\s+activity|bioactivity|역가(?:시험)?|생물학적\s*활성(?:시험)?"),
    ("other", "기타 시험", "Other tests", None),
)
_PATTERNS = {key: re.compile(r"^(?:" + expression + r")$", re.I)
             for key, _, _, expression in FAMILIES if expression is not None}
_FAMILY_LABELS = {key: (ko, en) for key, ko, en, _ in FAMILIES}
_PLANNED = frozenset({"planned", "planned_as_stated", "pending", "proposed", "not_performed", "not_conducted", "예정", "계획", "미실시"})
_CRITERION_FIELDS = ("criterion", "unit", "basis", "method", "analyte", "strand", "record_scope", "record_kind", "document_id", "document_name", "source_ref", "location")


def _present(value):
    return value is not None and str(value).strip() != ""


def _positive(value):
    return type(value) is int and value > 0


def _normal(value):
    return " ".join(unicodedata.normalize("NFC", str(value or "")).split()).casefold()


def _match_label(value):
    text = unicodedata.normalize("NFC", str(value or "")).strip()
    text = re.sub(r"^(?:\d{1,3}|[A-Za-z])[.)-]\s*", "", text)
    # The catalogue may add an explicit parent/child display separator. Match
    # only that parent for topic navigation; retain the full source label and
    # child analyte in every entry and its independent subgroup identifier.
    text = re.split(r"\s+·\s+", text, maxsplit=1)[0]
    # Parentheses may state a unit, analyte or method. Removing them only for
    # broad navigation does not change the exact label or criterion payload.
    text = re.sub(r"\([^()\n]{0,160}\)", " ", text)
    return " ".join(text.split()).strip(" :：.")


def test_family(label):
    """Return broad topic plus a distinct exact-label subgroup identifier."""
    matching = _match_label(label)
    family = next((key for key, expression in _PATTERNS.items() if expression.fullmatch(matching)), "other")
    normal = _normal(label)
    group = "test_" + sha256(normal.encode()).hexdigest()[:20]
    return {"family": family, "group_id": group, "normal_label": normal,
            "label": str(label) if _present(label) else ""}


def is_planned(record):
    """Explicit data states only; narrative wording never creates a result."""
    return any(_normal(record.get(key)) in _PLANNED
               for key in ("status", "study_status", "evidence_status", "record_kind", "claim_status"))


def verification_required(value):
    """Follow retained provenance, including OCR headers and merged contexts."""
    pending, seen = [(value, 0)], set()
    while pending:
        item, depth = pending.pop()
        if id(item) in seen:
            continue
        seen.add(id(item))
        if depth > 20:
            return True
        if isinstance(item, dict):
            if (item.get("ocr") is True or item.get("verification_required") is True
                    or str(item.get("text_mode", "")).startswith("ocr")
                    or any(item.get(key) in {"ocr_unverified", "unverified", "verification_required"}
                           for key in ("verification", "source_verification", "verification_status")
                           if isinstance(item.get(key), str))):
                return True
            pending.extend((child, depth + 1) for key, child in item.items()
                           if key != "ocr_words" and isinstance(child, (dict, list, tuple)))
        elif isinstance(item, (list, tuple)):
            pending.extend((child, depth + 1) for child in item if isinstance(child, (dict, list, tuple)))
    return False


def usable_source(record):
    """A locatable source anchor, not a verification/completeness assertion.

    File names or free-form locations alone do not create an evidence link.
    OCR locators may be usable while their values still require verification.
    """
    if not isinstance(record, dict) or not any(_present(record.get(key)) for key in ("document_id", "document_name")):
        return False
    reference = record.get("source_ref")
    if not isinstance(reference, dict) or reference.get("reference_limited"):
        return False
    kind = reference.get("format")
    if kind == "pdf":
        return _positive(reference.get("page"))
    if kind == "docx":
        return _positive(reference.get("paragraph")) or (_positive(reference.get("table")) and _positive(reference.get("row")))
    if kind == "xlsx":
        return _present(reference.get("sheet")) and _positive(reference.get("row"))
    if kind == "txt":
        return _positive(reference.get("line"))
    return False


def _empty_cell(row_id, entity):
    return {"id": row_id + "|" + entity, "row_id": row_id, "entity": entity,
            "entry_ids": [], "entries": [], "entry_count": 0, "record_count": 0,
            "criterion_count": 0, "criterion_variants": [], "variant_count": 0,
            "result_count": 0, "planned_count": 0, "unverified_count": 0,
            "evidence_count": 0, "unlocated_count": 0, "source_count": 0,
            "test_labels": [], "groups": [], "semantics": "source_navigation_only"}


def _finish_cell(cell):
    entries = cell["entries"]
    records = [record for entry in entries for record in entry["records"]]
    cell["entry_ids"] = [entry["id"] for entry in entries]
    cell["entry_count"] = len(entries)
    cell["record_count"] = len(records)
    cell["criterion_count"] = sum(_present(entry.get("criterion")) for entry in entries)
    # A version/source is never collapsed merely because its numeric limit
    # looks identical. These are source-scoped alternatives, not unique rules.
    cell["criterion_variants"] = [{**{key: deepcopy(entry.get(key, "")) for key in _CRITERION_FIELDS},
                                    "entry_ids": [entry["id"]], "source_scoped": True}
                                   for entry in entries if _present(entry.get("criterion"))]
    cell["variant_count"] = len(cell["criterion_variants"])
    cell["variant_semantics"] = "source_scoped_criteria_not_unique_numeric_limits"
    cell["result_count"] = sum(_present(record.get("result")) and not is_planned(record) for record in records)
    cell["planned_count"] = sum(is_planned(record) for record in records)
    cell["unverified_count"] = sum(verification_required(record) for record in records)
    cell["evidence_count"] = sum(usable_source(record) for record in records)
    cell["unlocated_count"] = len(records) - cell["evidence_count"]
    cell["source_count"] = len({str(record.get("document_id") or record.get("document_name"))
                                for record in records if usable_source(record)})
    cell["test_labels"] = list(dict.fromkeys(str(entry.get("test", "")) for entry in entries))
    groups = {}
    for entry in entries:
        topic = test_family(entry.get("test"))
        group = groups.setdefault(topic["group_id"], {"id": topic["group_id"], "label": topic["label"],
                                                     "normal_label": topic["normal_label"], "family": topic["family"], "entry_ids": []})
        group["entry_ids"].append(entry["id"])
    cell["groups"] = list(groups.values())
    return cell


def build_comparison_board(entries):
    """Build at most ten topic rows over all source catalogue entries.

    ``cells`` always contains both substance and product. Unassigned entries
    remain separately selectable and are never guessed into those columns.
    The returned entries and records are exact deep copies, including all
    versions, blank values, methods, units and future source metadata.
    """
    if not isinstance(entries, (list, tuple)):
        raise TypeError("Use catalogue entries")
    copied = deepcopy(list(entries))
    ids = []
    for entry in copied:
        if (not isinstance(entry, dict) or not _present(entry.get("id"))
                or not isinstance(entry.get("records"), list)
                or any(not isinstance(record, dict) for record in entry["records"])):
            raise TypeError("Each catalogue entry needs an ID and record dictionaries")
        ids.append(entry["id"])
    if len(set(ids)) != len(ids):
        raise ValueError("Catalogue entry IDs must be unique")
    rows = {}
    unassigned = _empty_cell("unassigned", "unassigned")
    for entry in copied:
        if entry.get("entity") not in {"substance", "product"}:
            unassigned["entries"].append(entry)
            continue
        topic = test_family(entry.get("test"))
        family = topic["family"]
        if family not in rows:
            ko, en = _FAMILY_LABELS[family]
            rows[family] = {"id": family, "label_ko": ko, "label_en": en,
                            "cells": {entity: _empty_cell(family, entity) for entity in ("substance", "product")}}
        rows[family]["cells"][entry["entity"]]["entries"].append(entry)
    ordered = []
    for family, _, _, _ in FAMILIES:
        if family not in rows:
            continue
        row = rows[family]
        for cell in row["cells"].values():
            _finish_cell(cell)
        row["present_entities"] = [entity for entity, cell in row["cells"].items() if cell["entry_count"]]
        row["entry_ids"] = [entry["id"] for entry in copied if entry.get("entity") in {"substance", "product"} and test_family(entry.get("test"))["family"] == family]
        row["groups"] = [group for cell in row["cells"].values() for group in cell["groups"]]
        ordered.append(row)
    _finish_cell(unassigned)
    cells = [cell for row in ordered for cell in row["cells"].values()] + [unassigned]
    counts = {key: sum(cell[key] for cell in cells) for key in
              ("entry_count", "record_count", "criterion_count", "result_count", "planned_count", "unverified_count", "evidence_count", "unlocated_count")}
    counts.update(row_count=len(ordered), substance_entries=sum(row["cells"]["substance"]["entry_count"] for row in ordered),
                  product_entries=sum(row["cells"]["product"]["entry_count"] for row in ordered), unassigned_entries=unassigned["entry_count"])
    return {"build": BUILD, "rows": ordered, "unassigned": unassigned, "entries": copied,
            "counts": counts, "semantics": "source_navigation_only; same_row_does_not_establish_equivalence_or_applicability"}


def lookup_cell(board, cell_id):
    """Resolve only an exact selectable cell ID from this board."""
    if not isinstance(board, dict) or not isinstance(cell_id, str):
        return None
    for row in board.get("rows", []):
        for cell in row.get("cells", {}).values():
            if cell.get("id") == cell_id:
                return cell
    unassigned = board.get("unassigned", {})
    return unassigned if unassigned.get("id") == cell_id else None
