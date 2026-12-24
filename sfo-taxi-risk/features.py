"""Create a flight-level design matrix from independently timestamped archives."""

from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
import csv
from datetime import UTC, datetime, timedelta
import gzip
import math
from zoneinfo import ZoneInfo

import numpy as np

from download import MONTHS


LOCAL = ZoneInfo("America/Los_Angeles")
CARRIERS = ("UA", "AS", "DL", "AA", "WN", "B6", "F9", "HA", "OO")
STATIONS = ("SFO", "HAF", "OAK")
ISSUE_LEAD = timedelta(minutes=30)
STATION_DELAY = timedelta(minutes=15)
BUOY_DELAY = timedelta(minutes=60)
STATION_MAX_AGE = 120
BUOY_MAX_AGE = 180
CLOSURE = "2024-01-18"
TAXI_TAIL = 25


def number(value):
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def schedule_time(day, hhmm):
    value = number(hhmm)
    if value is None or not value.is_integer():
        return None
    hour, minute = divmod(int(value), 100)
    day = datetime.fromisoformat(day)
    if (hour, minute) == (24, 0):
        day += timedelta(days=1)
        hour = 0
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    # An unlabeled local time across a DST transition has no unique UTC instant.
    wall = day.replace(hour=hour, minute=minute)
    first = wall.replace(tzinfo=LOCAL, fold=0)
    second = wall.replace(tzinfo=LOCAL, fold=1)
    return first if first.utcoffset() == second.utcoffset() else None


def timed_rows(rows):
    by_time = dict(rows)
    stamps = sorted(by_time)
    return stamps, [by_time[stamp] for stamp in stamps]


def asof(series, issue, lag, max_age):
    stamps, rows = series
    index = bisect_right(stamps, issue - lag) - 1
    if index < 0:
        return None, None
    age = (issue - stamps[index]).total_seconds() / 60
    return (rows[index], age) if age <= max_age else (None, None)


def station_series(root, year):
    by_station = defaultdict(list)
    with (root / f"asos-{year}.csv").open() as stream:
        for row in csv.DictReader(stream):
            if row.get("station") in STATIONS:
                stamp = datetime.fromisoformat(row["valid"]).replace(tzinfo=UTC)
                by_station[row["station"]].append((stamp, row))
    if any(not by_station[station] for station in STATIONS):
        raise ValueError(f"Missing ASOS station in {year}")
    return {station: timed_rows(items) for station, items in by_station.items()}


def buoy_series(root, year):
    items = []
    for source_year in (year - 1, year):
        with gzip.open(root / f"buoy-{source_year}.gz", "rt") as stream:
            columns = stream.readline().lstrip("#").split()
            if columns[:5] != ["YY", "MM", "DD", "hh", "mm"]:
                raise ValueError(f"Unknown NDBC timestamp columns: {columns[:5]}")
            for line in stream:
                if line.startswith("#"):
                    continue
                fields = line.split()
                if len(fields) != len(columns):
                    continue
                stamp = datetime(*map(int, fields[:5]), tzinfo=UTC)
                if stamp.month in (12, 1, 2, 3, 4):
                    items.append((stamp, dict(zip(columns[5:], fields[5:]))))
    if not items:
        raise ValueError(f"No buoy records for {year}")
    return timed_rows(items)


