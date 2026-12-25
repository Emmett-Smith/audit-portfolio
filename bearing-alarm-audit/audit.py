"""Replay causal alarms for the NASA IMS bearing experiments."""
import csv
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import mean, median

from fetch_data import DIGESTS, ROOT, data_path, digest

FAILURES = {1: {3, 4}, 2: {1}, 3: {3}}
BEARINGS = (1, 2, 3, 4)
METHODS = ("rms", "relative", "fusion")
WARMUP = timedelta(hours=12)
HORIZON = timedelta(hours=24)
MAX_GAP = timedelta(minutes=30)
FIELDS = ("rms", "peak2peak", "kurtosis_pearson")


@dataclass
class Run:
    number: int
    start: datetime
    snapshots: list

    @property
    def end(self):
        return self.snapshots[-1][0]

    @property
    def window(self):
        return self.end - HORIZON

    @property
    def exposure_weeks(self):
        hours = sum(
            (min(right[0], self.window) - left[0]).total_seconds() / 3600
            for left, right in zip(self.snapshots, self.snapshots[1:])
            if left[0] < self.window and right[0] - left[0] <= MAX_GAP
        )
        return hours * len(BEARINGS) / (24 * 7)


def source_snapshots(run):
    path = data_path(run)
    if not path.exists() or digest(path.read_bytes()) != DIGESTS[run]:
        raise ValueError(f"Missing or changed feature file {path.name}. Run python3 fetch_data.py.")
    snapshots = defaultdict(dict)
    axes = 2 if run == 1 else 1
    with path.open(newline="") as file:
        for row in csv.DictReader(file):
            time = datetime.fromisoformat(row["timestamp"])
            if time != datetime.strptime(row["filename"], "%Y.%m.%d.%H.%M.%S"):
                raise ValueError(f"Filename and timestamp disagree at {time}")
            channel = int(row["channel"])
            bearing = int(row["bearing"])
            if (
                not 1 <= channel <= 4 * axes
                or bearing != 1 + (channel - 1) // axes
                or channel in snapshots[time]
                or int(row["n_rows"]) != 20480
            ):
                raise ValueError(f"Unexpected channel layout or sample count at {time}")
            rms, peak, kurtosis = (float(row[key]) for key in FIELDS)
            if not all(math.isfinite(value) and value > 0 for value in (rms, peak, kurtosis)):
                raise ValueError(f"Invalid vibration feature at {time}")
            snapshots[time][channel] = (bearing, math.log(rms), math.log(peak / rms), math.log(kurtosis))
    for time, channels in sorted(snapshots.items()):
        if len(channels) != 4 * axes:
            raise ValueError(f"Incomplete snapshot at {time}")
        yield time, channels


def score_run(run, snapshots):
    start = snapshots[0][0]
    cutoff = start + WARMUP
    commissioning = defaultdict(list)
    for time, channels in snapshots:
        if time >= cutoff:
            break
        for channel, (_, *scores) in channels.items():
            commissioning[channel].append(scores)
    if any(len(commissioning[channel]) < 36 for channel in snapshots[0][1]):
        raise ValueError(f"Run {run} has fewer than 36 commissioning observations per channel")
    references = {
        channel: tuple(median(values) for values in zip(*rows))
        for channel, rows in commissioning.items()
    }
    replay = []
    for time, channels in snapshots:
        if time < cutoff:
            continue
        rms = defaultdict(list)
        shape = defaultdict(list)
        for channel, (bearing, *features) in channels.items():
            drift, crest, kurtosis = (
                value - reference for value, reference in zip(features, references[channel])
            )
            rms[bearing].append(drift)
            shape[bearing].append((crest + kurtosis) / 2)
        absolute = {bearing: max(rms[bearing]) for bearing in BEARINGS}
        scores = {}
        for bearing, level in absolute.items():
            relative = level - median(other for peer, other in absolute.items() if peer != bearing)
            impulse = min(0.5, max(-0.5, max(shape[bearing])))
            scores[bearing] = (level, relative, 0.70 * level + 0.30 * relative + 0.20 * impulse)
        replay.append((time, scores))
    return Run(run, start, replay)


def episodes(snapshots, method, threshold):
    index = METHODS.index(method)
    previous = None
    above = dict.fromkeys(BEARINGS, 0)
    below = above.copy()
    active = dict.fromkeys(BEARINGS, False)
    for time, scores in snapshots:
        if previous is not None and time - previous > MAX_GAP:
            for bearing in BEARINGS:
                above[bearing] = below[bearing] = 0
                active[bearing] = False
        previous = time
        for bearing in BEARINGS:
            if scores[bearing][index] >= threshold:
                above[bearing] += 1
                below[bearing] = 0
                if above[bearing] == 3 and not active[bearing]:
                    active[bearing] = True
                    yield time, bearing
            else:
                above[bearing] = 0
                below[bearing] += 1
                if below[bearing] == 3:
                    active[bearing] = False


