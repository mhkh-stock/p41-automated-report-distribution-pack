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

    wb = Workbook()

    # ---------- Report (first sheet) ----------
    rp = wb.active
    rp.title = "Report"
    rp["A1"] = "P41 - Automated Report Distribution & Approval Pack (SAMPLE)"
    rp["A1"].font = TITLE_FONT
    rp["A2"] = ("Chenab Wholesale Traders, Lahore (fictional) - weekly sales, "
                "12 weeks, 31 Aug - 22 Nov 2026. Pack due every Monday 08:00 to "
                "owner, manager and accountant; the owner's copy waits for the "
                "manager's sign-off.")
    rp["A2"].alignment = Alignment(wrap_text=True, vertical="top")
    rp.merge_cells("A2:I3")
    header(rp, 4, ["Headline", "Value", "Unit / note"])
    kpis = [
        ("Total revenue (12 weeks)", "=SUM(F18:F29)", MONEY, "PKR"),
        ("Total gross profit (12 weeks)", "=SUM(H18:H29)", MONEY, "PKR"),
        ("Average weekly revenue", "=AVERAGE(F18:F29)", MONEY2, "PKR per week"),
        ("Best week revenue", "=_xlfn.MAXIFS(F18:F29,F18:F29,\">0\")", MONEY,
         "PKR, highest of the 12 weeks"),
        ("Worst week revenue", "=_xlfn.MINIFS(F18:F29,F18:F29,\">0\")", MONEY,
         "PKR, lowest of the 12 weeks"),
        ("Average revenue per category-day",
         "=_xlfn.AGGREGATE(1,6,'Sales Data'!F$4:F$339)",
         MONEY2, "PKR per category-day (AVERAGE ignoring errors)"),
        ("Runs delivered on time", "=COUNTIFS('Sign-off'!G$4:G$15,\"delivered on time\")",
         '0', "of 12 scheduled runs"),
        ("Runs missed", "=COUNTIF('Sign-off'!G$4:G$15,\"missed\")",
         '0', "runs with no sign-off by the 17:00 cut-off"),
        ("Recipient deliveries sent", "=COUNTIF('Distribution Log'!G$4:G$39,\"<>missed\")",
         '0', "of 36 scheduled recipient deliveries"),
        ("Alerts raised", "=COUNTA('Alerts'!A$4:A$6)",
         '0', "1 LATE + 1 DELIVERY_FAILURE + 1 MISSED"),
        ("On-time rate", "=B11/12", PCT, "runs on time / 12 scheduled"),
    ]
    for i, (label, formula, fmt, note) in enumerate(kpis, start=5):
        rp.cell(row=i, column=1, value=label).font = BOLD
        c = rp.cell(row=i, column=2, value=formula)
        if fmt:
            c.number_format = fmt
        rp.cell(row=i, column=3, value=note)
    rp["A16"] = ("Weekly table - every number below is a live SUMIFS formula over "
                 "Sales Data. W08 is the missed week: its sales are real, its pack "
                 "was never sent.")
    rp["A16"].alignment = Alignment(wrap_text=True, vertical="top")
    rp.merge_cells("A16:I16")
    header(rp, 17, ["Week", "Week start", "Week end", "Orders", "Units",
                    "Revenue (PKR)", "Cost (PKR)", "Gross profit (PKR)", "Margin"])
    for i, w in enumerate(s["weekly"], start=18):
        rp.cell(row=i, column=1, value=w["week"]).font = BOLD
        rp.cell(row=i, column=2, value=date.fromisoformat(w["week_start"])).number_format = "yyyy-mm-dd"
        rp.cell(row=i, column=3, value=date.fromisoformat(w["week_end"])).number_format = "yyyy-mm-dd"
        rp.cell(row=i, column=4,
               value=f"=SUMIFS('Sales Data'!D$4:D$339,'Sales Data'!B$4:B$339,A{i})")
        rp.cell(row=i, column=5,
               value=f"=SUMIFS('Sales Data'!E$4:E$339,'Sales Data'!B$4:B$339,A{i})")
        rp.cell(row=i, column=6,
               value=f"=SUMIFS('Sales Data'!F$4:F$339,'Sales Data'!B$4:B$339,A{i})").number_format = MONEY2
        rp.cell(row=i, column=7,
               value=f"=SUMIFS('Sales Data'!G$4:G$339,'Sales Data'!B$4:B$339,A{i})").number_format = MONEY2
        rp.cell(row=i, column=8, value=f"=F{i}-G{i}").number_format = MONEY2
        rp.cell(row=i, column=9, value=f"=IF(F{i}=0,0,H{i}/F{i})").number_format = PCT
    rp.cell(row=30, column=1, value="TOTAL").font = BOLD
    for col, letter in ((4, "D"), (5, "E"), (6, "F"), (7, "G"), (8, "H")):
        c = rp.cell(row=30, column=col, value=f"=SUM({letter}18:{letter}29)")
        c.font = BOLD
        c.number_format = MONEY2
    rp.cell(row=30, column=9, value="=IF(F30=0,0,H30/F30)").number_format = PCT
    rp.cell(row=30, column=9).font = BOLD
    for col, w in zip("ABCDEFGHI", (10, 13, 13, 10, 10, 16, 16, 18, 10)):
        rp.column_dimensions[col].width = w

    # ---------- Sales Data ----------
    sd = wb.create_sheet("Sales Data")
    sd["A1"] = ("Daily sales - Chenab Wholesale Traders (SAMPLE), 336 rows "
                "(84 days x 4 categories). Gross profit and margin are live formulas.")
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
    dl["A1"] = ("Delivery log - 36 scheduled recipient deliveries (12 runs x 3 recipients). "
                "Sent is blank where the run was missed.")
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
        "Schedule: every Monday 08:00 the pack for the week just ended (Mon-Sun) is due to 3 recipients - owner, manager, accountant.",
        "Approval: the manager signs the pack off. The manager and the accountant get their copies at 08:00; the OWNER's copy waits for sign-off.",
        "Cut-off: no sign-off by Monday 17:00 means the run is MISSED - nobody gets the pack, and a MISSED alert fires. The missed pack is re-issued only on request.",
        "Late sign-off: sign-off after 08:00 sends the owner's copy late and raises a LATE alert. One late run happened in this sample (R06, 102 minutes late).",
        "Delivery failure: a bounced copy is retried automatically the next morning at 09:00, once, and raises a DELIVERY_FAILURE alert. One bounce happened in this sample (R07, accountant, SMTP 550 mailbox full).",
        "Gross profit = revenue - cost; margin = gross profit / revenue. All weekly totals are live SUMIFS formulas over Sales Data - change a sale and the report changes.",
        "SAMPLE data: Chenab Wholesale Traders is fictional; the 336 daily rows are generated (seed 41). The schedule, approval flow and failure handling are real - run them on a real shop's daily file the same way.",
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
