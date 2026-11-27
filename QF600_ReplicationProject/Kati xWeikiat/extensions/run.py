"""Original Wee Kiat Base plus Kati 4 / 4.2 / 4.3, with local data and images."""
from __future__ import annotations
import argparse
import dataclasses
import hashlib
import json
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('OMP_NUM_THREADS','1')
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from jkmp.config import load_config
from jkmp.covariance import load_covariance
from jkmp.data.prepare import risk_free_monthly
from jkmp.portfolio.grids import grid_inputs, _signal_kwargs
from jkmp.portfolio.active import calibration_point, calibrate
from jkmp.portfolio.portfolio_ml import (build_yearly_moments, load_yearly_moments,
    save_yearly_moments, search_yearly, run_portfolio_ml, aim_portfolios, pfml_weights)
from jkmp.portfolio.recursion import month_inputs
from jkmp.portfolio.accounting import portfolio_returns, add_start_weights
from jkmp.portfolio.benchmarks import market_targets
from jkmp.evaluation.metrics import table2, active_weights, ex_ante_exposures
from kati_methods import replay_candidates, select_executed

MONTH = pd.offsets.MonthEnd(1)
LOG = logging.getLogger(__name__)
RULE = json.loads((ROOT/'combined_protocol.json').read_text())


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()


def write_json(path, value):
    path=Path(path)
    if not path.resolve().is_relative_to(ROOT):
        raise ValueError('Output outside combined project')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,indent=2,default=str,allow_nan=False)+'\n',encoding='utf-8')


def check_inputs():
    cfg=load_config()
    files=['jkp_usa.parquet','crsp_daily.parquet','ff_factors_monthly.parquet',
           'ff_factors_daily.parquet','factor_details.parquet','cluster_labels.parquet',
           f'top{cfg.covariance.factor_universe_top_n}_by_month.parquet']
    rows=[]
    for name in files:
        path=cfg.paths.raw/name
        rows.append(dict(file=name,exists=path.exists(),bytes=path.stat().st_size if path.exists() else 0))
    missing=[r['file'] for r in rows if not r['exists']]
    status=dict(status='READY' if not missing else 'MISSING_INPUTS',base_commit=RULE['base_commit'],
                raw_files=rows,missing=missing,performance_results_available=False,
                base_features=len(cfg.features.names),test_start=cfg.dates.test_start,test_end=cfg.dates.test_end,
                wealth=cfg.investor.wealth,holdout_locked=cfg.dates.holdout_locked)
    if not missing:
        schema=pq.read_schema(cfg.paths.raw/'jkp_usa.parquet')
        absent=sorted(set(cfg.features.names)-set(schema.names))
        if absent:
            status.update(status='INCOMPATIBLE_INPUTS',missing_features=absent)
        else:
            dates=pd.read_parquet(cfg.paths.raw/'jkp_usa.parquet',columns=['eom']).eom
            first,last=pd.Timestamp(dates.min()),pd.Timestamp(dates.max())
            status.update(raw_first=first,raw_last=last)
            if first>pd.Timestamp(cfg.dates.warmup_start) or last<pd.Timestamp(cfg.dates.test_end):
                status['status']='INCOMPATIBLE_DATE_COVERAGE'
    write_json(ROOT/'outputs/input_status.json',status)
    from report import availability_image
    availability_image(status)
    print(json.dumps(status,indent=2,default=str))
    return status['status']=='READY'


def import_raw(source):
    source=Path(source).resolve()
    dest=ROOT/'data/raw'
    if source==dest.resolve():
        return
    names=['jkp_usa.parquet','crsp_daily.parquet','ff_factors_monthly.parquet','ff_factors_daily.parquet',
           'factor_details.parquet','cluster_labels.parquet','top500_by_month.parquet',
           'Factor Details.xlsx','Cluster Labels.csv']
    dest.mkdir(parents=True,exist_ok=True)
    copied=[]
    for name in names:
        src=source/name
        if src.exists():
            dst=dest/name
            if dst.exists() and digest(src)!=digest(dst):
                raise FileExistsError(f'Conflicting local input: {dst}')
            if not dst.exists():
                shutil.copy2(src,dst)
            copied.append(dict(file=name,source=str(src),sha256=digest(dst)))
    write_json(ROOT/'data/input_copy_manifest.json',dict(files=copied))


