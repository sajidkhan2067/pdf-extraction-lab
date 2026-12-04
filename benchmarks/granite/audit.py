"""Check retained native evidence and citation contracts after Granite replay."""

import argparse
import json
from pathlib import Path

from benchmarks.native_citations.audit import inspect
from pdf_extractor.models import Result

from .run import ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "results/granite_validation/final")
    parser.add_argument(
        "--output", type=Path, default=Path(__file__).parent / "measured/citation_audit.json"
    )
    args = parser.parse_args()
    projection = json.loads((args.runs / "projection.json").read_text())
    report = {
        "scope": "Native pointer, immutable-artifact, citation-range and invented-ID checks; not independent transcription or answer correctness",
        "accuracy_claim": False,
        "runs": [],
    }
    for run in projection["runs"]:
        folder = args.runs / run["case"] / run["engine"]
        result = Result.model_validate_json((folder / "document.json").read_text())
        if result.sha256 != run["source_sha256"]:
            raise ValueError("Replay source identity mismatch")
        entry = {"case": run["case"], "engine": run["engine"], **inspect(result, folder)}
        report["runs"].append(entry)
        print(entry["case"], entry["engine"], "failures", len(entry["failures"]), flush=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    if not report["runs"] or any(r["failures"] for r in report["runs"]):
        raise SystemExit("Citation contract checks failed; inspect the audit")


if __name__ == "__main__":
    main()
