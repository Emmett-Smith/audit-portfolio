"""Conservative marketable-limit replay against observed depth."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_UP
import heapq
import math

from .store import unpack


CENT = Decimal("0.01")
TICK_SIZE = Decimal("0.000001")


def amount(value) -> Decimal:
    return Decimal(str(value))


def fees(book, fills, *, buy=True):
    kind = book["fee_kind"]
    if kind not in {"kalshi-quadratic", "polymarket"}:
        return None
    r, exponent, multiplier = (amount(book[k]) for k in ("fee_rate", "fee_exponent", "fee_multiplier"))
    paid, rounding = Decimal(0), Decimal(0)
    sign = -1 if buy else 1
    for px, qty in fills:
        model_fee = r * multiplier * qty * (px * (1 - px)) ** exponent
        if kind == "polymarket":
            paid += model_fee.quantize(Decimal("0.00001"), rounding=ROUND_HALF_UP)
            continue
        trade_fee = model_fee.quantize(TICK_SIZE, rounding=ROUND_CEILING)
        change = sign * px * qty - trade_fee
        delta = change - change.quantize(CENT, rounding=ROUND_FLOOR)
        rounding += delta
        rebate = min(rounding.quantize(CENT, rounding=ROUND_FLOOR),
                     (trade_fee + delta).quantize(CENT, rounding=ROUND_FLOOR))
        rounding -= rebate
        paid += trade_fee + delta - rebate
    return paid


def walk(levels, goal, *, limit, buy, step):
    taken = []
    remaining = goal
    for raw_px, raw_qty in levels:
        px, qty = amount(raw_px), amount(raw_qty)
        if (buy and px > limit) or (not buy and px < limit):
            break
        qty = min(qty, remaining).quantize(step, rounding=ROUND_FLOOR)
        if qty > 0:
            taken.append((px, qty))
        remaining -= qty
        if remaining <= 0:
            break
    return taken


def totals(fills):
    return (sum((qty for _, qty in fills), Decimal(0)),
            sum((px * qty for px, qty in fills), Decimal(0)))


def usable_book(db, venue, key, side, lo, hi, *, newest=False):
    order = "DESC" if newest else "ASC"
    return db.execute(f"""
        SELECT * FROM book WHERE venue=? AND market_id=? AND side=? AND ts BETWEEN ? AND ?
        AND (exchange_ts IS NULL OR abs(ts-exchange_ts)<=120)
        ORDER BY ts {order} LIMIT 1
    """, (venue, key, side, lo, hi)).fetchone()


def replay(db, predictions, outcomes, *, end, cash, size, edge, latency, window):
    if not math.isfinite(cash) or cash <= 0 or size <= 0 or not 0 <= edge < 1 or latency < 1 or window < 1:
        raise ValueError("Replay requires positive cash, size, latency and window, with edge in [0, 1)")
    skip = Counter()
    book_orders = []
    for sample, p in predictions:
        yes_edge, no_edge = p - sample.ask, sample.bid - p
        if max(yes_edge, no_edge) < edge:
            skip["Below signal threshold"] += 1
            continue
        side = "yes" if yes_edge >= no_edge else "no"
        lo = sample.ts + latency
        hi = min(end, lo + window)
        outcome = outcomes.get((sample.venue, sample.key))
        if outcome is not None:
            hi = min(hi, outcome[1] - 1)
        book = usable_book(db, sample.venue, sample.key, side, lo, hi)
        if book is None:
            skip["No next depth snapshot"] += 1
            continue
        if book["fee_kind"] is None:
            skip["Missing historical fee terms"] += 1
            continue
        if sample.close_ts is not None and book["ts"] >= sample.close_ts:
            skip["Market already closed"] += 1
            continue
        book_orders.append((book["ts"], sample.venue, sample.key, side, p, book, sample.ts))

    start_cash = amount(cash)
    balance = start_cash
    pending, trades = [], []
    committed = Decimal(0)

    def release(stamp):
        nonlocal balance
        while pending and pending[0][0] < stamp:
            _, idx, payout = heapq.heappop(pending)
            balance += payout
            trade = trades[idx]
            trade["status"] = "settled"
            trade["proceeds"] = float(payout)
            trade["pnl"] = float(payout - amount(trade["cost"]))

    for stamp, venue, key, side, p, book, signal_ts in sorted(book_orders, key=lambda x: x[:4]):
        release(stamp)
        conservative_price = amount(p if side == "yes" else 1 - p) - amount(edge)
        step = Decimal(1) if venue == "kalshi" else TICK_SIZE
        minimum = amount(max(book["min_size"] or 1, step))
        if conservative_price <= 0 or balance <= 0:
            skip["No cash or qualifying price"] += 1
            continue
        # Keep reserve for fees and only size from observed cash and marketable depth.
        ceiling = min(amount(size), max(Decimal(0), balance - CENT) / (conservative_price + amount("0.07")))
        fills = walk(unpack(book["asks"]), ceiling, limit=conservative_price, buy=True, step=step)
        quantity, principal = totals(fills)
        fee = fees(book, fills)
        if quantity < minimum:
            skip["Insufficient marketable size"] += 1
            continue
        cost = principal + fee
        if cost > balance or conservative_price * quantity < cost:
            skip["All-in price exceeds signal limit"] += 1
            continue
        balance -= cost
        committed += cost
        trade = {"venue": venue, "market": key, "side": side, "signal_ts": signal_ts, "fill_ts": stamp,
                 "quantity": float(quantity), "price": float(principal / quantity), "fee": float(fee),
                 "cost": float(cost), "status": "open", "proceeds": 0., "pnl": None}
        idx = len(trades)
        trades.append(trade)
        outcome = outcomes.get((venue, key))
        if outcome:
            payout, available = outcome
            proceeds = quantity * amount(payout if side == "yes" else 1 - payout)
            heapq.heappush(pending, (available, idx, proceeds))

    release(end + 1)
    open_value = Decimal(0)
    unmarked = 0
    for trade in trades:
        if trade["status"] != "open":
            continue
        mark = usable_book(db, trade["venue"], trade["market"], trade["side"],
                           max(trade["fill_ts"], end - 86400), end, newest=True)
        quantity = amount(trade["quantity"])
        proceeds = Decimal(0)
        if mark is not None and mark["fee_kind"] is not None:
            step = Decimal(1) if trade["venue"] == "kalshi" else TICK_SIZE
            fills = walk(unpack(mark["bids"]), quantity, limit=Decimal(0), buy=False, step=step)
            marked, gross = totals(fills)
            proceeds = max(Decimal(0), gross - fees(mark, fills, buy=False))
            unmarked += marked < quantity
        else:
            unmarked += 1
        open_value += proceeds
        trade["proceeds"] = float(proceeds)
        trade["pnl"] = float(proceeds - amount(trade["cost"]))

    equity = balance + open_value
    return {
        "signals": len(predictions), "fills": len(trades), "settled": sum(t["status"] == "settled" for t in trades),
        "partially_unmarked": unmarked, "start_cash": cash, "cash": float(balance), "equity": float(equity),
        "deployed": float(committed), "net_pnl": float(equity - start_cash),
        "return_on_deployed": float((equity - start_cash) / committed) if committed else None,
        "skipped": dict(skip), "recent_trades": trades[-100:],
        "parameters": {"size": size, "edge": edge, "latency_seconds": latency, "window_seconds": window},
    }
