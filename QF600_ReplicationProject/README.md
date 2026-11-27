# QF600 Asset Pricing Replication Project

This source snapshot includes the four project variants, their model settings and tests, and the Kati notebook.

| Folder | Contents |
| --- | --- |
| [Kati_tryout](Kati_tryout/) | [Notebook](Kati_tryout/Kati_tryout.ipynb), baseline models, iterative experiments, stress tests and statistical-arbitrage extensions |
| [keats_pipeline](keats_pipeline/) | Keats baseline, three iterations and comparison scripts |
| [Characteristics_tryout](Characteristics_tryout/) | JKP data acquisition, characteristic ranking, validation and selection reports |
| [Kati xWeikiat](Kati%20xWeikiat/) | Combined replication pipeline and extensions |
| [src](src/), [scripts](scripts/) and [tests](tests/) | Shared replication implementation, commands and tests |

Start with each folder's README for installation and run commands. Full backtests require locally prepared market inputs, including licensed inputs acquired separately through WRDS. Figures, fit caches and backtest outputs can be regenerated using the included scripts. The [Iteration 3 + Fourier + FFN visual](../visuals/iteration3_fourier_ffn.png) is available alongside this source snapshot.

The [paper authors' R replication repository](https://github.com/theisij/ml-and-the-implementable-efficient-frontier) provides the original reference implementation.
