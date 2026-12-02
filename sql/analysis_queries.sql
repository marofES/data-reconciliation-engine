-- Analyst queries against data/warehouse.db (SQLite). Each one answers a question from the project specification.
-- Run them with:  sqlite3 data/warehouse.db < sql/analysis_queries.sql   or from notebooks/analysis.ipynb.

-- Q1. Which partners have the most missing values, and in which fields? (completeness)
SELECT partner_id,
       ROUND(100.0 * SUM(name_original = '')   / COUNT(*), 1) AS missing_name_pct,
       ROUND(100.0 * SUM(price_original = '')  / COUNT(*), 1) AS missing_price_pct,
       ROUND(100.0 * SUM(weight_original = '') / COUNT(*), 1) AS missing_weight_pct
FROM product_clean
GROUP BY partner_id
ORDER BY missing_weight_pct DESC;

-- Q2. Missing records, found with an anti-join: products a partner sent in an earlier week but not in the latest week.
WITH latest AS (SELECT MAX(week_date) AS w FROM product_clean),
seen_before AS (
  SELECT DISTINCT p.partner_id, e.product_id
  FROM product_clean p JOIN row_entity e ON e.clean_id = p.clean_id, latest
  WHERE p.week_date < latest.w AND e.product_id IS NOT NULL),
seen_now AS (
  SELECT DISTINCT p.partner_id, e.product_id
  FROM product_clean p JOIN row_entity e ON e.clean_id = p.clean_id, latest
  WHERE p.week_date = latest.w AND e.product_id IS NOT NULL)
SELECT b.partner_id, COUNT(*) AS products_gone_missing
FROM seen_before b LEFT JOIN seen_now n ON n.partner_id = b.partner_id AND n.product_id = b.product_id
WHERE n.product_id IS NULL
GROUP BY b.partner_id;

-- Q3. Biggest price exposure per product category, ranked inside each category (window function).
WITH latest AS (SELECT MAX(week_date) AS w FROM discrepancy),
x AS (
  SELECT m.category, d.product_id, SUM(d.exposure_eur) AS exposure_eur
  FROM discrepancy d JOIN master_product m ON m.product_id = d.product_id, latest
  WHERE d.week_date = latest.w AND d.category = 'value_mismatch' AND d.field = 'price' AND d.match_status = 'confirmed'
  GROUP BY m.category, d.product_id)
SELECT category, product_id, ROUND(exposure_eur) AS exposure_eur,
       RANK() OVER (PARTITION BY category ORDER BY exposure_eur DESC) AS rank_in_category
FROM x
WHERE exposure_eur > 0
ORDER BY category, rank_in_category
LIMIT 40;

-- Q4. Which discrepancy categories are most common and most costly? (counts and confirmed money, whole period)
SELECT category, severity, COUNT(*) AS discrepancies,
       ROUND(SUM(CASE WHEN match_status = 'confirmed' THEN exposure_eur END)) AS confirmed_exposure_eur
FROM discrepancy
GROUP BY category, severity
ORDER BY discrepancies DESC;

-- Q5. Which partners change prices most often between submissions? (LAG-based series from the trend mart)
SELECT partner_id, SUM(price_changes) AS price_changes, SUM(identifier_changes) AS identifier_changes,
       ROUND(1000.0 * SUM(price_changes) / SUM(records), 1) AS price_changes_per_1000_records
FROM mart_wow
GROUP BY partner_id
ORDER BY price_changes_per_1000_records DESC;

-- Q6. Same product listed under two supplier ids by one partner (possible duplicate suppliers/products).
SELECT e.partner_id, e.product_id, COUNT(DISTINCT e.supplier_item_id) AS supplier_ids, GROUP_CONCAT(e.supplier_item_id, ', ') AS ids
FROM entity_map e
GROUP BY e.partner_id, e.product_id
HAVING COUNT(DISTINCT e.supplier_item_id) > 1
ORDER BY supplier_ids DESC, e.partner_id
LIMIT 25;

-- Q7. How are matches distributed by method and partner, and how much of it still needs a human?
SELECT partner_id, match_type, status, COUNT(*) AS items, SUM(n_rows) AS records
FROM entity_map
GROUP BY partner_id, match_type, status
ORDER BY partner_id, records DESC;

-- Q8. Is data quality getting better or worse? Score movement with running change (window).
SELECT partner_id, week_date, quality_score,
       ROUND(quality_score - FIRST_VALUE(quality_score) OVER (PARTITION BY partner_id ORDER BY week_date), 1) AS change_since_first_week
FROM mart_partner_week
ORDER BY partner_id, week_date;

-- Q9. Which validation rules fail most often?
SELECT rule_id, rule_type, SUM(checked) AS checked, SUM(failed) AS failed, ROUND(100.0 * SUM(failed) / SUM(checked), 2) AS fail_pct
FROM validation_summary
GROUP BY rule_id, rule_type
ORDER BY failed DESC;

-- Q10. Estimated manual hours saved per partner for the whole period (assumptions are in the assumptions table).
SELECT partner_id, ROUND(SUM(hours_saved_estimate), 1) AS hours_saved
FROM mart_partner_week
GROUP BY partner_id
ORDER BY hours_saved DESC;
