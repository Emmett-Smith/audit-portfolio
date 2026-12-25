from collections import defaultdict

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


def reaction(db, event, window_minutes):
    """Compare genuine two-sided observations from the same feed around a release."""
    if window_minutes not in WINDOWS:
        raise ValueError("Choose a 15, 60, 240, or 720 minute release window.")
    stamp = event["available_ts"]
    radius = window_minutes * 60
    settle = db.execute("""
        SELECT min(available_ts) FROM settlement WHERE venue=? AND market_id=?
    """, (event["venue"], event["market_id"])).fetchone()[0]
    cutoff = min(t for t in (event["close_ts"], settle, stamp + radius + 1) if t is not None)
    by_source = defaultdict(list)
    for row in db.execute("""
        SELECT source,available_ts AS stamp,bid,ask FROM quote
        WHERE venue=? AND market_id=? AND ts BETWEEN ? AND ?
          AND available_ts BETWEEN ? AND ? AND available_ts<? AND available_ts!=?
          AND (source='book' OR source LIKE 'kpm-snapshot-%')
          AND bid>0 AND ask<1 AND bid<ask
        ORDER BY available_ts,ts
    """, (event["venue"], event["market_id"], stamp-radius, stamp+radius,
          stamp-radius, stamp+radius, cutoff, stamp)):
        by_source[row["source"]].append({"offset": row["stamp"]-stamp, "stamp": row["stamp"],
                                        "mid": (row["bid"]+row["ask"])/2,
                                        "spread": row["ask"]-row["bid"]})
    feeds = []
    for source, quotes in sorted(by_source.items()):
        before = [q for q in quotes if q["offset"] < 0]
        after = [q for q in quotes if q["offset"] > 0]
        pre = before[-1] if before else None
        post = after[0] if after else None
        # Reduce chart payload while preserving the closest points on both sides.
        pre_stride = max(1, (len(before) + 149) // 150)
        post_stride = max(1, (len(after) + 149) // 150)
        pre_chart = before[::-pre_stride][::-1]
        post_chart = after[::post_stride]
        feeds.append({"source": source, "before": pre, "after": post,
                      "pre_count": len(before), "post_count": len(after),
                      "move": post["mid"]-pre["mid"] if pre and post else None,
                      "quotes": pre_chart + post_chart})
    return {"event": event, "window_minutes": window_minutes, "feeds": feeds,
            "closed_before_release": cutoff <= stamp}
