from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from comparison_analysis import (ROOT, BASE_PF, STATIC, MARKET, base_sources,
    iteration_source, load_sources, market_dir, relative_metrics)
from run_all import plan
from workflow import UNIVERSES


def test_iterations_scheduled_only_for_us_high_cap_with_all_base_models_retained():
    jobs=plan(UNIVERSES,"full","all")
    for universe in UNIVERSES:
        assert {"05","07","market"} <= {j.stage for j in jobs if j.universe==universe and j.variant=="base"}
    assert {j.universe for j in jobs if j.variant!="base"}=={"us_large"}
    assert len([j for j in jobs if j.stage=="overall"])==6
    assert "us_large.final_comparison" in {j.name for j in jobs}
    assert not any(j.stage in ("05","06","07") and j.variant!="base" for j in jobs)


def test_iteration_comparisons_include_every_prior_version_but_no_future_version():
    from comparison_analysis import iteration_comparison_sources,ITERATIONS
    for number in (1,2,3):
        sources=iteration_comparison_sources(number)
        assert {r['strategy'] for r in sources}=={BASE_PF,STATIC,MARKET}|{ITERATIONS[i] for i in range(1,number+1)}
        assert all(r['universe']=='us_large' for r in sources)


def test_reporting_does_not_recreate_historical_iteration_markets():
    from organise_results import markets_for_group
    assert set(markets_for_group('base'))==set(UNIVERSES)
    for group in ('iteration_1','iteration_2','iteration_3'):
        assert markets_for_group(group)==('us_large',)


def test_direct_iteration_on_other_market_stops_before_computation():
    from run import run_stage
    with pytest.raises(ValueError,match="US high-cap"):
        run_stage("12","eu_large","iteration_1",["run"])
    assert not (ROOT/'outputs/iteration_1/eu_large').exists()


def test_iteration_three_uses_iteration_two_calibration_not_iteration_one():
    first,second,third=(iteration_source(i) for i in (1,2,3))
    assert second["gamma_te"]==third["gamma_te"]
    assert first["gamma_te"]!=second["gamma_te"]
    assert "iteration_3" in str(third["path"])


def test_market_reference_matches_existing_same_universe_saved_accounting():
    for universe in UNIVERSES:
        path=market_dir(universe)/"pf.parquet"
        if not path.exists():pytest.skip("Generate overall reports first")
        current=pd.read_parquet(path).sort_values("eom_ret")
        old_path=ROOT/f"outputs/iteration_1/{universe}/benchmarks/pf_test.parquet"
        if old_path.exists():
            old=pd.read_parquet(old_path).query("type=='Market'").sort_values("eom_ret")
            pd.testing.assert_frame_equal(current.reset_index(drop=True),old.reset_index(drop=True))
        else:
            weights=pd.read_parquet(market_dir(universe)/"weights.parquet")
            assert set(current.type)=={'Market'} and len(current)==72
            np.testing.assert_allclose(weights.groupby('eom').w.sum(),1,atol=1e-12)
            assert weights.w.ge(0).all()


def test_missing_or_duplicate_test_month_is_rejected(tmp_path):
    record=next(r for r in base_sources() if r["strategy"]==BASE_PF)
    original=pd.read_parquet(record["path"])
    local=tmp_path/"bad.parquet"
    from unittest.mock import patch
    for bad in (original.iloc[:-1],pd.concat([original,original.iloc[:1]])):
        bad.to_parquet(local)
        # Keep synthetic source inside ROOT so path provenance remains valid.
        with patch("comparison_analysis.pd.read_parquet",return_value=bad):
            with pytest.raises(ValueError,match="test months"):load_sources([record])


def test_market_relative_costs_are_net_against_net():
    dates=pd.date_range("2020-01-31",periods=12,freq="ME")
    b=pd.DataFrame(dict(strategy="Market",eom_ret=dates,r=np.arange(12)/1000,tc=.002))
    d=b.assign(strategy="Strategy",tc=.003)
    result=relative_metrics(d,b).iloc[0]
    assert result.active_gross_return==0
    assert result.active_net_return==pytest.approx(-.012)
    assert np.isnan(result.information_ratio_paper)
