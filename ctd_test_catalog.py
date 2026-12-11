"""Lossless source-row navigation for CTD tests and their reported results.

Entries are a navigation model, not a specification join or a batch-result
pivot. Every supplied control remains a distinct member of ``records``.
"""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json


# These fields describe an observation selected from the same source row.
# Every other field, including unrecognised future context, stays in the key.
_OBSERVATION_FIELDS = frozenset({
    "id", "metric_id", "result", "value", "batch", "batch_label_as_stated", "timepoint",
    "timepoint_date", "timepoint_raw", "timepoint_months_candidate",
    "timepoint_interpretation", "timepoint_verification_required", "footnote_markers",
    "comparison", "reason", "lower", "upper", "lower_inclusive", "upper_inclusive",
    "batch_source_ref", "timepoint_source_ref", "batch_merge_source_ref",
    "result_source_ref",
})
_LEAF_SELECTORS = frozenset({
    role + suffix for role in ("result", "batch", "timepoint", "product")
    for suffix in ("_cell", "_column", "_span")
})
_ENTRY_FIELDS = (
    "test", "criterion", "entity", "unit", "basis", "method", "analyte", "strand",
    "record_scope", "record_kind", "document_id", "document_name", "source_ref", "location",
)


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _present(value):
    return value is not None and str(value).strip() != ""


def _positive(value):
    return type(value) is int and value > 0


def _namespace(row):
    """Only a complete source namespace may establish a physical row join."""
    ref = row.get("source_ref")
    if not _present(row.get("document_id")) or not isinstance(ref, dict):
        return None
    kind = ref.get("format")
    if not _positive(ref.get("row")):
        return None
    if kind == "pdf":
        complete = _positive(ref.get("page")) and _positive(ref.get("table"))
    elif kind == "docx":
        complete = _positive(ref.get("table"))
    elif kind == "xlsx":
        complete = _present(ref.get("sheet"))
    else:
        complete = False
    if not complete:
        return None
    return [row["document_id"], kind, *[ref.get(key) for key in
            ("part", "sheet", "page", "table", "row", "physical_row")]]


def _context(value):
    """Remove leaf selectors, retaining all parent geometry and other context."""
    if isinstance(value, dict):
        return {key: _context(item) for key, item in value.items() if key not in _LEAF_SELECTORS}
    if isinstance(value, (list, tuple)):
        return [_context(item) for item in value]
    return value


def build_test_catalog(controls):
    """Return source-order entries, preserving duplicates and all raw values.

    Complete, identical physical source rows can contain several batches or
    time points. Incomplete provenance is never joined to another observation.
    IDs for complete groups are independent of member order and filtering.
    """
    entries, positions, fallback_occurrences = [], {}, {}
    for index, original in enumerate(controls):
        if not isinstance(original, dict):
            raise TypeError("Each test control must be a dictionary")
        namespace = _namespace(original)
        if namespace is None:
            # A supplied record ID gives an order-independent singleton key.
            # Without one, the index is deliberately isolated rather than
            # inventing a source relationship. Identical repeated records stay.
            anchor = ["record", original.get("id"), original] if _present(original.get("id")) else ["index", index, original]
            base = _json(anchor)
            occurrence = fallback_occurrences.get(base, 0)
            fallback_occurrences[base] = occurrence + 1
            identity = ["incomplete", anchor, occurrence]
        else:
            context = {key: _context(value) for key, value in original.items()
                       if key not in _OBSERVATION_FIELDS}
            identity = ["source_row", namespace, context]
        key = "ctdt_" + sha256(_json(identity).encode()).hexdigest()
        if key not in positions:
            positions[key] = len(entries)
            entry = {field: deepcopy(original.get(field, "")) for field in _ENTRY_FIELDS}
            if namespace is not None:
                # The entry identifies a whole physical row. A batch-specific
                # leaf selector belongs only to the unchanged member record.
                entry["source_ref"] = _context(entry["source_ref"])
            entry.update(id=key, records=[], source_namespace_complete=namespace is not None)
            entries.append(entry)
        entries[positions[key]]["records"].append(deepcopy(original))
    return entries


def filter_test_catalog(entries, entity="all", query=""):
    """Keep source order, defaulting to every entry, including unassigned tests."""
    needle = str(query or "").strip().casefold()
    result = []
    for entry in entries:
        scope = entry.get("entity") if entry.get("entity") in {"substance", "product"} else "unassigned"
        if entity not in (None, "", "all") and scope != entity:
            continue
        if needle and needle not in _search_values(entry).casefold():
            continue
        result.append(entry)
    return result


def _search_values(value):
    if isinstance(value, dict):
        return " ".join(_search_values(item) for key, item in value.items() if key not in {"id", "metric_id"})
    if isinstance(value, (list, tuple)):
        return " ".join(_search_values(item) for item in value)
    return "" if value is None else str(value)
