"""Read existing research artifacts without modifying their repositories."""
from __future__ import annotations

import csv
from datetime import UTC, datetime, timedelta
import gzip
import json

from .collect import GAMMA, get, kalshi_market, poly_ids, poly_market, save_book
from .store import QUOTE_SQL, epoch, ingest, levels, now, number


def import_kpm(db, directory, stride_hours):
    import numpy as np

    names = json.loads((directory / "names.json").read_text())["m"]
    markets_path = directory / "kalshi_markets.json"
    metadata = json.loads(markets_path.read_text())
    series = json.loads((directory / "series.json").read_text())
    observed = min(now(), int(markets_path.stat().st_mtime))
    counts = {"markets": len(names), "quotes": 0, "depth_sides": 0}
    with ingest(db, "kpm-quant", f"{directory} | first quote per UTC {stride_hours}h bucket") as run:
        for key in names:
            market = dict(metadata.get(key) or {}, ticker=key)
            kalshi_market(db, market, observed, series.get(key.split("-")[0]))
        db.commit()
        run["rows"] = len(names)
        with np.load(directory / "panel_kalshi.npz", allow_pickle=False) as archive:
            m, t = archive["m"], archive["t"]
            bid, ask, vol = (archive[col] for col in ("bid", "ask", "vol"))
            bucket = t // (stride_hours * 3600)
            keep = np.flatnonzero(np.r_[True, (m[1:] != m[:-1]) | (bucket[1:] != bucket[:-1])])
            source = f"kpm-snapshot-{stride_hours}h"
            for offset in range(0, len(keep), 20000):
                idx = keep[offset:offset + 20000]
                db.executemany(QUOTE_SQL, (
                    ("kalshi", names[int(m[i])], int(t[i]), source, int(t[i]), round(float(bid[i]), 4),
                     round(float(ask[i]), 4), None, max(0., float(vol[i])), int(t[i]))
                    for i in idx
                ))
                db.commit()
                counts["quotes"] += len(idx)
                run["rows"] += len(idx)
        for path in sorted((directory / "r2").glob("books_*.json.gz")):
            stamp = int(path.name.split("_", 1)[1].split(".")[0])
            with gzip.open(path, "rt") as handle:
                data = json.load(handle)
            for key in set(data).intersection(names):
                book = data[key]
                if len(book) != 2:
                    continue
                yes, no = levels(book[0], reverse=True), levels(book[1], reverse=True)
                for side, bids, opposite in (("yes", yes, no), ("no", no, yes)):
                    asks = [(round(1 - p, 4), q) for p, q in opposite]
                    # The archived snapshot does not include the fee terms in force.
                    save_book(db, "kalshi", key, stamp, side, None, bids, asks, (None,) * 4, 1.)
                    counts["depth_sides"] += 1
            db.commit()
        run["rows"] += counts["depth_sides"]
    return counts


def strategy_cache(db, directory):
    """Treat today's adjusted cache vintage as available only upon import."""
    import pandas as pd

    observed = now()
    count = 0
    with ingest(db, "strategy-lab.yfinance", str(directory)) as run:
        for path in sorted(directory.glob("*.parquet")):
            close = pd.read_parquet(path, columns=["close"])["close"]
            rows = []
            for label, value in close.items():
                # A date label identifies a session. The following midnight UTC is a
                # conservative validity time for both UTC crypto days and US sessions.
                boundary = datetime.combine(label.date() + timedelta(days=1), datetime.min.time(), UTC)
                valid = int(boundary.timestamp())
                val = number(value)
                if val is not None and valid <= observed:
                    rows.append(("strategy-lab.adjusted-close", path.stem, valid, observed,
                                 observed, val, "cache-import"))
            db.executemany("INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?)", rows)
            count += len(rows)
        run["rows"] = count
    return count


