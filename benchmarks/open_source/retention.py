"""Supplementary retention of a meaningful visible watermark on a source page."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .run import DEFAULT_CASES, DEFAULT_OUTPUT, dump
from .score import ENGINES, load_documents


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    cases = json.loads(DEFAULT_CASES.read_text())
    checks = []
    for engine in ENGINES:
        document = load_documents(args.output, cases, engine).get("advanta")
        snippets = []
        for block in document["blocks"] if document else []:
            index = block["text"].lower().find("revoked")
            if index >= 0:
                snippets.append(
                    {
                        "kind": block["kind"],
                        "excerpt": block["text"][max(0, index - 45) : index + 55],
                    }
                )
        checks.append(
            {
                "engine": engine,
                "source": "advanta",
                "physical_page": 21,
                "visible_source_marker": "REVOKED",
                "status": "checked" if document else "untested",
                "present_in_exported_text": bool(snippets) if document else None,
                "observed": snippets,
            }
        )
    dump(
        args.output / "watermark_retention.json",
        {
            "scope": "Word retention on one original source page, not regulatory-status verification",
            "checks": checks,
        },
    )
    print(json.dumps({c["engine"]: c["present_in_exported_text"] for c in checks}))


if __name__ == "__main__":
    main()
