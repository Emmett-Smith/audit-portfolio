# Denver weather settlement replay

## Result

The weather model lost to the Kalshi midpoint on the held-out sample. Lower scores are better.

| Forecast | Brier | Log loss |
|---|---:|---:|
| Station observations + LAMP | 0.2122 | 0.6326 |
| LAMP alone | 0.2237 | 0.6635 |
| Kalshi midday midpoint | **0.1337** | **0.4008** |

The model was fitted on 80 Denver days from November 15 to December 24 in 2024 and 2025. The test was the same seasonal window in 2026. We scored 149 of 240 brackets on 39 of 40 contract days. Ninety-one brackets lacked an eligible two-sided quote. All three forecasts used the same set of brackets. The paired combined-minus-market log-loss change was +0.2318. Resampling seven calendar-week blocks gave an approximate 95% range of +0.1702 to +0.2855. Seven blocks provide limited precision. This is one airport and one winter window. The analysis measures probability scores on covered brackets. It does not measure fillable prices or returns.

## How it works

Denver International sends hourly ASOS temperatures. At 12:00 MST the combined model takes the larger of the observed high so far and the highest remaining hourly temperature in the 12 UTC LAMP guidance. The baseline uses the remaining LAMP guidance alone. For each model, add the empirical error from earlier winters to the current point estimate, smooth with a 1 °F Gaussian kernel, and integrate over each contract's integer settlement bin. A 44–45 °F contract covers the continuous interval from 43.5 to 45.5 °F. Unbounded contracts use the corresponding one-sided integral.

The market baseline is the latest archived hourly closing bid/ask midpoint at or before noon and at most one hour old. Boundary quotes of zero or one are treated as absent sides. The market outcome comes from the exchange's settled contract result, checked against its reported expiration value and Denver bracket terms. The latest archived post-day NWS climate report agreed with that value on all 40 test dates. The replay waits until the associated timestamps to reveal the two values.

ASOS receipt times are proxied by observation time plus 15 minutes. The early LAMP run is shown from 13 UTC, seven hours before decision time. The archive provides nominal model run times and the selected climate report's product timestamp, with no packet-level receipt logs or guarantee of the first climate vintage. The browser's time control changes what is visible in a retrospective replay. Market candle timestamps reflect the hourly bar and cannot prove individual quotes were executable.

## Run it

Start the standard-library synthetic demo from the repository root.

```bash
python3 -m pm_lab --db data/weather-demo.sqlite serve
```

Open [Weather settlement](http://127.0.0.1:8776/#weather). Scrub the replay clock to before noon, click **Decision time**, then click **After settlement**. The demo has simulated quotes and temperatures.

Rebuild the observed sample with the public archive retriever. The Kalshi collector uses PM Lab's shared request pacer. It covers the current catalog window at the time of the study. As these contracts move to the historical API, the catalog and candle download routes need to be adapted.

```bash
python3 -m pm_lab.weather_sources data/denver-weather-inputs.json.gz
python3 -m pm_lab.weather data/denver-weather-inputs.json.gz data/denver-weather.json
python3 -m pm_lab --db data/weather-demo.sqlite serve --weather-replay data/denver-weather.json
```

Sources are [IEM ASOS](https://mesonet.agron.iastate.edu/request/download.phtml), [IEM MOS archive](https://mesonet.agron.iastate.edu/mos/), [IEM CLI archive](https://mesonet.agron.iastate.edu/nws/clitable.php), [NOAA LAMP](https://vlab.noaa.gov/web/mdl/lamp), [Kalshi market candles](https://docs.kalshi.com/api-reference/market/get-market-candlesticks) and [Kalshi weather contract certification](https://kalshi-public-docs.s3.us-east-1.amazonaws.com/regulatory/product-certifications/CITIESWEATHER.pdf). The downloaded source data and generated historical replay file stay local.

## Interview questions

- Why freeze at noon? It makes the station model and the market baseline answer the same decision and prevents later temperatures from entering the forecast.
- Why average by contract day? The six brackets on one day settle from one temperature. Treating all of them as independent would overstate the sample.
- Why can the observed high differ from the official high? The hourly sensor sample can miss peaks and the official reporting process uses a separate source and rounding rules.
- What would change the conclusion? A pre-registered test across more stations and seasons with archived receipt times, complete quote coverage, and place-specific weather model vintages.
