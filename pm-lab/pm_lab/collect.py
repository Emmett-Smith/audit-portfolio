"""Manual, bounded collectors for public GET APIs."""
from __future__ import annotations

from contextlib import contextmanager
from decimal import Decimal
import fcntl
import json
import os
from pathlib import Path
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote as escape, urlencode
from urllib.request import Request, urlopen

from .store import MARKET_SQL, QUOTE_SQL, epoch, ingest, levels, now, number, pack, probability, settlement, unpack


KALSHI = "https://api.elections.kalshi.com/trade-api/v2"
GAMMA = "https://gamma-api.polymarket.com"
CLOB = "https://clob.polymarket.com"
POLY_DATA = "https://data-api.polymarket.com"
USER_AGENT = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36")
LOCK = Path("~/.pm-lab-kalshi.lock").expanduser()
POLY_FEE_CATEGORIES = {"politics_fees": "Politics", "politics_elections_fees": "Elections",
                       "culture_fees": "Culture", "sports_fees_v2": "Sports", "crypto_fees_v2": "Crypto",
                       "tech_fees": "Technology", "mentions_fees": "Mentions",
                       "economics_fees": "Economics", "general_fees": "General"}


class PublicError(RuntimeError):
    pass


@contextmanager
def kalshi_slot():
    # Coordinate every pm-lab process on this Mac and leave room for other projects.
    with LOCK.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        previous = float(handle.read() or "0")
        current = time.monotonic()
        if current >= previous:
            time.sleep(max(0, 1.05 - (current - previous)))
        handle.seek(0)
        handle.truncate()
        handle.write(str(time.monotonic()))
        handle.flush()
        yield


def get(host, path, params=None, *, missing=False):
    url = host + path + ("?" + urlencode(params, doseq=True) if params else "")
    last_error = None
    for attempt in range(3):
        delay = 1 + attempt
        try:
            if host == KALSHI:
                with kalshi_slot():
                    return request(url)
            return request(url)
        except HTTPError as error:
            if missing and error.code == 404:
                return None
            body = error.read(320).decode("utf-8", "replace")
            last_error = f"HTTP {error.code} {body.strip()}"
            if error.code not in (429, 500, 502, 503, 504):
                break
            if error.code == 429 and host == KALSHI:
                # Another job may already be consuming the shared allowance. Stop this manual run.
                last_error += " | shared Kalshi rate limit, collection paused"
                break
            hint = number(error.headers.get("Retry-After"))
            if hint and hint > 30:
                break
            delay = max(delay, hint or 0)
        except (URLError, TimeoutError) as error:
            last_error = str(error)
        if attempt < 2:
            time.sleep(delay)
    raise PublicError(f"{host}{path}: {last_error}")


def request(url):
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"}),
                 timeout=12) as response:
        return json.load(response)


def kalshi_market(db, m, observed, info=None):
    key = m["ticker"]
    info = info or {}
    category, series = info.get("category"), info.get("ticker") or key.split("-")[0]
    db.execute(MARKET_SQL, (
        "kalshi", key, m.get("event_ticker") or key, series, m.get("title") or key, category,
        m.get("status"), epoch(m.get("close_time")), epoch(m.get("expected_expiration_time")),
        None, None, observed, pack(m),
    ))
    result = m.get("result")
    payout = {"yes": 1., "no": 0.}.get(result)
    if result == "scalar":
        payout = probability(m.get("settlement_value_dollars"))
    if m.get("status") in {"finalized", "settled"}:
        settlement(db, "kalshi", key, payout, observed, epoch(m.get("settlement_ts")))


def kalshi_metadata(db, ids):
    count = 0
    with ingest(db, "kalshi.market-ids", f"{len(ids)} requested IDs · current and archive") as run:
        for start in range(0, len(ids), 100):
            params = {"tickers": ",".join(ids[start:start + 100]), "limit": 100}
            found = set()
            for path in ("/historical/markets", "/markets"):
                for market in get(KALSHI, path, params)["markets"]:
                    if market["ticker"] in ids[start:start + 100]:
                        kalshi_market(db, market, now())
                        found.add(market["ticker"])
                db.commit()
            count += len(found)
            run["rows"] = count
    return count


def kalshi_levels(m, side):
    modern = m.get("orderbook_fp")
    if modern is not None:
        return levels(modern.get(f"{side}_dollars") or [], reverse=True)
    return levels(((p / 100, q) for p, q in (m.get("orderbook", {}).get(side) or [])), reverse=True)


