"""Download pinned official models once during setup or container image creation."""

import argparse
import json
import os
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, default=Path("models"))
    args = parser.parse_args()
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    from huggingface_hub import snapshot_download

    entries = json.loads(
        (Path(__file__).resolve().parents[1] / "config/vision_models.json").read_text()
    )
    args.directory.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        destination = args.directory / entry["directory"]
        snapshot_download(
            entry["repo_id"],
            revision=entry["revision"],
            local_dir=destination,
            ignore_patterns=["*.pdparams", "*.bin", "*.py", "*.pdf", "*.jpg", "*.png", "*.jpeg"],
        )
        (destination / "pdf_lab_revision.json").write_text(json.dumps(entry, indent=2))
        print(destination.resolve())


if __name__ == "__main__":
    main()
