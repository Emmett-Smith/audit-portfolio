# Frozen civilian flight gap replay

**Question.** How far off is a horizontal position forecast after 15, 30 or 60 seconds without new reports? Replay historical London Heathrow to Zurich commercial flights. The source is already cleaned and interpolated by its authors. Add synthetic position noise and deliberately mask future positions. Reference errors are measured against that archive, with no independent survey truth.

**Whole-flight split.** Development uses 2025-04-01 to 2025-06-30. Holdout uses 2025-10-01 to 2025-12-31. In each ISO week, sort archive member names by date and file name, then select two from development weeks and three from holdout weeks at evenly spaced interior list positions. Never score a flight in both groups. No replacement after inspecting trajectory outcomes. Preserve each selected member's SHA-256 in a local manifest.

**Issue times.** Work in a flight-local horizontal tangent plane. From each flight, sample every five seconds on the archive clock during the final 18 minutes, excluding the final minute. Keep windows with exact five-second source matches throughout. Issue at three fixed offsets 180, 360, and 540 seconds into this segment. Filter each prefix from the first sample and stop at the issue point. The positions at +15, +30 and +60 seconds are used solely as reference outcomes. Segment and issue selection used the archived end time for retrospective alignment. The forecasters do not receive the end time.

**Observations.** Use perturbed position only in every model. The main noise scenario adds independent horizontal Gaussian errors with standard deviation 35 m at each sample and a 20 m standard deviation constant offset per axis per flight. A separate lower-noise scenario uses 8 m and 5 m. Noise is reproducible from the archive member and scenario. The replay does not infer practical receiver noise characteristics.

**Methods.**

- Rolling velocity fits a straight line to the last seven noisy positions and extrapolates it.
- Linear Kalman estimates two-dimensional position and velocity, with a white acceleration process.
- An interacting multiple model filter blends the linear Kalman model and an extended Kalman model with an estimated turn rate. A fixed two-state transition mixes each model and its covariance. During gaps, both models propagate using prediction steps only.

Choose the linear model's acceleration noise from 0.15, 0.4, 1.0, and 2.0 m/s² on development's 30-second mean error, separately by noise scenario. The interacting model reuses the selected acceleration noise. Turn-rate parameters and transition probabilities are fixed. Choose the stronger reference policy from rolling velocity and the linear Kalman on development's 30-second mean error.

**Evaluation.** Mean horizontal distance is pooled equally over three issues per flight. Report 15-, 30- and 60-second scores, a 2,000-replicate whole-flight paired bootstrap interval at 30 s, and the interacting filter's nominal 90% ellipse coverage. Gaussian ellipse coverage is diagnostic because a model mixture is not exactly Gaussian. A win requires at least 10% improvement in 30-second mean error in the primary scenario versus the locked baseline, with the interval below zero. The low-noise scenario is diagnostic. The replay concerns one commercial corridor, historical data and synthetic dropouts.
