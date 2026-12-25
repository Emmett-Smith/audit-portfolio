"""Point-in-time comparison of Bitcoin calls and binary threshold quotes."""

from dataclasses import dataclass
from math import exp, isfinite, log, sqrt
from statistics import NormalDist, mean

MINUTE = 60
HOUR = 3600
MAX_AGE = 120
MAX_SKEW = 30
NORMAL = NormalDist()


@dataclass(frozen=True)
class Quote:
    strike: float
    bid: float
    ask: float
    ts: int
    available: int

    @property
    def midpoint(self):
        return (self.bid + self.ask) / 2


def integer(value):
    if type(value) is not int or value <= 0:
        raise ValueError("Timestamps and averaging windows must be positive integers.")
    return value


def price(value):
    if type(value) not in (int, float) or not isfinite(value) or value < 0:
        raise ValueError("Prices and strikes must be finite nonnegative numbers.")
    return value


def terms(values):
    benchmark = values["benchmark"]
    if not isinstance(benchmark, str) or not benchmark.strip():
        raise ValueError("A benchmark name is required.")
    return {"benchmark": benchmark, "expiry": integer(values["expiry"]),
            "window": integer(values["window"])}


def quotes(rows, *, binary=False):
    index = {}
    for row in rows:
        strike = price(row["strike"])
        bid, ask = price(row["bid"]), price(row["ask"])
        ts, available = integer(row["ts"]), integer(row["available"])
        if not strike or strike in index or bid > ask or ts > available or (binary and ask > 1):
            raise ValueError("Invalid quote, duplicate strike, or inconsistent timestamp.")
        index[strike] = Quote(strike, bid, ask, ts, available)
    return index


def problems(options, binary):
    labels = {"benchmark": "Settlement index differs", "expiry": "Settlement time differs",
              "window": "Averaging window differs"}
    return [label for key, label in labels.items() if options[key] != binary[key]]


def eligible(quote, at):
    return quote is not None and quote.available <= at and at - quote.ts <= MAX_AGE


def spread_probability(low, middle, high, discount):
    """Return a central call spread and one-sided bounds around the threshold."""
    left_width = (middle.strike - low.strike) * discount
    right_width = (high.strike - middle.strike) * discount
    lower = max(0.0, (middle.bid - high.ask) / right_width)
    upper = min(1.0, (low.ask - middle.bid) / left_width)
    estimate = (low.midpoint - high.midpoint) / (left_width + right_width)
    if not 0 <= lower <= estimate <= upper <= 1:
        return None
    return {"lower": lower, "estimate": estimate, "upper": upper}


def slice_frame(frame, option_terms, binary_terms):
    at = integer(frame["at"])
    if at >= min(option_terms["expiry"], binary_terms["expiry"]):
        raise ValueError("Snapshots must precede both settlements.")
    discount = price(frame["discount"])
    if not 0 < discount <= 1:
        raise ValueError("The discount factor must be in (0, 1].")
    option_quotes = quotes(frame["calls"])
    market_quotes = quotes(frame["binary"], binary=True)
    call_strikes = sorted(option_quotes)
    triplets = {middle: (option_quotes[low], option_quotes[middle], option_quotes[high])
                for low, middle, high in zip(call_strikes, call_strikes[1:], call_strikes[2:])}
    differences = problems(option_terms, binary_terms)
    rows = []
    for strike in sorted(market_quotes):
        binary = market_quotes[strike]
        point = {"strike": strike, "market": binary.midpoint if eligible(binary, at) else None,
                 "market_bid": binary.bid if eligible(binary, at) else None,
                 "market_ask": binary.ask if eligible(binary, at) else None,
                 "option": None, "difference": None, "flag": None}
        nearby = triplets.get(strike)
        if not eligible(binary, at):
            point["flag"] = "Binary quote unavailable or stale"
        elif not nearby:
            point["flag"] = "No bracketing calls on a common strike"
        elif not all(eligible(quote, at) for quote in nearby):
            point["flag"] = "Call quote unavailable or stale"
        else:
            stamps = [binary.ts, *(quote.ts for quote in nearby)]
            if max(stamps) - min(stamps) > MAX_SKEW:
                point["flag"] = "Quote clocks exceed 30 seconds"
            else:
                point["option"] = spread_probability(*nearby, discount)
                if not point["option"]:
                    point["flag"] = "Inconsistent call-spread bounds"
                elif differences:
                    point["flag"] = "Settlement terms differ"
                else:
                    point["difference"] = point["market"] - point["option"]["estimate"]
        rows.append(point)
    return {"at": at, "points": rows}


