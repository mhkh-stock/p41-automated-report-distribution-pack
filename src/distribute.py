#!/usr/bin/env python3
"""Simulate the Monday 08:00 report-distribution schedule (P41).

This is a SIMULATION, not a live mailer: no real email is sent. The
script replays the 12 scheduled Mondays against the deterministic
scenario below and writes what each run did into the database
(fact_deliveries, fact_signoff, dim_alerts) plus the two CSVs a client
would actually receive as the audit trail:
  outputs/delivery_log_SAMPLE.csv and outputs/signoff_SAMPLE.csv

The schedule rule (the service being sold):
  * Every Monday 08:00 the weekly pack (PDF + workbook) is due to the
    owner, the manager and the accountant.
  * The pack goes to the OWNER only after the manager signs it off.
    The manager and the accountant get their copies at 08:00
    regardless; the owner's copy waits for sign-off.
  * Sign-off cut-off: Monday 17:00. No sign-off by then -> the run is
    MISSED, the pack is never sent, a MISSED alert fires.
  * Sign-off after 08:00 -> the owner's copy goes out late, a LATE
    alert fires. A delivery that bounces -> one automatic retry the
    next morning at 09:00, a DELIVERY_FAILURE alert fires.

The scenario (deterministic, one incident of each kind, so every
rule can be proven from the log):
  * R01-R05, R09-R12: approved the Sunday before, all 3 copies out
    at 08:00 on time.
  * R06 (Mon 12 Oct): manager approved 09:42, 102 minutes late -
    owner's copy went out 09:42, LATE alert.
  * R07 (Mon 19 Oct): approved on time; the accountant's copy
    bounced (SMTP 550, mailbox full), auto-retried Tue 20 Oct 09:00
    and delivered - DELIVERY_FAILURE alert.
  * R08 (Mon 26 Oct): manager on leave, no sign-off by the 17:00
    cut-off - the run was MISSED, nobody got the pack, MISSED alert.

Run: python3 src/distribute.py   (after src/build_pipeline.py)
Outputs: fact_deliveries / fact_signoff / dim_alerts in the DB,
         outputs/delivery_log_SAMPLE.csv, outputs/signoff_SAMPLE.csv
"""
import csv
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "dist_analytics.db"
OUT = ROOT / "outputs"

# run_id -> (approved_at or None, note). All other runs approved the
# Sunday before at the time shown. R08 is the missed run: no approval.
SCENARIO = {
    "R01": ("2026-09-06 17:20", "Approved Sunday evening, on time"),
    "R02": ("2026-09-13 18:05", "Approved Sunday evening, on time"),
    "R03": ("2026-09-20 16:40", "Approved Sunday afternoon, on time"),
    "R04": ("2026-09-27 19:15", "Approved Sunday evening, on time"),
    "R05": ("2026-10-04 17:55", "Approved Sunday evening, on time"),
    "R06": ("2026-10-12 09:42",
            "Approved 102 minutes AFTER the 08:00 run - owner's copy late"),
    "R07": ("2026-10-18 18:30", "Approved Sunday evening, on time"),
    "R08": (None, "Manager on leave - no sign-off by the 17:00 cut-off"),
    "R09": ("2026-11-01 17:10", "Approved Sunday evening, on time"),
    "R10": ("2026-11-08 18:45", "Approved Sunday evening, on time"),
    "R11": ("2026-11-15 16:25", "Approved Sunday afternoon, on time"),
    "R12": ("2026-11-22 19:05", "Approved Sunday evening, on time"),
}

CUTOFF = "17:00"


