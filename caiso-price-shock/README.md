# California grid price shock replay

Can day-ahead market information, earlier real-time conditions, and airport weather rank the hours when California wholesale prices jump? The replay forecasts a real-time hourly average at least $75/MWh above the corresponding day-ahead price at NP15, SP15, and ZP26.

The evaluation uses May–August 2024 for development and the same months in 2025 as its holdout. Each target averages twelve five-minute intervals. A forecast is issued an hour before the target hour. The full model blends public day-ahead prices and demand, earlier hub spreads and congestion, and airport observations.

Open [web/index.html](web/index.html) after extracting the project. Select a hub and a UTC date to view the forecasts and the subsequent events.

![Hourly spread-shock forecasts and the held-out comparison](screenshots/holdout.png)

## Held-out results

All 8,856 expected hub-hours were available in May–August 2025. The holdout contained four events, all at SP15 and clustered on August 7 and August 21 UTC. The development sample had 18 events. August 2024, used to lock the baseline by Brier loss, had zero events.

| Policy | Brier ↓ | Log loss ↓ | Average precision ↑ | Events in top 89 |
| --- | ---: | ---: | ---: | ---: |
| Calendar | 0.00049044 | 0.008172 | 0.190% | 0 |
| Day-ahead | 0.00045910 | **0.003785** | **0.621%** | 1 |
| Lagged market · locked baseline | **0.00045160** | 0.004221 | 0.446% | 1 |
| Market + weather | 0.00045173 | 0.004237 | 0.452% | 1 |

The full model missed the preset improvement rule. It raised Brier by about 0.00000013, with a seven-day paired interval of +0.00000002 to +0.00000030. Those tiny pooled differences are dominated by non-event hours. The top-alert check found a single event under each modeled policy, and this small group of two event days cannot establish reliable spike detection. The targets use archived prices and assumed feature delivery lags.

![August 21 shows the two clustered Southern California shocks](screenshots/south-hub.png)

## Information clocks

- The OASIS day-ahead market cycle is run the previous day. The historical files contain archived values and can include later corrections.
- The replay makes real-time price observations eligible 60 minutes after the source hour ends. At a one-hour-ahead issue, the latest usable source hour begins three hours before the target.
- Airport weather must have been observed at least 20 minutes before issue and within the previous two hours. Sacramento, Burbank and Fresno are regional temperature and wind proxies.
- The threshold, feature sets, training and holdout months, and scoring rule are described in the [frozen protocol](PROTOCOL.md).

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python sources.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python replay.py
```

The downloader uses public [CAISO OASIS price and demand reports](https://oasis.caiso.com/mrioasis/logon.do) and [Iowa Environmental Mesonet airport observations](https://mesonet.agron.iastate.edu/request/download.phtml). It caches each supported report chunk and spaces CAISO requests. The [source manifest](sources.sha256) identifies the exact files used here. A fresh download can differ in ZIP metadata or later revisions. Source markets and observations stay in the local data directory.

## Interview prompts

- Trace a real-time price interval to the forecast cutoff and the separate target hour.
- Why use a spread above day-ahead as the target rather than compare raw price peaks across hubs?
- Why can a method score well by Brier loss yet produce a poor high-priority watchlist?
- What would an original release-time feed and a wider set of seasons change about the evaluation?

Built with AI assistance.
