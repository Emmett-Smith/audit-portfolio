"""Download public CAISO reports and archived point-in-time weather inputs."""
import io
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

DATA = Path(__file__).resolve().parent / "data"
OASIS = "https://oasis.caiso.com/oasisapi/SingleZip"
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
HUBS = ("TH_NP15_GEN-APND", "TH_SP15_GEN-APND", "TH_ZP26_GEN-APND")
STATIONS = dict(zip(HUBS, ("KSMF", "KBUR", "KFAT")))
MONTHS = (5, 6, 7, 8)
YEARS = (2024, 2025)
REPORTS = {
    "day": ("PRC_LMP", 12, "DAM"),
    "real": ("PRC_INTVL_LMP", 3, "RTM"),
    "load": ("SLD_FCST", 1, "DAM"),
}


last_oasis_request = 0.0


def get(url, params):
    global last_oasis_request
    for attempt in range(2):
        if url == OASIS:
            delay = 5.5 - (time.monotonic() - last_oasis_request)
            if delay > 0:
                time.sleep(delay)
            last_oasis_request = time.monotonic()
        try:
            with urlopen(url + "?" + urlencode(params, doseq=True), timeout=55) as response:
                return response.read()
        except HTTPError as error:
            if error.code not in (429, 502, 503, 504) or attempt:
                raise
            time.sleep(15)
    raise RuntimeError("No response from archive")


def write(path, contents):
    path.with_suffix(".part").write_bytes(contents)
    path.with_suffix(".part").replace(path)


def market(year, month, name):
    path = DATA / f"{year}-{month:02d}-{name}.zip"
    if path.exists():
        return
    query, version, classification = REPORTS[name]
    first = datetime(year, month, 1)
    next_month = datetime(year, month + 1, 1)
    days = 3 if name == "real" else 21
    pieces = DATA / "pieces"
    pieces.mkdir(exist_ok=True)
    chunk_paths = []

    def obtain(begin, finish):
        item = pieces / f"{name}-{begin:%Y%m%d}-{finish:%Y%m%d}.zip"
        if item.exists():
            chunk_paths.append(item)
            return
        request = {
            "queryname": query, "version": version, "market_run_id": classification,
            "startdatetime": begin.strftime("%Y%m%dT%H:%M-0000"),
            "enddatetime": finish.strftime("%Y%m%dT%H:%M-0000"), "resultformat": 6,
        }
        if name != "load":
            request["node"] = ",".join(HUBS)
        try:
            contents = get(OASIS, request)
            with zipfile.ZipFile(io.BytesIO(contents)) as archive:
                files = [entry for entry in archive.namelist() if entry.endswith(".csv")]
            if not files:
                raise ValueError(f"CAISO returned no CSV for {query} starting {begin.date()}")
        except (TimeoutError, ValueError):
            length = (finish - begin).days
            if length <= 1:
                raise
            middle = begin + timedelta(days=length // 2)
            obtain(begin, middle)
            obtain(middle, finish)
            return
        write(item, contents)
        chunk_paths.append(item)

    while first < next_month:
        end = min(next_month, first + timedelta(days=days))
        obtain(first, end)
        first = end
    temporary = path.with_suffix(".part")
    with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as monthly:
        for chunk in chunk_paths:
            with zipfile.ZipFile(chunk) as archive:
                for member in archive.namelist():
                    if member.endswith(".csv"):
                        monthly.writestr(f"{chunk.stem}-{member}", archive.read(member))
    temporary.replace(path)
    print(path.name, path.stat().st_size, flush=True)


def weather(year, station):
    path = DATA / f"{year}-{station}.csv"
    if path.exists():
        return
    contents = get(IEM, {
        "station": station, "data": ["tmpc", "sknt"], "year1": year, "month1": 4, "day1": 30,
        "year2": year, "month2": 9, "day2": 1, "tz": "Etc/UTC",
        "format": "onlycomma", "missing": "empty", "report_type": [3, 4],
    })
    if not contents.startswith(b"station,valid,tmpc,sknt"):
        raise ValueError(f"Unexpected weather format for {station}")
    write(path, contents)
    print(path.name, len(contents), flush=True)


def prepare():
    DATA.mkdir(exist_ok=True)
    for year in YEARS:
        for month in MONTHS:
            for name in REPORTS:
                market(year, month, name)
        for station in STATIONS.values():
            weather(year, station)


if __name__ == "__main__":
    prepare()
