# Audit portfolio

Two AI-assisted research demos that test how a modeling assumption changes an engineering decision. Each project has its own setup and data-source instructions.

| Project | Question | Reproduced result |
| --- | --- | --- |
| [Turbofan forecast audit](turbofan-forecast-audit/) | How does a sensor fault change remaining-life forecasts? | Interval coverage moved from 96/100 to 71/100 under one injected offset on NASA's simulated FD001 test set. |
| [Order-book fill audit](order-book-fill-audit/) | How much does assumed queue priority change simulated fills? | One historical replay cohort produced 312/2,339 full fills under a first-trade rule and 16/2,339 under displayed FIFO. |

The input files are downloaded locally from their original publishers. Browser result files are generated on your machine. The screenshots show benchmark summaries and a synthetic queue example.

## Reproduce

- Turbofan uses Python 3.11+ and pinned NumPy.
- Order-book uses Python 3.10+ and the standard library.
- Both include run steps, existing tests, and a browser demo. The tests passed on Python 3.12 on macOS.

These are assumption audits for learning and discussion. The turbofan result applies to one simulator benchmark. The order-book result applies to hypothetical orders on one historical tape.
