"""D-7 request evidence. Pure functions, no persistent storage or per-case predictions."""
from datetime import datetime, timedelta, timezone
import csv
from io import StringIO
import re

from document_risk import BUILD
from document_intake import SECTION_CATALOG

SECTIONS = tuple(item['id'] for item in SECTION_CATALOG)
SUPPORTED_BUILDS = (BUILD, "document-alerts-2.3")
MAX_ROWS = 5000
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}")

COLUMNS = ("request_id","project_key","snapshot_at","original_due_at",
           "required_open_at_snapshot","ctd_section","days_open","n_missing",
           "evidence_candidate","detector_build","first_complete_receipt_at",
           "cancelled_at","extended_due_at","complete_followup_through",
           "adjudicated_at","data_lock_at","first_action_at","recorded_at")


class MixedHistory(ValueError):
    """Synthetic and operational requests must stay in separate registers."""


def is_demo(rows):
    kinds = {r["project_key"].upper().startswith("DEMO-") or
             r["request_id"].upper().startswith("SIM-") for r in rows}
    if len(kinds) > 1:
        raise MixedHistory
    return True in kinds


def entry_timing(r):
    """Compare first entry with the original deadline and any earlier outcome.

    An imported timestamp is self-reported. Never infer it from D-7 or the last edit.
    """
    if not r.get("recorded_at"):
        return "unknown"
    first = min(stamp(r[k]) for k in ("original_due_at","first_complete_receipt_at",
                                      "cancelled_at") if r[k])
    return "early" if stamp(r["recorded_at"]) < first else "late"

def stamp(value):
    x = datetime.fromisoformat(value)
    if x.utcoffset() is None:
        raise ValueError("Each timestamp needs an explicit UTC offset.")
    return x.astimezone(timezone.utc)

def outcome(row):
    """Label a verified request record, treating incomplete histories as unknown.
    Outcome fields are for endpoint construction only. Do not use them as inputs.
    """
    if not row.get('request_id') or not row.get('project_key'):
        raise ValueError("Missing key")
    if not all(row.get(k) for k in ("snapshot_at","original_due_at","data_lock_at")):
        return "unknown"
    due, t0, lock = (stamp(row[k]) for k in ("original_due_at","snapshot_at","data_lock_at"))
    if due - t0 != timedelta(days=7):
        return "excluded_window"
    if t0 > lock:
        return "unknown"
    status = row.get("required_open_at_snapshot")
    if status=="no":
        return "excluded_ineligible"
    if status!="yes" or lock < due:
        return "unknown"
    if not row.get("adjudicated_at") or not row.get("complete_followup_through"):
        return "unknown"
    checked, through = (stamp(row[k]) for k in ("adjudicated_at","complete_followup_through"))
    if not due <= through <= checked <= lock:
        return "unknown"
    cancellation = stamp(row["cancelled_at"]) if row.get("cancelled_at") else None
    receipt = stamp(row["first_complete_receipt_at"]) if row.get("first_complete_receipt_at") else None
    if any(x and (x<=t0 or x>through) for x in [receipt,cancellation]):
        return "review_conflict"
    if cancellation and receipt:
        return "review_conflict"
    if cancellation and cancellation<=due:
        return "excluded_cancelled"
    # Original agreed deadline remains fixed even if a later extension is granted.
    if receipt and receipt<=due:
        return "on_time"
    return "missed"


def evidence_hint(screen):
    """A human must verify the source and timestamp before recording a value."""
    if not screen or not screen.get("ml_available"):
        return "unknown"
    if screen["counts"].get("evidence"):
        return "yes"
    return "unknown" if screen.get("limited") else "no"


