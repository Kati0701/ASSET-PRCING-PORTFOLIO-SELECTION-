"""Common absolute-portfolio utility versus total volatility, from saved returns."""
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

root=Path(__file__).resolve().parents[1]
out=root/'outputs/three_iteration_report/frontier';out.mkdir(parents=True,exist_ok=True)
data=json.loads((root/'outputs/three_iteration_report/dashboard_data.json').read_text())
rows=[]
for s in data['series']:
    gross=np.array([p['gross'] for p in s['points']]);net=np.array([p['net'] for p in s['points']])
    assert len(net)==72
    var=12*gross.var(ddof=1)
    rows.append(dict(strategy=s['label'],volatility=np.sqrt(var),utility=12*net.mean()-5*var,annual_net_return=12*net.mean()))
d=pd.DataFrame(rows).set_index('strategy')
saved=pd.read_csv(root/'outputs/iteration_4_substages_summary/performance_comparison.csv').set_index('stage')
for old,new in [('4','1'),('4.2','2'),('4.3','3'),('Market','Market')]:
    name='Iteration '+new if new!='Market' else new
    assert np.isclose(d.loc[name,'utility'],saved.loc[old,'Utility'],atol=1e-12)
ink='#1c304d';muted='#596777';teal='#00868b'
colors={'US high-cap Base':'#8ca7bb','Static-ML*':'#8555a5','Market':ink,'Iteration 1':'#d98933','Iteration 2':'#527ea5','Iteration 3':teal}
markers={'US high-cap Base':'o','Static-ML*':'s','Market':'X','Iteration 1':'o','Iteration 2':'s','Iteration 3':'D'}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.labelcolor':ink,'xtick.color':muted,'ytick.color':muted,'axes.spines.top':False,'axes.spines.right':False})
fig=plt.figure(figsize=(16,9),facecolor='white')
fig.text(.045,.94,'Retained chain: utility against volatility',fontsize=27,weight='bold',color=ink)
fig.text(.045,.889,'US high-cap, January 2020–December 2025   •   Common risk aversion γ = 10   •   Higher utility is better',fontsize=13,color=muted)
axs=[fig.add_axes([.08,.37,.37,.42]),fig.add_axes([.57,.37,.38,.42])]
for ax in axs:
    ax.grid(alpha=.17);ax.set_axisbelow(True);ax.axhline(0,color='#9aa8b5',lw=.9,ls='--')
    ax.set_xlabel('Annualised gross-return volatility (%)',labelpad=12)
    ax.set_ylabel('Annualised net utility (basis points/year)',labelpad=12)
axs[0].set_title('All six portfolios',loc='left',fontsize=15,color=ink,pad=17,weight='bold')
axs[1].set_title('Close-up: retained iterations and Market',loc='left',fontsize=15,color=ink,pad=17,weight='bold')
for name,r in d.iterrows():
    x=100*r.volatility;y=10000*r.utility
    axs[0].scatter(x,y,s=105,c=colors[name],marker=markers[name],edgecolors='white',lw=.8,zorder=5)
    if name.startswith('Iteration') or name=='Market':
        axs[1].scatter(x,y,s=110,c=colors[name],marker=markers[name],edgecolors='white',lw=.8,zorder=5)
    else:axs[0].annotate(name,(x,y),xytext=(12,12 if name=='US high-cap Base' else -20),textcoords='offset points',fontsize=11,color=colors[name],weight='bold')
axs[0].annotate('Iterations 1–3\nand Market',(100*d.loc['Iteration 2','volatility'],10000*d.loc['Iteration 2','utility']),xytext=(-145,30),textcoords='offset points',fontsize=11,color=ink,arrowprops={'arrowstyle':'-','color':muted})
axs[0].margins(x=.16,y=.25)
for name,offset in {'Iteration 1':(25,-42),'Iteration 2':(-85,35),'Iteration 3':(20,20),'Market':(-90,5)}.items():
    r=d.loc[name];axs[1].annotate(name,(100*r.volatility,10000*r.utility),xytext=offset,textcoords='offset points',fontsize=11,color=colors[name],weight='bold',arrowprops={'arrowstyle':'-','color':colors[name]})
axs[1].set_xlim(17.35,17.55);axs[1].set_ylim(-22,9);axs[1].xaxis.set_major_formatter(FormatStrFormatter('%.2f'))
for i,name in enumerate(['Iteration 1','Iteration 2','Iteration 3']):
    r=d.loc[name];x=.06+.31*i
    fig.text(x,.279,f'{name} ({["4 / 4.1","4.2","4.3"][i]})',fontsize=14,weight='bold',color=colors[name])
    fig.text(x,.216,f'Utility {10000*r.utility:+.2f} bp/year\nVolatility {100*r.volatility:.4f}%',fontsize=13,color=ink,linespacing=1.65)
fig.text(.045,.135,'Iteration 2 has the highest utility in the retained chain at γ = 10. Iteration 3’s higher return is offset by higher total risk.',fontsize=13,weight='bold',color=ink)
fig.text(.045,.082,'Utility = annualised mean net excess return − (γ / 2) × annualised gross-return variance, with sample variance (ddof = 1).',fontsize=11,color=muted)
fig.text(.045,.048,'Common absolute-portfolio utility, distinct from active-selection utility (γ_TE = 174.1). Saved portfolio points only, not an optimised frontier.',fontsize=10.5,color=muted)
for ext in ['png','pdf']:fig.savefig(out/f'retained_chain_utility_volatility.{ext}',dpi=200,facecolor='white')
d.to_csv(out/'retained_chain_utility_volatility.csv');plt.close(fig)
print(out/'retained_chain_utility_volatility.png')
