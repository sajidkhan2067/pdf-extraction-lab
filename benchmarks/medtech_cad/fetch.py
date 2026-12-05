"""Fetch hash-pinned public manufacturer CAD originals and reference drawings."""

import hashlib
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = Path(__file__).with_name("sources.json")


def load_sources():
    return json.loads(SOURCES.read_text())


def verified_path(source):
    path = ROOT / source["path"]
    if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
        raise ValueError("Pinned source changed: " + source["filename"])
    return path


def main():
    sources = load_sources()
    for source in [*sources["dwg"], *sources["reference_pdfs"]]:
        path = ROOT / source["path"]
        if not path.exists():
            with urllib.request.urlopen(source["url"], timeout=60) as response:
                data = response.read(100 * 1024 * 1024 + 1)
            expected_prefix = b"AC10" if path.suffix == ".dwg" else b"%PDF-"
            if len(data) > 100 * 1024 * 1024 or not data.startswith(expected_prefix):
                raise ValueError("Not supported document bytes: " + source["url"])
            if hashlib.sha256(data).hexdigest() != source["sha256"]:
                raise ValueError("Publisher bytes changed: " + source["url"])
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        verified_path(source)
        print(source["filename"], "verified", flush=True)


if __name__ == "__main__":
    main()
