"""Out-of-sample, independently funded wallet-copy paper accounts."""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, ROUND_FLOOR
import math

from .replay import TICK_SIZE, amount, fees, totals, walk
from .store import now, unpack
from .wallets import cohort_row


def contract_index(db):
    index = {}
    for market in db.execute("""
        SELECT market_id,yes_token,no_token,close_ts FROM market WHERE venue='polymarket'
    """):
        for side in ("yes", "no"):
            token = market[f"{side}_token"]
            if token:
                index[token] = (market["market_id"], side, market["close_ts"])
    return index


def known_settlements(db, end):
    # Keep the available time of the latest contiguous payout run per contract.
    latest = {}
    for row in db.execute("""
        SELECT market_id,payout,available_ts FROM settlement
        WHERE venue='polymarket' AND available_ts<=? ORDER BY market_id,observed_ts
    """, (end,)):
        key, payout, stamp = row["market_id"], row["payout"], row["available_ts"]
        old = latest.get(key)
        latest[key] = (payout, min(stamp, old[1]) if old and old[0] == payout else stamp)
    return latest


def historical_book(db, key, side, before, after, *, newest=False):
    order = "DESC" if newest else "ASC"
    return db.execute(f"""
        SELECT * FROM book WHERE venue='polymarket' AND market_id=? AND side=? AND ts BETWEEN ? AND ?
        AND (exchange_ts IS NULL OR abs(ts-exchange_ts)<=90)
        ORDER BY ts {order} LIMIT 1
    """, (key, side, after, before)).fetchone()


def plan(db, member, cohort, options, index, outcomes, skipped):
    end = options["asof"]
    pending = 0
    events = []
    for t in db.execute("""
        SELECT * FROM wallet_trade WHERE wallet=? AND trade_ts>? AND observed_ts>=?
        AND observed_ts<=? ORDER BY observed_ts,trade_ts,trade_key
    """, (member["wallet"], cohort["frozen_ts"], cohort["frozen_ts"], end)):
        if t["observed_ts"] - t["trade_ts"] > options["signal_age"]:
            skipped["Trade arrived too late"] += 1
            continue
        if t["token"] not in index:
            skipped["Outcome token not verified"] += 1
            continue
        key, side, close = index[t["token"]]
        lo = t["observed_ts"] + options["latency"]
        deadline = lo + options["window"]
        settlement_time = outcomes[key][1] if key in outcomes else None
        terminal_times = [value for value in (close, settlement_time) if value is not None]
        if terminal_times:
            deadline = min(deadline, min(terminal_times) - 1)
        book = historical_book(db, key, side, min(deadline, end), lo)
        if book is None:
            if deadline > end:
                pending += 1
            else:
                skipped["No timely depth snapshot"] += 1
            continue
        if not book["fee_kind"]:
            skipped["Fee schedule unavailable"] += 1
            continue
        events.append((book["ts"], key, side, t, book))
    events.sort(key=lambda item: (item[0], item[3]["observed_ts"], item[3]["trade_ts"], item[3]["trade_key"]))
    return events, pending


