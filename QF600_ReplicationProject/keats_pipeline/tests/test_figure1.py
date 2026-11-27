import numpy as np
import pandas as pd
import pytest
from types import SimpleNamespace

from figure1 import frictionless_reference,validate_pf,point_signature,OUT
from jkmp.portfolio.trading_speed import trading_speed
from run_all import plan
from workflow import UNIVERSES


def test_zero_cost_speed_is_exact_limit_and_rejects_negative_wealth():
    sigma=np.array([[.01,.001],[.001,.02]]);lam=np.array([1e-10,2e-10])
    assert np.array_equal(trading_speed(sigma,lam,0,10,.001,.007),np.zeros_like(sigma))
    tiny=trading_speed(sigma,lam,1e-6,10,.001,.007)
    np.testing.assert_allclose(tiny,0,atol=1e-12)
    with pytest.raises(ValueError,match='nonnegative'):trading_speed(sigma,lam,-1,10,0,0)


def test_frictionless_reference_satisfies_constraints_and_uses_forward_returns():
    dates=pd.date_range('2020-01-31',periods=3,freq='ME')
    sigma=np.array([[.01,.001],[.001,.02]])
    class Cov:
        def full(self,ids):return sigma
    panel=pd.concat([pd.DataFrame(dict(eom=d,id=[1,2],in_universe=True,pred_ld1=[.01,.02],ret_ld1=[.03+.001*i,-.01+.001*i])) for i,d in enumerate(dates)])
    inp=SimpleNamespace(panel=panel,eval_dates=dates,cov={d:Cov() for d in dates})
    cfg=SimpleNamespace(investor=SimpleNamespace(gamma=10))
    monthly,summary,constraints=frictionless_reference(inp,cfg)
    np.testing.assert_allclose(constraints.weight_sum,1,atol=1e-12)
    np.testing.assert_allclose(constraints.predicted_return,constraints.target_monthly,atol=1e-12)
    # With two assets and full investment, these two constraints uniquely fix
    # w1=2-k/.01 and w2=k/.01-1, independent of the implementation's solve.
    step=monthly.eom.map({d:.001*i for i,d in enumerate(dates)})
    expected=(2-monthly.target_monthly/.01)*.03+(monthly.target_monthly/.01-1)*(-.01)+step
    np.testing.assert_allclose(monthly.r,expected,atol=1e-11)
    assert monthly.tc.eq(0).all()


def test_frontier_validation_does_not_fill_or_drop_months():
    cfg=SimpleNamespace(dates=SimpleNamespace(test_start=pd.Timestamp('2020-01-31'),test_end=pd.Timestamp('2020-12-31')))
    dates=pd.date_range(cfg.dates.test_start,cfg.dates.test_end,freq='ME')
    data=pd.DataFrame(dict(type='Portfolio-ML',eom_ret=dates,r=.01,tc=.001,turnover=.1,inv=1,shorting=0))
    validate_pf(data,cfg,'Portfolio-ML')
    with pytest.raises(ValueError,match='calendar'):validate_pf(data.iloc[:-1],cfg,'Portfolio-ML')
    bad=data.copy();bad.loc[0,'r']=np.nan
    with pytest.raises(ValueError,match='Nonfinite'):validate_pf(bad,cfg,'Portfolio-ML')


def test_risk_wealth_and_input_changes_invalidate_frontier_cache():
    key=point_signature('source-a',10,1e10)
    assert len({key,point_signature('source-b',10,1e10),point_signature('source-a',5,1e10),point_signature('source-a',10,1e9)})==4


def test_nearly_constant_forecasts_do_not_produce_a_fake_reference():
    date=pd.Timestamp('2020-01-31')
    class Cov:
        def full(self,ids):return np.eye(2)*.01
    panel=pd.DataFrame(dict(eom=date,id=[1,2],in_universe=True,pred_ld1=[.01,.01+1e-14],ret_ld1=[.03,-.01]))
    inp=SimpleNamespace(panel=panel,eval_dates=[date],cov={date:Cov()})
    with pytest.raises(ValueError,match='nearly constant'):
        frictionless_reference(inp,SimpleNamespace(investor=SimpleNamespace(gamma=10)))


def test_full_runner_includes_frontier_and_base_does_not_train_iterations():
    base=next(j for j in plan(UNIVERSES,'full','base') if j.stage=='figure1')
    assert base.universe=='all' and '--include-iterations' not in base.extra
    full=next(j for j in plan(UNIVERSES,'full','all') if j.stage=='figure1')
    assert '--include-iterations' in full.extra
    assert 'us_large.final_comparison' in full.dependencies
    assert not any(j.stage=='figure1' for j in plan(UNIVERSES,'core','all'))
