"""Run isolated local parsers against original PDFs, never generated PDF fixtures.

Install each parser in its own environment. All paths and original physical page
numbers are recorded. Model/setup failure is an operational outcome, not an
extraction accuracy score. No paid endpoints or optional hosted LLMs are used.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CASES = Path(__file__).with_name("cases.json")
DEFAULT_OUTPUT = ROOT / "results/open_source_comparison"


def execute(command: list[str], log, env: dict, timeout: int) -> int:
    """Bound the worker and its local inference-server descendants together."""
    with subprocess.Popen(
        command,
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    ) as process:
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=True, indent=2) + "\n")
    temporary.replace(path)


def sources(cases: dict) -> list[dict]:
    return cases["sources"]


def verify_source(source: dict) -> Path:
    path = ROOT / source["path"]
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if actual != source["sha256"]:
        raise ValueError(f"Original PDF hash mismatch: {path}")
    return path


def safe_environment() -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        ORT_DISABLE_TELEMETRY="1",
        MINERU_TELEMETRY_DISABLED="1",
        HF_HUB_DISABLE_XET="1",
        PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK="True",
        MINERU_MODEL_SOURCE="huggingface",
        MINERU_MODEL_ONNX_DEVICE="cpu",
        OMP_NUM_THREADS="4",
        MKL_NUM_THREADS="4",
        OPENBLAS_NUM_THREADS="4",
        TOKENIZERS_PARALLELISM="false",
    )
    return env


def run_cli(args: argparse.Namespace, cases: dict) -> None:
    env = safe_environment()
    if args.model_cache:
        env["MINERU_HOME"] = str(args.model_cache.resolve())
    for source in sources(cases):
        if args.source and source["key"] not in args.source:
            continue
        original = verify_source(source)
        folder = args.output / args.engine / source["key"]
        record_path = folder / "execution.json"
        if record_path.exists() and not args.rerun:
            print(f"Retained {record_path}", flush=True)
            continue
        folder.mkdir(parents=True, exist_ok=True)
        pages = source["selected_pages"]
        if args.engine == "mineru":
            command = [
                str(args.executable),
                "parse",
                str(original),
                "--pages",
                ",".join(map(str, pages)),
                "--tier",
                args.tier,
                "--format",
                "zip",
                "--output",
                str(folder / "output.zip"),
            ]
        else:
            command = [
                str(args.executable),
                str(original),
                "--page_range",
                ",".join(str(p - 1) for p in pages),
                "--mode",
                args.mode,
                "--output_format",
                "json",
                "--output_dir",
                str(folder / "output"),
                "--disable_multiprocessing",
            ]
        record = {
            "engine": args.engine,
            "source_key": source["key"],
            "source_sha256": source["sha256"],
            "source_url": source["url"],
            "physical_pages_1_based": pages,
            "command": command,
            "started_at": datetime.now(UTC).isoformat(),
            "timeout_seconds": args.timeout,
            "timing_scope": "Process including imports and any uncached model downloads",
            "paid_api": False,
        }
        started = time.perf_counter()
        try:
            with (folder / "execution.log").open("w") as log:
                returncode = execute(command, log, env, args.timeout)
            record.update(
                status="completed" if returncode == 0 else "failed",
                returncode=returncode,
            )
        except subprocess.TimeoutExpired:
            record.update(status="timeout", returncode=None)
        record["wall_seconds"] = round(time.perf_counter() - started, 3)
        dump(record_path, record)
        print(source["key"], record["status"], record["wall_seconds"], flush=True)


def run_paddle(args: argparse.Namespace, cases: dict) -> None:
    # Startup variables must precede runtime imports. CLI mode launches isolated
    # processes; this branch is run using the Paddle environment's Python.
    os.environ.update(safe_environment())
    import pypdfium2 as pdfium
    from paddleocr import PaddleOCRVL

    started = time.perf_counter()
    print("Initializing PaddleOCR-VL 1.6, CPU, 4 threads", flush=True)
    custom_config = None
    if args.paddle_engine == "transformers":
        import paddlex
        import yaml

        config_path = Path(paddlex.__file__).parent / "configs/pipelines/PaddleOCR-VL-1.6.yaml"
        custom_config = yaml.safe_load(config_path.read_text())
        recognition = custom_config["SubModules"]["VLRecognition"]
        recognition["engine"] = "transformers"
        recognition["engine_config"] = {
            "transformers": {
                "dtype": args.paddle_dtype,
                "device_type": "cpu",
                "model_kwargs": {"local_files_only": True},
            }
        }
        recognition["batch_size"] = 1
        custom_config["use_queues"] = False
    pipeline = PaddleOCRVL(
        pipeline_version="v1.6",
        device="cpu",
        cpu_threads=4,
        use_doc_orientation_classify=False,
        use_doc_unwarping=False,
        use_chart_recognition=False,
        paddlex_config=custom_config,
    )
    load_seconds = time.perf_counter() - started
    print("Loaded", load_seconds, flush=True)
    for source in sources(cases):
        if args.source and source["key"] not in args.source:
            continue
        original = verify_source(source)
        folder = args.output / "paddle" / source["key"]
        record_path = folder / "execution.json"
        if record_path.exists() and not args.rerun:
            continue
        folder.mkdir(parents=True, exist_ok=True)
        original_results = []
        record = {
            "engine": "paddle",
            "source_key": source["key"],
            "source_sha256": source["sha256"],
            "source_url": source["url"],
            "physical_pages_1_based": source["selected_pages"],
            "model": "PaddleOCR-VL-1.6-0.9B",
            "device": "cpu",
            "cpu_threads": 4,
            "recognition_engine": args.paddle_engine,
            "recognition_dtype": args.paddle_dtype if custom_config else "native default",
            "max_new_tokens_per_region": 4096,
            "render_dpi": args.dpi,
            "initialization_seconds": load_seconds,
            "input": "Original source pages rendered without content edits",
            "paid_api": False,
            "pages": [],
        }
        started = time.perf_counter()
        dump(record_path, {**record, "status": "running"})
        with pdfium.PdfDocument(original) as pdf:
            for physical in source["selected_pages"]:
                image = folder / f"source_page_{physical}.png"
                page = pdf[physical - 1]
                bitmap = page.render(scale=args.dpi / 72)
                bitmap.to_pil().save(image)
                bitmap.close()
                page.close()
                page_started = time.perf_counter()
                page_dir = folder / f"page_{physical}"
                page_dir.mkdir(exist_ok=True)
                for result in pipeline.predict(str(image), max_new_tokens=4096):
                    # Raw result retains the PNG input path and its own indexing.
                    # provenance.json explicitly maps it to the original PDF.
                    result.save_to_json(str(page_dir))
                    result.save_to_markdown(str(page_dir))
                    original_results.append(result)
                record["pages"].append(
                    {
                        "physical_page": physical,
                        "input_image": str(image.relative_to(args.output)),
                        "wall_seconds": round(time.perf_counter() - page_started, 3),
                    }
                )
                dump(folder / "provenance.json", record["pages"])
                dump(record_path, {**record, "status": "running"})
                print(source["key"], physical, record["pages"][-1]["wall_seconds"], flush=True)
        # Preserve raw per-page output before the optional document restructure.
        # No new cell provenance is fabricated by this operation.
        try:
            # Skipped physical pages must never appear adjacent to the joiner.
            groups: list[list[tuple[int, object]]] = []
            for physical, result in zip(source["selected_pages"], original_results, strict=True):
                if not groups or physical != groups[-1][-1][0] + 1:
                    groups.append([])
                groups[-1].append((physical, result))
            for group in groups:
                joined = pipeline.restructure_pages(
                    [item[1] for item in group],
                    merge_tables=True,
                    relevel_titles=True,
                    concatenate_pages=False,
                )
                for (physical, _), result in zip(group, joined, strict=True):
                    target = folder / "restructured" / f"page_{physical}"
                    target.mkdir(parents=True, exist_ok=True)
                    result.save_to_json(str(target))
                    result.save_to_markdown(str(target))
            record["restructure_status"] = "completed"
        except Exception as exc:  # Preserve extraction even if optional joining fails.
            record["restructure_status"] = f"failed: {type(exc).__name__}: {exc}"
        record.update(status="completed", wall_seconds=round(time.perf_counter() - started, 3))
        dump(record_path, record)


def run_paddle_isolated(args: argparse.Namespace, cases: dict) -> None:
    """A native-runtime crash must not discard results or block later documents."""
    for source in sources(cases):
        if args.source and source["key"] not in args.source:
            continue
        verify_source(source)
        folder = args.output / "paddle" / source["key"]
        record_path = folder / "execution.json"
        if record_path.exists() and not args.rerun:
            existing = json.loads(record_path.read_text())
            if existing.get("status") == "completed":
                print("Retained", source["key"], flush=True)
                continue
        folder.mkdir(parents=True, exist_ok=True)
        command = [
            sys.executable,
            "-u",
            "-m",
            "benchmarks.open_source.run",
            "paddle",
            "--paddle-worker",
            "--source",
            source["key"],
            "--cases",
            str(args.cases.resolve()),
            "--paddle-engine",
            args.paddle_engine,
            "--paddle-dtype",
            args.paddle_dtype,
            "--dpi",
            str(args.dpi),
            "--output",
            str(args.output),
            "--rerun",
        ]
        started = time.perf_counter()
        process = {"command": command, "timeout_seconds": args.timeout}
        try:
            with (folder / "execution.log").open("w") as log:
                returncode = execute(command, log, safe_environment(), args.timeout)
            process.update(
                status="completed" if returncode == 0 else "failed", returncode=returncode
            )
        except subprocess.TimeoutExpired:
            process.update(status="timeout", returncode=None)
        process["wall_seconds"] = round(time.perf_counter() - started, 3)
        dump(folder / "execution_process.json", process)
        if process["status"] != "completed":
            record = (
                json.loads(record_path.read_text())
                if record_path.exists()
                else {
                    "source_key": source["key"],
                    "source_sha256": source["sha256"],
                    "physical_pages_1_based": source["selected_pages"],
                }
            )
            record.update(status=process["status"], process_outcome=process)
            dump(record_path, record)
        print(source["key"], process["status"], process["wall_seconds"], flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=["mineru", "marker", "paddle"])
    parser.add_argument("--executable", type=Path)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--source", action="append")
    parser.add_argument("--tier", default="basic", choices=["basic", "standard", "advanced"])
    parser.add_argument("--mode", default="fast", choices=["fast", "balanced", "vllm", "no_ocr"])
    parser.add_argument("--model-cache", type=Path)
    parser.add_argument("--timeout", type=int, default=900)
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--paddle-engine", default="paddle", choices=["paddle", "transformers"])
    parser.add_argument("--paddle-dtype", default="bfloat16", choices=["bfloat16", "float32"])
    parser.add_argument("--paddle-worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--rerun", action="store_true")
    args = parser.parse_args()
    args.output = args.output.resolve()
    if args.executable:
        args.executable = args.executable.resolve()
    cases = json.loads(args.cases.read_text())
    if args.engine == "paddle":
        if args.paddle_worker:
            run_paddle(args, cases)
        else:
            run_paddle_isolated(args, cases)
    elif not args.executable:
        parser.error("--executable must point to the isolated parser CLI")
    else:
        run_cli(args, cases)


if __name__ == "__main__":
    main()
