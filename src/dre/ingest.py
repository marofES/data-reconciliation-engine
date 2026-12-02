"""Load every supplier file into raw staging tables, logging what loaded and what did not.

Staging keeps the submitted values exactly as text, plus source file, load time and row number.
Nothing is cleaned here.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

import pandas as pd
from lxml import etree

from . import db

WEEK_RE = re.compile(r"week_(\d{4}-\d{2}-\d{2})")


def read_file(path: Path) -> pd.DataFrame:
    """Read CSV / XLSX / JSON / XML into an all-text DataFrame."""
    ext = path.suffix.lower()
    if ext == ".csv":
        head = path.read_text(encoding="utf-8-sig")[:4000]
        try:
            delim = csv.Sniffer().sniff(head.split("\n", 1)[0] + "\n", delimiters=",;\t|").delimiter
        except csv.Error:
            delim = ","
        return pd.read_csv(path, sep=delim, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    if ext == ".xlsx":
        return pd.read_excel(path, dtype=str, keep_default_na=False)
    if ext == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        items = data["items"] if isinstance(data, dict) else data
        return pd.DataFrame(items).fillna("").astype(str)
    if ext == ".xml":
        root = etree.parse(str(path)).getroot()
        return pd.DataFrame([{c.tag: (c.text or "") for c in item} for item in root]).fillna("").astype(str)
    raise ValueError(f"unsupported file type {ext}")


def ingest_all(raw_dir: Path, con) -> dict:
    raw_dir = Path(raw_dir)
    now = datetime.now().isoformat(timespec="seconds")
    subs, logs, rejected = [], [], []
    files: List[Tuple[str, Path]] = []
    for pdir in sorted((raw_dir / "suppliers").iterdir()):
        for f in sorted(pdir.iterdir()):
            files.append((pdir.name, f))
    first = {}
    sid = 0
    total = 0
    for pid, f in files:
        sid += 1
        m = WEEK_RE.search(f.name)
        week = m.group(1) if m else None
        sub = {"submission_id": sid, "partner_id": pid, "week_date": week, "source_file": f.name, "format": f.suffix.lstrip("."),
               "rows_loaded": 0, "rows_rejected": 0, "status": "loaded", "load_time": now}
        try:
            if week is None:
                raise ValueError("file name has no week_YYYY-MM-DD part")
            df = read_file(f)
            if df.empty:
                raise ValueError("file has no data rows")
            df = df.astype(str)
            df.insert(0, "row_number", range(1, len(df) + 1))
            blank = (df.drop(columns="row_number").apply(lambda c: c.str.strip()) == "").all(axis=1)
            for rn in df.loc[blank, "row_number"]:
                rejected.append({"submission_id": sid, "partner_id": pid, "row_number": int(rn), "reason": "empty row"})
            df = df[~blank].copy()
            df.insert(0, "submission_id", sid)
            df.insert(1, "source_file", f.name)
            df.insert(2, "load_time", now)
            table = f"stg_{pid.lower()}_raw"
            db.write_df(con, table, df, "append" if pid in first else "replace")
            first[pid] = True
            sub["rows_loaded"], sub["rows_rejected"] = len(df), int(blank.sum())
            total += len(df)
            logs.append({"submission_id": sid, "level": "info", "message": f"loaded {len(df)} rows from {f.name}"})
        except Exception as e:  # a bad file must not stop the other 39
            sub["status"] = "failed"
            logs.append({"submission_id": sid, "level": "error", "message": f"{f.name}: {e}"})
        subs.append(sub)
    db.write_df(con, "submission", pd.DataFrame(subs))
    db.write_df(con, "load_log", pd.DataFrame(logs))
    db.write_df(con, "rejected_row", pd.DataFrame(rejected, columns=["submission_id", "partner_id", "row_number", "reason"]))
    con.commit()
    return {"submissions": len(subs), "rows_loaded": total, "rejected": len(rejected), "failed": sum(s["status"] == "failed" for s in subs)}
