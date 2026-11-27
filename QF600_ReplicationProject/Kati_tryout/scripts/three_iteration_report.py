"""Presentation-only numbering: old 4 / 4.2 / 4.3 become iterations 1 / 2 / 3.

Saved model folders and their numeric outputs retain their source identities.
This report exports six result/rationale panels, renamed macro charts and a
focused offline dashboard. It never fits models or overwrites old trial results.
"""
from pathlib import Path
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import re
import json
import hashlib
import shutil
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.text import Text
from workflow import ROOT

OUT=ROOT/'outputs/three_iteration_report'
MAPPING={'4':'1','4.2':'2','4.3':'3'}


def rename(text):
    """Rename textual stage references, leaving tick labels and numeric values alone."""
    if not isinstance(text,str) or not re.search('[A-Za-z]',text):return text
    if 'Included iterations:' in text:
        prefix,tail=text.split('Included iterations:',1)
        labels=['Base']+['Iteration '+MAPPING[v.strip()] for v in tail.split(',') if v.strip() in MAPPING]
        # These labels already use the new scheme, so do not remap them again.
        return rename(prefix)+'Research chain: '+', '.join(labels)
    text=text.replace('No iteration 2 or 2020+ outcomes','No historical Gamma-5 trial or 2020+ outcomes')
    text=text.replace('Iteration 2 is excluded','The historical Gamma-5 trial is excluded')
    text=re.sub(r'(?<![\w.])4(?:\.[23])?(?![\d.])',lambda m:MAPPING[m.group()],text)
    return text


def relabel_figure(fig):
    from matplotlib.table import Table
    for table in fig.findobj(match=Table):
        for cell in table.get_celld().values():
            cell.get_text().set_text(rename(cell.get_text().get_text()))
    for artist in fig.findobj(match=Text):artist.set_text(rename(artist.get_text()))


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def rationale1():
    from base_anchor_revision_reports import style,savefig
    folder=ROOT/'outputs/iteration_4/us_large'
    stats=json.loads((folder/'pretest_diagnosis/statistics.json').read_text())
    d=pd.read_csv(folder/'pretest_diagnosis/monthly_diagnostic.csv',parse_dates=['eom_ret'])
    if d.eom_ret.max()>pd.Timestamp('2019-12-31'):raise ValueError('Test returns in rationale')
    fig=plt.figure(figsize=(15,9),facecolor='white');navy='#1c304d';orange='#dd842b'
    fig.text(.035,.955,'3 | PRETEST DIAGNOSIS',fontsize=12,weight='bold',color='#00868b')
    fig.text(.035,.905,'Iteration 1: why test a market-anchored portfolio?',fontsize=21,weight='bold',color=navy)
    fig.text(.035,.86,'US high-cap | 2016–2019 only | 48 paired months | Base gamma 10 | No 2020+ strategy outcomes',fontsize=11,color='#535e6b')
    axes=[fig.add_axes([.075+j*.31,.51,.27,.27]) for j in range(3)]
    vals=100*np.array([stats['annual_net_base'],stats['annual_gross_base'],stats['annual_market']])
    axes[0].bar(range(3),vals,color=[orange,'#e9b976',navy]);axes[0].set_xticks(range(3),['Base net','Same weights\nzero costs','Market net'])
    axes[0].set(title='Can saved costs explain the gap?',ylabel='Annual excess return (%)')
    for i,v in enumerate(vals):axes[0].annotate(f'{v:.2f}%',(i,v),xytext=(0,5),textcoords='offset points',ha='center',fontsize=8)
    axes[0].margins(y=.2)
    x=d.market_net.to_numpy();y=d.base_net.to_numpy();beta=stats['beta'];alpha=stats['annual_alpha']
    axes[1].scatter(100*x,100*y,color=orange,alpha=.7,s=13);xx=np.array([x.min(),x.max()]);axes[1].plot(100*xx,100*(alpha/12+beta*xx),color=navy)
    axes[1].set(title=f'Market participation: beta {beta:.3f}',xlabel='Market monthly net excess return (%)',ylabel='Base monthly net excess return (%)')
    axes[2].bar(range(2),100*np.array([stats['exposure_component'],-alpha]),color=['#267f9e','#b84c3e'])
    axes[2].set_xticks(range(2),['Market-exposure\ncomponent','Fitted-alpha\noffset']);axes[2].set(title='Descriptive return-gap decomposition',ylabel='Annual gap (percentage points)')
    for ax in axes:ax.grid(axis='y',alpha=.15);ax.tick_params(labelsize=8);ax.title.set_fontsize(10);ax.xaxis.label.set_fontsize(8);ax.yaxis.label.set_fontsize(8)
    ci=stats['intervals'];cost=stats['annual_cost'];gap=stats['net_shortfall']
    rows=[['Market beta',f'{beta:.3f}',f'95% paired-block interval [{ci["beta"][0]:.3f}, {ci["beta"][1]:.3f}]'],
        ['Annual fitted alpha',f'{alpha:.2%}',f'95% interval [{ci["alpha"][0]:.2%}, {ci["alpha"][1]:.2%}]'],
        ['Annual Market minus Base',f'{100*gap:.2f} pp',f'95% interval [{100*ci["gap"][0]:.2f}, {100*ci["gap"][1]:.2f}] pp'],
        ['Saved-cost removal at fixed weights',f'{100*cost:.2f} pp',f'Remaining gap {100*(stats["annual_market"]-stats["annual_gross_base"]):.2f} pp; no reoptimisation']]
    ax=fig.add_axes([.035,.29,.93,.16]);ax.axis('off');style(ax.table(cellText=rows,colLabels=['Diagnostic','Base pretest observation','Statistical / economic interpretation'],colWidths=[.32,.22,.46],cellLoc='left',colLoc='left',bbox=[0,0,1,1]))
    notes=[('Hypothesis: retain the Market starting point and let ML learn small, cost-aware active stock tilts.',.23),
        ('Beta is well below one, but the return-gap interval includes zero. Saved costs account for most of the observed shortfall.',.18),
        ('The anchor tests a benchmark-relative mandate. Low beta is not inherently wrong; this projection is descriptive, not causal.',.13),
        ('Intervals use 10,000 paired circular six-month blocks. Forty-eight months give limited precision.',.08),
        ('Retrospective pretest-only diagnosis. No iteration-1 outcomes enter this image; no improvement is assumed.',.04)]
    for text,y in notes:fig.text(.035,y,text,fontsize=10 if y==.23 else 9.3,color=navy if y==.23 else '#454f5b',weight='bold' if y==.23 else 'normal')
    savefig(fig,OUT/'images','iteration_1_rationale')


