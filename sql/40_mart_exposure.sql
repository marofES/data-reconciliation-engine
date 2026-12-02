-- Where does the money at risk sit? Latest submission week only (current standing, not summed across weeks).
DROP TABLE IF EXISTS mart_exposure_pareto;
CREATE TABLE mart_exposure_pareto AS
WITH latest AS (SELECT MAX(week_date) AS w FROM discrepancy),
by_prod AS (
  SELECT d.product_id, m.name, m.category, m.brand, COUNT(DISTINCT d.partner_id) AS partners, SUM(d.exposure_eur) AS exposure_eur
  FROM discrepancy d JOIN master_product m ON m.product_id = d.product_id, latest
  WHERE d.week_date = latest.w AND d.category = 'value_mismatch' AND d.field = 'price' AND d.match_status = 'confirmed' GROUP BY d.product_id)
SELECT ROW_NUMBER() OVER (ORDER BY exposure_eur DESC) AS rank_no, product_id, name, category, brand, partners,
       ROUND(exposure_eur, 2) AS exposure_eur,
       ROUND(100.0 * SUM(exposure_eur) OVER (ORDER BY exposure_eur DESC) / SUM(exposure_eur) OVER (), 2) AS cumulative_pct
FROM by_prod ORDER BY rank_no;

DROP TABLE IF EXISTS mart_exposure_category;
CREATE TABLE mart_exposure_category AS
WITH latest AS (SELECT MAX(week_date) AS w FROM discrepancy)
SELECT m.category AS product_category, d.partner_id, COUNT(*) AS price_mismatches, ROUND(SUM(d.exposure_eur), 2) AS exposure_eur,
       ROUND(AVG(ABS(d.pct_diff)), 4) AS avg_abs_pct_diff
FROM discrepancy d JOIN master_product m ON m.product_id = d.product_id, latest
WHERE d.week_date = latest.w AND d.category = 'value_mismatch' AND d.field = 'price' AND d.match_status = 'confirmed'
GROUP BY 1, 2 ORDER BY exposure_eur DESC;
