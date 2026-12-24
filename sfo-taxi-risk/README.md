# SFO taxi-out risk

Does regional weather help forecast the risk of a taxi-out of at least 25 minutes from gate departure to wheels-off at San Francisco International Airport? This replay makes a per-flight call **30 minutes before scheduled departure** and measures whether the extra feeds improve on a schedule-only forecast.

Open [web/index.html](web/index.html) in a browser after downloading this folder. It works offline with the committed aggregate results. Switch between the full holdout and the runway-closure cohorts, then open the calibration view to compare forecast probabilities with observed frequencies.

## Held-out results

The test scored **29,119 domestic SFO departures** from Jan 2 to Mar 30, 2024. Of those, 7,053 (24.2%) had a taxi-out of at least 25 minutes.

| Model | Brier ↓ | Log loss ↓ | Average precision ↑ | Mean predicted risk |
| --- | ---: | ---: | ---: | ---: |
| Schedule baseline | 0.1811 | 0.5513 | 36.4% | 15.1% |
| Schedule + SFO weather | **0.1743** | **0.5302** | **42.0%** | 15.7% |
| Schedule + SFO weather + Bay stations and buoy | 0.2009 | 0.7181 | 34.6% | 9.4% |

Local weather lowered Brier by 0.0068, or 3.8%, from the schedule baseline. Adding Oakland, Half Moon Bay and the buoy raised Brier by 0.0266 relative to the local model. The respective 95% paired week-bootstrap intervals for the change in Brier were [−0.0108, −0.0027] and [+0.0119, +0.0411], based on 13 weeks from this airport and season.

The full model had the best Brier in 2023 validation and the worst on the 2024 holdout. All scored 2023 flights matched an offshore observation under the timing rule, compared with 88.9% of held-out flights. Wind speed was missing from 60.0% of the matched holdout reports, versus under 0.1% in the earlier splits. During the closure cohort, observed risk was 25.7% and the full model averaged 8.6%. These are diagnostics of poor transfer. The replay cannot identify which feed or operational changes explain it.

![Held-out score table and weekly risks for the SFO forecast](screenshots/weekly-risk.png)

![Calibration plot comparing all three probability models](screenshots/calibration.png)

## What the benchmark does

1. Build a schedule baseline from carrier, local time, day of week, month, and the number of other published SFO departures within 30 minutes of the target flight’s schedule.
2. Add the latest eligible SFO surface weather report. Then add marine-exposed Half Moon Bay, nearby Oakland, and an offshore NOAA buoy as a separate, nested model.
3. Train ridge logistic regression on January–March 2022. Select the penalty by Brier score on January–March 2023 and refit on both years. Score once on January–March 2024. Each candidate uses penalties 0.002, 0.01, and 0.05. The 25-minute target and feature groups were set before scoring the holdout.
4. Use the held-out 28L runway closure, beginning Jan 18, as a cohort breakdown. The closure flag is used only to group held-out results. The paired interval resamples Monday-start calendar weeks together across models, with 4,000 draws.

The three candidates predict the same event on the same scored rows. Brier score is mean squared probability error. Average precision summarizes ranking quality across thresholds. Weekly plots compare mean predicted risk with observed frequency. Reliability bins combine flights with similar predicted probabilities.

## Source timing and exclusions

| Source | How the replay uses it |
| --- | --- |
| [BTS Reporting Carrier On-Time Performance](https://www.transtats.bts.gov/TableInfo.asp?QO_fu146_anzr=b0-gvzr&V0s1_b0yB=D&gnoyr_VQ=FGJ) | Scheduled local departures and carrier codes are features. Reported taxi-out is the label. Nearby scheduled counts include cancellations and use no actual movement times. BTS files were released after flight dates, so the retrospective schedule can differ from one visible at forecast issue time. |
| [Iowa Environmental Mesonet ASOS](https://mesonet.agron.iastate.edu/request/download.phtml) | UTC observations for SFO, OAK and HAF from routine and special reports. Allow reports at least 15 minutes old at forecast issue and at most 120 minutes old. Missing or stale reports are flagged. The archive timestamp plus lag is a publication-time proxy. |
| [NOAA NDBC buoy 46026](https://www.ndbc.noaa.gov/station_page.php?station=46026) | Offshore winds, waves, barometric pressure, and sea-surface temperature. Offshore air temperature was unavailable in the matched training observations. Allow observations 60–180 minutes old and handle documented missing codes. Buoy publication lags and archive corrections are unverified. |
| [SFO runway closure report](https://www.flysfo.com/about/media/press-releases/sfo-announces-taxiway-project-ahead-schedule-closed-runway-set-reopen) | Jan 18 is the retrospective day boundary for the closure cohort. The month blocks cover weather and operational changes besides construction. |

Conversion uses America/Los_Angeles wall time and compares source times in UTC. Unresolvable daylight-saving timestamps, cancelled flights and rows without a valid taxi-out label are excluded from scoring. January 1 and March 31 supply schedule context only, avoiding truncated 60-minute departure windows. The benchmark covers the domestic scheduled reporting population. International flights, runway assignments, tactical traffic measures and time-of-decision delivery logs are unavailable in these inputs. The closure comparison is descriptive.

Prior work used forecasts of [SFO stratus clearing](https://opensky.ucar.edu/system/files/2024-08/articles_12380.pdf) to support traffic management. This demo asks a narrower question about incremental predictive value for a domestic departure taxi-out and can be rerun from public archives.

## Reproduce

Use Python 3.11 or 3.12, curl and the pinned NumPy version. Downloads stream one at a time and retain compact SFO extracts. Allow a few minutes and a few hundred MB of network traffic. Source URLs and SHA-256 digests for the replay are in [source-manifest.json](source-manifest.json).

~~~bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python download.py
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python replay.py
python -m unittest discover -s tests -v
~~~

Raw archives and flight-level records are fetched from the public providers for your own replay. This folder contains source code, aggregate results, and screenshots. The dashboard contains no live feed or external runtime assets.

## Interview questions

- **What information could enter a prediction?** The scheduled clock and carrier, assigned calendar features, and observations that precede forecast issue by a conservative lag. Inspect the look-back cutoff in asof and trace a UTC-to-local example.
- **Why use a schedule baseline?** Carrier mix and airport departure banks can already explain predictable congestion. The same time split and model family let you measure what the weather adds.
- **What can make the weather gain fail?** Records can arrive late, local observations can capture most of the available signal, regional reports can be correlated, and runway work can change the relationship between conditions and taxi-out.
- **What would improve deployment evidence?** Capture forecast-time schedules and original report arrival logs, repeat the fixed evaluation across additional seasons and airports, and account for domestic flights that were cancelled or already departed.

Built with AI assistance. Reproduce the numbers before presenting the project and describe your own contribution explicitly.
