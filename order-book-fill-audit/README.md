# Order-book fill audit

Run the reproduction commands below, then open `web/index.html` in a browser. The demo includes an exportable summary and a step-by-step synthetic queue.

A backtest can mark a resting order filled the moment a trade prints at its price. At a displayed bid with 120 shares ahead, a 25-share trade usually belongs to the orders already waiting. This demo takes the same hypothetical orders through three explicit policies and measures how much the resulting fill rates differ.

| Policy | Credit rule |
| --- | --- |
| First-trade fill | Mark the whole order filled on its first visible execution at the joined quote. This deliberately ignores execution size and priority. |
| Trade-only queue | Start behind displayed depth. Visible execution volume reduces that depth first. Excess execution volume fills the order. |
| Displayed FIFO | Start behind displayed depth. A cancellation ahead also reduces the queue. Executions of orders that joined later supply fill volume once the starting queue has cleared. |

## What the sample showed

Across 2,339 simulated 50-share bids with a five-second limit, the first-trade shortcut marked 312 full fills (13.34%). Trade-only marked 14 (0.60%) and displayed FIFO marked 16 (0.68%). The denominator includes 1,300 bids whose best quote moved during the window. These are model outputs on a fixed historical tape, with no observed fills for the hypothetical orders.

## Reproduce

Requires Python 3.10+ with its standard library. The demo itself needs only a browser.

Run from this folder:

```bash
sh download-data.sh
python3 audit.py data/GOOG_2012-06-21_34200000_57600000_message_1.csv data/GOOG_2012-06-21_34200000_57600000_orderbook_1.csv
python3 -m unittest discover -s tests -v
```

The script fetches the [official LOBSTER sample](https://php.lobsterdata.com/info/DataSamples.php) and verifies its checksum before extracting the CSVs. The source is Nasdaq Historical TotalView-ITCH for GOOG on June 21, 2012. Source rows and generated replay results stay local. See [LOBSTER's terms page](https://php.lobsterdata.com/termsAndConditions.php).

### Demo captures

**Historical replay.** Aggregate counts of simulated fills under each model.

![Historical replay summary](demo/historical-replay.png)

**Synthetic queue.** A step in the hand-built example illustrates how an execution affects each model.

![Synthetic queue walkthrough](demo/queue-walkthrough.png)

## Implementation and scope

- Pair each message with its post-event level-one snapshot and preserve file order for equal nanosecond timestamps. Every 10 seconds during regular hours, place an independent passive order after all rows at or before that timestamp. The full time window must fit inside the observed session.
- Track order IDs first posted at the target price after entry. While that price stays best, same-side removals of those IDs are behind the hypothetical order. Other removals draw from the starting queue. Reconcile reported events to displayed depth when the quote holds. Exclude the same trial from all three denominators on a depth or priority conflict.
- On a terminal visible execution at the joined price, credit only the recorded shares before applying the quote exit. Stop when that side’s best price changes, the market becomes invalid or halted, or the time limit arrives. The time limit is exclusive.
- The model assumes one hypothetical order at a time, zero entry latency and unchanged subsequent historical flow. It ignores hidden execution volume. Level-one visibility ends when the resting price drops out of view. Longer trials overlap on the entry grid and share market events, so those orders are dependent.
- The rates describe one day, ticker and venue under these rules. Results provide neither an estimate of realized fill probability nor a profitability measure.

## Interview questions

**Why inspect message IDs when snapshots already give depth?** A drop of 25 shares could be an execution or cancellation, ahead or behind. The queue advances only when the event and its position justify credit.

**How do you prevent look-ahead?** Choose the side and sample time ex ante, set the price using the last post-event snapshot available then, and replay subsequent rows in file order until the predeclared stopping rule.

**What happens if a better bid arrives and the old bid later gets filled?** The level-one replay stops when the old bid leaves view. For continued coverage, use deeper market-by-order data and explicitly track that price through changes in the best quote.

**How would you verify realism?** First check state reconstruction against independent top-of-book snapshots. Then compare counterfactual predictions with timestamped live order acknowledgements and fills across venues and dates, accounting for latency and priority rules.