def base_pipeline():
    env=os.environ.copy()
    env['PYTHONPATH']=str(ROOT/'src')
    for file in ('01_prepare.py','02_covariance.py','03_return_model.py','04_benchmarks.py',
                 '05_static_ml.py','06_pfml_inputs.py','07_portfolio_ml.py'):
        LOG.info('Original Base script: %s',file)
        subprocess.run([sys.executable,'-X','utf8',str(ROOT/'scripts'/file)],cwd=ROOT,env=env,check=True)
    # Fingerprint inputs and Base outputs; combined runs do not reuse Kati portfolios.
    files=[ROOT/'configs/base.yaml',*sorted((ROOT/'data/raw').glob('*.parquet')),
           ROOT/'outputs/portfolio_ml/rff/pf.parquet',ROOT/'outputs/static_ml/pf.parquet']
    write_json(ROOT/'outputs/base_fit_manifest.json',dict(base_commit=RULE['base_commit'],
               files={str(p.relative_to(ROOT)):digest(p) for p in files}))


def inputs():
    cfg=load_config()
    for p in [cfg.paths.processed/'panel.parquet',cfg.paths.processed/'wealth.parquet',
              cfg.paths.processed/'predictions.parquet',ROOT/'outputs/base_fit_manifest.json']:
        if not p.exists():
            raise FileNotFoundError(f'Run the original Base pipeline first: {p}')
    manifest=json.loads((ROOT/'outputs/base_fit_manifest.json').read_text())
    if manifest['base_commit']!=RULE['base_commit']:
        raise ValueError('Base source commit differs')
    for name,sha in manifest['files'].items():
        if digest(ROOT/name)!=sha:
            raise ValueError(f'Base input/output changed since fit: {name}')
    panel=pd.read_parquet(cfg.paths.processed/'panel.parquet')
    pred=pd.read_parquet(cfg.paths.processed/'predictions.parquet')[['id','eom','pred_ld1']]
    panel=panel.merge(pred,on=['id','eom'],validate='one_to_one',how='left')
    wealth=pd.read_parquet(cfg.paths.processed/'wealth.parquet')
    cov=load_covariance(cfg.paths.processed/'covariance')
    rf=risk_free_monthly(pd.read_parquet(cfg.paths.raw/'ff_factors_monthly.parquet'))
    cfg=dataclasses.replace(cfg,portfolio_ml=dataclasses.replace(cfg.portfolio_ml,
        benchmark_relative=True,add_constant=False,half_life_years=(None,)))
    inp=grid_inputs(cfg,panel,wealth,cov,rf)
    expected=pd.date_range(pd.Timestamp(cfg.dates.test_start)-MONTH,pd.Timestamp(cfg.dates.test_end)-MONTH,freq='ME')
    if not inp.eval_dates.equals(expected):
        raise ValueError('Incomplete Base test calendar; refusing shortened-sample results')
    return cfg,inp


def calibrate_stage4(cfg,inp):
    out=ROOT/'outputs/iteration_4'
    out.mkdir(parents=True,exist_ok=True)
    # Do not pass test or holdout formation dates to the calibration engine.
    end=pd.Timestamp(cfg.dates.validation_end)-MONTH
    hist=dataclasses.replace(inp,cov={d:v for d,v in inp.cov.items() if d<=end},
        panel=inp.panel[inp.panel.eom<=end],wealth=inp.wealth[inp.wealth.eom<=end],
        pfml_dates=inp.pfml_dates[inp.pfml_dates<=end],
        eval_dates=inp.eval_dates[:0],hp_years=[y for y in inp.hp_years if y<=cfg.dates.validation_end.year])
    points=[]
    for gamma in RULE['calibration_gamma_grid']:
        point=calibration_point(hist,cfg,float(gamma));points.append(point)
        tab=pd.DataFrame(points);tab.to_csv(out/'calibration.csv',index=False)
        if len(tab)>1 and tab.te_ex_ante.min()<=RULE['te_target']<=tab.te_ex_ante.max():
            break
    value=calibrate(pd.DataFrame(points),[RULE['te_target']])
    value.to_csv(out/'calibrated.csv',index=False)
    return float(value.gamma_te.iloc[0])


