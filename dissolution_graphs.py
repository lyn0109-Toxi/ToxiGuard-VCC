"""Descriptive dissolution and analytical validation data checks."""
from __future__ import annotations

from io import StringIO
from itertools import islice
from math import isfinite
import csv
from statistics import mean, stdev

DISSOLUTION = ("method", "condition", "role", "lot", "run", "unit", "hour", "released_pct")
VALIDATION = ("method", "condition", "level", "run", "prep", "replicate", "measured", "expected")

def parse_csv(text, fields):
    if len(text) > 400_000:
        raise ValueError("size")
    reader = csv.DictReader(StringIO(text.lstrip("\ufeff")))
    if reader.fieldnames != list(fields):
        raise ValueError("headers")
    rows = []
    numeric = ("hour", "released_pct") if fields == DISSOLUTION else ("measured", "expected")
    seen = set()
    for line, raw in enumerate(reader, 2):
        if len(rows) >= 2000 or None in raw or any(raw[f] is None or not raw[f].strip() for f in fields):
            raise ValueError("row:" + str(line))
        row = {f: raw[f].strip() for f in fields}
        if any(len(v) > 100 for v in row.values()):
            raise ValueError("row:" + str(line))
        try:
            row.update({f: float(row[f]) for f in numeric})
        except ValueError:
            raise ValueError("numeric:" + str(line)) from None
        if any(not isfinite(row[f]) or row[f] < 0 or row[f] > 1e9 for f in numeric):
            raise ValueError("numeric:" + str(line))
        if fields == DISSOLUTION and row["role"] not in {"reference", "test"}:
            raise ValueError("role:" + str(line))
        if fields == VALIDATION and row["expected"] == 0:
            raise ValueError("reference:" + str(line))
        identity = tuple(row[f] for f in (fields[:-1] if fields == DISSOLUTION else fields[:-2]))
        if identity in seen:
            raise ValueError("duplicate:" + str(line))
        seen.add(identity)
        rows.append(row)
    if not rows:
        raise ValueError("empty")
    return rows

def diagnose_grid(rows, method, condition, run, reference_lot, test_lot):
    """Describe selected profiles against their observed union, not a planned schedule.

    Missing examples are capped per profile; counts are exact. Validated CSV
    input has at most 2,000 rows, so observed values are also bounded.
    """
    profiles = {}
    for row in rows:
        selected = ((row['role'] == 'reference' and row['lot'] == reference_lot) or
                    (row['role'] == 'test' and row['lot'] == test_lot))
        if selected and (row['method'], row['condition'], row['run']) == (method, condition, run):
            profiles.setdefault((row['role'], row['lot'], row['unit']), set()).add(row['hour'])
    universe = sorted(set().union(*profiles.values())) if profiles else []
    role_set = {role for role, _, _ in profiles}
    if role_set != {'reference', 'test'}:
        reason = 'missing_group'
    elif len({tuple(sorted(times)) for times in profiles.values()}) > 1:
        reason = 'grid'
    elif len(universe) < 2:
        reason = 'insufficient_points'
    else:
        reason = 'ok'
    output = []
    for (role, lot, unit), times in sorted(profiles.items()):
        output.append({'role': role, 'lot': lot, 'unit': unit, 'observed': sorted(times),
                       'missing_count': len(universe) - len(times),
                       'missing_examples': list(islice((hour for hour in universe if hour not in times), 20))})
    return {'reason': reason, 'profiles': output}

def compare(rows, method, condition, run, reference_lot, test_lot):
    groups = {}
    grid = None
    for role, lot in (("reference", reference_lot), ("test", test_lot)):
        units = {}
        for x in rows:
            if (x["method"], x["condition"], x["run"], x["role"], x["lot"]) == (method, condition, run, role, lot):
                units.setdefault(x["unit"], {})[x["hour"]] = x["released_pct"]
        if not units:
            raise ValueError("missing_group")
        for profile in units.values():
            if grid is None:
                grid = sorted(profile)
            if sorted(profile) != grid:
                raise ValueError("grid")
        groups[role] = units
    if len(grid) < 2:
        raise ValueError("grid")
    result = []
    for hour in grid:
        r = mean(p[hour] for p in groups["reference"].values())
        t = mean(p[hour] for p in groups["test"].values())
        result.append(dict(hour=hour, reference=r, test=t, delta=t-r))
    return result, {role: len(units) for role, units in groups.items()}

def validation(rows):
    """Average repeat injections within a preparation before calculating summaries."""
    groups = {}
    for x in rows:
        groups.setdefault((x["method"], x["condition"], x["level"], x["run"]), {}).setdefault(x["prep"], []).append(x)
    detail, summary = [], []
    for (method, condition, level, run), preps in sorted(groups.items()):
        expected = {r["expected"] for entries in preps.values() for r in entries}
        if len(expected) != 1:
            raise ValueError("expected_mismatch")
        target = next(iter(expected))
        concentrations = []
        for prep, entries in sorted(preps.items()):
            measured = mean(m["measured"] for m in entries)
            concentrations.append(measured)
            detail.append(dict(method=method, condition=condition, level=level, run=run, prep=prep,
                               measured=measured, expected=target, recovery=measured/target*100,
                               injections=len(entries)))
        avg = mean(concentrations)
        summary.append(dict(method=method, condition=condition, level=level, run=run, n=len(preps),
                            mean_recovery=avg/target*100,
                            rsd=stdev(concentrations)/avg*100 if len(preps)>1 and avg>0 else None))
    return detail, summary
