"""Entity matching: supplier items -> internal master products.

Three methods, strongest evidence first. Every match stores its type, score and the reason.
  exact   a known identifier (EAN, then manufacturer part number) points at one master product
  rule    normalized brand + normalized name (order-insensitive) identify exactly one product
  fuzzy   token-based name similarity inside the same brand, above a threshold with a clear margin

Exact and rule matches are 'confirmed'. Fuzzy matches are always 'suggested', never silently
confirmed, and so is any exact match where brand or name disagrees with the identifier.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from rapidfuzz import fuzz, process

from . import db


def _mode(s: pd.Series):
    s = s.dropna()
    s = s[s != ""]
    return s.mode().iloc[0] if len(s) else None


def build_items(con) -> pd.DataFrame:
    """One row per supplier item with its most common descriptors across all weeks."""
    c = db.read(con, "SELECT partner_id, item_id_original AS item_id, week_date, brand_norm, name_norm, ean_norm, ean_valid, mpn_norm, weight_kg "
                     "FROM product_clean WHERE is_duplicate_row = 0 AND item_id_original <> ''")
    c["ean_ok"] = c["ean_norm"].where(c["ean_valid"] == 1)
    g = c.groupby(["partner_id", "item_id"])
    items = g.agg(n_rows=("week_date", "size"), first_week=("week_date", "min"), last_week=("week_date", "max"), weight_kg=("weight_kg", "median")).reset_index()
    for col in ("brand_norm", "name_norm", "ean_ok", "mpn_norm"):
        items[col] = g[col].agg(_mode).values
    return items


def match_items(con, cfg: dict) -> dict:
    m = cfg["matching"]
    master = db.read(con, "SELECT product_id, brand_norm, name_norm, name_key, ean, mpn_norm, weight_kg FROM master_product")
    by_ean = dict(zip(master.ean, master.product_id))
    mp = master.dropna(subset=["mpn_norm"]).drop_duplicates("mpn_norm", keep=False)
    by_mpn = dict(zip(mp.mpn_norm, mp.product_id))
    mrec = master.set_index("product_id")
    by_key: Dict[tuple, List[str]] = defaultdict(list)
    by_brand: Dict[str, List[str]] = defaultdict(list)
    for r in master.itertuples():
        by_key[(r.brand_norm, r.name_key)].append(r.product_id)
        by_brand[r.brand_norm].append(r.product_id)
    brand_names = {b: [mrec.at[p, "name_norm"] for p in ids] for b, ids in by_brand.items()}

    items = build_items(con)
    items["name_key"] = items["name_norm"].map(lambda s: " ".join(sorted(s.split())) if isinstance(s, str) else None)
    results, cands, unmatched = [], [], []

    def sim(a: Optional[str], pid: str) -> float:
        return fuzz.token_sort_ratio(a, mrec.at[pid, "name_norm"]) if isinstance(a, str) and a else 0.0

    def wscore(w, pid) -> Optional[bool]:
        mw = mrec.at[pid, "weight_kg"]
        if w is None or pd.isna(w) or pd.isna(mw):
            return None
        return abs(w - mw) <= max(0.05, m["weight_match_pct"] * mw)

    for it in items.itertuples():
        base = {"partner_id": it.partner_id, "supplier_item_id": it.item_id, "n_rows": it.n_rows, "first_week": it.first_week, "last_week": it.last_week}
        pe = by_ean.get(it.ean_ok) if it.ean_ok else None
        pm = by_mpn.get(it.mpn_norm) if it.mpn_norm else None
        done = False
        if pe or pm:
            if pe and pm and pe != pm:      # identifiers disagree: pick the better name fit, never confirm
                pid = pe if sim(it.name_norm, pe) >= sim(it.name_norm, pm) else pm
                results.append({**base, "product_id": pid, "match_type": "exact_identifier", "score": 0.5, "status": "suggested", "reason": "EAN and part number point to different products"})
                done = True
            else:
                pid, kind = (pe, "exact_ean") if pe else (pm, "exact_mpn")
                bad_brand = isinstance(it.brand_norm, str) and it.brand_norm != mrec.at[pid, "brand_norm"]
                bad_name = isinstance(it.name_norm, str) and it.name_norm != "" and sim(it.name_norm, pid) < 60
                if bad_brand or bad_name:
                    results.append({**base, "product_id": pid, "match_type": kind, "score": 0.6, "status": "suggested",
                                    "reason": "identifier matched but " + ("brand" if bad_brand else "name") + " disagrees with the master"})
                else:
                    results.append({**base, "product_id": pid, "match_type": kind, "score": 1.0, "status": "confirmed", "reason": "identifier matches one master product"})
                done = True
        if not done and isinstance(it.brand_norm, str) and isinstance(it.name_key, str) and it.name_key:
            ids = by_key.get((it.brand_norm, it.name_key), [])
            if len(ids) > 1:
                ok = [p for p in ids if wscore(it.weight_kg, p)]
                ids = ok if len(ok) == 1 else []
            if len(ids) == 1:
                w = wscore(it.weight_kg, ids[0])
                results.append({**base, "product_id": ids[0], "match_type": "rule_brand_name", "score": 0.98 if w else (0.92 if w is None else 0.90),
                                "status": "confirmed", "reason": "same brand and name words" + (", weight agrees" if w else ", weight missing" if w is None else ", weight differs")})
                done = True
        if done:
            continue
        if isinstance(it.name_norm, str) and it.name_norm and isinstance(it.brand_norm, str) and it.brand_norm in brand_names:
            top = process.extract(it.name_norm, brand_names[it.brand_norm], scorer=fuzz.token_sort_ratio, limit=2)
            s1, s2 = top[0][1], (top[1][1] if len(top) > 1 else 0.0)
            pid = by_brand[it.brand_norm][top[0][2]]
            if s1 >= m["fuzzy_floor"]:
                cands.append({**base, "best_product_id": pid, "best_score": float(s1), "second_score": float(s2)})
            if s1 >= m["fuzzy_threshold"] and s1 - s2 >= m["fuzzy_margin"]:
                results.append({**base, "product_id": pid, "match_type": "fuzzy_name_brand", "score": round(s1 / 100, 3), "status": "suggested",
                                "reason": f"name similarity {s1:.0f}/100 within the same brand, next best {s2:.0f}"})
                continue
            unmatched.append({**base, "reason": f"best name similarity {s1:.0f}/100 is below the threshold or ambiguous"})
        else:
            unmatched.append({**base, "reason": "no usable identifier, name or brand"})

    em = pd.DataFrame(results)
    um = pd.DataFrame(unmatched)
    fc = pd.DataFrame(cands)
    db.write_df(con, "entity_map", em)
    db.write_df(con, "unmatched_item", um)
    db.write_df(con, "fuzzy_candidate", fc)
    # push item-level decisions down to every record
    rows = db.read(con, "SELECT clean_id, partner_id, item_id_original AS supplier_item_id FROM product_clean")
    row_entity = rows.merge(em[["partner_id", "supplier_item_id", "product_id", "match_type", "score", "status"]], on=["partner_id", "supplier_item_id"], how="left")
    row_entity = row_entity.rename(columns={"status": "match_status"})[["clean_id", "product_id", "match_type", "score", "match_status"]]
    db.write_df(con, "row_entity", row_entity)
    con.commit()
    return {"items": len(items), "matched": len(em), "unmatched": len(um), "by_type": em.match_type.value_counts().to_dict(), "by_status": em.status.value_counts().to_dict()}
