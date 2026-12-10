#!/usr/bin/env python3
"""Load the SAMPLE daily sales file into SQLite (P41).

Bronze -> silver -> gold, with the load rules proven against the two
planted defects:
  * duplicate date/category row (2026-09-30 Staples) -> dropped
  * impossible revenue (-500 on 2026-10-14 Beverages) -> row rejected,
    the clean copy of the same day/category is kept
Rejected rows land in load_rejected with their reason; the fact table
holds exactly the 336 clean rows (84 days x 4 categories).

Also loads the recipients and builds the 12-run Monday-08:00 schedule
(dim_schedule): run R01..R12, each Monday 08:00, covering the week
just ended (Mon-Sun). The distribution outcomes themselves are written
by src/distribute.py.

Run: python3 src/build_pipeline.py
Output: data/processed/dist_analytics.db
"""
import csv
import sqlite3
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "processed" / "dist_analytics.db"
SCHEMA = ROOT / "data" / "schema.sql"

START = date(2026, 8, 31)
WEEKS = 12


def week_of(d):
    return f"W{(d - START).days // 7 + 1:02d}"


def main():
    DB.parent.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.read_text())
    cur = con.cursor()

    with open(RAW / "daily_sales_SAMPLE.csv", newline="") as f:
        raw_rows = list(csv.DictReader(f))
    cur.executemany(
        "INSERT INTO bronze_sales VALUES (?,?,?,?,?,?)",
        [(r["date"], r["category"], int(r["orders"]), int(r["units"]),
          float(r["revenue_pkr"]), float(r["cost_pkr"])) for r in raw_rows])

    # Silver: validate first (impossible values), then drop duplicates.
    seen, rejected, clean = set(), [], []
    for r in raw_rows:
        key = (r["date"], r["category"])
        if float(r["revenue_pkr"]) < 0 or float(r["cost_pkr"]) < 0:
            rejected.append((r["date"], r["category"],
                             "revenue/cost < 0 (impossible)"))
            continue
        if int(r["orders"]) <= 0 or int(r["units"]) <= 0:
            rejected.append((r["date"], r["category"], "orders/units <= 0"))
            continue
        if key in seen:
            rejected.append((r["date"], r["category"],
                             "duplicate date/category row (second copy dropped)"))
            continue
        seen.add(key)
        clean.append(r)
    cur.executemany("INSERT INTO load_rejected VALUES (?,?,?)", rejected)
    cur.executemany(
        "INSERT INTO fact_sales VALUES (?,?,?,?,?,?,?)",
        [(r["date"], r["category"], int(r["orders"]), int(r["units"]),
          float(r["revenue_pkr"]), float(r["cost_pkr"]),
          week_of(date.fromisoformat(r["date"]))) for r in clean])

    with open(RAW / "recipients_SAMPLE.csv", newline="") as f:
        recips = list(csv.DictReader(f))
    cur.executemany(
        "INSERT INTO dim_recipients VALUES (?,?,?,?,?)",
        [(r["name"], r["role"], r["email"], r["receives"], r["approval_role"])
         for r in recips])

    # The 12-run schedule: every Monday 08:00, run R01..R12.
    for i in range(WEEKS):
        week_start = START + timedelta(days=7 * i)
        week_end = week_start + timedelta(days=6)
        run_monday = week_end + timedelta(days=1)
        cur.execute(
            "INSERT INTO dim_schedule VALUES (?,?,?,?,?)",
            (f"R{i + 1:02d}", f"W{i + 1:02d}", week_start.isoformat(),
             week_end.isoformat(),
             f"{run_monday.isoformat()} 08:00"))

    con.commit()
    n_raw = cur.execute("SELECT COUNT(*) FROM bronze_sales").fetchone()[0]
    n_fact = cur.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
    n_rej = cur.execute("SELECT COUNT(*) FROM load_rejected").fetchone()[0]
    n_runs = cur.execute("SELECT COUNT(*) FROM dim_schedule").fetchone()[0]
    con.close()
    print(f"bronze={n_raw} fact={n_fact} rejected={n_rej} "
          f"recipients={len(recips)} runs={n_runs}")
    print(f"wrote {DB}")


if __name__ == "__main__":
    main()
