"""Fixed-horizon follow-up and temporal evaluation. Fixtures are synthetic."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from request_risk import (history_csv, load_history, outcome, evaluate, append, follow_up,
                          snapshot, status, stamp, evidence_hint)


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
