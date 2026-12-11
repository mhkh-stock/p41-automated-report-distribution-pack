#!/usr/bin/env python3
"""Analyse the P41 sales + distribution data into marts + summary JSON.

Weekly totals come from fact_sales (per week: orders, units, revenue,
cost, gross profit, margin). Distribution headline counts come from
fact_deliveries / fact_signoff / dim_alerts. Every number in the
report, workbook and README is read from dist_summary.json - never
typed twice.

Run: python3 src/analysis.py   (after src/distribute.py)
Output: outputs/dist_summary.json (+ mart_weekly / mart_distribution)
"""
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "dist_analytics.db"
OUT = ROOT / "outputs" / "dist_summary.json"


def main():
    if not DB.is_file():
        print(f"FAIL: missing {DB} - run src/build_pipeline.py and "
              "src/distribute.py first", file=sys.stderr)
        raise SystemExit(1)
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    cur.execute("DELETE FROM mart_weekly")
    cur.execute("DELETE FROM mart_distribution")

    schedule = [dict(r) for r in con.execute(
        "SELECT * FROM dim_schedule ORDER BY run_id")]
    if not schedule:
        print("FAIL: dim_schedule is empty - re-run src/build_pipeline.py",
              file=sys.stderr)
        raise SystemExit(1)
    weekly = []
    # Every scheduled week appears, even a week with no sales rows
    # (shown as zeros, never silently dropped from the record).
    for r in con.execute(
            "SELECT s.week, s.week_start, s.week_end, "
            "COALESCE(SUM(f.orders),0) AS orders, "
            "COALESCE(SUM(f.units),0) AS units, "
            "COALESCE(SUM(f.revenue_pkr),0) AS revenue, "
            "COALESCE(SUM(f.cost_pkr),0) AS cost "
            "FROM dim_schedule s LEFT JOIN fact_sales f ON f.week = s.week "
            "GROUP BY s.week, s.week_start, s.week_end ORDER BY s.week"):
        d = dict(r)
        profit = d["revenue"] - d["cost"]
        margin = profit / d["revenue"] if d["revenue"] else 0.0
        weekly.append({
            "week": d["week"], "week_start": d["week_start"],
            "week_end": d["week_end"], "orders": d["orders"],
            "units": d["units"], "revenue": round(d["revenue"], 2),
            "cost": round(d["cost"], 2),
            "gross_profit": round(profit, 2),
            "margin_pct": round(margin, 6)})
        cur.execute("INSERT INTO mart_weekly VALUES (?,?,?,?,?,?,?,?,?)",
                    (d["week"], d["week_start"], d["week_end"], d["orders"],
                     d["units"], round(d["revenue"], 2), round(d["cost"], 2),
                     round(profit, 2), round(margin, 6)))

    # Category totals over the whole 12 weeks.
    categories = []
    for r in con.execute(
            "SELECT category, SUM(orders) AS orders, SUM(units) AS units, "
            "SUM(revenue_pkr) AS revenue, SUM(cost_pkr) AS cost "
            "FROM fact_sales GROUP BY category ORDER BY revenue DESC"):
        d = dict(r)
        categories.append({
            "category": d["category"], "orders": d["orders"],
            "units": d["units"], "revenue": round(d["revenue"], 2),
            "cost": round(d["cost"], 2),
            "gross_profit": round(d["revenue"] - d["cost"], 2)})

    q = lambda sql, *a: con.execute(sql, a).fetchone()[0]
    dist = {
        "runs_scheduled": q("SELECT COUNT(*) FROM dim_schedule"),
        "runs_on_time": q("SELECT COUNT(*) FROM fact_signoff "
                          "WHERE run_status='delivered on time'"),
        "runs_late": q("SELECT COUNT(*) FROM fact_signoff "
                       "WHERE run_status='delivered late'"),
        "runs_missed": q("SELECT COUNT(*) FROM fact_signoff "
                         "WHERE run_status='missed'"),
        "deliveries_scheduled": q("SELECT COUNT(*) FROM fact_deliveries"),
        "deliveries_sent": q("SELECT COUNT(*) FROM fact_deliveries "
                             "WHERE sent_at IS NOT NULL"),
        "deliveries_missed": q("SELECT COUNT(*) FROM fact_deliveries "
                               "WHERE status='missed'"),
        "delivery_attempts": q("SELECT SUM(attempts) FROM fact_deliveries"),
        "failed_attempts": q("SELECT SUM(attempts) - COUNT(*) FROM fact_deliveries "
                             "WHERE sent_at IS NOT NULL"),
        "retries": q("SELECT COUNT(*) FROM fact_deliveries WHERE attempts > 1"),
        "approvals_given": q("SELECT COUNT(*) FROM fact_signoff "
                             "WHERE approved_at IS NOT NULL"),
        "approvals_on_time": q("SELECT COUNT(*) FROM fact_signoff "
                               "WHERE approval_status='approved on time'"),
        "approvals_late": q("SELECT COUNT(*) FROM fact_signoff "
                            "WHERE approval_status='approved late'"),
        "approvals_missing": q("SELECT COUNT(*) FROM fact_signoff "
                               "WHERE approval_status='not given'"),
        "alerts_total": q("SELECT COUNT(*) FROM dim_alerts"),
        "alerts_late": q("SELECT COUNT(*) FROM dim_alerts "
                         "WHERE alert_type='LATE'"),
        "alerts_missed": q("SELECT COUNT(*) FROM dim_alerts "
                           "WHERE alert_type='MISSED'"),
        "alerts_failure": q("SELECT COUNT(*) FROM dim_alerts "
                            "WHERE alert_type='DELIVERY_FAILURE'"),
        "alerts_open": q("SELECT COUNT(*) FROM dim_alerts "
                         "WHERE status LIKE 'open%'"),
        "alerts_resolved": q("SELECT COUNT(*) FROM dim_alerts "
                             "WHERE status LIKE 'resolved%'"),
    }
    dist["on_time_rate_pct"] = round(
        100.0 * dist["runs_on_time"] / dist["runs_scheduled"], 1) \
        if dist["runs_scheduled"] else 0.0
    dist["delivery_rate_pct"] = round(
        100.0 * dist["deliveries_sent"] / dist["deliveries_scheduled"], 1) \
        if dist["deliveries_scheduled"] else 0.0
    dist["missed_weeks"] = [r[0] for r in con.execute(
        "SELECT week FROM fact_signoff WHERE run_status='missed' "
        "ORDER BY week")]
    dist["missed_runs"] = [r[0] for r in con.execute(
        "SELECT run_id FROM fact_signoff WHERE run_status='missed' "
        "ORDER BY run_id")]

    totals = {
        "orders": sum(w["orders"] for w in weekly),
        "units": sum(w["units"] for w in weekly),
        "revenue": round(sum(w["revenue"] for w in weekly), 2),
        "cost": round(sum(w["cost"] for w in weekly), 2),
        "gross_profit": round(sum(w["gross_profit"] for w in weekly), 2),
    }
    totals["margin_pct"] = round(totals["gross_profit"] / totals["revenue"], 6) \
        if totals["revenue"] else 0.0
    totals["avg_weekly_revenue"] = round(totals["revenue"] / len(weekly), 2)
    best = max(weekly, key=lambda w: w["revenue"])
    worst = min(weekly, key=lambda w: w["revenue"])
    last = weekly[-1]

    for k, v in dist.items():
        if isinstance(v, (int, float)):
            cur.execute("INSERT INTO mart_distribution VALUES (?,?,?)",
                        (k, float(v), ""))
    con.commit()

    summary = {
        "company_sample": "Chenab Wholesale Traders, Lahore (fictional)",
        "period": {"start": weekly[0]["week_start"],
                   "end": weekly[-1]["week_end"], "weeks": len(weekly),
                   "days": (date.fromisoformat(weekly[-1]["week_end"])
                            - date.fromisoformat(weekly[0]["week_start"])
                            ).days + 1},
        "schedule": {"day": "Monday", "time": "08:00",
                     "runs": len(schedule),
                     "recipients": [r[0] for r in con.execute(
                         "SELECT role FROM dim_recipients ORDER BY CASE role "
                         "WHEN 'owner' THEN 0 WHEN 'manager' THEN 1 "
                         "WHEN 'accountant' THEN 2 ELSE 3 END, role")]},
        "totals": totals,
        "weekly": weekly,
        "categories": categories,
        "best_week": {"week": best["week"], "revenue": best["revenue"]},
        "worst_week": {"week": worst["week"], "revenue": worst["revenue"]},
        "last_week": last,
        "distribution": dist,
        "rejected": [dict(r) for r in con.execute(
            "SELECT * FROM load_rejected ORDER BY date")],
    }
    con.close()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, indent=2))
    print(f"wrote {OUT}")
    print(f"{len(weekly)}-week revenue PKR {totals['revenue']:,.0f}, "
          f"profit PKR {totals['gross_profit']:,.0f}, "
          f"on-time {dist['runs_on_time']}/{dist['runs_scheduled']}, "
          f"missed {dist['runs_missed']}, alerts {dist['alerts_total']}")


if __name__ == "__main__":
    main()
