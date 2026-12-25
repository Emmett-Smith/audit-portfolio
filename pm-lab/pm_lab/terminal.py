"""Bounded live depth capture and fee-aware cross-venue market comparisons."""
from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import time

from . import wallets
from .collect import GAMMA, KALSHI, PublicError, escape, fee_terms, get, kalshi_book, kalshi_market, live_poly_fee, poly_book, poly_market
from .replay import fees, totals, walk
from .store import now, number, pack, unpack

LIVE_LOCK = Path("~/.pm-lab-live.lock").expanduser()
FRESHNESS = 90
MAX_SKEW = 20


MATCHES = """
SELECT c.*,k.title AS kalshi_title,p.title AS poly_title,k.raw AS kalshi_raw,p.raw AS poly_raw,
       k.close_ts AS kalshi_close,p.expected_close_ts AS poly_close,
       k.status AS kalshi_status,p.status AS poly_status
FROM match_candidate c CROSS JOIN market k ON k.venue='kalshi' AND k.market_id=c.kalshi_id
CROSS JOIN market p ON p.venue='polymarket' AND p.market_id=c.poly_id
"""


def import_matches(db, path):
    source = json.loads(path.read_text())
    rows = {}
    stamp = now()
    for pair in source:
        k, p = pair.get("kalshi_id"), str(pair.get("polymarket_id") or "")
        confidence = number(pair.get("confidence_score"))
        if not k or not p.isdecimal() or confidence is None or not 0 <= confidence <= 1:
            continue
        rows[k, p] = (k, p, confidence, stamp)
    with db:
        db.executemany("""
            INSERT INTO match_candidate VALUES (?,?,?,?)
            ON CONFLICT(kalshi_id,poly_id) DO UPDATE SET confidence=excluded.confidence,
                imported_ts=excluded.imported_ts
        """, rows.values())
    available = db.execute("SELECT count(*) FROM (" + MATCHES + ")").fetchone()[0]
    return {"candidate_pairs": len(rows), "with_both_contracts": available}


def watch_market(db, venue, ids):
    with db:
        for key in dict.fromkeys(ids):
            if not db.execute("SELECT 1 FROM market WHERE venue=? AND market_id=?", (venue, key)).fetchone():
                raise ValueError(f"Unknown {venue} contract {key}. Import or collect it first.")
            db.execute("INSERT OR IGNORE INTO watch_market VALUES (?,?,?)", (venue, key, now()))
    return {"venue": venue, "watch_count": db.execute(
        "SELECT count(*) FROM watch_market WHERE venue=?", (venue,)).fetchone()[0]}


def terms_signature(row):
    k, p = unpack(row["kalshi_raw"]), unpack(row["poly_raw"])
    if not k.get("rules_primary") or not p.get("description"):
        return None
    return sha256(pack([
        k.get("title"), k.get("yes_sub_title"), k.get("rules_primary"), k.get("rules_secondary"),
        p.get("question"), p.get("description"), p.get("resolutionSource"), p.get("outcomes"),
        p.get("conditionId"), p.get("clobTokenIds"),
    ]).encode()).hexdigest()


def review_match(db, k, p, status, polarity, reason):
    pair = db.execute(MATCHES + " WHERE c.kalshi_id=? AND c.poly_id=?", (k, p)).fetchone()
    if pair is None:
        raise ValueError("Import both contracts and the candidate pair before review")
    if len(reason.strip()) < 20:
        raise ValueError("Write a specific review of resolution, timing and edge cases")
    signature = terms_signature(pair)
    if status in {"reviewed", "provisional"} and signature is None:
        raise ValueError("Both current rule texts are required for review")
    with db:
        db.execute("INSERT OR REPLACE INTO match_review VALUES (?,?,?,?,?,?,?)",
                   (k, p, now(), status, polarity, reason.strip(), signature))
    return {"kalshi_id": k, "poly_id": p, "status": status, "polarity": polarity}


def pair_review(db, row):
    r = db.execute("""
        SELECT * FROM match_review WHERE kalshi_id=? AND poly_id=? ORDER BY review_ts DESC LIMIT 1
    """, (row["kalshi_id"], row["poly_id"])).fetchone()
    if r is None:
        return "candidate", "same", None
    if r["status"] == "rejected":
        return "rejected", r["polarity"], r["reason"]
    if not r["terms_signature"] or r["terms_signature"] != terms_signature(row):
        return "review stale", r["polarity"], r["reason"]
    return r["status"], r["polarity"], r["reason"]


