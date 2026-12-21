"""Descriptive statistics for CTD quality review, isolated by source and scope.

This view uses already adjudicated comparisons. It never borrows a limit from
a specification, a release test or a different stability series.
"""
from __future__ import annotations

from collections import defaultdict
import math
import re
import statistics

from ctd_outcomes import _ocr
from stability_pair import EXAMPLE_DOCS, EXAMPLE_LIMIT, compare_pair, is_example_impurity

BUILD = "ctd-qos-4-review-snapshot"
BATCH = {"3.2.P.5.4": "product", "3.2.S.4.4": "substance"}
SPECS = {"3.2.P.5.1": "product", "3.2.S.4.1": "substance"}
SCOPE = ("entity", "section_id", "product_name", "strength", "formulation", "packaging",
         "scope_id", "test", "analyte", "method", "unit", "basis", "condition", "study_type")


def _finite(v):
    # Reserve exponent headroom for squared deviations and chart scaling.
    return isinstance(v, (int, float)) and not isinstance(v, bool) and (v == 0 or 1e-100 < abs(v) < 1e100)


def _key(row, fields):
    return tuple(str(row.get(k) or "").strip() for k in fields)


def _table(row):
    return _key(row.get("source_ref") or {}, ("format", "part", "sheet", "page", "table"))


def _held(row):
    return bool(row.get("verification_required") or row.get("verification_status") == "ocr_unverified"
                or row.get("truncated") or row.get("formula") or row.get("complete") is False or _ocr(row))


def _source(row):
    ref = row.get("source_ref") or {}
    return {**{k: row.get(k, "") for k in ("id", "section_code", "location")},
            "ref": {k: ref[k] for k in ("format", "part", "page", "table", "row", "sheet", "result_cell", "cell") if k in ref}}


def _batch_groups(rows):
    groups = {}
    held = []
    for r in rows:
        if r.get("section_code") not in BATCH:
            continue
        # A named batch, numeric value and explicit same-row comparison are
        # prerequisites. A criterion-only row contributes no observation.
        if (r.get("entity") != BATCH[r["section_code"]] or not str(r.get("batch") or "").strip()
                or not r.get("test") or not r.get("unit") or r.get("basis") in (None, "", "ambiguous", "unspecified")
                or r.get("comparison") not in ("within", "outside") or _held(r)
                or not _finite(r.get("value")) or not r.get("criterion")
                or (r.get("evidence_ref") or {}).get("row_complete") is False
                or (r.get("evidence_ref") or {}).get("header_complete") is False
                or not any(_finite(r.get(k)) for k in ("lower", "upper"))
                or any(r.get(k) is not None and not _finite(r[k]) for k in ("lower", "upper"))):
            held.append(_source(r))
            continue
        key = (_key(r, SCOPE), _table(r), _key(r.get("header_source_ref") or {}, ("row", "line", "paragraph")),
               r["criterion"], r.get("lower"), r.get("upper"))
        if key not in groups:
            groups[key] = {**{k: r.get(k) for k in (*SCOPE, "section_code", "criterion", "lower", "upper")},
                           "points": [], "stats": None}
        v = r["value"]
        delta = None
        if r["comparison"] == "outside":
            if _finite(r.get("lower")) and v < r["lower"]:
                delta = v - r["lower"]
            elif _finite(r.get("upper")) and v > r["upper"]:
                delta = v - r["upper"]
        groups[key]["points"].append({"batch": str(r["batch"]).strip(), "value": v, "raw": r.get("result"),
                                      "status": r["comparison"], "outside_delta": delta, "source": _source(r)})
    for g in groups.values():
        pts = g["points"]
        g["outside"] = sum(p["status"] == "outside" for p in pts)
        g["duplicated"] = len({p["batch"].casefold() for p in pts}) != len(pts)
        if not g["duplicated"]:
            values = [p["value"] for p in pts]
            mean = statistics.mean(values)
            sd = statistics.stdev(values) if len(values) >= 2 else None
            rsd = 100 * sd / mean if sd is not None and mean > 0 and min(values) >= 0 else None
            g["stats"] = dict(n=len(values), mean=mean, minimum=min(values), maximum=max(values),
                              sample_sd=sd, rsd_pct=rsd)
    return sorted(groups.values(), key=lambda g: not g["outside"]), held