def validate(r, now):
    if any(not isinstance(r.get(k),str) for k in COLUMNS):
        raise ValueError("Incomplete row")
    if any(not ID.fullmatch(r[k]) for k in ("project_key", "request_id", "detector_build")):
        raise ValueError("Invalid identifier")
    if r["ctd_section"] not in SECTIONS:
        raise ValueError("Unknown section")
    if any(r[k] not in ("yes","no","unknown") for k in ("required_open_at_snapshot","evidence_candidate")):
        raise ValueError("Unknown status")
    for k in ("n_missing","days_open"):
        if r[k] and not re.fullmatch("[0-9]{1,5}",r[k]):
            raise ValueError("Invalid count")
    for key in COLUMNS:
        if key.endswith(("_at","_through")) and r[key]:
            if len(r[key]) > 40 or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9:.]+(?:Z|[+-][0-9]{2}:[0-9]{2})",r[key]):
                raise ValueError("Use an ISO timestamp with timezone")
            try:
                when=stamp(r[key])
            except OverflowError as exc:
                raise ValueError("Invalid timestamp") from exc
            if key not in ("original_due_at","extended_due_at") and when > now:
                raise ValueError("Observation from the future")
    start, due = stamp(r["snapshot_at"]), stamp(r["original_due_at"])
    if due-start != timedelta(days=7):
        raise ValueError("Not D-7")
    if r["extended_due_at"] and stamp(r["extended_due_at"])<=due:
        raise ValueError("Extension must follow the original deadline")
    for key in ("recorded_at","first_action_at","cancelled_at","first_complete_receipt_at","complete_followup_through",
                "adjudicated_at","data_lock_at"):
        if r[key] and stamp(r[key]) < start:
            raise ValueError("Event before snapshot")
        if r[key] and r["data_lock_at"] and stamp(r[key])>stamp(r["data_lock_at"]):
            raise ValueError("Event after data lock")
    return r


def snapshot(project, request, due, section, days, missing, alert, now, *, build=BUILD):
    r=dict.fromkeys(COLUMNS,"")
    r.update(project_key=project.strip(), request_id=request.strip(), original_due_at=due.isoformat(),
             snapshot_at=(due-timedelta(days=7)).isoformat(), required_open_at_snapshot="yes",
             ctd_section=section, days_open=str(days), n_missing=str(missing), evidence_candidate=alert,
             detector_build=build, recorded_at=now.isoformat(), data_lock_at=now.isoformat())
    return validate(r,now)


def append(rows, r):
    if len(rows)>=MAX_ROWS or any((x["project_key"],x["request_id"])==(r["project_key"],r["request_id"]) for x in rows):
        raise ValueError("Duplicate request or full register")
    result = [*rows, r]
    is_demo(result)
    return result


def follow_up(row, event, at, now):
    """Explicit outcome acknowledgement. A reminder or extension never closes a request."""
    if outcome(row)!="unknown" or row["required_open_at_snapshot"]!="yes":
        raise ValueError("Closed or excluded request")
    due = stamp(row["original_due_at"])
    if at <= stamp(row["snapshot_at"]) or (event!="extended" and at>now):
        raise ValueError("Check the event time")
    r = dict(row, data_lock_at=now.isoformat())
    if event in ("action","extended"):
        key = "first_action_at" if event=="action" else "extended_due_at"
        if r[key]:
            raise ValueError("Already recorded")
        r[key]=at.isoformat()
    elif event in ("received","cancelled","missing","confirm"):
        if event in ("received","cancelled"):
            key="first_complete_receipt_at" if event=="received" else "cancelled_at"
            if r["first_complete_receipt_at"] or r["cancelled_at"]:
                raise ValueError("Outcome already recorded")
            r[key]=at.isoformat()
        else:
            if now<due or (event=="missing" and (r["first_complete_receipt_at"] or r["cancelled_at"])):
                raise ValueError("Verify at or after deadline")
            if event=="confirm" and not (r["first_complete_receipt_at"] or r["cancelled_at"]):
                raise ValueError("No previous event")
        r.update(complete_followup_through=now.isoformat(), adjudicated_at=now.isoformat())
    else:
        raise ValueError("Unknown follow-up")
    return validate(r,now)