def save_book(db, venue, key, stamp, side, exchange_ts, bids, asks, fee, min_size):
    db.execute("INSERT OR REPLACE INTO book VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
               (venue, key, stamp, side, exchange_ts, pack(bids), pack(asks), *fee, min_size))
    if side == "yes":
        bid, ask = (bids[0][0] if bids else None), (asks[0][0] if asks else None)
        db.execute(QUOTE_SQL, (venue, key, stamp, "book", stamp, bid, ask, None, None, stamp))


def kalshi_book(db, key, fee):
    data = get(KALSHI, f"/markets/{escape(key, safe='')}/orderbook", {"depth": 20}, missing=True)
    if data is None:
        return 0
    stamp = now()
    yes, no = kalshi_levels(data, "yes"), kalshi_levels(data, "no")
    for side, bid, opposite in (("yes", yes, no), ("no", no, yes)):
        asks = [(float(1 - Decimal(str(p))), q) for p, q in opposite]
        save_book(db, "kalshi", key, stamp, side, None, bid, asks, fee, 1.)
    return 2


def kalshi_history(db, key, series, start, end, minutes):
    live = f"/series/{escape(series, safe='')}/markets/{escape(key, safe='')}/candlesticks"
    archive = f"/historical/markets/{escape(key, safe='')}/candlesticks"
    count = 0
    # The documented per-response cap is 5,000 candles.
    chunk = 4900 * minutes * 60
    for lo in range(start, end, chunk):
        hi = min(end, lo + chunk)
        params = {"start_ts": lo, "end_ts": hi, "period_interval": minutes}
        for path in (archive, live):
            payload = get(KALSHI, path, params, missing=True)
            if payload is None:
                continue
            rows = []
            observed = now()
            for c in payload["candlesticks"]:
                stamp = int(c["end_period_ts"])
                if not lo < stamp <= hi or stamp > observed:
                    continue
                bid = candle_price(c, "yes_bid")
                ask = candle_price(c, "yes_ask")
                last = candle_price(c, "price")
                rows.append(("kalshi", key, stamp, f"candle-{minutes}m", stamp, bid, ask,
                             last, number(c.get("volume_fp", c.get("volume"))), observed))
            db.executemany(QUOTE_SQL, rows)
            count += len(rows)
    return count


def candle_price(candle, field):
    fields = candle.get(field) or {}
    if fields.get("close_dollars") is not None:
        return probability(fields["close_dollars"])
    raw = fields.get("close")
    # Older candle responses use integer cents. The fixed-point endpoint uses strings.
    return probability(raw / 100 if type(raw) is int else raw)


def poly_ids(m):
    labels = [str(x).strip().lower() for x in unpack(m.get("outcomes") or [])]
    tokens = unpack(m.get("clobTokenIds") or [])
    if len(labels) != 2 or set(labels) != {"yes", "no"}:
        return None
    return labels, tokens if len(tokens) == 2 else (None, None)


def poly_market(db, m, observed, *, allow_named=False):
    mapped = poly_ids(m)
    side_index = 0
    if mapped is None:
        if not allow_named:
            return None
        labels = [str(x).strip() for x in unpack(m.get("outcomes") or [])]
        tokens = unpack(m.get("clobTokenIds") or [])
        if (len(labels) != 2 or len(tokens) != 2 or len(set(labels)) != 2
                or len(set(tokens)) != 2 or not all(labels + tokens)):
            return None
        m = m | {"_pm_wallet_named": True}
    else:
        labels, tokens = mapped
        side_index = labels.index("yes")
    key = str(m["id"])
    event = next(iter(m.get("events") or []), {})
    yes, no = tokens[side_index], tokens[1 - side_index]
    category = m.get("category") or event.get("category") or POLY_FEE_CATEGORIES.get(m.get("feeType"))
    db.execute(MARKET_SQL, (
        "polymarket", key, str(event.get("id") or m.get("conditionId") or key), event.get("seriesSlug"),
        m.get("question") or key, category,
        "closed" if m.get("closed") else "open", epoch(m.get("closedTime")), epoch(m.get("endDate")),
        yes, no, observed, pack(m),
    ))
    prices = [probability(p) for p in unpack(m.get("outcomePrices") or [])]
    resolve_status = {str(m.get(k, "")).lower() for k in ("resolutionStatus", "umaResolutionStatus")}
    resolve_status.update(str(v).lower() for v in unpack(m.get("umaResolutionStatuses") or []))
    # Resolution must be explicit; terminal quotes alone could precede an oracle result.
    # Gamma's closedTime is trading closure, so availability uses the first observed result.
    if (m.get("closed") is True and "resolved" in resolve_status and len(prices) == 2
            and (set(prices) == {0., 1.} or prices == [.5, .5])):
        settlement(db, "polymarket", key, prices[side_index], observed)
    return key, yes, no


