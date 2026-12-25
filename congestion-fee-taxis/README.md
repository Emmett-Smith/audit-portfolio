# Did New York's congestion fee change taxi trips?

**Can't tell.** In the 12 weeks from January 6, 2025, metered yellow-taxi trips touching Manhattan south of 60th Street came in 1.6% above what was expected. The same method is off by as much as 5% on made-up start dates when nothing happened.

Open [web/index.html](web/index.html) after downloading the folder.

![Results](screenshots/page.png)

## Results

| Method | Daily error, 21 fake start dates in 2024 | Change, metered trips | Change, all yellow trips |
| --- | ---: | ---: | ---: |
| Same days last year, scaled | 7.7% | -2.5% | +6.2% |
| Also adjusted by trips outside the zone | 5.2% | +1.0% | -3.6% |
| Regression with weather and holidays | 4.8% | +1.6% | -4.2% |

- **Not a win.** The regression's edge over the better simple method has a 95% interval of -1.7 to +1.3 points. [PROTOCOL.md](PROTOCOL.md) was written before scoring.
- **What it can rule out:** only a change bigger than roughly 5% in metered trips.
- **The trap:** a quick comparison with last year says all yellow trips rose 6.2%. App-booked rides in yellow cabs were already growing before the fee and muddy that number. Depending on the method, "all trips" gives anything from +6% to -4%.

## Limits

- Uber and Lyft trips are not included, and they are most of the market.
- "Trips outside the zone" may themselves respond to the fee, which would hide part of an effect.
- The fake windows overlap, so 21 dates are worth far fewer independent checks.
- Later weather and outside trips are real values, so this is a what-if estimate, not a forecast.
- Payment type 0 is used as the sign of an app-booked trip.

## Reproduce

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python download.py && .venv/bin/python evaluate.py      # 2.6 GB passes through, under 1 MB is kept
.venv/bin/python -m unittest discover -s tests
```

Tests plant a 10% drop and check it is recovered, and check that no taxi counts after the start date reach the prediction. Data: NYC TLC trip records, NOAA daily weather. Built with AI assistance.
