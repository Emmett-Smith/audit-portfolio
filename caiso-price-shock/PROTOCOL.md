# Frozen CAISO spread shock replay

**Call.** An hour before a target hour begins, estimate the probability that the twelve five-minute real-time prices at NP15, SP15 or ZP26 average at least $75/MWh above the same hub's day-ahead price. Require all twelve intervals. The target is an archived wholesale-price spread and the exercise takes no positions.

**Issue clocks.** Use OASIS day-ahead LMP, day-ahead congestion and CA ISO-TAC day-ahead demand from the market cycle scheduled on the previous local day. The archived files are historical values rather than an original publication-version history. For real-time features, require an observation hour to end at least 60 minutes before forecast issue, so the latest eligible real-time hour starts three hours before the target hour. Weather uses latest observed METAR at each hub's regional airport with a 20-minute delivery allowance, and excludes reports more than two hours old.

**Months and split.** Download May–August 2024 and May–August 2025. Develop on May–July 2024, select the strongest simple policy on August 2024 by mean pooled Brier loss, refit through August 2024, and test on all four months of 2025. Time coverage and event counts are reported on the same rows across all methods. Keep missing optional features as unknown.

**Policies.** Calendar climatology uses training-only event frequencies by local time band and hub. Day-ahead adds target prices, congestion, demand and evening loading changes. Lagged market adds earlier real-time spreads and congestion at the three hubs. Full also includes prior regional METAR temperature and wind. Use identical fixed tree settings for all three feature-based variants.

**Metrics.** Report Brier, log loss, average precision and top-1%-alert precision. Bootstrap the full-minus-baseline Brier difference with seven-day blocks to account for shared within-week conditions. A pass requires over 5% Brier improvement, an interval below zero, and improved average precision. Report under the 2025 mix of hubs and months. The active market environment and revisions can differ from this archive replay.
