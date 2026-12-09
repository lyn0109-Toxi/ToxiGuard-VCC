"""Read-only work status derived from investigation records.

These keys describe review work, not source authenticity, a confirmed root cause,
method validation or a batch disposition. Merely opening a topic cannot create
progress. All functions leave their inputs unchanged and use standard-library
code plus the investigation core's public summary API.
"""
from __future__ import annotations

from collections import Counter
from typing import Any

import review_investigations as core

STATUS_LABEL_KEYS = (
    "not_started", "verification_needed", "verification_stale", "mixed_evidence",
    "impact_needed", "impact_stale", "value_stale", "review_ready",
    "closed_explained", "closed_corrected", "closed_limited",
)
NEXT_ACTION_KEYS = (
    "record_verification", "recheck_verification", "review_mixed_evidence",
    "record_impact", "reassess_impact", "recheck_value_choice",
    "review_and_record", "review_closed_record",
)
_KINDS = {"formulation", "impurities", "preparation", "stability"}
_ASSESSMENTS = {"untested", "supported", "refuted", "mixed", "inconclusive"}


def topic_status(investigation: dict[str, Any] | None) -> dict[str, Any]:
    """Return display-code keys and the next useful zero-based review stage.

    ``None`` means a topic has no investigation yet. Other inputs must be valid
    investigation states. ``unknown_count`` is the number of untested, mixed or
    inconclusive hypotheses; it is not an uncertainty score or a count of proven
    causes. Supported/refuted records remain evidence assessments of candidates.
    Historical stale records never override new current verification evidence.
    """
    if investigation is None:
        info = {"status": "open", "hypotheses": 0, "current_verifications": 0,
                "stale_verifications": 0, "hypothesis_assessments": {},
                "impact_current": False, "disposition": None}
        choice, impact = None, None
    else:
        if not isinstance(investigation, dict):
            raise ValueError("An investigation must be a valid object or None")
        info = core.summary(investigation)
        choice, impact = investigation["value_choice"], investigation["impact"]

    assessments = info["hypothesis_assessments"]
    if any(value not in _ASSESSMENTS for value in assessments.values()):
        raise ValueError("Unknown hypothesis assessment")
    counts = Counter(assessments.values())
    value_state = "none" if choice is None else "stale" if choice["stale"] else "provisional" if choice["provisional"] else "selected"
    impact_state = "none" if impact is None else "current" if info["impact_current"] else "stale"
    closure_state = info["disposition"] if info["status"] == "closed" else "open"
    current, stale = info["current_verifications"], info["stale_verifications"]

    # An explicitly scoped closure stays a separate disposition. In particular,
    # limited closure must never be relabelled as verified/explained completion.
    if closure_state != "open":
        status, next_stage, action = "closed_" + closure_state, 4, "review_closed_record"
    elif not current:
        next_stage = 2
        if stale:
            status, action = "verification_stale", "recheck_verification"
        else:
            empty = not info["hypotheses"] and choice is None and impact is None
            status, action = "not_started" if empty else "verification_needed", "record_verification"
    elif counts["mixed"]:
        status, next_stage, action = "mixed_evidence", 2, "review_mixed_evidence"
    elif impact_state == "none":
        status, next_stage, action = "impact_needed", 3, "record_impact"
    elif impact_state == "stale":
        status, next_stage, action = "impact_stale", 3, "reassess_impact"
    elif value_state == "stale":
        status, next_stage, action = "value_stale", 4, "recheck_value_choice"
    else:
        status, next_stage, action = "review_ready", 4, "review_and_record"

    return {
        "status_label_key": status,
        "verification_current": current,
        "verification_stale": stale,
        "value_state": value_state,
        "impact_state": impact_state,
        "closure_state": closure_state,
        "next_stage": next_stage,
        "next_action_key": action,
        "hypothesis_count": info["hypotheses"],
        "unknown_count": counts["untested"] + counts["inconclusive"] + counts["mixed"],
        "untested_count": counts["untested"],
        "inconclusive_count": counts["inconclusive"],
        "mixed_count": counts["mixed"],
        "supported_count": counts["supported"],
        "refuted_count": counts["refuted"],
        "cause_state": "candidate_only",
        "stale_choice": value_state == "stale",
        "stale_impact": impact_state == "stale",
    }


def workspace_rows(data: dict[str, Any] | None, state: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Join supplied stories to a studio envelope without creating any records.

    The envelope is ``{case_name, investigations: {story_id: core_state}}``.
    Missing investigations remain unstarted. Data/envelope shape errors and
    malformed stored investigations are rejected rather than shown as progress.
    """
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ValueError("Workspace data must contain an object")
    stories = data.get("stories", [])
    if not isinstance(stories, list):
        raise ValueError("Workspace stories must contain a list")
    if state is None:
        state = {}
    if not isinstance(state, dict):
        raise ValueError("Workspace state must contain an object")
    investigations = state.get("investigations", {})
    if not isinstance(investigations, dict) or any(not isinstance(sid, str) or not sid.strip() for sid in investigations):
        raise ValueError("Workspace investigations must be keyed by story ID")
    case_name = state.get("case_name", "")
    if not isinstance(case_name, str):
        raise ValueError("Workspace case name must be text")
    supplied_name = data.get("name", data.get("case", ""))
    if supplied_name is not None and not isinstance(supplied_name, str):
        raise ValueError("Case name must be text")
    if case_name and supplied_name and case_name != supplied_name:
        raise ValueError("Workspace records belong to a different case")
    for sid, record in investigations.items():
        if not isinstance(record, dict):
            raise ValueError("Stored investigation records must be valid objects")
        core.validate_state(record)
        if record["issue_id"] != sid:
            raise ValueError("An investigation must belong to its workspace story ID")

    rows, seen = [], set()
    for story in stories:
        if not isinstance(story, dict):
            raise ValueError("Each workspace story must contain an object")
        sid, title, kind = story.get("id"), story.get("title"), story.get("kind")
        if not isinstance(sid, str) or not sid.strip() or sid in seen:
            raise ValueError("Workspace story IDs must be nonempty and unique")
        if not isinstance(title, str) or not title.strip() or not isinstance(kind, str) or kind not in _KINDS:
            raise ValueError("Each workspace story needs a title and a supported kind")
        seen.add(sid)
        rows.append({"id": sid, "title": title, "kind": kind, **topic_status(investigations.get(sid))})
    return rows
