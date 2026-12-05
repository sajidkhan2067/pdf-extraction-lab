"""Publish measured comparisons only after source and citation checks pass."""

import argparse
import json
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from pdf_extractor.models import Result

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / "results/granite_validation"


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=RUNS)
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("measured"))
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    def write(name, value):
        (args.output / name).write_text(json.dumps(value, indent=2) + "\n")

    before = read(args.runs / "structure_before/execution.json")
    after = read(args.runs / "structure_after/execution.json")
    indexed = {(r["source"], r["engine"]): r for r in before["runs"]}
    comparison = []
    for current in after["runs"]:
        old = indexed[(current["source"], current["engine"])]
        for run in [old, current]:
            if run["status"] != "completed" or run["citation_contract"]["failures"]:
                raise ValueError("Incomplete conversion or citation-contract failure")
            if run["processed_physical_pages"] != run["pages"]:
                raise ValueError("Selected source-page map changed")
            if not set(run["citation_physical_pages"]) <= set(run["pages"]):
                raise ValueError("Citation refers outside the selected source pages")
        if (
            old["source_sha256"] != current["source_sha256"]
            or old["native_documents"] != current["native_documents"]
        ):
            raise ValueError("Before/after must use identical original sources and native outputs")
        fields = [
            "records",
            "prose_passages",
            "tiny_prose_under_200_chars",
            "median_prose_chars",
            "heading_only_passages",
            "blocked_for_qa",
            "form_headings",
            "checks",
        ]
        comparison.append(
            {
                "source": current["source"],
                "engine": current["engine"],
                "identical_native_predictions": True,
                "before": {k: old[k] for k in fields},
                "after": {k: current[k] for k in fields},
            }
        )
    write("before.json", before)
    write("after.json", after)
    write("comparison.json", {"accuracy_claim": False, "runs": comparison})

    fresh = read(args.runs / "structure_fresh/execution.json")
    facts = []
    for run in fresh["runs"]:
        folder = args.runs / "structure_fresh" / run["source"] / run["engine"]
        result = Result.model_validate_json((folder / "document.json").read_text())
        fact = {
            k: run[k]
            for k in [
                "source",
                "engine",
                "pages",
                "source_url",
                "source_sha256",
                "status",
                "wall_seconds",
            ]
        }
        if fact["status"] != "completed":
            raise ValueError("Fresh inference was incomplete")
        fact["native_documents"] = [d.model_dump(mode="json") for d in result.native_documents]
        if run["engine"] == "granite":
            fact["model"] = result.options["granite_identity"]
            fact["worker_runtime"] = [
                read(p) for p in sorted((folder / "raw").glob("*.granite-runtime.json"))
            ]
        facts.append(fact)
    write(
        "fresh_execution.json",
        {
            "scope": "Fresh inference facts only; final application checks use retained predictions in after.json",
            "runs": facts,
        },
    )

    previous = read(args.runs / "structure_fixes/projection.json")
    for run in previous["runs"]:
        if not (run["physical_source_page_passed"] and run["native_artifacts_verified"]):
            raise ValueError("Previous source identity/page checks failed")
        for stage in ["raw_native_rows", "app_projected_rows"]:
            if any(not row["passed"] for row in run[stage]):
                raise ValueError("Previously checked numeric row changed")
    write("previous_sources_projection.json", previous)

    xml = ET.parse(args.runs / "structure_software_checks.xml").getroot()
    counts = {
        key: sum(int(s.get(key, "0")) for s in xml.iter("testsuite"))
        for key in ["tests", "failures", "errors", "skipped"]
    }
    counts["passed"] = counts["tests"] - counts["failures"] - counts["errors"] - counts["skipped"]
    if counts["failures"] or counts["errors"]:
        raise ValueError("Software checks failed")
    commands = [
        [
            str(ROOT / ".venv/bin/ruff"),
            "check",
            "src",
            "scripts",
            "tests",
            "benchmarks/structure_fixes",
            "benchmarks/granite",
        ],
        ["node", "--check", "src/pdf_extractor/static/app.js"],
        ["git", "diff", "--check"],
    ]
    checks = []
    for command in commands:
        completed = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, check=True)
        checks.append(
            {
                "command": " ".join(command),
                "exit_code": completed.returncode,
                "output": (completed.stdout + completed.stderr).strip(),
            }
        )
    write(
        "software_checks.json",
        {
            "recorded_at_utc": datetime.now(UTC).isoformat(),
            "pytest": counts,
            "skip_reasons": dict(Counter(s.get("message", "") for s in xml.iter("skipped"))),
            "checks": checks,
            "new_granite_inference": "500M, CPU, PMCF plan physical page 6",
            "not_tested": [
                "2B inference",
                "CUDA inference",
                "AWS deployment",
                "complete corpus accuracy",
                "RAG retrieval/answer accuracy",
            ],
        },
    )
    print("Published evidence", counts)


if __name__ == "__main__":
    main()
