"""Stream the three public ESA competition files, with ZIP CRC checks."""
import hashlib
import io
import json
import shutil
import zipfile
from functools import lru_cache
from pathlib import Path
from urllib.request import Request, urlopen

URL = "https://zenodo.org/records/4463683/files/Collision%20Avoidance%20Challenge%20-%20Dataset.zip?download=1"
FILE_SIZE = 221128642
BLOCK_SIZE = 8 * 1024 * 1024
DATA = Path(__file__).resolve().parent / "data"
EXPECTED = {
    "train_data.zip": "68362fe5629cc80f17291f2d73f733bf4e922675e37b91a8ee79afadb46f3edc",
    "test_data.csv": "fc4110e979e7d569cb8aa819d450d29311e799115b2fe5b519b8a18eafa37323",
    "test_data_private.csv": "f623dd155544edad62ad606b821104488403a88f259fd6779eece454202641c9",
}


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

    @lru_cache(maxsize=2)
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


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fetch():
    DATA.mkdir(exist_ok=True)
    manifest_path = DATA / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    with zipfile.ZipFile(RangeReader()) as archive:
        members = {Path(member).name: member for member in archive.namelist()}
        for filename, checksum in EXPECTED.items():
            local = DATA / filename
            if local.is_file() and digest(local) == checksum:
                manifest[filename] = checksum
                continue
            pending = local.with_suffix(".part")
            with archive.open(members[filename]) as source, pending.open("wb") as target:
                shutil.copyfileobj(source, target)
            if digest(pending) != checksum:
                raise ValueError(f"Archive checksum changed for {filename}")
            pending.replace(local)
            manifest[filename] = checksum
            print(filename, checksum, flush=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    fetch()