def prepare(record):
    option, binary = terms(record["option_terms"]), terms(record["binary_terms"])
    if type(record["synthetic"]) is not bool:
        raise ValueError("Mark each event as synthetic or observed.")
    frames = sorted((slice_frame(frame, option, binary) for frame in record["frames"]),
                    key=lambda frame: frame["at"])
    if not frames or len({frame["at"] for frame in frames}) != len(frames):
        raise ValueError("An event requires uniquely timestamped frames.")
    outcome = record.get("settlement")
    if outcome is not None:
        outcome = {"value": price(outcome["value"]), "available": integer(outcome["available"])}
        if outcome["available"] < binary["expiry"]:
            raise ValueError("The result cannot be available before settlement.")
    return {"event": record["event"], "label": record["label"], "option_terms": option,
            "binary_terms": binary, "differences": problems(option, binary),
            "synthetic": record["synthetic"], "frames": frames, "settlement": outcome}


def load(records):
    try:
        prepared = [prepare(record) for record in records]
        if len({item["event"] for item in prepared}) != len(prepared):
            raise ValueError("Replay event IDs must be unique.")
        return prepared
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError("Invalid option replay schema.") from error


def score(events, start, asof):
    """Score identical eligible strikes once per observed expiry, with equal event weights."""
    if start >= asof:
        raise ValueError("The holdout start must precede the evaluation cutoff.")
    scored = []
    selected = []
    for event in events:
        expiry = event["binary_terms"]["expiry"]
        if event["synthetic"] or expiry < start or expiry >= asof:
            continue
        outcome = event["settlement"]
        frames = [frame for frame in event["frames"] if start <= frame["at"]
                  and expiry - 28 * HOUR <= frame["at"] <= expiry - 20 * HOUR]
        reason = None
        if event["differences"]:
            reason = "Settlement terms differ"
        elif outcome is None or outcome["available"] > asof:
            reason = "Settlement unavailable at cutoff"
        elif not frames:
            reason = "No snapshot 20–28 hours before expiry"
        else:
            frame = frames[-1]
            points = [point for point in frame["points"] if point["difference"] is not None]
            if not points:
                reason = "No synchronized paired strikes"
        if reason:
            selected.append({"event": event["event"], "status": reason})
            continue
        losses = [
            ((point["market"] - (outcome["value"] > point["strike"])) ** 2,
             (point["option"]["estimate"] - (outcome["value"] > point["strike"])) ** 2)
            for point in points
        ]
        row = {"event": event["event"], "status": "Scored", "at": frame["at"],
               "strikes": len(points), "market_brier": mean(x[0] for x in losses),
               "options_brier": mean(x[1] for x in losses)}
        scored.append(row)
        selected.append(row)
    return {"events": selected, "scored_events": len(scored),
            "scored_strikes": sum(row["strikes"] for row in scored),
            "market_brier": mean(row["market_brier"] for row in scored) if scored else None,
            "options_brier": mean(row["options_brier"] for row in scored) if scored else None}


def demo():
    expiry = 1797580800  # 2026-12-18 08:00 UTC
    strikes = range(38000, 53000, 1000)
    frames = []
    for index in range(24):
        at = expiry - 29 * HOUR + index * HOUR
        remaining = (expiry - at) / HOUR
        forward = 44600 + 1300 * exp(-((index - 13) / 4) ** 2) - 470 * exp(-((index - 6) / 2) ** 2)
        volatility = .72 + .80 * exp(-((index - 10) / 3) ** 2)
        scale = volatility * sqrt(remaining / (24 * 365))
        frame = {"at": at, "discount": 1, "calls": [], "binary": []}
        for strike in strikes:
            d2 = log(forward / strike) / scale - scale / 2
            call = forward * NORMAL.cdf(d2 + scale) - strike * NORMAL.cdf(d2)
            frame["calls"].append({"strike": strike, "bid": max(0, call - 7), "ask": call + 7,
                                   "ts": at - 8, "available": at - 6})
            if strike not in (strikes[0], strikes[-1]):
                probability = NORMAL.cdf(d2 - .24 + .55 * exp(-((index - 9) / 2.3) ** 2))
                frame["binary"].append({"strike": strike, "bid": max(0, probability - .019),
                                        "ask": min(1, probability + .019), "ts": at - 12,
                                        "available": at - 10})
        if index in (5, 6):
            # First-arrival replay deliberately leaves a hole at the centre strike.
            frame["calls"][6]["available"] = at + 1
        frames.append(frame)
    common = {"benchmark": "Simulated USD BTC index", "expiry": expiry, "window": 1800}
    return load([
        {"event": "matched", "label": "Same settlement terms", "synthetic": True,
         "option_terms": common, "binary_terms": common, "frames": frames},
        {"event": "different", "label": "Deribit expiry vs Kalshi +30 min", "synthetic": True,
         "option_terms": {**common, "benchmark": "Deribit BTC index"},
         "binary_terms": {"benchmark": "CF BRTI", "expiry": expiry + 30 * MINUTE, "window": MINUTE},
         "frames": frames},
    ])
