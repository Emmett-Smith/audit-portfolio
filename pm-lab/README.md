# PM Lab

A local, paper-only research terminal for Kalshi and international Polymarket. Collect public market metadata, settlement evidence, historical prices and order-book depth into SQLite. Explore probability calibration, quote behavior and costed paper execution in a browser.

## Try the offline demo

From the project directory, Python 3.11 or newer is enough to launch the demo. It uses the standard library and generates an isolated SQLite database.

```bash
python3 -m pm_lab --db data/release-demo.sqlite seed-release-demo
python3 -m pm_lab --db data/release-demo.sqlite serve
```

Open [Release reaction](http://127.0.0.1:8776/#releases). Start with the autumn inflation contract, change the time window, then select the contract that closes before publication. The demo includes three synthetic contracts and works without venue access. Use an empty database path on the first run. To replay an existing demo database, run only the second command.

![Release reaction with a synthetic CPI publication](screenshots/release-reaction.png)

The release view shows the latest pre-release and first post-release two-sided midpoint from each feed. Time windows are 15 minutes, 1 hour, 4 hours or 12 hours on either side. The comparison requires both quotes from the same feed and omits one-price candles, quotes at the release second and quotes at or after the recorded close or first known settlement. Archived samples and recorded books appear separately. Releases use the supplied publication clock and revisions keep their own time. A market-to-series mapping added later supports retrospective analysis.

**Real-data check.** At 12:30 UTC on October 14, 2026, the BLS published September headline inflation of 3.7% year over year. We aligned that release with the 15 archived Kalshi September core-CPI threshold contracts as related market context. All 15 closed at 12:25 UTC. Four had usable quotes in the preceding 12 hours, and zero had eligible quotes after publication. A before-and-after move is unmeasurable on this sample. The screenshot illustrates the synthetic demonstration only. [BLS release](https://www.bls.gov/news.release/archives/cpi_10142026.pdf)

For your own sample, import a CSV of timestamped releases and link its series to an existing market:

```bash
python -m pm_lab import-csv releases.csv
python -m pm_lab bind kalshi CONTRACT_ID BLS 'Headline CPI YoY (%)'
```

Quote movements are descriptive. A forecast requires a separate holdout with published features and a price baseline. See [the project entry and interview notes](LINKEDIN.md).

## From threshold odds to an outcome distribution

Open [Threshold curves](http://127.0.0.1:8776/#ladders) with the demo server running, then drag the timeline. The synthetic core-CPI example shows what happens when the odds of exceeding 3.0% sit above the odds of exceeding 2.8%. The chart shows the bid, ask, midpoint, and fitted exceedance curve. The right panel shows the implied probability of each interval, with both tails left open.

![Threshold replay in the browser using seven simulated CPI contracts](screenshots/threshold-curves.png)

The implementation uses pool-adjacent-violators isotonic regression. It merges out-of-order adjacent blocks until the equal-weight least-squares fit is nonincreasing. Consecutive differences give the probability of each intermediate range. Exact quote and availability timestamps, a single feed, identical normalized settlement wording, and a shared close time are required. Rule matching is limited to the supported macro families and uses the stored terms retrospectively. A harder strike's bid above an easier strike's ask is shown separately as a quote conflict. Displayed quotes alone do not establish executable size, costs or simultaneous fills.

**Historical check.** On the local archive, two events (September core CPI and October advance GDP) produced 22 scored strikes. We used the latest synchronized snapshot 24–48 hours before the recorded close. July headline CPI lacked an eligible snapshot. With equal weight per event, Brier was 0.0518974 raw and 0.0518965 fitted. The absolute change was less than 0.000001. The squared-error projection necessarily ties or improves Brier when the settled threshold outcomes are monotone. This check measures how much the structure corrects these quotes and gives no independent evidence of forecast skill. The offline demo uses synthetic data, and the local quote archive is excluded from the release bundle.

## Compare Bitcoin calls with threshold-market odds

The [BTC odds surface](http://127.0.0.1:8776/#options) replays a simulated option chain and binary quotes as a rotatable 3D surface. Scrub time, compare the probability layers, and switch to a case based on a real expiry mismatch. Start with `python3 -m pm_lab --db data/btc-demo.sqlite serve`. The public Kalshi example settles 30 minutes after Deribit using a different index and averaging window. The tool blocks gap reporting for those terms.

![PM Lab BTC odds surface with synthetic market prices](screenshots/btc-odds-surface.png)

[Replay controls, data schema, scoring protocol, and interview questions](OPTION_SURFACE.md). No market performance is reported because the local archive has no eligible option-chain overlap.

## Replay weekly forecasts

The [Walk-forward replay](http://127.0.0.1:8776/#forecast) has a weekly slider, calibration heatmap, and a settlement audit. Start it offline with `python3 -m pm_lab --db data/forecast-demo.sqlite serve`.

![Walk-forward dashboard with synthetic quotes and outcomes](screenshots/walk-forward-replay.png)

On 454 Kalshi contracts across 61 events, weekly calibration lowered event-weighted log loss from 0.10285 to 0.08906 on the local chronological check. The paired Brier range crossed zero. The historical sample was concentrated in one decision week. See [run instructions, limitations, and interview questions](WALK_FORWARD.md).

## Run locally

Python 3.12 is recommended. The collectors, SQLite storage, outside CSV joins and dashboard use the standard library. NumPy powers the research and archive imports. Pandas and PyArrow read Strategy Lab’s parquet cache.

```bash
cd ~/pm-lab
uv venv --python 3.12
uv pip install -r requirements.txt
source .venv/bin/activate
python -m pm_lab status
python -m pm_lab serve
```

Open [PM Lab](http://localhost:8776/). The optional research dependencies are required for building a forecast report.

The default database and report live under `data/` and are ignored by Git. Use `--db /path/lab.sqlite` before a subcommand and `study --output` or `serve --report` to work with a different run.

## Collect and reproduce

Run collectors by hand. Kalshi starts at most one request per 1.05 seconds across PM Lab processes on the Mac, reserving headroom for the other jobs sharing the IP. A Kalshi 429 stops the manual run. Start with a small universe and expand deliberately. Completed market batches remain in SQLite if a run stops partway through.

```bash
# Rebuild the existing datasets from the sibling repositories.
python -m pm_lab import-kpm --stride-hours 4
python -m pm_lab refresh-kalshi
python -m pm_lab import-kpm-poly --stride-hours 4
python -m pm_lab import-strategy
python -m pm_lab collect-kraken --hours 48

# Bounded discovery plus occasional manual snapshots.
python -m pm_lab collect kalshi --series KXBTC --limit 6 --books 3 --history 3
python -m pm_lab collect polymarket --limit 6 --books 3 --history 3
python -m pm_lab collect polymarket --status closed --limit 20 --books 0 --history 0
python -m pm_lab snapshot polymarket 559651
python -m pm_lab history kalshi GOVPARTYRI-26-KBLO --start 2026-11-02T00:00:00Z --end 2026-11-05T00:00:00Z
python -m pm_lab history polymarket 559651 --days 2

# Recompute the report. Keep the initial cutoff fixed for comparable results.
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pm_lab study --split 2026-10-20T00:00:00Z

# Evaluate December decisions with the same training cohort.
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python -m pm_lab study \
  --split 2026-10-20T00:00:00Z --decision-start 2026-12-01T00:00:00Z \
  --output data/report-december.json
```

`collect --status archive` reads Kalshi’s historical market catalog. `refresh-kalshi --ids ...` checks both current and archived records. Polymarket Gamma supplies metadata and confirmed results, public CLOB supplies outcome-specific depth, and Data API v2 supplies price history. Book captures preserve both outcomes. History is stored separately from captured books, with configurable page bounds and no imputed size.

## Data timing

- **Quotes and books.** Decision time is when the recorder had the quote. Historical candles and bucketed prices are available in the explorer and coverage counts. The forecast and fill engine use two-sided recorded quotes for decisions and displayed depth for execution.
- **Settlement.** Use Kalshi’s official settlement timestamp where supplied. For Polymarket, require a resolved oracle status and a valid payout pair. Availability begins at first observed resolution. Trading close and expected expiration are separate clocks.
- **Outside data.** `import-csv` accepts `source,series,valid_ts,available_ts,value`. Timestamps need a UTC offset. Set `available_ts` to a known release time for that specific vintage. `bind VENUE MARKET_ID SOURCE SERIES` records when a link became available. `asof VENUE MARKET_ID TIMESTAMP` returns the latest eligible vintage and its timestamps. A later revision is invisible to an earlier decision. Adjusted Strategy Lab parquet and completed Kraken bars enter at their observed import time, with stale values suppressed.
- **Legacy archive.** The four-hour sample keeps the first recorded quote in each UTC bucket per market. Polymarket quote reuse requires the venue’s literal YES/NO contract with YES first and a genuine two-sided quote. The matching project’s cross-venue alignment plays no role in scoring or settlement. Polymarket display categories use venue categories when present and recognized fee families where applicable.

## Research methodology

1. Pick a UTC training cutoff and optional later decision start. Fit only on binary results available at the cutoff. Score the first eligible held-out quote per market once its result is known. Remove training events that appear in the test cohort.
2. Compare regularized logistic calibration and quote-context forecasts with the market midpoint on identical contracts. A release-aware model needs sufficient training data with eligible releases. The report includes log loss, Brier, and paired 95% event-cluster bootstrap ranges.
3. Calibration stratifies by venue, category and realized time to close. Each market contributes at most one quote per horizon. Those retrospective horizons are descriptive, so the reporting strata cannot enter the forecasting model. The difference between YES frequency and midpoint is a calibration residual. A positive residual alone says nothing about fillable value.
4. Microstructure reports displayed spread percentiles, recording intervals, near-touch depth and signed imbalance against the subsequent midpoint only when repeated snapshots support it.
5. Replay applies one preselected quote-context signal per market. It walks the first eligible later book after a delay, caps orders by displayed size and paper cash, and requires the price plus venue fees to clear the probability buffer. Kalshi uses the stored series taker rate and a conservative cent-aligned balance. Polymarket uses the captured market rate, exponent and five-decimal fee precision. A price level approximates a fill, so queue position and matching-engine fills are unobserved. Settlements release cash on their availability clock. Open positions use recent liquidation depth after fees, with uncovered size valued at zero. USD and USDC share a paper ledger at parity.

PM Lab focuses on forecast measurement, market-data quality, and paper execution. The optional archive imports expect locally collected data in the documented input formats.

## Verified on the imported sample

- **Kalshi.** 971 scored markets across 293 events after the Oct 20, 2026 cutoff. Market log loss was 0.1467 and Brier was 0.0391. Logistic calibration scored 0.1413 and 0.0387, with a paired log-loss difference of −0.0053 (95% event-cluster range −0.0070 to −0.0034). Quote context improved log loss but its Brier difference was inconclusive.
- **December-only check.** On 377 Kalshi markets, the same training cohort produced log loss of 0.0816 for logistic calibration and 0.0806 for quote context, versus 0.0873 for the market. Both also improved Brier on this slice.
- **Polymarket.** 451 scored markets across 208 events, with baseline log loss 0.1513 and Brier 0.0393. Historical first-observed resolution times leave zero usable training labels at the cutoff.
- **Execution.** Zero eligible historical paper fills. The archived quote panel provides no qualifying depth along the replay’s timing window. The split overlaps data explored in prior KPM work, making this a time holdout for these models and an already familiar research period. No trading edge is established.

Run the focused regression tests with `python -m unittest discover -s tests -v`. Provider contracts are documented by [Kalshi API](https://docs.kalshi.com/), [Kalshi fee rounding](https://docs.kalshi.com/getting_started/fee_rounding), [Polymarket market data](https://docs.polymarket.com/market-data/prices-order-books), [Polymarket fees](https://docs.polymarket.com/trading/fees), and [Kraken OHLC](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/).

## Live terminal and wallet tracker

The dashboard reads live recorder data every three seconds. The recorder runs for a bounded session and writes each displayed-depth snapshot to SQLite. Start it with **Record for 90s** in the dashboard or by running the CLI. Use `--venue polymarket` if Kalshi is consuming the shared public allowance elsewhere.

```bash
python -m pm_lab import-matches
python -m pm_lab watch-market polymarket 559651 1068346
python -m pm_lab record-live --seconds 180 --interval 12 --pairs 4

# Freeze the public ranked board first, then collect only later copy signals.
python -m pm_lab wallet-freeze --period month --limit 10
python -m pm_lab wallet-refresh --cohort 1
python -m pm_lab record-live --venue polymarket --seconds 180 --wallet-cohort 1
python -m pm_lab wallet-replay --cohort 1

# Reproduce the first recorded paper session at its close.
python -m pm_lab wallet-replay --cohort 1 --asof 2026-12-25T05:45:22Z
```

The cross-venue scanner imports name-matched candidates from `~/kpm-quant/matches.json`. Open either book beside the comparison. The scanner requires books within 90 seconds of now and 20 seconds of each other, then walks available asks for equal size on both legs and applies each venue’s captured taker fees. It reports the best observed costed gap and the loss if the payouts disagree. A candidate is provisional until someone checks both resolution texts, time zones, exact outcomes, and exception clauses.

Use `review-match KALSHI_TICKER POLYMARKET_ID --status reviewed --polarity same --reason '…'` after reading both stored rule texts, `--status provisional` where the terms leave basis risk, or `--status rejected` for a material discrepancy. `--polarity inverse` marks exact complementary propositions. Reviewed status is invalidated when the stored rule terms change. Matching predictions and simultaneous displayed quotes provide a comparison for research, with settlement basis and leg risk still present.

The wallet tracker freezes the actual public leaderboard and its observation timestamp. Position snapshots are separate from copy signals, and show the largest 30 reported open holdings per wallet. Public board P&L is selection data and may include combos. A paper copy enters only from native trades after the freeze and requires a verified outcome token and an order book recorded after the signal first arrived. By default it gives each wallet $1,000 in independent paper cash, waits 15 seconds, allows 75 more seconds for displayed depth, caps entries at 25 shares, and refuses fills more than 3¢ away from the observed wallet price. The replay applies captured fees, limits sells to copied inventory, preserves cash, and stops multiple orders from reusing the same displayed depth in the same account. An open position with partial or stale marks shows an equity floor; P&L appears only with complete marks. The valuation selector can reproduce the end of any recent capture. The terminal can replay the corresponding books and chart the synchronized net gaps. Provider pagination limits and delayed wallet trade notifications are visible in the tracker.

The frozen cohort had 14 observed post-selection trades across three Polymarket sessions. Six simulated fills across two wallets marked at **−$1.73 after fees** at 05:50:27 UTC on December 25. All three copied positions were still open. The short sample verifies execution plumbing and leaves profitability unresolved.

After Kalshi’s rate limit cleared, a two-minute run recorded 140 book sides across both venues. Bitcoin versus gold differed by price benchmarks and tie terms, and the Maxwell pardon contracts differed by eligibility windows. Both are marked rejected. The Somaliland recognition match remains provisional. Seven synchronized snapshots showed the best direction at roughly **−0.70¢ per share after fees** for 25 contracts. Total depth captured across the four verification runs was 846 book sides.