def search_models(cfg,inp,gamma):
    signature=hashlib.sha256(json.dumps(dict(base=json.loads((ROOT/'outputs/base_fit_manifest.json').read_text()),
        protocol=RULE,gamma=gamma,engine=digest(ROOT/'src/jkmp/portfolio/portfolio_ml.py')),sort_keys=True).encode()).hexdigest()
    results={};catalog=[];offset=0
    first=cfg.return_model.pred_years[0]
    dates=inp.pfml_dates[(inp.pfml_dates+MONTH).year>=first]
    folder=ROOT/'data/processed/combined_active';folder.mkdir(parents=True,exist_ok=True)
    for g in cfg.portfolio_ml.rff_variance_grid:
        tag=f'rff_g{g:.4f}';cache=folder/f'{tag}.npz';mark=cache.with_suffix('.json')
        if cache.exists() and mark.exists() and json.loads(mark.read_text()).get('signature')==signature and digest(cache)==json.loads(mark.read_text()).get('sha256'):
            ym=load_yearly_moments(cache)
        else:
            ym=build_yearly_moments(inp.panel,inp.wealth,inp.cov,inp.rf,inp.pfml_dates,cfg.features.names,
                signal_dates=dates,gamma=gamma,mu=cfg.investor.mu,lb=cfg.universe.lookback_months,
                iterations=cfg.investor.m_iterations,scale_by_vol=cfg.portfolio_ml.scale_by_vol,
                add_constant=False,**_signal_kwargs(cfg,g))
            save_yearly_moments(ym,cache)
            write_json(mark,dict(signature=signature,sha256=digest(cache)))
        result=search_yearly(ym,tag,cfg.portfolio_ml.p_grid,cfg.ridge_grid.values,inp.hp_years,(None,))
        results[tag]=result
        cat=pd.DataFrame([dict(tag=tag,g=g,p=p,l_no=no,l=float(l),h=np.inf)
            for p in cfg.portfolio_ml.p_grid for no,l in enumerate(cfg.ridge_grid.values)])
        cat['cid']=np.arange(offset,offset+len(cat));offset+=len(cat);catalog.append(cat)
    return results,pd.concat(catalog,ignore_index=True),dates


def save_result(res,folder):
    folder.mkdir(parents=True,exist_ok=True)
    for name,frame in res.items():
        if isinstance(frame,pd.DataFrame):
            if name=='chosen':frame.to_csv(folder/'chosen.csv',index=False)
            else:frame.to_parquet(folder/f'{name}.parquet',index=False)


def verify_execution(res,inp):
    w=res['weights']
    pf=res['pf'].sort_values('eom_ret').set_index('eom_ret')
    d=w.merge(inp.panel[['id','eom','ret_ld1','lambda']],on=['id','eom'],how='left',validate='many_to_one').merge(
        inp.wealth[['eom','wealth']],on='eom',validate='many_to_one')
    if d['lambda'].isna().any() or d.loc[~d.exit,'ret_ld1'].isna().any():
        raise ValueError('Missing execution input')
    d['r_check']=d.w*d.ret_ld1.where(~d.exit,0)
    d['tc_check']=.5*d.wealth*d['lambda']*(d.w-d.w_start)**2
    calc=d.groupby('eom')[['r_check','tc_check']].sum();calc.index+=MONTH
    np.testing.assert_allclose(calc.loc[pf.index],pf[['r','tc']],rtol=1e-10,atol=1e-12)


