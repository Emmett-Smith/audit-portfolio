"""Judge late ESA risk classification at a fixed 48-hour cutoff."""
import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, precision_recall_curve
from threadpoolctl import threadpool_limits

from sources import DATA, EXPECTED, digest

ROOT = Path(__file__).resolve().parent
CUT = 2
HIGH_RISK = -6
BUDGET = 100
CURRENT = ("risk", "time_to_tca")
ADVANCED = (
    "miss_distance", "relative_speed", "t_obs_available", "t_obs_used",
    "c_obs_available", "c_obs_used", "t_position_covariance_det", "c_position_covariance_det",
    "t_sigma_r", "t_sigma_t", "t_sigma_n", "c_sigma_r", "c_sigma_t", "c_sigma_n",
    "F10", "F3M", "SSN", "AP",
)
TREND = (*CURRENT, "early", "prefix_max", "prefix_min", "slope", "message_count")
FEATURES = {"recent": CURRENT, "trend": TREND, "full": (*TREND, *ADVANCED)}
COLUMNS = {"event_id", *CURRENT, *ADVANCED}


def feature_rows(messages):
    prefix = messages.loc[messages.time_to_tca >= CUT].copy()
    prefix = prefix.replace([np.inf, -np.inf], np.nan).dropna(subset=["risk", "time_to_tca"])
    prefix = prefix.sort_values(["event_id", "time_to_tca"], ascending=[True, False], kind="stable")
    groups = prefix.groupby("event_id", sort=True)
    latest = groups.tail(1).set_index("event_id")
    initial = groups[["risk", "time_to_tca"]].first()
    latest["early"] = initial.risk
    latest["prefix_max"] = groups.risk.max()
    latest["prefix_min"] = groups.risk.min()
    elapsed = (initial.time_to_tca - latest.time_to_tca).replace(0, np.nan)
    latest["slope"] = (latest.risk - latest.early) / elapsed
    latest["message_count"] = groups.size()
    for column in ("miss_distance", "t_position_covariance_det", "c_position_covariance_det"):
        if column in latest:
            latest[column] = np.log1p(latest[column].where(latest[column] >= 0))
    return latest


def late_labels(messages):
    if "time_to_tca" not in messages:
        if messages.event_id.duplicated().any():
            raise ValueError("Unordered private labels have duplicate events")
        return messages.set_index("event_id").risk.dropna()
    close = messages.loc[messages.time_to_tca.between(0, 1, inclusive="left")]
    close = close.dropna(subset=["risk"]).sort_values("time_to_tca", ascending=False, kind="stable")
    return close.groupby("event_id").risk.last()


def build_examples(messages, labels):
    examples = feature_rows(messages).join(labels.rename("outcome"), how="inner")
    return examples.sort_index()


def compare_model(train, test, columns):
    model = HistGradientBoostingClassifier(
        learning_rate=0.07, max_iter=95, max_leaf_nodes=11, min_samples_leaf=30,
        l2_regularization=2, early_stopping=False, random_state=19,
    )
    keys = list(columns)
    targets = train.outcome.to_numpy() >= HIGH_RISK
    with threadpool_limits(limits=2):
        model.fit(train[keys], targets)
        return model.predict_proba(test[keys])[:, 1]


def validation_mask(ids):
    return np.array([
        int.from_bytes(hashlib.sha256(str(value).encode()).digest()[:2], "big") % 4 == 0
        for value in ids
    ])


def score(events, labels, probabilities):
    ordering = np.lexsort((events, -probabilities))
    selected = ordering[:BUDGET]
    hits = int(labels[selected].sum())
    precision, recall, _ = precision_recall_curve(labels, probabilities)
    kept = np.unique(np.linspace(0, len(precision) - 1, min(85, len(precision))).astype(int))
    return {
        "ap": float(average_precision_score(labels, probabilities)),
        "brier": float(np.mean((labels - probabilities) ** 2)),
        "hits": hits,
        "recall": hits / int(labels.sum()),
        "budget": len(selected),
        "curve": [[round(float(recall[i]), 5), round(float(precision[i]), 5)] for i in kept],
    }


def bootstrap_gain(labels, full, baseline):
    random = np.random.default_rng(213)
    changes = []
    for _ in range(1500):
        chosen = random.integers(0, len(labels), len(labels))
        outcomes = labels[chosen]
        if outcomes.any():
            changes.append(average_precision_score(outcomes, full[chosen])
                           - average_precision_score(outcomes, baseline[chosen]))
    return np.quantile(changes, [0.025, 0.975]).tolist()


def verified_sources():
    for filename, checksum in EXPECTED.items():
        if digest(DATA / filename) != checksum:
            raise ValueError(f"Local ESA source changed: {filename}")
    with zipfile.ZipFile(DATA / "train_data.zip") as archive:
        matches = [name for name in archive.namelist() if name.endswith("train_data.csv")]
        if len(matches) != 1:
            raise ValueError("Expected exactly one ESA development table")
        with archive.open(matches[0]) as stream:
            train = pd.read_csv(stream, usecols=lambda column: column.strip() in COLUMNS)
    test = pd.read_csv(DATA / "test_data.csv", usecols=lambda column: column.strip() in COLUMNS)
    stored_labels = pd.read_csv(
        DATA / "test_data_private.csv",
        usecols=lambda column: column.strip() in {"event_id", "time_to_tca", "true_risk"},
    )
    for table in (train, test, stored_labels):
        table.columns = table.columns.str.strip()
    if "true_risk" not in stored_labels:
        raise ValueError("Missing ESA private true_risk labels")
    return train, test, stored_labels.rename(columns={"true_risk": "risk"})


def main():
    train, test, private = verified_sources()
    development = build_examples(train, late_labels(train))
    holdout = build_examples(test, late_labels(private))
    mask = validation_mask(development.index)
    validation_targets = development.loc[mask, "outcome"] >= HIGH_RISK
    baselines = {
        name: float(average_precision_score(validation_targets, compare_model(
            development.loc[~mask], development.loc[mask], FEATURES[name]
        )))
        for name in ("recent", "trend")
    }
    baseline = max(baselines, key=baselines.get)
    probabilities = {name: compare_model(development, holdout, columns)
                          for name, columns in FEATURES.items()}
    labels = holdout.outcome.to_numpy() >= HIGH_RISK
    results = {name: score(holdout.index.to_numpy(), labels, p) for name, p in probabilities.items()}
    interval = bootstrap_gain(labels, probabilities["full"], probabilities[baseline])
    gain = results["full"]["ap"] / results[baseline]["ap"] - 1
    win = gain >= 0.10 and interval[0] > 0 and results["full"]["hits"] >= results[baseline]["hits"]
    payload = {
        "train_count": len(development), "train_positive": int((development.outcome >= HIGH_RISK).sum()),
        "holdout_count": len(holdout), "holdout_total": int(test.event_id.nunique()),
        "holdout_positive": int(labels.sum()), "baseline": baseline, "validation": baselines,
        "results": results, "interval": interval, "gain": gain, "win": win,
    }
    (ROOT / "web" / "results.js").write_text(
        "window.ESA_AUDIT = " + json.dumps(payload, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    for key, value in payload.items():
        if key == "results":
            for name, result in value.items():
                print(name, {label: score for label, score in result.items() if label != "curve"})
        else:
            print(key, value)


if __name__ == "__main__":
    main()
