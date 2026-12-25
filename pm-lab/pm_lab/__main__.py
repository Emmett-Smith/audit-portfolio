"""pm-lab command line."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

from . import collect, copy_replay, imports, terminal, wallets
from .store import connect, epoch


def cli():
    p = argparse.ArgumentParser(prog="python -m pm_lab", description="Local prediction-market research")
    p.add_argument("--db", type=Path, default=Path("data/lab.sqlite"))
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("init")
    commands.add_parser("seed-release-demo")
    audit = commands.add_parser("release-audit", help="Audit quote coverage around official release clocks")
    audit.add_argument("manifest", type=Path)
    source = commands.add_parser("import-kpm")
    source.add_argument("--from", dest="location", type=Path, default=Path("~/kpm-quant/research_data"))
    source.add_argument("--stride-hours", type=int, choices=(1, 2, 4, 6, 12, 24), default=4)
    source = commands.add_parser("import-kpm-poly")
    source.add_argument("--from", dest="location", type=Path, default=Path("~/kpm-quant/research_data"))
    source.add_argument("--stride-hours", type=int, choices=(1, 2, 4, 6, 12, 24), default=4)
    source = commands.add_parser("import-strategy")
    source.add_argument("--from", dest="location", type=Path, default=Path("~/strategy-lab/data_cache/yfinance"))
    source = commands.add_parser("collect-kraken")
    source.add_argument("--hours", type=int, choices=range(1, 169), metavar="1–168", default=48)
    source = commands.add_parser("import-csv")
    source.add_argument("location", type=Path)
    bind = commands.add_parser("bind")
    bind.add_argument("venue", choices=("kalshi", "polymarket"))
    bind.add_argument("market_id")
    bind.add_argument("source")
    bind.add_argument("series")
    join = commands.add_parser("asof")
    join.add_argument("venue", choices=("kalshi", "polymarket"))
    join.add_argument("market_id")
    join.add_argument("at", type=epoch)
    fetch = commands.add_parser("collect")
    fetch.add_argument("venue", choices=("kalshi", "polymarket"))
    fetch.add_argument("--status", choices=("open", "closed", "archive"), default="open")
    fetch.add_argument("--series")
    fetch.add_argument("--pages", type=int, choices=range(1, 11), metavar="1–10", default=1)
    fetch.add_argument("--limit", type=int, choices=range(1, 101), metavar="1–100", default=15)
    fetch.add_argument("--books", type=int, choices=range(0, 101), metavar="0–100", default=5)
    fetch.add_argument("--history", type=int, choices=range(0, 101), metavar="0–100", default=5)
    fetch.add_argument("--history-pages", type=int, choices=range(1, 11), metavar="1–10", default=3)
    fetch.add_argument("--minutes", type=int, choices=(1, 60, 1440), default=60)
    fetch.add_argument("--days", type=int, choices=range(1, 31), metavar="1–30", default=1)
    fetch.add_argument("--start", type=epoch)
    fetch.add_argument("--end", type=epoch)
    books = commands.add_parser("snapshot")
    books.add_argument("venue", choices=("kalshi", "polymarket"))
    books.add_argument("market_ids", nargs="+")
    history = commands.add_parser("history")
    history.add_argument("venue", choices=("kalshi", "polymarket"))
    history.add_argument("market_id")
    history.add_argument("--days", type=int, choices=range(1, 31), metavar="1–30", default=1)
    history.add_argument("--start", type=epoch)
    history.add_argument("--end", type=epoch)
    history.add_argument("--history-pages", type=int, choices=range(1, 11), metavar="1–10", default=3)
    history.add_argument("--minutes", type=int, choices=(1, 60, 1440), default=60)
    labels = commands.add_parser("refresh-kalshi")
    labels.add_argument("--max", type=int, default=4000)
    labels.add_argument("--ids", nargs="+")
    matches = commands.add_parser("import-matches")
    matches.add_argument("--from", dest="location", type=Path, default=Path("~/kpm-quant/matches.json"))
    watch = commands.add_parser("watch-market")
    watch.add_argument("venue", choices=("kalshi", "polymarket"))
    watch.add_argument("market_ids", nargs="+")
    review = commands.add_parser("review-match")
    review.add_argument("kalshi_id")
    review.add_argument("poly_id")
    review.add_argument("--status", choices=("reviewed", "provisional", "rejected"), required=True)
    review.add_argument("--polarity", choices=("same", "inverse"), default="same")
    review.add_argument("--reason", required=True)
    live = commands.add_parser("record-live")
    live.add_argument("--seconds", type=int, choices=range(15, 1801), metavar="15–1800", default=180)
    live.add_argument("--interval", type=int, choices=range(5, 121), metavar="5–120", default=12)
    live.add_argument("--pairs", type=int, choices=range(0, 11), metavar="0–10", default=4)
    live.add_argument("--venue", choices=("both", "kalshi", "polymarket"), default="both")
    live.add_argument("--wallet-cohort", type=int)
    live.add_argument("--wallet-markets", type=int, choices=range(1, 11), metavar="1–10", default=5)
    cohort = commands.add_parser("wallet-freeze")
    cohort.add_argument("--period", choices=("day", "week", "month", "all"), default="month")
    cohort.add_argument("--category", default="overall")
    cohort.add_argument("--limit", type=int, choices=range(1, 21), metavar="1–20", default=10)
    scan = commands.add_parser("wallet-refresh")
    scan.add_argument("--cohort", type=int)
    scan.add_argument("--trade-pages", type=int, choices=range(1, 6), metavar="1–5", default=2)
    copy = commands.add_parser("wallet-replay")
    copy.add_argument("--cohort", type=int)
    copy.add_argument("--asof", type=epoch)
    copy.add_argument("--cash", type=float, default=1000)
    copy.add_argument("--size", type=int, default=25)
    copy.add_argument("--drift", type=float, default=.03)
    copy.add_argument("--latency", type=int, default=15)
    copy.add_argument("--window", type=int, default=75)
    commands.add_parser("status")
    study = commands.add_parser("study")
    study.add_argument("--split", type=epoch, default=epoch("2026-10-20T00:00:00Z"))
    study.add_argument("--decision-start", type=epoch)
    study.add_argument("--asof", type=epoch)
    study.add_argument("--output", type=Path, default=Path("data/report.json"))
    study.add_argument("--cash", type=float, default=1000)
    study.add_argument("--size", type=int, default=25)
    study.add_argument("--edge", type=float, default=0.035)
    study.add_argument("--latency", type=int, default=30)
    study.add_argument("--book-window", type=int, default=1800)
    options = commands.add_parser("option-score")
    options.add_argument("location", type=Path)
    options.add_argument("--start", type=epoch, required=True)
    options.add_argument("--asof", type=epoch, required=True)
    walk = commands.add_parser("walk-forward")
    walk.add_argument("--venue", choices=("kalshi", "polymarket"), default="kalshi")
    walk.add_argument("--source", default="kpm-snapshot-4h")
    walk.add_argument("--start", type=epoch, required=True)
    walk.add_argument("--end", type=epoch, required=True)
    walk.add_argument("--asof", type=epoch, required=True)
    web = commands.add_parser("serve")
    web.add_argument("--forecast-replay", type=Path)
    web.add_argument("--weather-replay", type=Path)
    web.add_argument("--options-replay", type=Path)
    web.add_argument("--port", type=int, default=8776)
    web.add_argument("--report", type=Path, default=Path("data/report.json"))
    return p.parse_args()


def dispatch(args, db):
    match args.command:
        case "init":
            return {"database": str(args.db.resolve())}
        case "seed-release-demo":
            from .demo import seed
            return seed(db)
        case "import-kpm":
            return imports.import_kpm(db, args.location.expanduser(), args.stride_hours)
        case "import-kpm-poly":
            return imports.import_poly_archive(db, args.location.expanduser(), args.stride_hours)
        case "import-strategy":
            return {"observations": imports.strategy_cache(db, args.location.expanduser()),
                    "linked_markets": imports.auto_bind(db, imports.STRATEGY_CACHE, imports.CACHE_LINKS)}
        case "collect-kraken":
            return imports.kraken_btc(db, args.hours)
        case "import-csv":
            return {"observations": imports.external_csv(db, args.location.expanduser())}
        case "bind":
            imports.bind_series(db, args.venue, args.market_id, args.source, args.series)
            return {"linked": args.market_id}
        case "asof":
            return imports.features_asof(db, args.venue, args.market_id, args.at)
        case "collect":
            return collect.collect(db, args.venue, args)
        case "snapshot":
            ids = list(dict.fromkeys(args.market_ids))
            if len(ids) > 30:
                raise ValueError("A manual snapshot accepts at most 30 market IDs")
            result = collect.capture_books(db, args.venue, ids)
            if args.venue == "kalshi":
                imports.auto_bind(db, imports.KRAKEN, dict.fromkeys(imports.BTC_ROOTS, "BTC-USD"))
            return result
        case "history":
            return collect.history_for_market(db, args.venue, args.market_id, args)
        case "refresh-kalshi":
            if args.max < 1:
                raise ValueError("--max must be positive")
            ids = args.ids or [r[0] for r in db.execute("""
                SELECT m.market_id FROM market m WHERE m.venue='kalshi'
                    AND EXISTS (SELECT 1 FROM settlement s WHERE s.venue=m.venue AND s.market_id=m.market_id)
                    AND NOT EXISTS (SELECT 1 FROM settlement s WHERE s.venue=m.venue AND s.market_id=m.market_id
                                    AND s.clock='official-publication')
                ORDER BY m.close_ts LIMIT ?
            """, (args.max,))]
            return {"requested": len(ids), "found": collect.kalshi_metadata(db, ids)}
        case "import-matches":
            return terminal.import_matches(db, args.location.expanduser())
        case "watch-market":
            return terminal.watch_market(db, args.venue, args.market_ids)
        case "review-match":
            return terminal.review_match(db, args.kalshi_id, args.poly_id, args.status, args.polarity, args.reason)
        case "record-live":
            return terminal.record_depth(db, args)
        case "wallet-freeze":
            return wallets.freeze(db, args.period, args.category, args.limit)
        case "wallet-refresh":
            return wallets.refresh(db, args.cohort, args.trade_pages)
        case "wallet-replay":
            return copy_replay.replay_cohort(db, args.cohort, asof=args.asof, cash=args.cash, size=args.size,
                                            drift=args.drift, latency=args.latency, window=args.window)
        case "status":
            return {
                table: db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("market", "quote", "book", "settlement", "observation", "market_feature")
            }
        case "study":
            from .research import write_report
            return write_report(db, args)


def main():
    args = cli()
    try:
        if args.command == "serve":
            from .web import serve
            serve(args.db, args.report, args.port, args.options_replay, args.forecast_replay, args.weather_replay)
        elif args.command == "release-audit":
            from .releases import coverage_audit
            with closing(connect(args.db, readonly=True)) as db, args.manifest.open(newline="") as manifest:
                db.execute("BEGIN")
                audit = coverage_audit(db, manifest)
            print(json.dumps(audit, indent=2, allow_nan=False))
        elif args.command == "walk-forward":
            from . import walkforward
            with closing(connect(args.db, readonly=True)) as db:
                db.execute("BEGIN")
                quotes, histories = walkforward.read_archive(db, args.venue, args.source, args.asof)
            report = walkforward.evaluate(quotes, histories, venue=args.venue, source=args.source,
                                          start=args.start, end=args.end, asof=args.asof)
            print(json.dumps(report, indent=2, allow_nan=False))
        elif args.command == "option-score":
            from . import option_surface
            events = option_surface.load(json.loads(args.location.read_text()))
            print(json.dumps(option_surface.score(events, args.start, args.asof), indent=2))
        else:
            with connect(args.db) as db:
                print(json.dumps(dispatch(args, db), indent=2, allow_nan=False))
    except (OSError, ValueError, sqlite3.Error, collect.PublicError, ImportError) as error:
        print(f"pm-lab: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