def extensions():
    cfg,inp=inputs()
    gamma=calibrate_stage4(cfg,inp)
    results,catalog,dates=search_models(cfg,inp,gamma)
    common=dict(gamma=gamma,mu=cfg.investor.mu,iterations=cfg.investor.m_iterations,
                charge_exit_tc=cfg.portfolio.charge_exit_tc,benchmark_relative=True)
    aim=dates[(dates+MONTH).year>cfg.return_model.pred_years[0]]
    res4=run_portfolio_ml(results,inp.panel,inp.wealth,inp.cov,inp.rf,aim,inp.eval_dates,
                          label='Iteration 4',**common)
    verify_execution(res4,inp);save_result(res4,ROOT/'outputs/iteration_4')
    tg=market_targets(inp.panel.loc[inp.panel.in_universe & inp.panel.eom.isin(dates)])
    market_w=add_start_weights(tg,inp.panel,inp.wealth,dates,cfg.portfolio.charge_exit_tc)
    market=portfolio_returns(market_w,inp.panel,inp.wealth)
    cache=ROOT/'data/processed/combined_active/candidate_books';cache.mkdir(exist_ok=True)
    flows=[]
    for tag,res in results.items():
        flows.append(replay_candidates(inp.panel,inp.wealth,inp.cov,inp.rf,dates,res,
            catalog[catalog.tag.eq(tag)],cfg,gamma,cache/tag))
    flows=pd.concat(flows,ignore_index=True).merge(market[['eom_ret','r','tc']],on='eom_ret',
            suffixes=('','_b'),validate='many_to_one')
    flows['active_gross']=flows.r-flows.r_b
    flows['active_net']=(flows.r-flows.tc)-(flows.r_b-flows.tc_b)
    flows.to_parquet(cache/'candidate_flows.parquet',index=False);catalog.to_csv(cache/'catalog.csv',index=False)
    rule={**RULE,'gamma_te':gamma}
    for stage in ('4.2','4.3'):
        chosen,audit=select_executed(flows,catalog,rule,stable=stage=='4.3',max_year=cfg.dates.test_end.year)
        if not (audit.selection_month.dt.year+1==audit.year).all():
            raise AssertionError('Forward-looking annual choices')
        aims,coefs=aim_portfolios(results,chosen,inp.eval_dates)
        weights=pfml_weights(month_inputs(inp.panel,inp.wealth,inp.cov,inp.eval_dates,mu_col=None),
            aims,inp.panel,inp.wealth,inp.rf,**common)
        pf=portfolio_returns(weights,inp.panel,inp.wealth).assign(type=f'Iteration {stage}')
        res=dict(pf=pf,weights=weights,aims=aims,aim_coefs=coefs,chosen=chosen)
        verify_execution(res,inp)
        folder=ROOT/f'outputs/iteration_{stage}';save_result(res,folder)
        audit.to_csv(folder/'selection_audit.csv',index=False)
        ex=ex_ante_exposures(active_weights(weights,inp.panel),inp.cov)
        ex.to_csv(folder/'ex_ante_exposures.csv',index=False)
        write_json(folder/'risk_summary.json',dict(gamma_te=gamma,mean_ex_ante_TE=float(ex.te.mean()*np.sqrt(12)),
                                                  recalibrated=False))
    write_json(ROOT/'outputs/combined_fit_manifest.json',dict(protocol=rule,base_commit=RULE['base_commit'],
               accounting='PASS for stages 4, 4.2, 4.3',holdout_locked=cfg.dates.holdout_locked,
               test_start=cfg.dates.test_start,test_end=cfg.dates.test_end))
    from report import result_images
    result_images(cfg)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--import-raw',type=Path)
    parser.add_argument('--all',action='store_true')
    parser.add_argument('--extensions-only',action='store_true')
    args=parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s')
    if args.import_raw:import_raw(args.import_raw)
    ready=check_inputs()
    if args.all or args.extensions_only:
        if not ready:
            raise SystemExit('Original historical raw inputs are missing or incompatible. See outputs/images/input_status.png.')
        if args.all:base_pipeline()
        extensions()
    return 0


if __name__=='__main__':
    raise SystemExit(main())
