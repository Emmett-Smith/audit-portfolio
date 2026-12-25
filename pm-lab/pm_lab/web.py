"""Loopback dashboard and bounded manual capture controls."""
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import json
import secrets
import sqlite3
from threading import Lock, Thread
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

from . import copy_replay, ladders, option_surface, releases, terminal, walkforward, wallets, weather
from .imports import features_asof
from .store import connect, now, pack


STATIC = Path(__file__).with_name("static")


def find_markets(db, query):
    term = query.get("q", [""])[0].strip()[:120]
    venue = query.get("venue", [""])[0]
    token = "%" + term.replace("!", "!!").replace("%", "!%").replace("_", "!_") + "%"
    return [dict(r) for r in db.execute("""
        SELECT m.venue,m.market_id,m.title,m.category,m.status,m.close_ts,m.expected_close_ts,
               (SELECT payout FROM settlement s WHERE s.venue=m.venue AND s.market_id=m.market_id
                ORDER BY observed_ts DESC LIMIT 1) AS payout
        FROM market m
        WHERE (?='' OR m.venue=?) AND (m.market_id LIKE ? ESCAPE '!' OR m.title LIKE ? ESCAPE '!')
        ORDER BY (m.market_id=?) DESC,m.observed_ts DESC,m.market_id LIMIT 70
    """, (venue, venue, token, token, term))]


def market_view(db, query):
    venue, key = (query.get(name, [""])[0] for name in ("venue", "id"))
    m = db.execute("""SELECT venue,market_id,event_id,series,title,category,status,close_ts,
                     expected_close_ts,observed_ts FROM market WHERE venue=? AND market_id=?""",
                   (venue, key)).fetchone()
    if m is None:
        return None
    latest = db.execute("""
        SELECT payout,available_ts,observed_ts,clock FROM settlement
        WHERE venue=? AND market_id=? ORDER BY observed_ts DESC LIMIT 1
    """, (venue, key)).fetchone()
    quote_rows = db.execute("""
        SELECT ts,available_ts,source,bid,ask,last FROM quote WHERE venue=? AND market_id=?
        ORDER BY ts DESC LIMIT 2000
    """, (venue, key)).fetchall()
    by_source = {}
    for row in reversed(quote_rows):
        by_source.setdefault(row["source"], []).append(dict(row))
    books = [dict(r) for r in db.execute("""
        SELECT b.side,b.ts,b.bids,b.asks,b.fee_kind,b.min_size FROM book b
        WHERE venue=? AND market_id=? AND ts=(
            SELECT max(ts) FROM book WHERE venue=b.venue AND market_id=b.market_id AND side=b.side
        ) ORDER BY b.side DESC
    """, (venue, key))]
    stamp = max((row["available_ts"] for row in quote_rows), default=m["observed_ts"])
    return {"market": dict(m), "settlement": dict(latest) if latest else None, "series": by_source,
            "books": books, "features": features_asof(db, venue, key, stamp), "feature_asof": stamp}


