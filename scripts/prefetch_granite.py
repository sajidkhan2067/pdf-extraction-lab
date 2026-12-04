"""Explicitly fetch a pinned public Granite checkpoint before offline extraction."""

import argparse
import json
import re
from pathlib import Path

from pdf_extractor.granite import MODELS, configuration
from pdf_extractor.models import Options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=list(MODELS), required=True)
    parser.add_argument(
        "--revision", required=True, help="Full 40-character Hugging Face commit SHA"
    )
    parser.add_argument("--output-root", type=Path, default=Path("models/granite"))
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.revision):
        parser.error("Supply an immutable full commit SHA, not main or a tag")
    from huggingface_hub import snapshot_download

    repo = MODELS[args.model]
    destination = args.output_root / repo.replace("/", "--")
    snapshot_download(
        repo_id=repo,
        revision=args.revision,
        local_dir=destination,
        allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.jinja", "LICENSE*"],
    )
    (destination / "source_revision.json").write_text(
        json.dumps(
            {
                "repo_id": repo,
                "revision": args.revision,
                "notice": "Public-source provenance, not company approval or a signature",
            },
            indent=2,
        )
        + "\n"
    )
    import os

    os.environ["PDF_LAB_GRANITE_MODELS_PATH"] = str(args.output_root)
    identity = configuration(Options(granite_model=args.model))
    print(json.dumps({"directory": str(destination), "model_sha256": identity["model_sha256"]}))


if __name__ == "__main__":
    main()