def rationale23():
    import active_validation_rationale as r
    cache=ROOT/'outputs/iteration_4.2/us_large/candidate_cache/pretest'
    rows=pd.read_csv(ROOT/'outputs/iteration_4.2/us_large/rationale/december_ranking_diagnostic.csv',parse_dates=['selection_month'])
    robust=pd.read_csv(ROOT/'outputs/iteration_4.3/us_large/rationale/selection_uncertainty_diagnostic.csv',parse_dates=['selection_month'])
    catalog=pd.read_csv(cache/'catalog.csv').sort_values('cid').reset_index(drop=True)
    flows=pd.read_parquet(cache/'candidate_flows.parquet',columns=['eom_ret','cid','active_gross','active_net'])
    if pd.Timestamp(flows.eom_ret.max())>pd.Timestamp('2019-12-31'):raise ValueError('Future outcomes in rationale')
    x=flows.pivot(index='eom_ret',columns='cid',values='active_gross').reindex(columns=catalog.cid)
    z=flows.pivot(index='eom_ret',columns='cid',values='active_net').reindex(columns=catalog.cid)
    score=r._utility(x.to_numpy(),z.to_numpy());rank=pd.Series(score).rank(ascending=False,method='average').to_numpy()
    proxy=pd.read_csv(cache/'proxy_scores.csv',parse_dates=['eom_ret']);date=rows.selection_month.max()
    p=proxy[proxy.eom_ret.eq(date)].set_index('cid').reindex(catalog.cid)
    pn=int(np.argmax(p.cum_obj.to_numpy()));bn=int(np.argmax(score))
    last=dict(proxy_rank=p.cum_obj.rank(ascending=False,method='average').to_numpy(),rank=rank,
        score=score,proxy_no=pn,best_no=bn,proxy=catalog.iloc[pn],best=catalog.iloc[bn])
    original=r._save_figure
    def export(fig,folder):
        relabel_figure(fig);new=folder.name.rsplit('_',1)[-1]
        for suffix in ('png','pdf'):fig.savefig(OUT/'images'/f'iteration_{new}_rationale.{suffix}',dpi=180,facecolor='white')
        plt.close(fig)
    r._save_figure=export
    try:
        for new in ('2','3'):(OUT/f'iteration_{new}/rationale').mkdir(parents=True,exist_ok=True)
        r.draw42(rows,last,catalog,OUT/'iteration_2')
        r.draw43(robust,OUT/'iteration_3')
    finally:r._save_figure=original


