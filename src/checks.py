#!/usr/bin/env python3
"""Verification suite for P41 (Chenab Wholesale Traders).

Recomputes everything from the raw files independently and compares
it with the database, the summary JSON, the delivery log / sign-off
CSVs, the workbook (both its formulas and its LibreOffice-recalculated
values) and the report PDF. A mistake in any one of those shows up as
a failure.

Sections:
  A files exist              D weekly totals recomputed
  B raw data + date chain    E distribution runs + sign-off
  C database + load rules    F deliveries (36, one check each)
  G alerts                   H workbook formulas + LibreOffice recalc
  I report PDF + charts      J summary JSON internal consistency

Run: python3 src/checks.py   (after src/recalc.py)
Expect: all passing. Exit code 0 only then.
"""
import csv
import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "dist_analytics.db"
SUMMARY = ROOT / "outputs" / "dist_summary.json"
WORKBOOK = ROOT / "outputs" / "dist_workbook_SAMPLE.xlsx"
RECALC = ROOT / "outputs" / ".recalc" / "dist_workbook_SAMPLE.xlsx"
REPORT = ROOT / "outputs" / "weekly_report_SAMPLE.pdf"
METHOD_PDF = ROOT / "docs" / "method.pdf"
DELIVERY_LOG = ROOT / "outputs" / "delivery_log_SAMPLE.csv"
SIGNOFF_CSV = ROOT / "outputs" / "signoff_SAMPLE.csv"

PASSED, FAILED = [], []
TOL = 1e-6


def check(name, ok, detail=""):
    (PASSED if ok else FAILED).append(name)
    mark = "PASS" if ok else "FAIL"
    print(f"[{mark}] {name}" + (f" -- {detail}" if detail and not ok else ""))


def close(a, b, tol=0.01):
    return abs(a - b) <= tol


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def pdf_pages(path):
    with open(path, "rb") as f:
        data = f.read()
    return data.count(b"/Type /Page") - data.count(b"/Type /Pages")


# Expected distribution outcome, derived from the schedule rule in
# docs/method.md (not copied from src/distribute.py's tables).
EXPECTED_RUN = {
    "R01": ("approved on time", "delivered on time", "2026-09-06 17:20"),
    "R02": ("approved on time", "delivered on time", "2026-09-13 18:05"),
    "R03": ("approved on time", "delivered on time", "2026-09-20 16:40"),
    "R04": ("approved on time", "delivered on time", "2026-09-27 19:15"),
    "R05": ("approved on time", "delivered on time", "2026-10-04 17:55"),
    "R06": ("approved late", "delivered late", "2026-10-12 09:42"),
    "R07": ("approved on time", "delivered on time", "2026-10-18 18:30"),
    "R08": ("not given", "missed", None),
    "R09": ("approved on time", "delivered on time", "2026-11-01 17:10"),
    "R10": ("approved on time", "delivered on time", "2026-11-08 18:45"),
    "R11": ("approved on time", "delivered on time", "2026-11-15 16:25"),
    "R12": ("approved on time", "delivered on time", "2026-11-22 19:05"),
}
# (run, role) -> (status, attempts, sent_at or None)
EXPECTED_DELIVERY = {}
for rid, (_, run_status, _) in EXPECTED_RUN.items():
    for role in ("owner", "manager", "accountant"):
        if run_status == "missed":
            EXPECTED_DELIVERY[(rid, role)] = ("missed", 0, None)
        elif rid == "R06" and role == "owner":
            EXPECTED_DELIVERY[(rid, role)] = (
                "delivered late", 1, "2026-10-12 09:42")
        elif rid == "R07" and role == "accountant":
            EXPECTED_DELIVERY[(rid, role)] = (
                "delivered (retry)", 2, "2026-10-20 09:00")
        else:
            sched = {"R01": "2026-09-07 08:00", "R02": "2026-09-14 08:00",
                     "R03": "2026-09-21 08:00", "R04": "2026-09-28 08:00",
                     "R05": "2026-10-05 08:00", "R06": "2026-10-12 08:00",
                     "R07": "2026-10-19 08:00", "R08": "2026-10-26 08:00",
                     "R09": "2026-11-02 08:00", "R10": "2026-11-09 08:00",
                     "R11": "2026-11-16 08:00", "R12": "2026-11-23 08:00"}[rid]
            EXPECTED_DELIVERY[(rid, role)] = ("delivered on time", 1, sched)


