"""Advisory review sequence and sourced scenario ranges; no regulatory classification."""
from math import isfinite

NA = "pending"
SOURCE = "https://www.nihs.go.jp/drug/be-guide/GL200319_BE.pdf#page=17"

def next_check(method, repeat, comparison, criteria):
    if method != "verified":
        return "obtain_method"
    if repeat == "unstable":
        return "investigate_method"
    if repeat != "reproducible":
        return "repeat_reference"
    if comparison == "mismatch":
        return "align_conditions"
    if comparison != "comparable":
        return "obtain_profiles"
    if criteria == "not_met":
        return "review_formulation"
    if criteria == "met":
        return "review_remaining"
    return "apply_criteria"

def estimate(low, high, source):
    """Use only ordered, nonnegative inputs with a source; never extrapolate."""
    if not source or not source.strip():
        return None
    if any(not isinstance(v, (int, float)) or isinstance(v, bool) or not isfinite(v) or v < 0 for v in (low, high)):
        return None
    if low > high:
        return None
    return low, high
