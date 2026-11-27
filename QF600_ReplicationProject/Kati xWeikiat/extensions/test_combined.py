"""Check the transported selector and accounting against the Wee Kiat engine."""
from pathlib import Path
from types import SimpleNamespace
import dataclasses
import sys
import os
ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'extensions'),str(ROOT/'tests')]
import numpy as np
import pandas as pd
import pytest
from kati_methods import utility, bootstrap_utility, select_executed, replay_candidates
from jkmp.portfolio.portfolio_ml import pfml_weights
from jkmp.portfolio.recursion import month_inputs
from jkmp.portfolio.accounting import portfolio_returns
from report import paired_support


def test_no_future_returns_enter_annual_selection():
    rng=np.random.default_rng(91)
    dates=pd.date_range('1971-01-31','1985-12-31',freq='ME')
    cat=pd.DataFrame(dict(cid=[0,1,2],tag=['g1']*3,g=[.1]*3,p=[8,16,32],l_no=[0,1,2],l=[10.,1.,0.],h=[np.inf]*3))
    flows=pd.concat([pd.DataFrame(dict(cid=c,eom_ret=dates,active_gross=rng.normal(0,.002,len(dates)),
        active_net=rng.normal(.0002,.002,len(dates)))) for c in cat.cid])
    rule=dict(gamma_te=100.,bootstrap_reps=100,bootstrap_block_months=6,bootstrap_seed=91)
    altered=flows.copy();altered.loc[altered.eom_ret.gt('1980-12-31'),['active_gross','active_net']]=1e8
    for stable in (False,True):
        a,aa=select_executed(flows,cat,rule,stable,max_year=1981)
        b,bb=select_executed(altered,cat,rule,stable,max_year=1981)
        pd.testing.assert_frame_equal(a,b);pd.testing.assert_frame_equal(aa,bb)


def test_variance_and_bootstrap_equations():
    x=np.array([.01,-.02,.004,.007,-.003,.012]);z=x-.0001;gamma=50.
    assert utility(x,z,gamma)==pytest.approx(12*(z.mean()-.5*gamma*x.var(ddof=1)))
    rule=dict(bootstrap_reps=100,bootstrap_block_months=3,bootstrap_seed=91)
    starts=np.random.default_rng(91+1980).integers(0,len(x),size=(100,2))
    scores=[]
    for row in starts:
        ix=[(int(s)+j)%len(x) for s in row for j in range(3)]
        scores.append(12*(z[ix].mean()-.5*gamma*x[ix].var(ddof=1)))
    assert bootstrap_utility(x,z,gamma,rule,1980)==pytest.approx(np.std(scores,ddof=1))


def test_one_se_prefers_fewer_features_then_stronger_ridge():
    dates=pd.date_range('1971-01-31','1980-12-31',freq='ME')
    x=np.random.default_rng(3).normal(0,.002,len(dates))
    cat=pd.DataFrame(dict(cid=[0,1,2],tag=['g1']*3,g=[.1]*3,p=[8,8,32],l_no=[0,1,2],l=[10.,20.,100.],h=[np.inf]*3))
    flows=pd.concat([pd.DataFrame(dict(cid=c,eom_ret=dates,active_gross=x,active_net=x-.0001)) for c in cat.cid])
    rule=dict(gamma_te=100.,bootstrap_reps=100,bootstrap_block_months=6,bootstrap_seed=91)
    chosen,audit=select_executed(flows,cat,rule,True,max_year=1981)
    assert chosen.cid.eq(1).all() and audit.eligible_count.eq(3).all()


@pytest.mark.parametrize('charge_exits',[True,False])
def test_replay_matches_original_base_scalar_execution(tmp_path,charge_exits):
    from test_portfolio_ml import _weights_setup
    panel,wealth,cov,rf,_=_weights_setup(1e9)
    panel['eom']=panel.eom-pd.offsets.MonthEnd(2);wealth['eom']=wealth.eom-pd.offsets.MonthEnd(2)
    cov={d-pd.offsets.MonthEnd(2):dataclasses.replace(v,eom=d-pd.offsets.MonthEnd(2)) for d,v in cov.items()}
    rf.index=rf.index-pd.offsets.MonthEnd(2);dates=pd.DatetimeIndex(sorted(cov))
    panel.loc[panel.id.eq(3)&panel.eom.ge(dates[2]),'in_universe']=False
    signals={d:(g.id.to_numpy(),np.column_stack([np.sin(g.id+d.month),np.cos(g.id-d.month)]))
        for d,g in panel.loc[panel.in_universe].groupby('eom',sort=True)}
    coefs={2019:{2:np.array([[.03,.02],[-.01,.04]])},2020:{2:np.array([[-.04,.01],[.02,-.03]])}}
    result=SimpleNamespace(signals=signals,coefs=coefs,tag='toy',meta={'use_rff':False},columns=['x','y'])
    cat=pd.DataFrame(dict(cid=[0,1],p=[2,2]))
    cfg=SimpleNamespace(investor=SimpleNamespace(mu=.007,m_iterations=10),portfolio=SimpleNamespace(charge_exit_tc=charge_exits))
    vec=replay_candidates(panel,wealth,cov,rf,dates,result,cat,cfg,100.,tmp_path)
    for cid in (0,1):
        aims=pd.concat([pd.DataFrame(dict(id=ids,eom=d,w_aim=S@coefs[(d+pd.offsets.MonthEnd(1)).year][2][:,cid]))
            for d,(ids,S) in signals.items()])
        w=pfml_weights(month_inputs(panel,wealth,cov,dates,mu_col=None),aims,panel,wealth,rf,
            gamma=100.,mu=.007,iterations=10,charge_exit_tc=charge_exits,benchmark_relative=True)
        actual=portfolio_returns(w,panel,wealth).sort_values('eom_ret')
        expected=vec.loc[vec.cid.eq(cid)].sort_values('eom_ret')
        cols=['r','tc','turnover','inv','shorting']
        np.testing.assert_allclose(expected[cols],actual[cols],rtol=1e-10,atol=1e-12)


def test_identical_portfolios_cannot_manufacture_bootstrap_evidence():
    frame=pd.DataFrame(dict(eom_ret=pd.date_range('1981-01-31',periods=12,freq='ME'),
                           r=np.linspace(-.01,.02,12),tc=.001))
    assert paired_support(frame,frame)['probability'] is None
