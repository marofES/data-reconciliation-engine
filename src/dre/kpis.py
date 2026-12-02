"""KPI marts: SQL does the aggregation, Python adds the statistics SQL is awkward at (medians)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import db


def build_kpis(con, cfg: dict, sql_dir: Path) -> dict:
    w = cfg["quality_score_weights"]
    assert abs(sum(w.values()) - 1) < 1e-9, "quality score weights must sum to 1"
    db.write_df(con, "kpi_weights", pd.DataFrame({"component": list(w), "weight": list(w.values())}))
    a = cfg["assumptions"]
    db.write_df(con, "assumptions", pd.DataFrame([{"key": k, "value": v} for k, v in a.items() if isinstance(v, (int, float))]))
    for f in sorted(Path(sql_dir).glob("[0-9]*.sql")):
        db.run_sql_file(con, f)

    d = db.read(con, "SELECT partner_id, week_date, category, field, pct_diff, abs_diff, match_status, status, severity, resolution_days, partner_response_hours, age_weeks "
                     "FROM (SELECT d.*, CAST((julianday((SELECT MAX(week_date) FROM discrepancy)) - julianday(d.week_date)) / 7 AS INTEGER) AS age_weeks FROM discrepancy d)")
    pv = d[(d.category == "value_mismatch") & (d.field == "price") & (d.match_status == "confirmed")].assign(abs_pct=lambda x: x.pct_diff.abs())
    price_var = pv.groupby("partner_id").abs_pct.agg(avg="mean", median="median", p90=lambda s: s.quantile(.9), max="max", n="size").round(4).reset_index()
    db.write_df(con, "kpi_price_variance", price_var)

    done = d[d.status.isin(["Resolved", "Closed", "Rejected"])]
    res_cat = done.groupby("category").resolution_days.agg(median="median", mean="mean", n="size").round(1).reset_index()
    res_partner = done.groupby("partner_id").resolution_days.agg(median="median", mean="mean", n="size").round(1).reset_index()
    resp = d.dropna(subset=["partner_response_hours"]).groupby("partner_id").partner_response_hours.agg(median="median", mean="mean", n="size").round(1).reset_index()
    open_ = d[~d.status.isin(["Resolved", "Closed", "Rejected"])].copy()
    open_["ageing"] = pd.cut(open_.age_weeks, [-1, 0, 2, 4, 99], labels=["this week", "1-2 weeks", "3-4 weeks", "5+ weeks"]).astype(str)
    ageing = open_.groupby(["ageing", "severity"]).size().rename("open_items").reset_index()
    db.write_df(con, "kpi_resolution_category", res_cat)
    db.write_df(con, "kpi_resolution_partner", res_partner)
    db.write_df(con, "kpi_partner_response", resp)
    db.write_df(con, "kpi_open_ageing", ageing)
    con.commit()
    return {"partner_weeks": int(db.read(con, "SELECT COUNT(*) n FROM mart_partner_week").n[0])}
