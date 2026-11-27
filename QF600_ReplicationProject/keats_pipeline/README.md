# Keats: base plus three iterations

For US high cap (`us_large`), US mid cap (`us_mid`) and European high cap (`eu_large`), results are now separated by research run:

| Run group | Results | Scripts |
|---|---|---|
| Base | [Static ML and Portfolio ML only](outputs/base/index.html) | [base/](scripts/base/README.md) |
| Iteration 1 | [Benchmark-relative Portfolio ML](outputs/iteration_1/index.html) | [iteration_1/](scripts/iteration_1/README.md) |
| Iteration 2 | [250-stock breadth, capacity and cost sensitivity](outputs/iteration_2/index.html) | [iteration_2/](scripts/iteration_2/README.md) |
| Iteration 3 | [Recent-history/half-life weighting](outputs/iteration_3/index.html) | [iteration_3/](scripts/iteration_3/README.md) |

Open [the results directory](outputs/index.html), [availability table](outputs/availability_by_group_and_market.csv), or [script map](scripts/SCRIPT_MAP.csv). Every run group has separate market folders. Native CSV, Parquet, PNG and PDF outputs stay within their group; new descriptive summaries and charts are inside each market's `reports/` folder. Input and restoration audits are labelled separately.

The current workflow retains all base markets and applies iterations only to US high-cap Portfolio ML. Historical iteration results for US mid-cap and Europe have been removed at user request; reporting does not recreate their folders. Run status is recorded in outputs/organisation_audit/run_logs/all_full_all_state.json. Earlier publication snapshot files describe their own commit, not current execution.

## What was restored

The original iteration mathematical implementations and available saved outputs were restored from Downloads/keats_removed_models_20261101. Iteration 1's active model, iteration 2's 250-stock/capacity machinery and iteration 3's half-life choices are retained. Changes to these scripts are routing, output paths and shared imports needed for the grouping; the original estimator formulas and experiment settings are preserved. The original tuned Static ML used by wider-universe references is isolated from the base implementation.

The current US high-cap results include all three iterations. Base `overall analysis` compares all six retained Static ML / Portfolio ML models across the three markets plus US high-cap Market. A master report in `overall analysis/all_models_and_iterations` also includes all three US high-cap Portfolio ML iterations. All original Static ML results remain available. Market is a non-ML reference; it does not replace either base strategy.

Open [base overall analysis](outputs/base/overall%20analysis/index.html) and [the four Portfolio ML versions](outputs/base/overall%20analysis/us_high_cap_progression/index.html). Each iteration has a US high-cap `overall analysis` folder comparing its 2% TE strategy and every earlier Portfolio ML iteration with unchanged base Portfolio ML, base Static ML and original Market. Iterations 2 and 3 also disclose the separate 250-stock Market comparison. The existing iteration 1/2 TE sensitivity and capacity experiments are retained. No US mid-cap or European iteration is scheduled or published. Legacy alternative-ML and wider-universe Static ML reference code remains for provenance but is not part of the current automatic plan.

The original 50 characteristics remain active. Characteristics_tryout contains the separate 200-feature research dataset; its recommendation is not activated.

## Commands and timing

The [script guide](scripts/README.md) explains common inputs and the group-specific entry points. Each market has `base.yaml`, `iteration_1.yaml`, `iteration_2.yaml` and `iteration_3.yaml`. Legacy aliases `active_pfml`, `universe_250` and `halflife` map to the corresponding iteration.

```powershell
$keatsPython = 'C:\Users\katiravan\AppData\Local\Programs\Python\Python313\python.exe'
# Existing-output reports only:
& $keatsPython -X utf8 keats_pipeline/run.py compare --group base
& $keatsPython -X utf8 keats_pipeline/run.py organise
# Full current workflow, reusing saved outputs:
& $keatsPython -X utf8 keats_pipeline/run_all.py --group all --scope full --universe all
# Plan inspection only:
& $keatsPython -X utf8 keats_pipeline/run_all.py --group all --scope full --list-jobs
& $keatsPython -m pytest keats_pipeline/tests -q
```

An actual `run_all.py --group ...` computation resumes missing jobs and can be lengthy; it was not used to complete missing iterations during this organisation task. Base-only computations use `--group base`. Data input/forecast/covariance stages are shared; `scripts/shared/active_engine.py` is the original engine used by all three iteration wrappers. No command commits or pushes automatically.

The nominal initial training split is 2005-2014, validation is 2015-2019 and test is 2020-2025, in return months. Models update annually on expanding past observations and weights update monthly. OOS is the broader forward-prediction history, not a separate unseen 2021-2025 holdout. Portfolio ML's usable moment returns start in February 2006 for the US and March 2012 for Europe due to covariance/lag requirements. Read [the full timing record](outputs/base/TRAIN_TEST_AND_OOS.md).

## Retained assumptions and provenance

Source data, original 50 features, base memberships, modelled costs and historical assumptions remain unchanged. Missing held-stock excess returns remain user-selected zero assumptions (15 US large, 21 US mid, 20 Europe over full history). The original lag-history supplements and exclusion policy remain available to the iterations. Base European Static ML retains extreme modelled costs and invalid geometric growth observations; these are flagged arithmetic diagnostics, not feasible investor wealth.

[Organisation records](outputs/organisation_audit/) contain the file restoration inventory, verification, saved logs and a snapshot of the prior code. Historical cleanup records under outputs/model_cleanup and prior log snapshots describe earlier states; the current four-group availability table is authoritative.

## Overall comparison refresh

`python -X utf8 keats_pipeline/run.py overall` refreshes all requested comparisons from saved outputs, with supporting Market baskets rebuilt through the existing accounting functions. It does not refit any ML model. Statistical tables, annual/subperiod performance, correlations, paired HAC tests, 3/6/12-month block bootstrap intervals, rank stability and fixed-weight cost sensitivities are exported beside the charts. Use --only-group base, iteration_1, iteration_2, iteration_3 final or master to refresh one report.

## Figure 1 implementable frontiers

Open [Figure 1](outputs/base/overall%20analysis/figure1/index.html). It covers all three base markets: Static ML versus Portfolio ML across gamma 1, 5, 10, 20 and 100 at the $10B anchor, then Portfolio ML across zero trading costs and $1B, $10B, $50B, $100B and $250B. Each non-anchor point fits portfolio coefficients and selects settings using past observations; the existing exact baseline anchor is reused. It does not rescale saved weights to claim new optimized frontiers. Original feature lists, base models, memberships and test dates are unchanged.

The US high-cap iteration extensions compare 1%, 2% and 4% pretest TE targets, include every prior iteration and show both total risk/return and active risk/return against the original Market. They are labelled extensions, not the paper's absolute-risk-by-wealth replication. No historical other-market iteration folders are created.

```powershell
# Fit missing points, verify and plot (can take many minutes on first run):
& $keatsPython -X utf8 keats_pipeline/run.py figure1 --universe all --jobs 3 --include-iterations
# Refresh only verified completed grids:
& $keatsPython -X utf8 keats_pipeline/run.py figure1 --universe all --plots-only --include-iterations
```

The full run_all workflow includes Figure 1; core scope does not. New caches are under keats_pipeline/data/figure1. Point files, fitted-coefficient choices, arithmetic and independent weight-accounting checks, source hashes and exclusions are retained beside each market's report. Figure 3 (positions by liquidity) and Figure 4 (stock-weight paths) are the recommended next iteration diagnostics; recommendations are saved beside Figure 1.
