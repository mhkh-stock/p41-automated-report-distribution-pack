#!/usr/bin/env python3
"""Build the P41 Excel workbook (live formulas throughout).

Sheets:
  Report            headline KPIs as live formulas (incl. _xlfn.MAXIFS /
                    _xlfn.MINIFS / _xlfn.AGGREGATE - post-2007 functions
                    MUST carry the _xlfn. prefix or LibreOffice shows
                    #NAME? / #VALUE!) + the 12-week table (SUMIFS over
                    Sales Data)
  Sales Data        336 clean rows; gross profit and margin are formulas
  Distribution Log  36 rows (12 runs x 3 recipients), status as text
  Sign-off          12 rows, one per run: approval + run status
  Recipients        the 3 recipients and who approves what
  Alerts            the 3 alerts (LATE / DELIVERY_FAILURE / MISSED)
  Method            schedule, approval rule, failure handling

Run: python3 src/build_workbook.py   (after src/distribute.py)
Output: outputs/dist_workbook_SAMPLE.xlsx
"""
import json
import sqlite3
import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "processed" / "dist_analytics.db"
SUMMARY = ROOT / "outputs" / "dist_summary.json"
OUT = ROOT / "outputs" / "dist_workbook_SAMPLE.xlsx"

HDR_FILL = PatternFill("solid", fgColor="1F4E79")
HDR_FONT = Font(bold=True, color="FFFFFF")
TITLE_FONT = Font(bold=True, size=14)
BOLD = Font(bold=True)
MONEY = '#,##0'
MONEY2 = '#,##0.00'
PCT = '0.0%'


def header(ws, row, cols):
    for j, c in enumerate(cols, start=1):
        cell = ws.cell(row=row, column=j, value=c)
        cell.font = HDR_FONT
        cell.fill = HDR_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="center")


def dt(text):
    return datetime.strptime(text, "%Y-%m-%d %H:%M") if text else None


