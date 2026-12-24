"""Download public sources and cache only the fields used by the benchmark."""

import argparse
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
from urllib.parse import urlencode
import zipfile

YEARS = (2022, 2023, 2024)
MONTHS = (1, 2, 3)
BTS = ("https://transtats.bts.gov/PREZIP/"
       "On_Time_Reporting_Carrier_On_Time_Performance_1987_present_{year}_{month}.zip")
ASOS = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
BUOY = "https://www.ndbc.noaa.gov/data/historical/stdmet/46026h{year}.txt.gz"
FLIGHT_FIELDS = (
    "FlightDate", "Reporting_Airline", "Origin", "Dest", "CRSDepTime",
    "CRSArrTime", "DepTime", "Cancelled", "TaxiOut",
)
WEATHER_FIELDS = ("drct", "sknt", "vsby", "skyc1", "skyl1", "skyc2", "skyl2",
                  "skyc3", "skyl3", "skyc4", "skyl4", "tmpf", "dwpf", "metar")


def download(url, path):
    subprocess.run(
        ["curl", "--fail", "--silent", "--show-error", "--location",
         "--retry", "2", "--max-time", "120", "--output", str(path), url],
        check=True,
    )


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def save_source(url, dest, transform=None):
    meta = dest.with_name(dest.name + ".json")
    if dest.exists() and meta.exists():
        metadata = json.loads(meta.read_text())
        if metadata["url"] == url and metadata["cache_sha256"] == sha256(dest):
            return metadata
    with tempfile.TemporaryDirectory(prefix="ingest-", dir=dest.parent) as directory:
        tmp = Path(directory)
        raw, ready = tmp / "raw", tmp / "ready"
        download(url, raw)
        if transform is None:
            raw.replace(ready)
            raw_hash = sha256(ready)
        else:
            raw_hash = sha256(raw)
            transform(raw, ready)
        metadata = {"url": url, "source_sha256": raw_hash, "cache_sha256": sha256(ready)}
        ready.replace(dest)
        (tmp / "meta").write_text(json.dumps(metadata, indent=2) + "\n")
        (tmp / "meta").replace(meta)
    return metadata


def extract_flights(raw, output):
    with zipfile.ZipFile(raw) as archive:
        files = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if len(files) != 1:
            raise ValueError(f"Expected one flight CSV, got {files}")
        with (
            archive.open(files[0]) as stream,
            gzip.open(output, "wt", encoding="utf-8", newline="") as compact,
        ):
            reader = csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig", newline=""))
            missing = set(FLIGHT_FIELDS) - set(reader.fieldnames or ())
            if missing:
                raise ValueError(f"Missing BTS columns: {sorted(missing)}")
            writer = csv.DictWriter(compact, fieldnames=FLIGHT_FIELDS)
            writer.writeheader()
            count = 0
            for row in reader:
                if row["Origin"] == "SFO" or row["Dest"] == "SFO":
                    writer.writerow({key: row[key] for key in FLIGHT_FIELDS})
                    count += 1
            if count < 3000:
                raise ValueError(f"Unexpectedly few SFO movements: {count}")


def weather_url(year):
    fields = [
        *[("station", station) for station in ("SFO", "OAK", "HAF")],
        *[("data", name) for name in WEATHER_FIELDS],
        ("year1", year - 1), ("month1", 12), ("day1", 30),
        ("year2", year), ("month2", 4), ("day2", 2),
        ("tz", "Etc/UTC"), ("format", "onlycomma"), ("missing", "M"),
        ("latlon", "no"), ("elev", "no"), ("direct", "no"),
        ("report_type", 3), ("report_type", 4),
    ]
    return f"{ASOS}?{urlencode(fields)}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", default=Path("data"), type=Path)
    args = parser.parse_args()
    root = args.data_dir
    root.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for year in YEARS:
        sources = [
            (f"asos-{year}.csv", weather_url(year), None),
            (f"buoy-{year}.gz", BUOY.format(year=year), None),
            (f"buoy-{year - 1}.gz", BUOY.format(year=year - 1), None),
            *[(f"bts-{year}-{month:02d}.csv.gz", BTS.format(year=year, month=month),
               extract_flights) for month in MONTHS],
        ]
        for name, url, transform in sources:
            if name not in manifest:
                print(name, flush=True)
                manifest[name] = save_source(url, root / name, transform)
    (root / "inputs.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
