# Audit portfolio

**[Open it in your browser](https://emmett-smith.github.io/audit-portfolio/)**. Nothing to install. Fourteen of the demos run there.

AI-assisted research demos that test engineering and forecasting assumptions. Each project has its own setup and data-source instructions.

| Project | Question | Reproduced result |
| --- | --- | --- |
| [Turbofan forecast audit](turbofan-forecast-audit/) | How does a sensor fault change remaining-life forecasts? | Interval coverage moved from 96/100 to 71/100 under one injected offset on NASA's simulated FD001 test set. |
| [Order-book fill audit](order-book-fill-audit/) | How much does assumed queue priority change simulated fills? | One historical replay cohort produced 312/2,339 full fills under a first-trade rule and 16/2,339 under displayed FIFO. |
| [SFO taxi-out risk](sfo-taxi-risk/) | Can local and offshore weather improve a forecast of long taxi-outs? | SFO weather lowered held-out Brier from 0.1811 to 0.1743 on 29,119 domestic departures. The larger weather model scored 0.2009. |
| [First Print GDP forecast replay](gdp-first-print/) | What do archived monthly indicators add to a forecast of the first GDP release? | Across 41 scored quarters, the bridge averaged 1.96 percentage points of absolute error versus 4.02 for GDP history alone and 1.03 for GDPNow. |
| [Bearing alarm audit](bearing-alarm-audit/) | Can vibration from neighboring bearings improve 24-hour warnings? | All three rules missed the held-out damaged bearing. The combined rule raised two final-day alerts on other bearings versus six for RMS. |
| [Battery duty-cycle audit](battery-duty-cycle/) | Does capacity forecasting transfer to variable charging? | Corrected holdout MAE was 80.4 mAh for ridge and 58.6 mAh for throughput across four cells. |
| [Oslo bike stockout replay](bike-stockout-replay/) | Which bike-share stations will be empty in 30 minutes? | On 80,283 September station-hours, adding nearby stations and weather raised top-eight precision from 23.8% to 25.6%. |
| [Civil flight gap audit](civil-track-gap-audit/) | How far does a position forecast drift during a reporting gap? | With simulated noise on 42 archived flights, a turn-aware filter lowered 30-second mean error from 626.9 m to 533.8 m. |
| [Air Picture](air-picture/) | How well can a multi-target tracker coast through noisy and missing reports? | On 27,360 held-out synthetic aircraft-scans in the dense approach, a turn-aware filter cut capped error from 153 m to 102 m; adjacent ID switches rose from 68 to 74. |
| [Orbital close approach audit](orbital-risk-replay/) | Can early conjunction reports predict the final ESA risk assessment? | On 2,070 holdout encounters, extra features found 72 high-risk cases in the top 100 versus 69 for the baseline, with higher Brier loss. |
| [South Rim fire replay](colorado-fire-replay/) | Does terrain, fuel, and wind improve next-day mapped growth forecasting? | The fuller model found 120 newly mapped cells versus 128 for the distance baseline across nine held-out South Rim days. |
| [Cart–pole control audit](cartpole-control-audit/) | Which balance controller survives simulated mass and latency shifts? | LQR succeeded in 168 of 240 paired starts versus 114 for PID. Both had 44/80 rail contacts in the delay cohort. |
| [Aurora forecast replay](aurora-forecast-replay/) | Does delayed solar wind improve three-hour Kp storm forecasts? | On the corrected full-2025 holdout, solar wind reduced Brier from 0.04194 to 0.03788 on 2,920 windows. |
| [California grid price shock replay](caiso-price-shock/) | Can weather and earlier market conditions flag real-time price shocks? | On 8,856 held-out hub-hours, just four met the threshold. Both the baseline and full model caught one in their top 89 alerts. |
| [PM Lab](pm-lab/) | Can public data releases be matched to trading-time prediction market quotes? | All 15 archived September core-CPI contracts closed five minutes before the BLS release. The browser demo reproduces valid and missing quote windows with synthetic data. |
| [PM Lab weather replay](pm-lab/WEATHER_REPLAY.md) | Can station data and NWS guidance beat a prediction market on Denver's daily high? | No. On 149 held-out brackets the market's noon midpoint scored 0.4008 log loss versus 0.6326 for the weather model. |
| [Crosswind forecast](crosswind-forecast/) | Does joining four public sources improve one-to-three-hour crosswind forecasts? | Log loss fell from 0.1122 for a simple blend to 0.1041 at 8 fitted airports, and from 0.1673 to 0.1592 at 4 unseen ones. |
| [Congestion fee and taxis](congestion-fee-taxis/) | Did New York's congestion fee change taxi trips? | Can't tell. The estimate was +1.6%, while the same method was off by up to 5% on made-up dates. |

The input files are downloaded locally from their original publishers. The browser result files are reproducible locally. Screenshots show benchmark summaries and a synthetic queue example.

## Reproduce

- Turbofan uses Python 3.11+ and pinned NumPy.
- Order-book uses Python 3.10+ and the standard library.
- SFO uses Python 3.11+ and pinned NumPy.
- First Print uses Python 3.11+ with pinned NumPy and openpyxl.
- Bearing alarm uses Python 3.10+ and the standard library.
- Battery duty-cycle uses Python 3.13 with pinned NumPy and SciPy.
- Oslo stockout uses Python 3.13 with pinned NumPy, PyArrow, and scikit-learn.
- Civil flight gap uses Python 3.13 and pinned NumPy.
- Air Picture runs the offline replay in a modern browser. Its public-feed adapter, benchmark, and tests use Node 20 or newer.
- Orbital close approach uses Python 3.13, Node.js for the orbit checks, and pinned scientific packages.
- Crosswind and congestion fee use Python with pinned packages.
- Each project includes run steps, tests, and a browser demo.

These are assumption audits for learning and discussion. The turbofan result applies to one simulator benchmark. The order-book result applies to hypothetical orders on one historical tape.