def _fit(points):
    """Unweighted within-batch OLS in the observed window, no extrapolation."""
    x = [p["month"] for p in points]
    y = [p["value"] for p in points]
    if len(x) < 3 or len(x) != len(set(x)) or min(x) < 0:
        return None
    xx, yy = statistics.mean(x), statistics.mean(y)
    sx = sum((v - xx)**2 for v in x)
    sy = sum((v - yy)**2 for v in y)
    if not sx:
        return None
    cross = sum((a - xx)*(b - yy) for a, b in zip(x, y))
    slope = cross/sx
    if not _finite(slope):
        return None
    r2 = (cross / math.sqrt(sx) / math.sqrt(sy))**2 if sy else None
    return {"slope_per_month": slope, "intercept": yy-slope*xx,
            "r2": min(1., r2) if r2 is not None else None}


def _trends(series):
    panels, held = {}, []
    for s in series:
        if not re.match(r"^3\.2\.(?:P\.8|S\.7)(?:\.|$)", s.get("section_code") or ""):
            continue
        pts = []
        excluded = []
        for p in s["points"]:
            if (not s.get("unit") or p.get("unit") != s["unit"] or _held(p)
                    or p.get("document_id", s["document_id"]) != s["document_id"]
                    or p.get("batch", s.get("batch")) != s.get("batch")
                    or p.get("result_present") is False or not _finite(p.get("time_months"))
                    or p["time_months"] < 0 or not _finite(p.get("value"))
                    or re.match(r"^\s*(?:[<>≤≥~]|N\.?D\.?|N\.?Q\.?|BLQ|LO[QD]|미만|불검출)", str(p.get("result", "")), re.I)):
                excluded.append(_source(p))
            else:
                pts.append({"month": p["time_months"], "value": p["value"], "source": _source(p)})
        pts.sort(key=lambda p: p["month"])
        held.extend(excluded)
        if not pts:
            continue
        # Never pool slopes across batches or select one of two replicates.
        dup = len({p["month"] for p in pts}) != len(pts)
        batch = str(s.get("batch") or "").strip()
        missing_context = {"", "ambiguous", "unspecified", "unknown"}
        basis = str(s.get("basis") or "").strip().casefold()
        example = is_example_impurity(s)
        context_known = (str(s.get("condition") or "").strip().casefold() not in missing_context
                         and (basis not in missing_context or (example and basis == "unspecified")))
        unambiguous = not dup and bool(batch) and bool(s.get("test")) and context_known
        fit = _fit(pts) if unambiguous and not excluded else None
        key = (_key(s, SCOPE), _table(s["points"][0]))
        if key not in panels:
            panels[key] = {**{k: s.get(k) for k in (*SCOPE, "section_code")}, "batches": []}
        if example:
            panels[key]["example_limit"] = EXAMPLE_LIMIT
        panels[key]["batches"].append({
            "batch": batch, "points": pts, "held": len(excluded), "duplicated": dup,
            "delta": pts[-1]["value"]-pts[0]["value"] if len(pts) > 1 and unambiguous else None,
            "fit": fit, "series_id": s.get("id")})
    for panel in panels.values():
        if len(panel["batches"]) == 2:
            panel["comparison"] = compare_pair(*panel["batches"], limit=panel.get("example_limit"))
    return list(panels.values()), held


