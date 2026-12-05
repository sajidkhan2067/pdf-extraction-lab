"""Acquire exact public CAD originals, never substitute files with a different hash."""

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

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
                    source["url"], headers={"User-Agent": "PDF-Extraction-Lab/CAD-validation"}
                )
                with urllib.request.urlopen(request, timeout=60) as response:
                    data = response.read(100 * 1024**2 + 1)
                temporary.write_bytes(data)
                if (
                    len(data) > 100 * 1024**2
                    or hashlib.sha256(data).hexdigest() != source["sha256"]
                ):
                    raise ValueError("Changed or oversized CAD source")
                temporary.replace(path)
            if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
                raise ValueError("Pinned CAD source changed")
            print(source["key"], "SHA verified", flush=True)
        except Exception as error:
            failures.append(source["key"])
            print(source["key"], type(error).__name__, str(error), flush=True)
        finally:
            temporary.unlink(missing_ok=True)
    if failures:
        raise SystemExit("Missing or changed originals: " + ", ".join(failures))


if __name__ == "__main__":
    main()
