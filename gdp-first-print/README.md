# First Print · U.S. GDP forecast replay

Could four monthly economic signals improve a prediction of the first U.S. GDP release? This offline demo reconstructs what could go into a forecast at the end of each quarter. It compares a GDP-only autoregression, a small model with monthly activity data, and the Atlanta Fed’s GDPNow archive.

Download the project and open [web/index.html](web/index.html) in a browser. Change the evaluation period to see where the model gained or lost ground. Choose a quarter to inspect its cutoff, forecast, actual release, and source coverage.

![All 41 held-out quarters with model scores and first-release history](screenshots/holdout.png)

![The recent cohort favors the GDP-only baseline](screenshots/recent-cohort.png)

## Held-out results

The outcome is the BEA’s first published estimate of quarter-over-quarter real GDP growth at a seasonally adjusted annual rate, as archived by the Philadelphia Fed. Errors are in percentage points. Models score the same 41 quarters from 2015 Q1 through 2025 Q2.

| Model | MAE ↓ | RMSE ↓ | Information set |
| --- | ---: | ---: | --- |
| GDP-only AR(1) | 4.019 | 10.241 | Lagged GDP growth from the historical vintage |
| Four-signal ridge bridge | 1.957 | 3.484 | Lagged GDP plus four monthly indicators |
| Atlanta Fed GDPNow | **1.029** | **1.920** | Last archived update on or before the same cutoff |
| Bridge with revised inputs | 2.063 | 4.115 | August 2026 data in the original observation slots |

Most of the bridge’s absolute-error improvement over the GDP-only model came during 2020–2021. On that eight-quarter cohort MAE fell from 16.352 to 5.638. Across 19 pre-pandemic quarters it fell from 0.863 to 0.674. Across 14 quarters in 2022–2025 it **rose** from 1.254 to 1.595. GDPNow had the lowest error across the full sample. Its matched forecasts were a median of two days old at the cutoff, with a maximum of ten days.

Replacing historical-vintage observations with later revisions made the bridge’s full-period score worse and its recent-cohort score better. This measures sensitivity to data revisions under a fixed model and timestamp scheme. The August 2026 inputs are a hindsight diagnostic.

## How it works

1. Set the forecast cutoff at the calendar end of each GDP quarter. Use the Philadelphia Fed vintage labeled with that same month. The publisher collects some series around mid-month and others on the release date for that month. The archive supplies monthly snapshots, so this is a historical replay with an explicit cutoff and no claim about intraday delivery.
2. Take the prior quarter’s annualized GDP growth from that snapshot. For each monthly series, find the leading sequence of observed months in the target quarter. Compare their average level with the corresponding positions in the previous quarter, then annualize the change. For example, January–February is compared with October–November when both first two months are visible. The retrospective revision run reuses those same observation positions.
3. Fit an expanding-window AR(1) and an expanding-window ridge regression with the four monthly features. A training label must be at least two quarters earlier and have a GDP level present in the current vintage. Center and scale predictors on each training window. Choose the ridge penalty on 28 walk-forward quarters from 2008–2014. It was 0.02 out of 0.02, 0.1, 0.5 and 2.0 by validation RMSE. Keep that penalty fixed for the holdout and revision audit.
4. Score the first print on each held-out quarter. For GDPNow, make a backward date join in Atlanta’s TrackingArchives worksheet for the same target quarter. Its richer model provides a reference for how a public operational nowcast performed by the same calendar date.

Quarter rows require the lagged GDP inputs, at least one comparable month on every signal, and a Philadelphia Fed first-release target. The three omitted holdout quarters were 2019 Q1 (incomplete inputs) and 2025 Q3–Q4 (no first-release values in the downloaded Philadelphia Fed target workbook). Results reflect the scored quarters and one historical evaluation period. Adjacent quarters share macro shocks. Cohort results describe changes in error and should not be read as independent evidence of a durable advantage.

## Sources and provenance

| Source | Role |
| --- | --- |
| [Philadelphia Fed Real-Time Data Set for Macroeconomists](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/real-time-data-set-full-time-series-history) | Monthly vintages of real GDP, real personal consumption expenditures, total industrial production, nonfarm payrolls, and housing starts. |
| [Philadelphia Fed first-, second-, and third-release archives](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/first-second-third) | First-release real GDP growth target. |
| [Atlanta Fed GDPNow](https://www.atlantafed.org/cqer/research/gdpnow) | Matched historical forecast benchmark. GDPNow projects components of economic activity with a larger model. |
| [BEA GDP methodology](https://www.bea.gov/resources/methodologies/nipa-handbook) | National accounts concepts, methodology and GDP measures. |

The committed report contains computed scores, model forecasts, a public GDP statistic and simple coverage counts. Download the original workbooks from the publishers for reproduction. The archive includes no Excel source files. Source URLs and verified snapshot hashes are in [sources.json](sources.json) and [source-digests.json](source-digests.json). Publishers can update their archives. The downloader reports hash changes, and the replay regenerates the scorecard from the files on disk.

## Reproduce

Use Python 3.11 or 3.12 and curl. Expect approximately 19 MB of public downloads. The model and browser dashboard run locally.

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python download.py
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python replay.py
python -m unittest discover -s tests -v
~~~

## Interview questions

- **How do you keep later revisions out of the forecast?** Explain which archive column supplies each feature and why every training label has to be present by the cutoff. Contrast that with the fixed August 2026 sensitivity run.
- **What does the bridge do when the quarter is incomplete?** Show how it compares identical month positions in adjacent quarters and why a missing first month makes a series ineligible.
- **What would you deploy based on these results?** Explain what the recent-cohort loss and the GDPNow comparison imply. A further test would issue and timestamp forecasts prospectively, record exact release times, and score them against future first prints.
- **What explains the large error changes around 2020?** Walk through an observed quarter and compare the AR(1)’s lagged growth with the contemporaneous monthly signals. The replay illustrates timing and error. It does not identify causal effects.

Built with AI assistance. Reproduce the benchmark and describe your own contribution before presenting it.
