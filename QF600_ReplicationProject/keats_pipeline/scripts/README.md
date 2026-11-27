# Script groups

| Folder | Used for | Main entry points |
|---|---|---|
| `base/` | Base results: Static ML and Portfolio ML only | `05_static_ml.py`, `07_portfolio_ml.py`, `10_regimes.py`, `11_tables.py`, `compare_results.py` |
| `iteration_1/` | Benchmark-relative model; 1%, 2%, 4% tracking-error targets | `run.py` delegates to the original shared active engine |
| `iteration_2/` | 250-stock universe, capacity and cost sensitivity | `run.py`, `compare_breadth.py`, `monitor.py`; `reference_*` retain the earlier wider-universe reference calculations |
| `iteration_3/` | Half-life search (3/5/10 years and no decay) | `run.py`, `compare_halflife.py` |
| `shared/` | Common inputs and numerical engines | `01_prepare.py`, `02_covariance.py`, `03_return_model.py`, `04_benchmarks.py`, `active_engine.py` |

`shared/06_pfml_inputs.py` is reused by base and iteration 2's absolute-return reference inputs. Its RFF transformation uses the same original mathematical implementation. Shared `src/jkmp/` modules are calculation libraries, not separate report groups. `portfolio/iteration_static_ml.py` preserves the older tuned Static ML used by iteration 2 references; `portfolio/static_ml.py` implements only the original non-starred base strategy.

[SCRIPT_MAP.csv](SCRIPT_MAP.csv) and [SCRIPT_MAP.json](SCRIPT_MAP.json) list every script. `../script_groups.py` is the authoritative dispatcher, including legacy variant aliases. It rejects an active iteration stage in the base group. Market benchmark output belongs to iteration reference folders.

Run from the repository root with Python 3.13:

```powershell
# Regenerate reports from existing saved data only; no missing experiment is fitted:
python -X utf8 keats_pipeline/run.py compare --group base
python -X utf8 keats_pipeline/run.py organise

# Inspect a plan without running it:
python -X utf8 keats_pipeline/run_all.py --group iteration_3 --scope full --list-jobs

# Examples for a later, explicitly requested computation:
python -X utf8 keats_pipeline/run.py 12 --group iteration_1 --universe us_large calibrate
python -X utf8 keats_pipeline/run.py 12 --group iteration_1 --universe us_large --te-target 0.02 run
python -X utf8 keats_pipeline/run.py 13 --group iteration_2 --universe us_large --te 0.02
python -X utf8 keats_pipeline/run.py 14 --group iteration_3 --universe us_large
```

`run_all.py --group iteration_2` or `iteration_3` includes required earlier groups. It may perform lengthy missing calculations; `--list-jobs` never does. This organisation task restored existing output only, as requested. The normal workflow remains offline.

## Current experiment scope and overall comparisons

Base models remain for all three markets. All iteration fitting/runs are scoped to US high-cap Portfolio ML. The dispatcher rejects iteration model runs for other markets; their historical result folders have been removed. The automatic plan omits legacy iteration-2 alternative-ML, tuned Static ML and absolute Portfolio ML reference fitting. Shared 04_benchmarks.py now computes Market only for iteration references.

`../comparison_analysis.py` owns the new saved-output reports. `python -X utf8 keats_pipeline/run.py overall` refreshes the requested base five-series comparison, each US high-cap iteration versus unchanged base references, and the final four-Portfolio-ML progression. Results live in outputs/base/overall analysis and outputs/iteration_N/us_large/overall analysis.

Overall analysis is cumulative: iteration 2 includes iteration 1, and iteration 3 includes iterations 1 and 2. The master report combines all six base ML models, all three US high-cap Portfolio ML iterations and US high-cap Market. Original retired ML families are not reintroduced. Use `run.py overall --only-group master` to refresh just that master report.

Figure 1 is implemented in ../figure1.py and exposed through base/08_figure1.py or `run.py figure1`. Full run_all includes its resumable grid stage. Static ML remains the fixed original strategy; no starred or retired strategy is reintroduced. Every base-market point is indexed by risk aversion and wealth; iteration extensions use the pretest-calibrated TE settings and keep common Market references.
