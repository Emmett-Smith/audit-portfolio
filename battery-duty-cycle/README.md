# Battery duty-cycle audit

How well does a battery aging forecast transfer from full recharges to shorter, variable charging sessions? This project estimates the measured discharge capacity two reference checkpoints ahead. It uses archive data from eight NASA 18650 cells and keeps the four variable-recharge cells entirely out of model selection and training.

Download the project and open [web/index.html](web/index.html) to inspect forecasts for the four held-out cells. Pick an issue and target checkpoint to compare the actual capacity with the forecasts.

![Battery capacity forecasts and individual cell errors](screenshots/holdout.png)

## Corrected held-out result

Across 82 forecasts on four variable-recharge cells, the ridge model lost to the selected throughput baseline on **all four cells**.

| Policy | Full-recharge validation MAE | Variable-recharge holdout MAE |
| --- | ---: | ---: |
| Last value | 91.8 mAh | 76.8 mAh |
| Throughput | 42.1 mAh | **58.6 mAh** |
| Ridge | **33.6 mAh** | 80.4 mAh |

The ridge missed the preset rule and had 37.4% higher error than throughput on the holdout. It underestimated capacity on average for every holdout cell. The median forecast horizon by cell ranged from 13.1 to 13.8 days. Recharge-to-discharge Ah was outside the full-recharge training range in 58 of 82 forecasts, and mean discharge temperature was outside the training range in 44 of 82.

The result changed after fixing invalid temperature readings that reached approximately −4,094 °C in one training cell. The full [data-quality note](DATA-QUALITY.md) records the first scored pass and the correction. The corrected replay uses the same holdout cells after that initial inspection.

## Forecast design

NASA repeatedly discharged the cells with random-walk loads from 0.5 A to 4 A. The training cells recharged to 4.2 V, while the holdout cells were charged for randomly chosen intervals from 0.5 to 3 hours. Both groups ran at room temperature. Reference discharges supply comparable capacity readings roughly every 50 random-walk cycles, so the two-checkpoint horizon is roughly 100 cycles. Its actual duration varies.

- **Last value** holds the most recent capacity fixed.
- **Throughput** projects the observed fade per discharged amp-hour using the last two checkpoint intervals and extrapolates the same throughput.
- **Ridge** adjusts the throughput forecast using capacity history, elapsed time, recent and total discharge Ah, charge-to-discharge Ah, the share of time at high current, and time-weighted discharge current and temperature.

Features end with the issue checkpoint. The reference capacity two checkpoints later supplies the target. Validation leaves entire cells out while selecting policies. This prevents adjacent readings from the same aging trajectory appearing in both training and validation.

Mean absolute error weights the four holdout cells equally. Four cells on one laboratory platform leave wide uncertainty about other battery populations. The recharge cohorts also differ in cell identities, so a performance gap cannot establish a causal effect of the recharge schedule. The target is capacity at a lab checkpoint. The evaluation does not estimate an end-of-life date in service.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python extract.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python forecast.py
```

The extractor downloads about 261 MB from the NASA archive mirror and verifies pinned SHA-256 checksums before opening the files. The two ZIPs and derived checkpoint CSV stay local. Replays bundle only evaluated comparison outputs.

- [Frozen evaluation protocol](PROTOCOL.md)
- [NASA full-recharge dataset](https://data.nasa.gov/dataset/randomized-battery-usage-2-room-temperature-random-walk)
- [NASA variable-recharge dataset](https://data.nasa.gov/dataset/randomized-battery-usage-3-room-temperature-variable-recharge-random-walk)
- [Versioned NASA archive mirror and checksums](https://zenodo.org/records/15277374)

## Interview prompts

- Why compare against the previous two checkpoint intervals? Trace one forecast and explain how future duty-cycle information is excluded.
- How do you account for variable sampling intervals? Show the capacity integration and explain why multiplying a mean current by sample count is insufficient.
- How would you test transfer more rigorously? Discuss predefined cohort selection, larger sample sizes, independently varied current and temperature, and an actual deployment horizon.

Built with AI assistance.
