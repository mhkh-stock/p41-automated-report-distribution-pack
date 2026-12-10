-- P41 schema: bronze landing + silver/fact + recipients + schedule +
-- distribution log + sign-off + alerts + marts.
-- Grain: one row per day per category in fact_sales (84 days x 4
-- categories = 336 clean rows). The distribution is a SIMULATION of
-- the Monday 08:00 schedule: no real email is sent; the scheduler
-- replays the 12 Mondays and writes what each run did into
-- fact_deliveries / fact_signoff / dim_alerts.

CREATE TABLE bronze_sales (
    date TEXT, category TEXT, orders INTEGER, units INTEGER,
    revenue_pkr REAL, cost_pkr REAL
);

CREATE TABLE load_rejected (
    date TEXT, category TEXT, reason TEXT
);

CREATE TABLE fact_sales (
    date TEXT, category TEXT, orders INTEGER, units INTEGER,
    revenue_pkr REAL, cost_pkr REAL, week TEXT,
    PRIMARY KEY (date, category)
);

CREATE TABLE dim_recipients (
    name TEXT, role TEXT, email TEXT, receives TEXT, approval_role TEXT
);

-- One row per scheduled run (12 Mondays, 08:00, covering the week just ended).
CREATE TABLE dim_schedule (
    run_id TEXT PRIMARY KEY, week TEXT, week_start TEXT, week_end TEXT,
    scheduled_at TEXT
);

-- One row per run per recipient (12 x 3 = 36 deliveries).
CREATE TABLE fact_deliveries (
    run_id TEXT, recipient_role TEXT, recipient_name TEXT,
    scheduled_at TEXT, sent_at TEXT, status TEXT, attempts INTEGER,
    note TEXT,
    PRIMARY KEY (run_id, recipient_role)
);

-- One row per run: the approval / sign-off step.
CREATE TABLE fact_signoff (
    run_id TEXT PRIMARY KEY, week TEXT, scheduled_at TEXT,
    approver TEXT, approved_at TEXT, approval_status TEXT,
    run_status TEXT, note TEXT
);

-- Missed-run / late-run / delivery-failure alerts.
CREATE TABLE dim_alerts (
    alert_id TEXT PRIMARY KEY, run_id TEXT, alert_type TEXT,
    raised_at TEXT, detail TEXT, status TEXT
);

-- Analysis marts, written by src/analysis.py:
CREATE TABLE mart_weekly (
    week TEXT PRIMARY KEY, week_start TEXT, week_end TEXT,
    orders INTEGER, units INTEGER, revenue_pkr REAL, cost_pkr REAL,
    gross_profit_pkr REAL, margin_pct REAL
);

CREATE TABLE mart_distribution (
    metric TEXT PRIMARY KEY, value REAL, note TEXT
);
