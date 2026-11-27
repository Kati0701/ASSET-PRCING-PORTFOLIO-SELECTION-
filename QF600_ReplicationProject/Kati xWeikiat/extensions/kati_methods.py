"""Kati selection/replay functions; exact copied definitions, Base engine imports."""
import logging
import numpy as np
import pandas as pd
from jkmp.portfolio.recursion import month_inputs
from jkmp.portfolio.portfolio_ml import model_columns
from jkmp.portfolio.trading_speed import trading_speed
MONTH = pd.offsets.MonthEnd(1)
log = logging.getLogger(__name__)

def utility(gross_active,net_active,gamma):
    x=np.asarray(gross_active,dtype=float);z=np.asarray(net_active,dtype=float)
    if len(x)<2 or x.shape!=z.shape or not np.isfinite(x).all() or not np.isfinite(z).all():
        raise ValueError('Utility requires matched finite histories of at least two months')
    return 12*(z.mean(axis=0)-.5*gamma*x.var(axis=0,ddof=1))

def bootstrap_utility(x,z,gamma,rule,year):
    x=np.asarray(x);z=np.asarray(z);n=len(x);reps=rule['bootstrap_reps'];block=rule['bootstrap_block_months']
    rng=np.random.default_rng(rule['bootstrap_seed']+year)
    starts=rng.integers(0,n,size=(reps,int(np.ceil(n/block))))
    ix=((starts[:,:,None]+np.arange(block))%n).reshape(reps,-1)[:,:n]
    u=12*(z[ix].mean(axis=1)-.5*gamma*x[ix].var(axis=1,ddof=1))
    return float(u.std(ddof=1))

def select_executed(flows,catalog,rule,stable=False,max_year=2025):
    x=flows.pivot(index='eom_ret',columns='cid',values='active_gross').sort_index()
    z=flows.pivot(index='eom_ret',columns='cid',values='active_net').sort_index()
    catalog=catalog.sort_values('cid').reset_index(drop=True)
    if not np.array_equal(x.columns,catalog.cid) or not x.columns.equals(z.columns) or not x.index.equals(z.index):
        raise ValueError('Executed candidate keys differ')
    if x.isna().any().any() or z.isna().any().any():raise ValueError('Incomplete candidate calendars')
    chosen=[];audit=[]
    for date in x.index[x.index.month==12]:
        date=pd.Timestamp(date)
        if date.year+1>max_year:continue
        a=x.loc[:date].to_numpy();n=z.loc[:date].to_numpy()
        score=utility(a,n,rule['gamma_te']);best_no=int(np.argmax(score));best=catalog.iloc[best_no]
        se=bootstrap_utility(a[:,best_no],n[:,best_no],rule['gamma_te'],rule,date.year) if stable else 0.
        threshold=float(score[best_no]-rule.get('one_se_multiple',1.)*se)
        eligible=catalog.loc[score>=threshold-1e-15].copy()
        if stable:row=eligible.sort_values(['p','l','g','cid'],ascending=[True,False,True,True],kind='stable').iloc[0]
        else:row=best
        cid=int(row.cid);location=int(np.flatnonzero(catalog.cid.to_numpy()==cid)[0])
        selected=row.to_dict();selected.update(year=date.year+1,eom_ret=date,cum_obj=float(score[location]))
        chosen.append(selected)
        audit.append(dict(year=date.year+1,selection_month=date,history_months=len(a),candidate_count=len(score),
            best_cid=int(best.cid),best_utility=float(score[best_no]),bootstrap_se=se,utility_threshold=threshold,
            eligible_count=len(eligible),selected_cid=cid,selected_p=int(row.p),selected_l=float(row.l),
            selected_g=float(row.g),selected_utility=float(score[location]),stable_rule=stable,
            bootstrap_reps=rule['bootstrap_reps'] if stable else 0,
            bootstrap_seed=rule['bootstrap_seed']+date.year if stable else 0,
            block_months=rule['bootstrap_block_months'] if stable else 0))
    return pd.DataFrame(chosen),pd.DataFrame(audit)

