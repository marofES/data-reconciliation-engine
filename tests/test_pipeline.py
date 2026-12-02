"""Runs the whole pipeline on a small synthetic catalogue and checks the invariants that matter."""
import json
import shutil
import sqlite3
from pathlib import Path

import pandas as pd
import pytest

from dre import pipeline
from dre.reconcile import severity

REPO = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    root = tmp_path_factory.mktemp("proj")
    shutil.copytree(REPO / "config", root / "config")
    shutil.copytree(REPO / "sql", root / "sql")
    result = pipeline.run(root=root, seed=11, n_master=400, regenerate=True, quiet=True)
    con = sqlite3.connect(root / "data" / "warehouse.db")
    yield root, result, con
    con.close()


def q(con, sql):
    return pd.read_sql_query(sql, con)


def test_every_submitted_row_is_loaded_and_standardized(run):
    root, res, con = run
    assert res["ingest"]["failed"] == 0 and res["ingest"]["rows_loaded"] == res["standardize"]["rows"]
    staged = sum(q(con, f"SELECT COUNT(*) n FROM stg_s{i}_raw").n[0] for i in range(1, 6))
    assert staged == res["standardize"]["rows"]
    assert q(con, "SELECT COUNT(*) n FROM product_clean WHERE clean_id IS NULL").n[0] == 0


def test_originals_are_kept_next_to_normalized_values(run):
    _, _, con = run
    cols = set(q(con, "SELECT * FROM product_clean LIMIT 1").columns)
    for c in ("name_original", "name_norm", "price_original", "price_eur", "weight_original", "weight_kg", "ean_original", "ean_norm"):
        assert c in cols
    s2 = q(con, "SELECT weight_original, weight_unit, weight_kg FROM product_clean WHERE partner_id='S2' AND weight_kg IS NOT NULL LIMIT 20")
    assert (s2.weight_unit == "lb").all() and ((s2.weight_kg / s2.weight_original.astype(float)).round(4) == 0.4536).all()


def test_matching_accuracy_against_ground_truth(run):
    _, res, con = run
    ev = q(con, "SELECT * FROM eval_matching").set_index("method")
    assert ev.loc["all methods", "precision"] >= 0.97 and ev.loc["all methods", "recall"] >= 0.95
    assert ev.loc["all confirmed", "precision"] >= 0.99, "confirmed matches must be trustworthy"
    assert ev.loc["fuzzy_name_brand", "matched"] > 0


def test_uncertain_matches_are_suggested_never_confirmed(run):
    _, _, con = run
    assert q(con, "SELECT COUNT(*) n FROM entity_map WHERE match_type='fuzzy_name_brand' AND status='confirmed'").n[0] == 0
    assert q(con, "SELECT COUNT(*) n FROM entity_map WHERE reason IS NULL OR reason=''").n[0] == 0
    assert set(q(con, "SELECT DISTINCT status FROM entity_map").status) <= {"confirmed", "suggested"}


def test_error_detection_recall(run):
    _, _, con = run
    ev = q(con, "SELECT * FROM eval_detection").set_index("problem_type")
    for p in ("missing name", "missing price", "missing weight", "invalid price", "invalid quantity", "duplicate rows"):
        assert ev.loc[p, "recall"] == 1.0 and ev.loc[p, "precision"] == 1.0, p
    assert ev.loc["price mismatch vs master", "recall"] >= 0.95
    assert ev.loc["quantity mismatch vs master", "recall"] >= 0.95


def test_discrepancy_table_is_well_formed(run):
    _, _, con = run
    d = q(con, "SELECT * FROM discrepancy")
    assert d.discrepancy_id.is_unique and len(d) > 0
    assert set(d.severity) <= {"high", "medium", "low"}
    assert set(d.category) <= {"missing_record", "missing_value", "value_mismatch", "duplicate", "price_change", "quantity_mismatch", "invalid_value", "unit_currency_issue"}
    assert set(d.status) <= {"New", "Under Review", "Assigned", "Waiting for Partner", "Resolution Proposed", "Resolved", "Rejected", "Reopened", "Closed"}
    assert (d.workflow_simulated == 1).all()
    both = d[d.category.isin(["value_mismatch", "quantity_mismatch", "price_change"]) & d.field.isin(["price", "weight", "quantity"])]
    assert both.value_a.notna().all() and both.value_b.notna().all(), "both source values are kept"


