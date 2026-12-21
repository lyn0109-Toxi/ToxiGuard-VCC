"""Compare two independent regressions on the same observed schedule."""
from __future__ import annotations

from math import isclose, isfinite, ulp
from pathlib import Path

# The supplied teaching documents have an explicit simulated criterion in
# 3.2.P.8.3. Never identify an example by its filename or batch names alone.
EXAMPLE_DOCS = {
    "a5bbdd051afd1b18cd6509d1e8ce31b1978d3cb8ac2432a8a4b59d44367ed1e6",
    "d07a92221fd9a3267262da1d4f18cbc2ef426a91f75e4a02b72cf554245b37aa",
}
EXAMPLE_CSV = Path(__file__).parent / "data" / "06_LY-01_Stability.csv"
EXAMPLE_LIMIT = 0.20


def is_example_impurity(series):
    return (series.get("document_id") in EXAMPLE_DOCS
            and series.get("section_code") == "3.2.P.8.3"
            and series.get("entity") == "product" and series.get("unit") == "%"
            and series.get("study_type") == "long_term"
            and series.get("test", "").split(" · ")[-1].casefold() == "impurity a"
            and series.get("batch") in {"LY-01-P01", "LY-01-P02"})


def csv_batches(groups, fits):
    """Use the original stability workspace fits, without refitting rounded values."""
    return [dict(batch=name,
                 points=[dict(month=float(m), value=float(v)) for m, v in zip(x, y)],
                 fit=dict(slope_per_month=float(fits[name]["slope"]), r2=fits[name]["r2"]))
            for name, (x, y) in groups.items()]


def compare_pair(a, b, limit=None, direction=1):
    """Only use complete, paired, already scoped series. No interpolation or forecast."""
    if direction not in (-1, 1) or (limit is not None and (not isfinite(limit) or limit <= 0)):
        return None
    if not a["batch"] or not b["batch"] or a["batch"].casefold() == b["batch"].casefold():
        return None
    if any(not row.get("fit") or row.get("held") or row.get("duplicated") for row in (a, b)):
        return None
    months = [p["month"] for p in a["points"]]
    if (len(months) < 3 or months != sorted(set(months)) or months[0] < 0
            or months != [p["month"] for p in b["points"]]):
        return None
    slopes = [row["fit"]["slope_per_month"] for row in (a, b)]
    values = [[p["value"] for p in row["points"]] for row in (a, b)]
    if not all(isfinite(v) for v in (*months, *slopes, *values[0], *values[1])):
        return None
    ties = [m for m, x, y in zip(months, *values) if x == y]
    # An increase compared with a flat or decreasing reference has no
    # meaningful relative rate. Retain the two signed slopes in that case.
    faster = relative = None
    # Treat changes within rounding noise of a constant series as effectively flat.
    noise = 32 * ulp(max(map(abs, values[0] + values[1])))
    if (slopes[0] * slopes[1] > 0 and not isclose(*slopes, rel_tol=1e-9)
            and min(map(abs, slopes)) * (months[-1]-months[0]) > noise):
        i = int(abs(slopes[1]) > abs(slopes[0]))
        slow, fast = abs(slopes[1-i]), abs(slopes[i])
        ratio = 100 * (fast - slow) / slow
        if isfinite(ratio):
            faster, relative = i, ratio
    within = margins = None
    if limit is not None:
        within = sum(direction * (v - limit) <= 0 for series in values for v in series)
        margins = [direction * (limit - series[-1]) for series in values]
    return dict(names=[a["batch"], b["batch"]], months=months, values=values,
                slopes=slopes, ties=ties, faster=faster, relative_pct=relative,
                limit=limit, direction=direction, within=within, total=2 * len(months),
                end_margins=margins)
