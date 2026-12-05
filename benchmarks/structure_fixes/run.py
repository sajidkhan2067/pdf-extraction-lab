"""Infer on new originals or replay exactly the same native outputs."""

import argparse
import hashlib
import json
import os
import shutil
import time
from pathlib import Path
from statistics import median

import pdf_extractor
from benchmarks.native_citations.audit import inspect
from pdf_extractor import exports, native, retrieval
from pdf_extractor.derivation import assemble
from pdf_extractor.layout import canonical
from pdf_extractor.models import Options, Result
from pdf_extractor.parsing import adapt
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]
CASES = [
    {"source": "thorecon_ifu", "engine": "docling", "pages": [1, 2]},
    {"source": "pmcf_plan", "engine": "docling", "pages": [5, 6]},
    {"source": "pmcf_plan", "engine": "granite", "pages": [6]},
]


def assess(result, folder, key):
    records = retrieval.build(result)
    passages = [r for r in records if r["record_type"] == "section_passage"]
    small = retrieval.build(result, retrieval.Config(max_chars=700, overlap_chars=40))
    blocks = {b.id: b for b in result.blocks}
    checks = []
    if key == "thorecon_ifu":
        lead = "The system is contraindicated, including but not limited to patients with the following:"
        for quote in ["Active infection.", "Inadequate tissue coverage of implant site."]:
            matching = [r for r in small if quote in canonical(r["text"])]
            checks.append(
                {
                    "kind": "list_qualifier_at_700_char_limit",
                    "item": quote,
                    "item_present": bool(matching),
                    "lead_retained_in_each_matching_record": bool(matching)
                    and all(lead in canonical(r["text"]) for r in matching),
                }
            )
    return {
        "source_sha256": result.sha256,
        "application_version": retrieval.EXPORTER_VERSION,
        "records": len(records),
        "prose_passages": len(passages),
        "tiny_prose_under_200_chars": sum(len(r["text"]) < 200 for r in passages),
        "median_prose_chars": median([len(r["text"]) for r in passages]) if passages else None,
        "heading_only_passages": sum(
            all(blocks[e].kind in {"title", "section_header"} for e in r["element_ids"])
            for r in passages
        ),
        "blocked_for_qa": sum(r["blocked_for_qa"] for r in records),
        "manifest": retrieval.manifest(result, records),
        "native_documents": [d.model_dump(mode="json") for d in result.native_documents],
        "processed_physical_pages": [p.page for p in result.pages if p.status != "excluded"],
        "citation_physical_pages": sorted(
            {c["physical_page"] for r in records for c in r["citations"] if c["physical_page"]}
        ),
        "findings": [
            {"code": f.code, "severity": f.severity, "element_ids": f.element_ids}
            for f in result.findings
        ],
        "form_headings": [
            {
                "text": b.raw_text,
                "page": b.sources[0].page,
                "method": b.attributes["derived_structure"],
            }
            for b in result.blocks
            if b.active and b.attributes.get("derived_structure")
        ],
        "duplicate_prose_retained_inactive": sum(
            not b.active and "duplicate_of_form_table" in b.attributes for b in result.blocks
        ),
        "checks": checks,
        "citation_contract": inspect(result, folder),
    }


def replay(folder, output):
    shutil.copytree(folder, output, dirs_exist_ok=True)
    result = Result.model_validate_json((folder / "raw/primary_input.json").read_text())
    extras = [b for b in result.blocks if not b.attributes.get("parser_ref")]
    result.blocks, result.table_fragments, result.native_documents = [], [], []
    for raw in sorted((output / "raw").glob("batch_[0-9][0-9][0-9][0-9].json")):
        pages = json.loads(raw.with_suffix(".meta.json").read_text())["pages"]
        blocks, fragments = adapt(json.loads(raw.read_text()), pages)
        result.blocks.extend(blocks)
        result.table_fragments.extend(fragments)
        native.retain(result, raw, pages, output)
    result.blocks.extend(extras)
    assemble(result, output / "source.pdf", Options.model_validate(result.options), True)
    exports.write(result, output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", choices=["infer", "project"], required=True)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.stage == "infer" and args.output.exists():
        parser.error("Fresh inference requires a new output directory")
    if args.stage == "project" and (
        args.input is None or args.input.resolve() == args.output.resolve()
    ):
        parser.error("Projection requires separate input/output directories")
    args.output.mkdir(parents=True, exist_ok=True)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    sources = {
        s["key"]: s for s in json.loads(Path(__file__).with_name("sources.json").read_text())
    }
    report = {
        "scope": "Selected source-reviewed form headings and list-context contracts. Development regression checks, not whole-document or RAG-answer accuracy.",
        "stage": args.stage,
        "application_version": retrieval.EXPORTER_VERSION,
        "core_files_sha256": {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for name in [
                "retrieval",
                "forms",
                "risks",
                "passage_flows",
                "chunking",
                "layout",
                "models",
                "tables",
                "derivation",
                "quality",
            ]
            if (path := Path(pdf_extractor.__file__).parent / (name + ".py")).is_file()
        },
        "accuracy_claim": False,
        "runs": [],
    }
    for case in CASES:
        key, engine = case["source"], case["engine"]
        source = sources[key]
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Original source identity changed")
        output = args.output / key / engine
        record = {**case, "source_url": source["url"], "source_sha256": source["sha256"]}
        print(key, engine, args.stage, "starting", flush=True)
        start = time.perf_counter()
        try:
            if args.stage == "infer":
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
            else:
                result = replay(args.input / key / engine, output)
            record["status"] = (
                "completed"
                if all(p.engine == engine for p in result.pages if p.page in case["pages"])
                else "fallback_or_failure"
            )
            record.update(assess(result, output, key))
        except Exception as error:
            record.update(status="failed", error=f"{type(error).__name__}: {error}")
        record["wall_seconds"] = round(time.perf_counter() - start, 3)
        report["runs"].append(record)
        (args.output / "execution.json").write_text(json.dumps(report, indent=2) + "\n")
        print(key, engine, record["status"], record["wall_seconds"], flush=True)
    if any(r["status"] != "completed" for r in report["runs"]):
        raise SystemExit("Incomplete conversion; inspect execution.json")


if __name__ == "__main__":
    main()
