"""Source-scoped COA review over sample calculations, separate from method metrics."""
from __future__ import annotations

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
import math

BUILD = "coa-sample-review-2026-12-14.1"
CATEGORIES = ("assay", "related_substances", "dissolution", "elemental_impurities", "nitrosamines")


def finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, default=str)


def _effective_status(item):
    status = item.get("status", "held")
    criterion = item.get("criterion") or {}
    low, high, op = criterion.get("lower"), criterion.get("upper"), criterion.get("operator")
    bounds = ((op == "between" and finite(low) and finite(high) and low <= high)
              or (op in {"lte", "<="} and finite(high)) or (op in {"gte", ">="} and finite(low)))
    source_bound = any(s.get("coordinate") for s in criterion.get("sources", []) if isinstance(s, dict))
    result_bound = any(s.get("coordinate") for s in item.get("sources", []) if isinstance(s, dict))
    same_unit = bool(item.get("unit")) and item.get("unit") == criterion.get("unit")
    return status if status in {"within", "outside"} and finite(item.get("result")) and bounds and source_bound and result_bound and same_unit else "held"


def build_coa_review(workbook):
    """Keep every source record and case identity; never create release approval."""
    from validation_coa_samples import build_sample_coa
    from validation_coa_trace import build_trace_coa
    items, unreviewed = [], []
    for builder in (build_sample_coa, build_trace_coa):
        packet = builder(workbook)
        items.extend(deepcopy(packet.get("items", [])))
        unreviewed.extend(deepcopy(packet.get("unreviewed", [])))
    for index, item in enumerate(items):
        source = item.get("source") or {}
        item.setdefault("sheet", source.get("sheet"))
        item.setdefault("source", {"filename":workbook.get("filename", ""), "sha256":workbook.get("sha256", ""), "sheet":item.get("sheet")})
        item.setdefault("id", "coa_" + sha256(_canonical([workbook.get("sha256"), item.get("sheet"), index]).encode()).hexdigest()[:20])
        item["status"] = _effective_status(item)
        item["release_status"] = "unconfirmed"
    contexts = []
    for sheet in workbook.get("sheets", []):
        for row in sheet.get("rows", [])[:20]:
            for index, cell in enumerate(row[:-1]):
                label = str(cell.get("raw", "")).replace(" ", "").casefold()
                if cell.get("kind") != "text" or label not in {"제품/함량/배치", "제품명", "제품명/함량", "product/strength/batch", "productname"}:
                    continue
                value = row[index+1]
                if value.get("kind") == "text" and value.get("raw"):
                    contexts.append({"label":cell["raw"], "value":value["raw"], "sheet":sheet["name"],
                                     "cell":value.get("coordinate"), "source_sha256":workbook.get("sha256")})
    return {"build":BUILD, "source":{"filename":workbook.get("filename", ""), "sha256":workbook.get("sha256", "")},
            "items":items, "contexts":contexts, "unreviewed":unreviewed,
            "status_counts":dict(Counter(item["status"] for item in items)),
            "release_status":"unconfirmed", "scope":"sample-level source comparison; no certificate or release approval",
            "method_metrics_are_coa_results":False}


def coa_groups(packet):
    """Create display ranges only for matching source scopes, never averages.

    Dissolution time points stay as records and are summarized by coverage,
    because mixing different times into a single quantitative range is invalid.
    Separate source samples remain individually identifiable in every group.
    """
    groups = []
    for supplied in packet.get("items", []):
        item = deepcopy(supplied)
        item.setdefault("sheet", (item.get("source") or {}).get("sheet"))
        item["status"] = _effective_status(item)
        criterion = item.get("criterion") or {}
        criteria_key = {field:criterion.get(field) for field in ("operator", "lower", "upper", "unit", "origin", "label")}
        original = criterion.get("original_limit") or {}
        criteria_key["original_limit"] = {field:original.get(field) for field in ("value","unit","label")}
        criteria_key["sources"] = sorted((str(s.get("source_sha256", "")),str(s.get("sheet", "")),str(s.get("coordinate", ""))) for s in criterion.get("sources",[]) if isinstance(s,dict))
        key = ((item.get("source") or {}).get("sha256") or packet.get("source",{}).get("sha256"), item.get("category"), item.get("sheet"), item.get("analyte"), item.get("batch"), item.get("unit"),
               _canonical(criteria_key) if item.get("category") != "dissolution" else "separate-timepoints")
        group = next((g for g in groups if g["key"] == key), None)
        if group is None:
            group = {"key":key, "id":"coag_"+sha256(_canonical(key).encode()).hexdigest()[:18],
                     "category":item.get("category"), "sheet":item.get("sheet"), "analyte":item.get("analyte"),
                     "batch":item.get("batch"), "unit":item.get("unit", ""), "criterion":deepcopy(criterion), "items":[]}
            groups.append(group)
        group["items"].append(deepcopy(item))
    for group in groups:
        records = group["items"]
        group["counts"] = dict(Counter(item.get("status", "held") for item in records))
        group["diagnostic_outside"] = sum(any(d.get("status") == "outside" for d in item.get("diagnostics", [])) for item in records)
        group["diagnostic_held"] = sum(any(d.get("status") == "held" for d in item.get("diagnostics", [])) for item in records)
        group["values"] = [item["result"] for item in records if finite(item.get("result"))]
        group["comparable"] = group["category"] != "dissolution"
        group["sample_count"] = len({item.get("sample_id") for item in records if item.get("sample_id")})
        group["record_count"] = len(records)
    return groups


__all__ = ["BUILD", "CATEGORIES", "build_coa_review", "coa_groups"]
