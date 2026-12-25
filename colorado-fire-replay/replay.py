"""Replay historical wildfire growth on a fixed, known-perimeter domain."""
import csv
import json
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter
from shapely import contains_xy, make_valid, union_all
from shapely.geometry import shape
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from sources import CASES, DATA, HALF_WORLD, STEP, grid

ROOT = Path(__file__).resolve().parent
DEVELOPMENT = ("cameron", "cedar")
HOLDOUT = "south"
RADIUS = 6000
BUDGET = 200
METHODS = {"distance": 1, "geometry": 6, "full": 17}


def fire_date(case, properties):
    if case != "cameron":
        return datetime.strptime(properties["PROG_DATE"], "%Y%m%d").date()
    return datetime.fromtimestamp(properties["date_prog"] / 1000, UTC).date()


def burn_masks(case, x, y):
    with (DATA / case / "dated-progression.json").open() as source:
        features = json.load(source)["features"]
    shapes = defaultdict(list)
    for feature in features:
        if feature["geometry"] is None:
            continue
        day = fire_date(case, feature["properties"])
        shapes[day].append(make_valid(shape(feature["geometry"])))
    masks = {}
    for day, geometries in shapes.items():
        masks[day] = contains_xy(union_all(geometries), x, y)
    return masks


def meteorology(case):
    local_zone = ZoneInfo(CASES[case][-1])
    daylight = defaultdict(list)
    with (DATA / case / "wind.csv").open(newline="") as source:
        for row in csv.DictReader(source):
            local = datetime.fromisoformat(row["valid"]).replace(tzinfo=UTC).astimezone(local_zone)
            if not 6 <= local.hour < 18 or not (row["drct"] and row["sknt"]):
                continue
            speed = float(row["sknt"]) * 0.514444
            heading = np.deg2rad(float(row["drct"]))
            daylight[local.date()].append((-speed * np.sin(heading), -speed * np.cos(heading)))
    return {day: np.mean(values, axis=0) for day, values in daylight.items()}


def days_ahead(masks):
    """Yield a copy of the mapped state before adding each next-day outcome."""
    history = np.zeros_like(next(iter(masks.values())), dtype=bool)
    day_before = None
    last_growth = 0
    for day, observed in sorted(masks.items()):
        next_state = history | observed
        growth = next_state & ~history
        if day_before is not None and day - day_before == timedelta(days=1) and history.any():
            yield day_before, day, history, growth, last_growth
        last_growth = int(growth.sum())
        history = next_state
        day_before = day


def ground_spacing(bounds):
    middle = (bounds[1] + bounds[3]) / 2
    latitude = np.arctan(np.sinh(middle / (HALF_WORLD / np.pi)))
    return float(STEP * np.cos(latitude))


def fuel_groups(fuel):
    ranges = [(90, 99), (100, 109), (120, 129), (140, 149), (160, 179), (180, 199)]
    return [((low <= fuel) & (fuel <= high)).astype(np.float32) for low, high in ranges]


def predictors(history, elevation, fuel, spacing, wind, recent_growth):
    distances, (source_y, source_x) = distance_transform_edt(~history, sampling=spacing, return_indices=True)
    candidates = (~history) & (distances <= RADIUS)
    rows, columns = np.nonzero(candidates)
    d = distances[candidates]
    x_component = (columns - source_x[candidates]) * spacing / d
    y_component = (source_y[candidates] - rows) * spacing / d
    local_density = gaussian_filter(history.astype(np.float32), sigma=3)[candidates]
    uphill = (elevation[candidates] - elevation[source_y[candidates], source_x[candidates]]) / d
    east, north = wind
    values = [
        d, x_component, y_component, local_density,
        np.full_like(d, np.log1p(recent_growth)), np.full_like(d, np.log1p(history.sum())),
        elevation[candidates], uphill, east * x_component + north * y_component,
        np.full_like(d, np.hypot(east, north)), np.full_like(d, north),
        *[group[candidates] for group in fuel_groups(fuel)],
    ]
    return candidates, np.column_stack(values).astype(np.float32)


