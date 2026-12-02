-- Resolution tracking on the simulated discrepancy workflow.
DROP TABLE IF EXISTS mart_resolution;
CREATE TABLE mart_resolution AS
WITH latest AS (SELECT MAX(week_date) AS w FROM discrepancy),
t AS (
  SELECT d.*, CAST((julianday(latest.w) - julianday(d.week_date)) / 7 AS INTEGER) AS age_weeks,
         CASE WHEN d.status IN ('Resolved', 'Closed', 'Rejected') THEN 1 ELSE 0 END AS is_done
  FROM discrepancy d, latest)
SELECT category, partner_id, severity, owner, COUNT(*) AS discrepancies, SUM(is_done) AS done, COUNT(*) - SUM(is_done) AS open_items,
       ROUND(AVG(resolution_days), 1) AS avg_resolution_days, ROUND(AVG(partner_response_hours), 1) AS avg_partner_response_hours,
       ROUND(AVG(CASE WHEN is_done = 0 THEN age_weeks END), 2) AS avg_open_age_weeks
FROM t GROUP BY category, partner_id, severity, owner;
