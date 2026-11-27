"""Evidence pack for the economic interpretation slides, from saved portfolios."""
from pathlib import Path
import json
import hashlib
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/economic_analysis_slides'


def records(frame):
    frame=frame.replace([np.inf,-np.inf],np.nan).astype(object)
    return frame.where(pd.notna(frame),None).to_dict('records')


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    summary=ROOT/'outputs/iteration_4_substages_summary'
    perf=pd.read_csv(summary/'performance_comparison.csv')
    active=pd.read_csv(summary/'active_performance.csv')
    active=active[active.role.eq('Candidate')|active.strategy.eq('Iteration 4')].drop_duplicates('strategy')
    macro=ROOT/'outputs/macro_iterations_4_4.2_4.3'
    data=dict(performance=records(perf),active=records(active),
        events=records(pd.read_csv(macro/'event_results.csv')),
        regimes=records(pd.read_csv(macro/'regime_results.csv')),
        recost=records(pd.read_csv(macro/'vix_recost_results.csv')),
        counts=records(pd.read_csv(macro/'regime_sample_counts.csv')),
        choices={},decisions={},rationales={},monthly={},regression=[],decompositions=[])
    market=pd.read_parquet(ROOT/'outputs/base/overall analysis/market_references/us_large/pf.parquet').sort_values('eom_ret')
    market=market[market.type.eq('Market')].set_index('eom_ret')
    for stage in ('4','4.2','4.3'):
        folder=ROOT/f'outputs/iteration_{stage}/us_large'
        c=pd.read_csv(folder/'chosen.csv');data['choices'][stage]=records(c[c.year.between(2020,2025)])
        data['decisions'][stage]=json.loads((folder/'decision.json').read_text())
        pf=pd.read_parquet(folder/'pf.parquet').sort_values('eom_ret').set_index('eom_ret')
        assert pf.index.equals(market.index)
        r=pf.r.to_numpy();net=(pf.r-pf.tc).to_numpy();b=market.r.to_numpy()
        beta=np.cov(r,b,ddof=1)[0,1]/np.var(b,ddof=1)
        alpha=12*(np.mean(r)-beta*np.mean(b));corr=np.corrcoef(r,b)[0,1]
        an=net-(market.r-market.tc).to_numpy()
        annual=pd.Series(an,index=pf.index).groupby(pf.index.year).sum()
        data['regression'].append(dict(stage=stage,beta=float(beta),r_squared=float(corr*corr),
            annual_gross_alpha=float(alpha),positive_active_months=int((an>0).sum()),
            annual_net_active_by_year={str(k):float(v) for k,v in annual.items()}))
        data['monthly'][stage]=dict(dates=[str(d.date()) for d in pf.index],gross=list(r),net=list(net),
            cost=list(pf.tc),cumulative_active_bp=list(np.cumsum(an)*10000))
        if stage!='4':data['rationales'][stage]=json.loads((folder/'rationale/statistics.json').read_text())
    p=perf.set_index('strategy')
    for new,old in [('Iteration 4.2','Iteration 4'),('Iteration 4.3','Iteration 4.2')]:
        a,b=p.loc[new],p.loc[old]
        gross=(a.R-b.R)*10000;cost_saving=(b.TC-a.TC)*10000
        risk_penalty=cfg_gamma=10.
        dv=float(a.Vol*a.Vol-b.Vol*b.Vol)
        data['decompositions'].append(dict(candidate=new,reference=old,gross_change_bp=float(gross),
            cost_saving_bp=float(cost_saving),net_change_bp=float((a.R_TC-b.R_TC)*10000),
            utility_change_bp=float((a.Utility-b.Utility)*10000),
            risk_penalty_change_bp=float(.5*cfg_gamma*dv*10000),
            absolute_gamma_breakeven=float(2*(a.R_TC-b.R_TC)/dv) if dv!=0 else None))
    data['base_table']=records(pd.read_csv(ROOT/'outputs/base/us_large/table2_test.csv'))
    data['selection_audit']=records(pd.read_csv(ROOT/'outputs/iteration_4.3/us_large/selection_audit.csv'))
    data['macro_verification']=json.loads((macro/'verification.json').read_text())
    # Absolute variance = benchmark variance + active variance + 2 covariance.
    data['sources']=[str(p.relative_to(ROOT)) for p in [summary/'performance_comparison.csv',summary/'active_performance.csv',
        macro/'event_results.csv',macro/'regime_results.csv',macro/'vix_recost_results.csv']]
    (OUT/'evidence.json').write_text(json.dumps(data,indent=2,allow_nan=False,default=float),encoding='utf-8')
    print(json.dumps(dict(regression=data['regression'],decompositions=data['decompositions']),indent=2))


if __name__=='__main__':main()