def active_pairs(db, limit, *, at=None, search=""):
    stamp = now() if at is None else at
    token = "%" + search.strip().replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    return db.execute(MATCHES + """
        WHERE coalesce(k.close_ts,0)>? AND (p.close_ts IS NULL OR p.close_ts>?)
          AND (? OR (k.status='active' AND p.status='open'))
          AND coalesce(json_extract(p.raw,'$._pm_wallet_named'),0)=0
          AND (k.title LIKE ? ESCAPE '!' OR p.title LIKE ? ESCAPE '!' OR
               k.market_id LIKE ? ESCAPE '!' OR p.market_id LIKE ? ESCAPE '!')
        ORDER BY EXISTS(SELECT 1 FROM match_review r WHERE r.kalshi_id=c.kalshi_id AND r.poly_id=c.poly_id
            AND r.status='reviewed') DESC, c.confidence DESC,
            min(coalesce(cast(json_extract(k.raw,'$.volume_24h_fp') as real),0),
                coalesce(cast(json_extract(p.raw,'$.volume24hr') as real),0)) DESC,
            c.kalshi_id,c.poly_id LIMIT ?
    """, (stamp, stamp, at is not None, token, token, token, token, limit)).fetchall()


def latest_books(db, venue, key, asof):
    books = {}
    for side in ("yes", "no"):
        r = db.execute("""
            SELECT * FROM book WHERE venue=? AND market_id=? AND side=? AND ts<=?
            ORDER BY ts DESC LIMIT 1
        """, (venue, key, side, asof)).fetchone()
        if r is not None:
            books[side] = r
    return books


def book_usable(row, stamp, age=FRESHNESS):
    return (0 <= stamp - row["ts"] <= age
            and (row["exchange_ts"] is None or abs(row["ts"] - row["exchange_ts"]) <= age))


def gap_for_sizes(k, p, stamp, size, polarity):
    result = []
    pairs = (("yes", "no"), ("no", "yes")) if polarity == "same" else (("yes", "yes"), ("no", "no"))
    for ks, ps in pairs:
        kb, pb = k.get(ks), p.get(ps)
        scenario = {"kalshi_side": ks, "poly_side": ps, "requested": size}
        if kb is None or pb is None:
            result.append(scenario | {"status": "missing depth"})
            continue
        if not book_usable(kb, stamp) or not book_usable(pb, stamp) or abs(kb["ts"] - pb["ts"]) > MAX_SKEW:
            result.append(scenario | {"status": "stale or unsynchronized"})
            continue
        if not kb["fee_kind"] or not pb["fee_kind"]:
            result.append(scenario | {"status": "missing fee terms"})
            continue
        ka, pa = unpack(kb["asks"]), unpack(pb["asks"])
        maximum = min(size, int(sum(q for _, q in ka)), int(sum(q for _, q in pa)))
        if maximum < max(kb["min_size"] or 1, pb["min_size"] or 1):
            result.append(scenario | {"status": "insufficient size"})
            continue
        # Require same size on both venues. Complete fills can be smaller than the request.
        attempts = [(Decimal(maximum), ka, Decimal("1")), (Decimal(maximum), pa, Decimal(".000001"))]
        fills = [walk(levels, goal, limit=Decimal(1), buy=True, step=unit) for goal, levels, unit in attempts]
        n = min(totals(fill)[0] for fill in fills)
        if n < max(1, kb["min_size"] or 1, pb["min_size"] or 1):
            result.append(scenario | {"status": "insufficient size"})
            continue
        fills = [walk(levels, n, limit=Decimal(1), buy=True, step=unit) for _, levels, unit in attempts]
        sizes = [totals(fill) for fill in fills]
        if any(quantity != n for quantity, _ in sizes):
            result.append(scenario | {"status": "insufficient common size"})
            continue
        principal = sum(dollars for _, dollars in sizes)
        cost_fees = fees(kb, fills[0]) + fees(pb, fills[1])
        cost = principal + cost_fees
        result.append(scenario | {"status": "priced", "size": float(n),
                                  "principal": float(principal), "fees": float(cost_fees),
                                  "net": float(n - cost), "net_per_share": float((n - cost) / n),
                                  "mismatch_floor": -float(cost)})
    return result


def book_view(side_map, stamp):
    return {side: {"ts": r["ts"], "exchange_ts": r["exchange_ts"], "fresh": book_usable(r, stamp),
                   "bids": unpack(r["bids"])[:20], "asks": unpack(r["asks"])[:20],
                   "fee_kind": r["fee_kind"]} for side, r in side_map.items()}