def serve(db_path, report_path, port, options_path=None, forecast_path=None, weather_path=None):
    if not 1024 <= port <= 65535:
        raise ValueError("Choose a local port from 1024 to 65535")
    db_path = Path(db_path).resolve()
    report_path = Path(report_path).resolve()
    with closing(connect(db_path)):
        pass

    replay = (option_surface.load(json.loads(Path(options_path).read_text()))
              if options_path else option_surface.demo())
    # Outcomes never enter the replay payload. Scoring is a separate CLI operation.
    option_frames = [{"event": event["event"], "label": event["label"], "synthetic": event["synthetic"],
                      "option_terms": event["option_terms"], "binary_terms": event["binary_terms"],
                      "differences": event["differences"], "frames": event["frames"]} for event in replay]

    forecast = json.loads(Path(forecast_path).read_text()) if forecast_path else walkforward.demo()

    weather_report = json.loads(Path(weather_path).read_text()) if weather_path else weather.demo()

    control_key = secrets.token_urlsafe(24)
    controls = Lock()
    job = {"busy": False, "error": None}
    local_hosts = {f"localhost:{port}", f"127.0.0.1:{port}"}

    def capture(options):
        try:
            with closing(connect(db_path)) as db:
                cohort = wallets.cohort_row(db) if options["follow_wallets"] else None
                if options["venue"] == "kalshi":
                    cohort = None
                args = SimpleNamespace(venue=options["venue"], seconds=options["seconds"],
                                       interval=12, pairs=4, wallet_cohort=cohort["id"] if cohort else None,
                                       wallet_markets=5)
                terminal.record_depth(db, args)
        except (ValueError, OSError, sqlite3.Error) as error:
            with controls:
                job["error"] = str(error)
        finally:
            with controls:
                job["busy"] = False

    class Handler(BaseHTTPRequestHandler):
        def send(self, body, mime="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; object-src 'none'; base-uri 'none'; form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def response(self, data, status=200):
            self.send(pack(data).encode(), status=status)

        def do_POST(self):
            if self.path != "/api/capture":
                return self.response({"error": "Route not found."}, 404)
            host = self.headers.get("Host", "")
            origin = self.headers.get("Origin", "")
            authorized = secrets.compare_digest(self.headers.get("X-PM-Lab-Control", "").encode("latin-1"),
                                                control_key.encode("ascii"))
            if host not in local_hosts or origin != f"http://{host}" or not authorized:
                return self.response({"error": "Capture controls require the local dashboard."}, 403)
            if self.headers.get_content_type() != "application/json":
                return self.response({"error": "Expected a JSON capture request."}, 415)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 512:
                    raise ValueError("Invalid request length")
                options = json.loads(self.rfile.read(size))
                if (not isinstance(options, dict) or options.get("venue") not in ("both", "kalshi", "polymarket")
                        or type(options.get("seconds")) is not int or not 15 <= options["seconds"] <= 180
                        or type(options.get("follow_wallets")) is not bool):
                    raise ValueError("Invalid capture options")
            except (ValueError, UnicodeError) as error:
                return self.response({"error": str(error)}, 400)
            with controls:
                if job["busy"]:
                    return self.response({"error": "The dashboard already started a capture."}, 409)
                job.update(busy=True, error=None)
            Thread(target=capture, args=(options,), daemon=True).start()
            return self.response({"started": True}, 202)

        def do_GET(self):
            url = urlsplit(self.path)
            assets = {"/": ("index.html", "text/html; charset=utf-8"),
                      "/style.css": ("style.css", "text/css; charset=utf-8"),
                      "/weather.js": ("weather.js", "text/javascript; charset=utf-8"),
                      "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                      "/macro-coverage.json": ("macro-coverage.json", "application/json; charset=utf-8")}
            try:
                query = parse_qs(url.query, max_num_fields=20)
            except ValueError:
                return self.response({"error": "Invalid query parameters."}, 400)
            try:
                if url.path in assets:
                    filename, mime = assets[url.path]
                    return self.send((STATIC / filename).read_bytes(), mime)
                if url.path == "/api/capture":
                    if self.headers.get("Host", "") not in local_hosts:
                        return self.response({"error": "Capture controls require the local dashboard."}, 403)
                    with controls:
                        state = dict(job)
                    return self.response(state | {"token": control_key})
                if url.path == "/api/walk-forward":
                    return self.response(forecast)
                if url.path == "/api/weather":
                    return self.response(weather_report)
                if url.path == "/api/options":
                    return self.response({"events": option_frames})
                if url.path == "/api/report":
                    if report_path.exists():
                        return self.send(report_path.read_bytes())
                    return self.response({"error": "Run the study command to generate a report."}, 404)
                if url.path in {"/api/markets", "/api/market", "/api/live", "/api/depth",
                                "/api/wallets", "/api/copy", "/api/match-history", "/api/releases",
                                "/api/ladders", "/api/ladder-score"}:
                    with closing(connect(db_path, readonly=True)) as db:
                        def param(name, default=""):
                            return query.get(name, [default])[0]
                        def time_param():
                            val = int(param("at")) if param("at") else None
                            if val is not None and not 0 < val <= now():
                                raise ValueError("Snapshot time must be in the past")
                            return val
                        if url.path == "/api/ladders":
                            return self.response(ladders.replay(db, param("event"), time_param(),
                                                               int(param("ts")) if param("ts") else None,
                                                               param("source")))
                        if url.path == "/api/ladder-score":
                            return self.response(ladders.score(db))
                        if url.path == "/api/releases":
                            feed = releases.release_feed(db, param("venue"), param("id"))
                            if not param("at"):
                                return self.response({"releases": feed})
                            key = (param("source"), param("series"), int(param("at")), int(param("valid")))
                            event = next((r for r in feed if (r["source"], r["series"],
                                          r["available_ts"], r["valid_ts"]) == key), None)
                            if event is None or not param("venue") or not param("id"):
                                return self.response({"error": "Release not found for this market."}, 404)
                            return self.response(releases.reaction(db, event, int(param("minutes", "60"))))
                        if url.path == "/api/markets":
                            return self.response(find_markets(db, query))
                        if url.path in {"/api/live", "/api/match-history"}:
                            size = int(param("size", "25"))
                            if not 1 <= size <= 200:
                                return self.response({"error": "Choose a size from 1 to 200."}, 400)
                            if url.path == "/api/match-history":
                                history = terminal.match_history(db, param("kalshi"), param("poly"), size, time_param())
                                return self.response(history) if history else self.response({"error": "Match not found."}, 404)
                            with controls:
                                state = dict(job)
                            return self.response(terminal.terminal_view(db, size, param("q")[:120], time_param())
                                                 | {"capture_control": state})
                        if url.path == "/api/wallets":
                            cohort = int(param("cohort")) if param("cohort") else None
                            result = wallets.board_view(db, cohort, param("wallet") or None, time_param())
                            stamp = result["cohort"]["frozen_ts"] if result["cohort"] else now()
                            result["capture_windows"] = terminal.capture_windows(db, stamp)
                            return self.response(result)
                        if url.path == "/api/copy":
                            cohort = int(param("cohort")) if param("cohort") else None
                            return self.response(copy_replay.replay_cohort(db, cohort, asof=time_param()))
                        if url.path == "/api/depth":
                            result = terminal.orderbook_view(db, param("venue"), param("id"), time_param())
                        else:
                            result = market_view(db, query)
                        return self.response(result) if result else self.response({"error": "Market not found."}, 404)
                return self.response({"error": "Route not found."}, 404)
            except ValueError as error:
                return self.response({"error": str(error)}, 400)
            except (OSError, sqlite3.Error) as error:
                self.log_error("%s", error)
                return self.response({"error": "The local data could not be read."}, 500)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"PM Lab at http://127.0.0.1:{port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