def main():
    if not DB.is_file():
        print(f"FAIL: missing {DB} - run src/build_pipeline.py first",
              file=sys.stderr)
        raise SystemExit(1)
    OUT.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    runs = [dict(r) for r in con.execute(
        "SELECT * FROM dim_schedule ORDER BY run_id")]
    recips = [dict(r) for r in con.execute(
        "SELECT * FROM dim_recipients ORDER BY role")]
    # Owner first in the log order, then manager, accountant, then any
    # other role the client file carries (never crash on a new role).
    order = {"owner": 0, "manager": 1, "accountant": 2}
    recips.sort(key=lambda r: (order.get(r["role"], 3), r["role"]))
    if not runs or not recips:
        print("FAIL: schedule/recipients empty - re-run "
              "src/build_pipeline.py", file=sys.stderr)
        raise SystemExit(1)
    approver = next((r for r in recips
                     if r["approval_role"].upper().startswith("APPROVER")),
                    None)
    if approver is None:
        print("FAIL: no recipient marked APPROVER in approval_role",
              file=sys.stderr)
        raise SystemExit(1)
    # The copy that waits for sign-off: the recipient whose receives
    # text says so, else the owner role.
    waiter = next((r for r in recips
                   if "only after sign-off" in r["receives"].lower()),
                  next((r for r in recips if r["role"] == "owner"), None))
    cur = con.cursor()
    cur.execute("DELETE FROM fact_deliveries")
    cur.execute("DELETE FROM fact_signoff")
    cur.execute("DELETE FROM dim_alerts")

    deliveries, signoffs, alerts = [], [], []
    for run in runs:
        rid = run["run_id"]
        scheduled = run["scheduled_at"]          # "YYYY-MM-DD 08:00"
        if rid in SCENARIO:
            approved_at, note = SCENARIO[rid]
        else:
            # Weeks beyond the sample scenario: approved the Sunday
            # before at 17:00 (on time), stated in the note.
            sun = datetime.strptime(scheduled, "%Y-%m-%d %H:%M") \
                - timedelta(days=1)
            approved_at = sun.strftime("%Y-%m-%d") + " 17:00"
            note = "Approved Sunday evening, on time"
        cutoff_at = f"{scheduled[:10]} {CUTOFF}"
        if approved_at is None:
            approval_status = "not given"
            run_status = "missed"
        elif approved_at > cutoff_at:
            # Sign-off after the cut-off is a missed run, however
            # soon after: the pack is never sent unsigned/late.
            approval_status = "approved after cut-off"
            run_status = "missed"
            note = (f"Sign-off at {approved_at} was after the "
                    f"{CUTOFF} cut-off - run missed")
        elif approved_at > scheduled:
            approval_status = "approved late"
            run_status = "delivered late"
        else:
            approval_status = "approved on time"
            run_status = "delivered on time"

        signoffs.append({
            "run_id": rid, "week": run["week"], "scheduled_at": scheduled,
            "approver": f"{approver['name']} ({approver['role']})", "approved_at": approved_at,
            "approval_status": approval_status, "run_status": run_status,
            "note": note})

        if run_status == "missed":
            alerts.append({
                "alert_id": f"A-{rid}-MISSED", "run_id": rid,
                "alert_type": "MISSED",
                "raised_at": f"{scheduled[:10]} {CUTOFF}",
                "detail": "No sign-off by the 17:00 cut-off - weekly pack "
                          "was NOT sent to anyone",
                "status": f"open - {run['week']} pack must be re-issued on request"})
            for r in recips:
                deliveries.append({
                    "run_id": rid, "recipient_role": r["role"],
                    "recipient_name": r["name"], "scheduled_at": scheduled,
                    "sent_at": None, "status": "missed", "attempts": 0,
                    "note": "Run missed - no sign-off"})
            continue

        for r in recips:
            if waiter is not None and r["role"] == waiter["role"]:
                # Owner's copy waits for sign-off.
                sent = approved_at if approval_status == "approved late" else scheduled
                status = ("delivered late" if approval_status == "approved late"
                          else "delivered on time")
                dnote = ("Sent after late sign-off"
                         if approval_status == "approved late"
                         else "Sent after sign-off")
            else:
                sent, status, dnote = scheduled, "delivered on time", "Sent at 08:00"
            attempts = 1
            if rid == "R07" and r["role"] == "accountant":
                # Bounce + next-morning retry.
                sent = (datetime.strptime(scheduled, "%Y-%m-%d %H:%M")
                        + timedelta(days=1)).strftime("%Y-%m-%d") + " 09:00"
                status = "delivered (retry)"
                attempts = 2
                dnote = ("First attempt bounced (SMTP 550, mailbox full); "
                         "auto-retry next morning 09:00, delivered")
                alerts.append({
                    "alert_id": f"A-{rid}-DELIVERY_FAILURE", "run_id": rid,
                    "alert_type": "DELIVERY_FAILURE",
                    "raised_at": scheduled,
                    "detail": f"{r['role'].capitalize()}'s copy bounced "
                              f"(SMTP 550, mailbox full); auto-retry "
                              f"{sent} delivered",
                    "status": "resolved - delivered on retry"})
            deliveries.append({
                "run_id": rid, "recipient_role": r["role"],
                "recipient_name": r["name"], "scheduled_at": scheduled,
                "sent_at": sent, "status": status, "attempts": attempts,
                "note": dnote})

        if run_status == "delivered late":
            alerts.append({
                "alert_id": f"A-{rid}-LATE", "run_id": rid,
                "alert_type": "LATE",
                "raised_at": approved_at,
                "detail": "Sign-off came "
                          f"{int((datetime.strptime(approved_at, '%Y-%m-%d %H:%M') - datetime.strptime(scheduled, '%Y-%m-%d %H:%M')).total_seconds() // 60)} "
                          "minutes after the 08:00 run - waiting copy "
                          f"went out at {approved_at[11:]}",
                "status": "resolved - delivered late, same day"})

    for d in deliveries:
        cur.execute("INSERT INTO fact_deliveries VALUES (?,?,?,?,?,?,?,?)",
                    (d["run_id"], d["recipient_role"], d["recipient_name"],
                     d["scheduled_at"], d["sent_at"], d["status"],
                     d["attempts"], d["note"]))
    for s in signoffs:
        cur.execute("INSERT INTO fact_signoff VALUES (?,?,?,?,?,?,?,?)",
                    (s["run_id"], s["week"], s["scheduled_at"], s["approver"],
                     s["approved_at"], s["approval_status"], s["run_status"],
                     s["note"]))
    for a in alerts:
        cur.execute("INSERT INTO dim_alerts VALUES (?,?,?,?,?,?)",
                    (a["alert_id"], a["run_id"], a["alert_type"],
                     a["raised_at"], a["detail"], a["status"]))
    con.commit()

    with open(OUT / "delivery_log_SAMPLE.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["run_id", "recipient_role",
                                          "recipient_name", "scheduled_at",
                                          "sent_at", "status", "attempts",
                                          "note"])
        w.writeheader()
        w.writerows(deliveries)
    with open(OUT / "signoff_SAMPLE.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["run_id", "week", "scheduled_at",
                                          "approver", "approved_at",
                                          "approval_status", "run_status",
                                          "note"])
        w.writeheader()
        w.writerows(signoffs)
    con.close()
    n_sent = sum(1 for d in deliveries if d["sent_at"])
    print(f"runs={len(signoffs)} deliveries={len(deliveries)} sent={n_sent} "
          f"missed={len(deliveries) - n_sent} alerts={len(alerts)}")
    print(f"wrote {OUT / 'delivery_log_SAMPLE.csv'}")
    print(f"wrote {OUT / 'signoff_SAMPLE.csv'}")


if __name__ == "__main__":
    main()
