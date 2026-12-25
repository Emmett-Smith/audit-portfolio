# Frozen protocol

**Forecast.** At a newly completed reference discharge, predict the measured discharge capacity two subsequent reference checkpoints ahead. Scores are in milliamp-hours. NASA scheduled a diagnostic series roughly every 50 random-walk cycles. The target is therefore about 100 cycles ahead. We record the actual elapsed-time and throughput horizons afterwards for interpretation only. The target is measured capacity under the experiment's reference discharge procedure.

**Whole-cell split.** Set model scales and coefficients on the four full-recharge cells in NASA Randomized Battery Usage 2 (RW3–RW6). Select the stronger baseline and ridge regularization with leave-one-cell-out validation among these four cells. Freeze selection and refit on all four full-recharge cells before scoring the four variable-recharge cells (RW1, RW2, RW7, RW8) from NASA Randomized Battery Usage 3. This is an archive-based transfer experiment. Within a cell, every feature ends at the issue checkpoint. No variable-recharge cell enters either selection or training.

**Checkpoints.** Keep the first completed reference discharge after any random-walk discharge activity, plus the first completed reference discharge during initial commissioning. Discard repeat reference discharges between these checkpoints. Integrate absolute current over the recorded per-step time axis using trapezoids. Sum completed operational discharge and charge steps only. Convert capacity to mAh. Require two prior reference checkpoints and two future references with valid capacities to contribute a scored forecast.

**Baselines.**

- Persistence repeats the latest measured capacity.
- Throughput extrapolates the capacity slope across the prior two intervals and projects the next two intervals to use the same mean discharge throughput. If the preceding two intervals have zero discharge throughput, use persistence.

**Ridge.** Predict the residual from the throughput forecast, using current capacity normalized by the first reference, recent two-interval capacity change, cumulative operational discharge Ah, recent two-interval discharge Ah, high-current fraction at 2 A or above, recharge-to-discharge Ah, time-weighted discharge current, temperature, and days elapsed. Center and scale inputs within the training fold and use ridge penalties 0.1, 1, 10, and 100. Give each cell equal training weight before scaling the objective by the number of development observations. Clip all forecast capacities to [0, 2 × first capacity].

**Reporting.** Weight each cell equally in MAE comparisons. Report each cell separately, plus checkpoint counts, the duration of the actual horizon, and bias. Compare with each baseline and identify the baseline selected during development. Report early and late checkpoints descriptively using the first/second half of scored checkpoints per cell.

**Win rule.** The transferred ridge must lower mean cell MAE by at least 10% versus the locked baseline, beat that baseline on at least three of four variable-recharge cells, and have the lowest mean MAE among all policies. Four cells are insufficient for a fleet-level confidence interval or any assertion that the regimen causes differences.
