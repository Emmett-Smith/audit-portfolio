"""Fetch dated NIFC polygons, 2016 LANDFIRE, elevation and archived wind."""
import io
import json
import math
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
from PIL import Image
from shapely.geometry import shape

DATA = Path(__file__).resolve().parent / "data"
BASE = "https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services"
FUEL = "https://lfps.usgs.gov/arcgis/rest/services/Landfire_LF2016/LF2016_FBFM40_CONUS/ImageServer/exportImage"
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/request/asos.py"
ELEVATION = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium"
HALF_WORLD = 20037508.342789244
STEP = 300
CASES = {
    "cameron": ("FireProgression/0", "date_prog", "KFNL", (2020, 8, 11), (2020, 12, 3), "America/Denver"),
    "cedar": ("2022_Cedar_Creek_Fire_Progression/2", "PROG_DATETIME", "KEUG", (2022, 8, 1), (2022, 10, 21), "America/Los_Angeles"),
    "south": ("2025_SouthRim_COBCP000068_Progression/0", "PROG_DATETIME", "KMTJ", (2025, 7, 8), (2025, 7, 21), "America/Denver"),
}


def fetch(url, path, params=None):
    if path.exists():
        return path.read_bytes()
    if params:
        url += "?" + urlencode(params, doseq=True)
    for attempt in range(2):
        try:
            with urlopen(url, timeout=32) as response:
                payload = response.read()
            break
        except HTTPError as failure:
            if failure.code not in {429, 502, 503} or attempt:
                raise
            time.sleep(6)
    temp = path.with_suffix(path.suffix + ".part")
    temp.write_bytes(payload)
    temp.replace(path)
    return payload


def geometries(case):
    segment, date, _, _, _, _ = CASES[case]
    service, layer = segment.split("/")
    response = json.loads(fetch(f"{BASE}/{service}/FeatureServer/{layer}/query", DATA / case / "dated-progression.json", {
        "f": "geojson", "where": "1=1", "outFields": date if case == "cameron" else f"{date},PROG_DATE",
        "returnGeometry": "true", "outSR": 3857, "maxAllowableOffset": 30,
    }))
    features = response.get("features")
    if not features:
        raise ValueError(f"No dated fire features for {case}: {response.get('error')}")
    coordinates = np.array([shape(feature["geometry"]).bounds for feature in features if feature["geometry"]])
    if np.max(np.abs(coordinates)) < 1e5:
        raise ValueError(f"Expected Web Mercator meters for {case}")
    low = np.floor(coordinates[:, :2].min(axis=0) / STEP) * STEP - 9000
    high = np.ceil(coordinates[:, 2:].max(axis=0) / STEP) * STEP + 9000
    bounds = [*low, *high]
    (DATA / case / "grid.json").write_text(json.dumps(bounds) + "\n")
    return bounds


def grid(bounds):
    west, south, east, north = bounds
    x = np.arange(west + STEP / 2, east, STEP)
    y = np.arange(north - STEP / 2, south, -STEP)
    return np.meshgrid(x, y)


def read_elevation(case, x, y):
    """Nearest source pixels in a public AWS Terrarium terrain tile pyramid."""
    zoom = 9
    pixels = 256 * 2 ** zoom
    px = ((x + HALF_WORLD) / (2 * HALF_WORLD) * pixels).astype(int)
    py = ((HALF_WORLD - y) / (2 * HALF_WORLD) * pixels).astype(int)
    tile_x, tile_y = px // 256, py // 256
    result = np.zeros(x.shape, dtype=np.float32)
    pairs = set(zip(tile_x.ravel(), tile_y.ravel()))
    for column, row in sorted(pairs):
        path = DATA / case / f"dem-{column}-{row}.png"
        contents = fetch(f"{ELEVATION}/{zoom}/{column}/{row}.png", path)
        source = np.asarray(Image.open(io.BytesIO(contents)).convert("RGB"), dtype=np.float32)
        cells = (tile_x == column) & (tile_y == row)
        channels = source[py[cells] % 256, px[cells] % 256]
        result[cells] = channels[:, 0] * 256 + channels[:, 1] + channels[:, 2] / 256 - 32768
    return result


def read_fuel(case, bounds, dimensions):
    payload = fetch(FUEL, DATA / case / "fuel.tiff", {
        "bbox": ",".join(str(int(value)) for value in bounds), "bboxSR": 3857, "imageSR": 3857,
        "format": "tiff", "f": "image", "size": f"{dimensions[1]},{dimensions[0]}",
        "interpolation": "RSP_NearestNeighbor", "adjustAspectRatio": "false",
    })
    fuel = np.asarray(Image.open(io.BytesIO(payload)))
    if fuel.shape != dimensions:
        raise ValueError(f"Incorrect fuel grid shape {fuel.shape} for {case}")
    return fuel


def fetch_wind(case):
    _, _, station, start, finish, _ = CASES[case]
    payload = fetch(IEM, DATA / case / "wind.csv", {
        "station": station, "data": ["drct", "sknt"],
        **dict(zip(("year1", "month1", "day1", "year2", "month2", "day2"), (*start, *finish))),
        "tz": "Etc/UTC", "format": "onlycomma", "missing": "empty", "report_type": [3, 4],
    })
    if not payload.startswith(b"station,valid,drct,sknt"):
        raise ValueError(f"Unexpected weather format for {case}")


def prepare():
    for case in CASES:
        (DATA / case).mkdir(parents=True, exist_ok=True)
        bounds = geometries(case)
        x, y = grid(bounds)
        elevation = read_elevation(case, x, y)
        fuel = read_fuel(case, bounds, x.shape)
        fetch_wind(case)
        np.savez_compressed(DATA / case / "landscape.npz", elevation=elevation, fuel=fuel, bounds=bounds)
        print(f"{case}: terrain and fuel {elevation.shape}, wind recorded", flush=True)


if __name__ == "__main__":
    prepare()
