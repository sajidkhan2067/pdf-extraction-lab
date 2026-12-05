"""Fresh inference on pinned public originals; never count parser fallback as success."""

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from pdf_extractor import retrieval
from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--engine", choices=["docling", "granite"])
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Fresh inference requires a new directory")
    args.output.mkdir(parents=True)
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    sources = {
        s["key"]: s for s in json.loads(Path(__file__).with_name("sources.json").read_text())
    }
    report = {
        "scope": "Fresh local inference facts; selected pages, not full-document accuracy",
        "application_version": retrieval.EXPORTER_VERSION,
        "runs": [],
    }
    for case in json.loads(Path(__file__).with_name("cases.json").read_text()):
        source = sources[case["source"]]
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Original PDF changed")
        for engine in case["engines"]:
            if args.engine and args.engine != engine:
                continue
            output = args.output / case["source"] / engine
            start = time.perf_counter()
            entry = {
                "source": case["source"],
                "source_url": source["url"],
                "source_sha256": source["sha256"],
                "pages": case["pages"],
                "engine": engine,
            }
            print(case["source"], engine, "starting", flush=True)
            try:
                result = extract(
                    path,
                    output,
                    Options(
                        engine=engine,
                        pages=case["pages"],
                        threads=4,
                        batch_pages=1,
                        batch_timeout_seconds=1200,
                        verify_scans=False,
                        page_number_ocr=False,
                        granite_max_new_tokens=8192,
                    ),
                    lambda m, d, t: print(m, flush=True),
                )
                entry["status"] = (
                    "completed"
                    if all(p.engine == engine for p in result.pages if p.page in case["pages"])
                    else "fallback_or_failure"
                )
                entry["native_documents"] = [
                    d.model_dump(mode="json") for d in result.native_documents
                ]
                if engine == "granite":
                    entry["model"] = result.options["granite_identity"]
            except Exception as error:
                entry.update(status="failed", error=f"{type(error).__name__}: {error}")
            entry["wall_seconds"] = round(time.perf_counter() - start, 3)
            report["runs"].append(entry)
            (args.output / "execution.json").write_text(json.dumps(report, indent=2) + "\n")
            print(entry["source"], engine, entry["status"], entry["wall_seconds"], flush=True)
    if any(r["status"] != "completed" for r in report["runs"]):
        raise SystemExit("Some conversions failed or fell back; inspect execution.json")


if __name__ == "__main__":
    main()
