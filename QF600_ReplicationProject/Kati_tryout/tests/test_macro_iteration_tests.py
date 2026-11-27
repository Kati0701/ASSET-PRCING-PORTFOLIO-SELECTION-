"""Check event units, paper-risk conventions and saved macro report consistency."""
import numpy as np
import pandas as pd
import pytest
from macro_iteration_tests import event_metrics,conditional_metrics,additive_dd,OUT


def test_single_month_event_is_a_total_not_an_annualised_return():
    f=pd.DataFrame(dict(eom_ret=[pd.Timestamp('2023-03-31')],r=[.05],tc=[.001],
                        market_net=[.04],market_gross=[.041]))
    row=event_metrics(f)
    assert row['n']==1
    assert row['net_total']==pytest.approx(.049)
    assert row['active_net_total']==pytest.approx(.009)
    assert row['cost_total']==pytest.approx(.001)


def test_conditional_summary_uses_sample_gross_risk():
    r=np.array([-.04,.02,.03,.01]);tc=np.array([.001,.004,.002,.001])
    f=pd.DataFrame(dict(r=r,tc=tc,market_net=r/2,market_gross=r/2))
    row=conditional_metrics(f,10.)
    assert row['net_return_annual']==pytest.approx(12*np.mean(r-tc))
    assert row['utility_annual']==pytest.approx(12*(np.mean(r-tc)-5*np.var(r,ddof=1)))
    assert row['net_sharpe']==pytest.approx(np.sqrt(12)*np.mean(r-tc)/np.std(r,ddof=1))


def test_additive_drawdown_includes_initial_zero():
    assert additive_dd([-.03,.01,-.02])==pytest.approx(-.04)


def test_saved_report_calendars_counts_and_recost_identities():
    if not (OUT/'monthly_diagnostics.csv').exists():pytest.skip('Generate macro report first')
    m=pd.read_csv(OUT/'monthly_diagnostics.csv',parse_dates=['eom','eom_ret'])
    counts=pd.read_csv(OUT/'regime_sample_counts.csv')
    costs=pd.read_csv(OUT/'vix_recost_results.csv')
    assert len(m)==4*72
    assert counts.groupby('dimension').n.sum().eq(72).all()
    assert counts.loc[counts.regime.eq('recession'),'n'].iloc[0]==2
    assert m.eom.add(pd.offsets.MonthEnd(1)).equals(m.eom_ret)
    np.testing.assert_allclose(m.tc_vix,m.tc*m.vix_scale,atol=1e-12)
    np.testing.assert_allclose(costs.vix_utility_annual-costs.utility_annual,
                               -costs.delta_cost_annual,atol=1e-12)
    for strategy,d in m.groupby('strategy'):
        assert d.vix_scale.mean()==pytest.approx(1.)
    assert pd.read_csv(OUT/'event_results.csv').groupby('event').strategy.nunique().eq(4).all()