def load(case):
    with np.load(DATA / case / "landscape.npz") as source:
        elevation, fuel, bounds = (source[name] for name in ("elevation", "fuel", "bounds"))
    x, y = grid(bounds)
    masks = burn_masks(case, x, y)
    winds = meteorology(case)
    spacing = ground_spacing(bounds)
    records = []
    for issue, target, history, growth, previous in days_ahead(masks):
        wind = winds.get(issue, [np.nan, np.nan])
        mask, inputs = predictors(history, elevation, fuel, spacing, wind, previous)
        records.append({
            "issue": issue.isoformat(), "target": target.isoformat(), "inputs": inputs,
            "outcome": growth[mask], "mask": mask, "history": history, "growth": growth,
            "wind_data": issue in winds,
        })
    return records, elevation, spacing


def fit(records, count):
    x = np.concatenate([row["inputs"][:, :count] for row in records])
    y = np.concatenate([row["outcome"] for row in records])
    model = HistGradientBoostingClassifier(
        max_iter=80, max_leaf_nodes=13, learning_rate=0.08,
        min_samples_leaf=32, l2_regularization=3, early_stopping=False, random_state=21,
    )
    return model.fit(x, y)


def rank(probabilities, budget=BUDGET):
    return np.argsort(-probabilities, kind="stable")[:budget]


def evaluate(model, record, count):
    labels = record["outcome"]
    probabilities = model.predict_proba(record["inputs"][:, :count])[:, 1]
    nominated = rank(probabilities)
    hits = int(labels[nominated].sum())
    union = len(nominated) + int(record["growth"].sum()) - hits
    return {
        "ap": float(average_precision_score(labels, probabilities)) if labels.any() else None,
        "iou": hits / union,
        "hits": hits,
        "locations": np.flatnonzero(record["mask"])[nominated],
    }


def mean_ap(results):
    return float(np.mean([row["ap"] for row in results if row["ap"] is not None]))


def choose(cases):
    validation = {}
    for key in ("distance", "geometry"):
        count = METHODS[key]
        evaluations = []
        for train, holdout in (DEVELOPMENT, DEVELOPMENT[::-1]):
            model = fit(cases[train], count)
            evaluations.append(mean_ap([evaluate(model, row, count) for row in cases[holdout]]))
        validation[key] = float(np.mean(evaluations))
    return max(validation, key=validation.get), validation


def summarize(results):
    return {
        "ap": mean_ap(results),
        "iou": float(np.mean([row["iou"] for row in results])),
        "hits": sum(row["hits"] for row in results),
    }


def compress_grid(mask):
    return np.flatnonzero(mask).tolist()


def main():
    cases = {case: load(case)[0] for case in DEVELOPMENT}
    with threadpool_limits(limits=2):
        baseline, validation = choose(cases)
        training = [row for case in DEVELOPMENT for row in cases[case]]
        models = {key: fit(training, count) for key, count in METHODS.items()}
        holdout, elevation, spacing = load(HOLDOUT)
        results = {
            key: [evaluate(models[key], row, count) for row in holdout]
            for key, count in METHODS.items()
        }
    scores = {method: summarize(values) for method, values in results.items()}
    differences = np.array([a["ap"] - b["ap"] for a, b in zip(results["full"], results[baseline])
                            if a["ap"] is not None])
    resample = np.random.default_rng(271).integers(len(differences), size=(3000, len(differences)))
    interval = np.quantile(differences[resample].mean(axis=1), [0.025, 0.975]).tolist()
    win = interval[0] > 0 and scores["full"]["iou"] > scores[baseline]["iou"]
    daily = []
    for index, row in enumerate(holdout):
        daily.append({
            "issue": row["issue"], "target": row["target"],
            "burned": compress_grid(row["history"]), "new": compress_grid(row["growth"]),
            "nominations": {method: values[index]["locations"].tolist()
                            for method, values in results.items()},
            "hits": {method: values[index]["hits"] for method, values in results.items()},
        })
    summary = {
        "baseline": baseline, "validation": validation, "scores": scores, "interval": interval, "win": win,
        "development_days": {case: len(rows) for case, rows in cases.items()},
        "holdout_days": len(holdout), "weather_days": sum(row["wind_data"] for row in holdout),
        "ap_days": int(len(differences)), "ground_spacing": spacing,
        "domain_growth": sum(int(row["outcome"].sum()) for row in holdout),
        "total_growth": sum(int(row["growth"].sum()) for row in holdout),
    }
    payload = {
        **summary, "days": daily, "shape": elevation.shape,
        "elevation": elevation.round().astype(int).ravel().tolist(),
    }
    (ROOT / "web" / "results.js").write_text(
        "window.FIRE_REPLAY = " + json.dumps(payload, allow_nan=False, separators=(",", ":")) + ";\n"
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
