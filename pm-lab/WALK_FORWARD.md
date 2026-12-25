# PM Lab walk-forward replay

Open [Walk-forward replay](http://127.0.0.1:8776/#forecast) after starting the terminal with Python 3.11 or newer.

```bash
python3 -m pm_lab --db data/forecast-demo.sqlite serve
```

Select a decision week in the heatmap or move the slider with the arrow keys. The heatmap shows the weekly calibration adjustments in percentage points. Switch the score between Brier and log loss. The selected week lists the last training label available at its cutoff and a chronological sample of up to 12 decisions. The built-in example is deterministic and synthetic.

![PM Lab browser screenshot with the simulated weekly calibration replay](screenshots/walk-forward-replay.png)

## How the forecast is made

- The decision uses each contract's first observed eligible two-sided quote in the selected archive feed. The midpoint is the baseline. A quote needs a timestamp at or before its recorded availability and must precede both the recorded market close and the first known outcome.
- For every seven-day fold, compare a calibration model with the initial training cutoff and one whose cutoff advances weekly. Both discard training contracts from events represented in that week's test set. The initial-cutoff model keeps the date fixed and repeats that same event purge each week.
- Calibration divides prices into ten bins. In each bin, calculate the event-weighted sum of `outcome - midpoint` and divide by its total weight plus 20. Each training event has total weight one across its contracts. Add the resulting correction to the test contract's midpoint and clamp to 0.001–0.999. The 20-event prior shrinks sparsely sampled bands toward a zero correction.
- A training label requires a binary payout available strictly before the model cutoff. The first outcome can use a documented public settlement timestamp. Changes to a prior result become available only when the archive records the changed payout. Models require at least 15 training events. Scoring uses only binary outcomes available before the evaluation cutoff and scores all three forecasts on the same decisions.
- Average contract losses within each event, then average events equally. Compute paired percentile ranges by resampling whole events 800 times. This retains correlated outcomes within events. Dependence across events, such as related series or releases on the same date, can make those ranges too narrow.

## Observed check

Using the local public quote archive, the weekly refit scored 454 of 812 Kalshi decisions across 61 events. Scores average events equally. The October 26 to December 21 window included four weeks with zero eligible first quotes, and 381 of 454 scored contracts came from the week beginning November 30. The selected Polymarket feed produced zero eligible first quotes in this window. No Polymarket comparison was available.

| Forecast | Brier | Log loss |
| --- | ---: | ---: |
| Market midpoint | 0.02554 | 0.10285 |
| Initial cutoff calibration | 0.02466 | 0.09414 |
| Weekly refit | 0.02448 | 0.08906 |

The weekly refit reduced event-weighted log loss by 0.01380, with a 95% event-bootstrap range of −0.01971 to −0.00766 for the paired difference. The Brier difference was −0.00106, with a range of −0.00310 to +0.00107. The log-loss difference against the initial-cutoff model was −0.00509, with a range of −0.00686 to −0.00296. This was a chronological retrospective check on a familiar, incomplete archive. Its first observed quotes can be far from actual listing and its archived market metadata may incorporate later edits. The sample leaves prospective performance and trading profitability unresolved.

To repeat the check once you have a populated PM Lab database:

```bash
python3 -m pm_lab --db data/lab.sqlite walk-forward --venue kalshi \
  --source kpm-snapshot-4h --start 2026-10-26T00:00:00Z \
  --end 2026-12-21T00:00:00Z --asof 2026-12-25T12:00:00Z \
  > data/walk-forward-kalshi.json

python3 -m pm_lab --db data/lab.sqlite serve \
  --forecast-replay data/walk-forward-kalshi.json
```

The ZIP and GitHub demo include the synthetic replay. The archive and row-level historical report stay local.

## Interview questions

- **Why purge related contracts?** A shared event can reveal the same outcome across related contracts. Purging the event prevents training on sibling outcomes in the same test week.
- **Why use two cutoffs?** The market midpoint measures whether the correction helps. The initial-cutoff calibration helps distinguish the effect of recalibrating as new results arrive.
- **Why can log loss improve more clearly than Brier?** Log loss strongly penalizes confidently wrong predictions. A small correction near the tails can improve it appreciably while making a small change in squared probability error.
- **What should a prospective run freeze?** The feed, market inclusion rule, forecast cutoffs, hyperparameters, outcome handling and baseline. Capture the outcome publication clock and group related events before reading the scores.
