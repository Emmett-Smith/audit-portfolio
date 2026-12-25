"""Compare hourly spread-shock forecasts across three CAISO hubs."""
import bisect
from calendar import monthrange
import csv
import io
import json
import zipfile
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score, log_loss
from threadpoolctl import threadpool_limits

from sources import DATA, HUBS, MONTHS, STATIONS, YEARS

ROOT = Path(__file__).resolve().parent
CALIFORNIA = ZoneInfo("America/Los_Angeles")
SHOCK = 75
POLICIES = {"calendar": 5, "dayahead": 9, "market": 16, "full": 19}


def reports(path):
    with zipfile.ZipFile(path) as archive:
        for member in archive.namelist():
            if member.endswith(".csv"):
                with archive.open(member) as contents:
                    yield from csv.DictReader(io.TextIOWrapper(contents, encoding="utf-8-sig"))


def prices(path, field):
    data = {}
    for row in reports(path):
        if row["LMP_TYPE"] not in ("LMP", "MCC") or row["NODE"] not in HUBS:
            continue
        moment = datetime.fromisoformat(row["INTERVALSTARTTIME_GMT"]).astimezone(UTC)
        key = row["NODE"], moment, row["LMP_TYPE"]
        value = float(row[field])
        if key in data and data[key] != value:
            raise ValueError(f"Conflicting prices for {key}")
        data[key] = value
    return data


def full_hours(fives):
    groups = defaultdict(dict)
    for (hub, time, kind), value in fives.items():
        if time.second == 0 and time.minute % 5 == 0:
            groups[hub, time.replace(minute=0), kind][time.minute] = value
    checks = set(range(0, 60, 5))
    return {key: float(np.mean(list(rows.values()))) for key, rows in groups.items()
            if rows.keys() == checks}


def loads(path):
    data = {}
    for row in reports(path):
        if row["TAC_AREA_NAME"] == "CA ISO-TAC" and row["XML_DATA_ITEM"] == "SYS_FCST_DA_MW":
            key = datetime.fromisoformat(row["INTERVALSTARTTIME_GMT"]).astimezone(UTC)
            value = float(row["MW"])
            if key in data and data[key] != value:
                raise ValueError(f"Conflicting day-ahead load forecast at {key}")
            data[key] = value
    return data


def metar(hub, years):
    observations = {}
    for year in years:
        with (DATA / f"{year}-{STATIONS[hub]}.csv").open(newline="") as source:
            for row in csv.DictReader(source):
                stamp = datetime.fromisoformat(row["valid"]).replace(tzinfo=UTC)
                observations[stamp] = np.array([
                    float(row[key]) if row[key] else np.nan for key in ("tmpc", "sknt")
                ])
    times = sorted(observations)
    return times, observations


def latest_weather(weather, issue):
    indices, values = weather
    position = bisect.bisect_right(indices, issue - timedelta(minutes=20)) - 1
    if position < 0 or issue - indices[position] > timedelta(hours=2):
        return np.array([np.nan, np.nan])
    return values[indices[position]]


def make_row(hub, target, dawn, real, load, weather):
    issue = target - timedelta(hours=1)
    older = issue - timedelta(hours=2)
    ahead = dawn.get((hub, target, "LMP"), np.nan)
    local = target.astimezone(CALIFORNIA)
    hour = local.hour
    output = [
        HUBS.index(hub), hour, int(local.weekday() >= 5),
        np.sin(2 * np.pi * hour / 24), np.cos(2 * np.pi * hour / 24),
        ahead, dawn.get((hub, target, "MCC"), np.nan), load.get(target, np.nan),
        load.get(target, np.nan) - load.get(target - timedelta(hours=1), np.nan),
    ]
    spread = lambda node, moment: (real.get((node, moment, "LMP"), np.nan)
                                  - dawn.get((node, moment, "LMP"), np.nan))
    output.extend(spread(node, older) for node in HUBS)
    output.extend(real.get((node, older, "MCC"), np.nan) for node in HUBS)
    output.append(spread(hub, older - timedelta(hours=3)))
    temperature, wind = latest_weather(weather, issue)
    output.extend((temperature, wind, temperature * np.sin(2 * np.pi * hour / 24)))
    return output


def load():
    day, actual, load_forecast = {}, {}, {}
    for year in YEARS:
        for month in MONTHS:
            key = f"{year}-{month:02d}"
            day.update(prices(DATA / f"{key}-day.zip", "MW"))
            actual.update(full_hours(prices(DATA / f"{key}-real.zip", "VALUE")))
            load_forecast.update(loads(DATA / f"{key}-load.zip"))
    weather = {hub: metar(hub, YEARS) for hub in HUBS}
    times, hubs, x, y, metadata = [], [], [], [], []
    for (hub, target, kind), spot in sorted(actual.items(), key=lambda record: record[0][1]):
        if kind != "LMP" or (hub, target, "LMP") not in day or target.month not in MONTHS:
            continue
        times.append(target)
        hubs.append(hub)
        features = make_row(hub, target, day, actual, load_forecast, weather[hub])
        x.append(features)
        y.append(spot - day[hub, target, "LMP"] >= SHOCK)
        metadata.append(np.isfinite(features[7]))
    return times, hubs, np.array(x, dtype=np.float32), np.array(y), np.array(metadata)


