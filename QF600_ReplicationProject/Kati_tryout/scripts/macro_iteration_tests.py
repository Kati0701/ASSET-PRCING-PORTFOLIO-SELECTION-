"""Retrospective macro diagnostics for saved iterations 4, 4.2 and 4.3.

No fits or portfolio changes. Event figures use window totals; regime summaries
use annualised sample moments. VIX reprices actual saved orders at formation time.
"""
from __future__ import annotations
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
from pathlib import Path
import hashlib
import json
import html

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from workflow import ROOT,config_path
from jkmp.config import load_config
from jkmp.evaluation.regimes import monthly_series,label_regimes,vix_cost_scale

STAGES=('4','4.2','4.3')
OUT=ROOT/'outputs/macro_iterations_4_4.2_4.3'
COLORS={'Iteration 4':'#19899a','Iteration 4.2':'#d48236','Iteration 4.3':'#7755a5','Market':'#546675'}
SOURCES={
    'recession_dates':'https://www.nber.org/news/business-cycle-dating-committee-announcement-july-19-2021',
    '2022_rate_hikes':'https://www.federalreserve.gov/newsevents/pressreleases/monetary20220316a.htm',
    'SVB_closure':'https://www.fdic.gov/news/press-releases/2023/pr23016.html',
    'April_2025_tariffs':'https://www.whitehouse.gov/presidential-actions/2025/04/regulating-imports-with-a-reciprocal-tariff-to-rectify-trade-practices-that-contribute-to-large-and-persistent-annual-united-states-goods-trade-deficits/',
    'FRED_VIX':'https://fred.stlouisfed.org/series/VIXCLS',
    'FRED_recession':'https://fred.stlouisfed.org/series/USREC',
    'FRED_rates':'https://fred.stlouisfed.org/series/FEDFUNDS'}


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def additive_dd(values):
    c=np.cumsum(np.asarray(values,float))
    return float(np.min(c-np.maximum.accumulate(np.r_[0,c])[1:]))


def event_metrics(frame):
    net=frame.r-frame.tc
    return dict(n=len(frame),first=frame.eom_ret.min(),last=frame.eom_ret.max(),
        net_total=float(net.sum()),gross_total=float(frame.r.sum()),cost_total=float(frame.tc.sum()),
        active_net_total=float((net-frame.market_net).sum()),additive_drawdown=additive_dd(net))


def conditional_metrics(frame,gamma=10.):
    r=frame.r;net=r-frame.tc;n=len(frame)
    var=float(r.var(ddof=1)) if n>1 else np.nan
    sd=np.sqrt(var)
    return dict(n=n,net_return_annual=float(net.mean()*12),cost_annual=float(frame.tc.mean()*12),
        gross_vol_annual=float(sd*np.sqrt(12)),net_sharpe=float(net.mean()/sd*np.sqrt(12)) if sd>0 else np.nan,
        utility_annual=float(12*(net.mean()-.5*gamma*var)),
        active_net_annual=float(12*(net-frame.market_net).mean()),
        gross_beta_to_market=float(np.cov(r,frame.market_gross,ddof=1)[0,1]/frame.market_gross.var(ddof=1))
            if n>2 and frame.market_gross.var(ddof=1)>0 else np.nan)


def savefig(fig,name):
    for suffix in ('png','pdf'):
        fig.savefig(OUT/f'{name}.{suffix}',dpi=190,bbox_inches='tight',facecolor='white')
    plt.close(fig)


