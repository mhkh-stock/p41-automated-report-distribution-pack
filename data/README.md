# Data — P41 Automated Report Distribution & Approval Pack

## Files

| File | Rows | What it is |
|---|---|---|
| `raw/daily_sales_SAMPLE.csv` | 338 | Daily sales rows as received: 336 clean rows + 2 planted defects |
| `raw/recipients_SAMPLE.csv` | 3 | The 3 recipients (owner, manager, accountant) |
| `raw/data_manifest.json` | — | Generation contract: seed, schedule, planted-defect list |
| `processed/dist_analytics.db` | — | Built SQLite warehouse (NOT committed; rebuilds from the scripts) |
| `schema.sql` | — | Bronze + fact + recipients + schedule + deliveries + sign-off + alerts + marts DDL |

## `daily_sales_SAMPLE.csv` — data dictionary

| Column | Type | Meaning |
|---|---|---|
| `date` | date (YYYY-MM-DD) | The day. 2026-08-31 to 2026-11-22, 12 weeks, Mon-Sun |
| `category` | text | Staples, Beverages, Personal Care, Household |
| `orders` | integer | Orders that day in that category |
| `units` | integer | Units sold that day in that category |
| `revenue_pkr` | real | Revenue that day in that category (PKR) |
| `cost_pkr` | real | Cost of the goods sold that day (PKR) |

Derived (computed by the pipeline, never typed): `week` (W01-W12),
gross profit (`revenue - cost`), margin (`gross profit / revenue`).
See `docs/method.md`.

## Planted defects (2) — the loader must catch both

| Date | Category | Problem | Loader rule |
|---|---|---|---|
| 2026-09-30 | Staples | Duplicate day/category row (identical copy) | Second copy dropped |
| 2026-10-14 | Beverages | `revenue_pkr = -500` (impossible) | Row rejected; the clean copy of the same day/category is kept |

Both rejected rows sit in `load_rejected` with their reason. The fact
table holds exactly the 336 clean rows: 84 days x 4 categories, 28 rows
per week.

## `recipients_SAMPLE.csv` — data dictionary

| Column | Meaning |
|---|---|
| `name` | Recipient's name (sample) |
| `role` | owner / manager / accountant |
| `email` | Sample address - no real email is ever sent in this pack |
| `receives` | What the recipient gets each Monday |
| `approval_role` | Who approves: only the manager signs the pack off |

## Known quirks of this SAMPLE

- Week W08's sales are real, but its pack was never sent (run R08
  missed - no sign-off). The weekly table still shows W08's sales;
  the distribution record shows the gap. Do not "fix" this by
  pretending W08 was delivered.
- Revenue grows ~2% per week in the generation settings (trend), and
  Saturdays run ~25% above a weekday. Those are generation settings,
  not measured results. Measured results are computed from the rows.
