"""Three-hour geomagnetic forecasts with explicit observation and issue clocks."""
import json
import re
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, log_loss
from threadpoolctl import threadpool_limits

from sources import DATA, EXTERNAL_MONTHS, YEARS

ROOT = Path(__file__).resolve().parent
KPS = ("persist", "history", "solar")


def read_kp(lines):
    parsed = {}
    for line in lines:
        if len(line) < 28 or not line[:2].isdigit():
            continue
        year = int(line[:2])
        center = datetime(2000 + year, int(line[2:4]), int(line[4:6]), tzinfo=UTC)
        for index in range(8):
            value = line[12 + 2 * index:14 + 2 * index].strip()
            if value.isdigit() and int(value) <= 90:
                parsed[center + timedelta(hours=3 * index)] = int(value) / 10
    return parsed


def read_omni(lines):
    parsed = {}
    for line in lines:
        words = line.split()
        if len(words) < 29:
            continue
        year, day, hour = map(int, words[:3])
        start = datetime(year, 1, 1, tzinfo=UTC) + timedelta(days=day - 1, hours=hour)
        measurements = [
            float(words[index - 1]) for index in (9, 17, 25, 24, 29)
        ]
        parsed[start] = np.array([
            value if value < fill else np.nan
            for value, fill in zip(measurements, (999.9, 999.9, 9999, 999.9, 99.99))
        ])
    return parsed


def parse_noaa(report):
    issued = re.search(r"^:Issued:\s+(\d{4} \w{3} \d{1,2} \d{4}) UTC", report, re.MULTILINE)
    section = re.search(r"^NOAA Kp index forecast[^\n]*\n([^\n]+)\n(.*)", report, re.MULTILINE | re.DOTALL | re.IGNORECASE)
    if issued is None or section is None:
        return {}
    available = datetime.strptime(issued[1], "%Y %b %d %H%M").replace(tzinfo=UTC)
    columns = []
    for label in re.findall(r"[A-Z][a-z]{2} \d{1,2}", section[1]):
        candidate = datetime.strptime(f"{available.year} {label}", "%Y %b %d").replace(tzinfo=UTC)
        if candidate.date() < available.date() - timedelta(days=5):
            candidate = candidate.replace(year=candidate.year + 1)
        columns.append(candidate)
    result = {}
    for row in section[2].splitlines():
        columns_at_hour = re.match(r"^(\d{2})-\d{2}UT\s+(.*)", row.strip())
        if columns_at_hour is None:
            continue
        values = columns_at_hour[2].split()
        if len(values) != len(columns):
            continue
        for day, raw in zip(columns, values):
            if re.fullmatch(r"\d(?:\.\d+)?", raw):
                target = day + timedelta(hours=int(columns_at_hour[1]))
                if target > available:
                    result[target] = (available, float(raw))
    return result


def by_slot(records, valid, issue):
    eligible = [row for row in records.get(valid, []) if row[0] <= issue]
    return max(eligible, key=lambda row: row[0])[1] if eligible else np.nan


