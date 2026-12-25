"""Deterministic synthetic release replay that requires no external network."""
from .store import MARKET_SQL, QUOTE_SQL, epoch, pack


def seed(db):
    stamp = epoch("2026-10-14T12:30:00Z")
    cases = [
        ("kalshi", "DEMO-CPI", "Will autumn inflation exceed 3.5%?", stamp+86400,
         [.38, .40, .36, .41, .42, .39, .44, .43, .66, .71, .69, .75, .72, .74]),
        ("polymarket", "DEMO-RATES", "Will the central bank hold rates at its next meeting?", stamp+86400,
         [.75, .74, .76, .77, .75, .76, .74, .76, .62, .61, .59, .64, .62, .60]),
        ("kalshi", "DEMO-CLOSED", "Did September headline inflation exceed 3.5%?", stamp-60,
         [.60, .62, .59, .65, .68, .64, .66, .67]),
    ]
    offsets = [-3500, -3100, -2650, -1800, -1400, -960, -490, -45, 35, 170, 400, 950, 1590, 2830]
    with db:
        if db.execute("SELECT 1 FROM market LIMIT 1").fetchone():
            raise ValueError("Choose a new empty database for the synthetic demo.")
        db.execute("INSERT INTO observation VALUES (?,?,?,?,?,?,?)",
                   ("Demo statistics bureau", "Headline CPI YoY (%)", stamp-14*86400,
                    stamp, stamp, 3.7, "synthetic-demo"))
        for venue, key, title, close, values in cases:
            db.execute(MARKET_SQL, (venue,key,key,"SYNTHETIC",title,"Economics","closed",close,
                                   close,None,None,stamp+86400,"{}"))
            db.execute("INSERT INTO market_feature VALUES (?,?,?,?,?)",
                       (venue,key,"Demo statistics bureau","Headline CPI YoY (%)",stamp-90000))
            db.executemany(QUOTE_SQL, (
                (venue,key,stamp+offset,"book",stamp+offset,mid-.015,mid+.015,None,None,stamp+offset)
                for offset, mid in zip(offsets, values) if stamp+offset < close
            ))
            if key != "DEMO-CLOSED":
                control = stamp - 86400
                db.executemany(QUOTE_SQL, (
                    (venue, key, control+offset, "book", control+offset,
                     mid-.015, mid+.015, None, None, control+offset)
                    for offset, mid in ((-60, values[7] - .02), (50, values[7] - .01), (180, values[7]))
                ))
        seed_ladder(db, stamp)
    return {"synthetic_markets": len(cases), "synthetic_ladder_strikes": 7,
            "release_utc": "2026-10-14T12:30:00Z"}


def seed_ladder(db, stamp):
    snapshots = [
        (.96, .85, .70, .58, .37, .24, .11),
        (.96, .88, .66, .75, .39, .19, .07),
        (.97, .89, .77, .65, .44, .21, .06),
        (.98, .90, .61, .73, .41, .19, .07),
    ]
    for index, strike in enumerate((2.4, 2.6, 2.8, 3.0, 3.2, 3.4, 3.6)):
        key = f"DEMO-THRESHOLD-{strike:.1f}"
        terms = {"strike_type": "greater", "floor_strike": strike,
                 "rules_primary": f"Synthetic CPI increases by more than {strike:.1f}%."}
        db.execute(MARKET_SQL, ("kalshi", key, "DEMO-CORE-CPI", "DEMO-THRESHOLDS",
                                f"Will synthetic core CPI exceed {strike:.1f}%?",
                                "Economics", "closed", stamp, stamp, None, None,
                                stamp - 7 * 86400, pack(terms)))
        for day, curve in zip((4, 3, 2, 1), snapshots):
            captured = stamp - day * 86400
            mid = curve[index]
            db.execute(QUOTE_SQL, ("kalshi", key, captured, "synthetic-ladder", captured,
                                   mid - .015, mid + .015, None, None, captured))
