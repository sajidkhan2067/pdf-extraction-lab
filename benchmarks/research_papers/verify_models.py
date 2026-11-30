"""Verify tested local model-data bytes without accessing a model service."""

import argparse
import hashlib
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=os.environ.get("DOCLING_ARTIFACTS_PATH"))
    parser.add_argument("--include-formula", action="store_true")
    args = parser.parse_args()
    if not args.directory:
        parser.error("Supply --directory or DOCLING_ARTIFACTS_PATH")
    manifest = json.loads(Path(__file__).with_name("environment.json").read_text())
    checked = 0
    for entry in manifest["files"]:
        relative = entry["path"]
        if "-onnx/" in relative or "/fast/" in relative:
            continue
        if "--CodeFormulaV2/" in relative and not args.include_formula:
            continue
        path = args.directory / relative
        if not path.is_file():
            raise SystemExit(f"Missing tested model data: {relative}")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != entry["sha256"]:
            raise SystemExit(f"Model data differs from the tested bundle: {relative}")
        checked += 1
    print(checked, "local model-data files match the tested digests; no download performed")


if __name__ == "__main__":
    main()
