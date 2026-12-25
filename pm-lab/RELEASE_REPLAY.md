# Release reaction replay

Use the publication clock to step through the quotes the recorder could see. The release value appears at publication. The outcome is a descriptive price comparison, and the prior-day movement provides a reference for ordinary drift.

## How the comparison works

1. Define publication from the original release in UTC. Keep the observation period, publication time, quote timestamp, and quote availability separate.
2. In a symmetric 15-minute, one-hour, four-hour, or 12-hour window, look for the last eligible pre-release quote and the first eligible post-release quote from the same feed. Exclude the publication second, invalid or one-sided quotes, delayed pre-release quotes that would appear post-release, and all observations at or after the earlier of recorded close and settlement availability.
3. Subtract midpoints. Show the bid/ask range from post bid minus pre ask to post ask minus pre bid. The range describes endpoint prices and does not estimate return, executable size, or causal effects.
4. Use the same contract and feed at the same UTC time 24 hours earlier. Show the previous-day change when that window has both quotes. Other announcements, liquidity differences, and time to expiration can move prices on either day.

The synthetic inflation replay has a 43% pre-release midpoint and a 66% midpoint on its first fresh quote 35 seconds later. The displayed price range is +20 to +26 percentage points, and the previous-day midpoint moved +1 point. The screenshot is from the running browser demo.

## Historical coverage

The manifest specifies the venue, exact event ID and original government publication time. The audit includes every archived contract under each ID, including contracts with no valid quotes. The window selector also updates the historical coverage summary.

| Official publication | Contracts | Closed by publication | Open with no eligible pair |
| --- | ---: | ---: | ---: |
| July headline CPI, Aug 12 at 12:30 UTC | 10 | 10 | 0 |
| September core CPI, Oct 14 at 12:30 UTC | 15 | 15 | 0 |
| Q3 advance GDP, Oct 29 at 12:30 UTC | 7 | 0 | 7 |

The GDP contracts remained open at the embargo timestamp according to the stored metadata. Four had a usable pre-release quote within four hours, and none had a fresh post-release quote before close or settlement. Four September CPI contracts had a usable pre-release quote within 12 hours. Three releases and sparse quote coverage yield no historical reaction estimate. These counts describe the local archive and should not be treated as complete venue coverage.

![Historical coverage table with 32 Kalshi contracts](screenshots/release-missing-coverage.png)

Run the audit on a populated local archive. The public release manifest and derived counts are bundled. The raw quote archive stays local.

```bash
python3 -m pm_lab --db data/lab.sqlite release-audit research/macro-publications.csv
```

[BLS July CPI](https://www.bls.gov/news.release/archives/cpi_08122026.htm) · [BLS September CPI](https://www.bls.gov/news.release/archives/cpi_10142026.pdf) · [BEA advance GDP](https://www.bea.gov/news/2026/gdp-advance-estimate-3rd-quarter-2026)

## Interview questions

- **Why does source time matter after a release?** A quote arriving after the news can still have been formed beforehand. The post-release filter checks both clocks.
- **Why does the study exclude single-price candles?** A candle smooths the path and gives no contemporaneous two-sided price range for the comparison.
- **What would justify a forecasting claim?** Define an untouched cohort, collect both sides of the release with sufficient cadence, freeze the feature and entry clocks, and score the forecasts against the same contemporaneous market midpoints. Treat thresholds in one event as dependent.
- **What can the previous-day reference establish?** It puts the size of a move in context. It cannot isolate the effect of the release.