def match_view(db, size, search="", limit=65, *, at=None):
    stamp = now() if at is None else at
    rows = active_pairs(db, 300, at=at, search=search)
    matches = []
    for pair in rows:
        status, polarity, reason = pair_review(db, pair)
        k = latest_books(db, "kalshi", pair["kalshi_id"], stamp)
        p = latest_books(db, "polymarket", pair["poly_id"], stamp)
        legs = gap_for_sizes(k, p, stamp, size, polarity) if status != "rejected" else []
        best = max((leg["net_per_share"] for leg in legs if leg["status"] == "priced"), default=None)
        matches.append({"kalshi_id": pair["kalshi_id"], "poly_id": pair["poly_id"],
                        "kalshi_title": pair["kalshi_title"], "poly_title": pair["poly_title"],
                        "review": status, "reason": reason, "polarity": polarity, "confidence": pair["confidence"],
                        "kalshi_ts": max((r["ts"] for r in k.values()), default=None),
                        "poly_ts": max((r["ts"] for r in p.values()), default=None), "legs": legs, "best": best})
    matches.sort(key=lambda x: (x["review"] == "reviewed", x["best"] is not None,
                                x["best"] or 0, x["confidence"]), reverse=True)
    return matches[:limit]


def match_history(db, kalshi_id, poly_id, size, at=None):
    pair = db.execute(MATCHES + " WHERE c.kalshi_id=? AND c.poly_id=?", (kalshi_id, poly_id)).fetchone()
    if pair is None:
        return None
    status, polarity, _ = pair_review(db, pair)
    if status == "rejected":
        return {"history": [], "status": status}
    if at is None:
        at = db.execute("""
            SELECT max(ts) FROM book WHERE venue='kalshi' AND market_id=?
        """, (kalshi_id,)).fetchone()[0]
    if at is None:
        return {"history": [], "status": status}
    stamps = [r[0] for r in db.execute("""
        SELECT DISTINCT ts FROM book WHERE venue='kalshi' AND market_id=? AND ts BETWEEN ? AND ?
        ORDER BY ts DESC LIMIT 150
    """, (kalshi_id, at - 900, at))]
    points = []
    for stamp in reversed(stamps):
        kal = latest_books(db, "kalshi", kalshi_id, stamp)
        poly = latest_books(db, "polymarket", poly_id, stamp)
        valued = [r for r in gap_for_sizes(kal, poly, stamp, size, polarity) if r["status"] == "priced"]
        if valued:
            points.append(max(valued, key=lambda r: r["net_per_share"]) | {"ts": stamp})
    return {"history": points, "status": status}


def orderbook_view(db, venue, key, at=None):
    stamp = now() if at is None else at
    m = db.execute("SELECT title,status,raw FROM market WHERE venue=? AND market_id=?", (venue, key)).fetchone()
    if m is None:
        return None
    books = latest_books(db, venue, key, stamp)
    history = [dict(r) for r in db.execute("""
        SELECT ts,bid,ask FROM quote WHERE venue=? AND market_id=? AND source='book' AND ts<=?
        ORDER BY ts DESC LIMIT 180
    """, (venue, key, stamp))]
    raw = unpack(m["raw"])
    labels = unpack(raw["outcomes"]) if raw.get("_pm_wallet_named") else ["YES", "NO"]
    return {"venue": venue, "market_id": key, "title": m["title"], "status": m["status"],
            "labels": dict(zip(("yes", "no"), labels)),
            "sides": book_view(books, stamp), "history": list(reversed(history)), "now": stamp}


def capture_windows(db, after=0):
    return [dict(row) for row in db.execute("""
        SELECT id,finished_ts,last_cycle_ts,snapshots FROM depth_capture
        WHERE finished_ts>=? AND last_cycle_ts IS NOT NULL AND snapshots>0 ORDER BY id DESC LIMIT 12
    """, (after,))]


def terminal_view(db, size=25, search="", at=None):
    stamp = now()
    run = db.execute("SELECT * FROM depth_capture ORDER BY id DESC LIMIT 1").fetchone()
    status = dict(run) if run else None
    if status:
        status["running"] = status["finished_ts"] is None and stamp <= status["planned_end_ts"]
    priced_at = stamp if at is None else at
    recent = [dict(r) for r in db.execute("""
        SELECT m.venue,m.market_id,m.title,max(b.ts) AS ts
        FROM book b JOIN market m USING(venue,market_id) WHERE b.ts BETWEEN ? AND ?
        GROUP BY m.venue,m.market_id ORDER BY ts DESC,m.venue LIMIT 35
    """, (priced_at - 86400, priced_at))]
    counts = [dict(r) for r in db.execute("""
        SELECT venue,count(*) AS depth_sides,max(ts) AS ts FROM book GROUP BY venue
    """)]
    return {"now": stamp, "priced_at": priced_at, "capture": status, "counts": counts, "recent": recent,
            "capture_windows": capture_windows(db), "matches": match_view(db, size, search, at=at), "requested": size}


def configured_markets(db, pairs):
    seeds = defaultdict(list)
    for row in db.execute("SELECT venue,market_id FROM watch_market ORDER BY added_ts DESC,market_id LIMIT 20"):
        seeds[row["venue"]].append(row["market_id"])
    paired = [r for r in active_pairs(db, pairs * 3) if pair_review(db, r)[0] != "rejected"]
    for row in paired[:pairs]:
        seeds["kalshi"].append(row["kalshi_id"])
        seeds["polymarket"].append(row["poly_id"])
    return {venue: list(dict.fromkeys(seeds[venue])) for venue in ("kalshi", "polymarket")}


