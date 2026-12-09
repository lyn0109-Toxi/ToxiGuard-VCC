"""Small, immutable investigation records, independent of value selection.

No I/O, uploads, confidence scores or automatic root-cause conclusions occur here.
Reviewers record evidence, impact and a scoped disposition explicitly. All public
mutations return a deep copy; assign the returned state to persist a change.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from math import isfinite
from typing import Any
from uuid import uuid4

BUILD = "review-investigations-1"
OUTCOMES = ("supports", "refutes", "inconclusive")
DISPOSITIONS = ("explained", "corrected", "limited")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: Any, field: str, required: bool = False) -> str:
    if not isinstance(value, str):
        raise ValueError(field + " must be text")
    value = value.strip()
    if required and not value:
        raise ValueError(field + " is required")
    if len(value) > 12000:
        raise ValueError(field + " is too long")
    return value


def _canonical(value: Any) -> str:
    def json_value(item: Any) -> None:
        if item is None or isinstance(item, (str, bool, int, float)):
            return
        if isinstance(item, list):
            for child in item:
                json_value(child)
            return
        if isinstance(item, dict) and all(isinstance(key, str) for key in item):
            for child in item.values():
                json_value(child)
            return
        raise ValueError("Inputs must use JSON objects with text keys and JSON arrays")
    try:
        json_value(value)
        return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, OverflowError, RecursionError) as exc:
        raise ValueError("Inputs must contain finite JSON data") from exc


def _hash(value: Any) -> str:
    return sha256(_canonical(value).encode("utf-8")).hexdigest()


def _scalar(value: Any) -> str | int | float:
    if isinstance(value, str):
        return _text(value, "value", True)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Selected value must be text or a finite number")
    if isinstance(value, float) and not isfinite(value):
        raise ValueError("Selected value must be text or a finite number")
    return value


def _hypothesis_data(hypothesis: dict[str, Any]) -> list[str]:
    return [hypothesis["title"], hypothesis["mechanism"], hypothesis["expected_evidence"]]


def _current_verifications(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [v for v in state["verifications"] if not v["stale"]
            and v["dependency_fingerprint"] == state["dependency_fingerprint"]
            and v["hypothesis_fingerprint"] == _hash(_hypothesis_data(state["hypotheses"][v["hypothesis_id"]]))]


def _knowledge_fingerprint(state: dict[str, Any]) -> str:
    return _hash({"dependencies": state["dependency_fingerprint"],
                  "hypotheses": {hid: _hypothesis_data(h) for hid, h in state["hypotheses"].items()},
                  "verifications": _current_verifications(state)})


def _fresh_impact(state: dict[str, Any]) -> bool:
    impact = state["impact"]
    return bool(impact and not impact["stale"]
                and impact["dependency_fingerprint"] == state["dependency_fingerprint"]
                and impact["knowledge_fingerprint"] == _knowledge_fingerprint(state))


def _closure_requirements(state: dict[str, Any], disposition: str, limitations: str) -> None:
    current = _current_verifications(state)
    if not current:
        raise ValueError("Closure requires current verification evidence")
    if not _fresh_impact(state):
        raise ValueError("Closure requires a current impact assessment")
    if disposition == "limited" and not limitations:
        raise ValueError("Limited closure requires explicit use limitations")
    if disposition == "explained" and not any(v["outcome"] == "supports" for v in current):
        raise ValueError("Explained closure requires supporting verification evidence")
    if disposition == "corrected" and not any(v["outcome"] in {"supports", "refutes"} for v in current):
        raise ValueError("Corrected closure requires conclusive verification evidence")


def validate_state(state: dict[str, Any]) -> bool:
    """Validate stored/JSON-loaded records; this does not authenticate a reviewer."""
    if not isinstance(state, dict) or type(state.get("schema")) is not int or state["schema"] != 1:
        raise ValueError("Unsupported investigation state")
    required = {"schema", "build", "id", "issue_id", "title", "scope", "status", "revision", "created_at", "updated_at",
                "dependencies", "dependency_fingerprint", "hypotheses", "verifications", "value_choice", "impact",
                "closure", "closure_history", "history", "last_saved"}
    if not required.issubset(state):
        raise ValueError("Investigation state is missing required fields")
    for field in ("id", "issue_id", "title", "created_at", "updated_at"):
        _text(state.get(field), field, True)
    _text(state.get("scope"), "scope")
    if state.get("status") not in {"open", "closed"}:
        raise ValueError("Unknown investigation status")
    if isinstance(state.get("revision"), bool) or not isinstance(state.get("revision"), int) or state["revision"] < 1:
        raise ValueError("Invalid investigation revision")
    if not isinstance(state.get("dependencies"), dict) or state.get("dependency_fingerprint") != _hash(state["dependencies"]):
        raise ValueError("Dependency fingerprint does not match inputs")
    if not isinstance(state.get("hypotheses"), dict):
        raise ValueError("Hypotheses must be keyed records")
    for hid, hypothesis in state["hypotheses"].items():
        if not isinstance(hypothesis, dict) or hid != hypothesis.get("id") or hypothesis.get("cause_status") != "candidate":
            raise ValueError("Invalid hypothesis record")
        for field in ("id", "title", "mechanism", "created_at"):
            _text(hypothesis.get(field), field, True)
        _text(hypothesis.get("expected_evidence"), "expected_evidence")
    if not isinstance(state.get("verifications"), list):
        raise ValueError("Verifications must be a list")
    ids = set()
    for verification in state["verifications"]:
        if not isinstance(verification, dict) or verification.get("id") in ids:
            raise ValueError("Invalid or duplicate verification record")
        ids.add(verification.get("id"))
        if verification.get("hypothesis_id") not in state["hypotheses"] or verification.get("outcome") not in OUTCOMES:
            raise ValueError("Verification needs a known hypothesis and outcome")
        for field in ("id", "evidence", "reviewer", "at", "dependency_fingerprint", "hypothesis_fingerprint"):
            _text(verification.get(field), field, True)
        if not isinstance(verification.get("stale"), bool):
            raise ValueError("Verification stale flag must be boolean")
        if not verification["stale"] and (verification["dependency_fingerprint"] != state["dependency_fingerprint"]
                or verification["hypothesis_fingerprint"] != _hash(_hypothesis_data(state["hypotheses"][verification["hypothesis_id"]]))):
            raise ValueError("Changed verification inputs must be marked stale")
    impact = state.get("impact")
    if impact is not None:
        if not isinstance(impact, dict) or not isinstance(impact.get("stale"), bool):
            raise ValueError("Invalid impact assessment")
        for field in ("assessment", "scope", "reviewer", "at", "dependency_fingerprint", "knowledge_fingerprint"):
            _text(impact.get(field), field, True)
        if not impact["stale"] and not _fresh_impact(state):
            raise ValueError("Changed investigation inputs require impact reassessment")
    choice = state.get("value_choice")
    if choice is not None:
        if not isinstance(choice, dict) or not isinstance(choice.get("provisional"), bool) or not isinstance(choice.get("stale"), bool):
            raise ValueError("Invalid value selection")
        _scalar(choice.get("value"))
        for field in ("reason", "reviewer", "at", "dependency_fingerprint"):
            _text(choice.get(field), field, True)
        if not choice["stale"] and choice["dependency_fingerprint"] != state["dependency_fingerprint"]:
            raise ValueError("Changed value-selection inputs must be marked stale")
    for field in ("history", "closure_history"):
        if not isinstance(state.get(field), list) or any(not isinstance(item, dict) for item in state[field]):
            raise ValueError(field + " must contain records")
    closure = state.get("closure")
    if state["status"] == "open" and closure is not None:
        raise ValueError("An open investigation cannot have an active closure")
    if state["status"] == "closed":
        if not isinstance(closure, dict) or closure.get("disposition") not in DISPOSITIONS:
            raise ValueError("A closed investigation needs a recorded disposition")
        for field in ("reason", "reviewer", "at", "dependency_fingerprint"):
            _text(closure.get(field), field, True)
        limitations = _text(closure.get("limitations"), "limitations")
        _closure_requirements(state, closure["disposition"], limitations)
        if closure["dependency_fingerprint"] != state["dependency_fingerprint"]:
            raise ValueError("Changed dependent inputs require reopening")
        if closure.get("verification_ids") != [v["id"] for v in _current_verifications(state)]:
            raise ValueError("Closure verification snapshot does not match")
        if closure.get("impact_snapshot") != impact:
            raise ValueError("Closure impact snapshot does not match")
    _canonical(state)
    return True


def new_investigation(issue_id: str, title: str, scope: str = "") -> dict[str, Any]:
    at = _now()
    state = {"schema": 1, "build": BUILD, "id": "investigation_" + uuid4().hex,
             "issue_id": _text(issue_id, "issue_id", True), "title": _text(title, "title", True),
             "scope": _text(scope, "scope"), "status": "open", "revision": 1,
             "created_at": at, "updated_at": at, "dependencies": {}, "dependency_fingerprint": _hash({}),
             "hypotheses": {}, "verifications": [], "value_choice": None, "impact": None,
             "closure": None, "closure_history": [], "history": [], "last_saved": None}
    validate_state(state)
    return state


def _copy(state: dict[str, Any]) -> dict[str, Any]:
    validate_state(state)
    return deepcopy(state)


def _event(state: dict[str, Any], event: str, details: dict[str, Any]) -> None:
    state["revision"] += 1
    state["updated_at"] = _now()
    state["history"].append({"event": event, "at": state["updated_at"], "revision": state["revision"], "details": deepcopy(details)})


def _reopen(state: dict[str, Any], reason: str) -> None:
    if state["status"] == "closed":
        state["closure_history"].append(deepcopy(state["closure"]))
        state["closure"] = None
        state["status"] = "open"
        _event(state, "investigation_reopened", {"reason": reason})


def _invalidate_impact(state: dict[str, Any]) -> None:
    if state["impact"]:
        state["impact"]["stale"] = True


def add_hypothesis(state: dict[str, Any], title: str, mechanism: str, expected_evidence: str = "") -> dict[str, Any]:
    result = _copy(state)
    data = [_text(title, "title", True), _text(mechanism, "mechanism", True), _text(expected_evidence, "expected_evidence")]
    for hid, hypothesis in result["hypotheses"].items():
        if _hypothesis_data(hypothesis) == data:
            result["last_saved"] = {"kind": "hypothesis", "id": hid}
            return result
    _reopen(result, "A competing hypothesis was added")
    _invalidate_impact(result)
    hid = "hypothesis_" + uuid4().hex
    result["hypotheses"][hid] = {"id": hid, "title": data[0], "mechanism": data[1],
                                  "expected_evidence": data[2], "cause_status": "candidate", "created_at": _now()}
    _event(result, "hypothesis_added", {"hypothesis_id": hid})
    result["last_saved"] = {"kind": "hypothesis", "id": hid}
    validate_state(result)
    return result


def record_verification(state: dict[str, Any], hypothesis_id: str, outcome: str, evidence: str, reviewer: str) -> dict[str, Any]:
    result = _copy(state)
    if hypothesis_id not in result["hypotheses"]:
        raise ValueError("Unknown hypothesis")
    if outcome not in OUTCOMES:
        raise ValueError("Unknown verification outcome")
    evidence, reviewer = _text(evidence, "evidence", True), _text(reviewer, "reviewer", True)
    _reopen(result, "New verification evidence was recorded")
    _invalidate_impact(result)
    vid = "verification_" + uuid4().hex
    result["verifications"].append({"id": vid, "hypothesis_id": hypothesis_id, "outcome": outcome,
                                    "evidence": evidence, "reviewer": reviewer, "at": _now(), "stale": False,
                                    "dependency_fingerprint": result["dependency_fingerprint"],
                                    "hypothesis_fingerprint": _hash(_hypothesis_data(result["hypotheses"][hypothesis_id]))})
    _event(result, "verification_recorded", {"verification_id": vid, "hypothesis_id": hypothesis_id})
    result["last_saved"] = {"kind": "verification", "id": vid}
    validate_state(result)
    return result


def choose_value(state: dict[str, Any], value: Any, reason: str, reviewer: str, provisional: bool = True) -> dict[str, Any]:
    """Choose a value; never alter hypotheses, impact, cause or closure status."""
    result = _copy(state)
    if not isinstance(provisional, bool):
        raise ValueError("provisional must be boolean")
    choice = {"value": _scalar(value), "reason": _text(reason, "reason", True),
              "reviewer": _text(reviewer, "reviewer", True), "provisional": provisional,
              "at": _now(), "stale": False, "dependency_fingerprint": result["dependency_fingerprint"]}
    previous = result["value_choice"]
    result["value_choice"] = choice
    _event(result, "value_selected", {"previous": previous, "provisional": provisional})
    result["last_saved"] = {"kind": "value_choice", "id": result["id"]}
    validate_state(result)
    return result


def record_impact(state: dict[str, Any], assessment: str, scope: str, reviewer: str) -> dict[str, Any]:
    result = _copy(state)
    impact = {"assessment": _text(assessment, "assessment", True), "scope": _text(scope, "scope", True),
              "reviewer": _text(reviewer, "reviewer", True), "at": _now(), "stale": False,
              "dependency_fingerprint": result["dependency_fingerprint"],
              "knowledge_fingerprint": _knowledge_fingerprint(result)}
    _reopen(result, "The impact assessment was updated")
    previous = result["impact"]
    result["impact"] = impact
    _event(result, "impact_recorded", {"previous": previous})
    result["last_saved"] = {"kind": "impact", "id": result["id"]}
    validate_state(result)
    return result


def close_investigation(state: dict[str, Any], disposition: str, reason: str, reviewer: str, limitations: str = "") -> dict[str, Any]:
    result = _copy(state)
    if disposition not in DISPOSITIONS:
        raise ValueError("Unknown investigation disposition")
    reason, reviewer = _text(reason, "reason", True), _text(reviewer, "reviewer", True)
    limitations = _text(limitations, "limitations")
    _closure_requirements(result, disposition, limitations)
    if result["closure"]:
        result["closure_history"].append(deepcopy(result["closure"]))
    result["closure"] = {"disposition": disposition, "reason": reason, "reviewer": reviewer,
                           "limitations": limitations, "at": _now(),
                           "dependency_fingerprint": result["dependency_fingerprint"],
                           "verification_ids": [v["id"] for v in _current_verifications(result)],
                           "impact_snapshot": deepcopy(result["impact"])}
    result["status"] = "closed"
    _event(result, "investigation_closed", {"disposition": disposition})
    result["last_saved"] = {"kind": "closure", "id": result["id"]}
    validate_state(result)
    return result


def update_dependencies(state: dict[str, Any], inputs: dict[str, Any], reason: str = "") -> dict[str, Any]:
    """Bind source/method/basis snapshots; changed inputs reopen stale reviews."""
    result = _copy(state)
    if not isinstance(inputs, dict):
        raise ValueError("Dependent inputs must be a JSON object")
    fingerprint = _hash(inputs)
    reason = _text(reason, "reason")
    if fingerprint == result["dependency_fingerprint"]:
        return result
    previous = deepcopy(result["dependencies"])
    _reopen(result, "Dependent source, method or scope inputs changed")
    result["dependencies"] = deepcopy(inputs)
    result["dependency_fingerprint"] = fingerprint
    for verification in result["verifications"]:
        verification["stale"] = True
    _invalidate_impact(result)
    if result["value_choice"]:
        result["value_choice"]["stale"] = True
    _event(result, "dependencies_changed", {"previous": previous, "reason": reason})
    result["last_saved"] = {"kind": "dependencies", "id": result["id"]}
    validate_state(result)
    return result


def reopen_investigation(state: dict[str, Any], reason: str, reviewer: str) -> dict[str, Any]:
    result = _copy(state)
    reason, reviewer = _text(reason, "reason", True), _text(reviewer, "reviewer", True)
    _reopen(result, reason)
    _event(result, "reopen_review_recorded", {"reason": reason, "reviewer": reviewer})
    validate_state(result)
    return result


def hypothesis_assessment(state: dict[str, Any], hypothesis_id: str) -> str:
    """Summarize evidence direction, never declare a confirmed cause."""
    validate_state(state)
    if hypothesis_id not in state["hypotheses"]:
        raise ValueError("Unknown hypothesis")
    outcomes = {v["outcome"] for v in _current_verifications(state) if v["hypothesis_id"] == hypothesis_id}
    if "supports" in outcomes and "refutes" in outcomes:
        return "mixed"
    if "supports" in outcomes:
        return "supported"
    if "refutes" in outcomes:
        return "refuted"
    return "inconclusive" if outcomes else "untested"


def summary(state: dict[str, Any]) -> dict[str, Any]:
    validate_state(state)
    current = _current_verifications(state)
    return {"status": state["status"], "hypotheses": len(state["hypotheses"]),
            "current_verifications": len(current), "stale_verifications": len(state["verifications"]) - len(current),
            "value_selected": state["value_choice"] is not None,
            "provisional_value": bool(state["value_choice"] and state["value_choice"]["provisional"]),
            "impact_current": _fresh_impact(state),
            "disposition": state["closure"]["disposition"] if state["closure"] else None,
            "hypothesis_assessments": {hid: hypothesis_assessment(state, hid) for hid in state["hypotheses"]}}


def export_json(state: dict[str, Any]) -> bytes:
    validate_state(state)
    return json.dumps(state, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")


def import_json(payload: str | bytes) -> dict[str, Any]:
    if not isinstance(payload, (str, bytes)):
        raise ValueError("Investigation JSON must be text or UTF-8 bytes")
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result
    try:
        state = json.loads(payload, object_pairs_hook=pairs,
                           parse_constant=lambda _: (_ for _ in ()).throw(ValueError("Nonfinite JSON value")))
    except (ValueError, TypeError, UnicodeDecodeError, RecursionError) as exc:
        raise ValueError("Invalid investigation JSON") from exc
    validate_state(state)
    return deepcopy(state)
