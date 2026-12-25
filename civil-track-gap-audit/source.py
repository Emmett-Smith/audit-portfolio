"""Read selected published flight CSVs without downloading the entire 364 MB ZIP."""
import argparse
import hashlib
import json
import re
import io
import zipfile
from datetime import date
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen

DATA = Path(__file__).resolve().parent / "data"
SPLITS = {"development": (4, 6, 2), "holdout": (10, 12, 3)}
URL = "https://zenodo.org/records/18916312/files/CSV.zip?download=1"
FILE_SIZE = 364138875
BLOCK_SIZE = 512 * 1024


class RangeReader(io.RawIOBase):
    def __init__(self):
        self.offset = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.offset

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_CUR:
            offset += self.offset
        elif whence == io.SEEK_END:
            offset += FILE_SIZE
        if offset < 0:
            raise ValueError("Offset before start of archive")
        self.offset = offset
        return offset

    @lru_cache(maxsize=12)
    def block(self, start):
        stop = min(start + BLOCK_SIZE, FILE_SIZE) - 1
        request = Request(f"{URL}&offset={start}", headers={
            "Range": f"bytes={start}-{stop}", "Accept-Encoding": "identity"
        })
        with urlopen(request, timeout=25) as response:
            if response.status != 206 or response.headers.get("Content-Range") != f"bytes {start}-{stop}/{FILE_SIZE}":
                raise OSError(f"Server did not provide the requested archive range ({start}–{stop})")
            data = response.read()
        if len(data) != stop - start + 1:
            raise OSError("Archive range was truncated")
        return data

    def read(self, size=-1):
        stop = FILE_SIZE if size is None or size < 0 else min(FILE_SIZE, self.offset + size)
        chunks = []
        while self.offset < stop:
            start = self.offset // BLOCK_SIZE * BLOCK_SIZE
            block = self.block(start)
            within = self.offset - start
            count = min(stop - self.offset, len(block) - within)
            chunks.append(block[within:within + count])
            self.offset += count
        return b"".join(chunks)


def selected(names, split):
    first_month, last_month, per_week = SPLITS[split]
    weeks = {}
    for name in sorted(names):
        match = re.search(r"(2025-\d{2}-\d{2})_", name)
        if match is None or not name.lower().endswith(".csv"):
            continue
        flight_date = date.fromisoformat(match.group(1))
        if first_month <= flight_date.month <= last_month:
            week = flight_date.isocalendar().week
            weeks.setdefault(week, []).append(name)
    files = []
    for members in weeks.values():
        for slot in range(min(per_week, len(members))):
            files.append(members[(2 * slot + 1) * len(members) // (2 * min(per_week, len(members)))])
    return files


def fetch():
    DATA.mkdir(exist_ok=True)
    with zipfile.ZipFile(RangeReader()) as archive:
        for split in SPLITS:
            root = DATA / split
            root.mkdir(exist_ok=True)
            manifest_path = root / "manifest.json"
            previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
            manifest = {}
            entries = selected(archive.namelist(), split)
            for index, member in enumerate(entries):
                destination = root / f"flight-{index + 1:03}.csv"
                if destination.exists() and previous.get(destination.name, {}).get("member") == member:
                    contents = destination.read_bytes()
                    if hashlib.sha256(contents).hexdigest() == previous[destination.name]["sha256"]:
                        manifest[destination.name] = previous[destination.name]
                        continue
                contents = archive.read(member)
                destination.write_bytes(contents)
                manifest[destination.name] = {
                    "member": member, "sha256": hashlib.sha256(contents).hexdigest(),
                }
                manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
            print(f"{split}: {len(entries)} archived flights", flush=True)


def describe():
    with zipfile.ZipFile(RangeReader()) as archive:
        files = sorted(entry for entry in archive.namelist() if entry.lower().endswith(".csv"))
        print(len(files))
        print(*files[:5], *files[-5:], sep="\n")
        with archive.open(files[0]) as member:
            print(member.readline().decode().strip())
            print(member.readline().decode().strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--describe", action="store_true")
    args = parser.parse_args()
    describe() if args.describe else fetch()
