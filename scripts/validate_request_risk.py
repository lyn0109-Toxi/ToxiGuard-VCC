"""Fixed-horizon follow-up and temporal evaluation. Fixtures are synthetic."""
from datetime import datetime, timedelta, timezone
import csv
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from request_risk import (history_csv, load_history, outcome, evaluate, append, follow_up,
                          snapshot, status, stamp, evidence_hint, readiness, SUPPORTED_BUILDS)
import request_risk as risk


def fixture(n=90):
    rows = []
    for i in range(n):
        due = datetime(2024,1,10,tzinfo=timezone.utc) + timedelta(days=10*i)
        r = snapshot(f"P{i//5}", f"R{i}", due, "CTD.3.2.P.5", i%10, i%4+1,
                     ("no","yes","unknown")[i%3], due-timedelta(days=7))
        rows.append(follow_up(r, "received" if i%2 else "missing", due,
                              due+timedelta(days=1)))
    return rows


class RequestRiskTest(unittest.TestCase):
    def test_review_tracks_pending_then_missed_without_rewriting_inputs(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = risk.demo_history(followups=True)
        all_entries = risk.alert_review(rows, now)
        self.assertEqual(all_entries["matched"], (1, 2))
        self.assertEqual(all_entries["cases"]["unflagged"], [4])
        self.assertEqual(all_entries["cases"]["pending"], [3])
        self.assertEqual(all_entries["pending_range"], (1/3, 1/2))
        early = risk.alert_review(rows, now, early_only=True)
        self.assertEqual(early["matched"], (1, 1))
        self.assertEqual(early["pending_range"], (0.5, 1.0))
        self.assertFalse(early["cases"]["unflagged"])
        plan = risk.merge_history(rows, risk.demo_history(resolved=True))
        self.assertEqual((plan["updated"], plan["duplicate"], plan["added"]), (1, 4, 0))
        self.assertEqual(outcome(rows[3]), "unknown")
        self.assertEqual(outcome(plan["rows"][3]), "missed")
        self.assertEqual(plan["rows"][3]["evidence_candidate"], "no")
        final = risk.alert_review(plan["rows"], now, early_only=True)
        self.assertEqual(final["matched"], (1, 2))
        self.assertEqual(final["cases"]["unflagged"], [3])
        self.assertIsNone(final["pending_range"])
        self.assertEqual(final["cases"]["flagged_on_time"], [2])
        self.assertEqual(final["cases"]["flagged_missed"], [0])

    def test_pending_range_matches_all_resolutions(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        rows = risk.demo_history(resolved=True)
        pending = [dict(rows[0], request_id="SIM-P"+str(i), evidence_candidate=s, adjudicated_at="")
                   for i, s in enumerate(("yes","no","yes","no","unknown"))]
        bounds = risk.alert_review(rows+pending, now)["pending_range"]
        fractions = []
        for mask in range(1 << len(pending)):
            resolved = [dict(r, adjudicated_at=r["data_lock_at"],
                             first_complete_receipt_at=r["original_due_at"] if mask & (1<<i) else "")
                        for i,r in enumerate(pending)]
            hit, total = risk.alert_review(rows+resolved, now)["matched"]
            fractions.append(hit / total)
        self.assertEqual(bounds,(min(fractions),max(fractions)))

    def test_review_no_guessed_negatives_and_no_ids_in_export(self):
        now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        sample = risk.demo_history(resolved=True)
        r = sample[0]
        unknown = dict(r, request_id="SIM-secret", evidence_candidate="unknown")
        pending = dict(r, request_id="SIM-pending", adjudicated_at="")
        prior = dict(r, request_id="SIM-older", detector_build=risk.SUPPORTED_BUILDS[-1])
        cancelled = dict(r, request_id="SIM-c", cancelled_at=r["original_due_at"])
        conflict = dict(cancelled, request_id="SIM-x", first_complete_receipt_at=r["original_due_at"])
        rows = [unknown,pending,prior,cancelled,conflict,sample[3]]
        view = risk.alert_review(rows, now)
        self.assertEqual(view["matched"], (0, 1))
        self.assertEqual(view["pending_range"], (0., 0.5))
        self.assertEqual(view["counts"]["unknown"]["missed"], 1)
        self.assertEqual(view["cases"]["unknown"], [0])
        self.assertEqual(view["cases"]["pending"], [1])
        self.assertEqual(risk.alert_review(rows, now, prior["detector_build"])["matched"], (1, 1))
        self.assertEqual(risk.alert_review(rows, now, "unverified")["matched"], (0, 0))
        self.assertEqual(risk.alert_review(rows, now-timedelta(days=62))["matched"], (0,0))
        self.assertIsNone(risk.alert_review([unknown, pending], now)["pending_range"])
        exported = risk.alert_summary_csv(view).decode("utf-8-sig")
        self.assertNotIn("SIM-", exported)
        self.assertNotIn("DEMO-D7", exported)
        self.assertNotIn("CTD.", exported)
        summary = list(csv.DictReader(exported.splitlines()))
        self.assertEqual(len(summary), 3)
        self.assertTrue(all(x["source"] == "DEMO_ONLY" for x in summary))
        self.assertEqual(sum(int(x["missed"]) for x in summary), 2)
        self.assertEqual(risk.alert_summary_csv(risk.alert_review(list(reversed(rows)), now)),
                         risk.alert_summary_csv(view))
        with self.assertRaises(risk.MixedHistory):
            risk.alert_review([r, dict(r, project_key="P1",request_id="R")], now)

    def test_collection_time_and_legacy_csv(self):
        now = datetime(2025, 2, 1, tzinfo=timezone.utc)
        row = fixture(2)[1]
        self.assertEqual(row["recorded_at"], row["snapshot_at"])
        self.assertEqual(risk.entry_timing(row), "early")
        for key in ("first_complete_receipt_at", "original_due_at", "data_lock_at"):
            self.assertEqual(risk.entry_timing(dict(row, recorded_at=row[key])), "late")
        for n in (1, 2):
            old = b"\n".join(line.rsplit(b",",n)[0] for line in history_csv([row]).splitlines())
            legacy = load_history(old, now)[0]
            self.assertEqual(risk.entry_timing(legacy), "unknown")
            self.assertEqual(load_history(history_csv([legacy]), now), [legacy])
        for t in ("2023-01-01T00:00:00Z", "2025-01-01T00:00:00Z"):
            with self.assertRaises(ValueError):
                load_history(history_csv([dict(row, recorded_at=t)]), now)

    def test_merge_only_extends_an_open_snapshot(self):
        due = datetime(2025, 1, 12, tzinfo=timezone.utc)
        start = due - timedelta(days=7)
        r = snapshot("P1","R1",due,"CTD.2",9,1,"no",start)
        action = follow_up(r, "action", start+timedelta(hours=1), start+timedelta(hours=2))
        closed = follow_up(action, "received", due, due+timedelta(hours=1))
        other = dict(r, project_key="P2")
        plan = risk.merge_history([r], [closed, other])
        self.assertEqual(plan["rows"], [closed, other])
        self.assertEqual((plan["added"],plan["updated"]), (1,1))
        self.assertEqual(risk.merge_history([closed], [closed])["duplicate"], 1)
        self.assertEqual(risk.merge_history([closed], [action])["older"], 1)
        self.assertEqual(risk.merge_history([action], [closed])["updated"], 1)
        for clash in (dict(closed, days_open="4"), dict(closed, recorded_at=""),
                      dict(closed, evidence_candidate="yes"), dict(closed, first_action_at=""),
                      dict(closed, original_due_at=start.isoformat())):
            plan = risk.merge_history([action], [other, clash])
            self.assertEqual(plan["rows"], [action])
            self.assertEqual(plan["conflicts"], [("P1","R1")])
        correction = dict(closed, first_complete_receipt_at="",data_lock_at=(due+timedelta(days=1)).isoformat())
        self.assertTrue(risk.merge_history([closed],[correction])["conflicts"])
        self.assertNotIn("first_action_at", {k:v for k,v in r.items() if v})

    def test_demo_and_operational_are_disjoint(self):
        row = fixture(1)[0]
        demo = dict(row, project_key="DEMO-P01", request_id="SIM-001")
        self.assertTrue(risk.is_demo([demo]))
        self.assertFalse(risk.is_demo([row]))
        for a,b in ((demo,row), (row,demo)):
            with self.assertRaises(risk.MixedHistory):
                risk.merge_history([a],[b])
            with self.assertRaises(risk.MixedHistory):
                append([a], b)
            with self.assertRaises(risk.MixedHistory):
                load_history(history_csv([a,b]), datetime(2026,1,1,tzinfo=timezone.utc))
            with self.assertRaises(risk.MixedHistory):
                evaluate([a,b])

    def test_outstanding_work_is_not_a_negative_label(self):
        due = datetime(2025, 1, 12, tzinfo=timezone.utc)
        now = due + timedelta(hours=1)
        r = snapshot("P1","R1",due,"CTD.2",9,1,"yes",due-timedelta(days=7))
        early = follow_up(r,"received",due-timedelta(days=1),due-timedelta(days=1))
        self.assertEqual(status(early,due-timedelta(hours=1)), "waiting")
        self.assertEqual(status(early,now), "confirm")
        group = [r, dict(early,request_id="R2"), dict(follow_up(r, "missing",now,now),request_id="R3"),
                 dict(follow_up(r,"received",due,now),request_id="R4",evidence_candidate="no"),
                 dict(follow_up(r,"cancelled",due,now),request_id="R5")]
        info = risk.collection_summary(group,now)
        self.assertEqual(info["yes"], dict(on_time=0, missed=1, pending=2))
        self.assertEqual(info["no"], dict(on_time=1, missed=0, pending=0))
        self.assertEqual(info["unknown"], dict(on_time=0, missed=0, pending=0))

    def test_snapshot_and_events(self):
        due = datetime(2026,3,1,tzinfo=timezone.utc)
        r = snapshot("P1","R1",due,"CTD.2",9,1,"no",due-timedelta(days=7))
        self.assertEqual(outcome(r),"unknown")
        self.assertEqual(status(r,due),"due")
        self.assertEqual(status(r,due+timedelta(seconds=1)),"verify")
        self.assertEqual(outcome(follow_up(r,"received",due,due)),"on_time")
        after = due+timedelta(hours=1)
        self.assertEqual(outcome(follow_up(r,"received",after,after)),"missed")
        self.assertEqual(outcome(follow_up(r,"cancelled",due,due)),"excluded_cancelled")
        self.assertEqual(outcome(dict(follow_up(r,"received",due,due),
                                      cancelled_at=due.isoformat())),"review_conflict")
        newer=follow_up(r,"extended",after,due)
        self.assertEqual(newer["original_due_at"],r["original_due_at"])
        self.assertEqual(outcome(follow_up(newer,"missing",after,after)),"missed")
        self.assertEqual(outcome(follow_up(r,"action",due,due)),"unknown")
        self.assertEqual(outcome(follow_up(r,"received",due-timedelta(hours=1),due-timedelta(hours=1))),"unknown")
        for kind, at, now in [("received",after,due),("missing",due,due-timedelta(days=1)),
                              ("cancelled",due-timedelta(days=8),due)]:
            with self.assertRaises(ValueError):
                follow_up(r,kind,at,now)
        self.assertNotIn('first_action_at', {k:v for k,v in r.items() if v})

    def test_import_export(self):
        records=fixture(4)
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        self.assertEqual(load_history(history_csv(records),now),records)
        with self.assertRaises(ValueError):
            append(records, records[0])
        for change in [dict(request_id="=1+2"),dict(n_missing="-1"),dict(evidence_candidate="always"),
                       dict(adjudicated_at="2040-01-01T00:00:00Z"),dict(snapshot_at="2024-01-03"),
                       dict(project_key="unsafe/name")]:
            data=history_csv(records).replace(str(records[0][next(iter(change))]).encode(),
                                               next(iter(change.values())).encode(),1)
            with self.assertRaises(ValueError):
                load_history(data,now)
        with self.assertRaises(ValueError):
            load_history(history_csv(records+records),now)
        self.assertEqual(evidence_hint({"ml_available":False,"counts":{}}),"unknown")
        self.assertEqual(evidence_hint({"ml_available":True,"counts":{},"limited":True}),"unknown")
        self.assertEqual(evidence_hint({"ml_available":True,"counts":{"evidence":4}}),"yes")

    def test_readiness_explains_filtering_and_uses_only_known_signals(self):
        rows=fixture(180)
        for build in SUPPORTED_BUILDS:
            group=[dict(r, detector_build=build) for r in rows]
            other=dict(group[0],request_id="R-old",detector_build="other")
            extra=[
                dict(group[0],request_id="R-uk",adjudicated_at=""),
                dict(group[1],request_id="R-ct",n_missing=""),
                dict(group[2],request_id="R-na",required_open_at_snapshot="no"),
                dict(group[3],request_id="R-x",cancelled_at=group[3]["first_complete_receipt_at"]),
                other,
            ]
            all_rows=group+extra
            info=readiness(all_rows,build)
            self.assertTrue(info["ready"])
            self.assertEqual(info["eligible"] + sum(info["excluded"].values()),len(all_rows))
            self.assertEqual(info["excluded"]["unknown_signal"],60)
            for key in ("unconfirmed","conflict","scope","missing_inputs","version"):
                self.assertEqual(info["excluded"][key],1)
            self.assertEqual(evaluate(all_rows,build)["unused"],sum(info["excluded"].values()))
            self.assertEqual(info,readiness(list(reversed(all_rows)),build))
            self.assertNotIn("request_id",str(info))
            self.assertEqual(evaluate(all_rows,build)["brier"],evaluate(group,build)["brier"])
        for flag in ("yes","no","unknown"):
            self.assertIsNone(evaluate([dict(r,evidence_candidate=flag) for r in rows]))
        self.assertFalse(readiness([])["ready"])

    def test_overlap_late_and_unknown_version(self):
        rows=[dict(r, evidence_candidate="yes" if i%3 else "no") for i,r in enumerate(fixture(120))]
        info=readiness([dict(r,project_key="A") for r in rows])
        self.assertGreater(info["excluded"]["overlap"],0)
        self.assertFalse(info["ready"])
        late=[dict(r,data_lock_at=rows[-1]["data_lock_at"]) for r in rows]
        self.assertGreater(readiness(late)["excluded"]["late"],0)
        self.assertIsNone(evaluate(late))
        self.assertIsNone(evaluate(rows,"unverified"))
        self.assertEqual(readiness(rows,"unverified")["excluded"]["version"],len(rows))

    def test_no_label_leakage(self):
        rows=fixture()
        self.assertIsNone(evaluate(rows[:3]))
        self.assertIsNone(evaluate([dict(r,project_key="one") for r in rows]))
        self.assertIsNone(evaluate([dict(r,adjudicated_at="") for r in rows]))
        report=evaluate(rows)
        self.assertGreater(report["test"],0)
        self.assertEqual(sum(x["n"] for x in report["bins"]),report["test"])
        self.assertTrue(0 <= report["brier"] <= 1)
        self.assertNotIn("predictions",report)
        self.assertEqual(report,evaluate(list(reversed(rows))))
        self.assertEqual(report,evaluate([dict(r,extended_due_at=r["data_lock_at"]) for r in rows]))
        self.assertTrue(all(stamp(r["original_due_at"])-stamp(r["snapshot_at"])==timedelta(days=7) for r in rows))


if __name__=="__main__":
    unittest.main()
