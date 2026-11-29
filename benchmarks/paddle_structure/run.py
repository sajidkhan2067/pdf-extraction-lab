"""Run bounded, isolated PP-StructureV3 jobs with local BOS model directories.

Uses the unchanged public-source PDFs and physical pages from the existing
comparison. No generated documents, hosted OCR or model-hub downloads are used.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import resource
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from benchmarks.open_source.run import ROOT, dump, execute, verify_source

DEFAULT_OUTPUT = ROOT / "results/paddle_structure"
DEFAULT_CASES = Path(__file__).with_name("cases.json")


def environment() -> dict[str, str]:
    return {
        **os.environ,
        "HF_HUB_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK": "True",
        "PADDLE_PDX_MODEL_SOURCE": "BOS",
        "OMP_NUM_THREADS": "4",
        "MKL_NUM_THREADS": "4",
        "OPENBLAS_NUM_THREADS": "4",
    }


def install_network_guard(attempts: list) -> None:
    """Block Python TCP/UDP inference connections, recording any attempt.

    This is an instrumented Python guard, not an OS/container egress firewall.
    Production deployment must enforce network policy outside Python as well.
    """
    original_connect = socket.socket.connect
    original_connect_ex = socket.socket.connect_ex
    original_sendto = socket.socket.sendto

    def connect(sock, address):
        if sock.family in {socket.AF_INET, socket.AF_INET6}:
            attempts.append({"operation": "connect", "address": str(address)})
            raise OSError("Inference network access disabled")
        return original_connect(sock, address)

    def connect_ex(sock, address):
        if sock.family in {socket.AF_INET, socket.AF_INET6}:
            attempts.append({"operation": "connect_ex", "address": str(address)})
            raise OSError("Inference network access disabled")
        return original_connect_ex(sock, address)

    def sendto(sock, *args):
        if sock.family in {socket.AF_INET, socket.AF_INET6}:
            attempts.append({"operation": "sendto", "address": str(args[-1])})
            raise OSError("Inference network access disabled")
        return original_sendto(sock, *args)

    socket.socket.connect = connect
    socket.socket.connect_ex = connect_ex
    socket.socket.sendto = sendto


def local_model_options(directory: Path) -> tuple[dict, dict]:
    bundle = json.loads((directory / "bundle.json").read_text())
    lookup = {entry["name"]: entry for entry in bundle["artifacts"]}
    for entry in lookup.values():
        for item in entry["files"]:
            with (directory / item["path"]).open("rb") as stream:
                actual = hashlib.file_digest(stream, "sha256").hexdigest()
            if actual != item["sha256"]:
                raise ValueError(f"Model file changed: {item['path']}")
    options = {
        argument: str(directory / lookup[name]["directory"])
        for argument, name in bundle["models"].items()
    }
    return options, bundle


def worker(args, source: dict) -> None:
    os.environ.update(environment())
    attempts: list[dict] = []
    install_network_guard(attempts)
    import pypdfium2 as pdfium
    from paddleocr import PPStructureV3

    original = verify_source(source)
    folder = args.output / source["key"]
    folder.mkdir(parents=True, exist_ok=True)
    options, bundle = local_model_options(args.models)
    record = {
        "engine": "PP-StructureV3",
        "started_at": datetime.now(UTC).isoformat(),
        "source_key": source["key"],
        "source_url": source["url"],
        "source_sha256": source["sha256"],
        "physical_pages_1_based": source["selected_pages"],
        "render_dpi": args.dpi,
        "configuration": {
            "cpu_threads": 4,
            "enable_mkldnn": not args.no_mkldnn,
            "table_mode": args.table_mode,
        },
        "versions": {
            name: importlib.metadata.version(name)
            for name in ["paddleocr", "paddlex", "paddlepaddle", "pypdfium2"]
        },
        "models": {item["name"]: item["archive_sha256"] for item in bundle["artifacts"]},
        "model_source": "Official Paddle BOS archives, explicit local paths",
        "scope_exclusions": bundle["scope_exclusions"],
        "network_guard": "Python TCP/UDP socket guard; not a container firewall",
        "network_attempts": attempts,
        "pages": [],
        "status": "running",
    }
    dump(folder / "execution.json", record)
    started = time.perf_counter()
    try:
        pipeline = PPStructureV3(
            device="cpu",
            cpu_threads=4,
            enable_mkldnn=not args.no_mkldnn,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=True,
            use_formula_recognition=False,
            use_chart_recognition=False,
            use_seal_recognition=False,
            **options,
        )
        record["load_seconds"] = round(time.perf_counter() - started, 3)
        with pdfium.PdfDocument(original) as document:
            for physical in source["selected_pages"]:
                image_path = folder / f"source_page_{physical}.png"
                page = document[physical - 1]
                bitmap = page.render(scale=args.dpi / 72)
                bitmap.to_pil().save(image_path)
                bitmap.close()
                page.close()
                page_started = time.perf_counter()
                page_dir = folder / f"page_{physical}"
                page_dir.mkdir(exist_ok=True)
                count = 0
                table_options = (
                    {
                        "use_wired_table_cells_trans_to_html": True,
                        "use_wireless_table_cells_trans_to_html": True,
                        "use_e2e_wireless_table_rec_model": False,
                    }
                    if args.table_mode == "cells"
                    else {}
                )
                for result in pipeline.predict(str(image_path), **table_options):
                    result.save_to_json(str(page_dir))
                    result.save_to_markdown(str(page_dir))
                    count += 1
                if count != 1:
                    raise RuntimeError(f"Expected one page output, received {count}")
                record["pages"].append(
                    {
                        "physical_page": physical,
                        "wall_seconds": round(time.perf_counter() - page_started, 3),
                    }
                )
                dump(folder / "execution.json", record)
                print(source["key"], physical, "complete", flush=True)
        record["status"] = "completed"
        record["restructure_status"] = "not run; document-level joins are not fabricated"
    except Exception as error:
        record.update(status="failed", error=f"{type(error).__name__}: {error}")
        raise
    finally:
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
        record["peak_process_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        dump(folder / "execution.json", record)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--source", action="append")
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--timeout", type=int, default=600)
    parser.add_argument("--rerun", action="store_true")
    parser.add_argument("--no-mkldnn", action="store_true")
    parser.add_argument("--table-mode", choices=["standard", "cells"], default="standard")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    args.models, args.output = args.models.resolve(), args.output.resolve()
    cases = json.loads(args.cases.read_text())
    selected = [s for s in cases["sources"] if not args.source or s["key"] in args.source]
    if not selected:
        parser.error("No selected sources")
    if args.worker:
        if len(selected) != 1:
            parser.error("Worker requires exactly one source")
        worker(args, selected[0])
        return
    for source in selected:
        verify_source(source)
        folder = args.output / source["key"]
        path = folder / "execution.json"
        if path.exists() and not args.rerun:
            if json.loads(path.read_text()).get("status") == "completed":
                print("Retained", source["key"], flush=True)
                continue
        folder.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            "-u",
            "-m",
            "benchmarks.paddle_structure.run",
            "--worker",
            "--source",
            source["key"],
            "--models",
            str(args.models),
            "--output",
            str(args.output),
            "--cases",
            str(args.cases.resolve()),
            "--dpi",
            str(args.dpi),
            "--table-mode",
            args.table_mode,
        ]
        if args.no_mkldnn:
            command.append("--no-mkldnn")
        started = time.perf_counter()
        try:
            with (folder / "execution.log").open("w") as log:
                returncode = execute(command, log, environment(), args.timeout)
            outcome = "completed" if returncode == 0 else "failed"
        except subprocess.TimeoutExpired:
            outcome = "timeout"
        record = (
            json.loads(path.read_text())
            if path.exists()
            else {
                "source_key": source["key"],
                "source_sha256": source["sha256"],
                "physical_pages_1_based": source["selected_pages"],
            }
        )
        record.update(status=outcome, process_wall_seconds=round(time.perf_counter() - started, 3))
        dump(path, record)
        print(source["key"], outcome, record["process_wall_seconds"], flush=True)


if __name__ == "__main__":
    main()
