"""Point-in-time public Polymarket wallet cohorts, holdings, and activity."""
from __future__ import annotations

from hashlib import sha256
import re

from .collect import GAMMA, POLY_DATA, get, poly_market
from .store import ingest, now, number, pack, probability

WALLET = re.compile(r"0x[0-9a-f]{40}")
CONDITION = re.compile(r"0x[0-9a-f]{64}")
TOKEN = re.compile(r"[0-9]{1,78}")


def freeze(db, period, category, n):
    response = get(POLY_DATA, "/v2/leaderboard", {
        "time_period": period, "category": category, "sort_by": "PNL", "limit": n,
    })
    observed = now()
    members = {}
    for row in response["data"]:
        wallet = str(row.get("user_id") or "").lower()
        rank = row.get("rank")
        if WALLET.fullmatch(wallet) and isinstance(rank, int) and rank > 0 and wallet not in members:
            members[wallet] = (rank, str(row.get("user_name") or "")[:120], number(row.get("pnl")),
                               number(row.get("volume")))
    if not members:
        raise ValueError("The public leaderboard returned no ranked wallets")
    with db:
        cohort = db.execute("INSERT INTO wallet_cohort(frozen_ts,board,category) VALUES (?,?,?)",
                            (observed, period, category)).lastrowid
        db.executemany("INSERT INTO wallet_member VALUES (?,?,?,?,?,?)",
                       ((cohort, wallet, *fields) for wallet, fields in members.items()))
    return {"cohort": cohort, "wallets": len(members), "frozen_utc_epoch": observed}


def cohort_row(db, cohort=None):
    if cohort is None:
        return db.execute("SELECT * FROM wallet_cohort ORDER BY id DESC LIMIT 1").fetchone()
    return db.execute("SELECT * FROM wallet_cohort WHERE id=?", (cohort,)).fetchone()


def pages(path, params, limit):
    cursor = None
    for _ in range(limit):
        payload = get(POLY_DATA, path, params | ({"cursor": cursor} if cursor else {}))
        pagination = payload.get("pagination") or {}
        cursor = pagination.get("next_cursor")
        yield payload["data"], bool(pagination.get("has_more") or cursor), now()
        if not cursor:
            return


def scan_positions(db, wallet):
    found = next(pages("/v2/positions", {"user": wallet, "limit": 30, "status": "OPEN",
                                         "sort_by": "CURRENT_VALUE", "sort_direction": "DESC"}, 1))
    rows, has_more, observed = found
    selected = {}
    for row in rows:
        token = str(row.get("token_id") or "")
        if row.get("proxy_wallet", "").lower() != wallet or not TOKEN.fullmatch(token):
            continue
        selected[token] = (wallet, token, observed, row.get("title"), row.get("outcome"),
                           number(row.get("current_size")), number(row.get("avg_price")),
                           probability(row.get("current_price")), number(row.get("current_value")),
                           number(row.get("total_pnl")))
    db.execute("INSERT OR IGNORE INTO wallet_position_scan VALUES (?,?,?,?)",
               (wallet, observed, has_more, len(selected)))
    db.executemany("INSERT OR IGNORE INTO wallet_position VALUES (?,?,?,?,?,?,?,?,?,?)", selected.values())
    return len(selected)


def trade_values(wallet, row, observed):
    token = str(row.get("token_id") or "")
    condition = str(row.get("condition_id") or "").lower()
    side = row.get("side")
    stamp = row.get("timestamp")
    size, price = number(row.get("size")), probability(row.get("price"))
    if (row.get("proxy_wallet", "").lower() != wallet or not TOKEN.fullmatch(token)
            or side not in {"BUY", "SELL"} or not isinstance(stamp, int) or not 0 < stamp <= observed
            or size is None or size <= 0 or price is None or not 0 < price < 1):
        return None
    # Data API can report multiple fills in one transaction. Collapse only indistinguishable fills.
    key = sha256(pack([row.get("transaction_hash"), row.get("trade_id"), stamp, token, side,
                       price, size]).encode()).hexdigest()
    return (wallet, key, stamp, observed, condition if CONDITION.fullmatch(condition) else None,
            token, side, price, size, row.get("title"), row.get("outcome"))


def scan_trades(db, cohort, wallet, max_pages, *, until=None):
    end = until if until is not None else now()
    start = cohort["frozen_ts"] + 1
    previous = db.execute("""
        SELECT max(through_ts) FROM wallet_trade_scan
        WHERE cohort_id=? AND wallet=? AND has_more=0
    """, (cohort["id"], wallet)).fetchone()[0]
    if previous:
        start = max(start, previous - 600)
    if start >= end:
        return {"new": 0, "truncated": False}
    n = 0
    for rows, has_more, observed in pages("/v2/trades", {"user": wallet, "limit": 100, "start": start,
                                                         "end": end, "taker_only": "false"}, max_pages):
        trades = (trade_values(wallet, row, observed) for row in rows)
        result = db.executemany("""
            INSERT OR IGNORE INTO wallet_trade VALUES (?,?,?,?,?,?,?,?,?,?,?)
        """, (trade for trade in trades if trade and start <= trade[2] <= end))
        n += result.rowcount
        db.commit()
    db.execute("INSERT OR REPLACE INTO wallet_trade_scan VALUES (?,?,?,?,?,?)",
               (cohort["id"], wallet, observed, start, end, has_more))
    return {"new": n, "truncated": has_more}


