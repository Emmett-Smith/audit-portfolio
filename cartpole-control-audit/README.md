# Cart–pole control audit

An offline replay of a belt-driven inverted pendulum. Compare a cascaded PID controller with a linear quadratic regulator (LQR) under the same nonlinear dynamics, noisy state readings, limited force and rail.

Open [web/index.html](web/index.html) after extracting the project. Choose a condition and a paired test seed, then play or scrub both controllers together. The plot shows angular distance from upright and the shaded 8° tolerance.

![Paired pendulum playback and held-out results](screenshots/holdout.png)

## Held-out results

The gains were locked before scoring 240 paired starts. Both policies used the same hardware variation, initial conditions, sensor errors and disturbance for each pair.

| Cohort | PID balanced | LQR balanced | Rail contacts per controller |
| --- | ---: | ---: | ---: |
| Nominal variation | 80 / 80 | 80 / 80 | 0 |
| Heavier mechanism | 32 / 80 | 74 / 80 | 0 |
| Actuator delay | 2 / 80 | 14 / 80 | 44 |
| **All trials** | **114 / 240** | **168 / 240** | **44** |

LQR passed the preset rule with **22.5 percentage points** higher pooled success. The paired interval was **+17.5 to +27.9 points**. Under an added command delay of 40–90 ms and stronger measurement noise, both controllers hit the rail in 44 of 80 trials. The comparison measures controllers inside this simulator. The real mechanism still needs its own identification and validation.

![Actuator-delay cohort with a specific paired replay](screenshots/latency.png)

## How the controllers work

A common energy-based controller pumps the swinging pole toward upright while centering the cart. When angle and angular rate cross the handoff thresholds, control switches to the selected balance law. A shared rail supervisor applies a braking override while the cart is moving outward near the stopping limit.

- **PID** uses cart position and velocity to set a small lean target, then uses pole angle and angular rate plus a limited error integral to balance.
- **LQR** linearizes the full cart–pole around upright and solves the continuous Riccati equation for one joint cart-and-pole feedback gain.
- The nonlinear test plant varies mass, center-of-mass distance, friction, actuator lag, command delay and sensor noise. Both controllers see the same changes and the same brief simulated push. We use noisy state estimates directly in this model, as a proxy for the physical encoder and velocity-estimation pipeline.

A run succeeds when it avoids the rail and stays balanced near center for the final two seconds. Development searches were completed before the seeded test suite. Initial development runs revealed frequent rail contacts, so the shared braking rule and stronger centering grid were frozen before held-out evaluation.

## Reproduce

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python compare.py
```

The committed [locked gains](locked.json) and [evaluation protocol](PROTOCOL.md) describe the test. Run `compare.py --development` to reproduce the earlier gain search. This search writes the lock file.

- [MIT Underactuated Robotics on cart–pole swing-up and control](https://underactuated.mit.edu/acrobot.html)
- [University of Michigan reference on inverted-pendulum state-space control](https://ctms.engin.umich.edu/CTMS/index.php?example=InvertedPendulum&section=ControlStateSpace)

## From simulation to a belt rig

The model uses a 2.2 m full rail, a 0.29 m nominal pole center-of-mass distance, and a 14 N force limit. A measured rig can replace those values once its travel, motor force, drag, and controller delay are characterized. Physical simulation assumptions also include velocity estimates for both axes. Those estimates should be verified from encoders before any balancing tests.

## Interview prompts

- Why share one energy swing-up across the two balance policies?
- How do force saturation, motor lag, the rail brake and the mode switch change the comparison?
- Why can one controller win on nominal mechanics and lose under different delays?
- What measurements would you take before moving from simulation to a belt-driven device?

Built with AI assistance.
