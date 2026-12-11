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
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DB = ROOT / "data" / "processed" / "dist_analytics.db"
SCHEMA = ROOT / "data" / "schema.sql"

SALES_COLS = ["date", "category", "orders", "units", "revenue_pkr", "cost_pkr"]
RECIP_COLS = ["name", "role", "email", "receives", "approval_role"]


def fail(msg):
    print(f"FAIL: {msg}", file=sys.stderr)
    raise SystemExit(1)


def read_csv(name, cols):
    path = RAW / name
    if not path.is_file():
        fail(f"missing input {path} - restore it or run src/generate_data.py "
             "for the SAMPLE files; existing database left untouched")
    with open(path, newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            fail(f"{name} is empty (no header row); database left untouched")
        got = [c.strip() for c in reader.fieldnames]
        if got != cols:
            fail(f"{name} columns {got} do not match expected {cols}; "
                 "database left untouched")
        rows = [{k.strip(): (v.strip() if isinstance(v, str) else v)
                 for k, v in r.items() if k is not None} for r in reader]
    if not rows:
        fail(f"{name} has a header but no data rows; database left untouched")
    return rows


def main():
    # Validate everything BEFORE touching the existing database, so a
    # bad client file can never destroy the last good build.
    if not SCHEMA.is_file():
        fail(f"missing {SCHEMA}; database left untouched")
    raw_rows = read_csv("daily_sales_SAMPLE.csv", SALES_COLS)
    recips = read_csv("recipients_SAMPLE.csv", RECIP_COLS)
    for i, r in enumerate(raw_rows, start=2):
        try:
            r["_date"] = date.fromisoformat(r["date"])
            r["_orders"] = int(r["orders"]); r["_units"] = int(r["units"])
            r["_revenue"] = float(r["revenue_pkr"])
            r["_cost"] = float(r["cost_pkr"])
        except (ValueError, TypeError):
            fail(f"daily_sales_SAMPLE.csv line {i}: unparseable date/number "
                 f"in {r}; database left untouched")
        if not r["category"]:
            fail(f"daily_sales_SAMPLE.csv line {i}: blank category; "
                 "database left untouched")
    roles = [r["role"] for r in recips]
    if len(set(roles)) != len(roles) or not all(roles):
        fail(f"recipients_SAMPLE.csv roles must be non-blank and unique, "
             f"got {roles}; database left untouched")
    if not any(r["approval_role"].upper().startswith("APPROVER")
               for r in recips):
        fail("recipients_SAMPLE.csv: no recipient marked APPROVER in "
             "approval_role; database left untouched")
    # Schedule derived from the file: weeks start on the Monday of the
    # first sale week and run to the week of the last sale.
    first = min(r["_date"] for r in raw_rows)
    last = max(r["_date"] for r in raw_rows)
    start = first - timedelta(days=first.weekday())
    weeks = (last - start).days // 7 + 1

    def week_of(d):
        return f"W{(d - start).days // 7 + 1:02d}"

    DB.parent.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.read_text())
    cur = con.cursor()
    cur.executemany(
        "INSERT INTO bronze_sales VALUES (?,?,?,?,?,?)",
        [(r["date"], r["category"], r["_orders"], r["_units"],
          r["_revenue"], r["_cost"]) for r in raw_rows])

    # Silver: validate first (impossible values), then drop duplicates.
    seen, rejected, clean = set(), [], []
    for r in raw_rows:
        key = (r["date"], r["category"])
        if r["_revenue"] < 0 or r["_cost"] < 0:
            rejected.append((r["date"], r["category"],
                             "revenue/cost < 0 (impossible)"))
            continue
        if r["_orders"] <= 0 or r["_units"] <= 0:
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
        [(r["date"], r["category"], r["_orders"], r["_units"],
          r["_revenue"], r["_cost"], week_of(r["_date"])) for r in clean])

    cur.executemany(
        "INSERT INTO dim_recipients VALUES (?,?,?,?,?)",
        [(r["name"], r["role"], r["email"], r["receives"], r["approval_role"])
         for r in recips])

    # One Monday-08:00 run per week present in the file.
    for i in range(weeks):
        week_start = start + timedelta(days=7 * i)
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
