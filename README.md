# P41 — Automated Report Distribution & Approval Pack: the right report, to the right people, on time, every time

**Client (SAMPLE):** Chenab Wholesale Traders, Lahore — fictional
wholesale/retail shop · **Period:** Mon 2026-08-31 → Sun 2026-11-22,
12 weeks, 84 days · **Schedule:** every Monday 08:00, 12 runs (R01–R12)
· **Recipients:** owner, manager, accountant · **Status: SAMPLE
delivery on DEMO data**
**Tools:** Python · SQL (SQLite) · Excel (live formulas) · reportlab
**Deliverable:** `outputs/weekly_report_SAMPLE.pdf` +
`outputs/dist_workbook_SAMPLE.xlsx` + the delivery log and sign-off
sheet — a scheduled report pack with approval and a paper trail, not
another dashboard

> ⚠️ **What this is and is not.** Chenab Wholesale Traders is a
> fictional shop and the 336 daily rows are demo data, generated to
> show the method. No real business, person or email address is
> involved. What is real is the method: the same Monday-08:00
> schedule, the same sign-off rule, the same cut-off and retry rules
> and the same delivery log run on a real shop's daily file the same
> way, and every number in the report is recomputed from the data,
> never typed. The distribution itself is a SIMULATION: no real email
> was sent. This pack answers a different question from P7 and P16:
> P7 built the monthly report and P16 automated building it — P41
> proves it actually ARRIVED, approved, on time, every week, and
> shows exactly what happened the weeks it did not.

## Business question it answers

> "Every Monday my owner, manager and accountant need the week's numbers — approved, on time, every time. How do I know it actually went out?"

A shop that emails reports by hand cannot answer that: somebody
forgets, somebody sends the unreviewed draft, and nobody can prove
afterwards who got what and when. This delivery answers it with a
fixed Monday-08:00 schedule, a sign-off step the owner's copy waits
for, a delivery log (one row per run per recipient), a sign-off sheet
(one row per run) and alerts for the three ways a run can fail —
late, missed, bounced — each proven once in this sample.

## The method (plainly stated)

**Schedule:** every Monday 08:00 the pack for the week just ended
(Mon–Sun) is due to 3 recipients — owner, manager, accountant.
12 runs: R01 (Mon 7 Sep 2026, week W01) through R12 (Mon 23 Nov
2026, week W12).

**Approval:** the manager signs the pack off. The manager and the
accountant get their copies at 08:00; the OWNER's copy waits for
sign-off and is never sent unsigned.

**Cut-off:** no sign-off by Monday 17:00 means the run is MISSED —
nobody gets the pack, a MISSED alert fires, and the missed pack is
re-issued only on request. It is not silently folded into the next
week's pack, because that would hide the gap.

**Late sign-off:** the owner's copy goes out the moment the sign-off
lands, and a LATE alert fires with the delay.

**Delivery failure:** a bounced copy is retried automatically the
next morning at 09:00, once. If that fails too, the copy stays
unsent and the alert stays open.

**The numbers:** gross profit = revenue − cost; margin = gross
profit / revenue. Weekly totals are live SUMIFS formulas over the
daily sales in the workbook.

**The 2 planted defects:** 1 duplicate row (2026-09-30, Staples —
second copy dropped) and 1 impossible row (2026-10-14, Beverages,
revenue −500 — rejected). Both sit in `load_rejected` with their
reason; the fact table holds exactly the 336 clean rows.

**Limits, stated upfront:** the distribution in this sample is a
simulation — the log, sign-off sheet and alerts record the simulated
runs, and they are labelled as such. On a real client the same script
drives the mailer and the records are the same shape. A missed week
stays missed in the record; the pack never invents a delivery that
did not happen.

## What is inside