def metadata(db, venue, ids):
    if not ids:
        return {}
    if venue == "kalshi":
        data = get(KALSHI, "/markets", {"tickers": ",".join(ids), "limit": len(ids)})
        terms = {}
        result = {}
        for row in data["markets"]:
            key = row["ticker"]
            if key not in ids:
                continue
            series = key.split("-")[0]
            if series not in terms:
                info = get(KALSHI, f"/series/{escape(series, safe='')}", missing=True)
                terms[series] = (info or {}).get("series", {})
            kalshi_market(db, row, now(), terms[series])
            db.commit()
            if row.get("status") == "active":
                result[key] = (fee_terms("kalshi", terms[series]), ())
        return result
    result = {}
    for closed in ("false", "true"):
        data = get(GAMMA, "/markets/keyset", {"id": ids, "closed": closed, "limit": len(ids)})
        for row in data["markets"]:
            key = str(row["id"])
            if key not in ids:
                continue
            item = poly_market(db, row, now(), allow_named=True)
            if item is not None and not row.get("closed"):
                result[key] = (live_poly_fee(row), tuple(zip(("yes", "no"), item[1:])))
        db.commit()
    return result


def record_depth(db, args):
    with LIVE_LOCK.open("a+") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A manual depth session is already running on this Mac") from None
        return record_loop(db, args)


def record_loop(db, args):
    if args.wallet_cohort is not None and wallets.cohort_row(db, args.wallet_cohort) is None:
        raise ValueError("Wallet cohort does not exist")
    stamp = now()
    end = stamp + args.seconds
    found = configured_markets(db, args.pairs)
    if args.venue != "both":
        found = {args.venue: found[args.venue]}
        if args.wallet_cohort is not None and args.venue != "polymarket":
            raise ValueError("A wallet cohort requires Polymarket depth capture")
    if not any(found.values()) and args.wallet_cohort is None:
        raise ValueError("Add at least one watch contract or import candidate pairs")
    capture = db.execute("""
        INSERT INTO depth_capture(started_ts,planned_end_ts,detail) VALUES (?,?,?)
    """, (stamp, end, f"{args.venue} manual public capture")).lastrowid
    db.commit()
    n, cycles = 0, 0
    unavailable = set()
    heartbeat = []
    collected = {}
    try:
        while now() < end:
            cycle_at = time.monotonic()
            if args.wallet_cohort is not None:
                try:
                    refresh = wallets.refresh(db, args.wallet_cohort, 1, positions=False)
                    heartbeat = [x for x in heartbeat if not x.startswith("wallets:")]
                    ids = refresh["active_markets"][:args.wallet_markets]
                    found["polymarket"] = list(dict.fromkeys(ids + configured_markets(db, args.pairs)["polymarket"]))
                except PublicError as error:
                    heartbeat = ([x for x in heartbeat if not x.startswith("wallets:")] +
                                 [f"wallets: {error}"])[-4:]
            for venue, ids in found.items():
                if not ids or venue in unavailable:
                    continue
                try:
                    if cycles % 4 == 0 or set(ids) != collected.get(venue, (set(), {}))[0]:
                        collected[venue] = (set(ids), metadata(db, venue, ids))
                    for key in ids:
                        if now() >= end:
                            break
                        settings = collected[venue][1].get(key)
                        if not settings:
                            continue
                        fee, tokens = settings
                        if venue == "kalshi":
                            n += kalshi_book(db, key, fee)
                        else:
                            for side, token in tokens:
                                if token:
                                    n += poly_book(db, key, token, side, fee)
                        db.commit()
                    heartbeat = [x for x in heartbeat if not x.startswith(venue + ":")]
                except PublicError as error:
                    heartbeat = ([x for x in heartbeat if not x.startswith(venue + ":")] +
                                 [f"{venue}: {error}"])[-4:]
                    if venue == "kalshi" and "HTTP 429" in str(error):
                        unavailable.add(venue)
            cycles += 1
            db.execute("""
                UPDATE depth_capture SET last_cycle_ts=?,snapshots=?,detail=? WHERE id=?
            """, (now(), n, " | ".join(heartbeat) or "Collecting public depth", capture))
            db.commit()
            remaining = min(end - now(), args.interval - (time.monotonic() - cycle_at))
            if remaining > 0:
                time.sleep(remaining)
    finally:
        db.execute("UPDATE depth_capture SET finished_ts=?,detail=? WHERE id=?",
                   (now(), " | ".join(heartbeat) or "Manual session ended", capture))
        db.commit()
    return {"capture": capture, "depth_sides": n, "cycles": cycles, "messages": heartbeat}
