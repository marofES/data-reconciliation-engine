# Case study: Multi-Company Data Reconciliation Engine

**Problem.** Five suppliers send weekly product files in CSV, Excel, JSON and XML, with different field names, units and currencies. Comparing them with the internal product master by hand is slow and error-prone.

**What I built.** A rerunnable Python and SQL pipeline (staging, standardization, matching, reconciliation, KPI marts) with an interactive dashboard. 117,696 records from five partners over eight weeks were reconciled against 5,000 master products, producing 75,787 classified discrepancies.

**Key design choices.**
- Originals are kept next to normalized values; nothing is overwritten.
- Uncertain matches are *suggested*, never silently confirmed. Money is counted on confirmed matches only.
- Synthetic data with a known ground truth, so accuracy is measured, not claimed.
- Quality score is transparent: 100 × (0.35 completeness + 0.30 validity + 0.15 uniqueness + 0.20 consistency).

**Results.**
- Match precision 99.77%, recall 99.67%; confirmed matches 100.00% precision.
- All clean data problems (missing, invalid, duplicate rows) detected at 100% precision and recall; price mismatches at 98.8% recall.
- Partner quality scores 95.2 to 95.9, each falling about 1.6 points over eight weeks as prices drift from the master.
- €13.28M confirmed price exposure in the latest week, 23% of it from one supplier.

**Skills shown.** Data profiling and cleaning, entity resolution, SQL (window functions, ranking, Pareto), KPI design, evaluation against ground truth, dashboard design, and honest limits.

**Limits.** Synthetic data, illustrative hours-saved assumptions, simulated resolution workflow.
