"""Export verified combined results as PNG/PDF using standard plotting tools."""
from pathlib import Path
import json
import textwrap
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/images'
NAVY='#18354b'


def save(fig,name):
    OUT.mkdir(parents=True,exist_ok=True)
    for suffix in ('png','pdf'):
        fig.savefig(OUT/f'{name}.{suffix}',dpi=180,bbox_inches='tight',facecolor='white')
    plt.close(fig)


def availability_image(status):
    fig=plt.figure(figsize=(12,9),facecolor='white')
    fig.text(.055,.94,'Kati xWeikiat',fontsize=29,weight='bold',color=NAVY)
    fig.text(.055,.89,'Original Wee Kiat Base + Kati 4 / 4.2 / 4.3',fontsize=17,color=NAVY)
    ready=status['status']=='READY'
    color='#168079' if ready else '#aa541c'
    fig.text(.055,.82,'INPUTS AVAILABLE' if ready else 'PERFORMANCE RUN WAITING FOR ORIGINAL INPUTS',fontsize=17,weight='bold',color=color)
    left=(f"Base: {status['base_features']} characteristics | US top-80 | $10B | gamma 10\n"
          'Validation: 1971–1980 | Test: 1981–2020\n'
          'Post-2020 holdout remains locked.\n\n'
          '4: Market anchor + active Portfolio-ML\n'
          'Calibrate a 1% ex-ante TE target on pretest data.\n\n'
          '4.2: Executed active-utility validation\n'
          'Select annual settings from their own historical trades.\n\n'
          '4.3: One-SE simpler selection\n'
          'Prefer fewer features among candidates within one SE.')
    fig.text(.055,.74,left,fontsize=13,va='top',linespacing=1.65,color=NAVY)
    fig.text(.61,.74,'LOCAL RAW INPUT AUDIT',fontsize=14,weight='bold',color=NAVY)
    for i,row in enumerate(status['raw_files']):
        fig.text(.61,.69-i*.047,('Present: ' if row['exists'] else 'Missing: ')+row['file'],
                 fontsize=10,color='#168079' if row['exists'] else '#aa541c')
    message=('Raw inputs exist; run the full pipeline to obtain results.' if ready else
             'The Git branch excludes the licensed stock data. Original 18-feature US monthly data and historical daily returns are required before numerical results can be calculated.')
    fig.text(.055,.17,textwrap.fill(message,110),fontsize=13,color=color,va='top')
    fig.text(.055,.065,'Setup / availability image only. No combined performance numbers have been estimated.',fontsize=11,color='#657481')
    save(fig,'input_status')


def paired_support(candidate,reference,reps=10000,block=6,seed=20261102):
    a=candidate.sort_values('eom_ret').set_index('eom_ret')
    b=reference.sort_values('eom_ret').set_index('eom_ret')
    if not a.index.equals(b.index) or len(a)<2:
        raise ValueError('Paired inference requires complete matching calendars')
    if not np.isfinite(np.r_[a[['r','tc']].to_numpy().ravel(),b[['r','tc']].to_numpy().ravel()]).all():
        raise ValueError('Nonfinite portfolio return/cost')
    if np.array_equal(a[['r','tc']],b[['r','tc']]):
        return dict(probability=None,identical=True)
    n=len(a);rng=np.random.default_rng(seed);delta=[]
    for offset in range(0,reps,250):
        m=min(250,reps-offset)
        starts=rng.integers(0,n,size=(m,int(np.ceil(n/block))))
        ix=((starts[:,:,None]+np.arange(block))%n).reshape(m,-1)[:,:n]
        scores=[]
        for p in (a,b):
            r=p.r.to_numpy()[ix];tc=p.tc.to_numpy()[ix]
            sd=r.std(axis=1,ddof=1)
            if (sd<=0).any():raise ValueError('Undefined bootstrap Sharpe')
            scores.append(np.sqrt(12)*(r-tc).mean(axis=1)/sd)
        delta.extend(scores[0]-scores[1])
    d=np.asarray(delta)
    return dict(probability=float(((d>1e-12)+.5*np.isclose(d,0,rtol=0,atol=1e-12)).mean()),
                ci_low=float(np.quantile(d,.025)),ci_high=float(np.quantile(d,.975)),identical=False)


