-- Data quality and reconciliation KPIs per partner and weekly submission.
-- Inputs: product_clean, validation_result, discrepancy, row_entity, consistency_stat, kpi_weights, assumptions
CREATE INDEX IF NOT EXISTS ix_disc_clean ON discrepancy(clean_id);
CREATE INDEX IF NOT EXISTS ix_val_sub ON validation_result(submission_id, row_number);

DROP TABLE IF EXISTS mart_partner_week;
CREATE TABLE mart_partner_week AS
WITH rec AS (            -- completeness inputs: six required fields per record
  SELECT partner_id, week_date,
         COUNT(*)                         AS records,
         SUM(is_duplicate_row)            AS dup_rows,
         SUM((item_id_original <> '') + (name_original <> '') + (brand_original <> '') +
             (price_original <> '') + (weight_original <> '') + (qty_original <> '')) AS filled_required
  FROM product_clean GROUP BY 1, 2),
invalid AS (             -- rows failing at least one value-validity rule
  SELECT s.partner_id, s.week_date, COUNT(*) AS invalid_rows
  FROM (SELECT DISTINCT submission_id, row_number FROM validation_result WHERE rule_type = 'validity') v
  JOIN submission s ON s.submission_id = v.submission_id
  GROUP BY 1, 2),
dupprod AS (
  SELECT partner_id, week_date, COUNT(*) AS dup_product_rows
  FROM discrepancy WHERE category = 'duplicate' AND field = 'product' GROUP BY 1, 2),
matched AS (
  SELECT p.partner_id, p.week_date,
         SUM(e.product_id IS NOT NULL)        AS matched_rows,
         SUM(e.match_status = 'confirmed')    AS confirmed_rows
  FROM product_clean p JOIN row_entity e ON e.clean_id = p.clean_id GROUP BY 1, 2),
flagged AS (             -- matched rows with at least one data-level discrepancy
  SELECT partner_id, week_date, COUNT(DISTINCT clean_id) AS matched_rows_with_disc
  FROM discrepancy WHERE clean_id > 0 AND product_id IS NOT NULL AND category <> 'missing_record' GROUP BY 1, 2),
straight AS (            -- confirmed, non-duplicate records with no discrepancy at all
  SELECT p.partner_id, p.week_date, COUNT(*) AS straight_rows
  FROM product_clean p JOIN row_entity e ON e.clean_id = p.clean_id
  WHERE e.match_status = 'confirmed' AND p.is_duplicate_row = 0
    AND NOT EXISTS (SELECT 1 FROM discrepancy d WHERE d.clean_id = p.clean_id)
  GROUP BY 1, 2),
money AS (
  SELECT partner_id, week_date,
         -- money is only counted on confirmed matches; suggested matches wait for review
         SUM(CASE WHEN category = 'value_mismatch' AND field = 'price' AND match_status = 'confirmed' THEN exposure_eur END) AS price_exposure_eur,
         SUM(CASE WHEN category = 'value_mismatch' AND field = 'price' AND match_status = 'suggested' THEN exposure_eur END) AS unconfirmed_exposure_eur,
         SUM(CASE WHEN category = 'quantity_mismatch' AND match_status = 'confirmed' THEN exposure_eur END)                 AS quantity_gap_value_eur,
         SUM(CASE WHEN category = 'price_change' AND match_status = 'confirmed' THEN exposure_eur END)                      AS price_change_value_eur,
         COUNT(DISTINCT CASE WHEN clean_id > 0 THEN clean_id END)                          AS rows_with_issues
  FROM discrepancy GROUP BY 1, 2),
w AS (SELECT MAX(CASE WHEN component = 'completeness' THEN weight END) AS wc,
             MAX(CASE WHEN component = 'validity'     THEN weight END) AS wv,
             MAX(CASE WHEN component = 'uniqueness'   THEN weight END) AS wu,
             MAX(CASE WHEN component = 'consistency'  THEN weight END) AS ws FROM kpi_weights),
a AS (SELECT MAX(CASE WHEN key = 'manual_minutes_per_record' THEN value END)        AS manual_min,
             MAX(CASE WHEN key = 'review_minutes_per_discrepancy' THEN value END)   AS review_min FROM assumptions)
SELECT r.partner_id, r.week_date, r.records,
       ROUND(1.0 * r.filled_required / (r.records * 6), 4)                                   AS completeness_rate,
       ROUND(1.0 - COALESCE(i.invalid_rows, 0) * 1.0 / r.records, 4)                         AS validity_rate,
       ROUND((r.dup_rows + COALESCE(dp.dup_product_rows, 0)) * 1.0 / r.records, 4)           AS duplicate_rate,
       ROUND(1.0 * c.fields_equal / c.fields_compared, 4)                                    AS consistency_rate,
       ROUND(100.0 * (w.wc * (1.0 * r.filled_required / (r.records * 6))
                    + w.wv * (1.0 - COALESCE(i.invalid_rows, 0) * 1.0 / r.records)
                    + w.wu * (1.0 - (r.dup_rows + COALESCE(dp.dup_product_rows, 0)) * 1.0 / r.records)
                    + w.ws * (1.0 * c.fields_equal / c.fields_compared)), 1)                 AS quality_score,
       ROUND(1.0 * m.matched_rows / r.records, 4)                                            AS match_rate,
       ROUND(1.0 * COALESCE(f.matched_rows_with_disc, 0) / m.matched_rows, 4)                AS discrepancy_rate,
       ROUND(1.0 * (r.records - m.matched_rows) / r.records, 4)                              AS missing_record_rate,
       ROUND(1.0 * COALESCE(s.straight_rows, 0) / r.records, 4)                              AS straight_through_rate,
       m.matched_rows, m.confirmed_rows, COALESCE(mo.rows_with_issues, 0) AS rows_with_issues,
       ROUND(COALESCE(mo.price_exposure_eur, 0), 2)      AS price_exposure_eur,
       ROUND(COALESCE(mo.unconfirmed_exposure_eur, 0), 2) AS unconfirmed_exposure_eur,
       ROUND(COALESCE(mo.quantity_gap_value_eur, 0), 2)  AS quantity_gap_value_eur,
       ROUND(COALESCE(mo.price_change_value_eur, 0), 2)  AS price_change_value_eur,
       ROUND((r.records * a.manual_min - COALESCE(mo.rows_with_issues, 0) * a.review_min) / 60.0, 1) AS hours_saved_estimate
FROM rec r
JOIN matched m USING (partner_id, week_date)
JOIN consistency_stat c USING (partner_id, week_date)
LEFT JOIN invalid i USING (partner_id, week_date)
LEFT JOIN dupprod dp USING (partner_id, week_date)
LEFT JOIN flagged f USING (partner_id, week_date)
LEFT JOIN straight s USING (partner_id, week_date)
LEFT JOIN money mo USING (partner_id, week_date)
CROSS JOIN w CROSS JOIN a
ORDER BY r.partner_id, r.week_date;
