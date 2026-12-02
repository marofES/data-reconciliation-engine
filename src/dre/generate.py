"""Synthetic but realistic data with a known ground truth.

Creates, under data/raw/:
  master.csv                    internal product master (clean reference catalogue)
  fx_rates.csv                  daily rates, currency units per 1 EUR
  unit_conversion.csv           unit -> kg factors
  suppliers/<S#>/week_<date>.*  messy weekly supplier catalogues (CSV, XLSX, JSON, XML)
  truth/row_truth.csv           which master product each supplier row really is
  truth/injected_errors.csv     every injected / true problem, at row level
  truth/expected_missing.csv    products a supplier should have sent but did not

Everything is seeded, so the same seed always produces the same files.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

WEEKS = 8
FIRST_MONDAY = date(2025, 1, 6)
N_MASTER = 5000

BRANDS = ["Voltrix", "Elmark", "Sigmatec", "Kraftwerk", "Nordvolt", "Ampera", "Tecnoline", "Brightwell", "Omnitron", "Helvion", "Ferrovia", "Lumitek",
          "Stratos", "Pyron", "Cobaltis", "Dynamo Works", "Aeroline", "Quantel", "Rhenatec", "Solvik", "Mecatron", "Zenor", "Arclight", "Torquemax"]
CATEGORIES = {
    "Motors": ["Industrial Motor", "Servo Motor", "Gear Motor", "Stepper Motor"],
    "Switches": ["Toggle Switch", "Push Button", "Rotary Switch", "Limit Switch"],
    "Cables": ["Power Cable", "Control Cable", "Data Cable", "Coaxial Cable"],
    "Circuit Breakers": ["Circuit Breaker", "Miniature Breaker", "Residual Current Breaker"],
    "Sensors": ["Proximity Sensor", "Temperature Sensor", "Pressure Sensor", "Photoelectric Sensor"],
    "Relays": ["Control Relay", "Solid State Relay", "Power Relay"],
    "Transformers": ["Control Transformer", "Toroidal Transformer", "Isolation Transformer"],
    "Connectors": ["Circular Connector", "Terminal Block", "Rectangular Connector"],
    "Lighting": ["LED Panel", "Floodlight", "High Bay Light"],
    "Batteries": ["Lithium Battery", "Lead Acid Battery", "Battery Pack"],
    "Enclosures": ["Steel Enclosure", "Junction Box", "Wall Cabinet"],
    "Fuses": ["Cartridge Fuse", "Blade Fuse", "Fuse Holder"],
}
SPECS = ["750W", "24V", "230V", "16A", "IP65", "3-Pole", "10m", "100Ah", "500VA", "400V", "2.5mm", "63A"]
ABBREV = {"Industrial": "Ind.", "Temperature": "Temp.", "Circuit Breaker": "CB", "Transformer": "Trfmr", "Connector": "Conn.", "Photoelectric": "Photo", "Residual Current": "RCD", "Miniature": "Mini"}
LB_PER_KG = 2.2046226218


@dataclass
class Partner:
    pid: str
    name: str
    fmt: str                 # csv | xlsx | json | xml
    delimiter: str = ","
    decimal: str = "."
    date_fmt: str = "%Y-%m-%d"
    weight_unit: str = "kg"  # kg | lb | g | mixed
    currencies: tuple = ("EUR",)
    coverage: float = 0.6
    prefix: str = "X-"
    p_ean: float = 0.0
    p_mpn: float = 0.0
    p_missing: Dict[str, float] = field(default_factory=dict)   # weight, price, name
    messy: float = 0.5        # share of items with a non-clean name
    cols: Dict[str, str] = field(default_factory=dict)          # standard field -> partner column


PARTNERS = [
    Partner("S1", "Voltek Supply GmbH", "csv", ";", ",", "%d/%m/%Y", "kg", ("EUR",), 0.62, "VT-", 0.92, 0.0, {"weight": .03, "price": .02, "name": .04}, 0.40,
            {"item_id": "item_number", "name": "description", "brand": "brand", "ean": "ean", "mpn": "mpn", "weight": "mass", "price": "unit_cost", "currency": "currency", "qty": "qty", "date": "price_date"}),
    Partner("S2", "Nordic Components AB", "xlsx", ",", ".", "%m/%d/%Y", "lb", ("USD",), 0.58, "NC", 0.45, 0.60, {"weight": .12, "price": .03, "name": .06}, 0.50,
            {"item_id": "SKU", "name": "item_title", "brand": "manufacturer", "ean": "ean", "mpn": "mpn", "weight": "product_weight", "price": "selling_price", "currency": "cur", "qty": "quantity", "date": "valid_from"}),
    Partner("S3", "Iberia Electro SL", "csv", ",", ".", "%Y-%m-%d", "g", ("GBP",), 0.55, "IB-", 0.20, 0.85, {"weight": .05, "price": .08, "name": .03}, 0.45,
            {"item_id": "code", "name": "name", "brand": "brand", "ean": "gtin", "mpn": "mpn", "weight": "weight_g", "price": "price", "currency": "currency", "qty": "stock", "date": "date"}),
    Partner("S4", "Polska Hurt Sp. z o.o.", "json", ",", ".", "%Y%m%d", "mixed", ("EUR",), 0.50, "PH", 0.0, 0.0, {"weight": .09, "price": .05, "name": .12}, 0.70,
            {"item_id": "id", "name": "title", "brand": "brand", "ean": "ean", "mpn": "mpn", "weight": "mass", "price": "price", "currency": "currency", "qty": "qty", "date": "as_of"}),
    Partner("S5", "Benelux Distri BV", "xml", ",", ".", "%d-%m-%Y", "kg", ("EUR", "USD"), 0.57, "BD/", 0.70, 0.30, {"weight": .07, "price": .04, "name": .08}, 0.75,
            {"item_id": "sku", "name": "item_name", "brand": "make", "ean": "barcode", "mpn": "part_no", "weight": "weight", "price": "cost", "currency": "ccy", "qty": "on_hand", "date": "updated"}),
]

RULES = {"price_pct": 0.02, "weight_pct": 0.05, "weight_abs_kg": 0.05, "qty_pct": 0.10, "qty_abs": 5}


def week_dates() -> List[date]:
    return [FIRST_MONDAY + timedelta(days=7 * k) for k in range(WEEKS)]


def ean_check(d12: str) -> str:
    s = sum(int(c) * (3 if i % 2 else 1) for i, c in enumerate(d12))
    return d12 + str((10 - s % 10) % 10)


def make_master(rng: np.random.Generator) -> pd.DataFrame:
    rows, seen = [], set()
    cats = list(CATEGORIES)
    series_counter: Dict[tuple, int] = {}
    for i in range(N_MASTER):
        cat = cats[rng.integers(len(cats))]
        typ = CATEGORIES[cat][rng.integers(len(CATEGORIES[cat]))]
        brand = BRANDS[rng.integers(len(BRANDS))]
        k = (brand, typ)
        series_counter[k] = series_counter.get(k, 0) + 1
        series = f"{'ABCDEFGHKMNPRSTXZ'[rng.integers(17)]}{series_counter[k] * 7 + int(rng.integers(0, 6))}"
        spec = SPECS[rng.integers(len(SPECS))]
        ean = ean_check("40" + f"{int(rng.integers(0, 10**10)):010d}")
        while ean in seen:
            ean = ean_check("40" + f"{int(rng.integers(0, 10**10)):010d}")
        seen.add(ean)
        w = float(np.clip(rng.lognormal(0.3, 1.0), 0.05, 40))
        p = float(np.clip(rng.lognormal(4.2, 1.1), 2.0, 2500))
        rows.append({"product_id": f"PROD-{i + 1:05d}", "name": f"{typ} {series} {spec}", "brand": brand, "category": cat,
                     "weight_kg": round(w, 2), "unit_price_eur": round(p, 2), "stock_qty": int(rng.integers(0, 500)),
                     "ean": ean, "mpn": f"{brand[:2].upper()}-{int(rng.integers(10000, 99999))}", "warehouse": f"WH-{int(rng.integers(1, 5)):02d}"})
    return pd.DataFrame(rows)


def make_fx(rng: np.random.Generator) -> pd.DataFrame:
    start, days = FIRST_MONDAY - timedelta(days=14), WEEKS * 7 + 28
    usd, gbp = 1.04, 0.84   # units per 1 EUR
    out = []
    for d in range(days):
        usd *= float(np.exp(rng.normal(0, 0.003)))
        gbp *= float(np.exp(rng.normal(0, 0.002)))
        day = start + timedelta(days=d)
        out += [{"rate_date": day.isoformat(), "currency": "EUR", "per_eur": 1.0}, {"rate_date": day.isoformat(), "currency": "USD", "per_eur": round(usd, 5)},
                {"rate_date": day.isoformat(), "currency": "GBP", "per_eur": round(gbp, 5)}]
    return pd.DataFrame(out)


UNITS = pd.DataFrame([
    ("kg", "kg", 1.0), ("g", "kg", 0.001), ("lb", "kg", 0.45359237), ("lbs", "kg", 0.45359237), ("oz", "kg", 0.0283495231), ("t", "kg", 1000.0),
    ("m", "m", 1.0), ("cm", "m", 0.01), ("in", "m", 0.0254), ("l", "l", 1.0), ("gal", "l", 3.785411784)], columns=["unit", "standard_unit", "factor"])


def _name_variant(name: str, brand: str, kind: str, rng: np.random.Generator) -> str:
    toks = name.split()
    if kind == "reorder":
        if len(toks) >= 3:
            toks = toks[1:] + toks[:1] if rng.random() < .5 else [toks[-1]] + toks[:-1]
        return " ".join(toks)
    if kind == "typo":
        j = int(rng.integers(len(toks)))
        t = toks[j]
        if len(t) > 3:
            p = int(rng.integers(1, len(t) - 1))
            t = t[:p] + t[p + 1] + t[p] + t[p + 2:] if rng.random() < .5 else t[:p] + t[p + 1:]
        toks[j] = t
        return " ".join(toks)
    if kind == "decorated":
        return f"{brand} {name}".upper() + (" - EU" if rng.random() < .4 else "")
    if kind == "abbrev":
        s = name
        for a, b in ABBREV.items():
            s = s.replace(a, b)
        return s
    return name


def _fmt_num(v: float, decimals: int, decimal: str) -> str:
    s = f"{v:.{decimals}f}"
    return s.replace(".", decimal) if decimal != "." else s


def generate(out_dir: Path, seed: int = 7, n_master: Optional[int] = None) -> dict:
    global N_MASTER
    N_MASTER = n_master or 5000
    rng = np.random.default_rng(seed)
    out_dir = Path(out_dir)
    (out_dir / "truth").mkdir(parents=True, exist_ok=True)
    master = make_master(rng)
    mrec = master.to_dict("records")
    fx = make_fx(rng)
    master.to_csv(out_dir / "master.csv", index=False)
    fx.to_csv(out_dir / "fx_rates.csv", index=False)
    UNITS.to_csv(out_dir / "unit_conversion.csv", index=False)
    rate = {(r.rate_date, r.currency): r.per_eur for r in fx.itertuples()}
    weeks = week_dates()
    truth_rows, err_rows, missing_rows = [], [], []
    stats = {"rows": 0}

    for p in PARTNERS:
        carried = rng.choice(N_MASTER, size=int(N_MASTER * p.coverage), replace=False)
        items = []   # one dict per supplier item (persistent state)
        used_ids = set()

        def new_id() -> str:
            while True:
                v = f"{p.prefix}{int(rng.integers(10000, 999999))}"
                if v not in used_ids:
                    used_ids.add(v)
                    return v

        kinds = ["clean", "reorder", "typo", "decorated", "abbrev"]
        mess = p.messy
        probs = np.array([1 - mess, mess * .35, mess * .25, mess * .2, mess * .2])
        probs /= probs.sum()
        for mi in carried:
            m = mrec[mi]
            kind = kinds[rng.choice(5, p=probs)]
            conflict = rng.random()
            it = {"mi": int(mi), "id": new_id(), "kind": kind, "name": _name_variant(m["name"], m["brand"], kind, rng),
                  "currency": p.currencies[int(rng.integers(len(p.currencies)))],
                  "pf": 1.0 + float(rng.normal(0, 0.004)), "wf": 1.0 + float(rng.normal(0, 0.002)),
                  "qty": max(0, int(m["stock_qty"] + rng.normal(0, 3))), "twin": False, "id_change_week": None}
            if conflict < 0.08:
                it["pf"] *= float(rng.choice([-1, 1]) * rng.uniform(0.03, 0.20) + 1)
            if rng.random() < 0.05:
                it["wf"] *= float(1 + rng.choice([-1, 1]) * rng.uniform(0.06, 0.30))
            if rng.random() < 0.06:
                it["qty"] = int(it["qty"] * rng.uniform(1.2, 2.5) + 10)
            ean = m["ean"] if rng.random() < p.p_ean else ""
            if ean:
                r = rng.random()
                if r < 0.01:        # one digit wrong: exact match fails
                    ean = ean[:-2] + str((int(ean[-2]) + 1) % 10) + ean[-1]
                elif r < 0.014:     # points at a different product: exact match is wrong
                    ean = mrec[int(rng.integers(N_MASTER))]["ean"]
                elif r < 0.10:      # formatting noise
                    ean = f"{ean[:3]} {ean[3:8]}-{ean[8:]}"
            it["ean"] = ean
            it["mpn"] = m["mpn"] if rng.random() < p.p_mpn else ""
            it["brand"] = {0: m["brand"], 1: m["brand"].upper(), 2: m["brand"] + " GmbH", 3: m["brand"] + " Ltd."}[int(rng.choice(4, p=[.7, .15, .08, .07]))]
            if rng.random() < 0.015:
                it["id_change_week"] = int(rng.integers(3, WEEKS))
            items.append(it)
            if rng.random() < 0.02:   # same product listed under a second supplier id
                twin = dict(it)
                twin.update(id=new_id(), twin=True, name=_name_variant(m["name"], m["brand"], kinds[int(rng.integers(5))], rng), ean="", mpn="")
                items.append(twin)
        for _ in range(int(len(items) * 0.03)):   # products the master does not have
            items.append({"mi": None, "id": new_id(), "kind": "clean", "twin": False, "id_change_week": None, "currency": p.currencies[0],
                          "name": f"{CATEGORIES[list(CATEGORIES)[int(rng.integers(12))]][0]} N{int(rng.integers(100, 999))} {SPECS[int(rng.integers(len(SPECS)))]}",
                          "brand": BRANDS[int(rng.integers(len(BRANDS)))], "pf": 1.0, "wf": 1.0, "qty": int(rng.integers(0, 300)), "ean": "", "mpn": "",
                          "base_price": float(rng.uniform(5, 800)), "base_weight": float(rng.uniform(0.1, 20))})
        pdir = out_dir / "suppliers" / p.pid
        pdir.mkdir(parents=True, exist_ok=True)

        for k, wd in enumerate(weeks):
            wkey = wd.isoformat()
            rows = []
            for it in items:
                if it["mi"] is not None and rng.random() < 0.02 and not it["twin"]:
                    missing_rows.append({"partner": p.pid, "week": wkey, "true_product_id": mrec[it["mi"]]["product_id"], "supplier_item_id": it["id"]})
                    continue
                if rng.random() < 0.002 * (k > 0):
                    continue
                if rng.random() < 0.04:                     # price moves this week and stays moved
                    it["pf"] *= float(1 + rng.choice([-1, 1]) * rng.uniform(0.02, 0.15))
                    it["_chg"] = k
                it["qty"] = max(0, it["qty"] + int(rng.normal(0, 2)))
                if it["id_change_week"] is not None and k == it["id_change_week"]:
                    it["id"] = new_id()
                    it["_idchg"] = k
                m = mrec[it["mi"]] if it["mi"] is not None else None
                base_p = float(m["unit_price_eur"]) if m is not None else it["base_price"]
                base_w = float(m["weight_kg"]) if m is not None else it["base_weight"]
                price_eur = base_p * it["pf"]
                weight_kg = base_w * it["wf"]
                rows.append((it, price_eur, weight_kg))

            recs, truth_local = [], []
            for it, price_eur, weight_kg in rows:
                m = mrec[it["mi"]] if it["mi"] is not None else None
                cur = it["currency"]
                rt = rate[(wkey, cur)] if (wkey, cur) in rate else rate[((wd - timedelta(days=0)).isoformat(), cur)]
                price_local = price_eur * rt
                wu = p.weight_unit if p.weight_unit != "mixed" else ["kg", "lb", "g"][int(rng.integers(3))]
                wval = {"kg": weight_kg, "lb": weight_kg * LB_PER_KG, "g": weight_kg * 1000}[wu]
                miss = {f: rng.random() < p.p_missing[f] for f in ("weight", "price", "name")}
                qty = it["qty"]
                invalid = []
                if rng.random() < 0.008:
                    qty = -abs(qty) - 1
                    invalid.append("qty")
                if not miss["price"] and rng.random() < 0.005:
                    price_local = 0.0
                    invalid.append("price")
                dstr = wd.strftime(p.date_fmt)
                if p.weight_unit == "mixed":
                    wtxt = "" if miss["weight"] else f"{wval:.{0 if wu == 'g' else 2}f} {wu}"
                else:
                    dec = {"kg": 2, "lb": 2, "g": 0}[p.weight_unit]
                    wtxt = "" if miss["weight"] else _fmt_num(wval, dec, p.decimal)
                ptxt = "" if (miss["price"] and "price" not in invalid) else _fmt_num(price_local, 2, p.decimal)
                rec = {"item_id": it["id"], "name": "" if miss["name"] else it["name"], "brand": it["brand"], "ean": it["ean"], "mpn": it["mpn"],
                       "weight": wtxt, "price": ptxt, "currency": cur, "qty": str(qty), "date": dstr}
                recs.append(rec)
                truth_local.append((it, m, price_eur, weight_kg, qty, miss, invalid, wu))

            n_dup = int(len(recs) * 0.015)
            dup_idx = rng.choice(len(recs), size=n_dup, replace=False) if n_dup else []
            for di in dup_idx:
                recs.append(dict(recs[di]))
                truth_local.append(truth_local[di] + ("dup",))
            order = rng.permutation(len(recs))
            recs = [recs[i] for i in order]
            truth_local = [truth_local[i] for i in order]
            _write_file(pdir, p, wd, recs)

            for n, (rec, tl) in enumerate(zip(recs, truth_local), start=1):
                it, m, price_eur, weight_kg, qty, miss, invalid, wu = tl[:8]
                is_dup = len(tl) == 9
                true_pid = m["product_id"] if m is not None else ""
                truth_rows.append({"partner": p.pid, "week": wkey, "row_number": n, "supplier_item_id": rec["item_id"], "true_product_id": true_pid,
                                   "is_twin": int(it["twin"]), "true_price_eur": round(price_eur, 4), "true_weight_kg": round(weight_kg, 4)})

                def err(t, f=""):
                    err_rows.append({"partner": p.pid, "week": wkey, "row_number": n, "error_type": t, "field": f, "true_product_id": true_pid, "supplier_item_id": rec["item_id"]})
                if is_dup:
                    err("duplicate_row")
                if miss["name"]:
                    err("missing_value", "name")
                if miss["weight"]:
                    err("missing_value", "weight")
                if miss["price"] and "price" not in invalid:
                    err("missing_value", "price")
                for f in invalid:
                    err("invalid_value", f)
                if it["twin"]:
                    err("duplicate_product")
                if it.get("_idchg") == k:
                    err("identifier_change")
                if it.get("_chg") == k:
                    err("price_change", "price")
                if m is not None:
                    if not miss["price"] and "price" not in invalid and abs(price_eur / m["unit_price_eur"] - 1) > RULES["price_pct"]:
                        err("value_mismatch", "price")
                    if not miss["weight"]:
                        d = abs(weight_kg - m["weight_kg"])
                        if d > RULES["weight_abs_kg"] and d / m["weight_kg"] > RULES["weight_pct"]:
                            err("value_mismatch", "weight")
                    if "qty" not in invalid and abs(qty - m["stock_qty"]) > max(RULES["qty_abs"], RULES["qty_pct"] * m["stock_qty"]):
                        err("value_mismatch", "quantity")
                else:
                    err("supplier_only")
            for it in items:
                it.pop("_chg", None) if it.get("_chg") == k else None
                it.pop("_idchg", None) if it.get("_idchg") == k else None
            stats["rows"] += len(recs)

    pd.DataFrame(truth_rows).to_csv(out_dir / "truth" / "row_truth.csv", index=False)
    pd.DataFrame(err_rows).to_csv(out_dir / "truth" / "injected_errors.csv", index=False)
    pd.DataFrame(missing_rows).to_csv(out_dir / "truth" / "expected_missing.csv", index=False)
    stats.update(master=len(master), injected_errors=len(err_rows), expected_missing=len(missing_rows))
    return stats


def _write_file(pdir: Path, p: Partner, wd: date, recs: List[dict]) -> None:
    c = p.cols
    renamed = [{c[k]: v for k, v in r.items() if k in c} for r in recs]
    # drop identifier columns a partner never sends
    if p.p_ean == 0:
        renamed = [{k: v for k, v in r.items() if k != c["ean"]} for r in renamed]
    if p.p_mpn == 0:
        renamed = [{k: v for k, v in r.items() if k != c["mpn"]} for r in renamed]
    stem = pdir / f"week_{wd.isoformat()}"
    df = pd.DataFrame(renamed)
    if p.fmt == "csv":
        df.to_csv(stem.with_suffix(".csv"), index=False, sep=p.delimiter)
    elif p.fmt == "xlsx":
        df.to_excel(stem.with_suffix(".xlsx"), index=False, sheet_name="Catalogue")
    elif p.fmt == "json":
        stem.with_suffix(".json").write_text(json.dumps({"supplier": p.name, "items": renamed}, ensure_ascii=False), encoding="utf-8")
    else:
        from xml.sax.saxutils import escape
        parts = ["<?xml version='1.0' encoding='UTF-8'?>", f"<catalogue supplier=\"{escape(p.name)}\">"]
        for r in renamed:
            parts.append("<item>" + "".join(f"<{k}>{escape(str(v))}</{k}>" for k, v in r.items()) + "</item>")
        parts.append("</catalogue>")
        stem.with_suffix(".xml").write_text("\n".join(parts), encoding="utf-8")