def main():
    s = json.loads(SUMMARY.read_text())
    raw = read_csv(ROOT / "data" / "raw" / "daily_sales_SAMPLE.csv")
    recips_raw = read_csv(ROOT / "data" / "raw" / "recipients_SAMPLE.csv")
    manifest = json.loads((ROOT / "data" / "raw" / "data_manifest.json").read_text())
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    fact = [dict(r) for r in con.execute(
        "SELECT * FROM fact_sales ORDER BY date, category")]
    signoffs = {r["run_id"]: dict(r) for r in con.execute(
        "SELECT * FROM fact_signoff")}
    deliveries = {(r["run_id"], r["recipient_role"]): dict(r) for r in
                  con.execute("SELECT * FROM fact_deliveries")}
    alerts = {r["alert_id"]: dict(r) for r in con.execute(
        "SELECT * FROM dim_alerts")}
    d = s["distribution"]

    # ---- A. files exist ----
    expected = ["README.md", "PACKAGE-NOTE.md", "requirements.txt",
                ".gitignore", "data/schema.sql", "data/README.md",
                "sql/analysis_queries.sql", "docs/method.md", "docs/method.pdf",
                "src/generate_data.py", "src/build_pipeline.py",
                "src/distribute.py", "src/analysis.py", "src/build_charts.py",
                "src/build_workbook.py", "src/recalc.py",
                "src/build_report.py", "src/build_method.py", "src/checks.py",
                "outputs/weekly_report_SAMPLE.pdf",
                "outputs/dist_workbook_SAMPLE.xlsx",
                "outputs/dist_summary.json",
                "outputs/delivery_log_SAMPLE.csv",
                "outputs/signoff_SAMPLE.csv",
                "outputs/weekly_revenue_trend.png",
                "outputs/category_mix.png",
                "data/raw/daily_sales_SAMPLE.csv",
                "data/raw/recipients_SAMPLE.csv",
                "data/raw/data_manifest.json"]
    for rel in expected:
        check(f"A file exists: {rel}", (ROOT / rel).exists())

    # ---- B. raw data + date chain ----
    check("B1 raw rows = 338", len(raw) == 338, f"got {len(raw)}")
    check("B2 manifest raw_rows_total = 338",
          manifest["counts"]["raw_rows_total"] == 338)
    check("B3 84 unique dates", len({r["date"] for r in raw}) == 84)
    dates = sorted({r["date"] for r in raw})
    check("B4 first date 2026-08-31", dates[0] == "2026-08-31")
    check("B5 last date 2026-11-22", dates[-1] == "2026-11-22")
    d0 = date.fromisoformat(dates[0])
    chain_ok = all(date.fromisoformat(dt) == d0 + timedelta(days=i)
                   for i, dt in enumerate(dates))
    check("B6 date chain is 84 consecutive days", chain_ok)
    check("B7 duplicate 2026-09-30 Staples present twice in raw",
          sum(1 for r in raw if r["date"] == "2026-09-30"
              and r["category"] == "Staples") == 2)
    check("B8 bad revenue -500 on 2026-10-14 Beverages present in raw",
          any(r["date"] == "2026-10-14" and r["category"] == "Beverages"
              and float(r["revenue_pkr"]) == -500.0 for r in raw))
    check("B9 4 categories",
          sorted({r["category"] for r in raw}) ==
          ["Beverages", "Household", "Personal Care", "Staples"])
    check("B10 recipients file has 3 rows", len(recips_raw) == 3)
    check("B11 recipient roles are owner/manager/accountant",
          sorted(r["role"] for r in recips_raw) ==
          ["accountant", "manager", "owner"])
    check("B12 manifest schedule is Monday 08:00, 12 runs",
          manifest["schedule"]["day"] == "Monday"
          and manifest["schedule"]["time"] == "08:00"
          and manifest["schedule"]["runs"] == 12)
    for w in range(1, 13):
        wk = f"W{w:02d}"
        n = sum(1 for r in raw if (date.fromisoformat(r["date"]) - d0).days // 7
                == w - 1)
        # W05 holds the duplicate 2026-09-30 row and W07 the bad
        # 2026-10-14 row, so those two weeks have 29 raw rows, not 28.
        want = 29 if wk in ("W05", "W07") else 28
        check(f"B13 week {wk} has {want} raw rows", n == want, f"got {n}")

    # ---- C. database + load rules ----
    check("C1 fact rows = 336", len(fact) == 336, f"got {len(fact)}")
    check("C2 rejected rows = 2",
          q("SELECT COUNT(*) FROM load_rejected") == 2)
    check("C3 duplicate rejection logged",
          q("SELECT COUNT(*) FROM load_rejected WHERE reason LIKE 'duplicate%'") == 1)
    check("C4 impossible-revenue rejection logged",
          q("SELECT COUNT(*) FROM load_rejected WHERE reason LIKE 'revenue%'") == 1)
    check("C5 no NULLs in fact",
          q("SELECT COUNT(*) FROM fact_sales WHERE orders IS NULL OR units IS NULL "
            "OR revenue_pkr IS NULL OR cost_pkr IS NULL") == 0)
    check("C6 no negative revenue/cost in fact",
          q("SELECT COUNT(*) FROM fact_sales WHERE revenue_pkr < 0 OR cost_pkr < 0") == 0)
    check("C7 no non-positive orders/units in fact",
          q("SELECT COUNT(*) FROM fact_sales WHERE orders <= 0 OR units <= 0") == 0)
    check("C8 fact (date, category) unique",
          q("SELECT COUNT(DISTINCT date || category) FROM fact_sales") == 336)
    check("C9 12 weeks in fact",
          q("SELECT COUNT(DISTINCT week) FROM fact_sales") == 12)
    check("C10 28 rows per week in fact",
          q("SELECT COUNT(*) FROM (SELECT week FROM fact_sales "
            "GROUP BY week HAVING COUNT(*) != 28)") == 0)
    check("C11 schedule has 12 runs",
          q("SELECT COUNT(*) FROM dim_schedule") == 12)
    check("C12 first run Mon 2026-09-07 08:00",
          q("SELECT MIN(scheduled_at) FROM dim_schedule") == "2026-09-07 08:00")
    check("C13 last run Mon 2026-11-23 08:00",
          q("SELECT MAX(scheduled_at) FROM dim_schedule") == "2026-11-23 08:00")
    check("C14 recipients in db = 3",
          q("SELECT COUNT(*) FROM dim_recipients") == 3)

    # ---- D. weekly totals recomputed from the fact rows ----
    for w in s["weekly"]:
        wk = w["week"]
        rows = [r for r in fact if r["week"] == wk]
        check(f"D {wk} orders recompute",
              sum(r["orders"] for r in rows) == w["orders"])
        check(f"D {wk} units recompute",
              sum(r["units"] for r in rows) == w["units"])
        check(f"D {wk} revenue recomputes",
              close(sum(r["revenue_pkr"] for r in rows), w["revenue"], 0.01))
        check(f"D {wk} cost recomputes",
              close(sum(r["cost_pkr"] for r in rows), w["cost"], 0.01))
        check(f"D {wk} gross profit recomputes",
              close(sum(r["revenue_pkr"] - r["cost_pkr"] for r in rows),
                    w["gross_profit"], 0.01))
        check(f"D {wk} margin recomputes",
              close(w["gross_profit"] / w["revenue"], w["margin_pct"], 1e-6))
        dbm = con.execute("SELECT * FROM mart_weekly WHERE week=?",
                          (wk,)).fetchone()
        check(f"D {wk} mart matches summary",
              close(dbm["revenue_pkr"], w["revenue"], 0.01)
              and close(dbm["gross_profit_pkr"], w["gross_profit"], 0.01))

    # ---- E. distribution runs + sign-off ----
    check("E1 12 sign-off rows", len(signoffs) == 12)
    for rid, (appr_status, run_status, appr_at) in EXPECTED_RUN.items():
        so = signoffs[rid]
        check(f"E {rid} approval status = {appr_status}",
              so["approval_status"] == appr_status,
              f"got {so['approval_status']}")
        check(f"E {rid} run status = {run_status}",
              so["run_status"] == run_status, f"got {so['run_status']}")
        check(f"E {rid} approved_at = {appr_at}",
              so["approved_at"] == appr_at, f"got {so['approved_at']}")
    check("E2 runs on time = 10", d["runs_on_time"] == 10)
    check("E3 runs late = 1", d["runs_late"] == 1)
    check("E4 runs missed = 1", d["runs_missed"] == 1)
    check("E5 on-time rate = 83.3%",
          close(d["on_time_rate_pct"], 100.0 * 10 / 12, 0.05))
    check("E6 approvals given = 11", d["approvals_given"] == 11)
    check("E7 approvals on time = 10", d["approvals_on_time"] == 10)
    check("E8 approvals late = 1", d["approvals_late"] == 1)
    check("E9 approvals missing = 1", d["approvals_missing"] == 1)
    check("E10 R06 sign-off is AFTER its 08:00 run",
          signoffs["R06"]["approved_at"] > signoffs["R06"]["scheduled_at"])
    check("E11 every on-time approval is BEFORE its run",
          all(signoffs[r]["approved_at"] < signoffs[r]["scheduled_at"]
              for r in EXPECTED_RUN
              if EXPECTED_RUN[r][0] == "approved on time"))
    check("E12 R08 has no approver time at all",
          signoffs["R08"]["approved_at"] is None)

    # ---- F. deliveries (36, one check each) ----
    check("F1 36 delivery rows", len(deliveries) == 36, f"got {len(deliveries)}")
    for (rid, role), (status, attempts, sent) in EXPECTED_DELIVERY.items():
        got = deliveries[(rid, role)]
        check(f"F {rid}/{role} status = {status}",
              got["status"] == status, f"got {got['status']}")
        check(f"F {rid}/{role} attempts = {attempts}",
              got["attempts"] == attempts, f"got {got['attempts']}")
        check(f"F {rid}/{role} sent_at = {sent}",
              got["sent_at"] == sent, f"got {got['sent_at']}")
    check("F2 deliveries sent = 33", d["deliveries_sent"] == 33)
    check("F3 deliveries missed = 3", d["deliveries_missed"] == 3)
    check("F4 delivery rate = 91.7%",
          close(d["delivery_rate_pct"], 100.0 * 33 / 36, 0.05))
    check("F5 delivery attempts = 34", d["delivery_attempts"] == 34)
    check("F6 failed attempts = 1", d["failed_attempts"] == 1)
    check("F7 retries = 1", d["retries"] == 1)
    check("F8 the 3 missed deliveries are all R08",
          all(k[0] == "R08" for k, v in deliveries.items()
              if v["status"] == "missed"))
    check("F9 owner never gets a copy before sign-off",
          all(deliveries[(r, "owner")]["sent_at"] is None
              or deliveries[(r, "owner")]["sent_at"] >= signoffs[r]["approved_at"]
              for r in EXPECTED_RUN if signoffs[r]["approved_at"]))
    dl_csv = read_csv(DELIVERY_LOG)
    check("F10 delivery log CSV has 36 rows", len(dl_csv) == 36)
    check("F11 delivery log CSV matches DB statuses",
          all(next(v for k, v in deliveries.items()
                   if k == (row["run_id"], row["recipient_role"]))["status"]
              == row["status"] for row in dl_csv))
    so_csv = read_csv(SIGNOFF_CSV)
    check("F12 sign-off CSV has 12 rows", len(so_csv) == 12)
    check("F13 sign-off CSV R08 approval is blank",
          next(r for r in so_csv if r["run_id"] == "R08")["approved_at"] == "")

    # ---- G. alerts ----
    check("G1 3 alerts", len(alerts) == 3, f"got {len(alerts)}")
    check("G2 alert types are LATE + DELIVERY_FAILURE + MISSED",
          sorted(a["alert_type"] for a in alerts.values()) ==
          ["DELIVERY_FAILURE", "LATE", "MISSED"])
    check("G3 LATE alert is R06, raised at the sign-off time",
          alerts["A-R06-LATE"]["run_id"] == "R06"
          and alerts["A-R06-LATE"]["raised_at"] == "2026-10-12 09:42")
    check("G4 MISSED alert is R08, raised at the 17:00 cut-off",
          alerts["A-R08-MISSED"]["run_id"] == "R08"
          and alerts["A-R08-MISSED"]["raised_at"] == "2026-10-26 17:00")
    check("G5 DELIVERY_FAILURE alert is R07, raised at 08:00",
          alerts["A-R07-DELIVERY_FAILURE"]["run_id"] == "R07"
          and alerts["A-R07-DELIVERY_FAILURE"]["raised_at"] == "2026-10-19 08:00")
    check("G6 alerts: 1 open, 2 resolved",
          d["alerts_open"] == 1 and d["alerts_resolved"] == 2)
    check("G7 the open alert is the MISSED one",
          alerts["A-R08-MISSED"]["status"].startswith("open"))
    check("G8 alerts total = 3", d["alerts_total"] == 3)

    # ---- H. workbook formulas + LibreOffice recalc ----
    wbf = load_workbook(WORKBOOK)
    check("H workbook has 7 sheets",
          wbf.sheetnames == ["Report", "Sales Data", "Distribution Log",
                             "Sign-off", "Recipients", "Alerts", "Method"],
          str(wbf.sheetnames))
    sd = wbf["Sales Data"]
    check("H Sales Data has 336 data rows",
          sd.max_row == 339, f"max_row={sd.max_row}")
    check("H gross profit is a formula, not a typed value",
          isinstance(sd["H4"].value, str) and sd["H4"].value.startswith("=F4-G4"))
    check("H margin is a formula",
          isinstance(sd["I4"].value, str) and sd["I4"].value.startswith("=IF"))
    rp = wbf["Report"]
    check("H Report total revenue is a SUM formula over the weekly table",
          isinstance(rp["B5"].value, str) and rp["B5"].value.startswith("=SUM(F"))
    check("H Report uses _xlfn.MAXIFS",
          isinstance(rp["B8"].value, str) and "_xlfn.MAXIFS" in rp["B8"].value)
    check("H Report uses _xlfn.MINIFS",
          isinstance(rp["B9"].value, str) and "_xlfn.MINIFS" in rp["B9"].value)
    check("H Report uses _xlfn.AGGREGATE",
          isinstance(rp["B10"].value, str) and "_xlfn.AGGREGATE" in rp["B10"].value)
    check("H weekly revenue is a SUMIFS formula",
          isinstance(rp["F18"].value, str) and "SUMIFS" in rp["F18"].value)
    check("H weekly profit is a formula",
          isinstance(rp["H18"].value, str) and rp["H18"].value.startswith("=F18-G18"))
    check("H on-time rate is a formula over runs on time",
          isinstance(rp["B15"].value, str) and rp["B15"].value == "=IF(12=0,0,B11/12)")

    check("H recalc copy exists (LibreOffice ran)", RECALC.exists())
    if RECALC.exists():
        wb = load_workbook(RECALC, data_only=True)
        rpr = wb["Report"]
        check("H recalc: total revenue matches",
              close(rpr["B5"].value, s["totals"]["revenue"], 0.5),
              f"{rpr['B5'].value} vs {s['totals']['revenue']}")
        check("H recalc: total gross profit matches",
              close(rpr["B6"].value, s["totals"]["gross_profit"], 0.5),
              f"{rpr['B6'].value} vs {s['totals']['gross_profit']}")
        check("H recalc: average weekly revenue matches",
              close(rpr["B7"].value, s["totals"]["avg_weekly_revenue"], 0.5),
              f"{rpr['B7'].value} vs {s['totals']['avg_weekly_revenue']}")
        check("H recalc: best week revenue matches",
              close(rpr["B8"].value, s["best_week"]["revenue"], 0.5),
              f"{rpr['B8'].value} vs {s['best_week']['revenue']}")
        check("H recalc: worst week revenue matches",
              close(rpr["B9"].value, s["worst_week"]["revenue"], 0.5),
              f"{rpr['B9'].value} vs {s['worst_week']['revenue']}")
        check("H recalc: avg revenue per category-day matches",
              close(rpr["B10"].value, s["totals"]["revenue"] / 336, 0.5),
              f"{rpr['B10'].value} vs {s['totals']['revenue'] / 336}")
        check("H recalc: runs on time = 10", rpr["B11"].value == 10)
        check("H recalc: runs missed = 1", rpr["B12"].value == 1)
        check("H recalc: deliveries sent = 33", rpr["B13"].value == 33)
        check("H recalc: alerts raised = 3", rpr["B14"].value == 3)
        check("H recalc: on-time rate = 83.3%",
              close(rpr["B15"].value, 10 / 12, 0.001),
              f"{rpr['B15'].value}")
        for i, w in enumerate(s["weekly"], start=18):
            check(f"H recalc: {w['week']} revenue",
                  close(rpr.cell(row=i, column=6).value, w["revenue"], 0.5),
                  f"{rpr.cell(row=i, column=6).value} vs {w['revenue']}")
            check(f"H recalc: {w['week']} gross profit",
                  close(rpr.cell(row=i, column=8).value, w["gross_profit"], 0.5))
            check(f"H recalc: {w['week']} margin",
                  close(rpr.cell(row=i, column=9).value, w["margin_pct"], 0.001))
        check("H recalc: TOTAL revenue matches",
              close(rpr["F30"].value, s["totals"]["revenue"], 0.5))
        check("H recalc: TOTAL gross profit matches",
              close(rpr["H30"].value, s["totals"]["gross_profit"], 0.5))
        check("H recalc: TOTAL margin matches",
              close(rpr["I30"].value, s["totals"]["margin_pct"], 0.001))
        errors = []
        for ws in wb.worksheets:
            for row in ws.iter_rows():
                for c in row:
                    if isinstance(c.value, str) and c.value.startswith("#"):
                        errors.append(f"{ws.title}!{c.coordinate}={c.value}")
        check("H recalc: zero error values in the workbook",
              not errors, "; ".join(errors[:5]))
        dl = wb["Distribution Log"]
        check("H recalc: Distribution Log has 36 data rows",
              dl.max_row == 39, f"max_row={dl.max_row}")
        check("H recalc: R08 rows have blank Sent",
              all(dl.cell(row=r, column=6).value in (None, "")
                  for r in range(4, 40)
                  if dl.cell(row=r, column=1).value == "R08"))
        check("H recalc: R07 accountant row has 2 attempts",
              any(dl.cell(row=r, column=4).value == "accountant"
                  and dl.cell(row=r, column=8).value == 2
                  for r in range(4, 40)))
        so = wb["Sign-off"]
        check("H recalc: Sign-off has 12 data rows",
              so.max_row == 15, f"max_row={so.max_row}")
        check("H recalc: Sign-off R08 run status is missed",
              so.cell(row=11, column=7).value == "missed",
              f"got {so.cell(row=11, column=7).value!r}")

    # ---- I. report PDF + charts ----
    check("I report PDF exists and is 2 pages",
          REPORT.exists() and pdf_pages(REPORT) == 2,
          f"pages={pdf_pages(REPORT) if REPORT.exists() else 'missing'}")
    check("I method PDF exists and has pages",
          METHOD_PDF.exists() and pdf_pages(METHOD_PDF) >= 1)
    for img in ("weekly_revenue_trend.png", "category_mix.png"):
        pth = ROOT / "outputs" / img
        check(f"I chart {img} exists and > 10 KB",
              pth.exists() and pth.stat().st_size > 10_000,
              f"{pth.stat().st_size if pth.exists() else 0} bytes")

    # ---- J. summary JSON internal consistency ----
    check("J totals: orders = 23,468",
          s["totals"]["orders"] == 23_468, f"{s['totals']['orders']}")
    check("J totals: units = 80,812",
          s["totals"]["units"] == 80_812, f"{s['totals']['units']}")
    check("J totals: revenue = 15,693,755.43",
          close(s["totals"]["revenue"], 15_693_755.43, 0.01))
    check("J totals: gross profit = 3,517,502.96",
          close(s["totals"]["gross_profit"], 3_517_502.96, 0.01))
    check("J weekly revenues sum = total",
          close(sum(w["revenue"] for w in s["weekly"]),
                s["totals"]["revenue"], 0.01))
    check("J weekly profits sum = total profit",
          close(sum(w["gross_profit"] for w in s["weekly"]),
                s["totals"]["gross_profit"], 0.01))
    check("J category revenues sum = total",
          close(sum(c["revenue"] for c in s["categories"]),
                s["totals"]["revenue"], 0.01))
    check("J best week is W12, worst is W01",
          s["best_week"]["week"] == "W12" and s["worst_week"]["week"] == "W01")
    check("J last week is W12 (16-22 Nov 2026)",
          s["last_week"]["week"] == "W12"
          and s["last_week"]["week_start"] == "2026-11-16")
    check("J deliveries: sent + missed = scheduled",
          d["deliveries_sent"] + d["deliveries_missed"]
          == d["deliveries_scheduled"])
    check("J runs: on time + late + missed = scheduled",
          d["runs_on_time"] + d["runs_late"] + d["runs_missed"]
          == d["runs_scheduled"])
    check("J alerts: late + missed + failure = total",
          d["alerts_late"] + d["alerts_missed"] + d["alerts_failure"]
          == d["alerts_total"])
    con.close()

    # ---- K. regression: no hardcoded sample shape in the builders ----
    builders = {name: (ROOT / "src" / name).read_text()
                for name in ("build_pipeline.py", "distribute.py",
                             "analysis.py", "build_charts.py",
                             "build_workbook.py", "build_report.py")}
    check("K pipeline derives schedule from file (no fixed start/weeks)",
          "START = date(2026" not in builders["build_pipeline.py"]
          and "WEEKS = 12" not in builders["build_pipeline.py"])
    check("K pipeline validates before deleting the database",
          builders["build_pipeline.py"].index("read_csv(")
          < builders["build_pipeline.py"].index("DB.unlink()"))
    check("K distribute enforces the 17:00 cut-off",
          "approved after cut-off" in builders["distribute.py"])
    check("K distribute derives approver from recipients file",
          "Sana Tariq (manager)" not in builders["distribute.py"])
    check("K analysis period/schedule derived, missed weeks listed",
          '"days": 84' not in builders["analysis.py"]
          and "missed_weeks" in builders["analysis.py"]
          and s["distribution"].get("missed_weeks") == ["W08"])
    check("K charts colour missed weeks from summary, not a fixed week",
          '"W08"' not in builders["build_charts.py"])
    check("K workbook ranges sized from the data, not the sample",
          "$339" not in builders["build_workbook.py"]
          and "F18:F29" not in builders["build_workbook.py"])
    check("K report names/weeks computed, not typed sample facts",
          "Sana Tariq" not in builders["build_report.py"]
          and "Week 12" not in builders["build_report.py"].split(
              "def main")[1])
    check("K run_all one-command rebuild exists",
          (ROOT / "src" / "run_all.py").is_file())

    print(f"\n{len(PASSED)} passed, {len(FAILED)} failed")
    if FAILED:
        print("FAILED:")
        for name in FAILED:
            print(f"  - {name}")
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
