"""Train and evaluate a small, reproducible NASA FD001 life forecast."""
import argparse
import hashlib
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np

WINDOW = 30
SEED = 1729
COVERAGE = 0.90
RIDGE = 0.02
SENSORS = np.array([2, 3, 4, 7, 8, 9, 11, 12, 13, 14, 15, 17, 20, 21])
TARGET = SENSORS.tolist().index(11)
MODES = {
    "clean": {"label": "Unchanged", "description": "Original FD001 sensor readings."},
    "offset": {"label": "Sensor offset", "description": "Add four fitting-set standard deviations to sensor 11 for the final 15 cycles."},
    "dropout": {"label": "Sensor dropout", "description": "Replace the last 10 readings of sensor 11 with its last available value."},
}
SOURCE_SHA256 = "74bef434a34db25c7bf72e668ea4cd52afe5f2cf8e44367c55a82bfd91a5a34f"


def trajectories(rows):
    if rows.ndim != 2 or rows.shape[1] != 26 or not np.isfinite(rows).all():
        raise ValueError("Expected a finite FD001 table with 26 columns.")
    groups = {}
    for engine in np.unique(rows[:, 0]):
        path = rows[rows[:, 0] == engine]
        if engine < 1 or engine != int(engine):
            raise ValueError("Engine IDs must be positive integers.")
        if len(path) < WINDOW or not np.array_equal(path[:, 1], np.arange(1, len(path) + 1)):
            raise ValueError(f"Engine {engine:g} needs 30+ consecutive, ordered cycles.")
        groups[int(engine)] = path[:, 4 + SENSORS]
    return groups


def load_dataset(archive):
    with ZipFile(archive) as data:
        train = trajectories(np.loadtxt(data.open("train_FD001.txt")))
        test = trajectories(np.loadtxt(data.open("test_FD001.txt")))
        labels = np.loadtxt(data.open("RUL_FD001.txt"))
    expected_ids = list(range(1, 101))
    if list(train) != expected_ids or list(test) != expected_ids:
        raise ValueError("Expected engine IDs 1–100 in each FD001 split.")
    if labels.shape != (100,) or not np.isfinite(labels).all() or np.any(labels < 0):
        raise ValueError("Expected 100 finite, nonnegative FD001 endpoint labels.")
    return train, test, dict(zip(expected_ids, labels, strict=True))


def feature_row(window, age):
    return np.r_[age, window.mean(axis=0), window[-5:].mean(axis=0) - window[:5].mean(axis=0)]


def perturb(window, mode, sensor_sigma):
    """Apply a fault to a copy of an already observed 30-cycle window."""
    altered = window.copy()
    if mode == "offset":
        altered[-15:, TARGET] += 4 * sensor_sigma
    elif mode == "dropout":
        altered[-10:, TARGET] = altered[-11, TARGET]
    elif mode != "clean":
        raise ValueError(f"Unknown stress condition {mode!r}")
    return altered


def fit_ridge(x, y, weights):
    """Weighted ridge with fitting-only scaling and an unpenalized intercept."""
    weights = weights / weights.sum()
    center = np.average(x, axis=0, weights=weights)
    scale = np.sqrt(np.average((x - center) ** 2, axis=0, weights=weights))
    scale = np.where(scale > 1e-10, scale, 1)
    design = (x - center) / scale
    intercept = np.average(y, weights=weights)
    gram = design.T @ (design * weights[:, None])
    target = design.T @ ((y - intercept) * weights)
    coef = np.linalg.solve(gram + RIDGE * np.eye(design.shape[1]), target)

    def predict(values):
        return np.maximum(0, intercept + (np.asarray(values) - center) / scale @ coef)

    return predict


def conformal_radius(residuals, coverage):
    if not 0 < coverage < 1:
        raise ValueError("Coverage must lie strictly between 0 and 1.")
    scores = np.sort(np.asarray(residuals, dtype=float))
    rank = math.ceil((len(scores) + 1) * coverage)
    return float(scores[rank - 1]) if rank <= len(scores) else math.inf


def fit_examples(train, fit_ids):
    x, y, weights = [], [], []
    for engine in fit_ids:
        path = train[engine]
        ages = range(WINDOW, len(path) + 1, 5)
        for age in ages:
            x.append(feature_row(path[age - WINDOW:age], age))
            y.append(len(path) - age)
            weights.append(1 / len(ages))
    return np.asarray(x), np.asarray(y), np.asarray(weights)


def interval(point, radius):
    return {"point": point, "low": max(0, point - radius), "high": point + radius}


def run(archive):
    with Path(archive).open("rb") as data:
        source_digest = hashlib.file_digest(data, "sha256").hexdigest()
    if source_digest != SOURCE_SHA256:
        raise ValueError("Expected the official NASA archive with the SHA-256 in README.md.")
    train, test, labels = load_dataset(archive)
    rng = np.random.default_rng(SEED)
    ids = rng.permutation(list(train))
    fit_ids, calibration_ids = ids[:75], ids[75:]
    x, y, weights = fit_examples(train, fit_ids)
    predict = fit_ridge(x, y, weights)
    age_only = fit_ridge(x[:, :1], y, weights)
    sensor_sigma = float(np.concatenate([train[i][:, TARGET] for i in fit_ids]).std())

    calibration = []
    for engine in calibration_ids:
        path = train[engine]
        age = min(int(rng.integers(60, 201)), len(path))
        estimate = float(predict(feature_row(path[age - WINDOW:age], age)))
        calibration.append(abs(len(path) - age - estimate))
    radius = conformal_radius(calibration, COVERAGE)

    results = []
    for engine, path in test.items():
        age = len(path)
        window = path[-WINDOW:]
        outcomes = {}
        for mode in MODES:
            changed = perturb(window, mode, sensor_sigma)
            point = float(predict(feature_row(changed, age)))
            outcomes[mode] = {
                **interval(point, radius),
                "sensor": changed[:, TARGET].tolist(),
            }
        results.append({
            "engine": engine, "age": age, "actual": labels[engine],
            "ageOnly": float(age_only([age])), "forecasts": outcomes,
        })
    return {
        "targetCoverage": COVERAGE,
        "radius": radius,
        "fitEngines": sorted(map(int, fit_ids)),
        "calibrationEngines": sorted(map(int, calibration_ids)),
        "sensorScale": sensor_sigma,
        "sourceSha256": source_digest,
        "modes": MODES,
        "engines": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Official NASA CMAPSSData.zip")
    parser.add_argument("--output", type=Path, default=Path("web/data.js"))
    args = parser.parse_args()
    try:
        report = run(args.archive)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
    args.output.write_text(f"window.FD001 = {json.dumps(report, allow_nan=False, separators=(',', ':'))};\n")
    actual = np.array([engine["actual"] for engine in report["engines"]])
    age = np.array([engine["ageOnly"] for engine in report["engines"]])
    print(f"Age-only baseline MAE: {np.mean(np.abs(actual - age)):.1f} cycles")
    for mode, details in MODES.items():
        estimates = [engine["forecasts"][mode] for engine in report["engines"]]
        points = np.array([f["point"] for f in estimates])
        cover = sum(f["low"] <= y <= f["high"] for f, y in zip(estimates, actual, strict=True))
        print(f"{details['label']}: MAE {np.mean(np.abs(actual - points)):.1f} cycles, coverage {cover}/100")


if __name__ == "__main__":
    main()
