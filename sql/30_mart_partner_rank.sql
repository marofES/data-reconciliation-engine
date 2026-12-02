-- Partner scorecard: average quality over the period, first-vs-last movement, ranking with RANK().
DROP TABLE IF EXISTS mart_partner_rank;
CREATE TABLE mart_partner_rank AS
WITH agg AS (
  SELECT partner_id, SUM(records) AS records, ROUND(AVG(quality_score), 1) AS avg_quality_score, AVG(quality_score) AS avg_raw,
         ROUND(AVG(completeness_rate), 4) AS completeness_rate, ROUND(AVG(validity_rate), 4) AS validity_rate,
         ROUND(AVG(duplicate_rate), 4) AS duplicate_rate, ROUND(AVG(consistency_rate), 4) AS consistency_rate,
         ROUND(AVG(match_rate), 4) AS match_rate, ROUND(AVG(discrepancy_rate), 4) AS discrepancy_rate,
         ROUND(AVG(straight_through_rate), 4) AS straight_through_rate,
         MIN(week_date) AS first_week, MAX(week_date) AS last_week
  FROM mart_partner_week GROUP BY partner_id),
fl AS (
  SELECT a.partner_id,
         MAX(CASE WHEN k.week_date = a.first_week THEN k.quality_score END) AS first_score,
         MAX(CASE WHEN k.week_date = a.last_week  THEN k.quality_score END) AS last_score,
         MAX(CASE WHEN k.week_date = a.last_week  THEN k.price_exposure_eur END) AS latest_price_exposure_eur
  FROM agg a JOIN mart_partner_week k ON k.partner_id = a.partner_id GROUP BY a.partner_id)
SELECT RANK() OVER (ORDER BY a.avg_raw DESC) AS quality_rank, p.name AS partner_name, p.country,
       a.partner_id, a.records, a.avg_quality_score, a.completeness_rate, a.validity_rate, a.duplicate_rate, a.consistency_rate,
       a.match_rate, a.discrepancy_rate, a.straight_through_rate, a.first_week, a.last_week,
       f.first_score, f.last_score, ROUND(f.last_score - f.first_score, 1) AS score_change, f.latest_price_exposure_eur
FROM agg a JOIN fl f USING (partner_id) JOIN partner p USING (partner_id)
ORDER BY quality_rank;
