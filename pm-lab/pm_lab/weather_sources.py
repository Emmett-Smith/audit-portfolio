"""Bounded public downloads for the Denver weather replay."""
import csv
from datetime import date, datetime, timedelta
import gzip
import io
import json
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import collect
from .store import epoch

IEM = "https://mesonet.agron.iastate.edu"
SERIES = "KXHIGHDEN"
TEST_START = date(2026, 11, 15)
TEST_END = date(2026, 12, 24)
YEARS = (2024, 2025, 2026)


def iem_csv(path, params):
    request = Request(IEM + path + "?" + urlencode(params, doseq=True),
                      headers={"User-Agent": collect.USER_AGENT})
    for delay in (2, 5, 0):
        try:
            with urlopen(request, timeout=30) as response:
                return list(csv.DictReader(io.StringIO(response.read().decode("utf-8"))))
        except HTTPError as error:
            retry = error.headers.get("Retry-After", "")
            wait = max(delay, int(retry)) if retry.isdigit() else delay
            if error.code not in (429, 503) or not delay or wait > 30:
                raise
            time.sleep(wait)
    raise RuntimeError("The IEM request exhausted its retries")


def observations(year):
    return iem_csv("/cgi-bin/request/asos.py", {
        "station": "DEN", "data": ["tmpf"], "year1": year, "month1": 11, "day1": 15,
        "year2": year, "month2": 12, "day2": 26, "tz": "Etc/UTC",
        "format": "onlycomma", "missing": "empty", "latlon": "no", "report_type": 3,
    })


def guidance(year):
    rows = iem_csv("/cgi-bin/request/mos.py", {
        "station": "KDEN", "model": "LAV", "sts": f"{year}-11-15T00:00Z",
        "ets": f"{year}-12-25T00:00Z", "format": "csv",
    })
    return [row for row in rows if row["runtime"].endswith("12:00:00")]


def market_day(market):
    ticker = market.get("event_ticker", "")
    if not ticker.startswith(f"{SERIES}-"):
        raise ValueError("Unexpected weather market series")
    return datetime.strptime(ticker.split("-", 1)[1], "%y%b%d").date()


def markets():
    result = []
    cursor = None
    for _ in range(4):
        query = {"series_ticker": SERIES, "status": "settled", "limit": 1000}
        if cursor:
            query["cursor"] = cursor
        page = collect.get(collect.KALSHI, "/markets", query)
        result.extend(m for m in page["markets"] if TEST_START <= market_day(m) <= TEST_END)
        cursor = page.get("cursor")
        if not cursor or any(market_day(m) < TEST_START for m in page["markets"]):
            return result
    raise ValueError("The weather catalog exceeded its four-page collection limit")


def candles(catalog):
    result = {}
    start = TEST_START
    while start <= TEST_END:
        end = start + timedelta(days=5)
        ids = [m["ticker"] for m in catalog if start <= market_day(m) < end]
        if ids:
            response = collect.get(collect.KALSHI, "/markets/candlesticks", {
                "market_tickers": ",".join(ids), "start_ts": epoch(f"{start}T07:00:00Z"),
                "end_ts": epoch(f"{end}T07:00:00Z"), "period_interval": 60,
            })
            result.update((m["market_ticker"], m["candlesticks"]) for m in response["markets"])
        start = end
    return result


def capture(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cache = {}
    for year in YEARS:
        cache[str(year)] = {
            "asos": observations(year),
            "lamp": guidance(year),
            "cli": collect.get(IEM, "/json/cli.py", {"station": "KDEN", "year": year})["results"],
        }
        print(f"{year} weather inputs received", flush=True)
    catalog = markets()
    cache["markets"] = catalog
    cache["candles"] = candles(catalog)
    temporary = path.with_name(path.name + ".part")
    with gzip.open(temporary, "wt", encoding="utf-8") as stream:
        json.dump(cache, stream, separators=(",", ":"), allow_nan=False)
    temporary.replace(path)
    print(f"{len(catalog)} settled Denver contracts", flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    capture(parser.parse_args().output)
