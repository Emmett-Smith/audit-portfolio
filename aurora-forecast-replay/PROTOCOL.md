# Frozen three-hour geomagnetic forecast

**Call.** At 30 minutes before a UTC three-hour Kp window begins, forecast whether the definitive GFZ Kp for that window will be 5 or higher. This is a planetary geomagnetic event and does not give local aurora visibility.

**Input clocks.** Use GFZ's separate archived nowcast WDC files for predictors, and keep definitive values for outcome verification. Treat a nowcast block as available two hours after its end. NASA OMNI hourly magnetic and solar-wind samples are archived, bow-shock-shifted retrospective estimates. Use only hours that completed at least one hour before each issue. These two delays enforce the replay's assumed availability; they are not an archive of the live delivery times or real-time data revisions.

**Development and holdout.** Fit candidate policies in 2020–2023, select the stronger Kp-only baseline on calendar 2024 Brier loss, then refit through 2024. Score once on 2025. Restrict training and scoring to rows with an eligible lagged nowcast and definitive label. Models use no definitive Kp as a feature.

**Policies.** Calibrated persistence estimates event frequency from the last eligible GFZ nowcast bucket, Laplace-smoothed. A Kp-history tree model adds prior nowcast levels and simple recent summary statistics. The full tree adds OMNI field strength, GSM Bz, wind speed, density, pressure and a southward-field × speed coupling proxy from earlier eligible hours. Both tree models use the same fixed settings. Keep missing solar-wind values as unknown.

**Metrics.** Report Brier score, log loss, average precision, and common-row count for every comparison. Use contiguous seven-day circular blocks to bootstrap Brier differences (2,000 draws). The full model passes if its Brier loss improves at least 5% relative to the locked baseline, average precision improves, and the upper paired interval bound is below zero.

**External reference.** For January, April, July and October 2025 compare rankings with the latest NOAA 3-Day Geomagnetic Forecast text issued by each cutoff. Score average precision of NOAA's deterministic three-hour Kp versus the model on matched rows, with coverage. NOAA supplies a point value here, which does not directly provide a probabilistic Brier comparator. The date-selection months are frozen in advance.
