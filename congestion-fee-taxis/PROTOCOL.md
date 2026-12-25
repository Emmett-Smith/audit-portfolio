# Protocol, written before any forecast was scored (Dec 24, 2026)

**Question.** After New York's congestion fee began on January 5, 2025, did yellow-taxi trips touching the fee zone (Manhattan south of 60th Street) differ from what they would have been? A counterfactual is only worth reading if the method that makes it can forecast ordinary periods.

**Outcome.** Daily yellow trips that start or end in the zone. **Main series: street-hail and other metered trips only** (payment type recorded). Trips booked through apps (payment type 0) grew quickly for reasons unrelated to the fee, so they are reported separately.

**Fake start dates.** Every second Monday. From each one, use only taxi data before it to predict the next 12 weeks day by day. Choose settings on 2023 dates; test once on 2024 dates whose 12 weeks end before January 5, 2025.

**Baselines.** (1) Same weekday 52 weeks earlier, scaled by the last 8 weeks' growth. (2) The same, scaled by how trips entirely outside the zone changed on the same days.

**Model.** Ridge regression on log trips: weekday, holidays, yearly cycle, trend, actual weather, with or without outside-zone trips, then a level correction from the last 4 weeks. Tuned: ridge {0.1, 1, 10}, outside trips {no, yes}. Weather and outside trips are the real later values, so this is a what-if estimate and not a true forecast.

**Win rule.** Lower average daily percentage error than the better baseline on the 2024 dates, with a 95% interval below zero when resampling runs of six neighbouring start dates (their windows overlap).

**Effect.** Real minus predicted over the 12 weeks from January 6, 2025, set against the spread of the same number at all the fake dates. If it is inside that spread, the answer is "can't tell".