def copy_account(db, member, cohort, opts, index, outcomes):
    skipped = Counter()
    events, pending = plan(db, member, cohort, opts, index, outcomes, skipped)
    start = amount(opts["cash"])
    cash = start
    realized = Decimal(0)
    fees_paid = Decimal(0)
    inventory = {}
    remaining_book = {}
    log = []

    def settle(before):
        nonlocal cash, realized
        for position in list(inventory):
            key, side = position
            outcome = outcomes.get(key)
            if outcome is None or outcome[1] >= before:
                continue
            qty, cost, _ = inventory.pop(position)
            rate = amount(outcome[0]) if side == "yes" else 1 - amount(outcome[0])
            received = rate * qty
            cash += received
            realized += received - cost
            log.append({"type": "settlement", "ts": outcome[1], "market": key, "outcome": side,
                        "quantity": float(qty), "proceeds": float(received), "fee": 0.})

    for stamp, key, side, trade, book in events:
        settle(stamp)
        position = key, side
        own, basis, open_stamp = inventory.get(position, (Decimal(0), Decimal(0), stamp))
        buying = trade["side"] == "BUY"
        if not buying and own <= 0:
            skipped["No copied inventory to sell"] += 1
            continue
        limit = amount(trade["price"]) + (amount(opts["drift"]) if buying else -amount(opts["drift"]))
        limit = min(Decimal(1), max(Decimal(0), limit))
        order_size = min(amount(opts["size"]), amount(trade["size"])) if buying else min(own, amount(trade["size"]))
        levels_key = key, side, stamp, buying
        if levels_key not in remaining_book:
            levels = unpack(book["asks"] if buying else book["bids"])
            remaining_book[levels_key] = {amount(p): amount(q) for p, q in levels}
        remaining = remaining_book[levels_key]
        available = list(remaining.items())
        fills = walk(available, order_size, limit=limit, buy=buying, step=TICK_SIZE)
        filled, principal = totals(fills)
        if filled <= 0 or (buying and filled < amount(book["min_size"] or 1)):
            skipped["Insufficient size within price limit"] += 1
            continue
        fee = fees(book, fills, buy=buying)
        if buying and principal + fee > cash:
            # Reduce a partial fill to the available cash, using the first computed cost per share.
            order_size = min(order_size, (cash * filled / (principal + fee)).quantize(TICK_SIZE, rounding=ROUND_FLOOR))
            fills = walk(available, order_size, limit=limit, buy=True, step=TICK_SIZE)
            filled, principal = totals(fills)
            fee = fees(book, fills)
            if filled < amount(book["min_size"] or 1) or principal + fee > cash:
                skipped["Insufficient paper cash"] += 1
                continue
        if not buying and filled < amount(book["min_size"] or 1):
            skipped["Insufficient size within price limit"] += 1
            continue
        for price, qty in fills:
            remaining[price] -= qty
        fees_paid += fee
        if buying:
            cost = principal + fee
            cash -= cost
            inventory[position] = (own + filled, basis + cost, open_stamp)
        else:
            proceeds = principal - fee
            released = basis * filled / own
            cash += proceeds
            realized += proceeds - released
            if own > filled:
                inventory[position] = (own - filled, basis - released, open_stamp)
            else:
                del inventory[position]
        log.append({"type": trade["side"].lower(), "ts": stamp, "trade_ts": trade["trade_ts"],
                    "signal_ts": trade["observed_ts"], "market": key, "title": trade["title"],
                    "outcome": trade["label"] or side, "quantity": float(filled),
                    "wallet_price": trade["price"], "price": float(principal / filled), "fee": float(fee)})

    end = opts["asof"]
    settle(end + 1)
    marks = []
    mark_value = Decimal(0)
    missing_value = 0
    for (key, side), (size, cost, opened) in inventory.items():
        latest = historical_book(db, key, side, end, max(opened, end - opts["mark_age"]), newest=True)
        proceeds, coverage = Decimal(0), Decimal(0)
        if latest is not None and latest["fee_kind"]:
            shown = unpack(latest["bids"])
            if (key, side, latest["ts"], False) in remaining_book:
                shown = remaining_book[key, side, latest["ts"], False].items()
            fills = walk(shown, size, limit=Decimal(0), buy=False, step=TICK_SIZE)
            coverage, gross = totals(fills)
            proceeds = max(Decimal(0), gross - fees(latest, fills, buy=False))
        mark_value += proceeds
        missing_value += coverage < size
        marks.append({"market": key, "side": side, "quantity": float(size), "cost": float(cost),
                      "marked_size": float(coverage), "liquidation": float(proceeds)})
    fills = sum(item["type"] != "settlement" for item in log)
    equity_floor = cash + mark_value
    return {"wallet": member["wallet"], "rank": member["rank"], "name": member["username"],
            "eligible": len(events), "pending": pending, "fills": fills, "fees": float(fees_paid),
            "starting_cash": float(start), "cash": float(cash), "realized_pnl": float(realized),
            "equity_floor": float(equity_floor), "net_pnl": float(equity_floor - start) if fills and not missing_value else None,
            "unmarked_positions": missing_value, "positions": marks, "skip": dict(skipped),
            "ledger": log[-60:]}


def replay_cohort(db, cohort_id=None, *, asof=None, cash=1000, size=25, drift=.03, latency=15, window=75,
                  signal_age=300, mark_age=600):
    cohort = cohort_row(db, cohort_id)
    if cohort is None:
        return {"cohort": None, "accounts": []}
    stamp = now() if asof is None else asof
    if (stamp < cohort["frozen_ts"] or stamp > now() or size < 1 or not math.isfinite(cash) or cash <= 0
            or not 0 <= drift < 1 or latency < 1 or window < 1 or signal_age < 1 or mark_age < 1):
        raise ValueError("Copy replay needs a valid holdout and positive cash, size, and timing settings")
    members = db.execute("SELECT * FROM wallet_member WHERE cohort_id=? ORDER BY rank,wallet",
                         (cohort["id"],)).fetchall()
    options = {"asof": stamp, "cash": cash, "size": size, "drift": drift, "latency": latency,
               "window": window, "signal_age": signal_age, "mark_age": mark_age}
    index, outcomes = contract_index(db), known_settlements(db, stamp)
    return {"cohort": dict(cohort), "parameters": options,
            "accounts": [copy_account(db, member, cohort, options, index, outcomes) for member in members]}