def poly_book(db, key, token, side, fee):
    data = get(CLOB, "/book", {"token_id": token}, missing=True)
    if data is None:
        return 0
    if str(data.get("asset_id")) != str(token):
        raise PublicError("Polymarket book returned a different outcome token")
    stamp = now()
    exchange_ts = int(data["timestamp"]) // 1000 if data.get("timestamp") else None
    bids = levels(((r["price"], r["size"]) for r in data["bids"]), reverse=True)
    asks = levels((r["price"], r["size"]) for r in data["asks"])
    save_book(db, "polymarket", key, stamp, side, exchange_ts, bids, asks, fee,
              number(data.get("min_order_size")))
    return 1


def poly_history(db, key, yes, start, end, minutes, pages):
    n = 0
    window = 14 * 86400
    for lo in range(start, end, window):
        params = {"token_id": yes, "start": lo, "end": min(end, lo + window),
                  "bucket_seconds": minutes * 60, "limit": 500}
        for _ in range(pages):
            data = get(POLY_DATA, "/v2/prices-history", params, missing=True)
            if data is None:
                break
            observed = now()
            rows = []
            for point in data["data"]:
                stamp = int(point["timestamp"])
                # One full bucket is reserved for publication where the feed only supplies a bucket stamp.
                available = stamp + max(int(point.get("resolution_seconds") or 0), minutes * 60)
                p = probability(point["price"])
                if p is not None and lo <= stamp < params["end"] and available <= observed:
                    rows.append(("polymarket", key, stamp, f"history-{minutes}m", available,
                                 None, None, p, None, observed))
            db.executemany(QUOTE_SQL, rows)
            n += len(rows)
            cursor = data.get("pagination", {}).get("next_cursor")
            if not cursor or cursor == params.get("cursor"):
                break
            params["cursor"] = cursor
    return n


def fee_terms(venue, metadata):
    if venue == "kalshi":
        multiplier = number(metadata.get("fee_multiplier"))
        if multiplier is not None and multiplier >= 0 and metadata.get("fee_type") in {
            "quadratic", "quadratic_with_maker_fees"
        }:
            return ("0.07", "1", str(multiplier), "kalshi-quadratic")
    elif metadata.get("feesEnabled") is False:
        return ("0", "1", "1", "polymarket")
    elif metadata.get("feesEnabled") is True:
        schedule = metadata.get("feeSchedule") or {}
        rate, exponent = number(schedule.get("rate")), number(schedule.get("exponent"))
        if rate is not None and rate >= 0 and exponent is not None and exponent >= 0:
            return (str(rate), str(exponent), "1", "polymarket")
    return (None, None, None, None)


def live_poly_fee(m):
    known = fee_terms("polymarket", m)
    if known[3] or not m.get("conditionId"):
        return known
    info = get(CLOB, f"/clob-markets/{escape(m['conditionId'], safe='')}", missing=True)
    if info is None or info.get("c") != m["conditionId"]:
        return known
    terms = info.get("fd")
    if terms:
        return fee_terms("polymarket", {"feesEnabled": True,
                                      "feeSchedule": {"rate": terms.get("r"), "exponent": terms.get("e")}})
    if info.get("tbf") == 0 and "t" in info:
        return fee_terms("polymarket", {"feesEnabled": False})
    return known


def listings(venue, status, pages, limit, series):
    params = {"limit": limit}
    if venue == "kalshi":
        params["status"] = "settled" if status == "closed" else "open"
        path = "/historical/markets" if status == "archive" else "/markets"
        if status == "archive":
            params.pop("status")
        if series:
            params["series_ticker"] = series
        host, cursor_key, query_key = KALSHI, "cursor", "cursor"
    else:
        if status == "archive" or series:
            raise ValueError("Archive and series filters are Kalshi options")
        params.update(closed=str(status == "closed").lower(), order="id", ascending="false")
        if status == "open":
            params["active"] = "true"
        path, host, cursor_key, query_key = "/markets/keyset", GAMMA, "next_cursor", "after_cursor"
    for _ in range(pages):
        data = get(host, path, params)
        yield from data["markets"]
        cursor = data.get(cursor_key)
        if not cursor or cursor == params.get(query_key):
            break
        params[query_key] = cursor


