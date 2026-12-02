# Insight report: supplier data reconciliation

*Synthetic data, eight weekly submissions, five partners. All figures are reproducible with `python -m dre run`. Workflow statuses and resolution times are simulated and are not findings.*

## 1. Context and question

A distributor receives product catalogues from five suppliers every week, each in a different format, unit system and currency. Staff compare them with the internal product master by hand. The questions: how reliable is each supplier's data, where do supplier and master disagree, what does it cost, and which problems should be fixed first?

## 2. Data and method

117,696 supplier records (five partners, eight weeks) were reconciled against 5,000 master products. The pipeline loads each file into staging, profiles it, maps partner fields to one schema, converts weights to kg and prices to EUR (keeping originals), validates values, matches records to products, compares matched fields against tolerances and classifies each problem by type and severity. Because the data is synthetic, every injected problem and true product link is known, so matching and detection are measured, not assumed.

Matching uses exact EAN, then part number, then brand plus an order-insensitive name key, then fuzzy name similarity within a brand (threshold 94). Fuzzy matches and identifier matches with brand or name conflicts are labelled *suggested*. Money is counted only on *confirmed* matches. Tolerances: price 2%, weight 5%, quantity 10% and 5 units.

## 3. Findings

**Matching is reliable, with a clear review queue.** Across all methods, match precision is 99.77% and recall 99.67% at record level. Confirmed matches (109,881 records) have 100.00% precision and cover 96.2% of true matches. The 4,222 suggested records are 93.9% correct, which is why they need a person. Fuzzy matching adds 3.4 points of recall at 99.4% precision. The threshold sweep shows F1 peaking at 94: lowering it to 60 raises recall only from 99.67% to 99.79% while precision falls to 97.9%.

**Data quality is similar across partners and slowly worsening.** Average quality scores range from 95.2 to 95.9. Completeness varies most: Polska Hurt is lowest (95.7%), Voltek highest (98.5%). Every partner lost 1.6 to 1.7 points between the first and last week because price drift accumulates against a fixed master. No partner is clearly bad; the spread is small relative to the shared downward trend.

**Value mismatches dominate.** Of 75,787 discrepancies, 29,016 are value mismatches (price, weight, identifier), 20,556 missing values, 10,387 quantity mismatches, 5,633 missing records, 4,037 duplicates, 3,928 price changes, 1,961 invalid values and 269 unit or currency issues. In the matched records, 47% have at least one discrepancy and 49.8% of all records pass straight through. Missing weight (8,017 rows) and missing name (7,357) are the most frequent single data-completeness problems.

**Money at risk is concentrated in price and stock.** Confirmed price exposure in the latest week is €13.28M (price difference × quantity). Voltek Supply carries the most (€3.06M, 23%), then Iberia Electro (€2.79M), Nordic Components (€2.66M), Benelux Distri (€2.59M) and Polska Hurt (€2.18M). By product category, Fuses, Lighting and Cables for the largest suppliers lead the exposure ranking. Exposure is an estimate of price disagreement times stock, not a realised loss.

**Detection works on the clean problems and is weaker on change problems.** Missing name, price, weight, invalid price and quantity, and duplicate rows are detected with 100% precision and recall. Price mismatch recall is 98.8% and quantity mismatch 99.9%. Price change versus the previous week has the lowest recall (81.3%) because an item missing the previous week cannot be compared. Duplicate products under two ids have 93.0% precision, and missing-from-weekly-file events 90.9% precision, because a product can be absent for reasons the data cannot show.

**Resolution (simulated).** In the simulated lifecycle, partner response time is slowest for Polska Hurt (median 90 hours) and fastest for Voltek (20 hours); missing records and missing values take longest to close (median 5.8 and 6.7 days).

## 4. Likely root causes

1. **A fixed master.** Price differences grow week after week while the master stays unchanged, so a stale master, not every supplier, may be the cause (a hypothesis the data supports but cannot prove).
2. **Unit and format conventions.** Pounds, grams, USD and GBP require conversion; one partner mixes units, which creates false and genuine weight conflicts.
3. **Identifier gaps.** The partner without EAN or part number depends entirely on name matching, which is the least certain method.
4. **Optional fields left blank.** Weight and name are empty in up to 12% of some partners' rows.

## 5. Recommendations

1. Auto-accept confirmed matches and send only suggested ones and high-severity items to review. This focuses effort on about 4,000 records instead of 117,000.
2. Require EAN or part number from the partner that omits them.
3. Review master prices for the top-exposure products (`reports/exposure_top_products.csv`) before negotiating with suppliers.
4. Agree a data-quality scorecard with suppliers using the transparent score on the dashboard; set weight and name as required fields.
5. Re-tune the fuzzy threshold on a labelled sample of real data before relying on it.

## 6. Limitations

- The data is synthetic and relatively clean on identifiers; real catalogues will score lower on matching.
- Hours saved use illustrative assumptions (3 minutes per record by hand, 3 minutes to investigate a flag), not measurements.
- Exposure is not summed across weeks in headline figures because the same drift is counted weekly.
- Statuses, owners and resolution times are simulated to demonstrate tracking.
- The threshold F1 peak (94) is tuned on this data set and could overfit it.
