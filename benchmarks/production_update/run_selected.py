"""Reproduce fresh structured/optional vision runs on original public sources."""

import argparse
import hashlib
import json
from pathlib import Path

from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]
CASES = [
    ("M004", "darco", [4], True),
    ("M005", "advanta", [21], True),
    ("M011", "philips_config", [42], False),
    ("M014", "lisa_sscp", [4, 5], False),
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--vision", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "results/v040/final")
    args = parser.parse_args()
    manifest = json.loads((ROOT / "results/medtech/sources.json").read_text())
    records = []
    for identifier, key, pages, visual in CASES:
        source = next(s for s in manifest if s["id"] == identifier)
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f"Original source hash mismatch: {identifier}")
        result = extract(
            path,
            args.output / key,
            Options(
                pages=pages,
                verify_scans=False,
                page_number_ocr=False,
                vision_fallback=args.vision and visual,
                vision_max_pages=1,
            ),
            lambda message, done, total, key=key: print(key, message, flush=True),
        )
        records.append(
            {
                "source_id": identifier,
                "source_sha256": source["sha256"],
                "pages": pages,
                "summary": result.summary,
                "visual_candidates": [
                    {"id": c.id, "tables": len(c.tables), "settings": c.settings}
                    for c in result.visual_candidates
                ],
            }
        )
        (ROOT / "results/production_runs.json").write_text(json.dumps(records, indent=2))
        print(key, "complete", flush=True)


if __name__ == "__main__":
    main()