def evaluate(run, method, threshold):
    failure_bearings = FAILURES[run.number]
    lead = dict.fromkeys(sorted(failure_bearings), None)
    alerts = []
    premature = bystander = 0
    for time, bearing in episodes(run.snapshots, method, threshold):
        if time < run.window:
            kind = "premature"
            premature += 1
        elif bearing not in failure_bearings:
            kind = "bystander"
            bystander += 1
        else:
            kind = "in window"
            if lead[bearing] is None:
                lead[bearing] = (run.end - time).total_seconds() / 3600
        alerts.append({
            "timestamp": time.isoformat(),
            "bearing": bearing,
            "hours_before_end": (run.end - time).total_seconds() / 3600,
            "kind": kind,
        })
    return {
        "lead_hours": lead,
        "premature": premature,
        "bystander": bystander,
        "exposure_weeks": run.exposure_weeks,
        "alerts": alerts,
    }


def choose_threshold(runs, method):
    def candidate(threshold):
        evaluations = [evaluate(run, method, threshold) for run in runs]
        leads = [lead for result in evaluations for lead in result["lead_hours"].values()]
        premature = sum(result["premature"] for result in evaluations)
        bystander = sum(result["bystander"] for result in evaluations)
        weeks = sum(result["exposure_weeks"] for result in evaluations)
        return {
            "threshold": threshold,
            "hits": sum(lead is not None for lead in leads),
            "total": len(leads),
            "mean_lead": mean(lead or 0 for lead in leads),
            "premature": premature,
            "bystander": bystander,
            "rate": premature / weeks,
        }

    grid = [candidate(index / 20) for index in range(1, 25)]
    feasible = [row for row in grid if row["rate"] <= 0.5]
    if not feasible:
        default = candidate(math.inf)
        default["threshold"] = None
        return default
    return max(
        feasible,
        key=lambda row: (
            row["hits"],
            row["mean_lead"],
            -(row["bystander"] + row["premature"]),
            row["threshold"],
        ),
    )


def summarize(run, policies):
    summaries = {}
    for method, policy in policies.items():
        threshold = policy["threshold"]
        summaries[method] = evaluate(run, method, math.inf if threshold is None else threshold)
    # Store hourly maxima over the final week for the offline chart. Episodes
    # are scored on the original cadence and their exact timestamps are kept.
    buckets = {}
    for time, scores in run.snapshots:
        hours = (time - run.end).total_seconds() / 3600
        if hours < -168:
            continue
        bucket = math.floor(hours)
        values = [value for bearing in BEARINGS for value in scores[bearing]]
        buckets[bucket] = [max(a, b) for a, b in zip(buckets.get(bucket, values), values)]
    return {
        "number": run.number,
        "start": run.start.isoformat(),
        "end": run.end.isoformat(),
        "failed": sorted(FAILURES[run.number]),
        "evaluation_snapshots": len(run.snapshots),
        "methods": summaries,
        "hourly": [[hour, *[round(value, 5) for value in buckets[hour]]] for hour in sorted(buckets)],
    }


def main():
    development = [score_run(run, list(source_snapshots(run))) for run in (1, 2)]
    policies = {method: choose_threshold(development, method) for method in METHODS}
    holdout = score_run(3, list(source_snapshots(3)))
    reports = [summarize(run, policies) for run in [*development, holdout]]
    final = reports[-1]["methods"]
    fusion = final["fusion"]
    baseline = final["rms"]
    fusion_lead = fusion["lead_hours"][3]
    baseline_lead = baseline["lead_hours"][3]
    win = (
        fusion_lead is not None
        and fusion_lead >= (baseline_lead or 0) + 1
        and fusion["premature"] <= baseline["premature"]
        and fusion["bystander"] <= baseline["bystander"]
    )
    payload = {"policies": policies, "runs": reports, "win": win}
    (ROOT / "web" / "results.js").write_text(
        "window.REPLAY = " + json.dumps(payload, separators=(",", ":"), allow_nan=False) + ";\n"
    )
    print(json.dumps({
        "policies": policies,
        "holdout": {m: {k: v for k, v in final[m].items() if k != "alerts"} for m in METHODS},
        "win": win,
    }, indent=2))


if __name__ == "__main__":
    main()
