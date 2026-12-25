"""Deterministic synthetic release replay that requires no external network."""
from .store import MARKET_SQL, QUOTE_SQL, epoch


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
    return {"synthetic_markets": len(cases), "release_utc": "2026-10-14T12:30:00Z"}
