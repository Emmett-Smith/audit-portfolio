# Air Picture

Air Picture is a browser simulator for reconstructing civilian traffic over San Francisco Bay through noisy observations, clutter, and receiver outages. Select an aircraft track to see its estimated position, motion modes, and uncertainty. Replay supplies exact simulated truth so you can see where the tracker guesses wrong. The optional OpenSky feed uses delayed, anonymized observations and has no independent position truth.

![Receiver blackout replay showing confirmed, coasting and updated tracks](screenshots/receiver-blackout.png)

## Run it

- Extract the ZIP and open `web/index.html` in a modern browser for the self-contained replay. There are three scenarios. **Receiver blackout** starts in the middle of a simulated outage. Turn on **Truth** and **CV baseline**, then scrub from 01:02 through 01:38.
- To connect to public data, run `node serve.cjs` from this folder with Node 20 or newer, open the printed loopback address and choose **Connect public feed**. The first tracks can take about 2½ minutes to appear. The browser checks every 15 seconds for at most eight minutes while connected. The server requests OpenSky only when that browser route is used, stays on loopback, and keeps recent snapshots and random labels in memory. Stop it with Control-C.
- **Globe** shows the Bay on a rotatable geographic globe. Click its Bay marker to jump into the sector. **Sector** is the altitude-exaggerated local view. Click a track marker or roster entry. The purple outline marks a baseline estimate when enabled, teal marks a fresh update, and amber marks a track being predicted through missing observations.
- Run the tests with `node --test tests/*.test.cjs`. Reproduce the numeric results with `node benchmark.cjs > results.json`. The benchmark requires no downloads. The browser copy can be regenerated after changing the experiment.

  ```bash
  node -e 'const fs=require("node:fs");fs.writeFileSync("web/benchmark-data.js","globalThis.AirBenchmark = "+JSON.stringify(require("./results.json"))+";\n");'
  ```

[Globe view](screenshots/globe.png) · [Baseline overlay and benchmark](screenshots/comparison.png) · [Full results](results.json) · [Archived single-flight companion study](https://github.com/Emmett-Smith/audit-portfolio/tree/main/civil-track-gap-audit)

## How the tracker works

Each filter estimates east, north, altitude, and the three velocity components. There are three possible motions: straight, a coordinated left turn, or a coordinated right turn. A fixed Markov matrix supplies the chance of switching between them. The interacting multiple-model (IMM) filter mixes the prior estimates, predicts each motion, then uses the observed position and measurement noise to update its state and reweight the three modes. The estimate combines the models, including disagreement between them in its covariance.

A Mahalanobis gate removes implausible matches before Hungarian assignment minimizes total association cost across the scan. New tracks need three hits. Confirmed tracks coast for up to 30 seconds. The simulator shuffles its returns and strips aircraft identities before either filter sees them. OpenSky observations have ephemeral identifiers that rule out cross-aircraft associations. Ten, 20, and 30 km rings and the 95% horizontal covariance ellipses are drawn in a local tangent-plane approximation. Only the map presentation exaggerates altitude.

## Evaluation protocol

The benchmark uses 16 held-out seeds per scenario and excludes the first 10 seconds. Both algorithms see the same anonymous positions, association gate, confirmation rule, and maximum coast time. The single Kalman constant-velocity (CV) model has its horizontal process noise chosen from six values on four separate development seeds. Truth association happens after inference, with one-to-one 3D assignment. Capped RMSE gives each missed aircraft-scan a 5 km error. Extra confirmed tracks and identity switches between adjacent matched scans are reported separately in the JSON. Frame RMSE in the live replay display uses matched tracks only.

| Held-out scenario | Aircraft-scans | Tuned CV capped 3D RMSE | IMM capped 3D RMSE | Adjacent ID switches, CV → IMM |
| --- | ---: | ---: | ---: | ---: |
| Coastal crossing | 19,152 | 89 m | 74 m | 14 → 29 |
| Receiver blackout | 19,152 | 268 m | 240 m | 20 → 50 |
| Dense approach | 27,360 | 153 m | 102 m | 68 → 74 |

The IMM lowered position error in all three synthetic scenarios and produced more identity switches and more unmatched confirmed tracks in all three. That tradeoff matters for any use that needs stable identities. The scenarios contain synthetic coordinated turns, so they favor testing the exact problem the IMM addresses. Their rates, starts and durations vary, but this evaluates generalization across seeds rather than new motion families or real encounters. OpenSky positions are already processed state vectors. Live mode demonstrates ingestion and state estimation, with no independent truth for accuracy scoring. It shows only a subset of airline traffic in the Bay, uses a barometric altitude fallback when geometric altitude is missing, and hides callsigns, aircraft addresses, and ground traffic. It is an educational display.

## Interview questions

- Why does a mixture of motion models help when a return is missing? Explain how it can also spread uncertainty among plausible motions, then switch to a wrong mode on the next return.
- Why tune the CV filter first? A noisy CV filter can follow turns more closely, at the cost of noisier states and less stable predictions through a gap.
- How do you tell if the filter fragments a track? Follow IDs through turns and compare switch counts and unmatched tracks as well as position RMSE.
- How would you test real-world accuracy? Start with time-aligned independent ground truth or deliberately mask part of a higher-rate reference trajectory. Score by complete flight and keep independent flights held out.

## Data and attribution

- [Natural Earth terms](https://www.naturalearthdata.com/about/terms-of-use/) and [vector release](https://github.com/nvkelso/natural-earth-vector/tree/v5.1.2). Public-domain 110m land and a cropped 10m coastline are bundled as coordinate arrays.
- [OpenSky Network REST API](https://openskynetwork.github.io/opensky-api/rest.html). The optional adapter uses public state vectors within a fixed Bay Area rectangle. The repository contains no OpenSky records.
- Built with AI assistance. The benchmark results and screenshots come from running the included software.
