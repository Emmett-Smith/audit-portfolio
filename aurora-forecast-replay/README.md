# Aurora forecast replay

Can solar wind improve a forecast of planetary geomagnetic storm conditions? This replay issues three-hour Kp forecasts using GFZ's archived nowcasts, lagged NASA solar-wind reports, and a full calendar-year holdout. It compares with NOAA's issued forecasts on a documented subset.

Download the project and open [web/index.html](web/index.html). Choose a UTC day and window to compare issue-time probabilities, NOAA's point forecast where available, and the definitive Kp that followed.

![2025 geomagnetic forecast replay and held-out metrics](screenshots/holdout.png)

## Corrected 2025 holdout

The replay scored all **2,920** three-hour windows, including **156** with definitive Kp ≥5. The models trained through 2024. The 2024 validation set selected calibrated persistence as the stronger simple reference.

| Policy | Brier ↓ | Log loss ↓ | Average precision ↑ |
| --- | ---: | ---: | ---: |
| Calibrated persistence | 0.04194 | 0.15588 | 32.4% |
| GFZ Kp history | 0.04223 | 0.15873 | 34.7% |
| Kp history + NASA solar wind | **0.03788** | **0.13744** | **45.2%** |

The full model passed the preset rule on the corrected replay. Brier loss fell 9.7% versus persistence, with a seven-day block interval of −0.00776 to −0.00062 for the absolute loss difference. Average precision rose by 12.8 points.

All 984 windows in the four preselected months matched a NOAA forecast issued before the cutoff, using the latest eligible archived report. On those rows, average precision was 30.0% for the solar-wind model, 24.7% for calibrated persistence, and 13.9% for NOAA's issued deterministic Kp ranking. This comparison uses the specific short-horizon classification target. The broader NOAA forecast has a different publication cadence and serves additional operational goals.

![October window with a matched issued NOAA forecast](screenshots/noaa-issue.png)

## Information clocks

1. The forecast issues 30 minutes before the verifying UTC window begins.
2. GFZ nowcasts can enter only after the previous block ends and a further two hours elapse. Definitive Kp supplies the label.
3. NASA OMNI input hours must finish at least one hour before issue. OMNI reports are retrospectively processed and shifted to near-Earth timing. The replay models a delivery lag; it has no record of the original reported values as first delivered.
4. NOAA's explicit issue time gates each eligible forecast. Some archive days hold one report while the current product can update more often.

The [data-quality note](DATA-QUALITY.md) records the first incomplete evaluation and the fixed-width date correction. The corrected run preserves the original cutoffs and choices and reuses the 2025 holdout. Kp measures global disturbance. The schematic Earth is a visual indicator of the current sample, and the data do not measure local aurora viewing conditions.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python sources.py
shasum -a 256 -c sources.sha256
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python replay.py
```

- [Frozen protocol](PROTOCOL.md)
- Matzka et al. (2021), Geomagnetic Kp index, GFZ Data Services, CC BY 4.0. [Distinct definitive and nowcast archives](https://doi.org/10.5880/Kp.0001)
- NASA Space Physics Data Facility, hourly OMNI2 solar wind and magnetic field. [Format and data](https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/)
- NOAA Space Weather Prediction Center and NCEI, issued three-day geomagnetic forecast archive. [Source](https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/geomag_forecast/)

## Interview prompts

- Why keep a provisional index distinct from the definitive label?
- Walk through the precise observations eligible for one forecast issue, explaining the past-bin lag.
- Why bootstrap blocks of days instead of individual windows?
- What can shift between retrospective OMNI processing and a deployed real-time feed?

Built with AI assistance.
