#!/usr/bin/env python3
"""Build the P41 distributed weekly report PDF (2 pages) from dist_summary.json.

This is the pack itself - the file the Monday 08:00 run sends out.
Page 1: the Week 12 report (16-22 Nov 2026): headline KPIs, the 7 daily
        rows, the category table and the category chart.
Page 2: the 12-week record: revenue trend chart, the distribution
        and approval record (12 runs), method and honest limits.

Run: python3 src/build_report.py   (after src/build_charts.py)
Output: outputs/weekly_report_SAMPLE.pdf
"""
import json
import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (Image, Paragraph, SimpleDocTemplate,
                                Spacer, Table, TableStyle, PageBreak)

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = ROOT / "outputs" / "dist_summary.json"
DB = ROOT / "data" / "processed" / "dist_analytics.db"
OUT = ROOT / "outputs" / "weekly_report_SAMPLE.pdf"

styles = getSampleStyleSheet()
H1 = styles["Heading1"]
H2 = styles["Heading2"]
BODY = styles["BodyText"]
SMALL = styles["BodyText"]
SMALL.fontSize = 9
SMALL.leading = 12


def table(data, widths, header=True):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    cmds = [("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 4),
            ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if header:
        cmds += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
                 ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(cmds))
    return t


def p(text, style=BODY):
    return Paragraph(text, style)


def main():
    for path, step in ((SUMMARY, "src/analysis.py"),
                       (DB, "src/build_pipeline.py + src/distribute.py"),
                       (ROOT / "outputs" / "category_mix.png",
                        "src/build_charts.py"),
                       (ROOT / "outputs" / "weekly_revenue_trend.png",
                        "src/build_charts.py")):
        if not path.is_file():
            print(f"FAIL: missing {path} - run {step} first",
                  file=sys.stderr)
            raise SystemExit(1)
    s = json.loads(SUMMARY.read_text())
    last = s["last_week"]
    d = s["distribution"]
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    daily = [dict(r) for r in con.execute(
        "SELECT date, SUM(orders) AS orders, SUM(units) AS units, "
        "SUM(revenue_pkr) AS revenue, SUM(cost_pkr) AS cost "
        "FROM fact_sales WHERE week=? GROUP BY date ORDER BY date",
        (last["week"],))]
    signoffs = [dict(r) for r in con.execute(
        "SELECT * FROM fact_signoff ORDER BY run_id")]
    fact_rows = con.execute("SELECT COUNT(*) FROM fact_sales").fetchone()[0]
    con.close()
    n_weeks = len(s["weekly"])
    wk_no = int(last["week"][1:]) if last["week"][1:].isdigit() else n_weeks
    last_signoff = signoffs[-1] if signoffs else {}
    run_monday = date.fromisoformat(last["week_end"]) + timedelta(days=1)
    missed_runs = d.get("missed_runs", [])
    missed_weeks = d.get("missed_weeks", [])

    doc = SimpleDocTemplate(str(OUT), pagesize=A4,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            leftMargin=16 * mm, rightMargin=16 * mm,
                            title=f"P41 - Weekly Report Pack {last['week']} (SAMPLE)",
                            author="Muhammad Hashir")
    story = []
    story.append(p(f"Weekly Sales Report - Week {wk_no}", H1))
    story.append(p(f"Chenab Wholesale Traders, Lahore (SAMPLE) - week {wk_no}, "
                   f"{last['week_start']} to {last['week_end']} - distributed "
                   f"{run_monday.isoformat()}, 08:00, to "
                   f"{', '.join(s['schedule']['recipients'])}",
                   styles["Heading3"]))
    story.append(p(f"<b>Week {wk_no}: revenue PKR {last['revenue']:,.0f}, gross profit "
                   f"PKR {last['gross_profit']:,.0f} "
                   f"({last['margin_pct'] * 100:.1f}% margin), {last['orders']:,} orders, "
                   f"{last['units']:,} units.</b> Against the {n_weeks}-week average weekly "
                   f"revenue of PKR {s['totals']['avg_weekly_revenue']:,.0f}, week {wk_no} is "
                   f"{'above' if last['revenue'] >= s['totals']['avg_weekly_revenue'] else 'below'} "
                   f"average. Best week of the {n_weeks} was {s['best_week']['week']} "
                   f"(PKR {s['best_week']['revenue']:,.0f}); worst was "
                   f"{s['worst_week']['week']} (PKR {s['worst_week']['revenue']:,.0f}).",
                   BODY))
    story.append(p(f"Signed off by {last_signoff.get('approver', 'the approver')} "
                   f"at {last_signoff.get('approved_at') or 'not given'} "
                   f"({last_signoff.get('approval_status', '')}); run "
                   f"{last_signoff.get('run_id', '')} status: "
                   f"{last_signoff.get('run_status', '')}. This is the last "
                   f"of the {n_weeks}-week sample.", BODY))
    story.append(Spacer(1, 4 * mm))
    story.append(p(f"Week {wk_no}, day by day", H2))
    rows = [["Day", "Orders", "Units", "Revenue (PKR)", "Cost (PKR)",
             "Gross profit (PKR)"]]
    for r in daily:
        rows.append([r["date"], f"{r['orders']:,}", f"{r['units']:,}",
                     f"{r['revenue']:,.0f}", f"{r['cost']:,.0f}",
                     f"{r['revenue'] - r['cost']:,.0f}"])
    rows.append(["TOTAL", f"{last['orders']:,}", f"{last['units']:,}",
                 f"{last['revenue']:,.0f}", f"{last['cost']:,.0f}",
                 f"{last['gross_profit']:,.0f}"])
    story.append(table(rows, [28 * mm, 22 * mm, 22 * mm, 36 * mm, 36 * mm, 36 * mm]))
    story.append(Spacer(1, 4 * mm))
    story.append(p(f"Week {wk_no} by category", H2))
    crows = [["Category", "Orders", "Units", "Revenue (PKR)", "Gross profit (PKR)",
              "Share of revenue"]]
    con = sqlite3.connect(DB)
    for r in con.execute(
            "SELECT category, SUM(orders), SUM(units), SUM(revenue_pkr), "
            "SUM(cost_pkr) FROM fact_sales WHERE week=? "
            "GROUP BY category ORDER BY SUM(revenue_pkr) DESC", (last["week"],)):
        crows.append([r[0], f"{r[1]:,}", f"{r[2]:,}", f"{r[3]:,.0f}",
                      f"{r[3] - r[4]:,.0f}", f"{100 * r[3] / last['revenue']:.1f}%"])
    con.close()
    story.append(table(crows, [32 * mm, 22 * mm, 22 * mm, 36 * mm, 38 * mm, 30 * mm]))
    story.append(Spacer(1, 3 * mm))
    story.append(Image(str(ROOT / "outputs" / "category_mix.png"),
                       width=132 * mm, height=50 * mm))
    story.append(Spacer(1, 3 * mm))
    story.append(p("How to read this pack: revenue is what the shop took in, cost is "
                   "what the goods cost, gross profit is the difference. Margin is "
                   "profit divided by revenue. Every number here is a live formula in "
                   "the workbook that travels with this PDF - change a sale and the "
                   "report changes.", BODY))
    story.append(PageBreak())

    story.append(p(f"The {n_weeks}-week record - sales and delivery", H1))
    story.append(p(f"Weekly revenue over the {n_weeks} weeks. "
                   + (f"{', '.join(missed_weeks)} bar(s) in red: sales happened, "
                      "but the pack was never sent - nobody signed it off by "
                      "the 17:00 cut-off." if missed_weeks
                      else "No week was missed in this window."), BODY))
    story.append(Image(str(ROOT / "outputs" / "weekly_revenue_trend.png"),
                       width=178 * mm, height=58 * mm))
    story.append(Spacer(1, 3 * mm))
    story.append(p(f"Distribution & approval record - {len(signoffs)} runs", H2))
    drows = [["Run", "Week", "Scheduled", "Approved", "Run status", "Alert"]]
    alert_by_run = {}
    con = sqlite3.connect(DB)
    for r in con.execute("SELECT * FROM dim_alerts ORDER BY run_id"):
        alert_by_run.setdefault(r[1], []).append(r[2])
    con.close()
    for so in signoffs:
        drows.append([so["run_id"], so["week"], so["scheduled_at"],
                      so["approved_at"] or "—", so["run_status"],
                      ", ".join(alert_by_run.get(so["run_id"], ["—"]))])
    story.append(table(drows, [14 * mm, 14 * mm, 34 * mm, 34 * mm, 34 * mm, 50 * mm]))
    story.append(Spacer(1, 3 * mm))
    story.append(p(f"<b>{n_weeks}-week delivery record:</b> {d['runs_scheduled']} runs scheduled, "
                   f"{d['runs_on_time']} on time, {d['runs_late']} late, "
                   f"{d['runs_missed']} missed - on-time rate {d['on_time_rate_pct']}%. "
                   f"Of {d['deliveries_scheduled']} scheduled recipient deliveries, "
                   f"{d['deliveries_sent']} were sent ({d['delivery_rate_pct']}%) and "
                   f"{d['deliveries_missed']} missed" + (f" ({chr(44).join(missed_runs)})" if missed_runs else "") + ". "
                   f"{d['failed_attempts']} delivery attempt failed and was retried. "
                   f"Approvals: {d['approvals_given']} given "
                   f"({d['approvals_on_time']} on time, {d['approvals_late']} late), "
                   f"{d['approvals_missing']} never given. "
                   f"Alerts: {d['alerts_total']} in total ({d['alerts_late']} LATE, {d['alerts_failure']} DELIVERY_FAILURE, "
                   f"{d['alerts_missed']} MISSED) - {d['alerts_resolved']} resolved, {d['alerts_open']} still open.",
                   BODY))
    story.append(p("Method, assumptions and honest limits", H2))
    for line in [
        "Gross profit = revenue - cost; margin = gross profit / revenue. Weekly totals are live SUMIFS formulas over the daily sales in the workbook.",
        "The owner's copy waits for the manager's sign-off; the manager and accountant get theirs at 08:00. No sign-off by Monday 17:00 = missed run, pack never sent, MISSED alert. A bounced copy retries once, next morning 09:00.",
        "The distribution is a SIMULATION of the Monday 08:00 schedule on the sample data - no real email was sent. On a real client the same script drives the mailer; the log, sign-off sheet and alerts are the same shape.",
        f"{len(s['rejected'])} raw row(s) were rejected by the loader "
        f"({'; '.join(r['date'] + ' ' + r['category'] + ': ' + r['reason'] for r in s['rejected']) or 'none'}); "
        f"the fact table holds exactly the {fact_rows} clean rows.",
        f"SAMPLE: Chenab Wholesale Traders is fictional and the {fact_rows} daily rows are generated (seed 41). The schedule, approval flow and failure handling are real - run them on a real shop's daily file the same way (see docs/method.md).",
    ]:
        story.append(p("&bull; " + line, BODY))
    doc.build(story)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
