"""Add one statistical-arbitrage signal at a time to Iteration 3 and compare saved portfolios."""

from __future__ import annotations

import argparse
from dataclasses import replace
import hashlib
import json
import logging
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd

from active_validation import PROTOCOL, candidate_cache, execute_policy, select_executed, source_key
from day_night_momentum import DAILY_RETURNS, OUTPUT as MOMENTUM_OUTPUT, VARIANTS as MOMENTUM, report
from iteration_sequence import ExperimentEngine, digest, verify_accounting, write_json
from jkmp.models.random_features import base_draws
from workflow import ROOT


FF5_INPUT = ROOT / "data/inputs/ff5_us_daily.zip"
OUTPUT = ROOT / "outputs/iteration3_stat_arb"
BASE = ROOT / "outputs/iteration_4.3/us_large"
MARKET = ROOT / "outputs/base/overall analysis/market_references/us_large/pf.parquet"
STATE = ROOT / "outputs/iteration_4/us_large/decision.json"
US_LAG_HISTORY = ROOT / "data/inputs/lag_history_US.parquet"
FEATURE = "stat_arb_score"
LOOKBACK = 30
BETA_DAYS = 60
VARIANTS = {
    "ou_threshold": "Iteration 3 + OU threshold",
    "fourier_ffn": "Iteration 3 + Fourier + FFN",
    "cnn_transformer": "Iteration 3 + CNN + Transformer",
}
LOG = logging.getLogger(__name__)


def daily_factors(path):
    """Read the daily US Fama–French five-factor archive and convert percent to decimal."""
    with ZipFile(path) as archive:
        source = archive.read(archive.namelist()[0]).decode("utf-8-sig")
    records = [line.split(",") for line in source.splitlines() if line.split(",", 1)[0].strip().isdigit()]
    columns = ["date", "mkt_rf", "smb", "hml", "rmw", "cma", "rf"]
    factors = pd.DataFrame(records, columns=columns)
    factors["date"] = pd.to_datetime(factors.date.str.strip(), format="%Y%m%d")
    factors = factors.set_index("date").sort_index().astype(float) / 100
    if not factors.index.is_unique or factors.isna().any().any() or factors.abs().max().max() >= 0.5:
        raise ValueError("Unexpected values in the daily Fama–French factor archive.")
    return factors


def rolling_residuals(excess, factors, window=BETA_DAYS):
    """Remove today's factor moves using slopes fitted on the preceding complete 60 days."""
    values = np.asarray(excess, dtype=float)
    factors = np.asarray(factors, dtype=float)
    residual = np.full(values.shape, np.nan)
    missing = np.vstack([np.zeros(values.shape[1], dtype=np.int32), (~np.isfinite(values)).cumsum(axis=0, dtype=np.int32)])
    for t in range(window, len(values)):
        start = t - window
        eligible = np.flatnonzero((missing[t] == missing[start]) & np.isfinite(values[t]))
        if not len(eligible):
            continue
        train_factors = factors[start:t]
        centered = train_factors - train_factors.mean(axis=0)
        slopes = np.linalg.pinv(centered) @ values[start:t, eligible]
        # As in the paper's traded residual, keep the intercept component in the outcome.
        residual[t, eligible] = values[t, eligible] - factors[t] @ slopes
    return residual


def verify_betas(excess, factors, residuals):
    checked = 0
    for t in np.linspace(BETA_DAYS, len(excess) - 1, 15, dtype=int):
        names = np.flatnonzero(np.isfinite(residuals[t]))[:20]
        if not len(names):
            continue
        hist = factors[t - BETA_DAYS:t]
        fit = np.linalg.lstsq(np.column_stack([np.ones(BETA_DAYS), hist]), excess[t - BETA_DAYS:t, names], rcond=None)[0]
        np.testing.assert_allclose(residuals[t, names], excess[t, names] - factors[t] @ fit[1:], atol=1e-12, rtol=1e-10)
        checked += len(names)
    if not checked:
        raise ValueError("No finite FF5 residual observations to verify.")
    return checked


