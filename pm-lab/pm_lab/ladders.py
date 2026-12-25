"""Synchronized Kalshi threshold curves and a fixed-horizon forecast check."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from math import isfinite
import re
from statistics import mean

from .store import unpack

DAY = 86400
SERIES = {
    "KXCPICOREYOY": "Core CPI · year over year",
    "KXCPIYOY": "Headline CPI · year over year",
    "KXGDP": "Real GDP · advance estimate",
    "DEMO-THRESHOLDS": "Synthetic core CPI",
}
SOURCES = {"book", "kpm-snapshot-4h", "synthetic-ladder"}
STRIKE = re.compile(r"\bmore than\s+([+-]?\d+(?:\.\d+)?)", re.IGNORECASE)


def rule_key(raw):
    text = " ".join(str(raw.get("rules_primary") or "").split()).casefold()
    strike = STRIKE.search(text)
    floor = raw.get("floor_strike")
    if raw.get("strike_type") != "greater" or floor is None or not strike:
        return None
    try:
        if not isfinite(float(floor)) or Decimal(strike.group(1)) != Decimal(str(floor)):
            return None
    except (TypeError, ValueError, InvalidOperation, OverflowError):
        return None
    settings = ("rules_secondary", "custom_strike", "settlement_timer_seconds", "can_close_early")
    return (text[:strike.start(1)] + "#" + text[strike.end(1):],
            *(str(raw.get(key)) for key in settings))


def groups(db):
    grouped = defaultdict(list)
    for row in db.execute(
        "SELECT market_id,event_id,series,close_ts,raw FROM market "
        "WHERE venue='kalshi' AND series IN (?,?,?,?) AND close_ts IS NOT NULL", tuple(SERIES)
    ):
        raw = unpack(row["raw"])
        key = rule_key(raw) if isinstance(raw, dict) else None
        if key is not None:
            group = row["event_id"], row["close_ts"], key
            grouped[group].append((float(raw["floor_strike"]), row["market_id"], row["series"]))
    candidates = defaultdict(list)
    for (event, close, _), strikes in grouped.items():
        if len(strikes) >= 3 and len({strike for strike, _, _ in strikes}) == len(strikes):
            candidates[event].append((close, sorted(strikes)))
    # An event with multiple eligible rule families or closing clocks is ambiguous.
    return {event: found[0] for event, found in candidates.items() if len(found) == 1}


def snapshots(db, group):
    close, strikes = group
    marks = defaultdict(list)
    for strike, market, _ in strikes:
        first_settlement = db.execute(
            "SELECT min(available_ts) FROM settlement WHERE venue='kalshi' AND market_id=?", (market,)
        ).fetchone()[0]
        deadline = min(close, first_settlement) if first_settlement is not None else close
        for row in db.execute(
            """SELECT ts,available_ts,source,bid,ask FROM quote
               WHERE venue='kalshi' AND market_id=? AND ts <= available_ts AND available_ts < ?
                 AND bid >= 0 AND ask <= 1 AND bid < ask AND (bid > 0 OR ask < 1)""",
            (market, deadline),
        ):
            if row["source"] in SOURCES:
                key = row["available_ts"], row["ts"], row["source"]
                marks[key].append((strike, market, row["bid"], row["ask"]))
    return {key: rows for key, rows in sorted(marks.items(), reverse=True) if len(rows) >= 3}


def nonincreasing(values):
    """Pool adjacent violations under equal-weight squared error."""
    blocks = []
    for value in values:
        blocks.append((value, 1))
        while len(blocks) > 1:
            left, right = blocks[-2:]
            if left[0] / left[1] >= right[0] / right[1]:
                break
            blocks[-2:] = [(left[0] + right[0], left[1] + right[1])]
    return [total / count for total, count in blocks for _ in range(count)]


def fit(rows):
    mids = [(bid + ask) / 2 for _, _, bid, ask in rows]
    fitted = nonincreasing(mids)
    # A harder strike's bid above an easier strike's ask makes the quote box infeasible.
    cheapest_earlier_ask = 1.0
    box_conflict = 0.0
    for _, _, bid, ask in rows:
        box_conflict = max(box_conflict, bid - cheapest_earlier_ask)
        cheapest_earlier_ask = min(cheapest_earlier_ask, ask)
    return {
        "points": [{"strike": strike, "market_id": market, "bid": bid, "ask": ask,
                    "mid": mid, "fit": projected}
                   for (strike, market, bid, ask), mid, projected in zip(rows, mids, fitted)],
        "inversions": sum(low < high for low, high in zip(mids, mids[1:])),
        "box_conflict": box_conflict,
        "bands": [left - right for left, right in zip([1.0, *fitted], [*fitted, 0.0])],
    }


def replay(db, event="", at=None, ts=None, source=""):
    ladders = groups(db)
    if not event:
        return {"events": [
            {"event": name, "label": SERIES[group[1][0][2]], "close": group[0],
             "strikes": len(group[1])} for name, group in sorted(ladders.items())
        ]}
    if event not in ladders:
        raise ValueError("Threshold event unavailable.")
    group = ladders[event]
    marks = snapshots(db, group)
    history = [{"at": key[0], "ts": key[1], "source": key[2], "count": len(rows)}
               for key, rows in list(marks.items())[:800]]
    if at is None:
        key = next(iter(marks), None)
    else:
        key = (at, ts, source)
        if key not in marks:
            raise ValueError("Threshold snapshot unavailable.")
    return {"history": history, "listed": len(group[1]), "close": group[0],
            "snapshot": ({"at": key[0], "ts": key[1], "source": key[2], **fit(marks[key])}
                         if key is not None else None)}


def score(db):
    """Use one decision per event, 24–48 hours before the recorded close."""
    events = []
    for event, group in sorted(groups(db).items()):
        close, strikes = group
        if strikes[0][2] == "DEMO-THRESHOLDS":
            continue
        eligible = {key: marks for key, marks in snapshots(db, group).items()
                    if close - 2 * DAY <= key[0] <= close - DAY}
        if not eligible:
            events.append({"event": event, "status": "No synchronized quotes in the window"})
            continue
        # Resolve ties by observed market time, then source name, without looking at outcomes.
        key = max(eligible)
        forecast = fit(eligible[key])
        outcomes = []
        for point in forecast["points"]:
            row = db.execute(
                """SELECT payout FROM settlement WHERE venue='kalshi' AND market_id=?
                   AND available_ts > ? ORDER BY observed_ts DESC LIMIT 1""",
                (point["market_id"], key[0]),
            ).fetchone()
            outcomes.append(row["payout"] if row else None)
        result = {"event": event, "at": key[0], "strikes": len(outcomes),
                  "inversions": forecast["inversions"]}
        if any(payout not in (0.0, 1.0) for payout in outcomes):
            result["status"] = "Missing binary settlement"
        elif any(low < high for low, high in zip(outcomes, outcomes[1:])):
            result["status"] = "Settlements contradict threshold ordering"
        else:
            points = forecast["points"]
            result.update(status="Scored", **{
                field: mean((point[field] - outcome) ** 2 for point, outcome in zip(points, outcomes))
                for field in ("mid", "fit")
            })
        events.append(result)
    scored = [row for row in events if row["status"] == "Scored"]
    return {"events": events, "scored": len(scored),
            "mid": mean(row["mid"] for row in scored) if scored else None,
            "fit": mean(row["fit"] for row in scored) if scored else None}
