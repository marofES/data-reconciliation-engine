-- Week-over-week change per partner, using LAG over the weekly series.
DROP TABLE IF EXISTS mart_wow;
CREATE TABLE mart_wow AS
WITH w AS (
  SELECT d.partner_id, d.week_date,
         COUNT(*)                                                                  AS discrepancies,
         SUM(d.category = 'price_change')                                          AS price_changes,
         SUM(d.category = 'value_mismatch' AND d.field = 'supplier_item_id')       AS identifier_changes,
         SUM(d.category = 'missing_record' AND d.field = 'absent_from_submission') AS missing_products
  FROM discrepancy d GROUP BY 1, 2),
x AS (
  SELECT w.*, k.records,
         ROUND(1000.0 * w.discrepancies / k.records, 1) AS discrepancies_per_1000,
         LAG(w.discrepancies) OVER (PARTITION BY w.partner_id ORDER BY w.week_date) AS prev_discrepancies,
         LAG(k.quality_score) OVER (PARTITION BY w.partner_id ORDER BY w.week_date) AS prev_quality_score,
         k.quality_score
  FROM w JOIN mart_partner_week k USING (partner_id, week_date))
SELECT partner_id, week_date, records, discrepancies, discrepancies_per_1000, price_changes, identifier_changes, missing_products,
       prev_discrepancies, discrepancies - prev_discrepancies AS wow_change,
       ROUND(1.0 * (discrepancies - prev_discrepancies) / prev_discrepancies, 4) AS wow_pct,
       quality_score, ROUND(quality_score - prev_quality_score, 1) AS quality_score_change
FROM x ORDER BY partner_id, week_date;