| File | What it does |
|---|---|
| `outputs/weekly_report_SAMPLE.pdf` | The deliverable: the 2-page Week 12 report — day-by-day, by category, plus the 12-week distribution record |
| `outputs/dist_workbook_SAMPLE.xlsx` | The deliverable: Report (live KPIs + 12-week table) + Sales Data (336 rows, formulas) + Distribution Log (36 rows) + Sign-off (12 rows) + Recipients + Alerts + Method |
| `outputs/delivery_log_SAMPLE.csv` | The audit trail: all 36 scheduled recipient deliveries, sent time, status, attempts |
| `outputs/signoff_SAMPLE.csv` | The approval record: all 12 runs, approver, sign-off time, run status |
| `outputs/dist_summary.json` | Machine-readable headline numbers — every other file reads it |
| `outputs/weekly_revenue_trend.png` | Weekly revenue bars + 12-week average line (W08 red: sales happened, pack never sent) |
| `outputs/category_mix.png` | Revenue by category, 12 weeks |
| `data/raw/daily_sales_SAMPLE.csv` | Daily sales rows: 338 rows (336 clean + 2 planted defects) |
| `data/raw/recipients_SAMPLE.csv` | The 3 recipients (owner, manager, accountant) |
| `data/raw/data_manifest.json` | Generation contract + planted-defect list |
| `data/processed/dist_analytics.db` | The built warehouse (SQLite — generated locally; NOT stored in the repo, rebuilds from the scripts) |
| `data/schema.sql` | Bronze + fact + recipients + schedule + deliveries + sign-off + alerts + marts DDL |
| `data/README.md` | Data dictionary + planted defects + known quirks |
| `sql/analysis_queries.sql` | The 10 analysis queries (weekly totals, runs, deliveries, approvals, alerts, rejections) |
| `docs/method.md` + `docs/method.pdf` | The run-book: schedule, approval flow, failure handling, how to run it on a real shop |
| `src/generate_data.py` | Makes the SAMPLE files (seed 41; NOT run on a real client file) |
| `src/build_pipeline.py` | Loads CSVs into the warehouse, enforces the load rules, builds the 12-run schedule |
| `src/distribute.py` | Simulates the Monday 08:00 schedule: deliveries, sign-offs, alerts → log + sign-off CSVs |
| `src/analysis.py` | Weekly marts + distribution headline counts → summary JSON |
| `src/build_charts.py` | Builds the 2 charts |
| `src/build_workbook.py` | Builds the workbook: 7 sheets, live formulas incl. _xlfn. MAXIFS/MINIFS/AGGREGATE |
| `src/recalc.py` | Recalculates the workbook in LibreOffice (headless) |
| `src/build_report.py` | Builds the 2-page report PDF |
| `src/build_method.py` | Renders docs/method.md as a PDF |
| `src/checks.py` | Verification suite — 421 checks, all passing (incl. LibreOffice recalc) |
| `src/run_all.py` | One-command rebuild + checks (`--client` skips SAMPLE generation) |
| `requirements.txt` | Pinned: `openpyxl==3.1.2`, `reportlab==5.0.1`, `matplotlib==3.8.4`, `numpy==1.26.4` (Python 3.12) |

## How it fits together

```
Daily file (338 raw rows) ──▶ bronze_sales ──▶ fact_sales (336 clean rows)
   (2 rows rejected)              load_rejected (2 rows, reasons)
                                                        ▼
                              dim_schedule (12 Monday-08:00 runs)
                              src/distribute.py ──▶ fact_deliveries (36)
                                                    fact_signoff (12)
                                                    dim_alerts (3)
                                                        ▼
                              mart_weekly (12 weeks) + mart_distribution
                                                        ▼
                     src/build_workbook.py ──▶ dist_workbook_SAMPLE.xlsx
                     src/build_report.py   ──▶ weekly_report_SAMPLE.pdf
                     src/build_charts.py   ──▶ 2 charts
                        ▲ src/checks.py verifies all of it (421 checks)
```

## Headline numbers (SAMPLE — Chenab Wholesale Traders, 12 weeks)

- **12-week revenue PKR 15,693,755, gross profit PKR 3,517,503
  (22.4% margin)** — 23,468 orders, 80,812 units, average weekly
  revenue PKR 1,307,813.
- **Best week W12: PKR 1,469,076. Worst week W01: PKR 1,160,588.**
  Revenue rose every few weeks with the ~2% weekly trend in the
  sample data — W01 to W12 is +26.6%.
- **Staples is the engine: PKR 5,869,240 (37.4% of revenue)**,
  then Household PKR 3,660,116, Personal Care PKR 3,344,517,
  Beverages PKR 2,819,884. Personal Care has the best margin
  (27.9%); Staples the thinnest (18.0%).
- **Week 12 (the report in the PDF): revenue PKR 1,469,076, gross
  profit PKR 321,672 (21.9% margin), 2,200 orders, 7,609 units** —
  the strongest week of the 12.

## Distribution record — the 12 runs (this is the point of the pack)