def hydrate_traded_markets(db, cohort, *, recent_seconds=900, limit=20):
    conditions = [r[0] for r in db.execute("""
        SELECT t.condition_id FROM wallet_trade t
        JOIN wallet_member w ON w.wallet=t.wallet AND w.cohort_id=?
        WHERE t.condition_id IS NOT NULL AND t.trade_ts>?
        GROUP BY t.condition_id ORDER BY max(t.observed_ts) DESC,max(t.trade_ts) DESC LIMIT ?
    """, (cohort["id"], max(cohort["frozen_ts"], now() - recent_seconds), limit))]
    if not conditions:
        return []
    markets = []
    for closed in ("false", "true"):
        response = get(GAMMA, "/markets/keyset", {"condition_ids": conditions, "closed": closed,
                                                   "limit": len(conditions)})
        for row in response["markets"]:
            if str(row.get("conditionId") or "").lower() not in conditions:
                continue
            item = poly_market(db, row, now(), allow_named=True)
            if item is not None and not row.get("closed"):
                markets.append(item[0])
    db.commit()
    return list(dict.fromkeys(markets))


def refresh(db, cohort_id, max_pages, *, positions=True):
    cohort = cohort_row(db, cohort_id)
    if cohort is None:
        raise ValueError("Freeze a wallet cohort first")
    members = [r[0] for r in db.execute("SELECT wallet FROM wallet_member WHERE cohort_id=? ORDER BY rank, wallet",
                                       (cohort["id"],))]
    counts = {"cohort": cohort["id"], "wallets": len(members), "positions": 0, "new_trades": 0,
              "truncated_scans": 0, "active_markets": []}
    with ingest(db, "polymarket.wallets", f"Frozen cohort {cohort['id']}") as run:
        for wallet in members:
            trade = scan_trades(db, cohort, wallet, max_pages)
            counts["new_trades"] += trade["new"]
            counts["truncated_scans"] += trade["truncated"]
            if positions:
                counts["positions"] += scan_positions(db, wallet)
            db.commit()
            run["rows"] = counts["positions"] + counts["new_trades"]
        counts["active_markets"] = hydrate_traded_markets(db, cohort)
    return counts


def board_view(db, cohort_id=None, wallet=None, at=None):
    cohorts = [dict(r) for r in db.execute("""
        SELECT c.*,count(m.wallet) AS size FROM wallet_cohort c
        JOIN wallet_member m ON m.cohort_id=c.id GROUP BY c.id ORDER BY c.id DESC LIMIT 30
    """)]
    cohort = cohort_row(db, cohort_id)
    if cohort is None:
        return {"cohorts": cohorts, "cohort": None, "members": []}
    view_at = now() if at is None else at
    members = [dict(r) for r in db.execute("""
        SELECT w.wallet,w.rank,w.username,w.pnl,w.volume,
               (SELECT count(*) FROM wallet_trade t WHERE t.wallet=w.wallet
                AND t.trade_ts>:freeze AND t.observed_ts<=:at) AS later_trades,
               (SELECT max(observed_ts) FROM wallet_position_scan p
                WHERE p.wallet=w.wallet AND p.observed_ts<=:at) AS positions_ts,
               (SELECT max(through_ts) FROM wallet_trade_scan s
                WHERE s.cohort_id=w.cohort_id AND s.wallet=w.wallet AND s.has_more=0
                AND s.observed_ts<=:at) AS complete_through,
               (SELECT has_more FROM wallet_trade_scan s
                WHERE s.cohort_id=w.cohort_id AND s.wallet=w.wallet AND s.observed_ts<=:at
                ORDER BY s.observed_ts DESC LIMIT 1) AS latest_scan_truncated
        FROM wallet_member w WHERE w.cohort_id=:id ORDER BY rank,wallet
    """, {"freeze": cohort["frozen_ts"], "id": cohort["id"], "at": view_at})]
    view = {"cohorts": cohorts, "cohort": dict(cohort), "members": members}
    if wallet is not None and wallet in {m["wallet"] for m in members}:
        scan = db.execute("""
            SELECT * FROM wallet_position_scan WHERE wallet=? AND observed_ts<=? ORDER BY observed_ts DESC LIMIT 1
        """, (wallet, view_at)).fetchone()
        view["wallet"] = wallet
        view["positions_scan"] = dict(scan) if scan else None
        view["positions"] = [dict(r) for r in db.execute("""
            SELECT title,outcome,size,average_price,current_price,current_value,total_pnl
            FROM wallet_position WHERE wallet=? AND observed_ts=? ORDER BY current_value DESC
        """, (wallet, scan["observed_ts"]))] if scan else []
        view["activity"] = [dict(r) for r in db.execute("""
            SELECT title,label,side,trade_ts,observed_ts,price,size FROM wallet_trade
            WHERE wallet=? AND trade_ts>? AND observed_ts<=? ORDER BY trade_ts DESC LIMIT 40
        """, (wallet, cohort["frozen_ts"], view_at))]
    return view