def result_images(cfg):
    from jkmp.evaluation.metrics import table2
    o=ROOT/'outputs'
    manifest=json.loads((o/'combined_fit_manifest.json').read_text())
    protocol=manifest['protocol']
    frames={'Base Portfolio-ML':pd.read_parquet(o/'portfolio_ml/rff/pf.parquet')}
    for stage in ('4','4.2','4.3'):
        frames[f'Iteration {stage}']=pd.read_parquet(o/f'iteration_{stage}/pf.parquet')
    bench=pd.read_parquet(o/'benchmarks/pf_test.parquet')
    frames['Market']=bench[bench.type.eq('Market')]
    dates=pd.date_range(cfg.dates.test_start,cfg.dates.test_end,freq='ME')
    for key,pf in frames.items():
        frame=pf.sort_values('eom_ret').reset_index(drop=True)
        if not pd.DatetimeIndex(frame.eom_ret).equals(dates):
            raise ValueError(f'{key}: incomplete test calendar')
        frames[key]=frame
    table=table2(pd.concat([v.assign(type=k) for k,v in frames.items()]),cfg.investor.gamma,cfg.dates)
    table.to_csv(o/'combined_performance.csv')
    decisions=[]
    for stage,ref in [('4','Base Portfolio-ML'),('4.2','Iteration 4'),('4.3','Iteration 4.2')]:
        support=paired_support(frames[f'Iteration {stage}'],frames[ref],protocol['p_test_reps'],
            protocol['p_test_block_months'],protocol['p_test_seed'])
        p=support['probability']
        decision=dict(stage=stage,reference=ref,bootstrap=support,threshold=.8 if stage=='4' else None,
            verdict=('Passes historical 80% rule' if p is not None and p>=.8 else 'Does not pass historical 80% rule')
                if stage=='4' else 'Research stage; P descriptive',gamma_te=protocol['gamma_te'])
        (o/f'iteration_{stage}/decision.json').write_text(json.dumps(decision,indent=2)+'\n')
        decisions.append(decision)
    fig,axs=plt.subplots(1,3,figsize=(16,5),facecolor='white')
    market=(frames['Market'].r-frames['Market'].tc).cumsum().to_numpy()
    for key,pf in frames.items():
        values=(pf.r-pf.tc).to_numpy();path=np.cumsum(values);peak=np.maximum.accumulate(np.r_[0,path])[1:]
        for ax,y in zip(axs,[path,path-peak,path-market]):
            ax.plot(pf.eom_ret,100*y,label=key)
    for ax,title in zip(axs,['Cumulative net return','Additive drawdown','Cumulative net return minus Market']):
        ax.set_title(title);ax.set_ylabel('Percentage points');ax.grid(alpha=.2);ax.axhline(0,color='gray',lw=.6)
    axs[0].legend(fontsize=8)
    fig.suptitle(f'Kati xWeikiat | {cfg.dates.test_start.year}–{cfg.dates.test_end.year} | Additive performance',fontsize=16,weight='bold')
    fig.tight_layout();save(fig,'01_combined_performance')
    rows=[]
    for name,r in table.iterrows():
        rows.append([name,f'{r.R_TC:.2%}',f'{r.Vol:.2%}',f'{r.SR_net:.3f}',f'{r.TC:.2%}',f'{r.Utility:.4f}'])
    fig,ax=plt.subplots(figsize=(13,5),facecolor='white');ax.axis('off')
    t=ax.table(cellText=rows,colLabels=['Strategy','Net return / year','Gross volatility','Net Sharpe','Costs / year','Utility (gamma 10)'],
               cellLoc='left',loc='center',colWidths=[.24,.16,.15,.12,.15,.18])
    t.auto_set_font_size(False);t.set_fontsize(11);t.scale(1,2)
    for (row,col),cell in t.get_celld().items():
        if row==0:cell.set_facecolor(NAVY);cell.get_text().set_color('white')
    fig.suptitle('Combined results: original Wee Kiat Base + Kati iterations',fontsize=18,weight='bold')
    fig.text(.05,.08,'Net Sharpe uses gross-return SD. Same test months and investor settings for every strategy.',fontsize=10)
    save(fig,'02_results_table')
    fig,axs=plt.subplots(2,1,figsize=(12,7),sharex=True,facecolor='white')
    for stage in ('4','4.2','4.3'):
        c=pd.read_csv(o/f'iteration_{stage}/chosen.csv')
        c=c[c.year.between(cfg.dates.test_start.year,cfg.dates.test_end.year)]
        axs[0].step(c.year,c.p,where='post',label=f'Iteration {stage}')
        axs[1].step(c.year,np.log1p(c.l),where='post',label=f'Iteration {stage}')
    axs[0].set_ylabel('Random features p');axs[1].set_ylabel('log(1 + ridge penalty)');axs[1].set_xlabel('Portfolio return year')
    for ax in axs:ax.legend();ax.grid(alpha=.2)
    fig.suptitle('Annual choices: selected from observations available by preceding December',fontsize=14)
    fig.tight_layout();save(fig,'03_annual_model_choices')
    (o/'combined_decisions.json').write_text(json.dumps(decisions,indent=2)+'\n')
