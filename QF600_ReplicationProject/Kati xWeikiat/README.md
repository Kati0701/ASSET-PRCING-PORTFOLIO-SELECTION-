# Kati xWeikiat

This is a separate combined experiment: **Wee Kiat Base → Kati 4 → Kati 4.2 → Kati 4.3**.
The Base source, configuration and tests were exported from `wee-kiat-attempt`
commit `862053e7d952b53138e416e96a38622300d62692`.
The original `src/`, numbered `scripts/`, `configs/`, reference code and tests
are retained. Combined orchestration lives under `extensions/`.

Base preserves 18 characteristics, the US top-80 universe, $10B wealth at end-2020,
gamma 10, validation 1971–1980, test 1981–2020, and the locked 2021–2025 holdout.
Kati's 50-characteristic data and 2020–2025 performance are not substituted.

## Methods

- **4:** value-weighted market plus an active Portfolio-ML book. Remove the
  constant signal and calibrate active risk aversion on pretest observations
  to a 1% mean annual ex-ante TE target. Use the Base proxy-utility selector.
- **4.2:** retain stage 4 coefficients, execution and calibrated gamma_TE, but
  select fixed-hyperparameter books by their own executed historical utility:
  `12 * [mean(net active return) - gamma_TE/2 * sample_variance(gross active return)]`.
  Each shadow book starts in the first usable validation year and carries its
  own positions, annual coefficient changes, turnover and trading costs.
- **4.3:** retain candidates within one bootstrap SE of the highest 4.2 score;
  prefer fewer random features, then stronger ridge, then smaller RFF variance.
  The six-month circular bootstrap recomputes mean and variance in every draw.

Choices for year Y use observations through December Y-1 only. Actual selected
policies reset to value weights at the test start and pay their own policy-switch
costs. Shadow-book inheritance differs from the selected policy; this remains
an explicitly acknowledged validation approximation.

Stage 4's paired net-Sharpe bootstrap is reported against Base with the original
80% rule. Stages 4.2 and 4.3 are still run as requested research extensions even
if stage 4 fails that rule; their P(test) values are descriptive, with no gate.
All stages retain the same frozen gamma_TE after stage 4. The one-SE rule is a
heuristic, not a multiple-testing correction. Previously inspected historical
returns are not described as new unseen evidence.

## Run from the repository root

```powershell
& 'C:\Users\katiravan\AppData\Local\Programs\Python\Python313\python.exe' -X utf8 'Kati xWeikiat/extensions/run.py' --check

# Import original Wee Kiat raw inputs into this folder (licensed inputs ignored by Git):
& 'C:\Users\katiravan\AppData\Local\Programs\Python\Python313\python.exe' -X utf8 'Kati xWeikiat/extensions/run.py' --import-raw 'D:\path\to\original\data\raw'

# Fresh Base fit, followed by 4, 4.2 and 4.3, and PNG/PDF reporting:
& 'C:\Users\katiravan\AppData\Local\Programs\Python\Python313\python.exe' -X utf8 'Kati xWeikiat/extensions/run.py' --all

# Or download using interactive WRDS authentication, then fit everything:
& 'C:\Users\katiravan\AppData\Local\Programs\Python\Python313\python.exe' -X utf8 'Kati xWeikiat/extensions/download.py'
```

All inputs, caches, fitted portfolios, audit tables and generated images live
inside this folder. No Kati or Keats outputs are overwritten. `--check` writes
an honest availability image; it does not create performance results from
missing inputs. Files under `outputs/images/` are publication/export artifacts.

The original Base pipeline contains other experiments; the combined runner only
executes original stages 01–07 for Base and the three requested extensions.
Downloading licensed data is a separate original `scripts/00_download.py` action
requiring WRDS access. Never commit passwords, tokens or licensed raw data.
