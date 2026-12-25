"""Whole-cell validation of two-checkpoint capacity forecasts."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

import numpy as np

ROOT = Path(__file__).resolve().parent
DEVELOPMENT = (3, 4, 5, 6)
HOLDOUT = (1, 2, 7, 8)
BASELINES = ("persist", "throughput")
FEATURES = (
    "relative_capacity", "recent_fade", "cumulative_discharge", "recent_discharge",
    "high_current_fraction", "recharge_ratio", "mean_discharge_current",
    "mean_discharge_temperature", "elapsed_days",
)
METHODS = (*BASELINES, "ridge")
PENALTIES = (0.1, 1.0, 10.0, 100.0)


def divide(numerator, denominator):
    return numerator / denominator if denominator > 0 else 0.0


def forecast_inputs(initial, prior, current):
    """Read only diagnostics and operational accumulators as of the cutoff."""
    recent_discharge = current["discharge_ah"] - prior["discharge_ah"]
    recent_charge = current["charge_ah"] - prior["charge_ah"]
    duration = current["discharge_s"] - prior["discharge_s"]
    recent_fade = current["capacity_mah"] - prior["capacity_mah"]
    high_duration = current["high_current_s"] - prior["high_current_s"]
    temperature_seconds = current["discharge_temp_s"] - prior["discharge_temp_s"]
    temperature_duration = current["discharge_temp_valid_s"] - prior["discharge_temp_valid_s"]
    mean_temperature = temperature_seconds / temperature_duration if temperature_duration > 0 else 25.0
    persistence = current["capacity_mah"]
    projected_throughput = recent_discharge
    prior_slope = divide(recent_fade, recent_discharge)
    return {
        "persist": persistence,
        "throughput": persistence + projected_throughput * prior_slope,
        "features": [
            persistence / initial["capacity_mah"],
            recent_fade,
            current["discharge_ah"],
            recent_discharge,
            divide(high_duration, duration),
            divide(recent_charge, recent_discharge),
            divide(3600 * recent_discharge, duration),
            mean_temperature,
            (current["end_s"] - initial["end_s"]) / 86400,
        ],
    }


def examples(cell, checkpoints):
    if any(b["end_s"] <= a["end_s"] for a, b in zip(checkpoints, checkpoints[1:])):
        raise ValueError(f"Out-of-order checkpoints for RW{cell}")
    initial = checkpoints[0]
    result = []
    for index in range(2, len(checkpoints) - 2):
        current = checkpoints[index]
        target = checkpoints[index + 2]
        result.append({
            **forecast_inputs(initial, checkpoints[index - 2], current),
            "cell": cell,
            "checkpoint": index + 1,
            "issue_s": current["end_s"],
            "target_s": target["end_s"],
            "horizon_ah": target["discharge_ah"] - current["discharge_ah"],
            "initial_capacity": initial["capacity_mah"],
            "actual": target["capacity_mah"],
        })
    if not result:
        raise ValueError(f"Fewer than five checkpoints for RW{cell}")
    return result


def clipped(prediction, row):
    return float(np.clip(prediction, 0, 2 * row["initial_capacity"]))


def fit(rows, alpha):
    counts = defaultdict(int)
    for row in rows:
        counts[row["cell"]] += 1
    weights = np.array([len(rows) / len(counts) / counts[row["cell"]] for row in rows])
    features = np.array([row["features"] for row in rows])
    location = np.average(features, weights=weights, axis=0)
    variance = np.average((features - location) ** 2, weights=weights, axis=0)
    scale = np.where(variance > 1e-15, np.sqrt(variance), 1)
    normalized = (features - location) / scale
    residuals = np.array([row["actual"] - row["throughput"] for row in rows])
    intercept = np.average(residuals, weights=weights)
    weighted = weights[:, None] * normalized
    covariance = normalized.T @ weighted
    coefficients = np.linalg.solve(
        covariance + alpha * np.eye(normalized.shape[1]), weighted.T @ (residuals - intercept)
    )
    return intercept, location, scale, coefficients


def score(row, method, fitted=None):
    if method in BASELINES:
        return clipped(row[method], row)
    intercept, location, scale, coefficients = fitted
    normalized = (np.array(row["features"]) - location) / scale
    return clipped(row["throughput"] + intercept + normalized @ coefficients, row)


def mae(rows, method, fitted=None):
    return mean(abs(score(row, method, fitted) - row["actual"]) for row in rows)


def validate(by_cell):
    baseline_scores = {
        method: mean(mae(by_cell[cell], method) for cell in DEVELOPMENT)
        for method in BASELINES
    }
    ridge_scores = {}
    for alpha in PENALTIES:
        folds = []
        for cell in DEVELOPMENT:
            training = [row for other in DEVELOPMENT if other != cell for row in by_cell[other]]
            folds.append(mae(by_cell[cell], "ridge", fit(training, alpha)))
        ridge_scores[alpha] = mean(folds)
    return baseline_scores, ridge_scores


def summarize(rows, fitted):
    predictions = [
        {method: round(score(row, method, fitted), 6) for method in METHODS} for row in rows
    ]
    errors = {
        method: [pred[method] - row["actual"] for pred, row in zip(predictions, rows)]
        for method in METHODS
    }
    split = len(rows) // 2
    return {
        "cell": rows[0]["cell"],
        "count": len(rows),
        "mae": {method: round(mean(map(abs, values)), 4) for method, values in errors.items()},
        "bias": {method: round(mean(values), 4) for method, values in errors.items()},
        "early": {method: round(mean(map(abs, values[:split])), 4) for method, values in errors.items()},
        "late": {method: round(mean(map(abs, values[split:])), 4) for method, values in errors.items()},
        "horizon_days": round(median((row["target_s"] - row["issue_s"]) / 86400 for row in rows), 2),
        "horizon_ah": round(median(row["horizon_ah"] for row in rows), 2),
        "points": [
            {
                "checkpoint": row["checkpoint"],
                "actual": round(row["actual"], 4),
                "latest": round(row["persist"], 4),
                "issue_day": round(row["features"][-1], 3),
                "target_day": round(row["features"][-1] + (row["target_s"] - row["issue_s"]) / 86400, 3),
                "pred": predictions[index],
            }
            for index, row in enumerate(rows)
        ],
    }


def load_checkpoints(cells):
    by_cell = defaultdict(list)
    numeric = (
        "capacity_mah", "end_s", "charge_ah", "discharge_ah", "discharge_s",
        "high_current_s", "discharge_temp_s", "discharge_temp_valid_s",
    )
    with (ROOT / "data" / "checkpoints.csv").open(newline="") as source:
        for row in csv.DictReader(source):
            cell = int(row["cell"])
            if cell in cells:
                by_cell[cell].append({key: float(row[key]) for key in numeric})
    return {cell: examples(cell, by_cell[cell]) for cell in cells}


def main():
    training_cells = load_checkpoints(DEVELOPMENT)
    development_baselines, validation_ridge = validate(training_cells)
    locked_baseline = min(development_baselines, key=development_baselines.get)
    alpha = min(validation_ridge, key=validation_ridge.get)
    training = [row for cell in DEVELOPMENT for row in training_cells[cell]]
    fitted = fit(training, alpha)

    holdout_cells = load_checkpoints(HOLDOUT)
    targets = [summarize(holdout_cells[cell], fitted) for cell in HOLDOUT]
    training_features = np.array([row["features"] for row in training])
    holdout_features = np.array([row["features"] for cell in HOLDOUT for row in holdout_cells[cell]])
    outside = (holdout_features < training_features.min(axis=0)) | (
        holdout_features > training_features.max(axis=0)
    )
    support = dict(zip(FEATURES, outside.sum(axis=0).tolist()))
    average = {method: mean(result["mae"][method] for result in targets) for method in METHODS}
    relative_gain = 1 - average["ridge"] / average[locked_baseline]
    better_cells = sum(
        result["mae"]["ridge"] < result["mae"][locked_baseline] for result in targets
    )
    win = relative_gain >= 0.10 and better_cells >= 3 and average["ridge"] == min(average.values())
    payload = {
        "development_baselines": development_baselines,
        "validation_ridge": validation_ridge,
        "locked_baseline": locked_baseline,
        "alpha": alpha,
        "cells": targets,
        "support": support,
        "average_mae": average,
        "relative_gain": relative_gain,
        "better_cells": better_cells,
        "win": win,
    }
    (ROOT / "web" / "results.js").write_text(
        "window.FORECAST = " + json.dumps(payload, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    print(json.dumps({
        **{key: value for key, value in payload.items() if key != "cells"},
        "cells": [{key: value for key, value in cell.items() if key != "points"} for cell in targets],
    }, indent=2))


if __name__ == "__main__":
    main()
