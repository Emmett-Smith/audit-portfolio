# Bearing alarm audit

Could readings from neighboring bearings make a 24-hour vibration warning more selective? This audit replays three timestamped NASA IMS shaft tests. A combined signal was less noisy on the held-out run but still missed the 24-hour target.

Open [web/index.html](web/index.html) after extracting the project. Switch runs, bearings, methods, or time ranges. The chart shows hourly maxima and the episode log shows alarms scored at the original cadence.

![Held-out Bearing 3 and the combined policy's alarm just before the target window](screenshots/holdout.png)

## Held-out result

Thresholds were set on runs 1 and 2 before scoring run 3. In that holdout, bearing 3 was the only bearing with documented damage.

| Policy | Development damage called | Holdout damage called | Premature alerts | Alerts on other bearings in the final 24 h |
| --- | ---: | ---: | ---: | ---: |
| RMS | 3 / 3 | 0 / 1 | 2 | 6 |
| Relative RMS | 2 / 3 | 0 / 1 | 6 | 4 |
| Combined | 3 / 3 | 0 / 1 | 2 | 2 |

The damaged bearing's latest warning came 25.8 hours before the last snapshot with the combined method, versus 26.5 hours with RMS and 29.3 hours with relative RMS. The pre-specified 24-hour policy gives no credit for those early alerts. RMS and the combined policy each raised 0.083 premature episodes per observed bearing-week in the holdout. Relative RMS raised 0.248. The combined method **failed the preset win rule** even though it cut bystander alert episodes from six to two. The experiment had only one held-out damaged bearing.

![Exact bystander alert timing on held-out Bearing 4, with RMS selected](screenshots/bystanders.png)

## How the replay works

Each bearing starts with a 12-hour commissioning period. The RMS policy measures how much the vibration level moves above that reference. Relative RMS subtracts the median movement of the other three bearings on the same shaft. The combined policy blends those two estimates with changes in impulsiveness from peak-to-peak/RMS and kurtosis. Each policy needs three consecutive threshold crossings to open an episode and clears after three readings below threshold. A gap of more than 30 minutes resets the episode.

The raw experiment used a fixed-speed, fixed-load test rig. IMS stopped runs after debris accumulated and examined the bearings. The last recorded snapshot is a proxy for the stop, and the source supplies no damage-onset timestamps. Peer readings can be contaminated by a real fault on the same shaft. The other bearings are right-censored at shutdown. This replay cannot estimate typical false-alarm rates on operating equipment or demonstrate transfer to a different speed, load, or rig.

## Reproduce

Requires Python 3.10+ and no dependencies. Only the offline replay results and screenshots ship with the project.

```bash
python3 fetch_data.py
python3 -m unittest discover -s tests -v
python3 audit.py
```

The downloader verifies SHA-256 for each pinned input. The CSVs provide timestamped per-channel features computed by Bhavjeet Singh Hora and Shabnam Rezapour Behnagh from the IMS archive. The tests exercise the alert timestamp, gaps, the exact 24-hour boundary, bystander counting, common-mode adjustment, and independence from future observations.

- The frozen policy, split, and threshold rules are in [PROTOCOL.md](PROTOCOL.md).
- NASA's [IMS dataset](https://data.nasa.gov/dataset/ims-bearings) and its [original test documentation](https://archive.org/stream/NASA_PCoE_Bearing_Documentation/Readme%20Document%20for%20IMS%20Bearing%20Data_djvu.txt) describe the rig and documented damage.
- Hora and Rezapour's [feature archive](https://github.com/bhavjeetsinghh/ims-bearing-label-free-early-warning/tree/8185a76c9044b4af3182510b06d0a9194ee92b18) supplies the precomputed features and a related study of early-warning rules. This project independently implements and tests the fixed-horizon episode policy.

## Interview prompts

- Why hold out the whole run? Show how a per-snapshot split would let the same failure trajectory appear on both sides.
- How can common-mode subtraction help or hurt? Explain when a shaft-wide vibration change would suppress a real bearing signal.
- Why was an alert 25.8 hours early counted as a miss? Describe how a fixed maintenance window differs from a general health alarm.
- How would you extend the test? Freeze a shutdown-independent outcome definition, then collect more failures across rigs, speeds, and loads.

Built with AI assistance.
