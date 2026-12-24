"""Replay three SFO departure forecasts and write the offline demo's results."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path

import numpy as np

from download import YEARS
from features import CLOSURE, load_year

PENALTIES = (0.002, 0.01, 0.05)
MODELS = {
    "schedule": ("schedule",),
    "local": ("schedule", "weather"),
    "regional": ("schedule", "weather", "regional"),
}


def sigmoid(scores):
    return 1 / (1 + np.exp(-np.clip(scores, -35, 35)))


def fit_logistic(features, y, penalty):
    """Ridge logistic regression with an unpenalized intercept and Newton steps."""
    mean = features.mean(axis=0)
    scale = features.std(axis=0)
    scale[scale < 1e-8] = 1
    x = np.column_stack((np.ones(len(y)), (features - mean) / scale))
    beta = np.zeros(x.shape[1])
    ridge = np.r_[0, np.full(x.shape[1] - 1, penalty * len(y))]
    for _ in range(40):
        pred = sigmoid(x @ beta)
        w = pred * (1 - pred)
        step = np.linalg.solve(
            (x.T * w) @ x + np.diag(ridge),
            x.T @ (pred - y) + ridge * beta,
        )
        beta -= step
        if np.max(np.abs(step)) < 1e-7:
            return mean, scale, beta
    raise RuntimeError("Logistic fit failed to converge")


def predict(fit, features):
    mean, scale, beta = fit
    return sigmoid(beta[0] + ((features - mean) / scale) @ beta[1:])


def average_precision(y, p):
    if not y.sum():
        return None
    order = np.argsort(-p, kind="stable")
    scores, labels = p[order], y[order]
    ends = np.r_[np.flatnonzero(scores[1:] != scores[:-1]), len(y) - 1]
    tp = labels.cumsum()[ends]
    return float(np.sum((tp / (ends + 1)) * np.diff(np.r_[0, tp])) / tp[-1])


def score(y, p):
    bounded = np.clip(p, 1e-12, 1 - 1e-12)
    return {
        "brier": float(np.mean((p - y) ** 2)),
        "logLoss": float(-np.mean(y * np.log(bounded) + (1 - y) * np.log1p(-bounded))),
        "averagePrecision": average_precision(y, p),
        "meanRisk": float(np.mean(p)),
    }


def week_start(day):
    value = date.fromisoformat(str(day))
    return (value - timedelta(days=value.weekday())).isoformat()


def interval(y, earlier, later, weeks):
    """Paired resampling of Monday-start local calendar weeks."""
    error_change = (later - y) ** 2 - (earlier - y) ** 2
    _, groups = np.unique(weeks, return_inverse=True)
    totals = np.bincount(groups, weights=error_change)
    counts = np.bincount(groups)
    rng = np.random.default_rng(185)
    draws = rng.integers(len(counts), size=(4000, len(counts)))
    estimates = totals[draws].sum(axis=1) / counts[draws].sum(axis=1)
    return [float(v) for v in np.quantile(estimates, [0.025, 0.975])]


def cohort(y, probabilities, selection):
    subset = y[selection]
    if not len(subset):
        raise ValueError("Empty evaluation cohort")
    return {
        "n": len(subset),
        "events": int(subset.sum()),
        "models": {name: score(subset, p[selection]) for name, p in probabilities.items()},
    }


def bins(y, p):
    out = []
    for low, high in zip((0, .1, .2, .3, .4), (.1, .2, .3, .4, 1)):
        mask = (p >= low) & (p < high)
        if mask.any():
            out.append({"low": low, "high": high, "n": int(mask.sum()),
                        "observed": float(y[mask].mean()), "predicted": float(p[mask].mean())})
    return out


def replay(root):
    train, tune, test = [load_year(root, year) for year in YEARS]
    probabilities = {}
    validation = {}
    for name, columns in MODELS.items():
        x_train, x_tune, x_test = [np.column_stack([part[c] for c in columns])
                                  for part in (train, tune, test)]
        candidates = {}
        for penalty in PENALTIES:
            fit = fit_logistic(x_train, train["y"], penalty)
            candidates[penalty] = score(tune["y"], predict(fit, x_tune))["brier"]
        best = min(candidates, key=candidates.get)
        refit = fit_logistic(np.vstack((x_train, x_tune)), np.r_[train["y"], tune["y"]], best)
        probabilities[name] = predict(refit, x_test)
        validation[name] = {"penalty": best, "brierByPenalty": candidates}

    y = test["y"]
    days = test["dates"]
    weeks = np.array([week_start(day) for day in days])
    before = days < CLOSURE
    all_rows = np.ones(len(y), dtype=bool)
    return {
        "splits": {year: data["audit"] for year, data in zip(YEARS, (train, tune, test))},
        "testStart": str(days[0]), "testEnd": str(days[-1]),
        "closure": CLOSURE, "validation": validation,
        "cohorts": {
            "all": cohort(y, probabilities, all_rows),
            "before": cohort(y, probabilities, before),
            "closure": cohort(y, probabilities, ~before),
        },
        "weekCount": len(np.unique(weeks)),
        "changeIntervals": {
            "local": interval(y, probabilities["schedule"], probabilities["local"], weeks),
            "regional": interval(y, probabilities["local"], probabilities["regional"], weeks),
        },
        "weekly": [
            {"week": day, **cohort(y, probabilities, weeks == day)}
            for day in np.unique(weeks)
        ],
        "calibration": {name: bins(y, p) for name, p in probabilities.items()},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--output", type=Path, default=Path("web/results.js"))
    args = parser.parse_args()
    results = replay(args.data_dir)
    out = json.dumps(results, indent=2, sort_keys=True, allow_nan=False)
    args.output.write_text("window.SFO_RESULTS = " + out + ";\n", encoding="utf-8")
    print(json.dumps(results["cohorts"], indent=2))


if __name__ == "__main__":
    main()
