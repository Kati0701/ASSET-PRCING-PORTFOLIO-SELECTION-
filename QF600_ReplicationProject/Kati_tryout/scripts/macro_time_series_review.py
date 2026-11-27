"""Descriptive time-series review of the retained US large-cap chain."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/macro_iterations_4_4.2_4.3/time_series'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    market = pd.read_parquet(ROOT / 'outputs/base/overall analysis/market_references/us_large/pf.parquet')
    if 'type' in market:
        market = market[market.type.eq('Market')]
    market = market.set_index('eom_ret').sort_index()
    mnet = market.r - market.tc
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
    rows, series = [], []
    rng = np.random.default_rng(20261114)
    # Same circular six-month resamples for every strategy preserve paired timing.
    n = len(market)
    starts = rng.integers(0, n, size=(10000, int(np.ceil(n / 6))))
    indices = ((starts[:, :, None] + np.arange(6)) % n).reshape(10000, -1)[:, :n]
    for stage, label, color in [('4', 'Iteration 1', '#287e9b'),
                               ('4.2', 'Iteration 2', '#dc852a'),
                               ('4.3', 'Iteration 3', '#008a80')]:
        f = pd.read_parquet(ROOT / f'outputs/iteration_{stage}/us_large/pf.parquet').set_index('eom_ret').sort_index()
        assert f.index.is_unique and f.index.equals(market.index) and n == 72
        active = f.r - f.tc - mnet
        assert np.isfinite(active).all()
        rolling_mean = active.rolling(12, min_periods=12).mean() * 12
        rolling_te = active.rolling(12, min_periods=12).std(ddof=1) * np.sqrt(12)
        axes[0].plot(active.index, active.cumsum() * 100, label=label, color=color, lw=2)
        axes[1].plot(active.index, rolling_mean * 10000, color=color, lw=2)
        axes[2].plot(active.index, rolling_te * 100, color=color, lw=2)
        lo, hi = np.quantile(active.to_numpy()[indices].mean(axis=1) * 12 * 10000, [.025, .975])
        rows.append(dict(stage=stage, report_iteration=len(rows)+1, months=n,
                         annual_net_active_bp=active.mean()*12*10000,
                         bootstrap_ci95_low_bp=lo, bootstrap_ci95_high_bp=hi,
                         realised_net_tracking_error_pct=active.std(ddof=1)*np.sqrt(12)*100,
                         lag1_active_correlation=active.autocorr(1),
                         positive_months=int((active>0).sum()),
                         cumulative_active_pp=active.sum()*100))
        series.append(pd.DataFrame(dict(date=active.index, stage=stage,
                                       net_active_return=active.to_numpy(),
                                       rolling_12m_annual_net_active=rolling_mean.to_numpy(),
                                       rolling_12m_net_tracking_error=rolling_te.to_numpy())))
    for ax, title, unit in zip(axes,
        ['Cumulative net return relative to Market (additive)',
         'Trailing 12-month net active return: does the advantage persist?',
         'Trailing 12-month realised tracking error: how much active risk?'],
        ['Percentage points', 'Basis points / year', '% / year']):
        ax.set_title(title, loc='left', fontsize=13, weight='bold')
        ax.set_ylabel(unit)
        ax.grid(alpha=.18)
        ax.axhline(0, color='#79818b', lw=.8)
        ax.axvspan(pd.Timestamp('2022-01-01'), pd.Timestamp('2022-12-31'), color='#d6dde5', alpha=.3)
    axes[0].legend(loc='lower left', fontsize=9)
    fig.suptitle('US high-cap: does the market-relative improvement last through time?',
                 x=.08, ha='left', fontsize=19, weight='bold', color='#1b304d')
    fig.text(.08,.925,'January 2020–December 2025 | 72 saved monthly observations | Shading: calendar 2022',fontsize=11)
    fig.text(.08,.045,'Net active = strategy net excess return minus Market net excess return. All returns include modelled trading costs.',fontsize=10)
    fig.text(.08,.025,'Rolling windows overlap; they are descriptive, not independent tests. Realised net tracking error differs from ex-ante risk forecasts.',fontsize=10)
    fig.tight_layout(rect=(.02,.065,.99,.91))
    for suffix in ['png','pdf']:
        fig.savefig(OUT/f'time_series_analysis.{suffix}',dpi=190,facecolor='white')
    plt.close(fig)
    pd.DataFrame(rows).to_csv(OUT/'time_series_statistics.csv',index=False)
    pd.concat(series).to_csv(OUT/'monthly_time_series.csv',index=False)
    (OUT/'METHODS.md').write_text('Descriptive analysis of the existing 2020–2025 test sample; no refitting or new selection.\n'
        'Active returns use each strategy and Market own saved costs. Cumulative paths add monthly active returns.\n'
        'Rolling estimates require 12 observations; realised TE = sqrt(12) * sample SD(net active returns).\n'
        'Annual mean intervals use 10,000 circular six-month block bootstrap resamples, seed 20261114.\n'
        'Intervals assume this short observed time series adequately represents dependence; no multiple-testing correction.\n'
        'No causal, predictive, independent holdout or live-trading claim.\n',encoding='utf-8')
    print(json.dumps(rows,indent=2))


if __name__ == '__main__':
    main()
