from collections import Counter, defaultdict
import csv

from .store import epoch

WINDOWS = (15, 60, 240, 720)


def release_feed(db, venue="", market_id=""):
    """Find the latest release vintages explicitly linked to a market."""
    return [dict(row) for row in db.execute("""
        SELECT a.venue,a.market_id,m.title,a.source,a.series,o.valid_ts,o.available_ts,o.value,
               a.mapped_ts,m.close_ts,o.clock,
               EXISTS(SELECT 1 FROM observation p WHERE p.source=o.source AND p.series=o.series
                       AND p.valid_ts=o.valid_ts AND p.available_ts<o.available_ts
                       AND p.clock=o.clock) AS revision
        FROM market_feature a JOIN market m USING (venue,market_id)
        JOIN observation o USING (source,series)
        WHERE o.clock IN ('supplied-publication','synthetic-demo')
          AND (?='' OR a.venue=?) AND (?='' OR a.market_id=?)
        ORDER BY o.available_ts DESC,a.source,a.series,a.venue,
                 (m.close_ts IS NULL OR m.close_ts>o.available_ts) DESC,a.market_id,o.valid_ts DESC
        LIMIT 60
    """, (venue, venue, market_id, market_id))]


def quote_window(db, venue, market_id, stamp, radius, cutoff):
    """Return eligible observations, grouped by the exact quote feed."""
    by_source = defaultdict(list)
    for row in db.execute("""
        SELECT source,available_ts AS stamp,bid,ask FROM quote
        WHERE venue=? AND market_id=? AND ts BETWEEN ? AND ?
          AND available_ts BETWEEN ? AND ? AND available_ts<? AND available_ts!=?
          AND ts<=available_ts AND (available_ts<? OR ts>?)
          AND (source='book' OR source LIKE 'kpm-snapshot-%')
          AND bid>0 AND ask<1 AND bid<ask
        ORDER BY available_ts,ts
    """, (venue, market_id, stamp-radius, stamp+radius, stamp-radius, stamp+radius,
          cutoff, stamp, stamp, stamp)):
        by_source[row["source"]].append({
            "offset": row["stamp"]-stamp, "stamp": row["stamp"],
            "mid": (row["bid"]+row["ask"])/2, "spread": row["ask"]-row["bid"],
            "bid": row["bid"], "ask": row["ask"],
        })
    return by_source


def bracket(quotes):
    before = [quote for quote in quotes if quote["offset"] < 0]
    after = [quote for quote in quotes if quote["offset"] > 0]
    return before, after


def sample_chart(quotes):
    """Keep the endpoints and limit transfer size for dense books."""
    if len(quotes) <= 150:
        return quotes
    return [quotes[index * (len(quotes) - 1) // 149] for index in range(150)]


def lifecycle_cutoff(db, venue, market_id, close):
    settle = db.execute("""
        SELECT min(available_ts) FROM settlement WHERE venue=? AND market_id=?
    """, (venue, market_id)).fetchone()[0]
    return min((stamp for stamp in (close, settle) if stamp is not None), default=None)


def reaction(db, event, window_minutes):
    """Compare two-sided observations from the same feed around a release."""
    if window_minutes not in WINDOWS:
        raise ValueError("Choose a 15, 60, 240, or 720 minute release window.")
    stamp = event["available_ts"]
    radius = window_minutes * 60
    venue, market_id = event["venue"], event["market_id"]
    cutoff = lifecycle_cutoff(db, venue, market_id, event["close_ts"])
    release_quotes = quote_window(db, venue, market_id, stamp, radius,
                                  cutoff if cutoff is not None else stamp + radius + 1)
    control_stamp = stamp - 86400
    control_quotes = quote_window(db, venue, market_id, control_stamp, radius,
                                  cutoff if cutoff is not None else control_stamp + radius + 1)
    feeds = []
    for source, quotes in sorted(release_quotes.items()):
        before, after = bracket(quotes)
        pre = before[-1] if before else None
        post = after[0] if after else None
        control_pre, control_post = bracket(control_quotes.get(source, []))
        feeds.append({"source": source, "before": pre, "after": post,
                      "pre_count": len(before), "post_count": len(after),
                      "move": post["mid"] - pre["mid"] if pre and post else None,
                      "quote_move_range": [post["bid"] - pre["ask"], post["ask"] - pre["bid"]]
                      if pre and post else None,
                      "control": {
                          "stamp": control_stamp,
                          "before": control_pre[-1] if control_pre else None,
                          "after": control_post[0] if control_post else None,
                          "move": control_post[0]["mid"] - control_pre[-1]["mid"]
                          if control_pre and control_post else None,
                      },
                      "quotes": sample_chart(before) + sample_chart(after)})
    return {"event": event, "window_minutes": window_minutes, "feeds": feeds,
            "cutoff": cutoff, "closed_before_release": cutoff is not None and cutoff <= stamp}


def coverage_audit(db, manifest):
    """Audit exact venue-event joins and preserve events with zero eligible quotes."""
    groups = []
    seen = set()
    for item in csv.DictReader(manifest):
        venue, event_id = item["venue"], item["event_id"]
        stamp = epoch(item["release_utc"])
        key = (venue, event_id, stamp)
        if stamp is None or key in seen:
            raise ValueError(f"Missing or repeated release clock for {venue}/{event_id}.")
        seen.add(key)
        markets = list(db.execute("""
            SELECT venue,market_id,close_ts FROM market WHERE venue=? AND event_id=?
        """, (venue, event_id)))
        windows = []
        for minutes in WINDOWS:
            counts = Counter(closed=0, paired=0, pre_only=0, post_only=0, split_feeds=0, no_quotes=0,
                             control_paired=0, closed_with_pre=0)
            for market in markets:
                result = reaction(db, dict(market) | {"available_ts": stamp}, minutes)
                feeds = result["feeds"]
                has_pre = any(feed["before"] for feed in feeds)
                has_post = any(feed["after"] for feed in feeds)
                paired = [feed for feed in feeds if feed["move"] is not None]
                if result["closed_before_release"]:
                    counts["closed"] += 1
                    counts["closed_with_pre"] += bool(has_pre)
                elif paired:
                    counts["paired"] += 1
                    counts["control_paired"] += any(feed["control"]["move"] is not None for feed in paired)
                elif has_pre and has_post:
                    counts["split_feeds"] += 1
                elif has_pre:
                    counts["pre_only"] += 1
                elif has_post:
                    counts["post_only"] += 1
                else:
                    counts["no_quotes"] += 1
            windows.append({"minutes": minutes, **counts})
        groups.append({**item, "markets": len(markets), "windows": windows})
    return {"groups": groups}
