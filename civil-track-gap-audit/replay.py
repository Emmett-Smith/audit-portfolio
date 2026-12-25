"""Evaluate position-only forecasts on held-out, archived civilian flights."""
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np

from filters import STEP, adjust, imm_step, mixture, predict, prior, rolling_velocity

ROOT = Path(__file__).resolve().parent
EARTH = 6_371_008.8
ISSUES = (180, 360, 540)
HORIZONS = (15, 30, 60)
MEASURES = ("rolling", "kalman", "imm")
SCENARIOS = {"primary": (35, 20), "low": (8, 5)}
ACCELERATIONS = (0.15, 0.4, 1.0, 2.0)
ELLIPSE_90 = 4.605170185988092


def curve(path):
    with path.open(newline="") as source:
        samples = {}
        for row in csv.DictReader(source):
            time = float(row["TIME"])
            if time.is_integer():
                samples[int(time)] = (float(row["LAT"]), float(row["LON"]))
    last = max(samples)
    grids = range(last - 18 * 60, last - 60 + 1, int(STEP))
    if not all(time in samples for time in grids):
        return None
    positions = np.array([samples[time] for time in grids])
    if not np.isfinite(positions).all():
        return None
    offset = np.radians(positions - positions[0])
    return EARTH * offset[:, ::-1] * np.array([math.cos(math.radians(47.46)), 1.0])


def read_split(split):
    directory = ROOT / "data" / split
    manifest = json.loads((directory / "manifest.json").read_text())
    tracks = []
    for filename, entry in manifest.items():
        path = directory / filename
        if hashlib.sha256(path.read_bytes()).hexdigest() != entry["sha256"]:
            raise ValueError(f"Flight archive checksum changed for {filename}")
        route = curve(path)
        if route is not None:
            tracks.append((entry["member"], route))
    if len(tracks) < 10:
        raise ValueError(f"Too few uninterrupted flights in {split}: {len(tracks)} of {len(manifest)}")
    return tracks, len(manifest)


def noisy(positions, identity, scenario):
    measurement, bias = SCENARIOS[scenario]
    seed = int.from_bytes(hashlib.sha256(f"{identity}.{scenario}".encode()).digest()[:8], "big")
    generator = np.random.default_rng(seed)
    noise = generator.normal(0, measurement, positions.shape)
    constant = generator.normal(0, bias, 2)
    return positions + noise + constant


def project(state, imm, weights, positions, acceleration, measurement):
    output = {name: [] for name in MEASURES if name != "imm" or imm is not None}
    horizon = 0
    for target in HORIZONS:
        while horizon < target:
            state = predict(state, acceleration)
            if imm is not None:
                imm, weights = imm_step(imm, weights, acceleration, measurement)
            horizon += int(STEP)
        output["rolling"].append((rolling_velocity(positions, target), None))
        output["kalman"].append((state.mean[:2], state.covariance[:2, :2]))
        if imm is not None:
            combined = mixture(imm, weights)
            output["imm"].append((combined.mean[:2], combined.covariance[:2, :2]))
    return output


def replay(identity, reference, scenario, acceleration, include_imm, show=False):
    observations = noisy(reference, identity, scenario)
    measurement = SCENARIOS[scenario][0]
    state = prior(observations[:2], measurement)
    imm = [state, state] if include_imm else None
    weights = np.array([0.85, 0.15])
    issue_samples = {int(second / STEP) for second in ISSUES}
    output = []
    for index in range(2, max(issue_samples) + 1):
        state, _ = adjust(predict(state, acceleration), observations[index], measurement)
        if imm is not None:
            imm, weights = imm_step(imm, weights, acceleration, measurement, observations[index])
        if index not in issue_samples:
            continue
        positions = observations[:index + 1]
        projected = project(state, imm, weights, positions, acceleration, measurement)
        truths = [reference[index + int(horizon / STEP)] for horizon in HORIZONS]
        errors = {
            method: np.linalg.norm(np.array([point for point, _ in estimates]) - truths, axis=1).tolist()
            for method, estimates in projected.items()
        }
        ellipses = []
        if imm is not None:
            for truth, (point, covariance) in zip(truths, projected["imm"]):
                difference = truth - point
                ellipses.append(bool(difference @ np.linalg.solve(covariance, difference) <= ELLIPSE_90))
        row = {"error": errors, "coverage": ellipses}
        if show:
            center = reference[index]
            last = index + int(max(HORIZONS) / STEP)
            row["view"] = {
                "observed": np.round(observations[index - 9:index + 1] - center, 2).tolist(),
                "reference": np.round(reference[index - 9:last + 1] - center, 2).tolist(),
                "estimates": {
                    method: np.round(np.array([point for point, _ in values]) - center, 2).tolist()
                    for method, values in projected.items()
                },
                "ellipse": np.round(projected["imm"][1][1], 3).tolist(),
            }
        output.append(row)
    return output


def fit_development(tracks, scenario):
    options = {}
    for acceleration in ACCELERATIONS:
        all_errors = [row["error"] for identity, track in tracks
                      for row in replay(identity, track, scenario, acceleration, include_imm=False)]
        options[acceleration] = {name: float(np.mean([item[name][1] for item in all_errors]))
                                 for name in ("rolling", "kalman")}
    selected = min(options, key=lambda alpha: options[alpha]["kalman"])
    baseline = min(options[selected], key=options[selected].get)
    return {"acceleration": selected, "baseline": baseline, "grid": options}


def summarize(holdout, scenario, policy):
    acceleration = policy["acceleration"]
    baseline = policy["baseline"]
    outcomes = []
    views = []
    for index, (identity, track) in enumerate(holdout):
        outcomes.append(replay(identity, track, scenario, acceleration, include_imm=True, show=index < 4))
        if index < 4:
            views.append([row["view"] for row in outcomes[-1]])
    scores = {
        method: np.array([[row["error"][method] for row in flight] for flight in outcomes])
        for method in MEASURES
    }
    means = {method: values.mean(axis=(0, 1)).tolist() for method, values in scores.items()}
    coverage = np.mean([[row["coverage"] for row in flight] for flight in outcomes], axis=(0, 1)).tolist()
    difference = (scores["imm"][:, :, 1] - scores[baseline][:, :, 1]).mean(axis=1)
    resample = np.random.default_rng(2019).integers(0, len(holdout), size=(2000, len(holdout)))
    interval = np.quantile(difference[resample].mean(axis=1), [0.025, 0.975]).tolist()
    gain = 1 - means["imm"][1] / means[baseline][1]
    return {
        "mean_error": means, "coverage": coverage, "baseline": baseline,
        "interval": interval, "gain": gain, "win": gain >= 0.10 and interval[1] < 0, "views": views,
    }


def main():
    development, development_selected = read_split("development")
    policies = {name: fit_development(development, name) for name in SCENARIOS}
    holdout, holdout_selected = read_split("holdout")
    outcomes = {name: summarize(holdout, name, policies[name]) for name in SCENARIOS}
    payload = {
        "development": len(development), "development_selected": development_selected,
        "holdout": len(holdout), "holdout_selected": holdout_selected,
        "horizons": HORIZONS, "scenarios": outcomes, "policies": policies,
    }
    (ROOT / "web" / "results.js").write_text(
        "window.FLIGHT_AUDIT = " + json.dumps(payload, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    print(f"Scored {len(development)}/{development_selected} development and {len(holdout)}/{holdout_selected} holdout flights")
    for name, scores in outcomes.items():
        print(name, policies[name], {key: value for key, value in scores.items() if key != "views"})


if __name__ == "__main__":
    main()
