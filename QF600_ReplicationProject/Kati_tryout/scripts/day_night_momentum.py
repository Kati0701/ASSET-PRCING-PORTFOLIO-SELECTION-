"""Test one day/night momentum feature swap on the retained Iteration 3 policy."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from active_validation import PROTOCOL, candidate_cache, execute_policy, select_executed, source_key
from iteration_sequence import ExperimentEngine, digest, verify_accounting, write_json
from jkmp.features import rank_features
from workflow import ROOT, config_path

from jkmp.config import load_config


DAILY_RETURNS = ROOT / "data/inputs/daily_US.parquet"
DEFAULT_PRICES = ROOT / "data/inputs/daily_US_open_close.parquet"
OUTPUT = ROOT / "outputs/day_night_momentum_test"
FORMATION_START = pd.Timestamp("2005-01-31")
FORMATION_END = pd.Timestamp("2025-11-30")
EARLIEST_PRICE = pd.Timestamp("2004-02-01")
LATEST_PRICE = pd.Timestamp("2025-10-31")
FEATURE = "ret_12_1"
WINDOW = 11
MIN_DAILY_COVERAGE = 0.9
MIN_SESSIONS = 10
VARIANTS = {"close_to_close": "Matched close-to-close", "daytime": "Daytime", "overnight": "Overnight"}


def read_prices(path):
    """Accept normalized columns or the corresponding CRSP CIZ names."""
    if path.suffix.lower() == ".csv":
        prices = pd.read_csv(path)
    elif path.suffix.lower() == ".parquet":
        prices = pd.read_parquet(path)
    else:
        raise ValueError("Daily prices must be a .csv or .parquet file.")
    prices.columns = prices.columns.str.strip().str.lower()
    prices = prices.rename(columns={"permno": "id", "dlycaldt": "date", "dlyopen": "open", "dlyclose": "close", "dlyret": "ret"})
    if not prices.columns.is_unique or not {"id", "date", "open", "close"}.issubset(prices):
        raise ValueError("Required columns are PERMNO, DlyCalDt, DlyOpen and DlyClose. DlyRet is optional.")
    prices = prices[["id", "date", "open", "close"] + (["ret"] if "ret" in prices else [])].copy()
    prices["id"] = pd.to_numeric(prices.id, errors="raise").astype("int64")
    dates = prices.date.astype(str) if pd.api.types.is_integer_dtype(prices.date) else prices.date
    prices["date"] = pd.to_datetime(dates).dt.normalize()
    for col in ["open", "close"] + (["ret"] if "ret" in prices else []):
        prices[col] = pd.to_numeric(prices[col], errors="coerce")
    if prices.duplicated(["id", "date"]).any() or prices.date.isna().any():
        raise ValueError("Opening/closing prices require unique, valid (PERMNO, date) keys.")
    return prices.loc[prices.date.between(EARLIEST_PRICE, LATEST_PRICE)]


def monthly_signals(daily, lookback=WINDOW):
    """Compound common valid days first, then use eleven months ending one month before formation."""
    total_ok = np.isfinite(daily.ret) & daily.ret.ge(-1)
    total = daily.loc[total_ok].copy()
    total["month"] = total.date.dt.to_period("M")
    expected_days = total.groupby(["id", "month"]).size()
    columns = ["close_to_close"]
    if {"open", "close"}.issubset(total):
        columns += ["daytime", "overnight"]
        valid_prices = np.isfinite(total.open) & np.isfinite(total.close) & total.open.gt(0) & total.close.gt(0)
        total = total.loc[valid_prices].copy()
        total["daytime"] = total.close / total.open
        total["overnight"] = (1 + total.ret) / total.daytime
    total["close_to_close"] = 1 + total.ret
    grouped = total.groupby(["id", "month"])
    valid_days = grouped.size()
    count_quality = valid_days.ge(MIN_SESSIONS) & valid_days.div(expected_days.reindex(valid_days.index)).ge(MIN_DAILY_COVERAGE)
    monthly = grouped[columns].prod().loc[count_quality]
    if monthly.empty:
        raise ValueError("No stock-months meet the daily coverage requirements.")
    if len(columns) == 3:
        np.testing.assert_allclose(monthly.daytime * monthly.overnight, monthly.close_to_close, rtol=1e-11, atol=1e-12)

    months = pd.period_range(EARLIEST_PRICE, FORMATION_END, freq="M")
    compounded = []
    for col in columns:
        lagged = monthly[col].unstack("id").reindex(months).shift(1)
        positive = np.log(lagged.mask(lagged.le(0), 1.0))
        gross = np.exp(positive.rolling(lookback, min_periods=lookback).sum())
        # A real -100% daily return contributes a zero gross factor, while a missing month breaks the window.
        gross = gross.mask(lagged.eq(0).rolling(lookback, min_periods=lookback).sum().gt(0) & gross.notna(), 0.0)
        compounded.append(gross.stack(future_stack=True).dropna().sub(1).rename(col))
    signals = pd.concat(compounded, axis=1).rename_axis(index=["month", "id"]).reset_index()
    signals["eom"] = signals.pop("month").dt.to_timestamp(how="end").dt.normalize()
    if len(columns) == 3:
        if signals[columns].isna().any().any():
            raise ValueError("The three momentum components have different coverage.")
        np.testing.assert_allclose((1 + signals.daytime) * (1 + signals.overnight), 1 + signals.close_to_close, rtol=1e-10, atol=1e-12)
    return signals, int(len(total)), int(expected_days.sum())


def coverage_table(panel, signal_columns):
    covered = panel[signal_columns].notna().all(axis=1)
    held = panel.in_universe
    counts = panel.assign(covered=covered, held_covered=held & covered).groupby("eom").agg(
        regional_rows=("id", "size"), regional_covered=("covered", "sum"),
        held_rows=("in_universe", "sum"), held_covered=("held_covered", "sum"),
    )
    counts["holding_return_month"] = counts.index + pd.offsets.MonthEnd(1)
    counts["held_coverage"] = counts.held_covered / counts.held_rows.where(counts.held_rows.gt(0))
    return counts


def prepare_signals(price_path, output, cfg):
    panel_path = cfg.paths.processed / "panel.parquet"
    dates = [("eom", ">=", FORMATION_START), ("eom", "<=", FORMATION_END)]
    base_panel = pd.read_parquet(panel_path, columns=["id", "eom", "in_universe", FEATURE], filters=dates)
    cached_daily = pd.read_parquet(DAILY_RETURNS, columns=["id", "date", "ret"],
        filters=[("date", ">=", EARLIEST_PRICE), ("date", "<=", LATEST_PRICE)])
    if cached_daily.duplicated(["id", "date"]).any():
        raise ValueError("Cached CRSP daily returns contain duplicate PERMNO/date keys.")
    daily = cached_daily
    if price_path is not None:
        prices = read_prices(price_path)
        if "ret" in prices:
            # A broader CRSP export can preserve the regional ranking support more closely.
            keys = ["id", "date"]
            shared = prices.merge(cached_daily, on=keys, suffixes=("_new", "_cache"))
            comparable = shared.dropna(subset=["ret_new", "ret_cache"])
            if comparable.empty or (abs(comparable.ret_new - comparable.ret_cache) <= 1e-5).mean() < 0.99:
                raise ValueError("The supplied total returns do not reconcile with the cached CRSP returns.")
            daily = cached_daily.merge(prices, on=keys, how="outer", suffixes=("_cached", ""), validate="one_to_one")
            daily["ret"] = daily.ret.fillna(daily.pop("ret_cached"))
        else:
            daily = daily.merge(prices, on=["id", "date"], how="left", validate="one_to_one")
    signals, matched_days, available_days = monthly_signals(daily)
    matched = base_panel.merge(signals, on=["id", "eom"], how="left", validate="one_to_one")
    columns = list(VARIANTS) if price_path is not None else ["close_to_close"]
    coverage = coverage_table(matched, columns)
    prefix = "matched" if price_path is not None else "cached_close_to_close"
    coverage.to_csv(output / f"{prefix}_coverage.csv")
    check = matched.loc[matched.in_universe].dropna(subset=["close_to_close", FEATURE])
    ranks = check.groupby("eom")[[FEATURE, "close_to_close"]].rank(method="average")
    rank_corr = float(ranks[FEATURE].corr(ranks.close_to_close))
    audit = dict(price_input=str(price_path) if price_path else None, price_sha256=digest(price_path) if price_path else None,
                 matched_daily_observations=matched_days, available_daily_observations=available_days,
                 original_jkp_vs_rebuilt_close_to_close_estimated_within_month_rank_correlation=rank_corr,
                 original_jkp_vs_rebuilt_close_to_close_held_rows=len(check),
                 held_stock_month_coverage=float(coverage.held_covered.sum() / coverage.held_rows.sum()),
                 regional_stock_month_coverage=float(coverage.regional_covered.sum() / coverage.regional_rows.sum()))
    write_json(output / f"{prefix}_data_audit.json", audit)
    if price_path is None:
        return None, audit
    if coverage.held_rows.gt(0).any() and coverage.held_coverage.dropna().lt(MIN_DAILY_COVERAGE).any():
        raise ValueError("Matched momentum coverage is below 90% for at least one held month. See matched_coverage.csv.")
    # Rank all arms on the same observed stock-months, before trimming to ever-held portfolio names.
    matched[columns] = rank_features(matched, columns, cfg.features.percentile_rank, cfg.features.impute_value)
    return matched.set_index(["id", "eom"])[columns], audit


def annual_alpha(x, y):
    xc = x - x.mean(axis=-1, keepdims=True)
    yc = y - y.mean(axis=-1, keepdims=True)
    beta = (xc * yc).sum(axis=-1) / (xc * xc).sum(axis=-1)
    return 12 * (y.mean(axis=-1) - beta * x.mean(axis=-1)), beta


def report(books, market, rule, output, *, comparator="Matched close-to-close"):
    monthly = pd.DataFrame(index=pd.DatetimeIndex(market.eom_ret, name="eom_ret"))
    expected = pd.date_range(rule["test_start"], rule["test_end"], freq="ME")
    if not monthly.index.equals(expected):
        raise ValueError("Market dates do not match the declared test calendar.")
    benchmark = (market.r - market.tc).to_numpy()
    n = len(benchmark)
    block = rule["p_test_block_months"]
    rng = np.random.default_rng(rule["p_test_seed"])
    starts = rng.integers(0, n, (rule["p_test_reps"], (n + block - 1) // block))
    indices = ((starts[:, :, None] + np.arange(block)) % n).reshape(len(starts), -1)[:, :n]
    ctrl = books[comparator]
    control_net = (ctrl.r - ctrl.tc).to_numpy()
    control_alpha, _ = annual_alpha(benchmark, control_net)
    ctrl_alpha, _ = annual_alpha(benchmark[indices], control_net[indices])
    rows = []
    for name, book in {**books, "Market": market}.items():
        if not pd.DatetimeIndex(book.eom_ret).equals(expected):
            raise ValueError(f"Unexpected test calendar for {name}")
        net = (book.r - book.tc).to_numpy()
        monthly[name] = net
        alpha, beta = annual_alpha(benchmark, net)
        resampled, _ = annual_alpha(benchmark[indices], net[indices])
        delta = (resampled - ctrl_alpha) * 10000
        lower, upper = np.quantile(delta, [0.025, 0.975])
        rows.append(dict(strategy=name, annual_net_alpha_bp=float(alpha * 10000), net_market_beta=float(beta),
            annual_net_excess_return_pct=1200 * net.mean(), annual_net_active_bp=120000 * (net - benchmark).mean(),
            realized_net_te_pct=np.sqrt(12) * 100 * (net - benchmark).std(ddof=1),
            annual_cost_bp=120000 * book.tc.mean(), avg_monthly_turnover_pct=100 * book.turnover.mean(),
            delta_alpha_vs_matched_control_bp=float((alpha - control_alpha) * 10000),
            delta_alpha_ci95_low_bp=float(lower), delta_alpha_ci95_high_bp=float(upper)))
    result = pd.DataFrame(rows)
    if comparator != "Matched close-to-close":
        result = result.rename(columns={"delta_alpha_vs_matched_control_bp": "delta_alpha_vs_iteration_3_bp"})
    result.to_csv(output / "performance.csv", index=False)
    monthly.to_csv(output / "monthly_net_excess_returns.csv")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prices", type=Path, default=DEFAULT_PRICES)
    parser.add_argument("--diagnose-only", action="store_true", help="Verify the eleven-month timing with cached total returns.")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    cfg = load_config(config_path("us_large"))
    if args.diagnose_only or not args.prices.is_file():
        _, audit = prepare_signals(None, OUTPUT, cfg)
        print(json.dumps(audit, indent=2))
        if args.diagnose_only:
            return 0
        print(f"Missing {args.prices}. Provide daily CRSP PERMNO, date, opening and closing prices.")
        return 2

    ranks, audit = prepare_signals(args.prices, OUTPUT, cfg)
    rule = json.loads(PROTOCOL.read_text())
    engine = ExperimentEngine()
    state_path = ROOT / "outputs/iteration_4/us_large/decision.json"
    state = json.loads(state_path.read_text())["candidate_state"]
    panel = engine.panel_for(state, OUTPUT)
    keys = pd.MultiIndex.from_frame(panel[["id", "eom"]])
    in_scope = panel.eom.between(FORMATION_START, FORMATION_END)
    baseline_path = ROOT / "outputs/iteration_4.3/us_large/pf.parquet"
    market_path = ROOT / "outputs/base/overall analysis/market_references/us_large/pf.parquet"
    baseline = pd.read_parquet(baseline_path).sort_values("eom_ret")
    market = pd.read_parquet(market_path).sort_values("eom_ret")
    if "type" in market:
        market = market.loc[market.type.eq("Market")]
    inputs = dict(parent_source=source_key(engine, rule), data=digest(DAILY_RETURNS), prices=audit["price_sha256"],
                  experiment_code=digest(Path(__file__)), parent_state=digest(state_path), baseline=digest(baseline_path),
                  market=digest(market_path))
    books = {"Iteration 3": baseline}
    for variant, label in VARIANTS.items():
        folder = OUTPUT / variant
        replacement = ranks[variant].reindex(keys[in_scope])
        if replacement.isna().any():
            raise ValueError("The replacement rank is not defined for the original formation panel.")
        augmented = panel.copy()
        augmented.loc[in_scope, FEATURE] = replacement.to_numpy()
        key = hashlib.sha256(json.dumps({**inputs, "variant": variant}, sort_keys=True).encode()).hexdigest()
        _, fit_cfg, inp, _, fits, catalog, flows = candidate_cache(
            engine, rule, "full", key, cache_root=folder, panel_override=augmented, archive_orders=False)
        chosen, selection = select_executed(flows, catalog, rule, stable=True)
        if not (chosen.eom_ret.dt.year < chosen.year).all():
            raise ValueError("Candidate selection must precede its forecast year.")
        pf = execute_policy(engine, fit_cfg, inp, inp.eval_dates, fits, chosen, folder)
        verify_accounting(folder, inp.panel, engine.wealth)
        selection.to_csv(folder / "selection_audit.csv", index=False)
        books[label] = pf.sort_values("eom_ret")
        del fits, flows, inp, augmented
    result = report(books, market, rule, OUTPUT)
    write_json(OUTPUT / "completion.json", dict(status="PASS", inputs=inputs, test_months=len(market),
        variants=list(VARIANTS), paired_comparator="Matched close-to-close", historical_comparison=True))
    print(result.to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
