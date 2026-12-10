# P41 — Method: Automated Report Distribution & Approval Pack

## What this pack is

A weekly sales report that sends itself - on a schedule, to the right
people, with a sign-off step and a paper trail when anything goes
wrong. The client is a wholesale/retail shop (here the fictional
Chenab Wholesale Traders, Lahore). Every Monday at 08:00 the pack for
the week just ended (Monday-Sunday) is due to three people: the owner,
the manager and the accountant. The pack is one PDF report plus one
live-formula workbook.

## The schedule

- Every Monday 08:00, one run per week: R01 (Mon 7 Sep 2026, week W01)
  through R12 (Mon 23 Nov 2026, week W12).
- The run builds the report from the daily sales file, then distributes
  it. The distribution is logged per recipient - 36 scheduled
  deliveries in this sample (12 runs x 3 recipients).
- A run is ON TIME when every copy goes out at 08:00. It is LATE when
  the owner's copy goes out after 08:00. It is MISSED when nobody gets
  the pack at all.

## The approval flow (the part most automated reports skip)

1. The manager is the approver. She signs the pack off - in this
   sample, usually on Sunday evening.
2. The manager and the accountant get their copies at 08:00 whether
   or not the sign-off has happened yet.
3. The OWNER's copy waits for sign-off. It is never sent unsigned.
4. Cut-off: no sign-off by Monday 17:00 means the run is MISSED. The
   pack is never sent, a MISSED alert fires, and the missed pack is
   re-issued only on request - it is not silently folded into the next
   week's pack, because that would hide the gap.
5. Late sign-off: the owner's copy goes out the moment the sign-off
   lands, and a LATE alert fires with the delay in minutes.

Why the owner waits: the owner acts on the numbers (orders, prices,
cash). An unsigned pack is an unreviewed pack - the sign-off is the
one human check that the week's data is sane before the owner sees it.

## Failure handling

| Failure | What happens | Alert |
|---|---|---|
| Sign-off after 08:00 | Owner's copy sent late, same day | LATE |
| No sign-off by 17:00 | Run missed, nobody gets the pack | MISSED |
| A copy bounces (SMTP 550, mailbox full, bad address) | One automatic retry next morning 09:00; if that fails too, the copy stays unsent and the alert stays open | DELIVERY_FAILURE |
| A sale row is impossible (negative revenue/cost, zero orders) | Row rejected at load, logged in `load_rejected`, the clean copy kept | (load log, not an alert) |
| A duplicate day/category row | Second copy dropped, logged | (load log, not an alert) |

In this sample each failure happened exactly once, so every rule can
be proven from the log: R06 late (sign-off 09:42, 102 minutes late),
R07 delivery failure (accountant's copy bounced, retried Tue 09:00,
delivered), R08 missed (manager on leave, no sign-off by 17:00).

## The numbers in the pack

- Gross profit = revenue - cost; margin = gross profit / revenue.
- Weekly totals are live SUMIFS formulas over the daily sales in the
  workbook - change a sale and the report changes. The PDF is a
  snapshot of the same numbers; the workbook is the live version.
- On-time rate = runs delivered on time / runs scheduled.
  Delivery rate = recipient deliveries sent / scheduled.
- Every headline number in the README is recomputed from the raw
  files by `src/checks.py` - totals, delivery counts, approval counts
  and alert counts.

## Running it on a real shop

1. Replace `data/raw/daily_sales_SAMPLE.csv` with the shop's daily
   file (same columns: date, category, orders, units, revenue_pkr,
   cost_pkr) and `data/raw/recipients_SAMPLE.csv` with the real
   recipients.
2. Set the schedule day/time and the approver in `src/distribute.py`
   (the sample is Monday 08:00, approver = manager, cut-off 17:00).
3. Re-run steps 2-9 of the README. Point the mailer at the real
   addresses - the simulation in `src/distribute.py` writes the same
   log, sign-off sheet and alerts whether the copies go by real email
   or by simulation.
4. The `.db` file is never committed; it rebuilds from the scripts.

## Honest limits

- This pack simulates the schedule: no real email was sent in the
  sample. The log, sign-off sheet and alerts are the record of the
  simulated runs, and they are labelled as such.
- The pack reports the week that ended; it does not forecast next
  week (that is P15) and it does not clean the shop's data first
  (that is P2/P35/P39 - run those first if the daily file is messy).
- A missed week stays missed in the record. The pack does not invent
  a delivery that never happened.
