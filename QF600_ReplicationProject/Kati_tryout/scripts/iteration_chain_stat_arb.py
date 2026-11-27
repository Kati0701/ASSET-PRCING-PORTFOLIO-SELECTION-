"""Compare the three FF5 residual signals across Base and report Iterations 1–3."""

from __future__ import annotations

from dataclasses import replace
import json
import logging
from pathlib import Path

import numpy as np
import pandas as pd

from active_validation import PROTOCOL, execute_policy, select_executed
from day_night_momentum import annual_alpha
from iteration3_stat_arb import FEATURE, MARKET, OUTPUT as SIGNAL_EXPERIMENT, STATE, VARIANTS
from iteration_sequence import ExperimentEngine, default_state, digest, verify_accounting, write_json
from jkmp.portfolio.grids import _signal_kwargs, grid_inputs
from jkmp.portfolio.portfolio_ml import build_yearly_moments, load_yearly_moments, run_portfolio_ml, search_yearly, select_hypers
from workflow import MONTH, ROOT


OUTPUT = ROOT / "outputs/iteration_chain_stat_arb"
PARENTS = {
    "Base": ROOT / "outputs/base/us_large/portfolio_ml/rff",
    "Iteration 1": ROOT / "outputs/iteration_4/us_large",
    "Iteration 2": ROOT / "outputs/iteration_4.2/us_large",
    "Iteration 3": ROOT / "outputs/iteration_4.3/us_large",
}
ANCHOR_CONTROL = PARENTS["Iteration 2"] / "candidate_cache/full"
METHODS = {key: label.removeprefix("Iteration 3 + ") for key, label in VARIANTS.items()}
LOG = logging.getLogger(__name__)


def annual_dates(inputs):
    dates = inputs.pfml_dates
    aims = dates[(dates + MONTH).year > inputs.hp_years[0]]
    return dates, aims


def fit_base(engine, cfg, panel, folder, lag_supplement=None):
    cov = engine.covariance_for(panel)
    inp = grid_inputs(cfg, panel, engine.wealth, cov, engine.rf)
    dates, aims = annual_dates(inp)
    pm = cfg.portfolio_ml
    fits = {}
    for g in pm.rff_variance_grid:
        tag = f"rff_g{g:.4f}"
        moments = build_yearly_moments(inp.panel, engine.wealth, cov, engine.rf, dates, cfg.features.names,
            signal_dates=aims, gamma=cfg.investor.gamma, mu=cfg.investor.mu, lb=cfg.universe.lookback_months,
            iterations=cfg.investor.m_iterations, scale_by_vol=pm.scale_by_vol, add_constant=pm.add_constant,
            lag_supplement=lag_supplement, **_signal_kwargs(cfg, g))
        fits[tag] = search_yearly(moments, tag, pm.p_grid, cfg.ridge_grid.values, inp.hp_years, pm.half_life_years)
    result = run_portfolio_ml(fits, inp.panel, engine.wealth, cov, engine.rf, aims, inp.eval_dates,
        gamma=cfg.investor.gamma, mu=cfg.investor.mu, iterations=cfg.investor.m_iterations,
        charge_exit_tc=cfg.portfolio.charge_exit_tc, benchmark_relative=pm.benchmark_relative)
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("pf", "weights"):
        result[name].to_parquet(folder / f"{name}.parquet", index=False)
    result["chosen"].to_csv(folder / "chosen.csv", index=False)
    verify_accounting(folder, inp.panel, engine.wealth)
    return result["pf"]


def load_anchor(engine, cfg, panel, cache):
    """Restore the common candidate bank with fixed gamma and stock history."""
    cov = engine.covariance_for(panel)
    inp = grid_inputs(cfg, panel, engine.wealth, cov, engine.rf)
    pm = cfg.portfolio_ml
    manifest = json.loads((cache / "completion.json").read_text())
    for name, sha in manifest["hashes"].items():
        if digest(cache / name) != sha:
            raise ValueError(f"Saved candidate bank does not match its manifest: {cache / name}")
    fits = {}
    for g in pm.rff_variance_grid:
        tag = f"rff_g{g:.4f}"
        path = cache / f"{tag}_moments.npz"
        meta = json.loads(path.with_suffix(".json").read_text())
        if meta["signature"] != manifest["signature"] or meta["sha256"] != digest(path):
            raise ValueError(f"Cached moments do not match the tested variant: {path}")
        moments = load_yearly_moments(path)
        if tuple(moments.meta["features"]) != cfg.features.names or moments.meta["add_constant"]:
            raise ValueError(f"Wrong feature settings for {path}")
        fits[tag] = search_yearly(moments, tag, pm.p_grid, cfg.ridge_grid.values, inp.hp_years, pm.half_life_years)
    catalog = pd.read_csv(cache / "catalog.csv", float_precision="round_trip")
    flows = pd.read_parquet(cache / "candidate_flows.parquet")
    return inp, fits, catalog, flows