def climatology(train, label, targets):
    rates = defaultdict(lambda: [0, 0])
    key = lambda row: (int(row[0]), int(row[1]) // 4, bool(row[2]))
    for row, outcome in zip(train, label):
        tally = rates[key(row)]
        tally[0] += int(outcome)
        tally[1] += 1
    return np.array([(rates[key(row)][0] + 1) / (rates[key(row)][1] + 2) for row in targets])


def forecast(policy, x, y, test):
    if policy == "calendar":
        return climatology(x, y, test)
    model = HistGradientBoostingClassifier(
        max_iter=110, max_leaf_nodes=15, learning_rate=0.08, early_stopping=False,
        min_samples_leaf=40, l2_regularization=3, random_state=0,
    )
    count = POLICIES[policy]
    with threadpool_limits(limits=2):
        model.fit(x[:, :count], y)
        return model.predict_proba(test[:, :count])[:, 1]


def scores(y, prediction):
    quota = max(1, int(np.ceil(len(y) / 100)))
    selected = np.argsort(-prediction, kind="stable")[:quota]
    hits = int(y[selected].sum())
    return {
        "brier": float(np.mean((prediction - y) ** 2)),
        "logloss": float(log_loss(y, prediction, labels=[False, True])),
        "ap": float(average_precision_score(y, prediction)) if y.any() else None,
        "quota": quota, "hits": hits, "precision": hits / quota,
    }


def brier_blocks(all_days, effect):
    dates, index = np.unique(all_days, return_inverse=True)
    numerator = np.bincount(index, weights=effect)
    denominator = np.bincount(index)
    random = np.random.default_rng(36)
    starts = random.integers(len(dates), size=(3000, -(-len(dates) // 7)))
    blocks = ((starts[..., None] + np.arange(7)) % len(dates)).reshape(3000, -1)[:, :len(dates)]
    return np.quantile(numerator[blocks].sum(axis=1) / denominator[blocks].sum(axis=1),
                       [0.025, 0.975]).tolist()


def main():
    timestamps, hubs, x, y, load_known = load()
    years = np.array([time.year for time in timestamps])
    months = np.array([time.month for time in timestamps])
    development = years == 2024
    validation = development & (months == 8)
    training = development & ~validation
    holdout = years == 2025
    validation_scores = {}
    for which in ("calendar", "dayahead", "market"):
        p = forecast(which, x[training], y[training], x[validation])
        validation_scores[which] = float(np.mean(np.square(p - y[validation])))
    baseline = min(validation_scores, key=validation_scores.get)
    predictions = {policy: forecast(policy, x[development], y[development], x[holdout]) for policy in POLICIES}
    labels = y[holdout]
    metric = {policy: scores(labels, prediction) for policy, prediction in predictions.items()}
    effect = np.square(predictions["full"] - labels) - np.square(predictions[baseline] - labels)
    dates = np.array([moment.date().isoformat() for moment, keep in zip(timestamps, holdout) if keep])
    interval = brier_blocks(dates, effect)
    gain = 1 - metric["full"]["brier"] / metric[baseline]["brier"]
    decision = gain > 0.05 and interval[1] < 0 and metric["full"]["ap"] > metric[baseline]["ap"]
    tested_hubs = [hub for hub, keep in zip(hubs, holdout) if keep]
    tested_hours = [moment.hour for moment, keep in zip(timestamps, holdout) if keep]
    per_hub = {}
    for hub in HUBS:
        mask = np.array(tested_hubs) == hub
        per_hub[hub] = {
            "rows": int(mask.sum()), "shocks": int(labels[mask].sum()),
            "baseline": scores(labels[mask], predictions[baseline][mask]),
            "full": scores(labels[mask], predictions["full"][mask]),
        }
    daily = defaultdict(lambda: defaultdict(list))
    for i, (hub, date, hour) in enumerate(zip(tested_hubs, dates, tested_hours)):
        daily[date][hub].append([hour, int(labels[i]), round(float(predictions[baseline][i]), 5),
                                 round(float(predictions["full"][i]), 5)])
    headline = {
        "scores": metric, "baseline": baseline, "validation": validation_scores,
        "interval": interval, "gain": gain, "win": decision, "rows": int(holdout.sum()),
        "expected": sum(monthrange(2025, month)[1] for month in MONTHS) * 24 * len(HUBS),
        "shocks": int(labels.sum()), "hubs": per_hub, "load_known": int(load_known[holdout].sum()),
    }
    (ROOT / "web" / "results.js").write_text(
        "window.CAISO = " + json.dumps({**headline, "days": daily}, separators=(",", ":"), allow_nan=False) + ";\n"
    )
    print(json.dumps(headline, indent=2))


if __name__ == "__main__":
    main()
