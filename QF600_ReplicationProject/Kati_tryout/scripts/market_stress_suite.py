"""Seven market-only fixed-exposure stress families; no refitting or execution changes."""
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
from pathlib import Path
import sys,json,hashlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/market_stress_tests'
NAMES=['Iteration 1','Iteration 2','Iteration 3','Market']
COLORS=['#287e9b','#dc852a','#008a80','#24364f']


def dd(x,compound=False):
    path=np.r_[1,np.cumprod(1+x)] if compound else np.r_[0,np.cumsum(x)]
    peak=np.maximum.accumulate(path)
    return float(np.min(path/peak-1 if compound else path-peak))


def main():
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'charts').mkdir(exist_ok=True)
    panelpath=ROOT/'data/processed/us_large/with_zero_returns/panel.parquet'
    panel=pd.read_parquet(panelpath,columns=['id','eom','ret_ld1','tr_ld1','lambda','ff12','me','in_universe'],
        filters=[('eom','>=',pd.Timestamp('2019-12-31')),('eom','<=',pd.Timestamp('2025-11-30'))])
    paths=[ROOT/f'outputs/iteration_{s}/us_large' for s in ['4','4.2','4.3']]+[ROOT/'outputs/base/overall analysis/market_references/us_large']
    pfs=[pd.read_parquet(p/'pf.parquet').sort_values('eom_ret') for p in paths]
    pfs[3]=pfs[3].loc[pfs[3].type.eq('Market')] if 'type' in pfs[3] else pfs[3]
    dates=pd.DatetimeIndex(pfs[3].eom);ret_dates=pd.DatetimeIndex(pfs[3].eom_ret)
    ids=np.sort(pd.concat([pd.read_parquet(p/'weights.parquet')[['id']] for p in paths]).id.unique())
    def mat(d,col):return d.pivot(index='eom',columns='id',values=col).reindex(index=dates,columns=ids)
    R=mat(panel,'ret_ld1').fillna(0).to_numpy();sectors=mat(panel,'ff12').fillna('Unknown').to_numpy()
    rf=panel.assign(rf=panel.tr_ld1-panel.ret_ld1).groupby('eom').rf.median().reindex(dates).to_numpy()
    assert np.isfinite(rf).all()
    W=[];tc=[];sources=[panelpath]
    for p,pf in zip(paths,pfs):
        w=pd.read_parquet(p/'weights.parquet');W.append(mat(w,'w').fillna(0).to_numpy());tc.append(pf.tc.to_numpy())
        assert pd.DatetimeIndex(pf.eom).equals(dates)
        sources.extend([p/'weights.parquet',p/'pf.parquet'])
    W=np.array(W);tc=np.array(tc);gross=np.einsum('kti,ti->kt',W,R)
    for j,pf in enumerate(pfs):np.testing.assert_allclose(gross[j],pf.r,rtol=1e-10,atol=1e-12)
    base=gross-tc;m=gross[3];eps=R-m[:,None]
    # A beta-one common-factor decomposition is a scenario convention, not a fitted risk model.
    base_sector=np.unique(sectors[W[3]>0]);checks=['Four baseline stock-return reconstructions match saved returns']
    frames=[];scenarios=[];figures=[];summaries=[]
    def calc(key,family,severity,rr=None,costmult=1,kind='path',extra=None):
        if rr is not None:rr=np.maximum(rr,-1-rf[:,None])
        g=gross.copy() if rr is None else np.einsum('kti,ti->kt',W,rr)
        net=g-tc*costmult
        assert np.isfinite(net).all()
        for j,name in enumerate(NAMES):
            a=net[j]-net[3]
            frames.append(pd.DataFrame(dict(scenario=key,strategy=name,date=ret_dates,gross=g[j],cost=tc[j]*costmult,net=net[j],active=a)))
            scenarios.append(dict(scenario=key,family=family,severity=severity,kind=kind,strategy=name,
                annual_net_pct=net[j].mean()*1200,annual_active_bp=a.mean()*120000,
                annual_cost_bp=np.mean(tc[j]*costmult)*120000,realised_TE_pct=a.std(ddof=1)*np.sqrt(12)*100,
                additive_drawdown_pp=dd(net[j])*100,compounded_excess_index_drawdown_pct=dd(net[j],True)*100,
                worst_month_pct=net[j].min()*100,worst_active_month_bp=a.min()*10000))
        return net
    def chart(fig,key):
        fig.tight_layout(rect=(0,.02,1,.94));fig.savefig(OUT/'charts'/f'{key}.png',dpi=160,facecolor='white');plt.close(fig)
        figures.append((key,OUT/'charts'/f'{key}.png'))
    calc('Baseline','Baseline','Observed')
    # 1: volume -> inverse price impact, keeping wealth/orders unchanged.
    liq=[('Observed',1),('Volume -50%',2),('Volume -80%',5)]
    for label,k in liq[1:]:calc(label,'Liquidity',label,costmult=k)
    fig,axs=plt.subplots(1,2,figsize=(12,5))
    x=np.arange(3)
    for j in range(4):
        axs[0].plot(x,[np.mean(tc[j]*k)*120000 for _,k in liq],'-o',label=NAMES[j],color=COLORS[j])
    for j in range(3):axs[1].plot(x,[((base[j]-(k-1)*tc[j])-(base[3]-(k-1)*tc[3])).mean()*120000 for _,k in liq],'-o',color=COLORS[j],label=NAMES[j])
    for ax in axs:ax.set_xticks(x,[q[0] for q in liq]);ax.grid(alpha=.2)
    axs[0].set_ylabel('Annual cost (bp)');axs[1].set_ylabel('Annual net return minus Market (bp)');axs[0].legend();fig.suptitle('1 | Liquidity drought: inverse-volume impact stress',weight='bold');chart(fig,'01_liquidity')
    # 2: per-stock six-year mean retained; deviations amplified. No return floors are needed in these data.
    for k in [1.5,2]:calc(f'Volatility {k}x','Volatility',str(k),R.mean(axis=0)+(R-R.mean(axis=0))*k)
    fig,axs=plt.subplots(1,2,figsize=(12,5));allres=pd.DataFrame(scenarios)
    for j,name in enumerate(NAMES):
        d=allres[(allres.strategy==name)&allres.family.isin(['Baseline','Volatility'])]
        axs[0].plot([1,1.5,2],d.additive_drawdown_pp,'-o',color=COLORS[j],label=name)
        if j<3:axs[1].plot([1,1.5,2],d.realised_TE_pct,'-o',color=COLORS[j])
    axs[0].set_ylabel('Worst additive drawdown (pp)');axs[1].set_ylabel('Realised net tracking error (%/year)')
    for ax in axs:ax.set_xlabel('Volatility multiplier');ax.grid(alpha=.2)
    axs[0].legend();fig.suptitle('2 | Larger return fluctuations increase drawdowns',weight='bold');chart(fig,'02_volatility')
    # 3: common-factor loading rises; residual loading falls. Not a variance-preserving correlation-only shock.
    corr_inputs=[(1.25,.75),(1.5,.5)]
    corrs=[]
    common_ids=np.where((W[3]>0).sum(axis=0)>=60)[0]
    def avgcorr(rr):
        c=np.corrcoef(rr[:,common_ids],rowvar=False);return float(c[np.triu_indices(len(common_ids),1)].mean())
    corrs.append(avgcorr(R))
    for b,a in corr_inputs:
        rr=b*m[:,None]+a*eps;calc(f'Common {b} residual {a}','Correlation',f'{b}/{a}',rr);corrs.append(avgcorr(rr))
    fig,axs=plt.subplots(1,2,figsize=(12,5));axs[0].bar(range(3),corrs,color=['#91a4b8','#5195a9','#008a80'])
    axs[0].set_xticks(range(3),['Baseline','Moderate','Severe']);axs[0].set_ylabel('Mean pairwise stock-return correlation')
    res=pd.DataFrame(scenarios)
    for j,name in enumerate(NAMES):
        d=res[(res.strategy==name)&res.family.isin(['Baseline','Correlation'])];axs[1].plot(range(3),d.additive_drawdown_pp,'-o',label=name,color=COLORS[j])
    axs[1].set_xticks(range(3),['Baseline','Moderate','Severe']);axs[1].set_ylabel('Worst additive drawdown (pp)');axs[1].legend()
    fig.suptitle('3 | Greater common-market dominance reduces diversification',weight='bold');chart(fig,'03_correlation')
    # 4,5: independent snapshot shocks on every formation month; no repeated crash time-series interpretation.
    snapshot=[]
    for family,levels in [('Sector',[.2,.3]),('Stock',[.2,.4])]:
        for shock in levels:
            for t,date in enumerate(dates):
                targets=list(base_sector) if family=='Sector' else ['Largest Market holding']
                # Also test every iteration's own largest positive active overweight, union shared by all books.
                if family=='Stock':targets+=list(dict.fromkeys([str(ids[np.argmax(W[j,t]-W[3,t])]) for j in range(3)]))
                for target in targets:
                    mask=sectors[t]==target if family=='Sector' else np.arange(len(ids))==(np.argmax(W[3,t]) if target=='Largest Market holding' else np.where(ids==int(target))[0][0])
                    haircuts=np.minimum(shock,np.maximum(0,1+rf[t]+R[t,mask]))
                    delta=-(W[:,t,mask]*haircuts).sum(axis=1)
                    for j,name in enumerate(NAMES):snapshot.append(dict(family=family,shock=shock,date=date,target=target,strategy=name,incremental_loss_pct=delta[j]*100,incremental_active_bp=(delta[j]-delta[3])*10000,stressed_month_net_pct=(base[j,t]+delta[j])*100))
        ss=pd.DataFrame(snapshot);ss=ss[(ss.family==family)&(ss.shock==max(levels))]
        fig,axs=plt.subplots(1,2,figsize=(12,5))
        axs[0].boxplot([ss[ss.strategy==n].incremental_loss_pct for n in NAMES],tick_labels=NAMES,showfliers=False)
        axs[1].boxplot([ss[ss.strategy==n].incremental_active_bp for n in NAMES[:3]],tick_labels=NAMES[:3],showfliers=False)
        axs[0].set_ylabel('Incremental one-month shock loss (pp)');axs[1].set_ylabel('Incremental return minus Market (bp)')
        fig.suptitle(f'{4 if family=="Sector" else 5} | {family} shock: {max(levels):.0%} additional price haircut',weight='bold');chart(fig,f'0{4 if family=="Sector" else 5}_{family.lower()}')
    # 6/7: all possible contiguous bear windows, common return replaced by -4% monthly.
    bear=[];paths_out={}
    for combined in [False,True]:
        for length in [6,12]:
            for start in range(73-length):
                sl=slice(start,start+length)
                common=-.04*np.ones((length,1))
                rr=common+eps[sl] if not combined else 2*common+.5*(2*eps[sl])
                # Combined: 2x common downside (-8% monthly), unchanged residual amplitude,
                # hence more common dominance, and 80% lower volume -> 5x saved cost.
                rr=np.maximum(rr,-1-rf[sl,None])
                gg=np.einsum('kti,ti->kt',W[:,sl],rr);nn=gg-tc[:,sl]*(5 if combined else 1)
                assert (nn>-1).all()
                for j,name in enumerate(NAMES):bear.append(dict(family='Combined' if combined else 'Bear',length=length,start=ret_dates[start],strategy=name,
                    net_total_pct=nn[j].sum()*100,active_total_bp=(nn[j]-nn[3]).sum()*10000,
                    additive_drawdown_pp=dd(nn[j])*100,compounded_excess_index_drawdown_pct=dd(nn[j],True)*100))
                if start==0 and length==12:paths_out[combined]=nn
        bf=pd.DataFrame(bear);bf=bf[(bf.family==('Combined' if combined else 'Bear'))&(bf.length==12)]
        fig,axs=plt.subplots(1,2,figsize=(12,5))
        for j,name in enumerate(NAMES):axs[0].plot(range(1,13),np.cumsum(paths_out[combined][j])*100,label=name,color=COLORS[j])
        axs[1].boxplot([bf[bf.strategy==n].active_total_bp for n in NAMES[:3]],tick_labels=NAMES[:3],showfliers=False)
        axs[0].set_xlabel('Hypothetical month (January-December 2020 exposures)');axs[0].set_ylabel('Cumulative additive net excess return (pp)');axs[0].legend()
        axs[1].set_ylabel('12-month active return across 61 starts (bp)')
        fig.suptitle(f'{7 if combined else 6} | {"Combined crisis" if combined else "Prolonged bear market"}: no automatic rebound',weight='bold');chart(fig,'07_combined' if combined else '06_bear')
    metrics=pd.DataFrame(scenarios);snap=pd.DataFrame(snapshot);bf=pd.DataFrame(bear)
    metrics.to_csv(OUT/'path_scenario_metrics.csv',index=False);pd.concat(frames).to_csv(OUT/'path_scenario_monthly.csv',index=False)
    snap.to_csv(OUT/'snapshot_shocks.csv',index=False);bf.to_csv(OUT/'bear_and_combined_windows.csv',index=False)
    assert (metrics.loc[metrics.strategy.eq('Market'),'annual_active_bp']==0).all()
    # Independent scalar checks for one sector and stock shock.
    sample=snap.iloc[0];t=dates.get_loc(sample.date);mask=sectors[t]==sample.target
    np.testing.assert_allclose(sample.incremental_loss_pct,-sum(W[0,t,k]*min(sample.shock,max(0,1+rf[t]+R[t,k])) for k in np.where(mask)[0])*100)
    checks+=['Market active returns are zero in every path scenario','All bear/combined returns exceed -100%','Sector scalar loss agrees with exposure sum','No missing/nonfinite scenario returns']
    assert np.all(np.diff(corrs)>0)
    checks.append('Measured stock correlations increase at both correlation-stress levels')
    verification=dict(status='PASS',checks=checks,baseline_months=72,snapshot_rows=len(snap),bear_window_rows=len(bf),path_metric_rows=len(metrics),
        common_stock_correlation_sample=len(common_ids),average_pairwise_correlations=corrs,
        source_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
        model_refits=False,execution_simulation=False,independent_holdout=False)
    (OUT/'verification.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
    build_pdf(metrics,snap,bf,figures,verification)
    print(metrics[['scenario','strategy','annual_active_bp','additive_drawdown_pp']].to_string(index=False))
    print('OUTPUT',OUT)


def build_pdf(metrics,snap,bear,figures,verification):
    sys.path.insert(0,str(ROOT.parent/'tmp/pdf_dependencies'))
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Image,Table,TableStyle,PageBreak
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    styles=getSampleStyleSheet();styles['BodyText'].fontSize=10;styles['BodyText'].leading=15
    styles['Title'].textColor=colors.HexColor('#1b304d');styles['Heading1'].textColor=colors.HexColor('#008a80')
    path=OUT/'Market_Stress_Tests_Iterations_1_2_3.pdf'
    doc=SimpleDocTemplate(str(path),pagesize=(842,595),rightMargin=40,leftMargin=40,topMargin=32,bottomMargin=32)
    story=[]
    def para(text):story.append(Paragraph(text,styles['BodyText']));story.append(Spacer(1,8))
    def title(text):story.append(Paragraph(text,styles['Heading1']));story.append(Spacer(1,6))
    def table(data,widths):
        t=Table([[Paragraph(str(c),styles['BodyText']) for c in row] for row in data],colWidths=widths)
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#dce9ec')),('VALIGN',(0,0),(-1,-1),'TOP'),('GRID',(0,0),(-1,-1),.4,colors.HexColor('#a6b2bd')),('LEFTPADDING',(0,0),(-1,-1),7),('TOPPADDING',(0,0),(-1,-1),6),('BOTTOMPADDING',(0,0),(-1,-1),6)]));story.append(t)
    title('Market stress tests | Iterations 1, 2 and 3')
    para('Seven market-only stress families applied to the saved US high-cap portfolios. January 2020-December 2025 exposures; same shocks applied to Market. No new model fits, execution delays, participation limits or investor withdrawals.')
    table([['Test','Scenario','Interpretation'],['Liquidity','Volume falls 50% / 80%; impact becomes 2x / 5x','Cost sensitivity with saved orders'],['Volatility','Stock deviations from full-sample means become 1.5x / 2x','Historical fluctuations amplified'],['Correlation','Common loading 1.25x / 1.5x; residual loading 0.75x / 0.5x','Greater common-market dominance'],['Sector','20% / 30% extra price haircut; all sectors and months','Independent one-month exposure snapshots'],['Stock','20% / 40% extra haircut; largest Market holding and active overweights','Concentration exposure snapshots'],['Bear','Common stock component -4% monthly for 6 / 12 months','Every available contiguous exposure window'],['Combined','Common component -8% monthly, greater common dominance, volume -80%','Joint severe hypothetical stress']], [105,340,315])
    story.append(PageBreak());title('Read this before interpreting the results')
    para('<b>These are counterfactual sensitivity tests, not forecasts or full alternative-history backtests.</b> Saved weights, orders, inherited positions, investor wealth and costs are retained unless the scenario explicitly scales costs. Consequently, future holdings do not adapt to the hypothetical return history. This isolates exposure sensitivity but does not model the strategy response or forced trading.')
    para('<b>Common-factor convention:</b> each stock excess return equals the observed gross Market excess return plus a residual. This beta-one identity is used to construct scenarios; it is not a fitted structural model. Correlation stress changes volatility too. Pairwise correlations use only stocks present in Market for at least 60 of 72 months; missing observations use the existing panel zero convention.')
    para('<b>Drawdown:</b> additive drawdown is the fall from the running sum peak, in percentage points. The supplementary compounded-excess-index drawdown compounds excess returns; it is not actual investor wealth loss because cash returns and changing trading decisions are not simulated. Snapshot shocks are not chained or annualised.')
    para('Transformed stock returns are floored at a total return of -100%, using the month-specific cash return inferred from total minus excess returns. Stock/sector haircuts stop at that floor. This prevents hypothetical losses exceeding the stock investment.')
    para('<b>No acceptance gate or significance claim:</b> the scenarios and their sizes are hypothetical. Overlapping windows and shared portfolios are dependent. Passing a stress does not prove future resilience; no scenario probabilities are assigned. Stock and sector haircuts are additional return-point shocks, not percentage changes to an already realised price path.')
    para('Verification: all four original gross-return series were reconstructed from stock weights and panel returns and matched saved outputs. Market net active return is zero in every path scenario. Inputs remain unchanged. Full numeric outputs and source hashes accompany this report.')
    explanations={
      '01_liquidity':('1 | Liquidity drought','Impact costs scale inversely with dollar volume under the existing quadratic cost model. Halving volume doubles costs; an 80% reduction multiplies costs by five. No calm-month discount offsets the shock. This isolates liquidity sensitivity while keeping orders and wealth fixed.'),
      '02_volatility':('2 | Volatility surge','Stock-specific full-sample means are retained while each monthly deviation is multiplied by 1.5 or 2. The same transformed stock returns feed every book. This is retrospective dispersion stress, not a volatility forecast or a refitted trading strategy.'),
      '03_correlation':('3 | Correlations rise','Raise the common-market loading and shrink the stock residual loading. The left panel verifies whether average measured stock correlation rises. The right panel shows portfolio drawdown sensitivity. This is common-factor dominance stress; it is deliberately not a pure constant-volatility correlation shock.'),
      '04_sector':('4 | Sector crash','Apply an extra 20 or 30 percentage-point one-month stock return loss to each available FF12 sector, separately at every formation date. The chart shows 30-point shocks. Each scenario uses the same sector and date for all books; the distribution is across independent counterfactual snapshots, not a time-series loss distribution.'),
      '05_stock':('5 | Largest-stock crash','At each date shock the largest Market holding and the union of the three largest positive active-overweight candidates, by 20 or 40 return points. All portfolios face each identical selected-stock shock. Chart: 40-point shocks. This is targeted adverse concentration sensitivity; targets are known from formation weights.'),
      '06_bear':('6 | Prolonged bear market','Replace the common stock-return component with -4% each month for every possible 6- and 12-month window; retain the original stock residuals and costs. Left: the first 12-month exposure window. Right: all 61 overlapping 12-month windows. The Market decline can differ slightly from exactly -4% after saved costs.'),
      '07_combined':('7 | Combined market crisis','The common component falls 8% monthly; residual amplitude is unchanged, increasing common dominance relative to a doubled-residual volatility scenario. Volume falls 80%, multiplying saved costs by five. These are joint shocks, not additive independent risk estimates. Left: first exposure window; right: all 61 twelve-month starts.')}
    story.append(PageBreak())
    for key,img in figures:
        title(explanations[key][0]);story.append(Image(str(img),width=750,height=312.5));para(explanations[key][1])
        if key=='01_liquidity':
            d=metrics[metrics.scenario.eq('Volume -80%')];para('At 80% lower volume, annual net active returns (bp): '+ '; '.join(f'{r.strategy}: {r.annual_active_bp:+.2f}' for r in d.itertuples() if r.strategy!='Market')+'. Costs can change the ranking even though original trading costs were small.')
        if key in ['04_sector','05_stock']:
            family='Sector' if key=='04_sector' else 'Stock';d=snap[(snap.family==family)&(snap.shock==(.3 if family=='Sector' else .4))]
            para('Worst incremental active loss across tested snapshots (bp): '+'; '.join(f'{n}: {d[d.strategy.eq(n)].incremental_active_bp.min():.1f}' for n in NAMES[:3])+'. These are targeted worst cases, not estimated tail probabilities.')
        if key in ['02_volatility','03_correlation']:
            scenario='Volatility 2x' if key=='02_volatility' else 'Common 1.5 residual 0.5'
            d=metrics[metrics.scenario.eq(scenario)]
            para('Severe-scenario additive drawdowns (pp): '+'; '.join(f'{r.strategy}: {r.additive_drawdown_pp:.2f}' for r in d.itertuples())+'. Relative closeness to Market does not prevent large absolute losses.')
        if key in ['06_bear','07_combined']:
            family='Bear' if key=='06_bear' else 'Combined';d=bear[(bear.family==family)&(bear.length==12)]
            para('Worst 12-month net active return across starts (bp): '+'; '.join(f'{n}: {d[d.strategy.eq(n)].active_total_bp.min():.1f}' for n in NAMES[:3])+'. All three can underperform Market under this constructed decline; smaller active risk is not guaranteed downside protection.')
        story.append(PageBreak())
    title('Summary | What these tests can and cannot establish')
    data=[['Path scenario','Iteration 1 active bp/year','Iteration 2 active bp/year','Iteration 3 active bp/year']]
    for key in metrics.scenario.unique():
        d=metrics[metrics.scenario.eq(key)].set_index('strategy');data.append([key]+[f'{d.loc[n,"annual_active_bp"]:+.2f}' for n in NAMES[:3]])
    table(data,[235,175,175,175]);para('Annual active-return figures above apply only to full 72-month transformed paths. Sector/stock snapshots and bear windows use different horizons and are intentionally excluded from this table.')
    para('Economic interpretation: closeness to Market limits deviations in both directions. Smaller active exposure can reduce vulnerability to some targeted shocks, but it also limits upside. Lower trading costs provide a buffer under liquidity stress. Neither feature guarantees dominance under all market conditions.')
    para('The report evaluates seven families without changing the selected characteristics, stock membership rules, historical dates or fitted coefficients. Further evidence would require a fully recursive counterfactual simulation or genuinely new observations; neither is claimed here.')
    def footer(c,doc):
        c.setFont('Helvetica',8);c.setFillColor(colors.HexColor('#647386'));c.drawString(40,18,'Kati_tryout | Market-only hypothetical sensitivity tests | 14 November 2026');c.drawRightString(800,18,str(doc.page))
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    import pypdfium2 as pdfium
    pdf=pdfium.PdfDocument(str(path));render=OUT/'pdf_preview';render.mkdir(exist_ok=True)
    for i,page in enumerate(pdf):
        page.render(scale=1).to_pil().save(render/f'page_{i+1:02}.png')
        assert page.get_textpage().get_text_range().strip()
    print('PDF pages',len(pdf))


if __name__=='__main__':main()
