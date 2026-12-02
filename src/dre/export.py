"""Reporting outputs: CSV tables, an Excel workbook, and the compact JSON the dashboard reads."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from . import db

EXPLORER_PER_CATEGORY = 1500
SEV_RANK = {"high": 0, "medium": 1, "low": 2}

FORMULAS = {
    "completeness_rate": "non-empty required fields / total required fields (item id, name, brand, price, weight, quantity)",
    "validity_rate": "records passing every value-validity rule / total records (rules V01-V08)",
    "duplicate_rate": "(repeated rows + second ids for an already listed product) / total records",
    "consistency_rate": "matched price, weight and quantity fields within tolerance / matched fields compared",
    "quality_score": "100 x (0.35 x completeness + 0.30 x validity + 0.15 x (1 - duplicate rate) + 0.20 x consistency)",
    "match_rate": "records matched to a master product / total records",
    "match_precision": "correct matches / matches made (measured against the known ground truth)",
    "match_recall": "correct matches / records that truly belong to a master product",
    "discrepancy_rate": "matched records with at least one discrepancy / matched records",
    "missing_record_rate": "records with no master match / total records",
    "straight_through_rate": "confirmed matches with no discrepancy and no duplicate / total records. Read together with precision.",
    "price_exposure": "sum over confirmed matches of |supplier price in EUR - master price| x quantity, latest week only",
}


def _clean(df: pd.DataFrame):
    df = df.replace({np.nan: None})
    return json.loads(df.to_json(orient="records"))


def export_all(con, cfg: dict, raw_dir: Path, out_dir: Path, dashboard_dir: Path, reports_dir: Path) -> dict:
    out_dir, dashboard_dir, reports_dir = Path(out_dir), Path(dashboard_dir), Path(reports_dir)
    for d in (out_dir, dashboard_dir, reports_dir):
        d.mkdir(parents=True, exist_ok=True)
    R = lambda sql: db.read(con, sql)

    pw = R("SELECT * FROM mart_partner_week")
    rank = R("SELECT * FROM mart_partner_rank")
    wow = R("SELECT * FROM mart_wow")
    ev_m, ev_t, ev_d = R("SELECT * FROM eval_matching"), R("SELECT * FROM eval_threshold"), R("SELECT * FROM eval_detection")
    pareto, expcat = R("SELECT * FROM mart_exposure_pareto"), R("SELECT * FROM mart_exposure_category")
    pvar = R("SELECT * FROM kpi_price_variance")
    partners = R("SELECT partner_id AS id, name, country, format FROM partner")
    weeks = sorted(pw.week_date.unique())

    # ---- full tables for people who want the detail
    disc = R("SELECT * FROM discrepancy")
    disc.to_csv(out_dir / "discrepancy.csv", index=False)
    R("SELECT * FROM entity_map").to_csv(out_dir / "entity_map.csv", index=False)
    for name, df in {"kpi_partner_week": pw, "partner_ranking": rank, "week_over_week": wow, "eval_matching": ev_m, "eval_threshold": ev_t, "eval_detection": ev_d,
                     "exposure_top_products": pareto.head(100), "exposure_by_category": expcat, "price_variance_by_partner": pvar}.items():
        df.to_csv(reports_dir / f"{name}.csv", index=False)
    latest = weeks[-1]
    with pd.ExcelWriter(out_dir / "reconciliation_results.xlsx", engine="openpyxl") as xw:
        pw.to_excel(xw, sheet_name="KPIs by partner and week", index=False)
        rank.to_excel(xw, sheet_name="Partner ranking", index=False)
        ev_m.to_excel(xw, sheet_name="Matching accuracy", index=False)
        ev_t.to_excel(xw, sheet_name="Threshold analysis", index=False)
        ev_d.to_excel(xw, sheet_name="Error detection", index=False)
        pareto.head(200).to_excel(xw, sheet_name="Top exposure products", index=False)
        disc[(disc.week_date == latest) & (disc.severity == "high")].head(50000).to_excel(xw, sheet_name="High severity latest week", index=False)

    # ---- dashboard JSON
    cube = R("SELECT partner_id AS partner, week_date AS week, category, severity, status, COUNT(*) AS n, "
             "ROUND(SUM(CASE WHEN match_status='confirmed' THEN exposure_eur END), 0) AS exposure FROM discrepancy GROUP BY 1,2,3,4,5")
    workload = R("SELECT owner, severity, SUM(status NOT IN ('Resolved','Closed','Rejected')) AS open_items, COUNT(*) AS total FROM discrepancy GROUP BY 1,2")
    em = R("SELECT partner_id, match_type, status, COUNT(*) AS items, SUM(n_rows) AS records FROM entity_map GROUP BY 1,2,3")
    um = R("SELECT partner_id, COUNT(*) AS items, SUM(n_rows) AS records FROM unmatched_item GROUP BY 1")
    val = R("SELECT partner_id, rule_id, rule_type, SUM(checked) AS checked, SUM(failed) AS failed FROM validation_summary GROUP BY 1,2,3")
    prof = R("SELECT * FROM profile_column")
    tl = R("SELECT partner_id, rule_id, rows_affected, rows_total FROM transformation_log")
    fm = R("SELECT partner_id, standard_field, source_field, version, status FROM field_mapping")
    sub = R("SELECT partner_id, week_date, rows_loaded, rows_rejected, status, format FROM submission")

    # explorer: top rows per category by severity then exposure (full table is in discrepancy.csv)
    disc["_sev"] = disc.severity.map(SEV_RANK)
    disc["_exp"] = disc.exposure_eur.fillna(0)
    pick = disc.sort_values(["category", "_sev", "_exp", "week_date"], ascending=[True, True, False, False]).groupby("category").head(EXPLORER_PER_CATEGORY)
    prod = R("SELECT product_id, name, category, brand FROM master_product")
    prod = prod[prod.product_id.isin(pick.product_id.dropna().unique())]
    lk = {k: sorted(pick[k].dropna().unique().tolist()) for k in ("partner_id", "week_date", "category", "field", "severity", "status", "owner", "match_status")}
    cats = sorted(prod.category.unique().tolist())
    idx = lambda col, key: pick[col].map({v: i for i, v in enumerate(lk[key])}).fillna(-1).astype(int)
    prodcat = pick.product_id.map(dict(zip(prod.product_id, prod.category.map({c: i for i, c in enumerate(cats)})))).fillna(-1).astype(int)
    num = lambda s, nd: [None if pd.isna(v) else round(float(v), nd) for v in s]
    rows = list(zip(pick.discrepancy_id.tolist(), idx("partner_id", "partner_id").tolist(), idx("week_date", "week_date").tolist(), idx("category", "category").tolist(),
                    idx("field", "field").tolist(), idx("severity", "severity").tolist(), idx("status", "status").tolist(), idx("owner", "owner").tolist(),
                    idx("match_status", "match_status").tolist(), pick.product_id.fillna("").tolist(), prodcat.tolist(), pick.supplier_item_id.fillna("").tolist(),
                    pick.value_a.astype(object).where(pick.value_a.notna(), None).tolist(), pick.value_b.astype(object).where(pick.value_b.notna(), None).tolist(),
                    num(pick.pct_diff, 4), num(pick.exposure_eur, 0), num(pick.resolution_days, 1)))
    explorer = {"cols": ["id", "partner", "week", "category", "field", "severity", "status", "owner", "match", "product", "pcat", "item", "a", "b", "pct", "exposure", "days"],
                "lookups": {**{k: v for k, v in lk.items()}, "product_category": cats}, "rows": rows, "total_rows_in_data": int(len(disc)),
                "per_category_cap": EXPLORER_PER_CATEGORY, "products": {r.product_id: [r.name, r.brand] for r in prod.itertuples()}}

    n_threshold = ev_t.loc[ev_t.f1.idxmax()]
    data = {
        "meta": {"generated_at": datetime.now().isoformat(timespec="seconds"), "weeks": weeks, "latest_week": latest, "partners": _clean(partners), "currency": "EUR",
                 "records": int(pw.records.sum()), "master_products": int(R("SELECT COUNT(*) n FROM master_product").n[0]),
                 "discrepancies": int(len(disc)), "synthetic_note": "All data is synthetic with a known ground truth. Workflow statuses, owners and resolution times are simulated.",
                 "tolerances": cfg["tolerances"], "matching": cfg["matching"], "quality_weights": cfg["quality_score_weights"], "assumptions": cfg["assumptions"]},
        "formulas": FORMULAS,
        "kpi": _clean(pw), "rank": _clean(rank), "wow": _clean(wow), "cube": _clean(cube), "workload": _clean(workload),
        "matching": {"methods": _clean(ev_m), "thresholds": _clean(ev_t), "entity_counts": _clean(em), "unmatched": _clean(um),
                     "best_threshold": int(n_threshold.threshold), "best_f1": float(n_threshold.f1)},
        "detection": _clean(ev_d),
        "exposure": {"pareto": _clean(pareto.head(25)), "category": _clean(expcat), "price_variance": _clean(pvar),
                     "pareto_total_products": int(len(pareto))},
        "resolution": {"category": _clean(R("SELECT * FROM kpi_resolution_category")), "partner": _clean(R("SELECT * FROM kpi_resolution_partner")),
                       "response": _clean(R("SELECT * FROM kpi_partner_response")), "ageing": _clean(R("SELECT * FROM kpi_open_ageing"))},
        "quality": {"validation": _clean(val), "profile": _clean(prof), "transformations": _clean(tl), "mapping": _clean(fm), "submissions": _clean(sub)},
        "explorer": explorer,
    }
    (dashboard_dir / "data.json").write_text(json.dumps(data, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
    return {"data_json_mb": round((dashboard_dir / "data.json").stat().st_size / 1e6, 2), "explorer_rows": len(rows)}
