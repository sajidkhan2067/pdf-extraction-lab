"""Run the actual app on the public corpus; keep outcomes distinct from accuracy."""

import argparse
import concurrent.futures
import json
import re
import time
from collections import Counter
from pathlib import Path

import pymupdf as fitz

from pdf_extractor.exports import atomic
from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/medtech"
FULL_KEYS = {"protocol_predict", "lisa_sscp", "knee_prices", "pmcf_evaluation"}


def plan(source, budget=6):
    features = []
    with fitz.open(ROOT / source["path"]) as document:
        for index, page in enumerate(document):
            text = page.get_text()
            images = page.get_image_info()
            rules = sum(
                1
                for d in page.get_drawings()
                for item in d.get("items", [])
                if item[0] == "l"
                and abs(item[1].y - item[2].y) < 2
                and abs(item[1].x - item[2].x) > 30
            )
            features.append(
                {
                    "page": index + 1,
                    "native_chars": len(text),
                    "image_count": len(images),
                    "horizontal_rules": rules,
                    "table_mentions": len(re.findall(r"\btable\s+[A-Z]?[-.]?\d", text, re.I)),
                    "continued_mentions": len(re.findall(r"continued", text, re.I)),
                    "rotation": page.rotation,
                    "width": page.rect.width,
                    "height": page.rect.height,
                    "english_hint": bool(
                        re.search(
                            r"\b(the|and|device|patient|for|clinical|instructions)\b", text, re.I
                        )
                    ),
                }
            )
    if source["pages"] <= 10 or source["key"] in FULL_KEYS:
        return features, list(range(1, source["pages"] + 1)), "full_document"
    eligible = [f for f in features if f["english_hint"] or f["native_chars"] < 100] or features
    selected = []

    def add(number):
        if 1 <= number <= source["pages"] and number not in selected and len(selected) < budget:
            selected.append(number)

    add(eligible[0]["page"])
    table = max(
        eligible,
        key=lambda f: (
            f["horizontal_rules"] + 10 * f["table_mentions"] + 20 * f["continued_mentions"]
        ),
    )
    add(table["page"])
    add(table["page"] + 1)
    add(max(eligible, key=lambda f: f["image_count"])["page"])
    add(eligible[-1]["page"])
    for fraction in [0.5, 0.25, 0.75]:
        add(max(1, round(source["pages"] * fraction)))
    return features, sorted(selected), "selected_page_groups"


def run(entry):
    source, selected, scope = entry["source"], entry["selected_pages"], entry["scope"]
    output = RESULTS / "runs" / source["sha256"][:16]
    start = time.perf_counter()
    metrics = {
        "id": source["id"],
        "key": source["key"],
        "title": source["title"],
        "family": source["family"],
        "url": source["url"],
        "sha256": source["sha256"],
        "source_pages": source["pages"],
        "selected_pages": selected,
        "scope": scope,
        "synthetic": False,
        "output_path": str(output.relative_to(ROOT)),
    }
    try:
        result = extract(
            ROOT / source["path"],
            output,
            Options(pages=selected),
            filename=source["title"] + ".pdf",
        )
        codes = Counter(f.code for f in result.findings)
        outcome = (
            "partial_xfa_native_content"
            if "XFA_PARTIAL_NATIVE_RECOVERY" in codes
            else "partial_or_fallback"
            if "PARSER_FAILED" in codes or result.summary["pages_failed"]
            else "extracted_with_findings"
            if any(f.severity in {"error", "warning"} for f in result.findings)
            else "extracted_no_detected_issues"
        )
        expected = {
            cid
            for t in result.table_fragments
            for row in t.row_cell_ids
            for ids in row
            for cid in ids
        }
        actual = {
            cid for t in result.tables for row in t.row_cell_ids for ids in row for cid in ids
        }
        metrics.update(
            outcome=outcome,
            summary=result.summary,
            finding_codes=dict(codes),
            invariants={
                "unique_block_ids": len(result.blocks) == len({b.id for b in result.blocks}),
                "assembly_cell_reference_coverage": len(expected & actual) / len(expected)
                if expected
                else None,
                "source_pages_accounted": all(
                    p.status in {"processed", "blank", "excluded", "failed"} for p in result.pages
                ),
            },
        )
    except Exception as exc:
        metrics.update(outcome="failed", error=f"{type(exc).__name__}: {exc}"[:1000])
    metrics["wall_seconds"] = round(time.perf_counter() - start, 3)
    metrics["accuracy_claim"] = (
        "Processing and assembly diagnostics only. Manual source spot checks are separate."
    )
    directory = RESULTS / "evaluations"
    directory.mkdir(exist_ok=True)
    atomic(directory / (source["id"] + ".json"), json.dumps(metrics, indent=2))
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--only", nargs="*")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    sources = json.loads((RESULTS / "sources.json").read_text())
    plans = []
    for source in sources:
        features, selected, scope = plan(source)
        plans.append(
            {
                "source": source,
                "selected_pages": selected,
                "scope": scope,
                "page_features": features,
            }
        )
    atomic(RESULTS / "screening_plan.json", json.dumps(plans, indent=2))
    tasks = [p for p in plans if not args.only or p["source"]["id"] in args.only]
    if args.resume:
        tasks = [
            p
            for p in tasks
            if not (RESULTS / "evaluations" / (p["source"]["id"] + ".json")).exists()
        ]
    print(
        "START",
        len(tasks),
        "PDFs",
        sum(len(p["selected_pages"]) for p in tasks),
        "structured pages",
        flush=True,
    )
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = [pool.submit(run, p) for p in tasks]
        for future in concurrent.futures.as_completed(futures):
            metrics = future.result()
            all_metrics = [
                json.loads(p.read_text()) for p in sorted((RESULTS / "evaluations").glob("M*.json"))
            ]
            atomic(RESULTS / "evaluation.json", json.dumps(all_metrics, indent=2))
            print(
                "RESULT",
                metrics["id"],
                metrics["outcome"],
                metrics["wall_seconds"],
                metrics.get("error", ""),
                flush=True,
            )
    print("COMPLETE", len(tasks), flush=True)


if __name__ == "__main__":
    main()