def get_inputs(target, nowcast, omni):
    issue = target - timedelta(minutes=30)
    latest_nowcast = issue - timedelta(hours=5)
    base = latest_nowcast.replace(hour=latest_nowcast.hour // 3 * 3, minute=0)
    kp = np.array([nowcast.get(base - timedelta(hours=3 * lag), np.nan) for lag in range(5)])
    if not np.isfinite(kp[0]):
        return None
    latest_hour = (issue - timedelta(hours=2)).replace(minute=0)
    solar = np.vstack([omni.get(latest_hour - timedelta(hours=i), np.full(5, np.nan))
                       for i in range(6)])
    coupling = np.maximum(0, -solar[:, 1]) * solar[:, 2] / 1000
    features = []
    for column in solar.T:
        valid = column[np.isfinite(column)]
        features.extend([column[0], np.mean(valid) if valid.size else np.nan])
    valid_proxy = coupling[np.isfinite(coupling)]
    features.extend([np.mean(valid_proxy) if valid_proxy.size else np.nan,
                     np.max(valid_proxy) if valid_proxy.size else np.nan])
    return np.r_[kp, np.nanmean(kp), np.nanmax(kp), features]


def load():
    known, truth, solar = {}, {}, {}
    for year in YEARS:
        known.update(read_kp((DATA / f"now-{year}.wdc").read_text().splitlines()))
        final = read_kp((DATA / f"final-{year}.wdc").read_text().splitlines())
        expected = (datetime(year + 1, 1, 1) - datetime(year, 1, 1)).days * 8
        if len(final) < expected * 0.98:
            raise ValueError(f"Definitive Kp for {year} has only {len(final)} of {expected} blocks")
        truth.update(final)
        solar.update(read_omni((DATA / f"omni-{year}.dat").read_text().splitlines()))
    forecasts = defaultdict(list)
    for path in sorted((DATA / "noaa").glob("*geomag_forecast.txt")):
        for key, value in parse_noaa(path.read_text(encoding="ascii", errors="replace")).items():
            forecasts[key].append(value)
    out = []
    for target in sorted(truth):
        inputs = get_inputs(target, known, solar)
        if inputs is not None:
            issue = target - timedelta(minutes=30)
            out.append((target, inputs, truth[target], by_slot(forecasts, target, issue)))
    return out, sum(target.year == 2025 for target in truth)


def persistence(train, labels, predict):
    probabilities = {}
    bins = np.floor(train[:, 0]).astype(int)
    for index in range(10):
        group = labels[bins == index]
        probabilities[index] = (1 + group.sum()) / (2 + len(group))
    return np.array([probabilities[int(kp)] for kp in predict[:, 0]])


def tree(train, labels, predict, count):
    model = HistGradientBoostingClassifier(
        max_iter=110, max_leaf_nodes=13, min_samples_leaf=30, learning_rate=0.08,
        l2_regularization=3, random_state=0, early_stopping=False,
    )
    with threadpool_limits(limits=2):
        return model.fit(train[:, :count], labels).predict_proba(predict[:, :count])[:, 1]


def predict(which, train, labels, rows):
    if which == "persist":
        return persistence(train, labels, rows)
    return tree(train, labels, rows, 7 if which == "history" else rows.shape[1])


def metrics(labels, prediction):
    return {
        "brier": float(np.mean((prediction - labels) ** 2)),
        "logloss": float(log_loss(labels, prediction, labels=[False, True])),
        "ap": float(average_precision_score(labels, prediction)),
    }


def block_interval(dates, per_row):
    days, index = np.unique(dates, return_inverse=True)
    loss = np.bincount(index, weights=per_row)
    counts = np.bincount(index)
    rng = np.random.default_rng(405)
    starts = rng.integers(len(days), size=(2000, -(-len(days) // 7)))
    indices = (starts[:, :, None] + np.arange(7)) % len(days)
    draw = indices.reshape(2000, -1)[:, :len(days)]
    return np.quantile(loss[draw].sum(axis=1) / counts[draw].sum(axis=1), [0.025, 0.975]).tolist()


def main():
    records, expected = load()
    dates, features, true_values, noaa_values = zip(*records)
    years = np.array([date.year for date in dates])
    x = np.array(features)
    y = np.array(true_values) >= 5
    train, validation, development, test = years < 2024, years == 2024, years < 2025, years == 2025
    selection = {
        which: metrics(y[validation], predict(which, x[train], y[train], x[validation]))["brier"]
        for which in ("persist", "history")
    }
    baseline = min(selection, key=selection.get)
    holdout = y[test]
    estimates = {name: predict(name, x[development], y[development], x[test]) for name in KPS}
    scores = {name: metrics(holdout, p) for name, p in estimates.items()}
    target_dates = [day for day, include in zip(dates, test) if include]
    brier_difference = np.square(estimates["solar"] - holdout) - np.square(estimates[baseline] - holdout)
    interval = block_interval(np.array([day.date().isoformat() for day in target_dates]), brier_difference)
    gain = 1 - scores["solar"]["brier"] / scores[baseline]["brier"]
    win = gain >= 0.05 and interval[1] < 0 and scores["solar"]["ap"] > scores[baseline]["ap"]
    noaa_test = np.array(noaa_values)[test]
    overlap = np.array([d.month in EXTERNAL_MONTHS for d in target_dates])
    common = overlap & np.isfinite(noaa_test)
    external = {"matched": int(common.sum()), "possible": int(overlap.sum()), "positive": int(holdout[common].sum())}
    if common.any() and holdout[common].any():
        noaa_ranks = {"noaa": noaa_test, **estimates}
        external["ap"] = {name: float(average_precision_score(holdout[common], values[common]))
                          for name, values in noaa_ranks.items()}
    payload = {
        "scores": scores, "baseline": baseline, "selection": selection, "interval": interval,
        "gain": gain, "win": win, "total": int(test.sum()), "expected": expected,
        "positives": int(holdout.sum()), "external": external,
        "solar_covered": int(np.isfinite(x[test, 7:]).any(axis=1).sum()),
    }
    days = defaultdict(list)
    test_kp = np.array(true_values)[test]
    lagged_kp = x[test, 0]
    for index, objective in enumerate(target_dates):
        days[objective.date().isoformat()].append([
            objective.hour, float(test_kp[index]),
            float(lagged_kp[index]), round(float(estimates["solar"][index]), 5),
            round(float(estimates[baseline][index]), 5),
            None if not np.isfinite(noaa_test[index]) else float(noaa_test[index]),
        ])
    (ROOT / "web" / "results.js").write_text(
        "window.AURORA = " + json.dumps({**payload, "days": days}, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    print(json.dumps(payload, indent=2))


if __name__ == "__main__":
    main()