def monthly_paths(panel, factors_path):
    """Use daily paths through the penultimate session of each formation month."""
    factors = daily_factors(factors_path)
    daily = pd.read_parquet(DAILY_RETURNS, columns=["id", "date", "ret"])
    daily = daily.loc[daily.date.le("2025-12-31") & daily.ret.ge(-1)]
    if daily.duplicated(["id", "date"]).any():
        raise ValueError("Duplicate daily stock returns.")
    calendar = factors.loc[daily.date.min():daily.date.max()]
    if not daily.date.isin(calendar.index).all() or calendar.index.max() < pd.Timestamp("2025-12-30"):
        raise ValueError("The FF5 data do not cover the stock return calendar.")
    daily = daily.pivot(index="date", columns="id", values="ret").reindex(calendar.index)
    excess = daily.to_numpy() - calendar.rf.to_numpy()[:, None]
    f = calendar.drop(columns="rf").to_numpy()
    residuals = rolling_residuals(excess, f)
    audited = verify_betas(excess, f, residuals)
    positions = pd.Series(np.arange(len(calendar)), index=calendar.index.to_period("M"))
    groups = {m: ir.to_numpy() for m, ir in positions.groupby(level=0)}
    path_names = [f"path_{i:02d}" for i in range(LOOKBACK)]
    rows = []
    for eom, frame in panel.groupby("eom", sort=True):
        m = eom.to_period("M")
        if eom.year < 2000 or m not in groups or len(groups[m]) < 2:
            continue
        loc = daily.columns.get_indexer(frame.id)
        known = loc >= 0
        end = groups[m][-2]
        path = residuals[end - LOOKBACK + 1:end + 1, loc[known]].T
        observed = np.isfinite(path).all(axis=1)
        ids = frame.id.to_numpy()[known][observed]
        if end < LOOKBACK or calendar.index[end] >= calendar.index[groups[m][-1]]:
            raise ValueError("The daily path must precede the last formation-month session.")
        features = pd.DataFrame(np.cumsum(path[observed], axis=1), columns=path_names)
        features["id"] = ids
        features["eom"] = eom
        next_month = groups.get(m + 1)
        if next_month is None:
            features["label"] = np.nan
        else:
            target_days = residuals[np.ix_(next_month, loc[known][observed])]
            n = np.isfinite(target_days).sum(axis=0)
            features["label"] = np.where(n >= 0.9 * len(next_month), np.nansum(target_days, axis=0), np.nan)
        rows.append(features)
    paths = pd.concat(rows, ignore_index=True)
    if paths.duplicated(["id", "eom"]).any():
        raise ValueError("Duplicate stock-month paths.")
    return paths, audited