def main():
    for path, step in ((SUMMARY, "src/analysis.py"),
                       (DB, "src/build_pipeline.py + src/distribute.py")):
        if not path.is_file():
            print(f"FAIL: missing {path} - run {step} first",
                  file=sys.stderr)
            raise SystemExit(1)
    s = json.loads(SUMMARY.read_text())
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    sales = [dict(r) for r in con.execute(
        "SELECT * FROM fact_sales ORDER BY date, category")]
    deliveries = [dict(r) for r in con.execute(
        "SELECT * FROM fact_deliveries ORDER BY run_id, "
        "CASE recipient_role WHEN 'owner' THEN 0 WHEN 'manager' THEN 1 "
        "ELSE 2 END")]
    signoffs = [dict(r) for r in con.execute(
        "SELECT * FROM fact_signoff ORDER BY run_id")]
    recips = [dict(r) for r in con.execute(
        "SELECT * FROM dim_recipients ORDER BY "
        "CASE role WHEN 'owner' THEN 0 WHEN 'manager' THEN 1 ELSE 2 END")]
    alerts = [dict(r) for r in con.execute(
        "SELECT * FROM dim_alerts ORDER BY raised_at")]
    con.close()

    n_weeks = len(s["weekly"])
    wk_first, wk_last = 18, 17 + n_weeks
    total_row = wk_last + 1
    sd_last = 3 + len(sales)
    so_last = 3 + len(signoffs)
    dl_last = 3 + len(deliveries)
    al_last = 3 + max(len(alerts), 1)
    missed_weeks = s["distribution"].get("missed_weeks", [])
    wb = Workbook()

    # ---------- Report (first sheet) ----------
    rp = wb.active
    rp.title = "Report"
    rp["A1"] = "P41 - Automated Report Distribution & Approval Pack (SAMPLE)"
    rp["A1"].font = TITLE_FONT
    rp["A2"] = (f"Chenab Wholesale Traders, Lahore (fictional) - weekly sales, "
                f"{n_weeks} weeks, {s['period']['start']} to {s['period']['end']}. "
                f"Pack due every Monday 08:00 to "
                f"{', '.join(s['schedule']['recipients'])}; the waiting copy "
                f"waits for sign-off.")
    rp["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    rp.merge_cells("A2:I3")
    header(rp, 4, ["Headline", "Value", "Unit / note"])
    kpis = [
        (f"Total revenue ({n_weeks} weeks)", f"=SUM(F{wk_first}:F{wk_last})", MONEY, "PKR"),
        (f"Total gross profit ({n_weeks} weeks)", f"=SUM(H{wk_first}:H{wk_last})", MONEY, "PKR"),
        ("Average weekly revenue", f"=AVERAGE(F{wk_first}:F{wk_last})", MONEY2, "PKR per week"),
        ("Best week revenue", f"=_xlfn.MAXIFS(F{wk_first}:F{wk_last},F{wk_first}:F{wk_last},\">0\")", MONEY,
         f"PKR, highest of the {n_weeks} weeks"),
        ("Worst week revenue", f"=_xlfn.MINIFS(F{wk_first}:F{wk_last},F{wk_first}:F{wk_last},\">0\")", MONEY,
         f"PKR, lowest of the {n_weeks} weeks"),
        ("Average revenue per category-day",
         f"=_xlfn.AGGREGATE(1,6,'Sales Data'!F$4:F${sd_last})",
         MONEY2, "PKR per category-day (AVERAGE ignoring errors)"),
        ("Runs delivered on time", f"=COUNTIFS('Sign-off'!G$4:G${so_last},\"delivered on time\")",
         '0', f"of {len(signoffs)} scheduled runs"),
        ("Runs missed", f"=COUNTIF('Sign-off'!G$4:G${so_last},\"missed\")",
         '0', "runs with no sign-off by the 17:00 cut-off"),
        ("Recipient deliveries sent", f"=COUNTIF('Distribution Log'!G$4:G${dl_last},\"<>missed\")",
         '0', f"of {len(deliveries)} scheduled recipient deliveries"),
        ("Alerts raised", f"=COUNTA('Alerts'!A$4:A${al_last})",
         '0', f"{s['distribution']['alerts_late']} LATE + "
              f"{s['distribution']['alerts_failure']} DELIVERY_FAILURE + "
              f"{s['distribution']['alerts_missed']} MISSED"),
        ("On-time rate", f"=IF({len(signoffs)}=0,0,B11/{len(signoffs)})", PCT,
         f"runs on time / {len(signoffs)} scheduled"),
    ]
    for i, (label, formula, fmt, note) in enumerate(kpis, start=5):
        rp.cell(row=i, column=1, value=label).font = BOLD
        c = rp.cell(row=i, column=2, value=formula)
        if fmt:
            c.number_format = fmt
        rp.cell(row=i, column=3, value=note)
    rp["A16"] = ("Weekly table - every number below is a live SUMIFS formula over "
                 "Sales Data. "
                 + (f"{', '.join(missed_weeks)} is the missed week: its sales are "
                    "real, its pack was never sent." if missed_weeks
                    else "No week was missed in this window."))
    rp["A16"].alignment = Alignment(wrap_text=True, vertical="top")
    rp.merge_cells("A16:I16")
    header(rp, 17, ["Week", "Week start", "Week end", "Orders", "Units",
                    "Revenue (PKR)", "Cost (PKR)", "Gross profit (PKR)", "Margin"])
    for i, w in enumerate(s["weekly"], start=18):
        rp.cell(row=i, column=1, value=w["week"]).font = BOLD
        rp.cell(row=i, column=2, value=date.fromisoformat(w["week_start"])).number_format = "yyyy-mm-dd"
        rp.cell(row=i, column=3, value=date.fromisoformat(w["week_end"])).number_format = "yyyy-mm-dd"
        rp.cell(row=i, column=4,
               value=f"=SUMIFS('Sales Data'!D$4:D${sd_last},'Sales Data'!B$4:B${sd_last},A{i})")
        rp.cell(row=i, column=5,
               value=f"=SUMIFS('Sales Data'!E$4:E${sd_last},'Sales Data'!B$4:B${sd_last},A{i})")
        rp.cell(row=i, column=6,
               value=f"=SUMIFS('Sales Data'!F$4:F${sd_last},'Sales Data'!B$4:B${sd_last},A{i})").number_format = MONEY2
        rp.cell(row=i, column=7,
               value=f"=SUMIFS('Sales Data'!G$4:G${sd_last},'Sales Data'!B$4:B${sd_last},A{i})").number_format = MONEY2
        rp.cell(row=i, column=8, value=f"=F{i}-G{i}").number_format = MONEY2
        rp.cell(row=i, column=9, value=f"=IF(F{i}=0,0,H{i}/F{i})").number_format = PCT
    rp.cell(row=total_row, column=1, value="TOTAL").font = BOLD
    for col, letter in ((4, "D"), (5, "E"), (6, "F"), (7, "G"), (8, "H")):
        c = rp.cell(row=total_row, column=col,
                    value=f"=SUM({letter}{wk_first}:{letter}{wk_last})")
        c.font = BOLD
        c.number_format = MONEY2
    rp.cell(row=total_row, column=9,
            value=f"=IF(F{total_row}=0,0,H{total_row}/F{total_row})"
            ).number_format = PCT
    rp.cell(row=total_row, column=9).font = BOLD
    for col, w in zip("ABCDEFGHI", (10, 13, 13, 10, 10, 16, 16, 18, 10)):
        rp.column_dimensions[col].width = w

    # ---------- Sales Data ----------
    sd = wb.create_sheet("Sales Data")
    sd["A1"] = (f"Daily sales - Chenab Wholesale Traders (SAMPLE), "
                f"{len(sales)} rows ({s['period']['days']} days, "
                f"{len(s['categories'])} categories). Gross profit and "
                f"margin are live formulas.")
    sd["A1"].font = TITLE_FONT
    header(sd, 3, ["Date", "Week", "Category", "Orders", "Units",
                   "Revenue (PKR)", "Cost (PKR)", "Gross profit (PKR)", "Margin"])
    for i, r in enumerate(sales, start=4):
        sd.cell(row=i, column=1, value=date.fromisoformat(r["date"])).number_format = "yyyy-mm-dd"
        sd.cell(row=i, column=2, value=r["week"])
        sd.cell(row=i, column=3, value=r["category"])
        sd.cell(row=i, column=4, value=r["orders"])
        sd.cell(row=i, column=5, value=r["units"])
        sd.cell(row=i, column=6, value=r["revenue_pkr"]).number_format = MONEY2
        sd.cell(row=i, column=7, value=r["cost_pkr"]).number_format = MONEY2
        sd.cell(row=i, column=8, value=f"=F{i}-G{i}").number_format = MONEY2
        sd.cell(row=i, column=9, value=f"=IF(F{i}=0,0,H{i}/F{i})").number_format = PCT
    sd.freeze_panes = "A4"
    for col, w in zip("ABCDEFGHI", (12, 8, 15, 9, 9, 15, 15, 17, 9)):
        sd.column_dimensions[col].width = w

    # ---------- Distribution Log ----------
    dl = wb.create_sheet("Distribution Log")
    dl["A1"] = (f"Delivery log - {len(deliveries)} scheduled recipient "
                f"deliveries ({len(signoffs)} runs x {len(recips)} recipients). "
                f"Sent is blank where the run was missed.")
    dl["A1"].font = TITLE_FONT
    header(dl, 3, ["Run", "Week", "Recipient", "Role", "Scheduled", "Sent",
                   "Status", "Attempts", "Note"])
    for i, d in enumerate(deliveries, start=4):
        dl.cell(row=i, column=1, value=d["run_id"]).font = BOLD
        dl.cell(row=i, column=2, value=d["run_id"] and
               next(s["week"] for s in signoffs if s["run_id"] == d["run_id"]))
        dl.cell(row=i, column=3, value=d["recipient_name"])
        dl.cell(row=i, column=4, value=d["recipient_role"])
        dl.cell(row=i, column=5, value=dt(d["scheduled_at"])).number_format = "yyyy-mm-dd hh:mm"
        sent = dt(d["sent_at"])
        if sent:
            dl.cell(row=i, column=6, value=sent).number_format = "yyyy-mm-dd hh:mm"
        dl.cell(row=i, column=7, value=d["status"])
        dl.cell(row=i, column=8, value=d["attempts"])
        dl.cell(row=i, column=9, value=d["note"])
    dl.freeze_panes = "A4"
    for col, w in zip("ABCDEFGHI", (8, 8, 16, 11, 17, 17, 18, 9, 52)):
        dl.column_dimensions[col].width = w

    # ---------- Sign-off ----------
    so = wb.create_sheet("Sign-off")
    so["A1"] = ("Approval / sign-off sheet - one row per run. The owner's copy waits "
                "for the manager's sign-off; no sign-off by Monday 17:00 means the run "
                "is MISSED and the pack is never sent.")
    so["A1"].font = TITLE_FONT
    header(so, 3, ["Run", "Week", "Scheduled", "Approver", "Approved at",
                   "Approval status", "Run status", "Note"])
    for i, srow in enumerate(signoffs, start=4):
        so.cell(row=i, column=1, value=srow["run_id"]).font = BOLD
        so.cell(row=i, column=2, value=srow["week"])
        so.cell(row=i, column=3, value=dt(srow["scheduled_at"])).number_format = "yyyy-mm-dd hh:mm"
        so.cell(row=i, column=4, value=srow["approver"])
        appr = dt(srow["approved_at"])
        if appr:
            so.cell(row=i, column=5, value=appr).number_format = "yyyy-mm-dd hh:mm"
        so.cell(row=i, column=6, value=srow["approval_status"])
        so.cell(row=i, column=7, value=srow["run_status"]).font = BOLD
        so.cell(row=i, column=8, value=srow["note"])
    for col, w in zip("ABCDEFGH", (8, 8, 17, 22, 17, 16, 17, 52)):
        so.column_dimensions[col].width = w

    # ---------- Recipients ----------
    rc = wb.create_sheet("Recipients")
    rc["A1"] = "Recipients - who gets the pack, and who approves it (SAMPLE addresses)"
    rc["A1"].font = TITLE_FONT
    header(rc, 3, ["Name", "Role", "Email", "Receives", "Approval role"])
    for i, r in enumerate(recips, start=4):
        rc.cell(row=i, column=1, value=r["name"]).font = BOLD
        rc.cell(row=i, column=2, value=r["role"])
        rc.cell(row=i, column=3, value=r["email"])
        rc.cell(row=i, column=4, value=r["receives"])
        rc.cell(row=i, column=5, value=r["approval_role"])
    for col, w in zip("ABCDE", (16, 11, 32, 52, 48)):
        rc.column_dimensions[col].width = w

    # ---------- Alerts ----------
    al = wb.create_sheet("Alerts")
    al["A1"] = "Alerts - every missed, late or failed run raises one, with its resolution"
    al["A1"].font = TITLE_FONT
    header(al, 3, ["Alert ID", "Run", "Type", "Raised at", "Detail", "Status"])
    for i, a in enumerate(alerts, start=4):
        al.cell(row=i, column=1, value=a["alert_id"]).font = BOLD
        al.cell(row=i, column=2, value=a["run_id"])
        al.cell(row=i, column=3, value=a["alert_type"])
        al.cell(row=i, column=4, value=dt(a["raised_at"])).number_format = "yyyy-mm-dd hh:mm"
        al.cell(row=i, column=5, value=a["detail"])
        al.cell(row=i, column=6, value=a["status"])
    for col, w in zip("ABCDEF", (22, 8, 18, 17, 62, 34)):
        al.column_dimensions[col].width = w

    # ---------- Method ----------
    md = wb.create_sheet("Method")
    md["A1"] = "Method & rules (read this before quoting a number)"
    md["A1"].font = TITLE_FONT
    lines = [
        f"Schedule: every Monday 08:00 the pack for the week just ended (Mon-Sun) is due to {len(recips)} recipients - {', '.join(s['schedule']['recipients'])}.",
        "Approval: the manager signs the pack off. The manager and the accountant get their copies at 08:00; the OWNER's copy waits for sign-off.",
        "Cut-off: no sign-off by Monday 17:00 means the run is MISSED - nobody gets the pack, and a MISSED alert fires. The missed pack is re-issued only on request.",
        f"Late sign-off: sign-off after 08:00 (but by the 17:00 cut-off) sends the waiting copy late and raises a LATE alert. {s['distribution']['runs_late']} late run(s) in this window.",
        f"Delivery failure: a bounced copy is retried automatically the next morning at 09:00, once, and raises a DELIVERY_FAILURE alert. {s['distribution']['alerts_failure']} bounce(s) in this window.",
        "Gross profit = revenue - cost; margin = gross profit / revenue. All weekly totals are live SUMIFS formulas over Sales Data - change a sale and the report changes.",
        f"SAMPLE data: Chenab Wholesale Traders is fictional; the {len(sales)} daily rows are generated (seed 41). The schedule, approval flow and failure handling are real - run them on a real shop's daily file the same way.",
    ]
    for i, line in enumerate(lines, start=3):
        c = md.cell(row=i, column=1, value=f"{i - 2}. {line}")
        c.alignment = Alignment(wrap_text=True, vertical="top")
        md.merge_cells(start_row=i, start_column=1, end_row=i, end_column=6)
        md.row_dimensions[i].height = 30
    md.column_dimensions["A"].width = 150

    wb.save(OUT)
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
