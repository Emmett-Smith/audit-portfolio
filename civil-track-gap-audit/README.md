# Civil flight gap audit

How far does an aircraft position forecast drift when position reports go quiet? This offline replay compares a rolling velocity fit, a linear Kalman filter, and an interacting filter that can switch between straight and turning motion.

Download the project and open [web/index.html](web/index.html). Choose a held-out flight window, measurement noise, and gap duration. The plot shows the archived path, simulated noisy observations, and each forecast endpoint.

![Held-out position forecast and model comparison](screenshots/holdout.png)

## Held-out results

The benchmark scored all 28 selected development flights and all 42 selected held-out flights. The primary scenario used 35 m of independent per-axis measurement noise and 20 m of per-flight bias. The 126 issued forecasts give one endpoint error at each horizon.

| Policy | 15 seconds | 30 seconds | 60 seconds |
| --- | ---: | ---: | ---: |
| Rolling velocity | 307.6 m | 738.5 m | 2,051.9 m |
| Linear Kalman | 245.3 m | 626.9 m | 1,852.7 m |
| Interacting filter | **204.8 m** | **533.8 m** | **1,632.2 m** |

The interacting filter met the preset rule. Its 30-second mean error fell **14.9%** versus the selected linear Kalman baseline. The paired whole-flight interval for the difference was **−169.4 to −28.4 m**. The interacting filter's nominal 90% ellipse covered **81.7%** of 30-second reference positions, so its uncertainty was too narrow under this replay.

Under lower simulated noise, the interacting estimate averaged 372.1 m at 30 seconds versus 544.7 m for linear Kalman, with ellipse coverage of 68.3%. Absolute long-gap errors remain large in both scenarios. A simple check found every scored flight's fastest five-second horizontal segment remained below 290 m/s.

![A 60-second low-noise example where the simpler linear filter was closer](screenshots/longer-gap.png)

## Experiment

The input is a public archive of London Heathrow to Zurich commercial flights. El Ouanbi and collaborators cleaned and interpolated the source tracks to one second. This replay samples them every five seconds, adds known position noise, and withholds future reports for 15, 30, or 60 seconds. That measures robustness against simulated reporting gaps on an archived route. The reference is the processed ADS-B archive rather than independent position truth.

Whole flights from April–June 2025 select the process noise and stronger simple baseline. Whole flights from October–December are held out. Each flight has three fixed forecast issues in the last 18 minutes of its archival record. Segment selection uses the end time retrospectively. No forecast uses the end time or any sample after its issue time.

- **Rolling velocity** fits a straight line to the last seven available noisy positions.
- **Linear Kalman** estimates horizontal position and velocity, allowing unobserved acceleration.
- **Interacting filter** blends the linear and coordinated-turn models. A likelihood from each new report updates the mode weights. During a gap, both beliefs propagate forward and update uncertainty without further measurements.

The exercise uses a single corridor and a fixed archive preprocessing pipeline. The constant and independent noise terms are chosen for the replay. They could differ substantially from real receiver error or position loss. The Kalman model’s nominal ellipse coverage is reported as a check on overconfidence.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python source.py
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python replay.py
```

The downloader requests only the selected flight files through HTTP byte ranges and uses the ZIP CRC and a local SHA-256 manifest to catch changes. The output embeds distance-based results and four route-relative windows per scenario. Raw flight files and identifiers stay in the local data directory.

- [Frozen evaluation protocol](PROTOCOL.md)
- El Ouanbi, Khalid and collaborators. *Cleaned ADS-B Trajectories (LHR–ZRH 2025) for AI Training*. CC BY 4.0. Original ADS-B from OpenSky. The included paths are transformed to flight-local horizontal coordinates and paired with simulated measurements. [Zenodo archive](https://zenodo.org/records/18916312)

## Interview prompts

- Why does a rolling fit make a stronger baseline than differencing the last two positions?
- How does the turn model reduce to constant velocity at low turn rate? Explain how you tested the Jacobian at that limit.
- What information is lost during the observation gap? Trace what happens to the covariance and the probability of each motion model.
- What can cause false confidence? Discuss the processed position archive, the noise assumptions, and the difference between held-out trajectories and independent truth.

Built with AI assistance.