def replay_anchor(engine, cfg, rule, bank, folder, selector):
    inp, fits, catalog, flows = bank
    if selector == "proxy":
        validation = pd.concat([r.validation for r in fits.values()], ignore_index=True)
        chosen = select_hypers(validation)
    else:
        chosen, audit = select_executed(flows, catalog, rule, stable=selector == "one_se")
        folder.mkdir(parents=True, exist_ok=True)
        audit.to_csv(folder / "selection_audit.csv", index=False)
    if not (chosen.eom_ret.dt.year < chosen.year).all():
        raise ValueError("A selection used outcomes from its own forecast year.")
    pf = execute_policy(engine, cfg, inp, inp.eval_dates, fits, chosen, folder)
    verify_accounting(folder, inp.panel, engine.wealth)
    return pf


def ordered(frame):
    return frame.sort_values("eom_ret").reset_index(drop=True)


def check_control(stage, actual, reference):
    actual, reference = ordered(actual), ordered(reference)
    if not actual.eom_ret.equals(reference.eom_ret):
        raise ValueError(f"The {stage} control has a different return calendar.")
    columns = ["r", "tc", "turnover", "inv", "shorting"]
    error = (actual[columns] - reference[columns]).abs().max()
    np.testing.assert_allclose(actual[columns], reference[columns], rtol=1e-9, atol=1e-11, err_msg=f"{stage} control")
    return error.to_dict()


def check_membership(folder, reference):
    stock = pd.read_parquet(folder / "weights.parquet")
    members = pd.MultiIndex.from_frame(stock.loc[~stock.exit, ["eom", "id"]]).sort_values()
    if not members.equals(reference):
        raise ValueError(f"Changed portfolio stock-months in {folder}")


def signal_ranks(engine):
    manifest = json.loads((SIGNAL_EXPERIMENT / "completion.json").read_text())
    path = SIGNAL_EXPERIMENT / "stat_arb_scores.parquet"
    if manifest["status"] != "PASS" or manifest["inputs"]["scores"] != digest(path):
        raise ValueError("The saved Iteration 3 signals do not match the verified experiment.")
    observed = pd.read_parquet(path, columns=["id", "eom", *METHODS])
    keys = pd.read_parquet(engine.cfg.paths.processed / "panel.parquet", columns=["id", "eom"],
        filters=[("eom", ">=", pd.Timestamp("2005-01-31")), ("eom", "<=", pd.Timestamp("2025-11-30"))])
    keyed = keys.merge(observed, on=["id", "eom"], how="left", validate="one_to_one").set_index(["id", "eom"])
    ranked = keyed.groupby(level="eom").rank(method="average", pct=True).fillna(0.5)
    ranked["ou_threshold"] = keyed.ou_threshold.map({-1.0: 0.0, 0.0: 0.5, 1.0: 1.0}).fillna(0.5)
    return ranked, manifest["inputs"]["scores"]