| Run | Week | Scheduled | Approved | Run status | Alert |
|---|---|---|---|---|---|
| R01 | W01 | Mon 07 Sep 08:00 | Sun 06 Sep 17:20 | delivered on time | — |
| R02 | W02 | Mon 14 Sep 08:00 | Sun 13 Sep 18:05 | delivered on time | — |
| R03 | W03 | Mon 21 Sep 08:00 | Sun 20 Sep 16:40 | delivered on time | — |
| R04 | W04 | Mon 28 Sep 08:00 | Sun 27 Sep 19:15 | delivered on time | — |
| R05 | W05 | Mon 05 Oct 08:00 | Sun 04 Oct 17:55 | delivered on time | — |
| R06 | W06 | Mon 12 Oct 08:00 | Mon 12 Oct 09:42 | **delivered late** | LATE |
| R07 | W07 | Mon 19 Oct 08:00 | Sun 18 Oct 18:30 | delivered on time | DELIVERY_FAILURE |
| R08 | W08 | Mon 26 Oct 08:00 | — (manager on leave) | **missed** | MISSED |
| R09 | W09 | Mon 02 Nov 08:00 | Sun 01 Nov 17:10 | delivered on time | — |
| R10 | W10 | Mon 09 Nov 08:00 | Sun 08 Nov 18:45 | delivered on time | — |
| R11 | W11 | Mon 16 Nov 08:00 | Sun 15 Nov 16:25 | delivered on time | — |
| R12 | W12 | Mon 23 Nov 08:00 | Sun 22 Nov 19:05 | delivered on time | — |

- **On-time rate 83.3% — 10 of 12 runs on time, 1 late, 1 missed.**
  Of 36 scheduled recipient deliveries, **33 were sent (91.7%)**
  and 3 missed with run R08.
- **Approvals: 11 given (10 on time, 1 late), 1 never given.**
  The one late sign-off (R06, 102 minutes late) sent the owner's
  copy at 09:42; the manager and accountant still got theirs at
  08:00.
- **1 delivery attempt failed and was retried:** R07, the
  accountant's copy bounced (SMTP 550, mailbox full); the automatic
  retry Tue 20 Oct 09:00 delivered. 34 attempts in total for 33
  sent deliveries.
- **Alerts: 3 in total** — 1 LATE, 1 DELIVERY_FAILURE, 1 MISSED.
  2 resolved, 1 still open (the missed R08 pack, which must be
  re-issued on request).
- **W08 is reported, not hidden:** its sales (PKR 1,367,938) are in
  the weekly table, and its pack is recorded as never sent. A pack
  that hides a missed week is worse than no pack at all.

## Same logic, three ways — and they must agree

The headline numbers exist in three forms: the SQL in `sql/`, the
workbook's formulas, and the report PDF. `src/checks.py` runs all
three against the raw files and compares them — a mistake in any one
shows up as a failure. The workbook's formulas were also
recalculated in LibreOffice: every total matches the recompute
exactly, with zero error values, including the `_xlfn.`-prefixed
MAXIFS/MINIFS/AGGREGATE lookups.

## Reproduce it (2 minutes)

First time only: `pip install -r requirements.txt`, then one command
rebuilds everything and runs all 421 checks:

```bash
python3 src/run_all.py          # SAMPLE rebuild + checks
python3 src/run_all.py --client # your CSVs in data/raw/, same pipeline
```

The individual steps it runs, for reference:

```bash
python3 src/generate_data.py   # SAMPLE data -> data/raw/
python3 src/build_pipeline.py  # CSVs -> data/processed/dist_analytics.db
python3 src/distribute.py      # 12 simulated runs -> delivery log + sign-off
python3 src/analysis.py        # weekly marts -> outputs/dist_summary.json
python3 src/build_charts.py    # 2 charts
python3 src/build_workbook.py  # outputs/dist_workbook_SAMPLE.xlsx
python3 src/recalc.py          # LibreOffice recalc -> outputs/.recalc/
python3 src/build_report.py    # outputs/weekly_report_SAMPLE.pdf (2 pages)
python3 src/build_method.py    # docs/method.pdf
python3 src/checks.py          # 421 checks — expect all passing
```

On a real client file, replace the two CSVs in `data/raw/` with the
shop's daily file and recipients (same columns), mark the approver in the recipients file, and re-run
`python3 src/run_all.py --client`. The schedule (weeks, runs) is derived
from your file's dates; a sign-off after the 17:00 cut-off is a missed run. The `.db` file is never committed; it rebuilds from the
scripts.
