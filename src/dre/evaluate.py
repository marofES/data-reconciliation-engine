"""Honest accuracy measurement against the generator's ground truth.

Matching is scored per record (every submitted row): precision = correct matches / matches made,
recall = correct matches / records that truly belong to a master product.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import db


def _truth_rows(con, raw_dir: Path) -> pd.DataFrame:
    t = pd.read_csv(Path(raw_dir) / "truth" / "row_truth.csv", dtype={"true_product_id": str}).fillna({"true_product_id": ""})
    c = db.read(con, "SELECT clean_id, partner_id, week_date, row_number, item_id_original AS supplier_item_id FROM product_clean")
    out = c.merge(t[["partner", "week", "row_number", "true_product_id"]], left_on=["partner_id", "week_date", "row_number"], right_on=["partner", "week", "row_number"], how="left")
    return out[["clean_id", "partner_id", "supplier_item_id", "true_product_id"]]


def evaluate_matching(con, raw_dir: Path, cfg: dict) -> dict:
    truth = _truth_rows(con, raw_dir)
    re_ = db.read(con, "SELECT clean_id, product_id, match_type, match_status FROM row_entity")
    d = truth.merge(re_, on="clean_id", how="left")
    d["truth_has"] = d.true_product_id != ""
    d["pred_has"] = d.product_id.notna()
    d["correct"] = d.pred_has & d.truth_has & (d.product_id == d.true_product_id)
    n_true = int(d.truth_has.sum())

    def row(label, mask):
        pred = int((d.pred_has & mask).sum())
        ok = int((d.correct & mask).sum())
        return {"method": label, "matched": pred, "correct": ok, "precision": round(ok / pred, 4) if pred else None, "recall": round(ok / n_true, 4), "share_of_true_matches": round(ok / n_true, 4)}

    rows = []
    for mt in ["exact_ean", "exact_mpn", "exact_identifier", "rule_brand_name", "fuzzy_name_brand"]:
        rows.append(row(mt, d.match_type == mt))
    rows.append(row("all confirmed", d.match_status == "confirmed"))
    rows.append(row("all suggested", d.match_status == "suggested"))
    rows.append(row("all methods", pd.Series(True, index=d.index)))
    ev = pd.DataFrame(rows)
    db.write_df(con, "eval_matching", ev)

    # threshold analysis for the fuzzy stage, end to end
    cand = db.read(con, "SELECT partner_id, supplier_item_id, best_product_id, best_score, second_score FROM fuzzy_candidate")
    rows_by_item = d.groupby(["partner_id", "supplier_item_id"]).agg(n=("clean_id", "size"), truth=("true_product_id", lambda s: s.mode().iloc[0] if len(s) else "")).reset_index()
    cand = cand.merge(rows_by_item, on=["partner_id", "supplier_item_id"], how="left")
    non_fuzzy_ok = int(d.correct[d.match_type != "fuzzy_name_brand"].sum())
    non_fuzzy_pred = int(d.pred_has[d.match_type != "fuzzy_name_brand"].sum())
    margin = cfg["matching"]["fuzzy_margin"]
    sweep = []
    for thr in range(60, 101, 2):
        sel = cand[(cand.best_score >= thr) & (cand.best_score - cand.second_score >= margin)]
        ok = int(sel.loc[sel.best_product_id == sel.truth, "n"].sum())
        pred = int(sel.n.sum())
        tot_pred, tot_ok = non_fuzzy_pred + pred, non_fuzzy_ok + ok
        sweep.append({"threshold": thr, "fuzzy_matched": pred, "fuzzy_correct": ok,
                      "fuzzy_precision": round(ok / pred, 4) if pred else None,
                      "overall_precision": round(tot_ok / tot_pred, 4), "overall_recall": round(tot_ok / n_true, 4),
                      "f1": round(2 * (tot_ok / tot_pred) * (tot_ok / n_true) / ((tot_ok / tot_pred) + (tot_ok / n_true)), 4)})
    th = pd.DataFrame(sweep)
    db.write_df(con, "eval_threshold", th)
    best = th.loc[th.f1.idxmax()]
    return {"records": len(d), "true_matches": n_true, "overall": ev.iloc[-1].to_dict(), "best_threshold": int(best.threshold), "best_f1": float(best.f1), "configured_threshold": cfg["matching"]["fuzzy_threshold"]}
