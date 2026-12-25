"""Build point-in-time Oslo station-hour features from public archives."""
import csv
import hashlib
import json
import shutil
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.request import urlopen
from zoneinfo import ZoneInfo

import numpy as np
import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
OSLO = ZoneInfo("Europe/Oslo")
METAR = (
    "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py?"
    "station=ENGM&data=tmpc&data=sknt&data=vsby&data=wxcodes"
    "&year1=2025&month1=5&day1=1&year2=2025&month2=10&day2=1"
    "&tz=Etc%2FUTC&format=onlycomma&latlon=no&elev=no&missing=empty&trace=empty"
    "&direct=no&report_type=3&report_type=4"
)
ARCHIVES = {
    "202505": "229950dbd1de08f710e8f9a08f302ca27d6ee119c8462ab014efc830968f3fcc",
    "202506": "838da0bda6ce102a0b0e4b5caf1a96666970961ec65ffad54e99efea23b63b2d",
    "202507": "d4840515ed451f9085088ba2bed5127b80776c36c99f6825b47abdc71c15dd9c",
    "202508": "2a0a46aff74a4ba4f50f8020a3e9c8a69213e1f294d15a6385b244c9bd77f48c",
    "202509": "39fd4ce359989e4ba2ff41048e61b663a56cd64580a2071fcd5b0eb35101fe5e",
}
METAR_DIGEST = "4028633ff985ac2bba0eac325b92504c98d77ed802c4bfbf8d5b149691dd9248"
FIELDS = ("nuid", "latitude", "longitude", "bikes", "free", "extra", "timestamp")
MAX_AGE = 90 * 60


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def fetch(filename, url, expected):
    target = DATA / filename
    if target.exists():
        if digest(target) != expected:
            raise ValueError(f"Checksum changed for local {filename}")
        return target
    pending = target.with_suffix(".part")
    with urlopen(url, timeout=30) as response, pending.open("wb") as result:
        shutil.copyfileobj(response, result)
    if digest(pending) != expected:
        raise ValueError(f"Archive checksum changed for {filename}")
    pending.replace(target)
    return target


def asof(times, queries, max_age):
    indices = np.searchsorted(times, queries, side="right") - 1
    safe = np.maximum(0, indices)
    return safe, (indices >= 0) & (queries - times[safe] <= max_age)


def read_stations():
    stations = defaultdict(list)
    coords = {}
    for month, checksum in ARCHIVES.items():
        url = f"https://data.citybik.es/dumps/by-network/2025/{month}-oslo-bysykkel-stats.parquet"
        path = fetch(f"{month}.parquet", url, checksum)
        for batch in pq.ParquetFile(path).iter_batches(columns=FIELDS, batch_size=30_000, use_threads=False):
            for row in batch.to_pylist():
                station = row["nuid"]
                if station is None:
                    continue
                if station not in coords and month <= "202507":
                    latitude, longitude = row["latitude"], row["longitude"]
                    if latitude is not None and longitude is not None:
                        coords[station] = (latitude, longitude)
                if station not in coords:
                    continue
                settings = json.loads(row["extra"] or "{}")
                renting = settings.get("renting") is True and not settings.get("virtual", False)
                bikes, free = row["bikes"], row["free"]
                if bikes is None or free is None or bikes < 0 or free < 0 or bikes + free == 0:
                    renting = False
                time = int(row["timestamp"].replace(tzinfo=UTC).timestamp())
                stations[station].append((time, bikes or 0, free or 0, renting))
        print(f"Extracted {month}, {len(coords)} stations with known geometry", flush=True)
    return stations, coords


def issue_times():
    current = datetime(2025, 5, 1, tzinfo=OSLO)
    end = datetime(2025, 10, 1, tzinfo=OSLO)
    timestamps, hours, weekdays, dates = [], [], [], []
    while current < end:
        if 6 <= current.hour <= 22:
            timestamps.append(int(current.timestamp()))
            hours.append(current.hour)
            weekdays.append(current.weekday())
            dates.append(current.date().isoformat())
        current += timedelta(hours=1)
    return np.array(timestamps), np.array(hours), np.array(weekdays), np.array(dates)


