# Multi-Company Data Reconciliation Engine

A data analyst project: weekly product files from five suppliers (CSV, Excel, JSON, XML; different fields, units and currencies) are cleaned, matched to an internal product master, reconciled, classified and reported. An interactive dashboard shows data quality, matching accuracy, discrepancies and money at risk.

**Live dashboard:** https://data-reconciliation-engine.vercel.app

All data is synthetic and generated with a known ground truth, so matching accuracy and error detection are measured, not assumed. Workflow statuses, owners and resolution times are simulated and labelled as such.

## Results (seed 7)

| | |
|---|---|
| Records reconciled | 117,696 (5 partners, 8 weeks) against 5,000 master products |
| Discrepancies found | 75,787 in 8 categories, with severity |
| Match precision / recall | 99.77% / 99.67% (confirmed matches: 100.00% precision) |
| Clean-data problems detected | 100% precision and recall (missing, invalid, duplicate rows) |
| Price mismatch detection | 98.8% recall |
| Partner quality scores | 95.2 to 95.9, each down about 1.6 points over 8 weeks |
| Confirmed price exposure, latest week | €13.28M |

Read the findings in [docs/insight_report.md](docs/insight_report.md) and the one-page [case study](docs/case_study_summary.md).

## Pipeline

```
raw files → staging + load log → profiling → field mapping → normalization (originals kept)
          → validation → entity matching → reconciliation → classification + severity
          → KPI marts (SQL) → exports + dashboard
```

- **Matching:** exact EAN, part number, brand plus order-insensitive name, then fuzzy name similarity (rapidfuzz). Uncertain matches are *suggested*, never silently confirmed; money counts confirmed matches only.
- **Quality score:** 100 × (0.35 completeness + 0.30 validity + 0.15 uniqueness + 0.20 consistency). Weights and tolerances live in `config/rules.json`.
- **Evaluation:** precision and recall per method, a fuzzy-threshold sweep, and per-problem detection tables against the injected ground truth.

## Dashboard pages

Executive overview, Partner data quality (transparent score), Discrepancy explorer (filters, side-by-side drill-down, CSV download), Matching performance, Trends and change, Resolution tracking (simulated), Method and definitions.

## Run it

```
pip install -r requirements.txt
set PYTHONPATH=src            # PowerShell: $env:PYTHONPATH="src"
python -m dre run --regenerate    # generate data, run the pipeline, write dashboard/data.json
python -m pytest -q               # 40 tests
python -m http.server 8000 --directory dashboard
```

Options: `--seed N`, `--master-size N`. Requires Python 3.12 (SQLite window functions). Analyst SQL: `sql/analysis_queries.sql`.

## Structure

```
config/      partners, 47 field mappings, rules and tolerances
src/dre/     generate, ingest, profile, standardize, match, evaluate, reconcile, kpis, export, pipeline
sql/         KPI marts and ten documented analyst queries
dashboard/   static dashboard (index.html, app.js, style.css, data.json)
reports/     summary CSVs
docs/        data dictionary, insight report, case study
tests/       normalization, pipeline invariants, accuracy gates, severity rules
data/        generated (raw files and warehouse.db are not committed)
```

## Limits

Synthetic and fairly clean on identifiers, so real data will match less well. Hours-saved figures use illustrative assumptions. Exposure is price difference times stock, a current-week estimate, not a loss.

MIT licensed.