def export_tables():
    source=ROOT/'outputs/iteration_4_substages_summary'
    for filename in ('performance_comparison.csv','active_performance.csv'):
        d=pd.read_csv(source/filename)
        for c in ('strategy','role','P_test_reference'):
            if c in d:d[c]=d[c].map(lambda v:rename(v) if isinstance(v,str) else v)
        for c in ('stage','report_stage'):
            if c in d:d[c]=d[c].map(lambda v:MAPPING.get(str(v),v))
        d.to_csv(OUT/filename,index=False)


def macro_images():
    import macro_iteration_tests as m
    folder=ROOT/'outputs/macro_iterations_4_4.2_4.3'
    inputs=[pd.read_csv(folder/f) for f in ('event_results.csv','vix_recost_results.csv','regime_results.csv','regime_sample_counts.csv')]
    for d in inputs:
        if 'strategy' in d:d['strategy']=d.strategy.map(rename)
    target=OUT/'macro';target.mkdir(exist_ok=True)
    old=(m.OUT,m.STAGES,m.COLORS,m.savefig)
    def export(fig,name):
        relabel_figure(fig)
        for suffix in ('png','pdf'):fig.savefig(target/f'{name}.{suffix}',dpi=190,bbox_inches='tight',facecolor='white')
        plt.close(fig)
    m.OUT=target;m.STAGES=('1','2','3');m.COLORS={rename(k):v for k,v in m.COLORS.items()};m.savefig=export
    try:m.make_figures(*inputs,None,None)
    finally:m.OUT,m.STAGES,m.COLORS,m.savefig=old
    for d,name in zip(inputs,('event_results','vix_recost_results','regime_results','regime_sample_counts')):d.to_csv(target/f'{name}.csv',index=False)


def dashboard():
    from dashboard import collect_series
    all_series=collect_series(ROOT)
    keep=[]
    for s in all_series:
        if s['market']!='us_large':continue
        if s['group']=='base':
            s={**s,'label':{'Portfolio ML base':'US high-cap Base','Static ML*':'Static-ML*','Market (base basket)':'Market'}[s['label']]}
        elif s['group'] in {f'iteration_{k}' for k in MAPPING}:
            old=s['group'].split('_',1)[1];s={**s,'label':f'Iteration {MAPPING[old]}','group':f'iteration_{MAPPING[old]}'}
        else:continue
        keep.append(s)
    assert len(keep)==6 and {s['label'] for s in keep}=={'US high-cap Base','Static-ML*','Market','Iteration 1','Iteration 2','Iteration 3'}
    choices={}
    for old,new in MAPPING.items():
        d=pd.read_csv(ROOT/f'outputs/iteration_{old}/us_large/chosen.csv');choices[new]=d[d.year.between(2020,2025)][['year','p','l','g']].to_dict('records')
    decisions=[dict(iteration=f'Iteration {new}',reference='US high-cap Base' if old=='4' else f'Iteration {int(new)-1}',
        p=json.loads((ROOT/f'outputs/iteration_{old}/us_large/decision.json').read_text())['p_better'],gate='80% rule' if old=='4' else 'Descriptive, no retention gate') for old,new in MAPPING.items()]
    payload=json.dumps(dict(series=keep,choices=choices,decisions=decisions),allow_nan=False).replace('<','\\u003c')
    template=(ROOT/'scripts/three_iteration_dashboard.html').read_text(encoding='utf-8')
    (OUT/'dashboard.html').write_text(template.replace('PAYLOAD',payload),encoding='utf-8')
    (OUT/'dashboard_data.json').write_text(json.dumps(dict(series=keep,choices=choices,decisions=decisions),indent=2),encoding='utf-8')


def main():
    (OUT/'images').mkdir(parents=True,exist_ok=True)
    sources=[ROOT/f'outputs/iteration_{old}/us_large/{name}' for old in MAPPING for name in ('pf.parquet','chosen.csv','decision.json','weights.parquet')]
    before={str(p.relative_to(ROOT)):digest(p) for p in sources}
    from iteration_results_panels import build
    for old,new in MAPPING.items():
        folder=OUT/f'iteration_{new}';folder.mkdir(exist_ok=True)
        build(4 if old=='4' else old,output_dir=folder,text_transform=rename)
        for suffix in ('png','pdf'):shutil.copy2(folder/f'market_comparison_panel.{suffix}',OUT/'images'/f'iteration_{new}_results.{suffix}')
    rationale1();rationale23();export_tables();macro_images();dashboard()
    after={str(p.relative_to(ROOT)):digest(p) for p in sources}
    assert before==after
    manifest=dict(mapping=MAPPING,models_refitted=False,numeric_outputs_changed=False,sources=before,
        six_images=[p.name for p in sorted((OUT/'images').glob('*.png'))],dashboard_strategies=6)
    (OUT/'provenance.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
    print(OUT)


if __name__=='__main__':main()