def external_csv(db, path):
    """Load archived releases or actual observation timestamps supplied with a dataset."""
    observed = now()
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        required = {"source", "series", "valid_ts", "available_ts", "value"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError("CSV requires source, series, valid_ts, available_ts, value")
        rows = []
        for row in reader:
            valid = epoch(row["valid_ts"])
            available = epoch(row["available_ts"])
            value = number(row["value"])
            source, series = row["source"].strip(), row["series"].strip()
            if not source or not series or value is None or valid is None or available is None:
                raise ValueError(f"Malformed observation on CSV line {reader.line_num}")
            if available > observed:
                raise ValueError(f"Publication is in the future on CSV line {reader.line_num}")
            rows.append((source, series, valid, available, observed, value, "supplied-publication"))
    with ingest(db, "external.csv", str(path)) as run:
        db.executemany("INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?)", rows)
        run["rows"] = len(rows)
    return len(rows)


def bind_series(db, venue, market_id, source, series):
    if not db.execute("SELECT 1 FROM observation WHERE source=? AND series=? LIMIT 1",
                      (source, series)).fetchone():
        raise ValueError(f"No observations for {source}/{series}")
    with db:
        db.execute("INSERT OR IGNORE INTO market_feature VALUES (?,?,?,?,?)",
                   (venue, market_id, source, series, now()))


STRATEGY_CACHE = "strategy-lab.adjusted-close"
KRAKEN = "kraken.hourly-close"
BTC_ROOTS = {"KXBTC", "KXBTCD", "KXBTCMAXY", "KXBTCMINY"}
CACHE_LINKS = dict.fromkeys(BTC_ROOTS, "BTC-USD") | {"KXINX": "SPY", "KXINXU": "SPY",
                                                   "KXNASDAQ100": "QQQ"}


def auto_bind(db, source, links):
    # These links supply market context. A price proxy never determines settlement.
    count = 0
    for root, symbol in sorted(links.items()):
        if not db.execute("SELECT 1 FROM observation WHERE source=? AND series=? LIMIT 1",
                          (source, symbol)).fetchone():
            continue
        count += db.execute("""
            INSERT OR IGNORE INTO market_feature
            SELECT venue,market_id,?,?,?
            FROM market WHERE venue='kalshi' AND series=?
        """, (source, symbol, now(), root)).rowcount
    db.commit()
    return count


def kraken_btc(db, hours):
    payload = get("https://api.kraken.com", "/0/public/OHLC", {"pair": "XBTUSD", "interval": 60})
    if payload["error"]:
        raise ValueError(f"Kraken rejected the public OHLC request: {payload['error']}")
    observed = now()
    time_series = next(rows for key, rows in payload["result"].items() if key != "last")
    # Kraken identifies the final row as the in-progress bar. Its close is unavailable.
    rows = []
    for candle in time_series[:-1][-hours:]:
        valid = int(candle[0]) + 3600
        close = number(candle[4])
        if valid <= observed and close is not None and close > 0:
            latest = db.execute("""
                SELECT value FROM observation WHERE source=? AND series=? AND valid_ts=?
                ORDER BY available_ts DESC LIMIT 1
            """, (KRAKEN, "BTC-USD", valid)).fetchone()
            if latest is None or latest[0] != close:
                rows.append((KRAKEN, "BTC-USD", valid, observed, observed, close, "download-observed"))
    with ingest(db, "kraken.public", f"XBTUSD | {hours} hourly candles at most") as run:
        db.executemany("INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?)", rows)
        run["rows"] = len(rows)
    return {"observations": len(rows), "new_links": auto_bind(db, KRAKEN, dict.fromkeys(BTC_ROOTS, "BTC-USD"))}


def asof(db, source, series, stamp, *, before=None):
    """The latest valid observation already released by the decision clock."""
    return db.execute("""
        SELECT * FROM observation WHERE source=? AND series=? AND available_ts<=? AND valid_ts<=?
        ORDER BY valid_ts DESC, available_ts DESC LIMIT 1
    """, (source, series, stamp, stamp if before is None else min(stamp, before))).fetchone()


def features_asof(db, venue, key, stamp):
    features = {}
    for link in db.execute(
        """SELECT source,series FROM market_feature WHERE venue=? AND market_id=? AND mapped_ts<=?
           ORDER BY source,series""",
        (venue, key, stamp),
    ):
        source, series = link
        current = asof(db, source, series, stamp)
        max_age = 3 * 3600 if source == KRAKEN else 7 * 86400
        if current is None or stamp - current["valid_ts"] > max_age:
            continue
        prior = asof(db, source, series, stamp, before=current["valid_ts"] - 1)
        features[f"{source}/{series}"] = {
            "value": current["value"], "valid_ts": current["valid_ts"],
            "available_ts": current["available_ts"], "clock": current["clock"],
            "change": (current["value"] / prior["value"] - 1) if prior and prior["value"] else None,
        }
    return features


def import_poly_archive(db, directory, stride_hours):
    import numpy as np

    names = json.loads((directory / "names.json").read_text())["p"]
    positions = {key: idx for idx, key in enumerate(names) if key.isdecimal()}
    counts = {"binary_markets": 0, "quotes": 0}
    admitted = np.zeros(len(names), dtype=bool)
    with ingest(db, "kpm-quant.polymarket", f"{directory} | canonical YES-first contracts") as run:
        ids = sorted(positions)
        for start in range(0, len(ids), 75):
            batch = ids[start:start + 75]
            for closed in ("false", "true"):
                params = {"id": batch, "limit": len(batch), "closed": closed}
                payload = get(GAMMA, "/markets/keyset", params)
                for market in payload["markets"]:
                    key = str(market["id"])
                    outcome = poly_ids(market)
                    if key not in batch or outcome is None or outcome[0] != ["yes", "no"]:
                        continue
                    poly_market(db, market, now())
                    admitted[positions[key]] = True
                db.commit()
        counts["binary_markets"] = int(admitted.sum())
        run["rows"] = counts["binary_markets"]
        with np.load(directory / "panel_intl.npz", allow_pickle=False) as archive:
            p, t = archive["p"], archive["t"]
            bid, ask, last, volume = (archive[col] for col in ("pb", "pa", "pl", "pv"))
            # The legacy recorder used the market-level book for literal YES/NO.
            # Exclude noncanonical ordering, missing prices and synthetic one-price spreads.
            idx = np.flatnonzero(admitted[p] & (bid > 0) & (ask < 1) & (ask > bid))
            order = idx[np.lexsort((t[idx], p[idx]))]
            tickers = p[order]
            buckets = t[order] // (stride_hours * 3600)
            keep = order[np.r_[True, (tickers[1:] != tickers[:-1]) | (buckets[1:] != buckets[:-1])]] if len(order) else order
            for lo in range(0, len(keep), 20000):
                idx = keep[lo:lo + 20000]
                db.executemany(QUOTE_SQL, (
                    ("polymarket", names[int(p[i])], int(t[i]), f"kpm-snapshot-{stride_hours}h", int(t[i]),
                     round(float(bid[i]), 4), round(float(ask[i]), 4),
                     round(float(last[i]), 4) if 0 < last[i] < 1 else None,
                     max(0., float(volume[i])), int(t[i]))
                    for i in idx
                ))
                db.commit()
                counts["quotes"] += len(idx)
                run["rows"] += len(idx)
    return counts