def status(r,now):
    result=outcome(r)
    if result!="unknown" or r["required_open_at_snapshot"]!="yes":
        return result
    if r["cancelled_at"] or r["first_complete_receipt_at"]:
        return "waiting" if now < stamp(r["original_due_at"]) else "confirm"
    return "due" if stamp(r["original_due_at"])>=now else "verify"


def history_csv(rows):
    out=StringIO(newline="")
    writer=csv.DictWriter(out,fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def load_history(raw,now):
    if len(raw)>4_000_000:
        raise ValueError("Too large")
    try:
        reader=csv.DictReader(StringIO(raw.decode("utf-8-sig")),strict=True)
        if tuple(reader.fieldnames or ()) not in (COLUMNS, COLUMNS[:-1], COLUMNS[:-2]):
            raise ValueError("Unexpected columns")
        rows=[]
        seen=set()
        for row in reader:
            row.setdefault("first_action_at","")
            row.setdefault("recorded_at","")
            key=(row["project_key"],row["request_id"])
            if None in row or len(rows)>=MAX_ROWS or key in seen:
                raise ValueError("Check row count and duplicates")
            seen.add(key)
            rows.append(validate(row,now))
        is_demo(rows)
        return rows
    except csv.Error as exc:
        raise ValueError("Invalid CSV") from exc


def _extends(old, new):
    """Only an open row can progress. Never infer a correction from file order."""
    if outcome(old) != "unknown" or old["required_open_at_snapshot"] != "yes":
        return False
    if not old["data_lock_at"] or not new["data_lock_at"] or outcome(new) == "review_conflict":
        return False
    if stamp(new["data_lock_at"]) <= stamp(old["data_lock_at"]):
        return False
    events = {"first_action_at","extended_due_at","first_complete_receipt_at","cancelled_at"}
    checkpoints = {"adjudicated_at","complete_followup_through","data_lock_at"}
    for k in COLUMNS:
        if old[k] == new[k] or (k in events and not old[k]):
            continue
        if k in checkpoints and new[k] and (not old[k] or stamp(new[k]) >= stamp(old[k])):
            continue
        return False
    if new["first_complete_receipt_at"] and new["cancelled_at"]:
        return False
    return True


def merge_history(rows, incoming):
    """Preview validated CSV records. Commit the whole plan or leave the session intact."""
    is_demo([*rows, *incoming])
    index = {(r["project_key"], r["request_id"]): r for r in rows}
    plan = dict(added=0, updated=0, duplicate=0, older=0, conflicts=[], rows=rows)
    for r in incoming:
        key = r["project_key"], r["request_id"]
        current = index.get(key)
        if current is None:
            plan["added"] += 1
        elif r == current:
            plan["duplicate"] += 1
            continue
        elif _extends(current, r):
            plan["updated"] += 1
        elif _extends(r, current):
            plan["older"] += 1
            continue
        else:
            plan["conflicts"].append(key)
            continue
        index[key] = r
    if len(index) > MAX_ROWS:
        raise ValueError("Full register")
    if not plan["conflicts"]:
        plan["rows"] = list(index.values())
    return plan


def alert_review(rows, now, build=BUILD, *, early_only=False):
    """Relate a recorded D-7 evidence alert to an original-deadline outcome.

    Case indices refer to the caller's register and stay in the current session.
    Alert status and outcome must both be known to enter the matched fraction.
    """
    demo = is_demo(rows)
    counts = {k: dict(on_time=0, missed=0, pending=0) for k in ("yes","no","unknown")}
    cases = {k: [] for k in ("unflagged", "pending", "unknown", "flagged_on_time", "flagged_missed")}
    for i, r in enumerate(rows):
        if (build not in SUPPORTED_BUILDS or r["detector_build"] != build
                or r["required_open_at_snapshot"] != "yes" or stamp(r["original_due_at"]) > now
                or (early_only and entry_timing(r) != "early")):
            continue
        label = outcome(r)
        if label not in ("on_time", "missed", "unknown"):
            continue
        signal = r["evidence_candidate"]
        counts[signal]["pending" if label == "unknown" else label] += 1
        if label == "unknown":
            cases["pending"].append(i)
        elif signal == "unknown":
            cases["unknown"].append(i)
        elif signal == "yes":
            cases["flagged_" + label].append(i)
        elif label == "missed":
            cases["unflagged"].append(i)

    hit = counts["yes"]["missed"]
    total = hit + counts["no"]["missed"]
    pending_yes, pending_no = counts["yes"]["pending"], counts["no"]["pending"]
    # Extremes if only unflagged or only flagged pending cases eventually miss.
    # This is a what-if calculation, not a confidence interval or a forecast.
    bounds = None
    if total and (pending_yes or pending_no):
        bounds = (hit / (total + pending_no), (hit + pending_yes) / (total + pending_yes))
    return dict(build=build, demo=demo, early_only=early_only, counts=counts,
                cases=cases, matched=(hit, total), pending_range=bounds)


def collection_summary(rows, now, build=BUILD):
    """Observed counts for due requests. Keep missing follow-up visible by signal."""
    return alert_review(rows, now, build)["counts"]


def alert_summary_csv(view):
    """Export counts only, with no request identifiers, times, or source text."""
    if view["build"] not in SUPPORTED_BUILDS:
        raise ValueError("Unverified detector")
    out = StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(("source","detector_build","entry_filter","evidence_alert","missed","on_time","pending"))
    for signal in ("yes","no","unknown"):
        group = view["counts"][signal]
        writer.writerow(("DEMO_ONLY" if view["demo"] else "REGISTER", view["build"],
                         "before_outcome_and_due" if view["early_only"] else "all_entries",
                         signal, group["missed"], group["on_time"], group["pending"]))
    return out.getvalue().encode("utf-8-sig")


def demo_history(*, followups=False, resolved=False):
    """Synthetic hand-offs, ending with adjudication of a previously pending request."""
    due = datetime(2025, 11, 10, 18, tzinfo=timezone(timedelta(hours=9)))
    start, checked = due - timedelta(days=7), due + timedelta(days=1)
    rows = [snapshot("DEMO-D7", f"SIM-{i}", due, "CTD.3.2.P.5", i, 1,
                     "yes" if i in (1, 3) else "no", start) for i in range(1, 5)]
    if followups or resolved:
        rows[0] = follow_up(rows[0], "missing", checked, checked)
        for i in (1, 2):
            rows[i] = follow_up(rows[i], "received", due-timedelta(hours=i), checked)
        late = snapshot("DEMO-D7", "SIM-5", due, "CTD.3.2.P.5", 5, 1, "no", due+timedelta(hours=2))
        rows.append(follow_up(late, "missing", checked, checked))
    if resolved:
        # The corrected receipt log shows complete receipt six hours after the original deadline.
        rows[3] = follow_up(rows[3], "received", due + timedelta(hours=6), checked + timedelta(days=1))
    return rows


def _partition(rows, build):
    """Group by original snapshot time. Give later blocks their own projects.

    Each request has one primary exclusion reason. Never pool detector versions
    or use an unconfirmed outcome or unknown signal as a negative observation.
    """
    is_demo(rows)
    excluded = dict.fromkeys(("version", "scope", "conflict", "unconfirmed", "missing_inputs",
                              "unknown_signal", "overlap", "late"), 0)
    pool = []
    for r in rows:
        if build not in SUPPORTED_BUILDS or r["detector_build"] != build:
            excluded["version"] += 1
            continue
        label = outcome(r)
        if label.startswith("excluded"):
            excluded["scope"] += 1
        elif label == "review_conflict":
            excluded["conflict"] += 1
        elif label not in ("on_time", "missed"):
            excluded["unconfirmed"] += 1
        elif not r["days_open"] or not r["n_missing"] or int(r["n_missing"]) < 1:
            excluded["missing_inputs"] += 1
        elif r["evidence_candidate"] not in ("yes", "no"):
            excluded["unknown_signal"] += 1
        else:
            pool.append(r)
    pool.sort(key=lambda r: (stamp(r["snapshot_at"]), r["project_key"], r["request_id"]))
    groups = ([], [], [])
    if pool:
        a, b = [stamp(pool[len(pool)*i//5]["snapshot_at"]) for i in (3, 4)]
        used = set()
        # Do not split simultaneous snapshots or reuse a project from a later block.
        for i, end in ((2, None), (1, b), (0, a)):
            for r in pool:
                snapshot_at = stamp(r["snapshot_at"])
                if (2 if snapshot_at >= b else 1 if snapshot_at >= a else 0) != i:
                    continue
                if r["project_key"] in used:
                    excluded["overlap"] += 1
                elif end and stamp(r["data_lock_at"]) >= end:
                    excluded["late"] += 1
                else:
                    groups[i].append(r)
            used.update(r["project_key"] for r in groups[i])
    blocks = []
    for group in groups:
        missed = sum(outcome(r) == "missed" for r in group)
        projects = len({r["project_key"] for r in group})
        signals = sum(r["evidence_candidate"] == "yes" for r in group)
        n = len(group)
        # Descriptive pilot guard only. Both exposure groups are needed for comparison.
        ready = projects >= 2 and min(missed, n-missed) >= 5 and 0 < signals < n
        blocks.append(dict(n=n, projects=projects, missed=missed, on_time=n-missed,
                           signals=signals, no_signal=n-signals, ready=ready))
    info = dict(build=build, blocks=blocks, excluded=excluded, eligible=sum(map(len, groups)),
                ready=all(block["ready"] for block in blocks))
    return groups, info


def readiness(rows, build=BUILD):
    """Expose aggregate diagnostics without sharing request identifiers or fitting a model."""
    return _partition(rows, build)[1]


def evaluate(rows, build=BUILD):
    """Retrospective diagnostics only. No parameters or predictions leave this call."""
    groups, info = _partition(rows, build)
    if not info["ready"]:
        return None
    train, cal, test = groups
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import brier_score_loss, average_precision_score
    from sklearn.preprocessing import StandardScaler
    from sklearn.pipeline import make_pipeline
    y, yc, yt = [np.array([int(outcome(r)=="missed") for r in g]) for g in groups]
    def fit(use_signal):
        def features(r):
            x=[int(r["days_open"]),int(r["n_missing"])]
            if use_signal:
                x.append(int(r["evidence_candidate"] == "yes"))
            return x
        x,xc,xt=([features(r) for r in g] for g in groups)
        model=make_pipeline(StandardScaler(),LogisticRegression(max_iter=500)).fit(x,y)
        curve=LogisticRegression().fit(model.decision_function(xc).reshape(-1,1),yc)
        return curve.predict_proba(model.decision_function(xt).reshape(-1,1))[:,1]
    p=fit(True)
    bins=[]
    for i in range(5):
        mask=(np.minimum((p*5).astype(int),4)==i)
        if mask.any():
            bins.append(dict(n=int(mask.sum()), predicted=float(p[mask].mean()), observed=float(yt[mask].mean())))
    return dict(train=len(train),calibration=len(cal),test=len(test),unused=len(rows)-sum(map(len,groups)),
                baseline=float(brier_score_loss(yt,np.full(len(test),y.mean()))),
                workflow=float(brier_score_loss(yt,fit(False))),brier=float(brier_score_loss(yt,p)),
                average_precision=float(average_precision_score(yt,p)),bins=bins)