def load_saved_book(path):
    return pd.read_parquet(path).sort_values("eom_ret")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--factors", type=Path, default=FF5_INPUT)
    parser.add_argument("--torch-path", type=Path, help="Optional path to the installed CPU PyTorch packages.")
    args = parser.parse_args()
    if args.torch_path:
        sys.path.insert(0, str(args.torch_path.resolve()))
    from stat_arb_filters import predict_scores

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    engine = ExperimentEngine()
    rule = json.loads(PROTOCOL.read_text())
    state = json.loads(STATE.read_text())["candidate_state"]
    original = engine.panel_for(state, OUTPUT)
    feature_cfg = replace(engine.cfg.features, themes={**engine.cfg.features.themes, "stat_arb_experiment": (FEATURE,)})
    assert feature_cfg.names[:-1] == engine.cfg.features.names and len(feature_cfg.names) == 51
    draws = engine.cfg.portfolio_ml.p_grid[-1]
    np.testing.assert_array_equal(base_draws(51, draws, engine.cfg.seed)[:50], base_draws(50, draws, engine.cfg.seed))
    engine.cfg = replace(engine.cfg, features=feature_cfg)
    regional = pd.read_parquet(engine.cfg.paths.processed / "panel.parquet", columns=["id", "eom", "in_universe"])
    paths, audited = monthly_paths(regional, args.factors)
    LOG.info("Built %s past-only stock-month paths; checked %s rolling beta fits", len(paths), audited)
    scores, folds = predict_scores(paths)
    write_json(OUTPUT / "neural_fit_windows.json", folds)
    horizon = regional.eom.between("2005-01-31", "2025-11-30")
    merged = regional.loc[horizon].merge(scores, on=["id", "eom"], how="left", validate="one_to_one")
    covered = merged[list(VARIANTS)].notna()
    if not covered.eq(covered.iloc[:, 0], axis=0).all().all():
        raise ValueError("The three strategy scores require identical available input stock-months.")
    counts = merged.assign(covered=covered.iloc[:, 0], held_covered=covered.iloc[:, 0] & merged.in_universe).groupby("eom").agg(
        screened_rows=("id", "size"), covered_rows=("covered", "sum"), held_rows=("in_universe", "sum"), held_covered=("held_covered", "sum"))
    counts.to_csv(OUTPUT / "daily_path_coverage.csv")
    ranks = merged.set_index(["id", "eom"])[list(VARIANTS)].groupby(level="eom").rank(method="average", pct=True).fillna(0.5)
    # OU's no-trade signal stays at a neutral midpoint, with sign-preserving extreme ranks.
    ou = merged.set_index(["id", "eom"])["ou_threshold"]
    ranks["ou_threshold"] = ou.map({-1.0: 0.0, 0.0: 0.5, 1.0: 1.0}).fillna(0.5)
    save_scores = scores.merge(merged[["id", "eom", "in_universe"]], on=["id", "eom"], how="left", validate="one_to_one")
    save_scores.to_parquet(OUTPUT / "stat_arb_scores.parquet", index=False)
    # Portfolio learning also uses the same archived lag rows as Iteration 3.
    # Keep these separate from the execution panel so exits and stock membership stay identical.
    lag_rows = pd.read_parquet(US_LAG_HISTORY, columns=["id", "eom", "g", "ret_ld1", "lambda", *feature_cfg.names[:-1]])
    lag_keys = pd.MultiIndex.from_frame(lag_rows[["id", "eom"]])
    inputs = dict(panel=source_key(engine, rule), parent=digest(BASE / "pf.parquet"), market=digest(MARKET),
                  state=digest(STATE), factors=digest(args.factors), daily=digest(DAILY_RETURNS), code=digest(Path(__file__)),
                  filters=digest(Path(__file__).with_name("stat_arb_filters.py")), scores=digest(OUTPUT / "stat_arb_scores.parquet"),
                  original_lags=digest(US_LAG_HISTORY), lag_logic=digest(ROOT / "scripts/jkmp/data/lag_history.py"))
    books = {"Iteration 3": load_saved_book(BASE / "pf.parquet")}
    for variant, label in MOMENTUM.items():
        books[label] = load_saved_book(MOMENTUM_OUTPUT / variant / "pf.parquet")
    market = load_saved_book(MARKET)
    if "type" in market:
        market = market.loc[market.type.eq("Market")]
    parent_weights = load_saved_book(BASE / "pf.parquet")
    parent_holdings = pd.read_parquet(BASE / "weights.parquet")
    parent_membership = set(parent_holdings.loc[~parent_holdings.exit].set_index(["eom", "id"]).index)
    keys = pd.MultiIndex.from_frame(original[["id", "eom"]])
    for variant, label in VARIANTS.items():
        LOG.info("Fitting %s", label)
        folder = OUTPUT / variant
        folder.mkdir(parents=True, exist_ok=True)
        augmented = original.assign(**{FEATURE: ranks[variant].reindex(keys).fillna(0.5).to_numpy()})
        supplement = folder / "lag_signals.parquet"
        lag_rows.assign(**{FEATURE: ranks[variant].reindex(lag_keys).fillna(0.5).to_numpy()}).to_parquet(supplement, index=False)
        key = hashlib.sha256(json.dumps({**inputs, "variant": variant}, sort_keys=True).encode()).hexdigest()
        _, cfg, inp, _, fits, catalog, flows = candidate_cache(engine, rule, "full", key,
            cache_root=folder, panel_override=augmented, archive_orders=False, lag_supplement=supplement)
        chosen, audit = select_executed(flows, catalog, rule, stable=True)
        if not (chosen.eom_ret.dt.year < chosen.year).all():
            raise ValueError("Candidate selections must precede the forecast year.")
        pf = execute_policy(engine, cfg, inp, inp.eval_dates, fits, chosen, folder)
        verify_accounting(folder, inp.panel, engine.wealth)
        w = pd.read_parquet(folder / "weights.parquet")
        assert set(w.loc[~w.exit].set_index(["eom", "id"]).index) == parent_membership
        assert pf.eom_ret.equals(parent_weights.eom_ret)
        audit.to_csv(folder / "selection_audit.csv", index=False)
        books[label] = pf
        del fits, flows, inp, augmented
    results = report(books, market, rule, OUTPUT, comparator="Iteration 3")
    write_json(OUTPUT / "completion.json", dict(status="PASS", inputs=inputs, variants=list(VARIANTS), test_months=len(market),
        verified_regressions=audited, same_portfolio_stock_months=len(parent_membership),
        ranked_stock_months=int(counts.covered_rows.sum()), screened_stock_months=int(counts.screened_rows.sum()),
        held_coverage=float(counts.held_covered.sum() / counts.held_rows.sum()),
        paper_signal_lookback=LOOKBACK, beta_days=BETA_DAYS, monthly_signal_adaptation=True,
        same_rff_draws_for_original_inputs=True, paired_comparator="Iteration 3", historical_comparison=True))
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()
