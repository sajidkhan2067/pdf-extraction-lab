"""Fetch pinned PaddleOCR-VL model data directly from official Paddle BOS."""

import argparse
import json
from pathlib import Path

from pdf_extractor.model_assets import install, verify


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=Path("models"))
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(
        (Path(__file__).resolve().parents[1] / "config/vision_models_bos.json").read_text()
    )
    for entry in manifest["models"]:
        result = (
            verify(entry, args.directory / entry["directory"])
            if args.verify_only
            else install(entry, args.directory)
        )
        print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