def load_saved(cfg):
    paths={f'Iteration {s}':ROOT/f'outputs/iteration_{s}/us_large/pf.parquet' for s in STAGES}
    paths['Market']=ROOT/'outputs/base/overall analysis/market_references/us_large/pf.parquet'
    expected=pd.date_range(cfg.dates.test_start,cfg.dates.test_end,freq='ME')
    frames={}
    for name,path in paths.items():
        frame=pd.read_parquet(path).sort_values('eom_ret').reset_index(drop=True)
        if name=='Market' and 'type' in frame:frame=frame[frame.type.eq('Market')].reset_index(drop=True)
        if not pd.DatetimeIndex(frame.eom_ret).equals(expected):raise ValueError(f'Incomplete calendar: {path}')
        if not np.isfinite(frame[['r','tc','turnover']].to_numpy(float)).all():raise ValueError(f'Nonfinite {path}')
        if not (pd.to_datetime(frame.eom)+pd.offsets.MonthEnd(1)).equals(frame.eom_ret):
            raise ValueError(f'Return/formation alignment: {path}')
        frames[name]=frame.assign(strategy=name)
    market=frames['Market'].set_index('eom_ret')
    for name,frame in frames.items():
        frames[name]=frame.assign(market_net=frame.eom_ret.map(market.r-market.tc),market_gross=frame.eom_ret.map(market.r))
    return frames,paths


def audit_trade_costs(frames,cfg):
    panel=pd.read_parquet(cfg.paths.processed/'panel.parquet',columns=['id','eom','lambda'],
        filters=[('eom','>=',pd.Timestamp('2019-12-31')),('eom','<=',pd.Timestamp('2025-11-30'))])
    wealth=pd.read_parquet(cfg.paths.processed/'wealth.parquet')[['eom','wealth']]
    rows=[];sources=[]
    for stage in STAGES:
        path=ROOT/f'outputs/iteration_{stage}/us_large/weights.parquet'
        w=pd.read_parquet(path)
        d=w.merge(panel,on=['id','eom'],how='left',validate='many_to_one').merge(wealth,on='eom',how='left',validate='many_to_one')
        if d[['lambda','wealth','w','w_start']].isna().any().any():raise ValueError('Missing stock cost inputs')
        raw=.5*d.wealth*d['lambda']*(d.w-d.w_start)**2
        recomputed=raw.groupby(d.eom).sum();recomputed.index+=pd.offsets.MonthEnd(1)
        actual=frames[f'Iteration {stage}'].set_index('eom_ret').tc
        np.testing.assert_allclose(recomputed.reindex(actual.index),actual,rtol=1e-10,atol=1e-12)
        rows.append(dict(stage=stage,check='Saved costs equal stock-order reconstruction',status='PASS',
                         max_abs_error=float(np.max(np.abs(recomputed.reindex(actual.index)-actual)))))
        sources.append(path)
    return rows,sources


