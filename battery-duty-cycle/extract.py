"""Reduce the two NASA randomized-usage archives to causal capacity checkpoints."""
import argparse
import csv
import hashlib
import io
import re
import shutil
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
from scipy.io import loadmat

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SOURCE = "https://zenodo.org/records/15277374/files"
ARCHIVES = {
    "full": (
        "2.%20Battery_Uniform_Distribution_Discharge_Room_Temp_DataSet_2Post.zip",
        "18bf47337577e07872919327a6ee994adc59e33fd2901d69c5911c26102837b8",
        {3, 4, 5, 6},
    ),
    "variable": (
        "3.%20Battery_Uniform_Distribution_Variable_Charge_Room_Temp_DataSet_2Post.zip",
        "4e757b8b4e574202c32702000e1002f7a235d1c83a5729cef584ce528f3a4859",
        {1, 2, 7, 8},
    ),
}
FIELDS = (
    "cell", "end_s", "capacity_mah", "charge_ah", "discharge_ah", "discharge_s",
    "high_current_s", "discharge_temp_s", "discharge_temp_valid_s",
)


def file_checksum(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def fetch_archive(name):
    key, checksum, _ = ARCHIVES[name]
    path = DATA / f"{name}.zip"
    if path.is_file() and file_checksum(path) == checksum:
        return path
    temporary = path.with_suffix(".partial")
    with urllib.request.urlopen(f"{SOURCE}/{key}?download=1", timeout=40) as reply:
        with temporary.open("wb") as destination:
            shutil.copyfileobj(reply, destination)
    if file_checksum(temporary) != checksum:
        raise ValueError(f"Pinned checksum mismatch for {name}")
    temporary.replace(path)
    return path


def source_steps(name, path):
    expected = ARCHIVES[name][2]
    with zipfile.ZipFile(path) as archive:
        members = {}
        for member in archive.namelist():
            match = re.fullmatch(r"RW(\d+)\.mat", Path(member).name, re.IGNORECASE)
            if match:
                cell = int(match.group(1))
                if cell in members:
                    raise ValueError(f"Duplicate battery RW{cell} in {name}")
                members[cell] = member
        if set(members) != expected:
            raise ValueError(f"Unexpected cells in {name}: {sorted(members)}")
        for cell in sorted(members):
            contents = io.BytesIO(archive.read(members[cell]))
            data = loadmat(contents, simplify_cells=True)["data"]
            steps = data["step"]
            yield cell, steps


def normalize(label):
    return " ".join(str(label).strip().lower().split())


def classify(step):
    kind = normalize(step["type"])
    description = normalize(step["comment"])
    if description == "reference discharge" and kind in ("d", "discharge"):
        return "reference"
    if "random walk" in description and kind in ("d", "discharge"):
        return "use"
    if "random walk" in description and kind in ("c", "charge"):
        return "recharge"
    return "ignore"


def integrate(step):
    relative = np.atleast_1d(np.asarray(step["relativeTime"], dtype=float))
    absolute = np.atleast_1d(np.asarray(step["time"], dtype=float))
    current = np.atleast_1d(np.asarray(step["current"], dtype=float))
    temperature = np.atleast_1d(np.asarray(step["temperature"], dtype=float))
    if not relative.shape == absolute.shape == current.shape == temperature.shape:
        raise ValueError("Step sampling times, current, and temperature do not align")
    if not all(np.isfinite(values).all() for values in (relative, absolute, current)):
        raise ValueError("Step has non-finite measurements")
    intervals = np.diff(relative)
    if not relative.size or np.any(intervals < 0) or np.any(np.diff(absolute) < 0):
        raise ValueError("Step sample times must increase")
    end = float(absolute[-1])
    durations = intervals
    amps = (np.abs(current[1:]) + np.abs(current[:-1])) / 2
    temperatures = (temperature[1:] + temperature[:-1]) / 2
    valid_samples = (temperature >= -40) & (temperature <= 85)
    valid_intervals = valid_samples[:-1] & valid_samples[1:]
    return (
        end, float(amps @ durations / 3600), float(durations.sum()),
        float(durations[amps >= 2.0].sum()), float(temperatures[valid_intervals] @ durations[valid_intervals]),
        float(durations[valid_intervals].sum()),
    )


def extract_checkpoints(cell, steps):
    totals = dict.fromkeys(FIELDS[3:], 0.0)
    last_end = -1.0
    used_since_checkpoint = True
    checkpoints = []
    counts = Counter()
    for step in steps:
        kind = classify(step)
        counts[kind] += 1
        if kind == "ignore":
            continue
        end, ah, duration, high, temperature, valid_temperature = integrate(step)
        if end < last_end:
            raise ValueError(f"RW{cell} has an out-of-order operational/reference step")
        last_end = end
        if kind == "use":
            totals["discharge_ah"] += ah
            totals["discharge_s"] += duration
            totals["high_current_s"] += high
            totals["discharge_temp_s"] += temperature
            totals["discharge_temp_valid_s"] += valid_temperature
            used_since_checkpoint = True
        elif kind == "recharge":
            totals["charge_ah"] += ah
        elif used_since_checkpoint and ah > 0:
            checkpoints.append({"cell": cell, "end_s": end, "capacity_mah": ah * 1000, **totals})
            used_since_checkpoint = False
    if len(checkpoints) < 5 or not all(counts[key] for key in ("reference", "use", "recharge")):
        raise ValueError(f"RW{cell} could not be parsed: {len(checkpoints)} checkpoints, {counts}")
    return checkpoints


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inspect", choices=list(ARCHIVES), help="List source fields and step labels")
    args = parser.parse_args()
    DATA.mkdir(exist_ok=True)
    if args.inspect:
        for cell, steps in source_steps(args.inspect, fetch_archive(args.inspect)):
            print(f"RW{cell}", list(steps[0]))
            for labels, count in Counter(
                (normalize(step["type"]), normalize(step["comment"])) for step in steps
            ).most_common():
                print(f"  {count:5} {labels}")
            for step in steps[:3]:
                print("  sample", step["relativeTime"][:2], step["relativeTime"][-2:])
            break
        return
    output = DATA / "checkpoints.csv"
    temporary = output.with_suffix(".tmp")
    with temporary.open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        for name in ARCHIVES:
            for cell, steps in source_steps(name, fetch_archive(name)):
                checkpoints = extract_checkpoints(cell, steps)
                writer.writerows(checkpoints)
                print(f"RW{cell}: {len(checkpoints)} reference checkpoints", flush=True)
    temporary.replace(output)


if __name__ == "__main__":
    main()
