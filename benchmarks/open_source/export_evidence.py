"""Export compact, reviewable evidence without committing PDFs or model weights."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from .run import DEFAULT_CASES, DEFAULT_OUTPUT, dump
from .score import ENGINES


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--destination", type=Path, default=Path(__file__).with_name("results"))
    args = parser.parse_args()
    cases = json.loads(DEFAULT_CASES.read_text())
    records = []
    for engine in ENGINES:
        directory = {
            "mineru_standard": "mineru_standard/mineru",
            "marker_balanced": "marker_balanced/marker",
            "marker_vlm": "marker_vlm/marker",
        }.get(engine, engine)
        for source in cases["sources"]:
            if engine == "baseline":
                records.append(
                    {
                        "engine": engine,
                        "source": source["key"],
                        "physical_pages": source["selected_pages"],
                        "status": "retained_output",
                        "wall_seconds": None,
                        "context": "Prior document run may include more pages",
                    }
                )
                continue
            folder = args.output / directory / source["key"]
            path = folder / "execution.json"
            if not path.exists():
                records.append(
                    {
                        "engine": engine,
                        "source": source["key"],
                        "status": "not_run",
                        "physical_pages": source["selected_pages"],
                    }
                )
                continue
            execution = json.loads(path.read_text())
            worker = folder / "execution_process.json"
            process = json.loads(worker.read_text()) if worker.exists() else {}
            if directory.endswith("mineru"):
                raw_paths = list(folder.glob("output.zip"))
            elif directory.endswith("marker"):
                raw_paths = list((folder / "output").glob("*/*.json"))
            else:
                raw_paths = list(folder.glob("page_*/*.json"))
                raw_paths.extend(folder.glob("restructured/page_*/*.json"))
            records.append(
                {
                    "engine": engine,
                    "source": source["key"],
                    "source_sha256": source["sha256"],
                    "physical_pages": source["selected_pages"],
                    "status": execution["status"],
                    "wall_seconds": execution.get("wall_seconds"),
                    "timing_scope": execution.get(
                        "timing_scope", "Extraction and restructure; initialization excluded"
                    ),
                    "initialization_seconds": execution.get("initialization_seconds"),
                    "worker_process_wall_seconds": process.get("wall_seconds"),
                    "returncode": execution.get("returncode", process.get("returncode")),
                    "restructure_status": execution.get("restructure_status"),
                    "recognition_engine": execution.get("recognition_engine"),
                    "recognition_dtype": execution.get("recognition_dtype"),
                    "raw_output_sha256": {str(p.relative_to(folder)): sha256(p) for p in raw_paths},
                    "per_page_times": execution.get("pages"),
                }
            )
    dump(
        args.destination / "execution_summary.json",
        {
            "scope": "Purposive regression, original public PDFs only, local inference",
            "speed_ranking": False,
            "timing_limits": "Some candidate runs overlapped; downloads and imports may be included",
            "baseline_timing": "Retained output, not a fresh timed run",
            "records": records,
        },
    )
    for filename in ["selected_checks.json", "row_coverage.json", "watermark_retention.json"]:
        dump(args.destination / filename, json.loads((args.output / filename).read_text()))
    print(f"Exported {len(records)} execution records to {args.destination}")


if __name__ == "__main__":
    main()
