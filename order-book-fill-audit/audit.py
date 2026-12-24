"""Replay independent passive orders on paired LOBSTER level-one files."""
import argparse
import csv
import json
from collections import Counter
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path

SECOND = 1_000_000_000
OPEN = (9 * 3600 + 30 * 60) * SECOND
CLOSE = 16 * 3600 * SECOND
SIDES = {"bid": 1, "ask": -1}
HORIZONS = (1, 5, 30)
SIZES = (10, 50, 100)
MODELS = ("touch", "trade", "fifo")
REMOVALS = (2, 3, 4)


@dataclass(frozen=True)
class Row:
    time: int
    kind: int
    order: int
    size: int
    price: int
    side: int
    ask: int
    ask_size: int
    bid: int
    bid_size: int

    @property
    def valid(self):
        return 0 < self.bid < self.ask and self.bid_size > 0 and self.ask_size > 0

    def quote(self, side):
        return (self.bid, self.bid_size) if side == 1 else (self.ask, self.ask_size)


def parse_time(value):
    seconds, _, fractional = value.partition(".")
    if len(fractional) > 9 or (fractional and not fractional.isdecimal()):
        raise ValueError(f"Unsupported timestamp {value!r}")
    return int(seconds) * SECOND + int(fractional.ljust(9, "0"))


def read_rows(messages, book):
    with open(messages, newline="") as message_file, open(book, newline="") as book_file:
        previous = -1
        for line, (message, quote) in enumerate(
            zip_longest(csv.reader(message_file), csv.reader(book_file)), 1
        ):
            if message is None or quote is None or len(message) != 6 or len(quote) != 4:
                raise ValueError(f"Expected aligned six- and four-column rows at line {line}")
            row = Row(parse_time(message[0]), *map(int, message[1:]), *map(int, quote))
            if row.time < previous:
                raise ValueError(f"Message times go backward at line {line}")
            previous = row.time
            yield row


def replay(rows, index, entry, side, size, horizon, *, trace=False):
    """Start after index, which is the last row known at the entry timestamp."""
    first = rows[index]
    price, displayed = first.quote(side)
    trade_ahead = fifo_ahead = displayed
    fills = dict.fromkeys(MODELS, 0)
    behind = set()
    steps = []
    stop = "Timed out"
    previous_depth = displayed
    for next_index in range(index + 1, len(rows)):
        row = rows[next_index]
        if row.time >= entry + horizon * SECOND:
            break
        if row.kind == 7:
            stop = "Trading status changed"
            break
        next_price, next_depth = row.quote(side)
        if not row.valid:
            stop = "Quote unavailable"
            break
        same_level = row.price == price and row.side == side
        delta = row.size if row.kind == 1 else -row.size if row.kind in REMOVALS else 0
        if next_price == price and next_depth != previous_depth + (delta if same_level else 0):
            stop = "Depth mismatch"
            break
        if same_level and row.kind in REMOVALS and row.size > previous_depth:
            stop = "Depth mismatch"
            break
        if same_level and (row.kind == 4 or row.kind in (2, 3)):
            is_behind = row.order in behind
            executes_behind_ahead_volume = is_behind and row.kind == 4 and fifo_ahead > 0
            overdraws_ahead_volume = not is_behind and row.size > fifo_ahead
            if executes_behind_ahead_volume or overdraws_ahead_volume:
                stop = "Priority conflict"
                break
        action = ""
        if same_level and row.kind == 1:
            behind.add(row.order)
            action = "Order joins behind"
        elif same_level and row.kind in (2, 3):
            if row.order in behind:
                action = "Order cancels behind"
            else:
                fifo_ahead -= row.size
                action = "Order cancels ahead"
        elif same_level and row.kind == 4:
            fills["touch"] = size
            fills["trade"] = min(size, fills["trade"] + max(0, row.size - trade_ahead))
            trade_ahead = max(0, trade_ahead - row.size)
            if row.order in behind:
                fills["fifo"] = min(size, fills["fifo"] + row.size)
            else:
                fifo_ahead -= row.size
            action = "Displayed execution"
        if trace and action:
            steps.append([round((row.time - entry) / 1_000_000, 2), action, row.size,
                          trade_ahead, fifo_ahead, *[fills[name] for name in MODELS]])
        if next_price != price:
            stop = "Best quote moved"
            break
        previous_depth = next_depth
    return fills, stop, steps


def study(rows, grid_seconds=10):
    if len(rows) < 2:
        raise ValueError("Need at least two aligned rows")
    results = []
    for name, side in SIDES.items():
        stats = {(h, s): {
            "entered": 0, "eligible": 0, "stops": Counter(),
            "policies": {model: Counter(full=0, any=0, shares=0) for model in MODELS},
        } for h in HORIZONS for s in SIZES}
        index = -1
        trading = True
        stride = grid_seconds * SECOND
        for entry in range(OPEN, CLOSE, stride):
            while index + 1 < len(rows) and rows[index + 1].time <= entry:
                index += 1
                if rows[index].kind == 7:
                    trading = rows[index].price == 1
            if index < 0 or not trading or not rows[index].valid:
                continue
            for horizon in HORIZONS:
                if entry + horizon * SECOND > min(rows[-1].time, CLOSE):
                    continue
                # The path, queue quantities and stopping rule do not depend on size.
                fills, stop, _ = replay(rows, index, entry, side, max(SIZES), horizon)
                for size in SIZES:
                    group = stats[horizon, size]
                    group["entered"] += 1
                    group["stops"][stop] += 1
                    if stop in ("Depth mismatch", "Priority conflict"):
                        continue
                    group["eligible"] += 1
                    for model, shares in fills.items():
                        outcome = group["policies"][model]
                        outcome["full"] += shares >= size
                        outcome["any"] += shares > 0
                        outcome["shares"] += min(shares, size)
        for (horizon, size), data in stats.items():
            results.append(dict(side=name, seconds=horizon, size=size, **data))
    return results


def synthetic():
    t = OPEN
    rows = [
        Row(t, 1, 11, 120, 10000, 1, 10100, 100, 10000, 120),
        Row(t + 200_000_000, 1, 22, 100, 10000, 1, 10100, 100, 10000, 220),
        Row(t + 700_000_000, 2, 22, 25, 10000, 1, 10100, 100, 10000, 195),
        Row(t + 1_300_000_000, 3, 11, 120, 10000, 1, 10100, 100, 10000, 75),
        Row(t + 2_500_000_000, 4, 22, 25, 10000, 1, 10100, 100, 10000, 50),
        Row(t + 3_200_000_000, 4, 22, 25, 10000, 1, 10100, 100, 10000, 25),
        Row(t + 5 * SECOND, 5, 0, 1, 10000, 1, 10100, 100, 10000, 25),
    ]
    fills, stop, steps = replay(rows, 0, t, 1, 50, 5, trace=True)
    return {"depth": 120, "size": 50, "steps": steps, "fills": fills, "stop": stop}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("messages", type=Path)
    parser.add_argument("book", type=Path)
    parser.add_argument("--output", type=Path, default=Path("web/results.js"))
    args = parser.parse_args()
    rows = list(read_rows(args.messages, args.book))
    payload = {"source": args.messages.name, "rows": len(rows), "gridSeconds": 10,
               "results": study(rows), "example": synthetic()}
    args.output.write_text("window.AUDIT = " + json.dumps(payload, separators=(",", ":")) + ";\n",
                           encoding="utf-8")
    for group in payload["results"]:
        if group["seconds"] == 5 and group["size"] == 50:
            print(group)


if __name__ == "__main__":
    main()
