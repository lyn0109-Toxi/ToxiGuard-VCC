"""Session-only method versions, analytical runs and traceable source decisions.

All public mutations return a deep copy; callers must assign the returned state.
Saving a record never confirms its sources. ``record_review`` is an explicit,
separate action and a calculation result never changes source-review status.
Only standard-library modules are used; this module performs no I/O or requests.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
import json
from math import isfinite
from typing import Any
from uuid import uuid4

BUILD = "evidence-workbench-1"
BASIS_OPTIONS = ("unknown", "solution", "api_mass", "product_mass", "material_mass", "daily_exposure", "area_percent", "other")
QUALIFIERS = ("exact", "below_lod", "below_loq", "lt", "le", "gt", "ge", "not_detected", "text")
CALCULATION_STATUSES = ("unassessed", "pass", "review", "info")
CLAIM_STATUSES = ("active", "superseded", "withdrawn")
SOURCE_STATUSES = ("unconfirmed", "confirmed", "stale")
METHOD_FIELDS = ("name", "source_system", "source", "version", "location", "effective_date", "product", "batch_scope", "stage", "site", "issuer", "scope", "notes", "change_summary", "previous_method_id")
RUN_FIELDS = ("run_label", "method_id", "batch", "product", "stage", "site", "issuer", "lab", "analysis_date", "source", "version", "location", "scope", "notes", "calculation_status", "calculation_note")
CLAIM_FIELDS = ("subject", "field", "scope", "value", "unit", "basis", "source", "version", "location", "excerpt", "method_id", "run_id", "issuer", "claim_status", "notes")
_COLLECTIONS = {"method": "methods", "run": "runs", "claim": "claims"}
_CENSORED = {"not_detected", "below_lod", "below_loq"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _text(value: Any, limit: int = 12000) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list, tuple, bytes, bytearray)):
        raise ValueError("Expected text or a scalar value")
    result = str(value).strip()
    if len(result) > limit:
        raise ValueError(f"Text exceeds {limit} characters")
    return result


def _hash(value: Any) -> str:
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def _number(value: Any, field: str) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise ValueError(field + " must be a finite nonnegative number")
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(field + " must be a finite nonnegative number") from exc
    if not isfinite(result) or result < 0:
        raise ValueError(field + " must be a finite nonnegative number")
    return result


def _iso(value: str, field: str) -> None:
    if value:
        try:
            if len(value) != 10 or value[4] != "-" or value[7] != "-":
                raise ValueError("Use the extended ISO date form")
            date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(field + " must be YYYY-MM-DD") from exc


def new_workbench() -> dict[str, Any]:
    return {"schema": 1, "build": BUILD, "session_only": True, "methods": {}, "runs": {}, "claims": {}, "conflicts": {}, "history": [], "last_saved": None}


def _check(state: dict[str, Any]) -> None:
    if not isinstance(state, dict) or state.get("schema") != 1 or any(not isinstance(state.get(key), dict) for key in (*_COLLECTIONS.values(), "conflicts")) or not isinstance(state.get("history"), list):
        raise ValueError("Unsupported evidence workbench state")


def _get(state: dict[str, Any], kind: str, id: str) -> dict[str, Any]:
    if kind not in _COLLECTIONS or id not in state[_COLLECTIONS[kind]]:
        raise ValueError("Unknown " + kind + " record")
    return state[_COLLECTIONS[kind]][id]


def _data(record: dict[str, Any], kind: str) -> dict[str, Any]:
    fields = {"method": METHOD_FIELDS, "run": RUN_FIELDS, "claim": CLAIM_FIELDS}[kind]
    result = {key: record.get(key, "") for key in fields}
    if kind == "run":
        result.update(observation=record["observation"], method_snapshot=record.get("method_snapshot"))
    if kind == "claim":
        result.update(method_snapshot=record.get("method_snapshot"), run_snapshot=record.get("run_snapshot"))
    return result


def _dependencies(state: dict[str, Any], kind: str, record: dict[str, Any]) -> dict[str, Any]:
    result = {}
    method_id = record.get("method_id") if kind != "method" else ""
    if method_id:
        method = _get(state, "method", method_id)
        result["method"] = _data(method, "method")
    if kind == "claim" and record.get("run_id"):
        run = _get(state, "run", record["run_id"])
        result["run"] = [_data(run, "run"), _dependencies(state, "run", run)]
    return result


def _signature(state: dict[str, Any], kind: str, record: dict[str, Any]) -> str:
    return _hash([_data(record, kind), _dependencies(state, kind, record)])


def _history(state: dict[str, Any], event: str, kind: str, id: str, previous: Any, reason: str = "") -> None:
    state["history"].append({"event": event, "kind": kind, "id": id, "at": _now(), "reason": reason, "previous": deepcopy(previous)})


def _invalidate(state: dict[str, Any], kind: str, record: dict[str, Any], reason: str) -> None:
    if record.get("review"):
        _history(state, "review_invalidated", kind, record["id"], record["review"], reason)
    record["review"] = None
    record["invalidation"] = reason
    record["source_status"] = "stale"


def _sync(state: dict[str, Any]) -> None:
    # Keep the original snapshots; a change is not an implicit adoption of a new method.
    for kind, collection in _COLLECTIONS.items():
        for record in state[collection].values():
            review = record.get("review")
            if review and review["fingerprint"] != _signature(state, kind, record):
                _invalidate(state, kind, record, "Record, linked method or linked run changed; review again.")
            record["source_status"] = "confirmed" if record.get("review") else "stale" if record.get("invalidation") else "unconfirmed"
            record["recheck_required"] = bool(record.get("invalidation"))
            if kind in {"run", "claim"} and record.get("method_id"):
                current = _get(state, "method", record["method_id"])
                snapshot = record.get("method_snapshot", {})
                record["method_link_status"] = "current" if snapshot and snapshot.get("revision") == current["revision"] else "changed"
            if kind == "run":
                method = _get(state, "method", record["method_id"])
                record["scope_issues"] = [field for field in ("product", "stage", "site") if method.get(field) and record.get(field) and method[field].casefold() != record[field].casefold()]
            if kind == "claim" and record.get("run_id"):
                run = _get(state, "run", record["run_id"])
                record["run_link_status"] = "current" if record.get("run_snapshot", {}).get("revision") == run["revision"] else "changed"
    _sync_conflicts(state)


def _sync_conflicts(state: dict[str, Any]) -> None:
    groups: dict[str, list[dict[str, Any]]] = {}
    for claim in state["claims"].values():
        if claim["claim_status"] == "active":
            key = _hash([claim["subject"], claim["field"], claim["scope"]])[:24]
            groups.setdefault(key, []).append(claim)
    for key, claims in groups.items():
        id = "conflict_" + key
        different = len({_hash([c["value"], c["unit"], c["basis"]]) for c in claims}) > 1
        old = state["conflicts"].get(id)
        if not different and not old:
            continue
        conflict = old or {"id": id, "subject": claims[0]["subject"], "field": claims[0]["field"], "scope": claims[0]["scope"], "resolution": None, "selected_value": None, "status": "unresolved"}
        conflict["claim_ids"] = [c["id"] for c in claims]
        signatures = {c["id"]: _signature(state, "claim", c) for c in claims}
        resolution = conflict.get("resolution")
        if resolution and resolution["fingerprints"] != signatures:
            _history(state, "resolution_invalidated", "conflict", id, resolution, "Candidate content, source or dependency changed.")
            conflict["resolution"] = None
            conflict["selected_value"] = None
            conflict["invalidation"] = "Candidate content, source or dependency changed; resolve again."
        conflict["status"] = "no_conflict" if not different else "resolved" if conflict.get("resolution") else "stale" if conflict.get("invalidation") else "unresolved"
        state["conflicts"][id] = conflict
    for conflict in state["conflicts"].values():
        key = conflict["id"].removeprefix("conflict_")
        if key not in groups:
            if conflict.get("resolution"):
                _history(state, "resolution_invalidated", "conflict", conflict["id"], conflict["resolution"], "No active candidates remain.")
            conflict.update(status="no_conflict", claim_ids=[], resolution=None, selected_value=None)


def _saved(state: dict[str, Any], kind: str, data: dict[str, Any], id: str | None) -> dict[str, Any]:
    collection = state[_COLLECTIONS[kind]]
    if id is not None and id not in collection:
        raise ValueError("Cannot update an unknown " + kind)
    old = collection.get(id)
    if old and _data(old, kind) == _data(data, kind):
        state["last_saved"] = {"kind": kind, "id": id}
        return state
    id = id or kind + "_" + uuid4().hex
    if old:
        _history(state, "record_changed", kind, id, old)
    data.update(id=id, revision=(old["revision"] + 1) if old else 1, created_at=old["created_at"] if old else _now(), updated_at=_now(), review=None, source_status="stale" if old else "unconfirmed", invalidation="Record changed; review again." if old else "", recheck_required=bool(old))
    collection[id] = data
    if old:
        # Explicitly invalidate even unreviewed linked records so a UI shows the recheck.
        for run in state["runs"].values():
            if kind == "method" and run.get("method_id") == id:
                _invalidate(state, "run", run, "Linked method metadata changed; original snapshot retained.")
        for claim in state["claims"].values():
            indirect = kind == "method" and claim.get("run_id") and state["runs"][claim["run_id"]].get("method_id") == id
            if (kind == "method" and claim.get("method_id") == id) or (kind == "run" and claim.get("run_id") == id) or indirect:
                _invalidate(state, "claim", claim, "Linked method or analytical run changed; original snapshot retained.")
    _sync(state)
    state["last_saved"] = {"kind": kind, "id": id}
    return state


def save_method(state: dict[str, Any], values: dict[str, Any], id: str | None = None) -> dict[str, Any]:
    _check(state)
    result = deepcopy(state)
    prior = _get(result, "method", id) if id else {}
    record = {field: _text(values.get(field, prior.get(field, ""))) for field in METHOD_FIELDS}
    if not record["name"]:
        record["name"] = _text(values.get("method_name", ""))
    if not record["name"]:
        raise ValueError("Method name is required")
    _iso(record["effective_date"], "effective_date")
    previous = record["previous_method_id"]
    visited = {id} if id else set()
    while previous:
        if previous in visited:
            raise ValueError("Method version lineage must not contain a cycle")
        visited.add(previous)
        previous = _get(result, "method", previous).get("previous_method_id", "")
    return _saved(result, "method", record, id)


def _observation(values: dict[str, Any]) -> dict[str, Any]:
    qualifier = _text(values.get("qualifier", "exact"))
    qualifier = {"ND": "not_detected", "N/D": "not_detected", "BDL": "below_lod", "BQL": "below_loq", "NUMERIC": "exact"}.get(qualifier.upper(), qualifier.lower())
    if qualifier not in QUALIFIERS:
        raise ValueError("Unknown observation qualifier")
    basis = _text(values.get("basis", "unknown")) or "unknown"
    if basis not in BASIS_OPTIONS:
        raise ValueError("Unknown observation basis")
    result = {key: _text(values.get(key, "")) for key in ("reported_text", "unit", "basis_note", "analyte", "notes")}
    result.update(qualifier=qualifier, basis=basis)
    for field in ("value", "lod", "loq", "estimated_value"):
        result[field] = _number(values.get(field), field)
    if qualifier in _CENSORED and result["value"] is not None:
        raise ValueError("ND/BDL/BQL must keep value empty; use reported_text or a separate below-LOQ estimate")
    if qualifier == "text" and result["value"] is not None:
        raise ValueError("Text observations cannot contain a numerical value")
    if qualifier == "text" and not result["reported_text"]:
        raise ValueError("Text observations require reported_text")
    if qualifier in {"lt", "le", "gt", "ge"} and result["value"] is None:
        raise ValueError("An inequality requires a numerical bound")
    if result["estimated_value"] is not None and qualifier != "below_loq":
        raise ValueError("A below-LOQ estimate is separate and only applies to BQL")
    if result["lod"] is not None and result["loq"] is not None and result["lod"] > result["loq"]:
        raise ValueError("LOD must not exceed LOQ")
    if result["estimated_value"] is not None and result["loq"] is not None and result["estimated_value"] >= result["loq"]:
        raise ValueError("The below-LOQ estimate must be below LOQ")
    return result


def save_run(state: dict[str, Any], values: dict[str, Any], id: str | None = None) -> dict[str, Any]:
    _check(state)
    result = deepcopy(state)
    prior = _get(result, "run", id) if id else {}
    record = {field: _text(values.get(field, prior.get(field, ""))) for field in RUN_FIELDS}
    record["calculation_status"] = record["calculation_status"] or "unassessed"
    if record["calculation_status"] not in CALCULATION_STATUSES:
        raise ValueError("Unknown calculation status")
    if not record["batch"]:
        raise ValueError("Batch is required; runs are saved separately even for the same batch")
    method = _get(result, "method", record["method_id"])
    record["observation"] = _observation(values.get("observation", prior.get("observation", {})))
    obs = record["observation"]
    if record["calculation_status"] == "pass" and (obs["basis"] == "unknown" or not obs["unit"] or obs["qualifier"] != "exact" or obs["value"] is None):
        raise ValueError("A recorded calculation pass requires an exact numeric value, unit and known basis")
    _iso(record["analysis_date"], "analysis_date")
    same_method = prior.get("method_id") == record["method_id"]
    record["method_snapshot"] = deepcopy(prior["method_snapshot"] if same_method else method)
    return _saved(result, "run", record, id)


def save_claim(state: dict[str, Any], values: dict[str, Any], id: str | None = None) -> dict[str, Any]:
    _check(state)
    result = deepcopy(state)
    prior = _get(result, "claim", id) if id else {}
    record = {field: _text(values.get(field, prior.get(field, ""))) for field in CLAIM_FIELDS}
    record["claim_status"] = record["claim_status"] or "active"
    record["basis"] = record["basis"] or "unknown"
    if record["claim_status"] not in CLAIM_STATUSES:
        raise ValueError("Unknown claim status")
    if any(not record[field] for field in ("subject", "field", "value")):
        raise ValueError("A claim needs subject, field and candidate value")
    for kind in ("method", "run"):
        linked = record[kind + "_id"]
        snapshot_field = kind + "_snapshot"
        record[snapshot_field] = None
        if linked:
            current = _get(result, kind, linked)
            record[snapshot_field] = deepcopy(prior[snapshot_field] if prior.get(kind + "_id") == linked else current)
    if record["method_id"] and record["run_id"] and result["runs"][record["run_id"]]["method_id"] != record["method_id"]:
        raise ValueError("Claim method and run method differ")
    return _saved(result, "claim", record, id)


def refresh_run_method(state: dict[str, Any], run_id: str) -> dict[str, Any]:
    """Explicitly adopt the current method snapshot; this does not confirm review."""
    _check(state)
    result = deepcopy(state)
    run = _get(result, "run", run_id)
    values = _data(run, "run")
    values["method_snapshot"] = deepcopy(_get(result, "method", run["method_id"]))
    return _saved(result, "run", values, run_id)


def refresh_claim_links(state: dict[str, Any], claim_id: str) -> dict[str, Any]:
    """Adopt current linked snapshots explicitly, retaining the previous record in history."""
    _check(state)
    result = deepcopy(state)
    claim = _get(result, "claim", claim_id)
    values = _data(claim, "claim")
    for kind in ("method", "run"):
        if claim.get(kind + "_id"):
            values[kind + "_snapshot"] = deepcopy(_get(result, kind, claim[kind + "_id"]))
    return _saved(result, "claim", values, claim_id)


def _changed_claim_links(state: dict[str, Any], claim: dict[str, Any]) -> list[str]:
    changed = []
    for kind in ("method", "run"):
        if claim.get(kind + "_id"):
            current = _get(state, kind, claim[kind + "_id"])
            if (claim.get(kind + "_snapshot") or {}).get("revision") != current["revision"]:
                changed.append(kind)
            if kind == "run" and current.get("method_link_status") == "changed":
                changed.append("run method")
    return changed


def record_review(state: dict[str, Any], kind: str, id: str, reviewer: str, note: str) -> dict[str, Any]:
    """Record a source review, never an approval of a method or numerical result."""
    _check(state)
    result = deepcopy(state)
    _sync(result)
    record = _get(result, kind, id)
    reviewer, note = _text(reviewer), _text(note)
    if not reviewer or not note:
        raise ValueError("Source review requires reviewer and review note")
    required = ["source", "version", "location"]
    required += {"method": ["source_system", "product", "batch_scope", "stage", "site"], "run": ["product", "batch", "stage", "issuer", "lab", "analysis_date"], "claim": ["scope", "excerpt"]}[kind]
    missing = [field for field in required if not record.get(field)]
    if missing:
        raise ValueError("Source review is missing: " + ", ".join(missing))
    if kind == "run" and record.get("method_link_status") == "changed":
        raise ValueError("Review changed method metadata and explicitly refresh the run method snapshot first")
    if kind == "claim" and _changed_claim_links(result, record):
        raise ValueError("Review changed dependencies and explicitly refresh the claim links first")
    if record.get("review"):
        _history(result, "review_replaced", kind, id, record["review"])
    record["review"] = {"reviewer": reviewer, "note": note, "fingerprint": _signature(result, kind, record), "at": _now()}
    record["invalidation"] = ""
    _sync(result)
    result["last_saved"] = {"kind": kind, "id": id}
    return result


def resolve_claim(state: dict[str, Any], conflict_id: str, selected_value: Any, reviewer: str, reason: str, source_claim_ids: list[str] | None = None) -> dict[str, Any]:
    """Adjudicate a difference with cited claims; source-review states stay separate."""
    _check(state)
    result = deepcopy(state)
    _sync(result)
    if conflict_id not in result["conflicts"]:
        raise ValueError("Unknown conflict")
    conflict = result["conflicts"][conflict_id]
    reviewer, reason, selected_value = _text(reviewer), _text(reason), _text(selected_value)
    ids = list(dict.fromkeys(source_claim_ids or []))
    if not reviewer or not reason or not ids:
        raise ValueError("Resolution requires reviewer, reason and supporting source claim IDs")
    if conflict["status"] == "no_conflict" or not set(ids).issubset(conflict["claim_ids"]):
        raise ValueError("Supporting claims must belong to this active conflict")
    claims = [result["claims"][id] for id in conflict["claim_ids"]]
    supporting = [result["claims"][id] for id in ids]
    if any(_changed_claim_links(result, claim) for claim in supporting):
        raise ValueError("Supporting snapshots changed; explicitly refresh the run method and claim links before resolving")
    if not any(c["value"] == selected_value for c in supporting):
        raise ValueError("The selected value must come from a cited candidate; add a new claim for a new proposal")
    selected_claims = [c for c in supporting if c["value"] == selected_value]
    if len({(c["unit"], c["basis"]) for c in selected_claims}) > 1:
        raise ValueError("Choose one candidate unit and basis for the selected value")
    if any(any(not c[field] for field in ("source", "version", "location", "excerpt")) for c in supporting):
        raise ValueError("Supporting claims require original excerpt, source, version and location")
    if conflict.get("resolution"):
        _history(result, "resolution_replaced", "conflict", conflict_id, conflict["resolution"])
    conflict["resolution"] = {"selected_value": selected_value, "selected_unit": selected_claims[0]["unit"], "selected_basis": selected_claims[0]["basis"], "reviewer": reviewer, "reason": reason, "source_claim_ids": ids, "claim_snapshots": deepcopy(claims), "fingerprints": {c["id"]: _signature(result, "claim", c) for c in claims}, "at": _now()}
    conflict.update(selected_value=selected_value, status="resolved", invalidation="")
    result["last_saved"] = {"kind": "conflict", "id": conflict_id}
    return result


def _fresh(state: dict[str, Any]) -> dict[str, Any]:
    _check(state)
    result = deepcopy(state)
    _sync(result)
    return result


def method_rows(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [{key: record.get(key, "") for key in ("id", "name", "source_system", "version", "source", "location", "product", "batch_scope", "stage", "site", "effective_date", "source_status", "recheck_required")} for record in _fresh(state)["methods"].values()]


def run_rows(state: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for record in _fresh(state)["runs"].values():
        row = {key: record.get(key, "") for key in ("id", "run_label", "product", "batch", "method_id", "lab", "issuer", "analysis_date", "calculation_status", "source_status", "recheck_required", "method_link_status", "scope_issues")}
        row["method_version"] = record["method_snapshot"]["version"]
        row.update({key: record["observation"][key] for key in ("value", "qualifier", "unit", "basis", "reported_text", "estimated_value", "lod", "loq")})
        rows.append(row)
    return rows


def claim_rows(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [{key: record.get(key, "") for key in ("id", "subject", "field", "scope", "value", "unit", "basis", "source", "version", "location", "claim_status", "source_status", "recheck_required")} for record in _fresh(state)["claims"].values()]


def conflict_rows(state: dict[str, Any]) -> list[dict[str, Any]]:
    return [{key: deepcopy(record.get(key, "")) for key in ("id", "subject", "field", "scope", "claim_ids", "status", "selected_value", "invalidation")} for record in _fresh(state)["conflicts"].values()]


def summary(state: dict[str, Any]) -> dict[str, int]:
    current = _fresh(state)
    records = [record for key in _COLLECTIONS.values() for record in current[key].values()]
    return {"methods": len(current["methods"]), "runs": len(current["runs"]), "claims": len(current["claims"]), "conflicts": sum(c["status"] != "no_conflict" for c in current["conflicts"].values()), "unresolved_conflicts": sum(c["status"] in {"unresolved", "stale"} for c in current["conflicts"].values()), "confirmed_sources": sum(r["source_status"] == "confirmed" for r in records), "recheck_required": sum(r["recheck_required"] for r in records), "unknown_basis_runs": sum(r["observation"]["basis"] == "unknown" for r in current["runs"].values())}


def _cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
    return escape(str(value), quote=True).replace("\\", "\\\\").replace("|", "\\|").replace("`", "&#96;").replace("\r", "").replace("\n", "<br>")


def _table(headers: list[str], rows: list[list[Any]]) -> str:
    return "| " + " | ".join(headers) + " |\n| " + " | ".join("---" for _ in headers) + " |\n" + "".join("| " + " | ".join(_cell(v) for v in row) + " |\n" for row in rows)


def report_markdown(state: dict[str, Any], lang: str = "en") -> str:
    current = _fresh(state)
    ko = lang == "ko"
    title = "시험법 버전·분석 이력·출처 판정" if ko else "Method versions, analytical runs and source decisions"
    note = "입력·수치 판정·원문 검토는 독립 상태입니다. 검토 기록은 시험법 밸리데이션 또는 QC 승인이 아닙니다. 이 자료는 현재 세션에만 보관됩니다." if ko else "Input, numerical checks and source review are independent. A source-review record is not method validation or QC approval. Records are held only in this session."
    def text_number(value):
        return "—" if value is None else str(value)

    status_ko = {"unconfirmed": "미확인", "confirmed": "원문 검토 기록됨", "stale": "재검토 필요", "unassessed": "미평가", "pass": "통과 기록", "review": "검토 필요", "info": "참고", "unresolved": "미해결", "resolved": "선택 기록됨", "no_conflict": "현재 상충 없음", "current": "현재 연결", "changed": "연결 변경됨"}

    def status(value):
        return status_ko.get(value, value) if ko else value

    sections = ["## " + title, note]
    headers = ["식별자", "시험법", "출처 시스템", "버전 / 시행일", "출처 / 위치", "적용 범위", "원문 검토"] if ko else ["ID", "Method", "System", "Version / effective date", "Source / location", "Scope", "Source review"]
    rows = [[r["id"], r["name"], r["source_system"], r["version"] + " / " + r["effective_date"], r["source"] + " / " + r["location"], "; ".join(r[f] for f in ("product", "batch_scope", "stage", "site")), status(r["source_status"])] for r in current["methods"].values()]
    sections += ["### " + ("시험법 버전" if ko else "Method versions"), _table(headers, rows)]

    headers = ["식별자", "배치 / 분석", "시험법 스냅샷 / 연결", "실험실 / 분석일", "보고 원문", "값 / 한정자", "단위 / 기준", "검출한계 / 정량한계", "수치 판정 / 원문 검토", "범위 차이"] if ko else ["ID", "Batch / run", "Method snapshot / link", "Lab / date", "Reported observation", "Value / qualifier", "Unit / basis", "LOD / LOQ", "Calculation / source review", "Scope differences"]
    rows = []
    for r in current["runs"].values():
        obs = r["observation"]
        observed = text_number(obs["value"]) + " / " + obs["qualifier"]
        if obs["estimated_value"] is not None:
            observed += ("; 정량한계 미만 추정=" if ko else "; below-LOQ estimate=") + text_number(obs["estimated_value"])
        rows.append([r["id"], r["batch"] + " / " + r["run_label"], r["method_snapshot"]["version"] + " / " + status(r["method_link_status"]), r["lab"] + " / " + r["analysis_date"], obs["reported_text"], observed, obs["unit"] + " / " + obs["basis"], text_number(obs["lod"]) + " / " + text_number(obs["loq"]), status(r["calculation_status"]) + " / " + status(r["source_status"]), r["scope_issues"]])
    sections += ["### " + ("분석 이력" if ko else "Analytical runs"), _table(headers, rows)]

    headers = ["식별자", "대상 / 항목 / 범위", "후보값", "단위 / 기준", "원문 발췌", "출처 / 버전 / 위치", "원문 검토"] if ko else ["ID", "Subject / field / scope", "Candidate", "Unit / basis", "Original excerpt", "Source / version / location", "Source review"]
    rows = [[r["id"], " / ".join(r[f] for f in ("subject", "field", "scope")), r["value"], r["unit"] + " / " + r["basis"], r["excerpt"], " / ".join(r[f] for f in ("source", "version", "location")), status(r["source_status"])] for r in current["claims"].values()]
    sections += ["### " + ("출처별 주장" if ko else "Source claims"), _table(headers, rows)]

    headers = ["대상 / 항목 / 범위", "상태", "선택값 / 단위 / 기준", "검토자 / 선택 이유", "근거 주장 식별자"] if ko else ["Subject / field / scope", "Status", "Selected value / unit / basis", "Reviewer / reason", "Supporting claim IDs"]
    rows = []
    for c in current["conflicts"].values():
        resolution = c.get("resolution") or {}
        selected = " / ".join(resolution.get(field, "") for field in ("selected_value", "selected_unit", "selected_basis")) if resolution else None
        rows.append([" / ".join(c[f] for f in ("subject", "field", "scope")), status(c["status"]), selected, " / ".join(resolution.get(f, "") for f in ("reviewer", "reason")), resolution.get("source_claim_ids", [])])
    sections += ["### " + ("상충과 선택 근거" if ko else "Differences and resolution"), _table(headers, rows)]

    headers = ["기록 시각", "변경 종류", "유형 / 식별자", "사유"] if ko else ["At", "Event", "Kind / ID", "Reason"]
    rows = [[h["at"], h["event"], h["kind"] + " / " + h["id"], h["reason"]] for h in current["history"]]
    sections += ["### " + ("변경·검토 이력" if ko else "Change and review history"), _table(headers, rows)]
    return "\n\n".join(sections) + "\n"


export_markdown = report_markdown


def export_json(state: dict[str, Any]) -> bytes:
    """UTF-8 data only; includes original snapshots and invalidated decisions."""
    return json.dumps(_fresh(state), ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