def make_figures(events,recost,regimes,counts,frames,labels):
    order=[f'Iteration {s}' for s in STAGES]
    event_names=list(events.event.drop_duplicates())
    fig,(a,b)=plt.subplots(2,1,figsize=(13,8),sharex=True,facecolor='white')
    xs=np.arange(len(event_names));width=.22
    for j,name in enumerate(order):
        d=events[events.strategy.eq(name)].set_index('event').loc[event_names]
        a.bar(xs+(j-1)*width,100*d.net_total,width,label=name,color=COLORS[name])
        b.bar(xs+(j-1)*width,10000*d.active_net_total,width,label=name,color=COLORS[name])
    m=events[events.strategy.eq('Market')].set_index('event').loc[event_names]
    a.scatter(xs,100*m.net_total,marker='D',color=COLORS['Market'],s=40,label='Market',zorder=4)
    for ax in (a,b):ax.axhline(0,color='gray',lw=.7);ax.grid(axis='y',alpha=.15)
    a.set_ylabel('Total net excess return (%)');a.legend(ncol=4,fontsize=9)
    b.set_ylabel('Total net return minus Market (bp)')
    b.set_xticks(xs,[f'{e}\nN = {int(m.loc[e,"n"])} months' for e in event_names])
    fig.suptitle('Kati macro stress: crisis windows | Saved trades, 2020–2025',fontsize=17,weight='bold')
    fig.text(.08,.015,'Window returns are additive totals, not annualised. February–April 2020 includes the rebound; 2022 is the full configured calendar year.',fontsize=9)
    fig.tight_layout(rect=(0,.05,1,.95));savefig(fig,'01_crisis_windows')

    fig,axs=plt.subplots(1,3,figsize=(15,5),facecolor='white')
    rr=recost.set_index('strategy').loc[order];x=np.arange(3)
    for ax,col1,col2,title,mult,unit in [
        (axs[0],'cost_annual','vix_cost_annual','Annual trading costs',10000,'bp / year'),
        (axs[1],'net_return_annual','vix_net_return_annual','Annual net excess return',100,'% / year'),
        (axs[2],'utility_annual','vix_utility_annual','Absolute utility (gamma 10)',100,'percentage points / year')]:
        ax.bar(x-.18,mult*rr[col1],.36,label='Original',color='#98aabb')
        ax.bar(x+.18,mult*rr[col2],.36,label='VIX re-costed',color='#188c92')
        ax.set_xticks(x,list(STAGES));ax.set_xlabel('Iteration');ax.set_title(title);ax.set_ylabel(unit)
        ax.grid(axis='y',alpha=.15);ax.axhline(0,color='gray',lw=.6)
    axs[0].legend()
    fig.suptitle('VIX re-costing: same orders and gross returns; costs change only',fontsize=17,weight='bold')
    fig.text(.06,.015,'Scale = formation-month mean VIX / mean VIX across the 72 formation months (Dec 2019–Nov 2025). Retrospective scenario; no re-optimisation.',fontsize=9)
    fig.tight_layout(rect=(0,.06,1,.94));savefig(fig,'02_vix_recosting')

    fig,axs=plt.subplots(1,3,figsize=(15,6),facecolor='white')
    dimensions=[('recession',['recession','expansion'],'NBER recession status'),
        ('vix_regime',['low VIX','mid VIX','high VIX'],'VIX terciles'),
        ('fed_regime',['hiking','cutting','on hold'],'Fed stance (3-month rate change)')]
    for ax,(dim,levels,title) in zip(axs,dimensions):
        sub=regimes[regimes.dimension.eq(dim)]
        values=sub.pivot(index='regime',columns='strategy',values='active_net_annual').reindex(index=levels,columns=order)*10000
        limit=max(1.,np.nanmax(np.abs(values)))
        image=ax.imshow(values,aspect='auto',cmap='RdBu',vmin=-limit,vmax=limit)
        ax.set_xticks(range(3),list(STAGES))
        ns=counts[counts.dimension.eq(dim)].set_index('regime').n
        ax.set_yticks(range(len(levels)),[f'{v} (N={ns.get(v,0)})' for v in levels]);ax.set_title(title)
        for row in range(len(values)):
            for col in range(3):
                v=values.iloc[row,col]
                ax.text(col,row,f'{v:+.1f}',ha='center',va='center',color='white' if abs(v)>.6*limit else '#18354b')
        fig.colorbar(image,ax=ax,shrink=.65,label='Net active return, bp/year')
    fig.suptitle('Conditional performance versus Market | Annualised net active return',fontsize=17,weight='bold')
    fig.text(.05,.025,'Regime observations can be nonconsecutive. Two recession months are too few for robust inference. VIX terciles and policy labels are retrospective.',fontsize=9)
    fig.tight_layout(rect=(0,.06,1,.94));savefig(fig,'03_regime_comparison')

    fig,ax=plt.subplots(figsize=(14,7),facecolor='white');ax.axis('off')
    headers=['Window','N',*[f'{s}: net %' for s in STAGES],'Market: net %']
    rows=[]
    for e in event_names:
        q=events[events.event.eq(e)].set_index('strategy')
        window={'COVID crash':'COVID: Feb–Apr 2020','2022 hikes / bear market':'Rate hikes: Jan–Dec 2022',
                'SVB / regional banks':'SVB: March 2023','Tariff shock':'Tariff shock: April 2025'}[e]
        rows.append([window,str(int(q.iloc[0].n)),*[f'{100*q.loc[s,"net_total"]:+.2f}' for s in [*order,'Market']]])
    for title,col,factor,fmt in [('Annual cost (bp)','cost_annual',10000,'.2f'),
        ('VIX-recost annual cost (bp)','vix_cost_annual',10000,'.2f'),
        ('VIX cost increase (bp/year)','delta_cost_annual',10000,'+.3f')]:
        q=recost.set_index('strategy');rows.append([title,'72',*[format(factor*q.loc[s,col],fmt) for s in [*order,'Market']]])
    table=ax.table(cellText=rows,colLabels=headers,cellLoc='center',loc='center',colWidths=[.32,.06,.15,.15,.15,.17])
    table.auto_set_font_size(False);table.set_fontsize(12);table.scale(1,2.1)
    for (r,c),cell in table.get_celld().items():
        cell.set_edgecolor('#ccd7df')
        if r==0:cell.set_facecolor('#18354b');cell.get_text().set_color('white')
        elif r%2:cell.set_facecolor('#eef4f6')
    fig.suptitle('Macro stress tests: results for iterations 4, 4.2 and 4.3',fontsize=21,weight='bold')
    fig.text(.04,.12,'Event rows: total net excess returns, not annualised. Cost rows: basis points per year. 1 bp = 0.01 percentage point.',fontsize=10)
    fig.text(.04,.075,'VIX re-costing changes costs only. Existing portfolios are not refitted. Same US high-cap basket and 72 saved test months.',fontsize=10)
    savefig(fig,'00_results_summary')