def _composition(rows):
    """Only calculate shares for a single explicit mass-per-unit column."""
    tables = defaultdict(list)
    for r in rows:
        if r.get("section_code") == "3.2.P.1":
            h = r.get("header_evidence") or {}
            tables[(_table(r), r.get("section_id"), h.get("location"), r.get("strength"))].append(r)
    result = []
    for rows in tables.values():
        hdr = (rows[0].get("header_evidence") or {}).get("text", "")
        units = re.findall(r"\b(?:mg|[μµu]g|g)\s*/\s*(?:tablet|capsule|unit|정|캡슐)\b", hdr, re.I)
        if len(units) != 1 or any(_held(r) for r in rows):
            continue
        parts = []
        for r in rows:
            name, amount = str(r.get("component") or "").strip(), str(r.get("amount", "")).strip()
            if (not name or re.search(r"\b(?:total|sum|subtotal)\b|총량|합계|소계", name, re.I)
                    or not re.fullmatch(r"\d{1,12}(?:\.\d{1,12})?", amount)):
                break
            parts.append({"name": name, "role": r.get("function", ""), "mass": float(amount), "source": _source(r)})
        else:
            total = sum(a["mass"] for a in parts)
            if total and len(parts) > 1 and len({a["name"].casefold() for a in parts}) == len(parts):
                result.append({"unit": units[0], "listed_mass": total, "components": parts})
    return result


def build_qos(report, outcomes):
    """Return per-document evidence. No CTA, protocol or other file is merged into a CTD."""
    docs = []
    for doc in report.get("documents", []):
        uid = doc.get("id")
        if not uid or (doc.get("profile") or {}).get("family") != "ctd":
            continue
        own_sections = [s for s in report.get("sections", []) if s.get("document_id") == uid]
        sections = {s["id"]: s for s in own_sections
                    if s.get("kind") == "content" and s.get("evidence_status") == "body_located"}
        codes = sorted({s["code"] for s in sections.values() if s.get("code")})
        if not any(c.startswith("3.2.") for c in codes):
            continue

        def own(rows):
            return [r for r in rows if r.get("document_id") == uid and r.get("section_id") in sections
                    and sections[r["section_id"]]["code"] == r.get("section_code")]

        rows = own(outcomes["quality"]["records"])
        groups, batch_held = _batch_groups(rows)
        trends, trend_held = _trends(own(outcomes["stability"]["series"]))
        limited = bool(doc.get("limited") or doc.get("truncated") or outcomes.get("limited"))
        if limited:
            for trend in trends:
                trend.pop("comparison", None)
        specs = [{"test": r["test"], "criterion": r["criterion"], "method": r.get("method", ""),
                  "entity": r["entity"], "source": _source(r)}
                 for r in rows if r.get("section_code") in SPECS and r.get("entity") == SPECS[r["section_code"]]
                 and r.get("test") and r.get("criterion") and not _held(r)]
        composition = _composition(own(report.get("composition", [])))
        if not (groups or trends or specs or composition or batch_held or trend_held):
            continue
        # Keep narrative conclusions separate from calculated statistics. In
        # particular, do not infer a shelf-life limit from a release criterion.
        conclusions = []
        for section in sections.values():
            if section.get("code") not in ("3.2.S.7.1", "3.2.P.8.1"):
                continue
            for unit in section.get("source_units", []):
                text = unit.get("text", "").strip()
                if (not text or len(text)>450 or "\t" in text or unit.get("trailing_line_incomplete")
                        or re.match(r"^3\.2\.", text) or _held(unit)):
                    continue
                conclusions.append({"section_code": section["code"], "location": unit.get("location",""), "text": text})
                break
        products = list(dict.fromkeys(r["value"] for r in outcomes.get("identity", {}).get("product", [])
                                      if r.get("document_id") == uid and r.get("value") and not _held(r)))
        demo = any(re.search(r"^(?:가상 품목\b|수치와 한도는 모두 가상이다|fictional product\b|synthetic demo data\b)",
                             (s.get("text") or "")[:2000], re.M | re.I)
                   for s in own_sections if not s.get("code"))
        docs.append({"document_id": uid, "name": doc["name"], "products": products, "body_sections": codes,
                     "marked_fictional": demo or uid in EXAMPLE_DOCS,
                     "composition": composition, "specs": specs, "batches": groups, "trends": trends,
                     "stability_excerpts": conclusions,
                     "held_batch_rows": batch_held, "held_observations": trend_held,
                     "limited": limited})
    return {"build": BUILD, "status": "descriptive_only", "documents": docs}
