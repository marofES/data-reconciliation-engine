"""Reconciliation: compare matched records field by field, find what is missing, duplicated or changed,
classify every difference, score its severity and estimate the money at risk.

Categories: missing_record, missing_value, value_mismatch, duplicate, price_change,
quantity_mismatch, invalid_value, unit_currency_issue.
Both source values are always kept; nothing is overwritten.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import List

import numpy as np
import pandas as pd

from . import db

COLS = ["partner_id", "week_date", "row_number", "clean_id", "supplier_item_id", "product_id", "match_status",
        "category", "field", "value_a", "value_b", "abs_diff", "pct_diff", "exposure_eur", "detail"]
UNIT_RATIOS = (2.2046226, 1 / 2.2046226, 1000.0, 0.001)


def _frame(df: pd.DataFrame, category: str, field: str, **kw) -> pd.DataFrame:
    out = pd.DataFrame({c: df[c] for c in ("partner_id", "week_date", "row_number", "clean_id", "supplier_item_id", "product_id", "match_status")})
    out["category"], out["field"] = category, field
    for c in ("value_a", "value_b", "abs_diff", "pct_diff", "exposure_eur", "detail"):
        out[c] = kw.get(c, np.nan if c != "detail" else "")
        if isinstance(out[c], pd.Series):
            out[c] = out[c].values
    return out[COLS]


def severity(row_cat: str, field: str, exposure, pct, cfg: dict) -> str:
    s = cfg["severity"]
    if row_cat == "quantity_mismatch":
        # inventory differences are valued at unit price but are not cash at risk, so the bar is 10x higher
        e = 0 if pd.isna(exposure) else exposure
        return "high" if e >= 10 * s["high_exposure_eur"] else ("medium" if e >= s["high_exposure_eur"] else "low")
    if row_cat in ("value_mismatch", "price_change") and field == "price":
        e = 0 if pd.isna(exposure) else exposure
        p = 0 if pd.isna(pct) else abs(pct)
        if e >= s["high_exposure_eur"] or p >= s["high_pct"]:
            return "high"
        if e >= s["medium_exposure_eur"] or p >= s["medium_pct"]:
            return "medium"
        return "low"
    if row_cat == "value_mismatch" and field == "weight":
        return "medium" if (not pd.isna(pct) and abs(pct) >= s["high_pct"]) else "low"
    return {("missing_value", "price"): "medium", ("invalid_value", "price"): "high", ("invalid_value", "quantity"): "medium",
            ("duplicate", "product"): "medium", ("missing_record", "absent_from_submission"): "medium",
            ("unit_currency_issue", "weight"): "high", ("unit_currency_issue", "price"): "high"}.get((row_cat, field), "low")


def reconcile(con, cfg: dict, run_params: dict = None) -> dict:
    tol = cfg["tolerances"]
    c = db.read(con, """
        SELECT p.clean_id, p.partner_id, p.week_date, p.row_number, p.item_id_original AS supplier_item_id, p.is_duplicate_row,
               p.name_original, p.weight_original, p.price_original, p.price_value, p.price_eur, p.currency, p.fx_per_eur, p.weight_kg, p.qty,
               e.product_id, e.match_status, e.match_type,
               m.name AS m_name, m.weight_kg AS m_weight, m.unit_price_eur AS m_price, m.stock_qty AS m_qty
        FROM product_clean p
        LEFT JOIN row_entity e ON e.clean_id = p.clean_id
        LEFT JOIN master_product m ON m.product_id = e.product_id""")
    weeks = sorted(c.week_date.unique())
    widx = {w: i for i, w in enumerate(weeks)}
    c["widx"] = c.week_date.map(widx)
    parts: List[pd.DataFrame] = []
    nd = c[c.is_duplicate_row == 0]
    matched = nd[nd.product_id.notna()].copy()

    # ---- duplicates (exact repeated rows)
    d = c[c.is_duplicate_row == 1]
    parts.append(_frame(d, "duplicate", "row", detail="identical row repeated in the same file"))

    # ---- missing values (names, prices, weights)
    for fld, col, mcol in (("name", "name_original", "m_name"), ("price", "price_original", "m_price"), ("weight", "weight_original", "m_weight")):
        miss = nd[nd[col] == ""]
        parts.append(_frame(miss, "missing_value", fld, value_a=miss[mcol].astype(object).where(miss[mcol].notna(), None), detail=f"{fld} is empty in the submission"))

    # ---- invalid values, from the validation rules
    vr = db.read(con, "SELECT partner_id, submission_id, row_number, rule_id, message FROM validation_result WHERE rule_type='validity'")
    sub = db.read(con, "SELECT submission_id, week_date FROM submission")
    vr = vr.merge(sub, on="submission_id")
    field_of = {"V03": "quantity", "V04": "price", "V05": "weight", "V06": "currency", "V07": "date", "V08": "ean", "V01": "item_id", "V02": "item_id"}
    vr = vr.merge(c[["partner_id", "week_date", "row_number", "clean_id", "supplier_item_id", "product_id", "match_status", "qty", "price_original", "is_duplicate_row"]], on=["partner_id", "week_date", "row_number"])
    vr = vr[vr.is_duplicate_row == 0]
    for rid, g in vr.groupby("rule_id"):
        parts.append(_frame(g, "invalid_value", field_of[rid], value_b=g.qty if rid == "V03" else (g.price_original if rid == "V04" else ""), detail=g.message.values))
    invalid_ids = set(vr[vr.rule_id.isin(["V03", "V04"])].clean_id)

    # ---- value mismatch / unit issues / quantity (matched rows only)
    ok_price = matched[matched.price_eur.notna() & (matched.price_value > 0)]
    rel = (ok_price.price_eur - ok_price.m_price) / ok_price.m_price
    ratio_local = ok_price.price_value / ok_price.m_price
    # a non-EUR price whose number equals the master's EUR price was probably never converted
    unit_price = (abs(rel) > tol["price_pct"]) & (ok_price.currency != "EUR") & (abs(ratio_local - 1) < 0.005)
    bad = ok_price[(abs(rel) > tol["price_pct"]) & ~unit_price]
    qty_for_exp = bad.qty.where(bad.qty >= 0, bad.m_qty).fillna(0)
    diff = bad.price_eur - bad.m_price
    parts.append(_frame(bad, "value_mismatch", "price", value_a=bad.m_price, value_b=bad.price_eur.round(2), abs_diff=diff.abs().round(2),
                        pct_diff=((diff / bad.m_price)).round(4), exposure_eur=(diff.abs() * qty_for_exp).round(2),
                        detail="unit price in EUR differs from the internal master"))
    up = ok_price[unit_price]   # price detail text below
    parts.append(_frame(up, "unit_currency_issue", "price", value_a=up.m_price, value_b=up.price_value, detail="price looks like it is in the wrong currency"))

    okw = matched[matched.weight_kg.notna() & (matched.weight_kg > 0)]
    dw = okw.weight_kg - okw.m_weight
    ratio = okw.weight_kg / okw.m_weight
    unit_w = pd.Series(False, index=okw.index)
    for r in UNIT_RATIOS:
        unit_w |= (abs(ratio / r - 1) < 0.03)
    badw = okw[(dw.abs() > tol["weight_abs_kg"]) & ((dw / okw.m_weight).abs() > tol["weight_pct"]) & ~unit_w]
    dwb = badw.weight_kg - badw.m_weight
    parts.append(_frame(badw, "value_mismatch", "weight", value_a=badw.m_weight, value_b=badw.weight_kg.round(3), abs_diff=dwb.abs().round(3),
                        pct_diff=(dwb / badw.m_weight).round(4), detail="weight in kg differs from the internal master"))
    uw = okw[unit_w & (dw.abs() > tol["weight_abs_kg"])]
    parts.append(_frame(uw, "unit_currency_issue", "weight", value_a=uw.m_weight, value_b=uw.weight_kg.round(3), detail="weight ratio looks like a unit mix-up"))

    okq = matched[matched.qty.notna() & (matched.qty >= 0)]
    dq = okq.qty - okq.m_qty
    badq = okq[dq.abs() > np.maximum(tol["qty_abs"], tol["qty_pct"] * okq.m_qty)]
    dqb = badq.qty - badq.m_qty
    parts.append(_frame(badq, "quantity_mismatch", "quantity", value_a=badq.m_qty, value_b=badq.qty, abs_diff=dqb.abs(), pct_diff=(dqb / badq.m_qty.replace(0, np.nan)).round(4),
                        exposure_eur=(dqb.abs() * badq.m_price).round(2), detail="quantity differs from the internal record"))

    # consistency counts: compared vs equal fields (price, weight, quantity)
    pe = pd.DataFrame({"partner_id": ok_price.partner_id, "week_date": ok_price.week_date, "equal": (abs(rel) <= tol["price_pct"]).astype(int)})
    we = pd.DataFrame({"partner_id": okw.partner_id, "week_date": okw.week_date, "equal": (~okw.index.isin(badw.index) & ~okw.index.isin(uw.index)).astype(int)})
    qe = pd.DataFrame({"partner_id": okq.partner_id, "week_date": okq.week_date, "equal": (~okq.index.isin(badq.index)).astype(int)})
    cons = pd.concat([pe, we, qe]).groupby(["partner_id", "week_date"]).agg(fields_compared=("equal", "size"), fields_equal=("equal", "sum")).reset_index()

    # ---- price change versus the same item's previous submission
    ph = nd[nd.price_eur.notna() & (nd.price_value > 0) & (nd.qty.fillna(0) >= 0)].sort_values(["partner_id", "supplier_item_id", "widx"]).copy()
    g = ph.groupby(["partner_id", "supplier_item_id"])
    ph["prev"] = g.price_eur.shift()
    ch = ph[ph.prev.notna() & ((ph.price_eur - ph.prev).abs() / ph.prev > tol["price_pct"])]
    dpc = ch.price_eur - ch.prev
    parts.append(_frame(ch, "price_change", "price", value_a=ch.prev.round(2), value_b=ch.price_eur.round(2), abs_diff=dpc.abs().round(2), pct_diff=(dpc / ch.prev).round(4),
                        exposure_eur=(dpc.abs() * ch.qty.fillna(0)).round(2), detail="unit price changed since the previous submission"))

    # ---- duplicate products and identifier changes
    pk = matched.groupby(["partner_id", "week_date", "product_id"]).supplier_item_id.nunique()
    multi = pk[pk > 1].reset_index()[["partner_id", "week_date", "product_id"]]
    if len(multi):
        cand = matched.merge(multi, on=["partner_id", "week_date", "product_id"])
        score = db.read(con, "SELECT partner_id, supplier_item_id, score, n_rows FROM entity_map")
        cand = cand.merge(score, on=["partner_id", "supplier_item_id"], how="left")
        cand = cand.sort_values(["partner_id", "week_date", "product_id", "score", "n_rows", "supplier_item_id"], ascending=[True, True, True, False, False, True])
        first = cand.groupby(["partner_id", "week_date", "product_id"]).supplier_item_id.transform("first")
        sec = cand[cand.supplier_item_id != first]
        parts.append(_frame(sec, "duplicate", "product", value_a=first[sec.index].values, value_b=sec.supplier_item_id, detail="same product listed under two supplier ids this week"))
    seen: dict = {}
    idc_rows = []
    for (pid, prod), grp in matched.sort_values("widx").groupby(["partner_id", "product_id"]):
        ids_by_week = grp.groupby("widx").supplier_item_id.apply(set)
        known: set = set()
        for w, ids in ids_by_week.items():
            if known:
                new, gone = ids - known, known - ids
                if new and gone:
                    for nid in new:
                        idc_rows.append((pid, weeks[w], prod, sorted(gone)[0], nid))
            known |= ids
    idc = pd.DataFrame(idc_rows, columns=["partner_id", "week_date", "product_id", "old_id", "new_id"])
    if len(idc):
        x = matched.merge(idc, left_on=["partner_id", "week_date", "product_id", "supplier_item_id"], right_on=["partner_id", "week_date", "product_id", "new_id"])
        parts.append(_frame(x, "value_mismatch", "supplier_item_id", value_a=x.old_id, value_b=x.new_id, detail="supplier changed its identifier for this product"))
    db.write_df(con, "identifier_change", idc if len(idc) else pd.DataFrame(columns=["partner_id", "week_date", "product_id", "old_id", "new_id"]))

    # ---- missing records
    nm = nd[nd.product_id.isna()]
    parts.append(_frame(nm, "missing_record", "not_in_master", detail="supplier item has no match in the internal master"))
    present = matched.groupby(["partner_id", "widx"]).product_id.apply(set)
    prods = {pm.product_id: (pm.name, pm.unit_price_eur, pm.stock_qty) for pm in db.read(con, "SELECT product_id, name, unit_price_eur, stock_qty FROM master_product").itertuples()}
    miss_rows = []
    for pid in sorted(nd.partner_id.unique()):
        ever: set = set()
        for w in range(len(weeks)):
            now_ = present.get((pid, w), set())
            if w > 0:
                for pr in sorted(ever - now_):
                    miss_rows.append((pid, weeks[w], pr))
            ever |= now_
    mr = pd.DataFrame(miss_rows, columns=["partner_id", "week_date", "product_id"])
    mr["row_number"] = 0
    mr["clean_id"] = -1
    mr["supplier_item_id"] = ""
    mr["match_status"] = None
    parts.append(_frame(mr, "missing_record", "absent_from_submission", value_a=mr.product_id.map(lambda p: prods[p][0]), detail="product was supplied earlier but is absent this week"))

    disc = pd.concat([p for p in parts if len(p)], ignore_index=True)
    disc["severity"] = [severity(a, b, e, p, cfg) for a, b, e, p in zip(disc.category, disc.field, disc.exposure_eur, disc.pct_diff)]
    disc = disc.sort_values(["week_date", "partner_id", "clean_id", "category", "field"]).reset_index(drop=True)
    disc.insert(0, "discrepancy_id", np.arange(1, len(disc) + 1))
    disc = _simulate_workflow(disc, weeks)

    now = datetime.now().isoformat(timespec="seconds")
    run = pd.DataFrame([{"run_id": 1, "run_at": now, "weeks": len(weeks), "records": len(c), "params": json.dumps(run_params or cfg), "discrepancies": len(disc)}])
    disc["run_id"] = 1
    db.write_df(con, "discrepancy", disc)
    db.write_df(con, "consistency_stat", cons)
    db.write_df(con, "reconciliation_run", run)
    con.commit()
    return {"discrepancies": len(disc), "by_category": disc.category.value_counts().to_dict(), "by_severity": disc.severity.value_counts().to_dict(),
            "exposure_eur": float(disc.exposure_eur.fillna(0).sum())}


OWNERS = {"value_mismatch": ["Procurement", "Finance"], "price_change": ["Procurement", "Finance"], "quantity_mismatch": ["Supply Chain", "Procurement"],
          "missing_value": ["Data Operations"], "invalid_value": ["Data Operations"], "duplicate": ["Data Operations", "Quality"],
          "missing_record": ["Supply Chain", "Data Operations"], "unit_currency_issue": ["Finance", "Quality"]}
PARTNER_RESPONSE_H = {"S1": 20, "S2": 30, "S3": 52, "S4": 90, "S5": 40}


def _simulate_workflow(disc: pd.DataFrame, weeks: List[str]) -> pd.DataFrame:
    """Synthetic lifecycle so the tracking pages have something to show. Clearly labelled as simulated."""
    rng = np.random.default_rng(2025)
    n = len(disc)
    age = disc.week_date.map({w: len(weeks) - 1 - i for i, w in enumerate(weeks)}).values
    sev_speed = disc.severity.map({"high": 0.55, "medium": 0.35, "low": 0.2}).values
    p_term = np.clip(0.10 + age * sev_speed * 0.28, 0, 0.93)
    terminal = rng.random(n) < p_term
    u = rng.random(n)
    term_status = np.where(u < 0.72, "Resolved", np.where(u < 0.92, "Closed", "Rejected"))
    open_choices = np.array(["New", "Under Review", "Assigned", "Waiting for Partner", "Resolution Proposed", "Reopened"])
    open_p = np.array([[.52, .18, .15, .08, .05, .02]] * 1)[0]
    open_status = open_choices[rng.choice(6, size=n, p=open_p)]
    old_open = age >= 3
    open_status = np.where(old_open & (rng.random(n) < 0.5), np.where(rng.random(n) < 0.5, "Waiting for Partner", "Under Review"), open_status)
    status = np.where(terminal, term_status, open_status)
    owners = np.array([rng.choice(OWNERS[c]) for c in disc.category])
    base = disc.severity.map({"high": 2.0, "medium": 4.0, "low": 8.0}).values
    pf = disc.partner_id.map(lambda p: PARTNER_RESPONSE_H[p] / 40).values
    days = np.round(np.minimum(rng.lognormal(np.log(base * pf), 0.5), np.maximum(age * 7, 1)), 1)
    is_term = np.isin(status, ["Resolved", "Closed", "Rejected"])
    disc["owner"] = owners
    disc["status"] = status
    disc["resolution_days"] = np.where(is_term, days, np.nan)
    asked = rng.random(n) < 0.45
    disc["partner_response_hours"] = np.where(asked, np.round(rng.lognormal(np.log(disc.partner_id.map(PARTNER_RESPONSE_H).values), 0.45), 1), np.nan)
    disc["workflow_simulated"] = 1
    return disc
