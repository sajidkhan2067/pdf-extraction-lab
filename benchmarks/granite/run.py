"""Compare standard Docling and Granite on identical selected original PDF pages."""

import argparse
import hashlib
import json
import os
import platform
import time
from pathlib import Path

from benchmarks.open_source.normalize import expand_cells
from benchmarks.research_papers.evaluate import plain
from pdf_extractor import citations, native, retrieval
from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]
CASES = Path(__file__).with_name("cases.json")


def score_rows(rows, expected):
    def compact(s):
        return "".join(plain(s).split()).casefold()

    observed = [[compact(c) for c in row] for row in rows]
    return [{"expected": row, "passed": [compact(c) for c in row] in observed} for row in expected]


def evaluate(result, folder, case):
    records = retrieval.build(result)
    citations.registry(records)
    source_pages = {s.page for b in result.blocks for s in b.sources if s.page}
    raw_rows = []
    for descriptor in result.native_documents:
        from docling_core.types.doc import DoclingDocument

        doc = DoclingDocument.model_validate_json((folder / descriptor.artifact).read_text())
        raw_rows.extend([[c.text for c in row] for t in doc.tables for row in t.data.grid])
    projected_rows = [
        row
        for table in result.table_fragments
        for row in expand_cells([c.model_dump(mode="json") for c in table.cells])
    ]
    active = [b for b in result.blocks if b.active and not b.furniture]
    text = plain(" ".join(b.raw_text for b in active))
    positions = [text.find(anchor) for anchor in case["anchors"]]
    table_index = {t.id: t for t in result.table_fragments}
    complete_text = plain(
        " ".join(
            " ".join(c.raw_text for c in table_index[b.id].cells)
            if b.id in table_index
            else b.raw_text
            for b in active
        )
    )
    complete_positions = [complete_text.find(anchor) for anchor in case["anchors"]]
    manifest = native.manifest(result, folder)
    return {
        "raw_native_rows": score_rows(raw_rows, case["rows"]),
        "app_projected_rows": score_rows(projected_rows, case["rows"]),
        "anchors": [
            {"text": a, "position": p} for a, p in zip(case["anchors"], positions, strict=True)
        ],
        "anchor_order_passed": all(p >= 0 for p in positions) and positions == sorted(positions),
        "anchor_scope": "Active prose blocks; table cell text is checked separately below",
        "anchors_including_table_cells": [
            {"text": a, "position": p}
            for a, p in zip(case["anchors"], complete_positions, strict=True)
        ],
        "including_table_cells_order_passed": all(p >= 0 for p in complete_positions)
        and complete_positions == sorted(complete_positions),
        "anchors_recognized_as_section_headers": [
            {
                "text": a,
                "element_ids": [
                    b.id for b in active if b.kind == "section_header" and plain(b.raw_text) == a
                ],
            }
            for a in case["anchors"]
        ],
        "physical_source_page_passed": source_pages == {case["page"]},
        "native_artifacts_verified": bool(manifest["documents"])
        and all(d["artifact_verified"] and d["identity_verified"] for d in manifest["documents"]),
        "retrieval_records": len(records),
        "blocked_for_qa": sum(r["blocked_for_qa"] for r in records),
        "citation_resolutions": sorted({c["resolution"] for r in records for c in r["citations"]}),
        "findings": sorted({f.code for f in result.findings}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", action="append")
    parser.add_argument("--engine", choices=["docling", "granite"], action="append")
    parser.add_argument("--model", choices=["500m", "2b"], default="500m")
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "results/granite_validation/comparison"
    )
    args = parser.parse_args()
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    report = {
        "base_commit": "2b32006a3a4bd890a20ab559a612677068b48990",
        "platform": platform.platform(),
        "scope": "Fresh local inference on selected original public pages. Development examples, not held-out/global accuracy or retrieval-quality measurement.",
        "accuracy_claim": False,
        "runs": [],
    }
    args.output.mkdir(parents=True, exist_ok=True)
    for case in json.loads(CASES.read_text()):
        if args.case and case["id"] not in args.case:
            continue
        source = next(
            s
            for s in json.loads((ROOT / case["manifest"]).read_text())
            if s.get("key") == case["source"]
        )
        path = ROOT / source["path"]
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Original source missing or changed: " + case["source"])
        for engine in args.engine or ["docling", "granite"]:
            folder = args.output / case["id"] / engine
            print(case["id"], engine, "starting", flush=True)
            started = time.perf_counter()
            entry = {
                "case": case["id"],
                "source_url": source["url"],
                "source_sha256": source["sha256"],
                "physical_page": case["page"],
                "engine": engine,
                "stage": "fresh_inference",
            }
            try:
                result = extract(
                    path,
                    folder,
                    Options(
                        engine=engine,
                        pages=[case["page"]],
                        threads=4,
                        batch_pages=1,
                        batch_timeout_seconds=1200,
                        verify_scans=False,
                        page_number_ocr=False,
                        granite_model=args.model,
                        granite_device=args.device,
                        granite_max_new_tokens=8192,
                    ),
                    lambda m, d, t: print(m, flush=True),
                )
                entry.update(evaluate(result, folder, case))
                entry["status"] = (
                    "completed"
                    if all(p.engine == engine for p in result.pages if p.page == case["page"])
                    else "fallback_or_failure"
                )
                if engine == "granite":
                    entry["model"] = result.options["granite_identity"]
            except Exception as error:
                entry.update(status="failed", error=f"{type(error).__name__}: {error}")
            entry["wall_seconds"] = round(time.perf_counter() - started, 3)
            report["runs"].append(entry)
            (args.output / "execution.json").write_text(
                json.dumps(report, ensure_ascii=False, indent=2) + "\n"
            )
            print(case["id"], engine, entry["status"], entry["wall_seconds"], flush=True)
    if not report["runs"] or any(r["status"] != "completed" for r in report["runs"]):
        raise SystemExit("Comparison incomplete; inspect execution.json")


if __name__ == "__main__":
    main()
