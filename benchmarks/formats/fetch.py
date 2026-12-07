"""Fetch pinned original public files; never silently update a changed source."""

import argparse
import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[2]


def sources(manifest=None):
    return json.loads((manifest or Path(__file__).with_name("sources.json")).read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path)
    args = parser.parse_args()
    for entry in sources(args.manifest):
        path = ROOT / entry["path"]
        if path.exists():
            data = path.read_bytes()
        else:
            response = requests.get(entry["url"], timeout=60, stream=True)
            response.raise_for_status()
            chunks, count = [], 0
            for chunk in response.iter_content(65536):
                count += len(chunk)
                if count > 100 * 1024 * 1024:
                    raise ValueError("Public source exceeds 100 MiB")
                chunks.append(chunk)
            data = b"".join(chunks)
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError("Source hash changed: " + entry["key"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(entry["key"], flush=True)


if __name__ == "__main__":
    main()