def main():
    cfg=load_config(config_path('us_large'));OUT.mkdir(parents=True,exist_ok=True)
    frames,paths=load_saved(cfg)
    audits,weight_paths=audit_trade_costs(frames,cfg)
    fred_paths=[ROOT/f'data/inputs/fred_{s}.parquet' for s in cfg.regimes.fred_series]
    fred={s:pd.read_parquet(p) for s,p in zip(cfg.regimes.fred_series,fred_paths)}
    monthly=monthly_series(fred)
    months=pd.DatetimeIndex(frames['Market'].eom_ret)
    labels=label_regimes(monthly,months,cfg.regimes.fed_change_months,cfg.regimes.fed_threshold)
    if labels[['recession','vix_regime','fed_regime']].isna().any().any():raise ValueError('Incomplete macro labels')
    labels.to_csv(OUT/'monthly_macro_labels.csv',index=False)
    formation=pd.DatetimeIndex(frames['Market'].eom)
    scale=vix_cost_scale(monthly,formation,'window')
    if scale.reindex(formation).isna().any():raise ValueError('Missing formation-month VIX')
    np.testing.assert_allclose(scale.reindex(formation).mean(),1.,rtol=1e-12)
    events=[];regimes=[];recost=[];monthly_rows=[]
    for name,frame in frames.items():
        for ep in cfg.regimes.episodes:
            sub=frame[frame.eom_ret.between(pd.Timestamp(ep.start),pd.Timestamp(ep.end))]
            if sub.empty:raise ValueError(f'Empty event: {ep.label}')
            events.append(dict(event=ep.label,strategy=name,**event_metrics(sub)))
        labelled=frame.merge(labels.rename(columns={'eom':'eom_ret'}),on='eom_ret',validate='one_to_one')
        for dim in ('recession','vix_regime','fed_regime'):
            for regime,sub in labelled.groupby(dim):
                regimes.append(dict(dimension=dim,regime=regime,strategy=name,**conditional_metrics(sub,cfg.investor.gamma)))
        # Stress the comparison market's costs as well when reporting active returns.
        market=frames['Market'].set_index('eom_ret')
        stressed_market=market.r-market.tc*market.eom.map(scale)
        scaled=frame.assign(tc=frame.tc*frame.eom.map(scale),market_net=frame.eom_ret.map(stressed_market))
        a=conditional_metrics(frame,cfg.investor.gamma);b=conditional_metrics(scaled,cfg.investor.gamma)
        # Gross returns and all risk penalties stay unchanged under the re-costing.
        delta=b['cost_annual']-a['cost_annual']
        np.testing.assert_allclose(b['utility_annual']-a['utility_annual'],-delta,atol=1e-12)
        np.testing.assert_allclose(b['net_return_annual']-a['net_return_annual'],-delta,atol=1e-12)
        recost.append(dict(strategy=name,**a,**{f'vix_{k}':v for k,v in b.items()},delta_cost_annual=delta,
                           delta_utility_annual=-delta,cost_ratio=b['cost_annual']/a['cost_annual']))
        monthly_rows.append(labelled.assign(vix_scale=frame.eom.map(scale).to_numpy(),tc_vix=scaled.tc.to_numpy(),
                                            net_original=(frame.r-frame.tc).to_numpy(),net_vix=(frame.r-scaled.tc).to_numpy()))
    event_table=pd.DataFrame(events);regime_table=pd.DataFrame(regimes);cost_table=pd.DataFrame(recost)
    counts=pd.concat([labels.groupby(dim).size().rename('n').reset_index().rename(columns={dim:'regime'}).assign(dimension=dim)
        for dim in ('recession','vix_regime','fed_regime')],ignore_index=True)
    for dim,group in counts.groupby('dimension'):
        assert group.n.sum()==72
    for name,filename in [(event_table,'event_results.csv'),(regime_table,'regime_results.csv'),(cost_table,'vix_recost_results.csv'),
                          (counts,'regime_sample_counts.csv'),(pd.concat(monthly_rows),'monthly_diagnostics.csv'),(pd.DataFrame(audits),'verification.csv')]:
        name.to_csv(OUT/filename,index=False)
    all_sources=[*paths.values(),*weight_paths,*fred_paths,cfg.paths.processed/'panel.parquet',cfg.paths.processed/'wealth.parquet',
                 Path(__file__),ROOT/'configs/kati_base.yaml',ROOT/'configs/us_large/base.yaml']
    before={str(p.relative_to(ROOT)):digest(p) for p in all_sources}
    write_methods(cfg,counts,scale,formation)
    make_figures(event_table,cost_table,regime_table,counts,frames,labels)
    after={str(p.relative_to(ROOT)):digest(p) for p in all_sources}
    if before!=after:raise AssertionError('Input source modified during analysis')
    manifest=dict(status='PASS',stages=STAGES,months=72,models_refitted=False,source_hashes=before,
        cost_reconstruction=audits,macro_sources=SOURCES,formation_vix_mean=float(monthly.set_index('eom').vix.reindex(formation).mean()),
        max_vix_scale=float(scale.reindex(formation).max()),min_vix_scale=float(scale.reindex(formation).min()),
        files=[p.name for p in sorted(OUT.glob('*')) if p.suffix in ('.csv','.png','.pdf')])
    (OUT/'verification.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    links=''.join(f'<li><a href="{html.escape(p.name)}">{html.escape(p.name)}</a></li>' for p in sorted(OUT.glob('*.csv')))
    images=''.join(f'<h2>{html.escape(p.stem)}</h2><img src="{html.escape(p.name)}">' for p in sorted(OUT.glob('*.png')))
    (OUT/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Kati macro stress tests</title><style>body{max-width:1450px;margin:30px auto;padding:20px;font:16px system-ui;color:#18354b}img{width:100%}</style><h1>Macro stress: iterations 4, 4.2, 4.3</h1><p>Saved portfolios; 2020–2025. Descriptive, retrospective diagnostics; no refit.</p><a href="METHODS.md">Methods and sources</a>'+images+'<ul>'+links+'</ul>',encoding='utf-8')
    print(event_table[['event','strategy','n','net_total','active_net_total']].to_string(index=False))
    print(cost_table[['strategy','cost_annual','vix_cost_annual','delta_cost_annual']].to_string(index=False))
    print(counts.to_string(index=False));print(OUT)


def write_methods(cfg,counts,scale,formation):
    text='''# Kati macro stress tests: iterations 4, 4.2 and 4.3

This analysis reads the current Base-anchored saved US high-cap portfolios on
January 2020–December 2025 (72 return months). No portfolio is fitted, traded
differently, rescaled or selected by these macro diagnostics. Market is the same
saved value-weighted, transaction-cost-bearing reference basket.

## Crisis windows

Configured windows: COVID February–April 2020 (3 months), full calendar 2022
(12 months), SVB March 2023 (1 month), tariff-shock April 2025 (1 month).
2022 includes months before the March start of Fed hikes. The COVID window
includes April's rebound and differs from the USREC recession label (March–April).
These event labels are calendar diagnostics, not causal attributions.

Event net return = sum(r - tc); active return = sum[(r-tc) - (r_M-tc_M)].
Costs are summed within each window. No event return is annualised. Additive
drawdown uses an initial zero and is measured in percentage points, not losses
of compounded investor wealth. Monthly data cannot capture intramonth drawdowns.

## VIX re-costing

VIX is the monthly mean of daily FRED VIXCLS observations. Costs on the portfolio
row for return month t+1 were incurred at formation t. Therefore:

    scale_t = monthly_VIX_t / mean(monthly_VIX over formation Dec 2019–Nov 2025)
    tc_VIX,t = tc_t * scale_t
    net_VIX,t+1 = r_t+1 - tc_VIX,t

The denominator uses all 72 formation months and the contemporaneous monthly
mean is an ex-post scenario input, not a tradable real-time forecast. Original
holdings, gross returns and turnover remain unchanged. This diagnostic changes
the impact coefficient only and is not a re-optimised stress simulation.
Saved costs for all three iterations are independently reconstructed from stock
orders: tc = wealth/2 * sum(lambda * (w - w_start)^2), including exit orders.

Absolute annual utility = 12*[mean(r-tc) - gamma/2 * var(r, ddof=1)], gamma=10.
Net Sharpe = sqrt(12)*mean(r-tc)/sd(r, ddof=1). Both follow Kati/paper gross-risk
conventions. Delta utility under re-costing equals minus the annual cost change.
This absolute utility differs from active-validation utility with gamma_TE=174.1.

## Regimes

Use return-month labels for performance: USREC > 0.5 identifies recession;
low/mid/high VIX are qcut terciles of monthly means across the 72 return months;
Fed hiking/cutting/on hold is FEDFUNDS_t - FEDFUNDS_(t-3) above +0.10pp,
below -0.10pp, or between those bounds. This labels effective-rate changes,
not individual FOMC announcement dates. All required lookback months must exist.

Regime annual means use 12*monthly mean, risk uses sqrt(12)*sample SD, and utility
uses the same gross-risk convention within each regime. Regime months may be
nonconsecutive. Counts are provided; recession statistics with only two months
are extremely unstable. No robust superiority is inferred from short episodes.
VIX terciles, denominator and revised recession series are retrospective labels.
The same already-inspected 2020–2025 sample is used throughout, not a new holdout.

## Sources and provenance

Local cached FRED input files and saved portfolios are SHA256-fingerprinted in
verification.json; this records the data vintage available locally, not a live
download. Official event references:
'''
    text+='\n'.join(f'- {key}: {url}' for key,url in SOURCES.items())+'\n\n## Sample counts\n\n'+counts.to_csv(index=False)
    (OUT/'METHODS.md').write_text(text,encoding='utf-8')


if __name__=='__main__':main()
