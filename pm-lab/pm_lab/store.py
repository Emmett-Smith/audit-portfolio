"""SQLite storage and UTC timestamp conventions."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
import json
import math
import sqlite3
import time


SCHEMA = """
CREATE TABLE IF NOT EXISTS market (
    venue TEXT, market_id TEXT, event_id TEXT NOT NULL, series TEXT, title TEXT NOT NULL,
    category TEXT, status TEXT, close_ts INTEGER, expected_close_ts INTEGER,
    yes_token TEXT, no_token TEXT, observed_ts INTEGER NOT NULL, raw TEXT NOT NULL,
    PRIMARY KEY (venue, market_id)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS market_event ON market(venue, event_id);
CREATE TABLE IF NOT EXISTS settlement (
    venue TEXT, market_id TEXT, payout REAL NOT NULL CHECK(payout BETWEEN 0 AND 1),
    available_ts INTEGER NOT NULL, observed_ts INTEGER NOT NULL, clock TEXT NOT NULL,
    PRIMARY KEY (venue, market_id, observed_ts),
    FOREIGN KEY (venue, market_id) REFERENCES market(venue, market_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS quote (
    venue TEXT, market_id TEXT, ts INTEGER, source TEXT, available_ts INTEGER NOT NULL,
    bid REAL, ask REAL, last REAL, volume REAL, observed_ts INTEGER NOT NULL,
    PRIMARY KEY (venue, market_id, ts, source),
    FOREIGN KEY (venue, market_id) REFERENCES market(venue, market_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS book (
    venue TEXT, market_id TEXT, ts INTEGER, side TEXT CHECK(side IN ('yes','no')),
    exchange_ts INTEGER, bids TEXT NOT NULL, asks TEXT NOT NULL, fee_rate TEXT,
    fee_exponent TEXT, fee_multiplier TEXT, fee_kind TEXT, min_size REAL,
    PRIMARY KEY (venue, market_id, ts, side),
    FOREIGN KEY (venue, market_id) REFERENCES market(venue, market_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS observation (
    source TEXT, series TEXT, valid_ts INTEGER, available_ts INTEGER,
    observed_ts INTEGER NOT NULL, value REAL NOT NULL, clock TEXT NOT NULL,
    PRIMARY KEY (source, series, valid_ts, available_ts)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS observation_asof ON observation(source, series, available_ts, valid_ts);
CREATE TABLE IF NOT EXISTS market_feature (
    venue TEXT, market_id TEXT, source TEXT, series TEXT, mapped_ts INTEGER,
    PRIMARY KEY (venue, market_id, source, series),
    FOREIGN KEY (venue, market_id) REFERENCES market(venue, market_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ingest (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, started_ts INTEGER NOT NULL,
    finished_ts INTEGER, rows INTEGER DEFAULT 0, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS match_candidate (
    kalshi_id TEXT, poly_id TEXT, confidence REAL, imported_ts INTEGER NOT NULL,
    PRIMARY KEY (kalshi_id, poly_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS match_review (
    kalshi_id TEXT, poly_id TEXT, review_ts INTEGER, status TEXT NOT NULL,
    polarity TEXT, reason TEXT NOT NULL, terms_signature TEXT,
    PRIMARY KEY (kalshi_id, poly_id, review_ts),
    FOREIGN KEY (kalshi_id, poly_id) REFERENCES match_candidate(kalshi_id, poly_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS watch_market (
    venue TEXT, market_id TEXT, added_ts INTEGER NOT NULL, PRIMARY KEY (venue,market_id),
    FOREIGN KEY (venue,market_id) REFERENCES market(venue,market_id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS depth_capture (
    id INTEGER PRIMARY KEY, started_ts INTEGER NOT NULL, planned_end_ts INTEGER NOT NULL,
    last_cycle_ts INTEGER, finished_ts INTEGER, snapshots INTEGER DEFAULT 0, detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wallet_cohort (
    id INTEGER PRIMARY KEY, frozen_ts INTEGER NOT NULL, board TEXT NOT NULL, category TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS wallet_member (
    cohort_id INTEGER, wallet TEXT, rank INTEGER NOT NULL, username TEXT, pnl REAL, volume REAL,
    PRIMARY KEY (cohort_id,wallet), FOREIGN KEY (cohort_id) REFERENCES wallet_cohort(id)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS wallet_position_scan (
    wallet TEXT, observed_ts INTEGER, has_more INTEGER NOT NULL, count INTEGER NOT NULL,
    PRIMARY KEY (wallet,observed_ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS wallet_position (
    wallet TEXT, token TEXT, observed_ts INTEGER, title TEXT, outcome TEXT, size REAL,
    average_price REAL, current_price REAL, current_value REAL, total_pnl REAL,
    PRIMARY KEY (wallet,observed_ts,token),
    FOREIGN KEY (wallet,observed_ts) REFERENCES wallet_position_scan(wallet,observed_ts)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS wallet_trade (
    wallet TEXT, trade_key TEXT, trade_ts INTEGER NOT NULL, observed_ts INTEGER NOT NULL,
    condition_id TEXT, token TEXT NOT NULL, side TEXT NOT NULL, price REAL NOT NULL,
    size REAL NOT NULL, title TEXT, label TEXT,
    PRIMARY KEY (wallet,trade_key)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS wallet_trade_clock ON wallet_trade(wallet,observed_ts,trade_ts);
CREATE TABLE IF NOT EXISTS wallet_trade_scan (
    cohort_id INTEGER, wallet TEXT, observed_ts INTEGER, from_ts INTEGER NOT NULL,
    through_ts INTEGER NOT NULL, has_more INTEGER NOT NULL,
    PRIMARY KEY (cohort_id,wallet,observed_ts),
    FOREIGN KEY (cohort_id,wallet) REFERENCES wallet_member(cohort_id,wallet)
) WITHOUT ROWID;

"""


def now() -> int:
    return int(time.time())


def epoch(value) -> int | None:
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"Timestamp needs an explicit UTC offset: {value}")
    return int(parsed.timestamp())


def iso(value: int | None) -> str | None:
    return datetime.fromtimestamp(value, UTC).isoformat() if value is not None else None


def number(value) -> float | None:
    try:
        val = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return val if math.isfinite(val) else None


def probability(value) -> float | None:
    val = number(value)
    return val if val is not None and 0 <= val <= 1 else None


def pack(obj) -> str:
    return json.dumps(obj, separators=(",", ":"), allow_nan=False)


def unpack(obj):
    return json.loads(obj) if isinstance(obj, str) else obj


def connect(path: Path, *, readonly: bool = False) -> sqlite3.Connection:
    path = Path(path).expanduser().resolve()
    if readonly:
        db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=15)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(path, timeout=15)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=NORMAL")
        db.executescript(SCHEMA)
    db.execute("PRAGMA foreign_keys=ON")
    db.row_factory = sqlite3.Row
    return db


@contextmanager
def ingest(db, source: str, detail: str):
    run = db.execute(
        "INSERT INTO ingest(source,started_ts,detail) VALUES (?,?,?)", (source, now(), detail)
    ).lastrowid
    db.commit()
    stats = {"rows": 0}
    try:
        yield stats
    except BaseException as error:
        db.rollback()
        db.execute("UPDATE ingest SET detail=?, finished_ts=?, rows=? WHERE id=?",
                   (detail + " | " + str(error), now(), stats["rows"], run))
        db.commit()
        raise
    else:
        db.execute("UPDATE ingest SET finished_ts=?, rows=? WHERE id=?", (now(), stats["rows"], run))
        db.commit()


MARKET_SQL = """
INSERT INTO market VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)
ON CONFLICT (venue,market_id) DO UPDATE SET
event_id=excluded.event_id, series=coalesce(excluded.series, market.series), title=excluded.title,
category=coalesce(excluded.category, market.category), status=excluded.status,
close_ts=coalesce(excluded.close_ts, market.close_ts), expected_close_ts=excluded.expected_close_ts,
yes_token=coalesce(excluded.yes_token, market.yes_token),
no_token=coalesce(excluded.no_token, market.no_token), observed_ts=excluded.observed_ts, raw=excluded.raw
WHERE excluded.observed_ts >= market.observed_ts
"""

QUOTE_SQL = """INSERT INTO quote VALUES (?,?,?,?,?,?,?,?,?,?)
ON CONFLICT (venue,market_id,ts,source) DO NOTHING"""


def settlement(db, venue, key, payout, observed, published=None):
    if payout is None:
        return
    # An exchange publication timestamp can predate our collection. A close date cannot.
    public = published is not None and published <= observed
    db.execute(
        "INSERT OR REPLACE INTO settlement VALUES (?,?,?,?,?,?)",
        (venue, key, payout, published if public else observed, observed,
         "official-publication" if public else "first-observed"),
    )


def levels(rows, reverse=False):
    pairs = {}
    for price, size in rows:
        p, q = probability(price), number(size)
        if p is not None and q is not None and 0 < p < 1 and q > 0:
            pairs[p] = q
    return sorted(pairs.items(), reverse=reverse)