def weather(issues):
    with fetch("weather.csv", METAR, METAR_DIGEST).open(newline="") as file:
        rows = list(csv.DictReader(file))
    if not rows or rows[0]["station"] != "ENGM":
        raise ValueError("Unexpected Gardermoen weather stream")
    by_time = {
        int(datetime.fromisoformat(row["valid"]).replace(tzinfo=UTC).timestamp()): [
            float(row[key]) if row[key] else np.nan for key in ("tmpc", "sknt", "vsby")
        ] + [float(any(code in row["wxcodes"] for code in ("RA", "DZ", "SN", "GR")))]
        for row in rows
    }
    times = np.array(sorted(by_time))
    speeds = np.array([by_time[time] for time in times])
    indices, known = asof(times, issues - 1200, 90 * 60)
    return np.where(known[:, None], speeds[indices], np.nan)


def station_grid(stations, ids, queries):
    shape = (len(ids), len(queries))
    available = np.full(shape, np.nan, np.float32)
    free = available.copy()
    age = available.copy()
    for index, station in enumerate(ids):
        unique = {event[0]: event[1:] for event in stations[station]}
        times = np.array(sorted(unique))
        state = np.array([unique[time] for time in times])
        at, fresh = asof(times, queries, MAX_AGE)
        active = fresh & state[at, 2].astype(bool)
        available[index, active] = state[at[active], 0]
        free[index, active] = state[at[active], 1]
        age[index, active] = (queries[active] - times[at[active]]) / 60
    return available, free, age


def nearest(ids, coords):
    points = np.asarray([coords[station] for station in ids], dtype=float)
    points[:, 1] *= np.cos(np.deg2rad(points[:, 0].mean()))
    distance = np.square(points[:, None] - points[None]).sum(axis=2)
    np.fill_diagonal(distance, np.inf)
    return np.argsort(distance, axis=1, kind="stable")[:, :4]


def peer_mean(values, peers):
    neighborhood = values[peers]
    count = np.isfinite(neighborhood).sum(axis=1)
    return np.divide(
        np.nansum(neighborhood, axis=1), count,
        out=np.full(count.shape, np.nan, dtype=np.float32), where=count > 0,
    )


def main():
    DATA.mkdir(exist_ok=True)
    stations, points = read_stations()
    ids = sorted(points)
    issues, local_hours, weekdays, dates = issue_times()
    n = len(issues)
    queries = np.concatenate([issues, issues - 5 * 60, issues - 30 * 60, issues + 30 * 60])
    bikes, free, age = station_grid(stations, ids, queries)
    now, earlier, halfhour_ago, outcome = np.split(bikes, 4, axis=1)
    docks, age = free[:, :n], age[:, :n]
    change_five, change_thirty = now - earlier, now - halfhour_ago
    peers = nearest(ids, points)
    fraction = now / (now + docks)
    peer_fraction = peer_mean(fraction, peers)
    peer_change = peer_mean(change_thirty, peers)
    temp, wind, vis, precip = weather(issues).T
    hour_sin = np.sin(2 * np.pi * local_hours / 24)
    hour_cos = np.cos(2 * np.pi * local_hours / 24)
    candidate = now >= 1
    scorable = candidate & np.isfinite(outcome)
    station, issue = np.nonzero(scorable)
    inputs = np.column_stack([
        now[scorable], docks[scorable], change_five[scorable], change_thirty[scorable],
        age[scorable], hour_sin[issue], hour_cos[issue], weekdays[issue] >= 5,
        peer_fraction[scorable], peer_change[scorable], temp[issue], wind[issue], vis[issue], precip[issue],
    ]).astype(np.float32)
    np.savez_compressed(
        DATA / "features.npz", inputs=inputs, labels=outcome[scorable] == 0,
        station=station, issue=issue, dates=dates, hours=local_hours,
        candidates=candidate.sum(axis=0),
    )
    print(f"{len(inputs):,} common station-hours across {len(ids)} stations")


if __name__ == "__main__":
    main()
