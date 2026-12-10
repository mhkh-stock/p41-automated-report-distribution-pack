-- P41 analysis queries (run against data/processed/dist_analytics.db).
-- Every query here has a Python twin in src/analysis.py / src/checks.py;
-- the two must agree, or the pack does not ship.

-- Q1: row counts by week (expect 28 rows per week: 7 days x 4 categories).
SELECT week, COUNT(*) AS rows, SUM(orders) AS orders,
       SUM(units) AS units, SUM(revenue_pkr) AS revenue,
       SUM(cost_pkr) AS cost
FROM fact_sales GROUP BY week ORDER BY week;

-- Q2: 12-week totals.
SELECT COUNT(*) AS rows, SUM(orders) AS orders, SUM(units) AS units,
       SUM(revenue_pkr) AS revenue, SUM(cost_pkr) AS cost,
       SUM(revenue_pkr) - SUM(cost_pkr) AS gross_profit
FROM fact_sales;

-- Q3: revenue by category over the 12 weeks.
SELECT category, SUM(orders) AS orders, SUM(revenue_pkr) AS revenue,
       SUM(revenue_pkr) - SUM(cost_pkr) AS gross_profit
FROM fact_sales GROUP BY category ORDER BY revenue DESC;

-- Q4: runs by status (expect 10 on time, 1 late, 1 missed).
SELECT run_status, COUNT(*) AS runs FROM fact_signoff GROUP BY run_status;

-- Q5: deliveries by status (expect 33 sent, 3 missed).
SELECT status, COUNT(*) AS deliveries, SUM(attempts) AS attempts
FROM fact_deliveries GROUP BY status;

-- Q6: approvals by status (expect 10 on time, 1 late, 1 not given).
SELECT approval_status, COUNT(*) AS runs FROM fact_signoff
GROUP BY approval_status;

-- Q7: alerts by type (expect 1 LATE, 1 DELIVERY_FAILURE, 1 MISSED).
SELECT alert_type, COUNT(*) AS alerts FROM dim_alerts GROUP BY alert_type;

-- Q8: the missed run and its 3 missed deliveries.
SELECT d.run_id, d.recipient_role, d.status
FROM fact_deliveries d WHERE d.status = 'missed' ORDER BY d.recipient_role;

-- Q9: the late run - sign-off time vs scheduled time.
SELECT run_id, scheduled_at, approved_at, run_status
FROM fact_signoff WHERE run_status = 'delivered late';

-- Q10: rejected rows and their reasons.
SELECT date, category, reason FROM load_rejected ORDER BY date;
