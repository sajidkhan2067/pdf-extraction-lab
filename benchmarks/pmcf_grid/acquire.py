"""Fetch the pinned public PDF corpus; changed sources fail verification."""

import argparse
import json
import urllib.request
from pathlib import Path

from benchmarks.research_papers.acquire import MAX_BYTES, verify

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    failures = []
    for source in json.loads(Path(__file__).with_name("sources.json").read_text()):
        path = ROOT / source["path"]
        temporary = path.with_suffix(".download")
        try:
            if not path.exists() and not args.verify_only:
                path.parent.mkdir(parents=True, exist_ok=True)
                request = urllib.request.Request(
                    source["url"], headers={"User-Agent": "PDF-Extraction-Lab/grid-validation"}
                )
                with urllib.request.urlopen(request, timeout=60) as response:
                    with temporary.open("wb") as destination:
                        total = 0
                        while chunk := response.read(1024 * 1024):
                            total += len(chunk)
                            if total > MAX_BYTES:
                                raise ValueError("Public PDF exceeds download budget")
                            destination.write(chunk)
                verify(temporary, source)
                temporary.replace(path)
            verify(path, source)
            print(source["key"], source["pages"], "original pages; SHA verified", flush=True)
        except Exception as error:
            failures.append(source["key"])
            print(source["key"], type(error).__name__, str(error), flush=True)
        finally:
            temporary.unlink(missing_ok=True)
    if failures:
        raise SystemExit("Missing or changed originals: " + ", ".join(failures))


if __name__ == "__main__":
    main()