def replay_candidates(panel,wealth,cov,rf,dates,result,catalog,cfg,gamma,orders_dir):
    """Vectorised original execution; columns are fixed-hyperparameter shadow books."""
    inputs=month_inputs(panel,wealth,cov,dates,mu_col=None)
    by_date={d:g.set_index('id') for d,g in panel.loc[panel.eom.isin(dates),['eom','id','lambda','ret_ld1','tr_ld1']].groupby('eom')}
    capital=wealth.set_index('eom');last_ids=None;last_start=None;frames=[]
    orders_dir.mkdir(parents=True,exist_ok=True);M=len(catalog)
    for j,date in enumerate(dates):
        x=inputs[date];ids=x.ids;current=by_date[date];p=current.reindex(ids)
        me=x.panel_t.set_index('id').me.reindex(ids).to_numpy();b=me/me.sum()
        if last_ids is None:
            held=np.repeat(b[:,None],M,axis=1);exit_ids=np.array([],dtype=ids.dtype);exit_start=np.zeros((0,M))
        else:
            pos=pd.Index(last_ids).get_indexer(ids);found=pos>=0;held=np.zeros((len(ids),M));held[found]=last_start[pos[found]]
            leaving=~pd.Index(last_ids).isin(ids)&pd.Index(last_ids).isin(current.index)
            if not cfg.portfolio.charge_exit_tc:leaving[:]=False
            exit_ids=last_ids[leaving];exit_start=last_start[leaving]
        signal_ids,S=result.signals[date]
        np.testing.assert_array_equal(ids,signal_ids)
        year=(date+MONTH).year
        aims=np.hstack([S[:,model_columns(result,int(pp))]@result.coefs[year][int(pp)] for pp in catalog.p.drop_duplicates()])
        assert aims.shape==held.shape
        m=trading_speed(x.sigma,x.lam,x.wealth,gamma,float(rf[date+MONTH]),cfg.investor.mu,cfg.investor.m_iterations)
        W=b[:,None]+m@(held-b[:,None])+aims-m@aims
        all_W=np.vstack([W,np.zeros_like(exit_start)]);H=np.vstack([held,exit_start])
        all_ids=np.r_[ids,exit_ids];ex=np.r_[np.zeros(len(ids),dtype=bool),np.ones(len(exit_ids),dtype=bool)]
        ret=np.r_[p.ret_ld1.to_numpy(),np.zeros(len(exit_ids))]
        lam=current['lambda'].reindex(all_ids).to_numpy();D=all_W-H
        if not np.isfinite(np.r_[all_W.ravel(),H.ravel(),ret,lam]).all():raise ValueError('Nonfinite candidate book')
        r=ret@all_W;tc=.5*x.wealth*(lam[:,None]*D**2).sum(axis=0)
        frame=pd.DataFrame(dict(eom_ret=date+MONTH,cid=catalog.cid.to_numpy(),r=r,tc=tc,
            turnover=np.abs(D).sum(axis=0),inv=np.abs(all_W).sum(axis=0),shorting=np.maximum(-all_W,0).sum(axis=0)))
        frames.append(frame)
        np.savez_compressed(orders_dir/f'{date:%Y-%m-%d}.npz',ids=all_ids,W=all_W,H=H,exit=ex,ret=ret,lam=lam,
            wealth=x.wealth,cids=catalog.cid.to_numpy())
        growth=(1+p.tr_ld1.to_numpy())/(1+float(capital.loc[date,'mu_ld1']))
        if not np.isfinite(growth).all():raise ValueError('Missing stock/wealth drift')
        last_ids=ids;last_start=W*growth[:,None]
        if j%12==11:log.info('Executed %s through %s (%d candidate columns)',result.tag,date.date(),M)
    return pd.concat(frames,ignore_index=True)
