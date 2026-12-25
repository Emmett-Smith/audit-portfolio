"""As-of Denver temperature forecasts and a held-out Kalshi comparison."""
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
import gzip
import json
from math import erf, isfinite, log, sqrt
from pathlib import Path
from random import Random
from statistics import fmean

from .store import epoch
from .weather_sources import TEST_END, TEST_START, market_day

HOUR = 3600
MST = timezone(timedelta(hours=-7))
TRAIN_CUTOFF = epoch("2026-01-01T00:00:00Z")


def day_start(day):
    return int(datetime.combine(day, time(), MST).timestamp())


def temperature(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if isfinite(value) and -80 <= value <= 150 else None


def weather_days(inputs, year):
    weather = defaultdict(lambda: {"obs": {}, "lamp": {}, "cli": None})
    for row in inputs["asos"]:
        t = epoch(row["valid"].replace(" ", "T") + ":00Z")
        temp = temperature(row["tmpf"])
        if t is not None and temp is not None:
            weather[datetime.fromtimestamp(t, MST).date()]["obs"][t] = temp

    for row in inputs["lamp"]:
        run = epoch(row["runtime"].replace(" ", "T") + "Z")
        t = epoch(row["ftime"].replace(" ", "T") + "Z")
        temp = temperature(row["tmp"])
        if run is None or t is None or temp is None:
            continue
        day = datetime.fromtimestamp(t, MST).date()
        if run == day_start(day) + 5 * HOUR:
            weather[day]["lamp"][t] = temp

    for row in inputs["cli"]:
        day = date.fromisoformat(row["valid"])
        high = temperature(row["high"])
        t = int(datetime.strptime(row["product"].split("-", 1)[0], "%Y%m%d%H%M")
                .replace(tzinfo=timezone.utc).timestamp())
        if row["station"] == "KDEN" and high is not None and t >= day_start(day) + 24 * HOUR:
            weather[day]["cli"] = [t, high]
    return {day: item for day, item in weather.items()
            if day.year == int(year) and (11, 15) <= (day.month, day.day) <= (12, 24)}


def signal(day, weather):
    start = day_start(day)
    decision = start + 12 * HOUR
    # A fixed latency margin for historical METARs whose wire receipt was not captured.
    prior = [v for t, v in weather["obs"].items() if t + 15 * 60 <= decision]
    future_hours = range(decision, start + 24 * HOUR, HOUR)
    if len(prior) < 8 or any(t not in weather["lamp"] for t in future_hours):
        return None
    guidance = max(weather["lamp"][t] for t in future_hours)
    return max(max(prior), guidance), guidance


def train(weather):
    residuals = [[], []]
    for day, inputs in sorted(weather.items()):
        cli = inputs["cli"]
        predictors = signal(day, inputs)
        if cli is None or cli[0] >= TRAIN_CUTOFF or predictors is None:
            continue
        for residual, predictor in zip(residuals, predictors):
            residual.append(cli[1] - predictor)
    if len(residuals[0]) < 30:
        raise ValueError("Fewer than 30 eligible pre-holdout weather days")
    return residuals


def mass(prediction, residuals, low, high):
    # For integer settlement, bin boundaries are halfway between adjacent values.
    def cdf(bound, residual):
        return (1 + erf((bound - prediction - residual) / sqrt(2))) / 2

    return fmean((1 if high is None else cdf(high + 0.5, r)) -
                 (0 if low is None else cdf(low - 0.5, r)) for r in residuals)


def bounds(market):
    rule = market["rules_primary"]
    if "maximum temperature recorded at Denver (CLIDEN)" not in rule or "The Weather Company" not in rule:
        raise ValueError(f"Unreviewed settlement terms for {market['ticker']}")
    low, high = market.get("floor_strike"), market.get("cap_strike")
    kind = market["strike_type"]
    if kind == "between" and low is not None and high is not None and low <= high:
        return int(low), int(high)
    if kind == "greater" and low is not None:
        return int(low) + 1, None
    if kind == "less" and high is not None:
        return None, int(high) - 1
    raise ValueError(f"Unsupported bracket for {market['ticker']}")


def book_trace(candles, start, opened, closed):
    trace = {}
    for candle in candles:
        t = candle["end_period_ts"]
        if not max(opened, start) <= t < min(closed, start + 24 * HOUR):
            continue
        try:
            b = float(candle["yes_bid"]["close_dollars"])
            a = float(candle["yes_ask"]["close_dollars"])
        except (KeyError, TypeError, ValueError):
            continue
        # A zero bid or unit ask does not give a defensible two-sided midpoint.
        if 0 < b <= a < 1:
            trace[t] = [t, b, a]
    return [trace[t] for t in sorted(trace)]


def quote_asof(trace, t):
    return next((q for q in reversed(trace) if 0 <= t - q[0] <= HOUR), None)


def make_day(day, inputs, markets, candles, residuals):
    start = day_start(day)
    decision = start + 12 * HOUR
    predictions = signal(day, inputs)
    checked = []
    values = set()
    for m in markets:
        low, high = bounds(m)
        settled = temperature(m["expiration_value"])
        closed = epoch(m["close_time"])
        opened = epoch(m["open_time"])
        t = epoch(m.get("settlement_ts"))
        if t is None or settled is None or opened is None or closed is None or t <= decision:
            continue
        hit = int((low is None or low <= settled) and (high is None or settled <= high))
        if m["result"] not in ("yes", "no") or hit != int(m["result"] == "yes"):
            continue
        values.add(settled)
        probabilities = ([mass(p, errors, low, high) for p, errors in zip(predictions, residuals)]
                         if predictions is not None else [None, None])
        checked.append({"id": m["ticker"], "low": low, "high": high, "p": probabilities,
                        "open": opened, "close": closed, "settled": t, "hit": hit,
                        "quotes": book_trace(candles.get(m["ticker"], []), start, opened, closed)})
    checked.sort(key=lambda m: float("-inf") if m["low"] is None else m["low"])
    if len(values) != 1 or sum(m["hit"] for m in checked) != 1 or len(checked) != len(markets):
        raise ValueError(f"{day}: incomplete or inconsistent settlement evidence")
    return {"date": day.isoformat(), "start": start, "decision": decision,
            "forecast_at": start + 6 * HOUR, "prediction": predictions,
            "obs": [[t, t + 15 * 60, v] for t, v in sorted(inputs["obs"].items())],
            "lamp": sorted(inputs["lamp"].items()), "cli": inputs["cli"],
            "settlement": [max(m["settled"] for m in checked), values.pop()],
            "brackets": checked}


def loss(p, y):
    probability = min(1 - 1e-6, max(1e-6, p))
    return (p - y) ** 2, -log(probability if y else 1 - probability)


def evaluate(days):
    day_scores = []
    coverage = Counter()
    for day in days:
        matched = []
        for m in day["brackets"]:
            coverage["contracts"] += 1
            q = quote_asof(m["quotes"], day["decision"])
            if not m["open"] <= day["decision"] < m["close"] or q is None:
                coverage["no_quote"] += 1
                continue
            if m["p"][0] is None:
                coverage["no_weather"] += 1
                continue
            coverage["scored"] += 1
            matched.append([loss(p, m["hit"]) for p in [*m["p"], (q[1] + q[2]) / 2]])
        if matched:
            day_scores.append((date.fromisoformat(day["date"]),
                               [[fmean(row[i][j] for row in matched) for j in range(2)] for i in range(3)]))
    if not day_scores:
        return {"coverage": coverage, "days": 0}
    methods = ("combined", "lamp", "market")
    means = {name: [fmean(row[i][j] for _, row in day_scores) for j in range(2)]
             for i, name in enumerate(methods)}

    weeks = defaultdict(list)
    for day, row in day_scores:
        weeks[day.isocalendar()[:2]].append([row[0][j] - row[2][j] for j in range(2)])
    blocks = list(weeks.values())
    rng = Random(618)
    draws = [list(item for block in rng.choices(blocks, k=len(blocks)) for item in block)
             for _ in range(2500)] if len(blocks) >= 4 else []
    intervals = []
    for j in range(2):
        series = sorted(fmean(row[j] for row in draw) for draw in draws)
        intervals.append([series[62], series[2437]] if series else None)
    return {"coverage": coverage, "days": len(day_scores), "weeks": len(blocks),
            "scores": means, "difference95": intervals}


def replay(inputs):
    weather = {day: data for year, records in inputs.items() if year.isdigit()
               for day, data in weather_days(records, year).items()}
    residuals = train(weather)
    groups = defaultdict(list)
    for m in inputs["markets"]:
        groups[market_day(m)].append(m)
    days = [make_day(day, weather.get(day, {"obs": {}, "lamp": {}, "cli": None}),
                     markets, inputs["candles"], residuals) for day, markets in sorted(groups.items())]
    return {"synthetic": False, "training_days": len(residuals[0]),
            "test_start": TEST_START.isoformat(), "test_end": TEST_END.isoformat(),
            "days": days, "evaluation": evaluate(days)}


def demo():
    start = day_start(date(2026, 12, 16))
    decision = start + 12 * HOUR
    cases = [(None, 51), (52, 53), (54, 55), (56, 57), (58, 59), (60, None)]
    day = {"date": "2026-12-16", "start": start, "decision": decision, "forecast_at": start + 6 * HOUR,
           "prediction": [57, 55],
           "obs": [[start + h * HOUR, start + h * HOUR + 900, temp] for h, temp in enumerate(
               [34, 33, 33, 32, 33, 34, 36, 41, 47, 52, 54, 56, 57, 58, 59, 58, 55, 51, 47, 44, 42, 39, 37, 36])],
           "lamp": [[start + h * HOUR, t] for h, t in enumerate(
               [39, 42, 46, 50, 53, 54, 54, 55, 54, 51, 48, 44, 42, 39, 37, 36, 35, 34], start=6)],
           "cli": [start + 25 * HOUR, 60], "settlement": [start + 31 * HOUR, 60], "brackets": []}
    for i, (low, high) in enumerate(cases):
        midpoint = (0.04, 0.11, 0.24, 0.36, 0.17, 0.08)[i]
        day["brackets"].append({"id": f"SIM-DEN-{i+1}", "low": low, "high": high,
            "p": [mass(p, [-3, -1, 0, 1, 2, 3], low, high) for p in day["prediction"]],
            "open": start - HOUR, "close": start + 24 * HOUR, "settled": day["settlement"][0],
            "hit": int(i == 5), "quotes": [[decision + offset * HOUR, midpoint - .02, midpoint + .02]
                                          for offset in (-3, -2, -1, 0, 1, 2, 3)]})
    return {"synthetic": True, "days": [day]}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with gzip.open(args.inputs, "rt", encoding="utf-8") as stream:
        result = replay(json.load(stream))
    temporary = args.output.with_name(args.output.name + ".part")
    temporary.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False), encoding="utf-8")
    temporary.replace(args.output)
    print(json.dumps(result["evaluation"], indent=2))
