#!/usr/bin/env python3
"""Generate the SAMPLE daily sales data for P41 (Chenab Wholesale Traders).

12 weeks, Mon 2026-08-31 -> Sun 2026-11-22 (84 days), 4 categories,
one row per day per category = 336 clean rows. Each week W01..W12 is
reported the following Monday at 08:00 (see src/distribute.py).

Planted defects (2, so the loader's DQ rules can be proven):
  * 2026-09-30 Staples appears twice (duplicate day/category row).
  * 2026-10-14 Beverages has revenue_pkr = -500 (impossible).
Clean rows: 336. Raw rows: 338.

Deterministic: seed 41. Run: python3 src/generate_data.py
Outputs: data/raw/daily_sales_SAMPLE.csv,
         data/raw/recipients_SAMPLE.csv,
         data/raw/data_manifest.json
"""
import csv
import json
import random
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"

SEED = 41
START = date(2026, 8, 31)   # a Monday
WEEKS = 12
DAYS = WEEKS * 7

# Per-category generation parameters (daily means, week 1).
# margin = 1 - cost_rate. Weekend uplift: Sat 1.25x, Sun 1.15x.
CATEGORIES = {
    "Staples":       {"orders": 95, "units_per_order": 4.1, "order_value": 620,
                      "cost_rate": 0.82, "sd": 0.08},
    "Beverages":     {"orders": 60, "units_per_order": 3.4, "order_value": 480,
                      "cost_rate": 0.78, "sd": 0.09},
    "Personal Care": {"orders": 45, "units_per_order": 2.6, "order_value": 750,
                      "cost_rate": 0.72, "sd": 0.10},
    "Household":     {"orders": 38, "units_per_order": 2.9, "order_value": 980,
                      "cost_rate": 0.75, "sd": 0.10},
}
WEEKLY_GROWTH = 0.02   # orders grow ~2% per week (trend, not a result)
WEEKEND = {5: 1.25, 6: 1.15}   # weekday(): Sat=5, Sun=6

RECIPIENTS = [
    {"name": "Malik Imran", "role": "owner",
     "email": "owner@chenabtraders-sample.pk",
     "receives": "Weekly report pack (PDF + workbook) - only after sign-off",
     "approval_role": "Receives the signed-off pack; does not approve"},
    {"name": "Sana Tariq", "role": "manager",
     "email": "manager@chenabtraders-sample.pk",
     "receives": "Weekly report pack (PDF + workbook) + approval request",
     "approval_role": "APPROVER - signs off the pack before it goes to the owner"},
    {"name": "Bilal Ahmed", "role": "accountant",
     "email": "accounts@chenabtraders-sample.pk",
     "receives": "Weekly report pack (PDF + workbook) for the books",
     "approval_role": "Receives the pack; does not approve"},
]


def gen_day(rng, day, cat, params):
    week = (day - START).days // 7
    dow_factor = WEEKEND.get(day.weekday(), 1.0)
    growth = 1 + WEEKLY_GROWTH * week
    orders = max(5, int(round(params["orders"] * growth * dow_factor
                              * rng.gauss(1.0, params["sd"]))))
    units = int(round(orders * params["units_per_order"]
                      * rng.uniform(0.97, 1.03)))
    revenue = round(orders * params["order_value"] * rng.gauss(1.0, 0.05), 2)
    cost = round(revenue * params["cost_rate"] * rng.gauss(1.0, 0.02), 2)
    return {"date": day.isoformat(), "category": cat, "orders": orders,
            "units": units, "revenue_pkr": revenue, "cost_pkr": cost}


def main():
    rng = random.Random(SEED)
    RAW.mkdir(parents=True, exist_ok=True)
    rows = []
    for i in range(DAYS):
        day = START + timedelta(days=i)
        for cat, params in CATEGORIES.items():
            rows.append(gen_day(rng, day, cat, params))

    # Planted defect 1: duplicate of 2026-09-30 Staples (same values).
    dup = dict(next(r for r in rows
                    if r["date"] == "2026-09-30" and r["category"] == "Staples"))
    rows.append(dup)
    # Planted defect 2: impossible revenue on 2026-10-14 Beverages.
    bad = dict(next(r for r in rows
                    if r["date"] == "2026-10-14" and r["category"] == "Beverages"))
    bad["revenue_pkr"] = -500.0
    rows.append(bad)
    rows.sort(key=lambda r: (r["date"], r["category"]))

    with open(RAW / "daily_sales_SAMPLE.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "category", "orders",
                                          "units", "revenue_pkr", "cost_pkr"])
        w.writeheader()
        w.writerows(rows)

    with open(RAW / "recipients_SAMPLE.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["name", "role", "email",
                                          "receives", "approval_role"])
        w.writeheader()
        w.writerows(RECIPIENTS)

    manifest = {
        "project": "P41 Automated Report Distribution & Approval Pack",
        "company_sample": "Chenab Wholesale Traders, Lahore (fictional)",
        "seed": SEED,
        "period": {"start": START.isoformat(),
                   "end": (START + timedelta(days=DAYS - 1)).isoformat(),
                   "weeks": WEEKS, "days": DAYS},
        "schedule": {"day": "Monday", "time": "08:00",
                     "runs": WEEKS,
                     "first_run": "2026-09-07 08:00",
                     "last_run": "2026-11-23 08:00"},
        "recipients": [r["role"] for r in RECIPIENTS],
        "categories": list(CATEGORIES.keys()),
        "counts": {"raw_rows_total": len(rows), "clean_rows": DAYS * len(CATEGORIES)},
        "planted_defects": [
            {"date": "2026-09-30", "category": "Staples",
             "problem": "duplicate day/category row",
             "rule": "second copy dropped"},
            {"date": "2026-10-14", "category": "Beverages",
             "problem": "revenue_pkr = -500 (impossible)",
             "rule": "row rejected, day/category kept from its clean copy"},
        ],
        "note": "SAMPLE data generated with a fixed seed. The category "
                "parameters above are the generation settings, not "
                "measured results - measured results are computed from "
                "the generated rows by src/analysis.py and the "
                "distribution outcomes by src/distribute.py.",
    }
    with open(RAW / "data_manifest.json", "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"wrote {len(rows)} raw rows "
          f"({DAYS * len(CATEGORIES)} clean + 2 planted defects)")
    print(f"wrote {len(RECIPIENTS)} recipients")


if __name__ == "__main__":
    main()
