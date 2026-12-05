"""Run this corpus with the separate, unchanged 0.5.1a1 source checkout."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from benchmarks.medtech_cad.fetch import load_sources, verified_path
from benchmarks.native_citations.audit import inspect
from pdf_extractor import retrieval
from pdf_extractor.cad.contracts import Manifest
from pdf_extractor.models import Options
from pdf_extractor.service import extract


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if retrieval.EXPORTER_VERSION != "0.5.1a1":
        parser.error("Put the unchanged 686b423 checkout's src first in PYTHONPATH")
    if args.output.exists():
        parser.error("Fresh inference requires a new output directory")
    args.output.mkdir(parents=True)
    report = {
        "application_version": retrieval.EXPORTER_VERSION,
        "implementation_commit": "686b423ef782e5fe76eabdc7888467292d18bdfb",
        "scope": "Unchanged 0.5.1a1 on the 19 manufacturer DWGs. Preservation and citations, not independent accuracy.",
        "accuracy_claim": False,
        "runs": [],
    }
    for source in load_sources()["dwg"]:
        path, key = verified_path(source), source["key"]
        entry = {"source": key, "source_sha256": source["sha256"], "source_url": source["url"]}
        start, folder = time.perf_counter(), args.output / key
        print(key, "starting", flush=True)
        try:
            result = extract(
                path,
                folder,
                Options(engine="docling", threads=3, verify_scans=False, page_number_ocr=False),
                lambda message, *unused: print(message, flush=True),
            )
            manifest = Manifest.model_validate_json((folder / "cad/manifest.json").read_text())
            active = {b.id: b for b in result.blocks if b.active}
            preserved = 0
            for annotation in manifest.annotations:
                for i, piece in enumerate(annotation.pieces):
                    block = active[f"{annotation.id}:part:{i}"]
                    a, b = piece["text_span"]
                    assert block.raw_text == annotation.text[a:b]
                    assert block.sources[0].page == piece["page"]
                    assert block.sources[0].bbox == tuple(piece["bbox"])
                    preserved += 1
            records = retrieval.build(result)
            assert all(p.engine == "docling" for p in result.pages), "Parser fallback"
            audit = inspect(result, folder)
            assert not audit["failures"], audit["failures"]
            entry.update(
                status="completed",
                pages=len(result.pages),
                annotations=len(manifest.annotations),
                visible_annotations=sum(a.visible for a in manifest.annotations),
                exact_native_text_pieces_checked=preserved,
                records=len(records),
                blocked_records=sum(r["blocked_for_qa"] for r in records),
                findings=dict(Counter(f.code for f in result.findings)),
                source_derivation=result.source_derivation,
                citation_contract=audit,
            )
        except Exception as error:
            entry.update(status="failed", error=f"{type(error).__name__}: {error}")
        entry["wall_seconds"] = round(time.perf_counter() - start, 3)
        report["runs"].append(entry)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(key, entry["status"], flush=True)
    if any(r["status"] == "failed" for r in report["runs"]):
        raise SystemExit("Baseline failed; inspect report.json")


if __name__ == "__main__":
    main()
