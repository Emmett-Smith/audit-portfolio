"""Fetch an immutable copy of public per-snapshot IMS features."""
import hashlib
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent
SOURCE = (
    "https://raw.githubusercontent.com/bhavjeetsinghh/"
    "ims-bearing-label-free-early-warning/8185a76c9044b4af3182510b06d0a9194ee92b18"
)
DIGESTS = {
    1: "97d53d3b62890966d353e6df1d1031338efd503ff7b0709c1110abb3664c37b7",
    2: "6c7193382a114eed17f8dbba019422e083ef9e35a6a68767e68a64d8909d34f5",
    3: "e8665ed23b8cbc5063d0160e770a5523900367e738800a08fe18db577c90c2f3",
}


def data_path(run):
    return ROOT / "data" / f"test{run}_features.csv"


def digest(contents):
    return hashlib.sha256(contents).hexdigest()


def fetch():
    (ROOT / "data").mkdir(exist_ok=True)
    for run, expected in DIGESTS.items():
        destination = data_path(run)
        if destination.exists() and digest(destination.read_bytes()) == expected:
            continue
        with urlopen(f"{SOURCE}/data/{destination.name}", timeout=30) as response:
            contents = response.read()
        if digest(contents) != expected:
            raise ValueError(f"Unexpected SHA-256 for run {run}")
        temporary = destination.with_suffix(".tmp")
        temporary.write_bytes(contents)
        temporary.replace(destination)
    with urlopen(f"{SOURCE}/LICENSE", timeout=30) as response:
        (ROOT / "data" / "UPSTREAM-LICENSE.txt").write_bytes(response.read())


if __name__ == "__main__":
    fetch()
