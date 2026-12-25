"""Download the three public archives without requiring accounts."""
import concurrent.futures
import re
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
GFZ = "https://datapub.gfz.de/download/10.5880.Kp.0001"
NASA = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni"
NOAA = "https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/geomag_forecast/2025"
YEARS = range(2020, 2026)
EXTERNAL_MONTHS = (1, 4, 7, 10)


def fetch(url, path):
    if path.exists():
        return path.read_bytes()
    for attempt in range(2):
        try:
            with urlopen(url, timeout=28) as response:
                contents = response.read()
            break
        except HTTPError as fault:
            if fault.code not in (429, 502, 503) or attempt:
                raise
            time.sleep(5)
    temporary = path.with_suffix(".part")
    temporary.write_bytes(contents)
    temporary.replace(path)
    return contents


def noaa():
    directory = DATA / "noaa"
    directory.mkdir(exist_ok=True)
    fetched = []
    # Include the final two days of each previous month for forecasts extending forward.
    for month in EXTERNAL_MONTHS:
        previous = month - 1 or 12
        year = 2025 if month > 1 else 2024
        for target_year, target_month in ((year, previous), (2025, month)):
            root = NOAA.replace("/2025", f"/{target_year}") + f"/{target_month:02d}"
            index = fetch(f"{root}/", directory / f"index-{target_year}-{target_month:02d}.html").decode()
            names = sorted(set(re.findall(r'href="(\d{8}geomag_forecast\.txt)"', index)))
            if target_month == previous:
                names = names[-2:]
            fetched.extend((f"{root}/{filename}", directory / filename) for filename in names)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as workers:
        list(workers.map(lambda entry: fetch(*entry), fetched))
    print(f"NOAA: {len(fetched)} dated archives", flush=True)


def prepare():
    DATA.mkdir(exist_ok=True)
    for year in YEARS:
        fetch(f"{GFZ}/Kp_nowcast/Kp_now{year}.wdc", DATA / f"now-{year}.wdc")
        fetch(f"{GFZ}/Kp_definitive/Kp_def{year}.wdc", DATA / f"final-{year}.wdc")
        fetch(f"{NASA}/omni2_{year}.dat", DATA / f"omni-{year}.dat")
        print(f"{year}: both Kp editions plus hourly OMNI", flush=True)
    noaa()


if __name__ == "__main__":
    prepare()
