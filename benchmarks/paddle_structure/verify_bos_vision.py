"""Fresh production-worker inference from BOS files on two original PDF pages."""

from __future__ import annotations

import argparse
import json
import runpy
import subprocess
import sys
import time
from pathlib import Path

from benchmarks.open_source.run import ROOT, dump, execute, verify_source

from .run import DEFAULT_CASES, environment, install_network_guard


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--models", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "results/bos_vision_verification")
    parser.add_argument("--request", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.request:
        request = json.loads(args.request.read_text())
        attempts: list[dict] = []
        install_network_guard(attempts)
        worker = ROOT / "src/pdf_extractor/vision_worker.py"
        sys.argv = [str(worker), str(args.request)]
        try:
            runpy.run_path(str(worker), run_name="__main__")
        finally:
            dump(Path(request["output"]) / "network_guard.json", {"attempts": attempts})
        return
    if not args.python or not args.models:
        parser.error("--python and --models are required")
    import pypdfium2 as pdfium

    from benchmarks.open_source import normalize
    from benchmarks.open_source.score import evaluate
    from pdf_extractor.model_assets import verify

    args.output, args.models = args.output.resolve(), args.models.resolve()
    manifest = json.loads((ROOT / "config/vision_models_bos.json").read_text())
    for entry in manifest["models"]:
        verify(entry, args.models / entry["directory"])
    source_cases = json.loads(DEFAULT_CASES.read_text())["sources"]
    assertions = json.loads((ROOT / "benchmarks/open_source/checks.json").read_text())["checks"]
    records, checks = [], []
    for key, physical in [("darco", 4), ("advanta", 21)]:
        source = next(s for s in source_cases if s["key"] == key)
        original = verify_source(source)
        folder = args.output / key
        page_dir = folder / f"page_{physical}"
        page_dir.mkdir(parents=True, exist_ok=True)
        image_path = folder / f"source_page_{physical}.png"
        with pdfium.PdfDocument(original) as document:
            page = document[physical - 1]
            bitmap = page.render(scale=200 / 72)
            bitmap.to_pil().save(image_path)
            bitmap.close()
            page.close()
        request_path = folder / "request.json"
        dump(
            request_path,
            {
                "image": str(image_path),
                "output": str(page_dir),
                "layout_model": str(args.models / "PP-DocLayoutV3"),
                "vision_model": str(args.models / "PaddleOCR-VL-1.6"),
                "max_new_tokens": 8192,
            },
        )
        started = time.perf_counter()
        record = {
            "source_key": key,
            "source_url": source["url"],
            "source_sha256": source["sha256"],
            "physical_pages_1_based": [physical],
            "engine": "Existing production PaddleOCR-VL 1.6 worker, BOS model files",
            "model_archives": {e["directory"]: e["archive_sha256"] for e in manifest["models"]},
            "status": "running",
        }
        dump(folder / "execution.json", record)
        command = [
            str(args.python.expanduser().absolute()),
            "-u",
            "-m",
            "benchmarks.paddle_structure.verify_bos_vision",
            "--request",
            str(request_path),
        ]
        try:
            with (folder / "execution.log").open("w") as log:
                code = execute(command, log, environment(), 600)
            record["status"] = "completed" if code == 0 else "failed"
        except subprocess.TimeoutExpired:
            record["status"] = "timeout"
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
        # Keep instrumentation outside the normalizer's page-JSON input set.
        guard = page_dir / "network_guard.json"
        if guard.exists():
            record["network_attempts"] = json.loads(guard.read_text())["attempts"]
            guard.rename(folder / "network_guard.json")
        dump(folder / "execution.json", record)
        records.append(record)
        document = normalize.paddle(folder) if record["status"] == "completed" else None
        if document is not None:
            dump(folder / "normalized.json", document)
        for check in assertions:
            if check["source"] != key or check.get("page") != physical:
                continue
            if document is None:
                status, observed = "untested", None
            else:
                passed, observed = evaluate(document, check)
                status = "pass" if passed else "fail"
            checks.append({**check, "status": status, "observed": observed})
        print(key, record["status"], record["wall_seconds"], flush=True)
        dump(args.output / "evaluation.json", {"records": records, "checks": checks})
    totals = {
        state: sum(c["status"] == state for c in checks) for state in ["pass", "fail", "untested"]
    }
    dump(
        args.output / "evaluation.json",
        {
            "scope": "Two source pages, 14 selected assertions; not whole-document accuracy",
            "records": records,
            "checks": checks,
            "totals": totals,
        },
    )
    print(totals, flush=True)


if __name__ == "__main__":
    main()
