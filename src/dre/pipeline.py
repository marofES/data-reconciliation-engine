"""End-to-end, rerunnable pipeline and command line.

    python -m dre run            # generate (if needed) -> ingest -> ... -> reports
    python -m dre generate       # only (re)create the synthetic raw data
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from pathlib import Path

import pandas as pd

from . import db, evaluate, export, generate, ingest, kpis, match, profile, reconcile, standardize

ROOT = Path(__file__).resolve().parents[2]


def run(root: Path = ROOT, seed: int = 7, n_master: int = None, regenerate: bool = False, quiet: bool = False) -> dict:
    t0 = time.time()
    say = (lambda *a: None) if quiet else (lambda *a: print(*a, flush=True))
    cfg_dir, raw, db_path = root / "config", root / "data" / "raw", root / "data" / "warehouse.db"
    cfg = json.loads((cfg_dir / "rules.json").read_text(encoding="utf-8"))
    out = {}
    if regenerate or not (raw / "master.csv").exists():
        if raw.exists():
            shutil.rmtree(raw)
        say("1/9 generating synthetic data ...")
        out["generate"] = generate.generate(raw, seed=seed, n_master=n_master)
    else:
        say("1/9 using existing raw data in", raw)
    if db_path.exists():
        db_path.unlink()
    con = db.connect(db_path)
    say("2/9 ingesting to staging ...")
    out["ingest"] = ingest.ingest_all(raw, con)
    say("3/9 profiling ...")
    prof = profile.profile_all(con, cfg_dir)
    sub = db.read(con, "SELECT * FROM submission")
    partners = pd.read_csv(cfg_dir / "partners.csv", dtype=str, keep_default_na=False)
    (root / "docs").mkdir(exist_ok=True)
    (root / "docs" / "profiling_report.md").write_text(profile.profile_markdown(prof, sub, partners), encoding="utf-8")
    say("4/9 mapping, normalizing, validating ...")
    out["standardize"] = standardize.standardize_all(con, cfg_dir, raw)
    say("5/9 matching entities ...")
    out["match"] = match.match_items(con, cfg)
    out["eval_match"] = evaluate.evaluate_matching(con, raw, cfg)
    say("6/9 reconciling and classifying discrepancies ...")
    out["reconcile"] = reconcile.reconcile(con, cfg)
    out["eval_detect"] = evaluate.evaluate_detection(con, raw).to_dict("records")
    say("7/9 building KPI marts ...")
    out["kpis"] = kpis.build_kpis(con, cfg, root / "sql")
    say("8/9 exporting reports and dashboard data ...")
    out["export"] = export.export_all(con, cfg, raw, root / "data" / "reporting", root / "dashboard", root / "reports")
    con.close()
    out["seconds"] = round(time.time() - t0, 1)
    say(f"9/9 done in {out['seconds']}s")
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="dre", description="Multi-company data reconciliation pipeline")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the whole pipeline")
    r.add_argument("--seed", type=int, default=7)
    r.add_argument("--master-size", type=int, help="smaller master catalogue for a quick run (default 5000)")
    r.add_argument("--regenerate", action="store_true", help="recreate the synthetic raw data")
    g = sub.add_parser("generate", help="only generate the synthetic raw data")
    g.add_argument("--seed", type=int, default=7)
    g.add_argument("--master-size", type=int)
    args = ap.parse_args(argv)
    if args.cmd == "generate":
        print(generate.generate(ROOT / "data" / "raw", seed=args.seed, n_master=args.master_size))
        return 0
    res = run(seed=args.seed, n_master=args.master_size, regenerate=args.regenerate)
    print(json.dumps({k: v for k, v in res.items() if k in ("ingest", "match", "eval_match", "reconcile", "export", "seconds")}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
