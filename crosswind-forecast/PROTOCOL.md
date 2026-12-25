# Protocol, written before any model was scored (Dec 24, 2026)

**Question.** At the top of each hour, how likely is a crosswind of 15 kt or more on the airport's longest runway 1, 2 and 3 hours from now? Can a mashup of station reports, neighbouring stations, the airport forecast (TAF) and NWS hourly guidance (LAMP) beat each source used alone, and beat a simple blend of them?

**Event.** Crosswind part of the wind on the true axis of the longest open runway, using the gust when one is reported. Truth is the routine report nearest the target hour, within 15 minutes. Variable wind counts in full (it is reported only when light).

**What the forecast may see.** Station reports up to the issue time, no older than 75 minutes. TAFs issued at least 5 minutes earlier. LAMP runs at least 1 hour earlier; the public archive keeps only the 00, 06, 12 and 18Z runs, so this LAMP is up to 6 hours old and weaker than the hourly one a dispatcher sees. No later corrections are known to be in the station archive, but receipt times are not stored, so this is a replay and not a live record.

**Airports.** DEN, DFW, EWR, ORD, SEA, SLC, OKC, SFO for fitting. LAS, MCI, CLE, MSP are never fitted or tuned on.

**Time.** Fit 2021-2023, choose on 2024, refit 2021-2024, score once on Jan 2025 - Nov 2026.

**Baselines.** Logistic regressions, one per lead: persistence (latest crosswind), TAF, LAMP, and a blend of all three. The blend is the one to beat.

**Model.** Gradient-boosted trees, no airport identity. Tuned on 2024 log loss over learning rate {0.05, 0.1}, leaves {15, 31}. Feature steps reported: station only, + TAF, + LAMP, + neighbours.

**Win rule.** Lower log loss **and** lower Brier score than the blend, with 95% calendar-week bootstrap intervals excluding zero, on both the eight fitted airports and the four unseen ones in the test period. Anything less is not a win.
