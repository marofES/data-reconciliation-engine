"""Profiling of the raw staging tables, per partner and standard field."""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from . import db
from .normalize import parse_number


def _pattern(v: str) -> str:
    return re.sub(r"[A-Za-z]", "A", re.sub(r"\d", "9", v))


def profile_partner(con, pid: str, mapping: pd.DataFrame, partners: pd.DataFrame) -> pd.DataFrame:
    df = db.read(con, f"SELECT * FROM stg_{pid.lower()}_raw")
    dec = partners.loc[partners.partner_id == pid, "decimal"].iloc[0]
    rows = []
    for m in mapping[mapping.partner_id == pid].itertuples():
        if m.source_field not in df.columns:
            continue
        col = df[m.source_field].astype(str).str.strip()
        nonnull = col[col != ""]
        pats = Counter(_pattern(v) for v in nonnull.head(20000))
        top, topn = (pats.most_common(1)[0] if pats else ("", 0))
        rec = {"partner_id": pid, "standard_field": m.standard_field, "source_field": m.source_field, "rows": len(col),
               "null_rate": round(1 - len(nonnull) / len(col), 4), "distinct": int(nonnull.nunique()), "top_pattern": top,
               "top_pattern_share": round(topn / max(1, sum(pats.values())), 4), "min": None, "max": None, "outliers_iqr": None}
        if m.standard_field in ("price", "weight", "qty"):
            nums = pd.Series([parse_number(re.sub(r"[A-Za-z ]+$", "", v), dec) for v in nonnull])
            nums = nums.dropna()
            if len(nums):
                rec["min"], rec["max"] = float(nums.min()), float(nums.max())
                pos = nums[nums > 0]
                lg = np.log10(pos)
                q1, q3 = lg.quantile(.25), lg.quantile(.75)
                iqr = q3 - q1
                rec["outliers_iqr"] = int(((lg < q1 - 1.5 * iqr) | (lg > q3 + 1.5 * iqr)).sum())
        rows.append(rec)
    return pd.DataFrame(rows)


def profile_all(con, config_dir: Path) -> pd.DataFrame:
    mapping = pd.read_csv(Path(config_dir) / "field_mapping.csv")
    partners = pd.read_csv(Path(config_dir) / "partners.csv", dtype=str, keep_default_na=False)
    out = pd.concat([profile_partner(con, p, mapping, partners) for p in partners.partner_id], ignore_index=True)
    db.write_df(con, "profile_column", out)
    return out


def profile_markdown(df: pd.DataFrame, sub: pd.DataFrame, partners: pd.DataFrame) -> str:
    lines = ["# Profiling report", "", "Generated from the raw staging tables before any cleaning. Null rate counts empty cells; patterns replace digits with `9` and letters with `A`.", ""]
    for p in partners.itertuples():
        s = sub[sub.partner_id == p.partner_id]
        lines += [f"## {p.partner_id} · {p.name} ({p.country}, {p.format.upper()})", "",
                  f"{len(s)} weekly files, {int(s.rows_loaded.sum()):,} rows. Decimal separator `{p.decimal}`, date format `{p.date_format}`, weight unit `{p.weight_unit}`.", "",
                  "| Field | Source column | Null rate | Distinct | Top pattern (share) | Min | Max | IQR outliers |", "|---|---|---:|---:|---|---:|---:|---:|"]
        for r in df[df.partner_id == p.partner_id].itertuples():
            fmt = lambda v: "" if v is None or (isinstance(v, float) and np.isnan(v)) else (f"{v:,.2f}" if isinstance(v, float) else str(v))
            lines.append(f"| {r.standard_field} | `{r.source_field}` | {r.null_rate:.1%} | {r.distinct:,} | `{r.top_pattern}` ({r.top_pattern_share:.0%}) | {fmt(r.min)} | {fmt(r.max)} | {fmt(r.outliers_iqr)} |")
        lines.append("")
    return "\n".join(lines)
