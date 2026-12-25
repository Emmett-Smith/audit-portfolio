# BTC odds surface

Run `python3 -m pm_lab --db data/btc-demo.sqlite serve` and open [BTC odds surface](http://127.0.0.1:8776/#options). No account, external data or Python dependencies are needed for this view. Use the time slider to move the cream cross-section and the rotation slider to change the viewing angle. Switch between options-implied probability, the binary midpoint and their difference.

![Options-implied probabilities for 13 strikes at the selected time in the browser replay](screenshots/btc-odds-surface.png)

## The comparison

Two call prices approximate the odds that BTC finishes above a strike. Buying the lower-strike call and selling the higher-strike call creates a payoff that ramps from zero to the strike width. Dividing the spread's present value by the strike width and a supplied USD discount factor gives an average risk-neutral exceedance probability across the interval. This is a secant across strikes. It need not equal the probability at the centre strike.

The implementation uses the immediately adjacent quotes on both sides of the binary strike, plus the call quote at the strike. The midpoint spread estimates the probability. The lower bound uses the middle bid minus the upper ask. The upper bound uses the lower ask minus the middle bid. After normalizing each side by its own strike width and the same discount factor, the right-hand spread bounds the probability from below and the left-hand spread bounds it from above, assuming all prices value the same payoff under one pricing measure. The bounds reflect the quotes and strike grid. They are neither statistical confidence intervals nor executable quotes. An inconsistent bracket remains blank.

The inputs must already be normalized to USD pricing for a payoff of one USD per dollar of intrinsic value on one BTC. Coin-settled options require documented numeraire conversion at a synchronized spot price and an explicit discount convention before import. This tool does not convert native option quotes or align benchmarks. It assumes a strict `settlement > strike` binary definition. Review that definition and all fallback and cancellation terms before creating an input.

## Why the reference contract fails the match

Deribit settles inverse BTC options at 08:00 UTC using a 30-minute average of its index. Kalshi's Dec. 18 series advertised around that expiry instead settled at 08:30 UTC using the final minute of CF Benchmarks BRTI. The quotes on screen are synthetic. The terms and timing are based on the linked public example. The tool disables gaps and excludes the event from scoring when the index, expiry, or averaging window differs. Matching these three fields is a necessary check. Manual review of the complete contracts remains part of data preparation. [Deribit inverse options](https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options) · [Kalshi event](https://api.elections.kalshi.com/trade-api/v2/events/KXBTCEVENT-18DEC260330) · [Kalshi BTC terms](https://assets.kalshi.com/contract_terms/BTC.pdf)

![Mismatch scenario with quote gaps disabled because the indexes, times and averaging windows differ](screenshots/btc-settlement-mismatch.png)

## Bring point-in-time quotes

Pass `--options-replay paired-quotes.json` after `serve`. Provide a JSON array of event objects with the following fields.

| Field | Format |
|---|---|
| `event`, `label` | Unique event ID and display name |
| `synthetic` | Boolean provenance flag |
| `option_terms`, `binary_terms` | Objects with `benchmark`, `expiry` (Unix seconds), and `window` (seconds) |
| `frames` | Array of objects with decision timestamp `at`, USD `discount` in (0, 1], `calls`, and `binary` |
| Each quote | `strike` in USD, `bid`, `ask`, exchange timestamp `ts` and first recorder availability `available`, in Unix seconds |
| `settlement` | Optional object with official underlying `value` and first availability `available`, in Unix seconds |

Each frame has at most one quote per strike and product. Binary quotes use prices between 0 and 1. Calls are in normalized USD. A quote must be already available, at most 120 seconds old, and synchronized within 30 seconds of the other three quotes in the comparison. Preserve source and timestamp provenance upstream. The browser makes no use of settlement labels.

Score an explicitly held-out period using the last recorded frame between 20 and 28 hours before expiry. Both sources receive the exact same strikes and outcomes. Brier scores are averaged within each event, then equally across events. The command reports why it excluded an event. It skips synthetic events and outcomes unavailable at the evaluation cutoff.

```bash
python3 -m pm_lab option-score paired-quotes.json \
  --start 2026-10-01T00:00:00Z --asof 2026-12-25T00:00:00Z
```

**Observed coverage.** PM Lab's local archive held six `KXBTC` contracts for one expiry, zero `KXBTCEVENT` contracts and no joined option-chain archive. The public Dec. 18 reference fails the terms comparison. Zero observed events were scored. The simulation checks the tool's behavior, and forecast performance remains unknown. [Tardis sample availability](https://docs.tardis.dev/historical-data-details/deribit)

## Interview questions

- **Why use a call spread?** Its normalized payoff averages threshold indicators across nearby strikes. Narrower strikes reduce averaging bias and can amplify errors in the quoted premiums.
- **Why keep both quote and availability timestamps?** A quote can arrive after a forecast would have been issued. Checking both times blocks look-ahead from that delay and carries stale quotes as gaps.
- **Does an options-implied value predict frequency?** It is a risk-neutral price-derived probability. Field performance requires an independent set of settlements and the binary midpoint on those same contracts.
- **Can a large gap be traded?** It is a probability comparison. Differences in settlement, fees, spreads, funding, size and fills can dominate the midpoint gap.