def comparison(books, rule, market):
    dates = pd.date_range(rule["test_start"], rule["test_end"], freq="ME")
    market = ordered(market)
    np.testing.assert_array_equal(market.eom_ret, dates)
    benchmark = (market.r - market.tc).to_numpy()
    size = len(benchmark)
    block = rule["p_test_block_months"]
    rng = np.random.default_rng(rule["p_test_seed"])
    starts = rng.integers(0, size, (rule["p_test_reps"], (size + block - 1) // block))
    indices = ((starts[:, :, None] + np.arange(block)) % size).reshape(len(starts), -1)[:, :size]
    metrics, monthly = [], []
    for stage, variants in books.items():
        base = ordered(variants["Unchanged"])
        net_base = (base.r - base.tc).to_numpy()
        parent_alpha, _ = annual_alpha(benchmark, net_base)
        base_boot, _ = annual_alpha(benchmark[indices], net_base[indices])
        for method, frame in variants.items():
            book = ordered(frame)
            np.testing.assert_array_equal(book.eom_ret, dates)
            net = (book.r - book.tc).to_numpy()
            active = net - benchmark
            alpha, beta = annual_alpha(benchmark, net)
            boot_alpha, _ = annual_alpha(benchmark[indices], net[indices])
            lo, hi = np.quantile(10000 * (boot_alpha - base_boot), (0.025, 0.975))
            metrics.append(dict(stage=stage, method=method, annual_net_alpha_bp=10000 * alpha,
                alpha_change_vs_own_parent_bp=10000 * (alpha - parent_alpha), change_ci95_low_bp=lo, change_ci95_high_bp=hi,
                market_beta=beta, annual_net_excess_return_pct=1200 * net.mean(), annual_net_active_bp=120000 * active.mean(),
                realized_net_te_pct=100 * np.sqrt(12) * active.std(ddof=1), annual_cost_bp=120000 * book.tc.mean(),
                avg_monthly_turnover_pct=100 * book.turnover.mean()))
            monthly.append(book.assign(stage=stage, method=method, net_excess=net, market_net_excess=benchmark))
    return pd.DataFrame(metrics), pd.concat(monthly, ignore_index=True)


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    engine = ExperimentEngine()
    cfg_base = engine.cfg
    rule = json.loads(PROTOCOL.read_text())
    base_state = default_state(cfg_base)
    anchor_state = json.loads(STATE.read_text())["candidate_state"]
    pm_anchor = replace(cfg_base.portfolio_ml, benchmark_relative=True, add_constant=False, half_life_years=(None,))
    cfg_anchor = replace(cfg_base, portfolio_ml=pm_anchor)
    panel_base = engine.panel_for(base_state, OUTPUT)
    panel_anchor = engine.panel_for(anchor_state, OUTPUT)
    arch_features = replace(cfg_base.features, themes={**cfg_base.features.themes, "stat_arb_experiment": (FEATURE,)})
    cfg_base_aug = replace(cfg_base, features=arch_features)
    cfg_anchor_aug = replace(cfg_anchor, features=arch_features)
    assert arch_features.names[:-1] == cfg_base.features.names
    ranks, score_hash = signal_ranks(engine)
    books = {name: {"Unchanged": ordered(pd.read_parquet(path / "pf.parquet"))} for name, path in PARENTS.items()}
    reference_members = {}
    for stage, path in PARENTS.items():
        w = pd.read_parquet(path / "weights.parquet")
        reference_members[stage] = pd.MultiIndex.from_frame(w.loc[~w.exit, ["eom", "id"]]).sort_values()

    control = OUTPUT / "control_replays"
    LOG.info("Replaying the unmodified Base and the two original anchored selectors")
    checks = {"Base": check_control("Base", fit_base(engine, cfg_base, panel_base, control / "base"), books["Base"]["Unchanged"])}
    bank = load_anchor(engine, cfg_anchor, panel_anchor, ANCHOR_CONTROL)
    for stage, selector in (("Iteration 1", "proxy"), ("Iteration 2", "executed")):
        folder = control / selector
        checks[stage] = check_control(stage, replay_anchor(engine, cfg_anchor, rule, bank, folder, selector), books[stage]["Unchanged"])
        check_membership(folder, reference_members[stage])
    del bank
    check_membership(control / "base", reference_members["Base"])
    write_json(OUTPUT / "control_parity.json", checks)

    base_keys = pd.MultiIndex.from_frame(panel_base[["id", "eom"]])
    anchor_keys = pd.MultiIndex.from_frame(panel_anchor[["id", "eom"]])
    for variant, method in METHODS.items():
        LOG.info("Testing %s in Base and the earlier anchored stages", method)
        previous = SIGNAL_EXPERIMENT / variant
        lag_supplement = previous / "lag_signals.parquet"
        current = OUTPUT / variant
        base = panel_base.assign(**{FEATURE: ranks[variant].reindex(base_keys).fillna(0.5).to_numpy()})
        anchor = panel_anchor.assign(**{FEATURE: ranks[variant].reindex(anchor_keys).fillna(0.5).to_numpy()})
        folder = current / "base"
        books["Base"][method] = fit_base(engine, cfg_base_aug, base, folder, lag_supplement)
        check_membership(folder, reference_members["Base"])
        bank = load_anchor(engine, cfg_anchor_aug, anchor, previous / "candidate_cache/full")
        for stage, selector in (("Iteration 1", "proxy"), ("Iteration 2", "executed")):
            folder = current / selector
            books[stage][method] = replay_anchor(engine, cfg_anchor_aug, rule, bank, folder, selector)
            check_membership(folder, reference_members[stage])
        folder = current / "one_se_check"
        saved = pd.read_parquet(previous / "pf.parquet")
        checks[f"Iteration 3 + {method}"] = check_control("Iteration 3",
            replay_anchor(engine, cfg_anchor_aug, rule, bank, folder, "one_se"), saved)
        check_membership(folder, reference_members["Iteration 3"])
        books["Iteration 3"][method] = saved
        del bank

    market = pd.read_parquet(MARKET)
    if "type" in market:
        market = market.loc[market.type.eq("Market")]
    metrics, monthly = comparison(books, rule, market)
    metrics.to_csv(OUTPUT / "performance.csv", index=False)
    monthly.to_parquet(OUTPUT / "monthly_returns.parquet", index=False)
    write_json(OUTPUT / "control_parity.json", checks)
    write_json(OUTPUT / "completion.json", dict(status="PASS", test_months=len(market), saved_signal_hash=score_hash,
        input_count=51, variants=list(METHODS.values()), original_stock_months={k: len(v) for k, v in reference_members.items()},
        anchored_gamma=rule["gamma_te"], base_gamma=cfg_base.investor.gamma, parity=checks))
    print(metrics.to_string(index=False))


if __name__ == "__main__":
    main()