def collect(db, venue, args):
    counts = dict(markets=0, history=0, books=0)
    series_info = {}
    start = args.start if args.start is not None else now() - args.days * 86400
    end = args.end if args.end is not None else now()
    if start >= end or end > now() or end - start > 366 * 86400:
        raise ValueError("History must be a past window of at most 366 days")
    with ingest(db, venue + ".public", f"{args.status} markets | at most {args.pages} pages") as run:
        for m in listings(venue, args.status, args.pages, args.limit, args.series):
            observed = now()
            fetch_book = args.status == "open" and counts["markets"] < args.books
            fetch_history = counts["markets"] < args.history
            if venue == "kalshi":
                if m.get("market_type") == "scalar" or m.get("mve_collection_ticker"):
                    continue
                key = m["ticker"]
                series = args.series or key.split("-")[0]
                if series not in series_info:
                    info = get(KALSHI, f"/series/{escape(series, safe='')}", missing=True)
                    series_info[series] = (info or {}).get("series") or {}
                info = series_info[series]
                kalshi_market(db, m, observed, info)
                if fetch_book:
                    counts["books"] += kalshi_book(db, key, fee_terms(venue, info))
                if fetch_history:
                    counts["history"] += kalshi_history(db, key, series, start, end, args.minutes)
            else:
                mapped = poly_market(db, m, observed)
                if mapped is None:
                    continue
                key, yes, no = mapped
                if yes and no and fetch_book:
                    terms = live_poly_fee(m)
                    for side, token in (("yes", yes), ("no", no)):
                        counts["books"] += poly_book(db, key, token, side, terms)
                if yes and fetch_history:
                    counts["history"] += poly_history(db, key, yes, start, end, args.minutes, args.history_pages)
            counts["markets"] += 1
            db.commit()
            run["rows"] = sum(counts.values())
    return counts


def history_for_market(db, venue, key, args):
    start = args.start if args.start is not None else now() - args.days * 86400
    end = args.end if args.end is not None else now()
    if not start < end <= now() or end - start > 366 * 86400:
        raise ValueError("History must be a past window of at most 366 days")
    if venue == "kalshi":
        m = db.execute("SELECT series FROM market WHERE venue='kalshi' AND market_id=?", (key,)).fetchone()
        if m is None and kalshi_metadata(db, [key]):
            m = db.execute("SELECT series FROM market WHERE venue='kalshi' AND market_id=?", (key,)).fetchone()
        if m is None:
            raise ValueError(f"No Kalshi market {key}")
        fetch = lambda: kalshi_history(db, key, m["series"], start, end, args.minutes)
    else:
        m = db.execute("SELECT yes_token FROM market WHERE venue='polymarket' AND market_id=?",
                       (key,)).fetchone()
        token = m["yes_token"] if m is not None else None
        if m is None:
            data = get(GAMMA, f"/markets/{escape(key, safe='')}", missing=True)
            if data:
                item = poly_market(db, data, now())
                token = item[1] if item else None
        if not token:
            raise ValueError(f"No Polymarket YES token for market {key}")
        fetch = lambda: poly_history(db, key, token, start, end, args.minutes, args.history_pages)
    with ingest(db, venue + ".history", f"{key} | UTC {start}–{end} | {args.minutes} min") as run:
        run["rows"] = fetch()
    return {"market": key, "history": run["rows"]}


def capture_books(db, venue, ids):
    count = 0
    info_by_series = {}
    with ingest(db, venue + ".books", f"{len(ids)} explicit markets") as run:
        for key in ids:
            if venue == "kalshi":
                row = get(KALSHI, f"/markets/{escape(key, safe='')}", missing=True)
                if row is None:
                    continue
                m = row["market"]
                if m.get("status") != "active":
                    kalshi_market(db, m, now())
                    db.commit()
                    continue
                series = key.split("-")[0]
                if series not in info_by_series:
                    payload = get(KALSHI, f"/series/{escape(series, safe='')}", missing=True)
                    info_by_series[series] = (payload or {}).get("series") or {}
                info = info_by_series[series]
                kalshi_market(db, m, now(), info)
                count += kalshi_book(db, key, fee_terms(venue, info))
            else:
                m = get(GAMMA, f"/markets/{escape(key, safe='')}", missing=True)
                if m is None:
                    continue
                entry = poly_market(db, m, now())
                if entry is not None and not m.get("closed"):
                    _, yes, no = entry
                    fee = live_poly_fee(m)
                    for side, token in (("yes", yes), ("no", no)):
                        if token:
                            count += poly_book(db, key, token, side, fee)
            db.commit()
            run["rows"] = count
    return {"requested": len(ids), "depth_sides": count}
