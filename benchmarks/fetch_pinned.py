"""Download original public benchmark files without silently replacing changed bytes."""

import argparse
import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 100 * 1024 * 1024


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    for source in json.loads(args.manifest.read_text()):
        target = ROOT / source["path"]
        if target.exists():
            data = target.read_bytes()
        else:
            with requests.get(source["url"], stream=True, timeout=60) as response:
                response.raise_for_status()
                chunks, count = [], 0
                for chunk in response.iter_content(65536):
                    count += len(chunk)
                    if count > MAX_BYTES:
                        raise ValueError("Public input exceeds the download budget")
                    chunks.append(chunk)
                data = b"".join(chunks)
        if hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError("Original source hash changed: " + source["key"])
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        print(source["key"], flush=True)


if __name__ == "__main__":
    main()
