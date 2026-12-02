"""Mapping, normalization and validation: raw staging -> standardized layer.

Every original value is kept in an *_original column next to its normalized value, and every rule
that changed data is counted in transformation_log.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import pandas as pd

from . import db
from .normalize import (norm_brand, norm_ean, norm_mpn, norm_name, name_key, parse_date, parse_number, parse_weight, to_kg)

STD_FIELDS = ["item_id", "name", "brand", "ean", "mpn", "weight", "price", "currency", "qty", "date"]
RULE_VERSION = 1


def load_reference(con, config_dir: Path, raw_dir: Path) -> None:
    db.write_df(con, "partner", pd.read_csv(config_dir / "partners.csv", dtype=str, keep_default_na=False))
    db.write_df(con, "field_mapping", pd.read_csv(config_dir / "field_mapping.csv"))
    db.write_df(con, "fx_rate", pd.read_csv(raw_dir / "fx_rates.csv"))
    db.write_df(con, "unit_conversion", pd.read_csv(raw_dir / "unit_conversion.csv"))
    m = pd.read_csv(raw_dir / "master.csv", dtype={"ean": str})
    m["brand_norm"] = m["brand"].map(norm_brand)
    m["name_norm"] = [norm_name(n, b) for n, b in zip(m["name"], m["brand_norm"])]
    m["name_key"] = m["name_norm"].map(name_key)
    m["mpn_norm"] = m["mpn"].map(norm_mpn)
    db.write_df(con, "master_product", m)


def _standardize_partner(con, pid: str, partners: pd.DataFrame, fx: Dict, factors: Dict[str, float], sub: pd.DataFrame, log: List[dict]) -> pd.DataFrame:
    p = partners[partners.partner_id == pid].iloc[0]
    dec, wunit = p["decimal"], p["weight_unit"]
    mp = db.read(con, "SELECT standard_field, source_field FROM field_mapping WHERE partner_id=? AND status='approved'", (pid,))
    raw = db.read(con, f"SELECT * FROM stg_{pid.lower()}_raw")
    out = raw[["submission_id", "row_number"]].copy()
    out["partner_id"] = pid
    out["week_date"] = out["submission_id"].map(sub.set_index("submission_id")["week_date"])
    src = dict(zip(mp.standard_field, mp.source_field))
    for f in STD_FIELDS:
        out[f + "_original"] = raw[src[f]].astype(str).str.strip() if f in src and src[f] in raw.columns else ""
    o = out

    o["brand_norm"] = o["brand_original"].map(norm_brand)
    o["name_norm"] = [norm_name(n, b) for n, b in zip(o["name_original"], o["brand_norm"])]
    o["name_key"] = o["name_norm"].map(name_key)
    e = o["ean_original"].map(norm_ean)
    o["ean_norm"] = e.map(lambda t: t[0])
    o["ean_valid"] = e.map(lambda t: int(t[1]))
    o["mpn_norm"] = o["mpn_original"].map(norm_mpn)

    w = [parse_weight(t, wunit, dec) for t in o["weight_original"]]
    o["weight_value"] = [a for a, _ in w]
    o["weight_unit"] = [b for _, b in w]
    o["weight_kg"] = [to_kg(a, b, factors) for a, b in w]

    o["price_value"] = [parse_number(t, dec) for t in o["price_original"]]
    o["currency"] = o["currency_original"].str.upper()
    o["fx_per_eur"] = [fx.get((d, c)) for d, c in zip(o["week_date"], o["currency"])]
    o["price_eur"] = [(v / r if (v is not None and r) else None) for v, r in zip(o["price_value"], o["fx_per_eur"])]
    o["qty"] = [parse_number(t, ".") for t in o["qty_original"]]
    o["date_norm"] = [(lambda d: d.isoformat() if d else None)(parse_date(t, p["date_format"])) for t in o["date_original"]]

    hash_cols = [c for c in o.columns if c.endswith("_original")]
    h = o[hash_cols].astype(str).agg("|".join, axis=1).map(lambda s: hashlib.md5(s.encode()).hexdigest()[:12])
    o["row_hash"] = h
    o["is_duplicate_row"] = o.duplicated(subset=["submission_id", "row_hash"], keep="first").astype(int)

    def count(rule, mask):
        log.append({"partner_id": pid, "rule_id": rule, "rule_version": RULE_VERSION, "rows_affected": int(mask.sum()), "rows_total": len(o)})
    count("T01 decimal separator to '.'", (o["price_value"].notna() | o["weight_value"].notna()) & (dec == ","))
    count("T02 weight converted to kg", o["weight_unit"].notna() & (o["weight_unit"] != "kg") & o["weight_kg"].notna())
    count("T03 price converted to EUR", o["price_eur"].notna() & (o["currency"] != "EUR"))
    count("T04 EAN cleaned to digits", o["ean_norm"].notna() & (o["ean_norm"] != o["ean_original"]))
    count("T05 brand normalized", o["brand_norm"] != o["brand_original"])
    count("T06 name normalized", (o["name_norm"] != o["name_original"]) & (o["name_original"] != ""))
    count("T07 date parsed to ISO", o["date_norm"].notna())
    count("T08 duplicate row flagged", o["is_duplicate_row"] == 1)
    return o


def validate(clean: pd.DataFrame, partners: pd.DataFrame, fx_currencies: set, factors: Dict[str, float]):
    pat = dict(zip(partners.partner_id, partners.id_pattern))
    fails: List[pd.DataFrame] = []
    summ: List[dict] = []

    def rule(rule_id, rtype, applies: pd.Series, failed: pd.Series, msg: str):
        for (pid, wk), grp in clean.groupby(["partner_id", "week_date"]):
            a = applies.loc[grp.index]
            summ.append({"partner_id": pid, "week_date": wk, "rule_id": rule_id, "rule_type": rtype, "checked": int(a.sum()), "failed": int((failed.loc[grp.index] & a).sum())})
        bad = clean[failed & applies][["partner_id", "submission_id", "row_number"]].copy()
        bad["rule_id"], bad["rule_type"], bad["message"] = rule_id, rtype, msg
        fails.append(bad)

    allrows = pd.Series(True, index=clean.index)
    has = lambda c: clean[c] != ""
    idpat = pd.Series([bool(re.match(pat[p], v)) for p, v in zip(clean.partner_id, clean.item_id_original)], index=clean.index)
    rule("V01", "validity", allrows, clean.item_id_original == "", "supplier item id is empty")
    rule("V02", "validity", has("item_id_original"), ~idpat, "supplier item id does not match the partner's id format")
    rule("V03", "validity", clean.qty.notna(), clean.qty < 0, "quantity is negative")
    rule("V04", "validity", clean.price_value.notna(), clean.price_value <= 0, "unit price must be greater than zero")
    rule("V05", "validity", clean.weight_value.notna(), clean.weight_kg.isna() | (clean.weight_value <= 0), "weight has no accepted unit or is not positive")
    rule("V06", "validity", has("currency_original"), ~clean.currency.isin(fx_currencies), "currency has no exchange rate")
    rule("V07", "validity", has("date_original"), clean.date_norm.isna(), "date cannot be parsed")
    rule("V08", "validity", clean.ean_norm.notna(), clean.ean_valid == 0, "EAN check digit is wrong")
    rule("M01", "completeness", allrows, clean.name_original == "", "product name is missing")
    rule("M02", "completeness", allrows, clean.price_original == "", "unit price is missing")
    rule("M03", "completeness", allrows, clean.weight_original == "", "weight is missing")
    return pd.concat(fails, ignore_index=True), pd.DataFrame(summ)


def standardize_all(con, config_dir: Path, raw_dir: Path) -> dict:
    config_dir, raw_dir = Path(config_dir), Path(raw_dir)
    load_reference(con, config_dir, raw_dir)
    partners = db.read(con, "SELECT * FROM partner")
    sub = db.read(con, "SELECT submission_id, week_date FROM submission")
    fxdf = db.read(con, "SELECT * FROM fx_rate")
    fx = {(r.rate_date, r.currency): r.per_eur for r in fxdf.itertuples()}
    factors = dict(zip(*[db.read(con, "SELECT unit, factor FROM unit_conversion")[c] for c in ("unit", "factor")]))
    log: List[dict] = []
    frames = [_standardize_partner(con, pid, partners, fx, factors, sub, log) for pid in partners.partner_id]
    clean = pd.concat(frames, ignore_index=True)
    clean.insert(0, "clean_id", range(1, len(clean) + 1))
    fails, summ = validate(clean, partners, set(fxdf.currency), factors)
    now = datetime.now().isoformat(timespec="seconds")
    tl = pd.DataFrame(log)
    tl["run_at"] = now
    db.write_df(con, "product_clean", clean)
    db.write_df(con, "validation_result", fails)
    db.write_df(con, "validation_summary", summ)
    db.write_df(con, "transformation_log", tl)
    con.commit()
    return {"rows": len(clean), "validation_failures": len(fails)}
