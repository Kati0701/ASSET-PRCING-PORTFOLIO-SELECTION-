"""Section 7 descriptive diagnosis; saved monthly returns only, no model refits."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'outputs/macro_iterations_4_4.2_4.3/time_series'
COLORS = ['#287e9b', '#dc852a', '#008a80']


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    saved=pd.read_csv(ROOT/'outputs/macro_iterations_4_4.2_4.3/monthly_diagnostics.csv',parse_dates=['eom','eom_ret'])
    macro={}
    for code in ['VIXCLS','FEDFUNDS']:
        d=pd.read_parquet(ROOT/f'data/inputs/fred_{code}.parquet')
        macro[code]=d.groupby(d.date.dt.to_period('M')).value.mean()
    market=saved[saved.strategy.eq('Market')].sort_values('eom_ret').set_index('eom_ret')
    assert len(market)==72 and market.index.is_unique
    frame=pd.DataFrame(index=market.index)
    frame['Market net']=market.r-market.tc
    frame['VIX level']=macro['VIXCLS'].reindex(frame.index.to_period('M')).to_numpy()
    frame['VIX change']=macro['VIXCLS'].diff().reindex(frame.index.to_period('M')).to_numpy()
    frame['Fed 3m change']=macro['FEDFUNDS'].diff(3).reindex(frame.index.to_period('M')).to_numpy()
    frame['Absolute Market move']=frame['Market net'].abs()
    rng=np.random.default_rng(20261114)
    starts=rng.integers(0,72,size=(10000,12));idx=((starts[:,:,None]+np.arange(6))%72).reshape(10000,72)
    rows=[];costrows=[];active=[]
    for j,stage in enumerate(['4','4.2','4.3']):
        name=f'Iteration {j+1}'
        f=pd.read_parquet(ROOT/f'outputs/iteration_{stage}/us_large/pf.parquet').sort_values('eom_ret').set_index('eom_ret')
        assert f.index.equals(frame.index)
        a=f.r-f.tc-frame['Market net'];frame[name]=a;active.append(a)
        x=frame['Market net'].to_numpy();y=a.to_numpy()
        slope=np.cov(x,y,ddof=1)[0,1]/np.var(x,ddof=1)
        intercept=y.mean()-slope*x.mean()
        xb=x[idx];yb=y[idx];xc=xb-xb.mean(axis=1)[:,None];yc=yb-yb.mean(axis=1)[:,None]
        sb=(xc*yc).sum(axis=1)/(xc*xc).sum(axis=1)
        ci=np.quantile(sb,[.025,.975]); mean_ci=np.quantile(yb.mean(axis=1)*120000,[.025,.975])
        rows.append(dict(iteration=name,annual_active_bp=y.mean()*120000,
             annual_active_ci_low_bp=mean_ci[0],annual_active_ci_high_bp=mean_ci[1],
             realised_TE_pct=a.std(ddof=1)*np.sqrt(12)*100,
             net_market_beta=1+slope,beta_ci_low=1+ci[0],beta_ci_high=1+ci[1],
             annual_regression_intercept_bp=intercept*120000,
             market_exposure_component_bp=slope*x.mean()*120000,
             active_market_correlation=np.corrcoef(x,y)[0,1],
             worst_active_month_bp=a.min()*10000,best_active_month_bp=a.max()*10000))
        v=macro['VIXCLS'].reindex(pd.PeriodIndex(f.eom,freq='M')).to_numpy();s=v/v.mean();tc=f.tc.to_numpy()
        # Annual cost change = 12 * Cov_population(cost, normalised VIX), because mean(scale)=1.
        delta=12*np.mean(tc*(s-1))*10000
        identity=12*np.mean((tc-tc.mean())*(s-s.mean()))*10000
        np.testing.assert_allclose(delta,identity,atol=1e-12)
        costrows.append(dict(iteration=name,base_cost_bp=tc.mean()*120000,
            stressed_cost_bp=np.mean(tc*s)*120000,delta_cost_bp=delta,
            corr_cost_formation_vix=np.corrcoef(tc,v)[0,1],
            cost_weighted_vix_ratio=np.sum(tc*s)/tc.sum()))
    assert np.isfinite(frame.to_numpy()).all()
    names=[f'Iteration {i}' for i in [1,2,3]]
    stats=pd.DataFrame(rows);costs=pd.DataFrame(costrows)
    heat=frame[names+['Market net','VIX level','VIX change','Fed 3m change','Absolute Market move']].corr().loc[names]
    heat.to_csv(OUT/'section7_correlations.csv');stats.to_csv(OUT/'section7_diagnosis_statistics.csv',index=False)
    costs.to_csv(OUT/'section7_cost_decomposition.csv',index=False)
    fig,axs=plt.subplots(2,2,figsize=(17,11))
    ax=axs[0,0];im=ax.imshow(heat,vmin=-1,vmax=1,cmap='RdBu',aspect='auto')
    ax.set_xticks(range(len(heat.columns)),['Iteration 1','Iteration 2','Iteration 3','Market\nreturn','VIX\nlevel','VIX\nchange','Fed 3m\nchange','Absolute\nMarket move'],fontsize=9)
    ax.set_yticks(range(3),names)
    for r in range(3):
        for c in range(len(heat.columns)):
            v=heat.iloc[r,c];ax.text(c,r,f'{v:.2f}',ha='center',va='center',color='white' if abs(v)>.65 else '#182d45',fontsize=10)
    ax.set_title('A | What co-moves with net active returns?',loc='left',weight='bold');fig.colorbar(im,ax=ax,shrink=.65,label='Pearson correlation')
    ax=axs[0,1];annual=frame[names].groupby(frame.index.year).sum()*10000;x=np.arange(len(annual))
    for j,name in enumerate(names):ax.bar(x+(j-1)*.24,annual[name],.24,color=COLORS[j],label=name)
    ax.set_xticks(x,annual.index);ax.set_ylabel('Annual net return minus Market (bp)');ax.axhline(0,color='gray',lw=.8);ax.legend(fontsize=9)
    ax.set_title('B | Gains in 2022 were not persistent',loc='left',weight='bold');ax.grid(axis='y',alpha=.15)
    ax=axs[1,0]
    for j,name in enumerate(names):
        ax.scatter(frame['Market net']*100,frame[name]*10000,s=23,alpha=.55,color=COLORS[j])
        slope=stats.iloc[j].net_market_beta-1;intercept=stats.iloc[j].annual_regression_intercept_bp/120000
        xx=np.array([frame['Market net'].min(),frame['Market net'].max()]);ax.plot(xx*100,(intercept+slope*xx)*10000,color=COLORS[j],label=f'{name}: beta {1+slope:.3f}')
    ax.set_xlabel('Market monthly net excess return (%)');ax.set_ylabel('Monthly net active return (bp)');ax.axhline(0,color='gray',lw=.7);ax.legend(fontsize=9)
    ax.set_title('C | Market sensitivity helps explain the pattern',loc='left',weight='bold');ax.grid(alpha=.15)
    ax=axs[1,1];bp=ax.boxplot([frame[n]*10000 for n in names],tick_labels=names,patch_artist=True,showmeans=True)
    for box,color in zip(bp['boxes'],COLORS):box.set_facecolor(color);box.set_alpha(.45)
    ax.axhline(0,color='gray',lw=.8);ax.set_ylabel('Monthly net active return (bp)');ax.grid(axis='y',alpha=.15)
    ax.set_title('D | Iteration 3 compresses active outcomes',loc='left',weight='bold')
    fig.suptitle('Section 7 | Why are the real-world stress results so close to Market?',fontsize=21,weight='bold',x=.06,ha='left',color='#1b304d')
    fig.text(.06,.925,'US high-cap | 72 monthly observations, 2020–2025 | All iteration correlations use net active returns',fontsize=12)
    fig.text(.06,.045,'Interpretation: a small market-relative overlay limits both gains and losses; Iteration 3 has substantially lower realised active risk.',fontsize=11,weight='bold',color='#1b304d')
    fig.text(.06,.022,'Associations are contemporaneous and descriptive. Macro labels and the inspected test sample do not identify causal effects or establish forecasting skill.',fontsize=10)
    fig.tight_layout(rect=(.02,.07,.99,.91))
    for ext in ['png','pdf']:fig.savefig(OUT/f'section7_deeper_diagnosis.{ext}',dpi=180,facecolor='white')
    plt.close(fig)
    fig,axs=plt.subplots(1,2,figsize=(14,5.5));x=np.arange(3)
    axs[0].bar(x-.18,costs.base_cost_bp,.36,label='Original',color='#91a4b8')
    axs[0].bar(x+.18,costs.stressed_cost_bp,.36,label='VIX re-costed',color='#008a80')
    axs[0].set_xticks(x,names);axs[0].set_ylabel('Trading cost (bp / year)');axs[0].legend()
    axs[0].set_title('Small original costs, tiny re-costing changes',loc='left',weight='bold')
    for j,row in costs.iterrows():axs[0].text(j,row.stressed_cost_bp+.2,f'Change: +{row.delta_cost_bp:.3f} bp',ha='center',fontsize=10)
    axs[0].set_ylim(0,7.5)
    axs[1].bar(x,costs.corr_cost_formation_vix,color=COLORS)
    axs[1].set_xticks(x,names);axs[1].set_ylim(-1,1);axs[1].axhline(0,color='gray',lw=.7)
    axs[1].set_ylabel('Pearson correlation');axs[1].set_title('Trading costs barely co-move with formation VIX',loc='left',weight='bold')
    for j,row in costs.iterrows():axs[1].text(j,row.corr_cost_formation_vix+.04,f'{row.corr_cost_formation_vix:.3f}',ha='center')
    for ax in axs:ax.grid(axis='y',alpha=.15)
    fig.suptitle('Section 7.2 | Why does the VIX cost stress have so little effect?',fontsize=18,weight='bold',color='#1b304d')
    fig.text(.06,.07,'Exact identity: annual cost change = 12 × population covariance(monthly cost, VIX / average VIX).',fontsize=11)
    fig.text(.06,.025,'Fixed saved orders; full-window normalisation permits low-VIX months to offset high-VIX months. This is not a severe liquidity-shock simulation.',fontsize=10)
    fig.tight_layout(rect=(.02,.12,.99,.91))
    for ext in ['png','pdf']:fig.savefig(OUT/f'section7_cost_mechanism.{ext}',dpi=180,facecolor='white')
    plt.close(fig)
    annual.to_csv(OUT/'section7_annual_active_bp.csv')
    print(stats.to_string(index=False));print(costs.to_string(index=False));print(annual.to_string())


if __name__=='__main__':main()
