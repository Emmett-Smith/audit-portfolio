"""Download the original public workbooks. The portfolio contains no raw archives."""

import hashlib
import json
from pathlib import Path
import subprocess
from zipfile import is_zipfile

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"


def main():
    sources = json.loads((ROOT / "sources.json").read_text())
    lock = json.loads((ROOT / "source-digests.json").read_text())
    DATA.mkdir(exist_ok=True)
    for name, url in sources.items():
        path = DATA / name
        if not path.exists():
            temporary = path.with_suffix(".part")
            subprocess.run(
                ["curl", "--fail", "--location", "--silent", "--show-error",
                 "--max-time", "120", "--output", str(temporary), url],
                check=True,
            )
            if not is_zipfile(temporary):
                raise ValueError(f"{name}: expected an XLSX archive")
            temporary.replace(path)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        print(f"{name}: {'original snapshot' if digest == lock[name] else 'publisher snapshot has changed'}")


if __name__ == "__main__":
    main()
