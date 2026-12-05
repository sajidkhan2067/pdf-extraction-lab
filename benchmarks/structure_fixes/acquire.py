"""Explicitly download the two pinned original public regression documents."""

import hashlib
import json
from pathlib import Path

import httpx
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]


def main():
    for source in json.loads(Path(__file__).with_name("sources.json").read_text()):
        path = ROOT / source["path"]
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]:
            print(source["key"], "existing original verified")
            continue
        response = httpx.get(source["url"], follow_redirects=True, timeout=55)
        response.raise_for_status()
        data = response.content
        if not data.startswith(b"%PDF-") or hashlib.sha256(data).hexdigest() != source["sha256"]:
            raise ValueError("Source changed; do not silently replace the pinned original")
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".download")
        temporary.write_bytes(data)
        if len(PdfReader(temporary).pages) != source["pages"]:
            raise ValueError("Source page count mismatch")
        temporary.replace(path)
        print(source["key"], "downloaded original verified")


if __name__ == "__main__":
    main()
