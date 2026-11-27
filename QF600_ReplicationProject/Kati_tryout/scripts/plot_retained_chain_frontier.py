"""Plot saved portfolio operating points, without inventing an optimal frontier."""
from pathlib import Path
import os
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import FormatStrFormatter

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'outputs/three_iteration_report/frontier'
OUT.mkdir(parents=True,exist_ok=True)
data=json.loads((ROOT/'outputs/three_iteration_report/dashboard_data.json').read_text())
rows=[]
for s in data['series']:
    pts=s['points'];gross=np.array([p['gross'] for p in pts]);net=np.array([p['net'] for p in pts])
    assert len(pts)==72
    rows.append(dict(strategy=s['label'],annual_net_excess_return=12*net.mean(),annual_gross_volatility=np.sqrt(12)*gross.std(ddof=1),net_sharpe=np.sqrt(12)*net.mean()/gross.std(ddof=1),annual_cost_bp=120000*np.mean([p['cost'] for p in pts])))
d=pd.DataFrame(rows).set_index('strategy')
saved=pd.read_csv(ROOT/'outputs/iteration_4_substages_summary/performance_comparison.csv').set_index('stage')
for old,new in [('4','1'),('4.2','2'),('4.3','3')]:
    assert np.isclose(d.loc['Iteration '+new,'annual_net_excess_return'],saved.loc[old,'R_TC'],atol=1e-12)
    assert np.isclose(d.loc['Iteration '+new,'annual_gross_volatility'],saved.loc[old,'Vol'],atol=1e-12)
ink='#1c304d';muted='#596777';teal='#00868b'
colors={'US high-cap Base':'#a6b9c9','Static-ML*':'#8555a5','Market':'#1c304d','Iteration 1':'#d98933','Iteration 2':'#527ea5','Iteration 3':teal}
markers={'US high-cap Base':'o','Static-ML*':'s','Market':'X','Iteration 1':'o','Iteration 2':'s','Iteration 3':'D'}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.labelcolor':ink,'xtick.color':muted,'ytick.color':muted,'axes.spines.top':False,'axes.spines.right':False})
fig=plt.figure(figsize=(16,9),facecolor='white',dpi=180)
fig.text(.045,.945,'Retained chain: risk and return after trading costs',fontsize=25,weight='bold',color=ink)
fig.text(.045,.897,'Efficient-frontier view of saved portfolios  |  US high-cap  |  January 2020–December 2025',fontsize=13,color=muted)
axs=[fig.add_axes([.07,.37,.38,.43]),fig.add_axes([.56,.37,.39,.43])]
for ax in axs:
    ax.grid(alpha=.17);ax.set_axisbelow(True)
    ax.set_xlabel('Annualised volatility of gross excess returns (%)',labelpad=12)
    ax.set_ylabel('Annualised net excess return (%)',labelpad=10)
axs[0].set_title('All six portfolios',loc='left',fontsize=15,color=ink,pad=15,weight='bold')
axs[1].set_title('Close-up: retained iterations and Market',loc='left',fontsize=15,color=ink,pad=15,weight='bold')
for name,r in d.iterrows():
    x=100*r.annual_gross_volatility;y=100*r.annual_net_excess_return
    axs[0].scatter(x,y,s=90,c=colors[name],marker=markers[name],edgecolors='white',linewidths=.8,zorder=4)
    if name in ['Iteration 1','Iteration 2','Iteration 3','Market']:
        axs[1].scatter(x,y,s=110,c=colors[name],marker=markers[name],edgecolors='white',linewidths=.8,zorder=5)
    else:
        axs[0].annotate(name,(x,y),xytext=(10,10),textcoords='offset points',color=colors[name],fontsize=11,weight='bold')
axs[0].annotate('Iterations 1–3\nand Market',tuple(100*d.loc['Market',['annual_gross_volatility','annual_net_excess_return']]),xytext=(-145,-65),textcoords='offset points',arrowprops={'arrowstyle':'-','color':muted},color=ink,fontsize=11)
axs[0].margins(x=.16,y=.2)
offsets={'Iteration 1':(-100,-30),'Iteration 2':(-100,38),'Iteration 3':(-95,22),'Market':(-65,-42)}
for name,offset in offsets.items():
    r=d.loc[name];axs[1].annotate(name,(100*r.annual_gross_volatility,100*r.annual_net_excess_return),xytext=offset,textcoords='offset points',fontsize=11,color=colors[name],weight='bold',arrowprops={'arrowstyle':'-','color':colors[name],'lw':1})
axs[1].set_xlim(17.35,17.55);axs[1].set_ylim(15.115,15.225)
axs[1].xaxis.set_major_formatter(FormatStrFormatter('%.2f'));axs[1].yaxis.set_major_formatter(FormatStrFormatter('%.2f'))
fig.text(.06,.275,'Iteration 1 (original 4 / labelled 4.1)',color=colors['Iteration 1'],fontsize=13,weight='bold')
fig.text(.37,.275,'Iteration 2 (original 4.2)',color=colors['Iteration 2'],fontsize=13,weight='bold')
fig.text(.68,.275,'Iteration 3 (original 4.3)',color=colors['Iteration 3'],fontsize=13,weight='bold')
for i,name in enumerate(['Iteration 1','Iteration 2','Iteration 3']):
    r=d.loc[name];fig.text(.06+.31*i,.215,f'Net return {100*r.annual_net_excess_return:.4f}%   |   Risk {100*r.annual_gross_volatility:.4f}%\nNet Sharpe {r.net_sharpe:.6f}   |   Cost {r.annual_cost_bp:.2f} bp/year',fontsize=11.5,color=ink,linespacing=1.7)
fig.text(.045,.13,'Iteration 2 slightly improves on Iteration 1. Iteration 3 offers higher net return with slightly higher total risk.',fontsize=13,color=ink,weight='bold')
fig.text(.045,.075,'Observed portfolios only: no continuous efficient frontier is estimated. Upper-left is preferable, holding the other measure fixed.',fontsize=10.5,color=muted)
fig.text(.045,.045,'Returns are annualised arithmetic excess returns after modelled costs. Same 72-month sample; no new fitting or fresh holdout.',fontsize=10.5,color=muted)
for suffix in ['png','pdf']:fig.savefig(OUT/f'retained_chain_risk_return.{suffix}',dpi=200,facecolor='white')
d.to_csv(OUT/'retained_chain_risk_return.csv')
plt.close(fig)
print(OUT/'retained_chain_risk_return.png')