def station_features(row, age):
    if row is None:
        return [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    ceilings = [number(row[f"skyl{level}"]) for level in range(1, 5)
                if row[f"skyc{level}"] in {"BKN", "OVC", "VV"}]
    heights = [height for height in ceilings if height is not None]
    ceiling_unknown = bool(ceilings and not heights) or not any(
        row[f"skyc{level}"] not in {"", "M"} for level in range(1, 5)
    )
    ceiling = min(heights, default=10000)
    visibility = number(row["vsby"])
    speed = number(row["sknt"])
    direction = number(row["drct"])
    temp, dew = number(row["tmpf"]), number(row["dwpf"])
    is_low_ceiling = bool(heights and ceiling < 3000)
    wind_angle = math.radians(direction or 0)
    return [
        0, age / 120, int(ceiling_unknown), int(is_low_ceiling),
        int(visibility is None), min(visibility if visibility is not None else 10, 10) / 10,
        int(speed is None), min(speed or 0, 45) / 20,
        math.sin(wind_angle) * (speed or 0) / 20,
        math.cos(wind_angle) * (speed or 0) / 20,
        int(temp is None or dew is None),
        0 if temp is None or dew is None else min(max(temp - dew, 0), 35) / 20,
    ]


def buoy_features(row, age):
    if row is None:
        return [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    fields = {key: number(row[key]) for key in ("WDIR", "WSPD", "WVHT", "PRES", "WTMP")}
    direction, wind, wave, pressure, water = fields.values()
    wind_valid = wind is not None and 0 <= wind < 90
    direction_valid = direction is not None and 0 <= direction <= 360
    wave_valid = wave is not None and 0 <= wave < 30
    pressure_valid = pressure is not None and 850 < pressure < 1100
    water_valid = water is not None and -5 < water < 50
    angle = math.radians(direction if direction_valid else 0)
    speed = wind / 15 if wind_valid else 0
    return [
        0, age / 180, int(not wind_valid), int(not direction_valid), speed,
        speed * math.sin(angle) if direction_valid else 0,
        speed * math.cos(angle) if direction_valid else 0,
        int(not wave_valid), wave / 5 if wave_valid else 0,
        int(not pressure_valid), (pressure - 1013) / 20 if pressure_valid else 0,
        int(not water_valid), (water - 12) / 10 if water_valid else 0,
    ]


def cyclic(value, period):
    angle = 2 * math.pi * value / period
    return math.sin(angle), math.cos(angle)


def load_year(root, year):
    stations = station_series(root, year)
    buoy = buoy_series(root, year)
    flights = []
    audit = Counter()
    for month in MONTHS:
        with gzip.open(root / f"bts-{year}-{month:02d}.csv.gz", "rt") as stream:
            for row in csv.DictReader(stream):
                if row["Origin"] != "SFO":
                    continue
                audit["scheduled_departures"] += 1
                local = schedule_time(row["FlightDate"], row["CRSDepTime"])
                if local is None:
                    audit["unusable_schedule"] += 1
                    continue
                flights.append((local.astimezone(UTC), local, row))
    stamps = sorted(stamp for stamp, _, _ in flights)

    data = []
    for scheduled, local, row in flights:
        if row["FlightDate"][5:] in ("01-01", "03-31"):
            audit["edge_day"] += 1
            continue
        if number(row["Cancelled"]) != 0:
            audit["cancelled_or_unknown"] += 1
            continue
        taxi = number(row["TaxiOut"])
        if taxi is None or taxi < 0:
            audit["missing_taxi"] += 1
            continue

        issue = scheduled - ISSUE_LEAD
        # Use scheduled departures, including later cancellations. Never use actual movement times.
        nearby = (bisect_right(stamps, scheduled + timedelta(minutes=30)) -
                  bisect_left(stamps, scheduled - timedelta(minutes=30)) - 1)
        hour = local.hour + local.minute / 60
        carrier = row["Reporting_Airline"]
        schedule = [
            *cyclic(hour, 24), *cyclic(hour, 12), *cyclic(hour, 8),
            *cyclic(local.weekday(), 7), int(local.weekday() >= 5),
            int(local.month == 2), int(local.month == 3), nearby / 30,
            *[int(carrier == name) for name in CARRIERS],
        ]

        conditions = {}
        for station in STATIONS:
            report, age = asof(stations[station], issue, STATION_DELAY, STATION_MAX_AGE)
            audit[f"{station}_matched"] += int(report is not None)
            conditions[station] = station_features(report, age)
        offshore, age = asof(buoy, issue, BUOY_DELAY, BUOY_MAX_AGE)
        audit["buoy_matched"] += int(offshore is not None)
        local_weather = [*conditions["SFO"], nearby / 30 * conditions["SFO"][3]]
        regional = [*conditions["HAF"], *conditions["OAK"], *buoy_features(offshore, age)]
        data.append((row["FlightDate"], scheduled, taxi >= TAXI_TAIL, schedule, local_weather, regional))

    data.sort(key=lambda row: (row[0], row[1]))
    days, _, outcomes, schedule, weather, regional = zip(*data)
    audit["scored"] = len(days)
    return {
        "dates": np.array(days), "y": np.array(outcomes, dtype=float),
        "schedule": np.array(schedule), "weather": np.array(weather),
        "regional": np.array(regional), "audit": dict(audit),
    }
