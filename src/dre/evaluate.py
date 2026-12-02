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


def evaluate_detection(con, raw_dir: Path) -> pd.DataFrame:
    """Compare what the pipeline flagged with every problem the generator injected."""
    raw_dir = Path(raw_dir)
    inj = pd.read_csv(raw_dir / "truth" / "injected_errors.csv", dtype={"true_product_id": str}).fillna("")
    miss = pd.read_csv(raw_dir / "truth" / "expected_missing.csv")
    d = db.read(con, "SELECT partner_id, week_date, row_number, supplier_item_id, product_id, category, field FROM discrepancy")
    weeks = sorted(d.week_date.unique())
    inj = inj.rename(columns={"partner": "partner_id", "week": "week_date"})
    miss = miss.rename(columns={"partner": "partner_id", "week": "week_date"})
    inj["field"] = inj.field.replace({"qty": "quantity"})

    # rows inside a duplicated (partner, week, item) group are ambiguous at row level: judge duplicates per group
    dup_truth = inj[inj.error_type == "duplicate_row"][["partner_id", "week_date", "supplier_item_id"]].drop_duplicates()
    dup_det = d[(d.category == "duplicate") & (d.field == "row")][["partner_id", "week_date", "supplier_item_id"]].drop_duplicates()
    grp = pd.concat([dup_truth, dup_det]).drop_duplicates()
    grp["_g"] = 1

    def exclude_groups(df):
        m = df.merge(grp, on=["partner_id", "week_date", "supplier_item_id"], how="left")
        return m[m._g.isna()].drop(columns="_g")

    rows = []

    def score(name, truth: set, det: set, note=""):
        tp = len(truth & det)
        rows.append({"problem_type": name, "injected": len(truth), "flagged": len(det), "true_positives": tp,
                     "precision": round(tp / len(det), 4) if det else None, "recall": round(tp / len(truth), 4) if truth else None, "note": note})

    key = lambda df, cols: set(map(tuple, df[cols].astype(str).values))
    rc = ["partner_id", "week_date", "row_number"]
    score("duplicate rows", key(dup_truth, ["partner_id", "week_date", "supplier_item_id"]), key(dup_det, ["partner_id", "week_date", "supplier_item_id"]), "judged per partner/week/item group")
    for fld in ("name", "price", "weight"):
        t = exclude_groups(inj[(inj.error_type == "missing_value") & (inj.field == fld)])
        dd = exclude_groups(d[(d.category == "missing_value") & (d.field == fld) & (d.row_number > 0)])
        score(f"missing {fld}", key(t, rc), key(dd, rc))
    for fld in ("price", "quantity"):
        t = exclude_groups(inj[(inj.error_type == "invalid_value") & (inj.field == fld)])
        dd = exclude_groups(d[(d.category == "invalid_value") & (d.field == fld)])
        score(f"invalid {fld}", key(t, rc), key(dd, rc))
    for fld, cat in (("price", "value_mismatch"), ("weight", "value_mismatch"), ("quantity", "quantity_mismatch")):
        t = exclude_groups(inj[(inj.error_type == "value_mismatch") & (inj.field == fld)])
        dd = exclude_groups(d[(d.category == cat) & (d.field == fld)])
        score(f"{fld} mismatch vs master", key(t, rc), key(dd, rc))
    t = exclude_groups(inj[inj.error_type == "price_change"])
    dd = exclude_groups(d[d.category == "price_change"])
    score("price change vs previous week", key(t, rc), key(dd, rc))
    t = exclude_groups(inj[inj.error_type == "identifier_change"])
    dd = exclude_groups(d[(d.category == "value_mismatch") & (d.field == "supplier_item_id")])
    score("identifier change", key(t, rc), key(dd, rc))
    t = inj[inj.error_type == "duplicate_product"][["partner_id", "week_date", "true_product_id"]].drop_duplicates()
    dd = d[(d.category == "duplicate") & (d.field == "product")][["partner_id", "week_date", "product_id"]].drop_duplicates()
    score("duplicate product (two ids)", key(t, ["partner_id", "week_date", "true_product_id"]), key(dd, ["partner_id", "week_date", "product_id"]), "judged per partner/week/product group")
    t = exclude_groups(inj[inj.error_type == "supplier_only"])
    dd = exclude_groups(d[(d.category == "missing_record") & (d.field == "not_in_master")])
    score("supplier item not in master", key(t, rc), key(dd, rc))
    t = miss[miss.week_date != weeks[0]]
    dd = d[(d.category == "missing_record") & (d.field == "absent_from_submission")]
    score("product missing from weekly file", key(t, ["partner_id", "week_date", "true_product_id"]), key(dd, ["partner_id", "week_date", "product_id"]), "first week excluded: there is no earlier submission to compare with")
    out = pd.DataFrame(rows)
    db.write_df(con, "eval_detection", out)
    return out