def test_money_is_only_counted_on_confirmed_matches(run):
    _, _, con = run
    m = q(con, "SELECT SUM(price_exposure_eur) a FROM mart_partner_week").a[0]
    d = q(con, "SELECT SUM(exposure_eur) a FROM discrepancy WHERE category='value_mismatch' AND field='price' AND match_status='confirmed'").a[0]
    assert abs(m - d) < 1


def test_kpi_ranges_and_score_formula(run):
    _, _, con = run
    k = q(con, "SELECT * FROM mart_partner_week")
    for c in ("completeness_rate", "validity_rate", "duplicate_rate", "consistency_rate", "match_rate", "discrepancy_rate", "missing_record_rate", "straight_through_rate"):
        assert k[c].between(0, 1).all(), c
    expect = 100 * (0.35 * k.completeness_rate + 0.30 * k.validity_rate + 0.15 * (1 - k.duplicate_rate) + 0.20 * k.consistency_rate)
    assert (expect - k.quality_score).abs().max() < 0.06
    assert (k.straight_through_rate <= k.match_rate + 1e-9).all()


def test_dashboard_data_and_exports_exist(run):
    root, _, _ = run
    data = json.loads((root / "dashboard" / "data.json").read_text(encoding="utf-8"))
    for key in ("meta", "kpi", "rank", "matching", "detection", "exposure", "resolution", "quality", "explorer", "formulas"):
        assert key in data
    assert len(data["meta"]["weeks"]) == 8 and len(data["rank"]) == 5
    assert (root / "data" / "reporting" / "reconciliation_results.xlsx").exists()
    assert (root / "reports" / "partner_ranking.csv").exists()


def test_analyst_sql_queries_run(run):
    root, _, con = run
    sql = (REPO / "sql" / "analysis_queries.sql").read_text(encoding="utf-8")
    for stmt in [s for s in sql.split(";") if s.strip() and "SELECT" in s.upper()]:
        con.execute(stmt).fetchall()


def test_same_seed_gives_same_results(run, tmp_path):
    root, res, _ = run
    root2 = tmp_path / "again"
    shutil.copytree(REPO / "config", root2 / "config")
    shutil.copytree(REPO / "sql", root2 / "sql")
    res2 = pipeline.run(root=root2, seed=11, n_master=400, regenerate=True, quiet=True)
    assert res["reconcile"]["discrepancies"] == res2["reconcile"]["discrepancies"]
    assert res["eval_match"]["overall"]["correct"] == res2["eval_match"]["overall"]["correct"]


CFG = json.loads((REPO / "config" / "rules.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("cat,field,exposure,pct,expected", [
    ("value_mismatch", "price", 5000, 0.05, "high"), ("value_mismatch", "price", 100, 0.25, "high"), ("value_mismatch", "price", 400, 0.03, "medium"),
    ("value_mismatch", "price", 20, 0.03, "low"), ("value_mismatch", "weight", None, 0.30, "medium"), ("value_mismatch", "weight", None, 0.08, "low"),
    ("quantity_mismatch", "quantity", 25000, 0.5, "high"), ("quantity_mismatch", "quantity", 3000, 0.5, "medium"), ("quantity_mismatch", "quantity", 100, 0.5, "low"),
    ("invalid_value", "price", None, None, "high"), ("missing_value", "price", None, None, "medium"), ("missing_value", "name", None, None, "low"),
    ("duplicate", "row", None, None, "low"), ("missing_record", "absent_from_submission", None, None, "medium"),
])
def test_severity_rules(cat, field, exposure, pct, expected):
    assert severity(cat, field, float("nan") if exposure is None else exposure, float("nan") if pct is None else pct, CFG) == expected
