# Orbital close approach audit

Explore a synthetic encounter in 3D, then compare forecasts of the final risk rating in archived European Space Agency conjunction messages. The orbital simulator and the measured forecast are independent.

Open [web/index.html](web/index.html) after extracting the project. Drag the globe to rotate it, scrub time, adjust the orbital parameters, and jump to the computed closest approach.

![3D simulator and the ESA held-out comparison](screenshots/holdout.png)

## Held-out forecast

Each issue uses only messages available at least 48 hours before predicted closest approach. A positive case is an encounter whose final ESA message estimated collision probability at or above 1 in 1 million. It is an estimate from surveillance, rather than an observed collision.

| Policy | Average precision ↑ | Brier ↓ | High-risk cases in top 100 |
| --- | ---: | ---: | ---: |
| Latest risk · locked baseline | 61.1% | 0.0516 | 69 |
| Risk trend | 63.6% | **0.0505** | 70 |
| Trend + tracking | **64.3%** | 0.0534 | **72** |

The full model missed the preset win rule. Average precision improved 5.2% relative to the locked baseline, with a 95% paired interval of −5.4 to +11.9 percentage points. It recovered three more high-risk cases in the top 100 and had worse Brier loss. The official test split was deliberately enriched for high-risk cases. Its 2,070 scored encounters contain 140 positives. The 97 remaining test encounters lacked an eligible private outcome within one day before closest approach. The 8,287 development encounters include 67 positives. The anonymized dates support cutoff tests within each encounter and an official event-level split, rather than a calendar split.

## Synthetic 3D encounter

The display solves Kepler's equation for two eccentric, inclined orbits under Earth's point-mass gravity. It samples the configured encounter ±20 minutes, then refines the interval around the best sample. The radius offset, orbital plane angle, and initial phase affect the separation curve. The lesson is why proximity depends on both position and timing. The simulation excludes drag, oblateness and operational ephemerides, and the ESA benchmark never uses the synthetic orbit.

![A different geometry with the closest point selected](screenshots/close-approach.png)

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python sources.py
.venv/bin/python -m unittest discover -s tests -v
node --test tests/orbit.test.js
.venv/bin/python audit.py
```

The range downloader fetches about 103 MB of the official archive and verifies pinned SHA-256 checksums. No public archive CSVs are bundled. The browser data contain cohort summaries and aggregate precision–recall curves.

- [Frozen late-risk protocol](PROTOCOL.md)
- Uriot, Izzo, Martinez-Heras, Letizia, Siminski, and Merz. *Collision Avoidance Challenge dataset*. ESA, CC BY 4.0. Records represent processed, anonymized conjunction data messages. [Data and competition labels](https://zenodo.org/records/4463683)
- [ESA’s official threshold and challenge metric](https://kelvins.esa.int/collision-avoidance-challenge/scoring/). This replay reports a classification audit with its own metrics.

## Interview prompts

- Trace one issue to its available prefix and explain why later CDMs are the label.
- Explain why average precision improved while Brier worsened. What would the official holdout’s higher event rate do to calibration?
- Explain how Kepler’s equation gives position and how the closest-approach search refines a grid estimate.
- What information would a person actually deciding whether to maneuver need beyond these two demonstrations?

Built with AI assistance.
