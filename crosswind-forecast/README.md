# Crosswind, one to three hours out

How likely is a crosswind of 15 knots or more on an airport's longest runway in the next one, two and three hours? This joins four public sources for 12 U.S. airports and checks whether the mashup beats each source alone and a simple blend of them.

Open [web/index.html](web/index.html) after downloading the folder. It works offline.

![Replay and scores](screenshots/page.png)

## Result: a small, consistent win

Test period January 2025 to November 2026, 101 calendar weeks. Log loss, lower is better.

| Method | 8 fitted airports | 4 unseen airports |
| --- | ---: | ---: |
| Latest wind only | 0.1411 | 0.2166 |
| Airport forecast (TAF) only | 0.1342 | 0.1976 |
| NWS guidance (LAMP) only | 0.1232 | 0.1827 |
| Simple blend of those three | 0.1122 | 0.1673 |
| **Mashup** (trees on all sources and neighbors) | **0.1041** | **0.1592** |
| Change from the blend, 95% week-bootstrap interval | -0.0092 to -0.0071 | -0.0093 to -0.0070 |

The Brier score improves too, with intervals below zero in both groups. The rule in [PROTOCOL.md](PROTOCOL.md) was written before any model was scored.

**How much it matters.** Not a lot for one decision. Allowing false alarms on 2% of hours below 15 knots, it catches 61% of crosswind hours instead of 59% at fitted airports, and 51% instead of 50% at unseen ones.

## Attempts to break it (`checks.py`, run afterwards)

- Log loss improves at all 12 airports, each with an interval below zero, and by the same amount in 2025 and 2026.
- Trees given only the blend's inputs score 0.1109, so most of the gain comes from the extra data and not the model type.
- It still wins when the wind is under 10 knots at issue time, where persistence is no help.
- With training labels shifted to other weeks, average precision falls from 0.69 to 0.11. The base rate is 0.06; some skill remains because airports and seasons differ in how windy they are.

## Read before quoting it

- **The archive keeps LAMP only every six hours.** A dispatcher sees an hourly version, which would be a tougher opponent. This does not show an edge over current NWS products.
- It is a replay. Observation times are used as receipt times, so a late report would count as available.
- One runway axis per airport, the longest. It does not know which runway is in use.
- Unseen airports are under-forecast slightly: 9.3% predicted, 10.1% happened.

## Sources

[Iowa Environmental Mesonet](https://mesonet.agron.iastate.edu/request/download.phtml) (station reports, TAFs, LAMP) and [OurAirports](https://ourairports.com/data/) (runway headings). Fit 2021-2023, tune 2024, refit, test 2025-2026.

## Reproduce

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python download.py      # about 15 minutes, one polite request at a time
.venv/bin/python build.py && .venv/bin/python evaluate.py && .venv/bin/python checks.py && .venv/bin/python build_web.py
.venv/bin/python -m unittest discover -s tests
```

Built with AI assistance. Reproduce the numbers before presenting this.
