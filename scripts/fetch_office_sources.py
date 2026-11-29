"""Fetch original public DOC/DOCX sources, rejecting changed content hashes."""

import hashlib
import json
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]


def main():
    for entry in json.loads((ROOT / "results/office_sources.json").read_text()):
        path = ROOT / entry["path"]
        if path.exists():
            data = path.read_bytes()
        else:
            response = requests.get(entry["url"], timeout=60)
            response.raise_for_status()
            data = response.content
        if hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Source hash changed: {entry['url']}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        print(path.name)


if __name__ == "__main__":
    main()
