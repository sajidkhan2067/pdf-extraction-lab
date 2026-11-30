"""Run complete original research PDFs through the current application.

Baseline and improved runs must use the same source and local model digests.
Semantic assertions are separate from native-text overlap diagnostics.
"""

import argparse
import hashlib
import json
import logging
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCES = Path(__file__).with_name("sources.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "results/research_papers/baseline")
    parser.add_argument("--source", action="append")
    args = parser.parse_args()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    from pdf_extractor.models import Options
    from pdf_extractor.service import extract

    records = []
    for source in json.loads(SOURCES.read_text()):
        if source.get("error") or args.source and source["key"] not in args.source:
            continue
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError(f"Original PDF changed: {source['key']}")
        folder = args.output / source["key"]
        print(source["key"], "starting", source["pages"], "original pages", flush=True)
        started = time.perf_counter()
        try:
            result = extract(
                path,
                folder,
                Options(threads=4, batch_pages=8, verify_scans=False, page_number_ocr=False),
                lambda message, done, total, key=source["key"]: print(key, message, flush=True),
                filename=source["key"] + ".pdf",
            )
            entry = {
                "source": source["key"],
                "source_sha256": source["sha256"],
                "pages": len(result.pages),
                "engines": sorted({p.engine for p in result.pages}),
                "summary": result.summary,
                "parser_failures": [
                    f.model_dump(mode="json") for f in result.findings if f.code == "PARSER_FAILED"
                ],
                "status": "completed"
                if all(p.engine == "docling" for p in result.pages)
                else "partial_or_fallback",
            }
        except Exception as error:
            entry = {
                "source": source["key"],
                "status": "failed",
                "error": f"{type(error).__name__}: {error}",
            }
        entry["wall_seconds"] = round(time.perf_counter() - started, 3)
        records.append(entry)
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "execution.json").write_text(json.dumps(records, indent=2) + "\n")
        print(source["key"], entry["status"], entry["wall_seconds"], flush=True)
    if not records or any(r["status"] != "completed" for r in records):
        raise SystemExit("Research extraction incomplete; inspect execution.json")


if __name__ == "__main__":
    main()
