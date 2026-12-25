"""Compare station stockout probabilities and top-eight hourly watchlists."""
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, log_loss
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
FEATURE_COUNTS = {"inventory": 2, "trend": 8, "full": 14}
BASELINES = ("inventory", "trend")
BUDGET = 8


def top_budget(probabilities, issue, station, budget=BUDGET):
    """Indices in descending score within each hour, with stable station tie breaks."""
    if not len(probabilities):
        return np.empty(0, dtype=int)
    order = np.lexsort((station, -probabilities, issue))
    ordered_issues = issue[order]
    starts = np.r_[0, np.flatnonzero(np.diff(ordered_issues)) + 1]
    starts_per_row = np.repeat(starts, np.diff(np.r_[starts, len(order)]))
    return order[np.arange(len(order)) - starts_per_row < budget]


def train(data, select, features):
    model = HistGradientBoostingClassifier(
        max_iter=105, max_leaf_nodes=15, min_samples_leaf=60,
        l2_regularization=2.0, learning_rate=0.08, early_stopping=False,
        random_state=0,
    )
    with threadpool_limits(limits=2):
        return model.fit(data["inputs"][select, :features], data["labels"][select])


def predict(model, data, select, features):
    with threadpool_limits(limits=2):
        return model.predict_proba(data["inputs"][select, :features])[:, 1]


def by_day(values, day, count):
    return np.bincount(day, weights=values, minlength=count)


def metrics(probability, labels, issue, stations, day, day_count):
    nominations = top_budget(probability, issue, stations)
    self_error = (probability - labels) ** 2
    daily_loss = by_day(self_error, day, day_count)
    named = by_day(np.ones(len(nominations)), day[nominations], day_count)
    captured = by_day(labels[nominations], day[nominations], day_count)
    return {
        "brier": float(self_error.mean()),
        "log_loss": float(log_loss(labels, probability, labels=[False, True])),
        "ap": float(average_precision_score(labels, probability)),
        "precision": float(captured.sum() / named.sum()),
        "recall": float(captured.sum() / labels.sum()),
        "daily_loss": daily_loss.tolist(),
        "daily_nominated": named.astype(int).tolist(),
        "daily_hits": captured.astype(int).tolist(),
    }


def paired_day_intervals(results, baseline, per_day):
    samples = np.random.default_rng(19).integers(0, len(per_day), size=(4000, len(per_day)))
    full, reference = results["full"], results[baseline]
    losses = np.array(full["daily_loss"]) - np.array(reference["daily_loss"])
    brier = losses[samples].sum(axis=1) / per_day[samples].sum(axis=1)
    full_precision, base_precision = [
        np.array(result["daily_hits"])[samples].sum(axis=1)
        / np.array(result["daily_nominated"])[samples].sum(axis=1)
        for result in (full, reference)
    ]
    return {
        "brier": np.quantile(brier, [0.025, 0.975]).tolist(),
        "precision": np.quantile(full_precision - base_precision, [0.025, 0.975]).tolist(),
    }


def main():
    with np.load(ROOT / "data" / "features.npz") as source:
        data = {key: source[key] for key in source.files}
    issues = data["issue"]
    days = data["dates"][issues]
    history = days < "2025-08-01"
    validation = (days >= "2025-08-01") & (days < "2025-09-01")
    development = days < "2025-09-01"
    holdout = ~development
    labels = data["labels"][holdout]
    test_issue = issues[holdout]
    station = data["station"][holdout]
    dates, date_indices = np.unique(days[holdout], return_inverse=True)
    per_day = np.bincount(date_indices)
    positives = by_day(labels, date_indices, len(dates)).astype(int)
    validation_losses = {}
    for name in BASELINES:
        count = FEATURE_COUNTS[name]
        model = train(data, history, count)
        probs = predict(model, data, validation, count)
        validation_losses[name] = float(np.mean(np.square(probs - data["labels"][validation])))
    baseline = min(validation_losses, key=validation_losses.get)
    results = {}
    for name, count in FEATURE_COUNTS.items():
        model = train(data, development, count)
        probs = predict(model, data, holdout, count)
        results[name] = metrics(probs, labels, test_issue, station, date_indices, len(dates))
    intervals = paired_day_intervals(results, baseline, per_day)
    overall = {
        "baseline": baseline, "validation_brier": validation_losses, "results": results,
        "intervals": intervals, "win": intervals["brier"][1] < 0 and intervals["precision"][0] > 0,
        "dates": dates.tolist(), "daily_rows": per_day.tolist(), "daily_events": positives.tolist(),
        "possible_rows": int(data["candidates"][data["dates"] >= "2025-09-01"].sum()),
        "rows": len(labels), "positive": int(labels.sum()), "stations": len(np.unique(station)),
        "hours": len(np.unique(test_issue)),
    }
    (ROOT / "web" / "results.js").write_text(
        "window.STOCKOUT = " + json.dumps(overall, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    for method, scores in results.items():
        print(method, {key: round(value, 6) for key, value in scores.items() if not key.startswith("daily")})
    for key in ("baseline", "validation_brier", "intervals", "win", "possible_rows", "rows", "positive", "stations", "hours"):
        print(key, overall[key])


if __name__ == "__main__":
    main()
