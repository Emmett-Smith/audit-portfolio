"""Select controller gains on development runs and score an untouched paired set."""
import argparse
import json
from itertools import product
from pathlib import Path

import numpy as np

from physics import Cohort, SCENARIOS, cohort, lqr, simulate

ROOT = Path(__file__).resolve().parent
SWING = list(product((1.5, 2.3, 3.2, 4.5), (14, 20, 26, 32), (5, 8, 12)))
PID = [
    (26, 5.5, 0.5, 0.14, 0.20), (34, 7.0, 0.7, 0.13, 0.18),
    (42, 8.0, 0.5, 0.11, 0.19), (34, 8.0, 0.0, 0.19, 0.22),
    (46, 9.0, 0.5, 0.11, 0.21), (38, 10.0, 0.7, 0.16, 0.27),
]
LQR = [
    ([5, 2, 70, 3], 0.8), ([10, 3, 90, 4], 0.5),
    ([20, 4, 110, 4], 0.8), ([12, 3, 90, 8], 1.0),
    ([15, 4, 130, 8], 1.4), ([8, 3, 80, 6], 1.6),
]


def combine(cases):
    return Cohort(*(np.concatenate([getattr(case, key) for case in cases])
                    for key in Cohort.__dataclass_fields__))


def utility(outcomes):
    return (
        int(outcomes["success"].sum()), -int(outcomes["rails"].sum()),
        float(outcomes["seconds"].mean()),
    )


def select():
    development = combine([cohort(range(100, 124), scenario) for scenario in SCENARIOS])
    provisional_lqr = lqr(*LQR[1])
    provisional_pid = PID[2]
    swing_scores = []
    for gains in SWING:
        values = [utility(simulate(development, key, balance, gains))
                  for key, balance in (("pid", provisional_pid), ("lqr", provisional_lqr))]
        score = tuple(sum(pair) for pair in zip(*values))
        swing_scores.append(score)
    swing_index = max(range(len(SWING)), key=swing_scores.__getitem__)
    selected = {}
    model_scores = {}
    for key, options in (("pid", PID), ("lqr", [lqr(*item) for item in LQR])):
        scores = [utility(simulate(development, key, balance, SWING[swing_index]))
                  for balance in options]
        index = max(range(len(options)), key=scores.__getitem__)
        selected[key] = np.asarray(options[index]).tolist()
        model_scores[key] = {"index": index, "scores": scores}
    payload = {"swing": SWING[swing_index], "gains": selected,
               "dev": {"swing_grid": swing_scores, "control_grid": model_scores}}
    (ROOT / "locked.json").write_text(json.dumps(payload, indent=2) + "\n")
    print(json.dumps(payload, indent=2))


def score(config):
    outcomes = {}
    traces = {}
    paired = {method: [] for method in config["gains"]}
    for scenario in SCENARIOS:
        cases = cohort(range(500, 580), scenario)
        routes = {}
        outcomes[scenario] = {}
        for method, gains in config["gains"].items():
            runs = simulate(cases, method, np.asarray(gains), config["swing"])
            paired[method].append(runs["success"].astype(float))
            outcomes[scenario][method] = {
                "success": int(runs["success"].sum()),
                "rails": int(runs["rails"].sum()), "count": len(cases.delay),
                "seconds": float(runs["seconds"].mean()),
                "tail_error": float(runs["tail_error"].mean()),
            }
            routes[method] = [
                simulate(cohort([seed], scenario), method, np.asarray(gains), config["swing"],
                         trace=True)["trace"]
                for seed in (500, 505, 510, 515)
            ]
        traces[scenario] = routes
    difference = np.concatenate(paired["lqr"]) - np.concatenate(paired["pid"])
    resamples = np.random.default_rng(357).integers(len(difference), size=(4000, len(difference)))
    interval = np.quantile(difference[resamples].mean(axis=1), [0.025, 0.975]).tolist()
    aggregate = {
        method: {"success": sum(scenario[method]["success"] for scenario in outcomes.values()),
                 "rails": sum(scenario[method]["rails"] for scenario in outcomes.values())}
        for method in config["gains"]
    }
    effect = float(difference.mean())
    lqr_win = effect >= 0.10 and interval[0] > 0 and aggregate["lqr"]["rails"] <= aggregate["pid"]["rails"]
    pid_win = effect <= -0.10 and interval[1] < 0 and aggregate["pid"]["rails"] <= aggregate["lqr"]["rails"]
    total = {
        "cohorts": outcomes, "aggregate": aggregate, "effects": effect, "interval": interval,
        "winner": "lqr" if lqr_win else "pid" if pid_win else None,
    }
    data = {**total, "traces": traces, "seeds": [500, 505, 510, 515]}
    (ROOT / "web" / "results.js").write_text(
        "window.CARTPOLE = " + json.dumps(data, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    print(json.dumps(total, indent=2))


if __name__ == "__main__":
    arguments = argparse.ArgumentParser()
    arguments.add_argument("--development", action="store_true")
    options = arguments.parse_args()
    if options.development:
        select()
    else:
        score(json.loads((ROOT / "locked.json").read_text()))
