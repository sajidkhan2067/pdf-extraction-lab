"""Fresh DWG to Docling runs on real, pinned manufacturer MedTech drawings."""

import argparse
import json
import time
from collections import Counter
from pathlib import Path

from benchmarks.medtech_cad.evaluate import order_checks, preservation, selected_checks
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
    if args.output.exists():
        parser.error("Fresh inference requires a new output directory")
    args.output.mkdir(parents=True)
    sources = load_sources()
    for source in sources["reference_pdfs"]:
        verified_path(source)
    report = {
        "application_version": retrieval.EXPORTER_VERSION,
        "scope": "19 manufacturer DWGs from one medical gas equipment portfolio. Selected external facts from five published PDFs; 15 same-product reference PDFs acquired. Native snapshot text census, supported rectangular viewport membership and complete line-grid checks. No complete transcription, original sheet plot, universal CAD semantics or production accuracy claim.",
        "accuracy_claim": False,
        "reference_pdf_count": len(sources["reference_pdfs"]),
        "runs": [],
    }
    for source in sources["dwg"]:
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
            assert all(p.engine == "docling" for p in result.pages), "Parser fallback"
            preserved = preservation(manifest, result)
            records = retrieval.build(result)
            refs = [c for record in records for c in record["citations"]]
            assert all(c["page_reference_kind"] == "generated_cad_text_rendition" for c in refs)
            assert all(c["rendition_sha256"] == manifest.pdf_sha256 for c in refs)
            assert all(c["document_sha256"] == source["sha256"] for c in refs)
            audit = inspect(result, folder)
            assert not audit["failures"], audit["failures"]
            checks = selected_checks(key, manifest, result, records)
            ordered = order_checks(key, result)
            assert all(c["passed"] for c in ordered), ordered
            assert all(c["value_passed"] and c["canonical_and_citation_passed"] for c in checks), (
                checks
            )
            entry.update(
                status="completed",
                pages=len(result.pages),
                annotations=len(manifest.annotations),
                visible_annotations=sum(a.visible for a in manifest.annotations),
                native_annotations=sum(not a.viewport for a in manifest.annotations),
                viewport_instances=sum(bool(a.viewport) for a in manifest.annotations),
                viewport_states=dict(Counter(v["status"] for v in manifest.viewports)),
                native_grids=sum(not g.get("viewport_handle") for g in manifest.grids),
                generated_grid_contexts=len(manifest.grids),
                native_grid_cells_checked=sum(len(t.cells) for t in result.table_fragments),
                logical_table_rows=sum(len(t.rows) for t in result.tables),
                exact_native_text_pieces_checked=preserved,
                fraction_annotations=sum(bool(a.text_derivation) for a in manifest.annotations),
                serialized_fraction_tokens=sum(
                    len(a.text_derivation.get("stacks", [])) for a in manifest.annotations
                ),
                records=len(records),
                blocked_records=sum(r["blocked_for_qa"] for r in records),
                findings=dict(Counter(f.code for f in result.findings)),
                selected_checks=checks,
                order_checks=ordered,
                citation_contract=audit,
                source_derivation=result.source_derivation,
            )
        except Exception as error:
            entry.update(status="failed", error=f"{type(error).__name__}: {error}")
        entry["wall_seconds"] = round(time.perf_counter() - start, 3)
        report["runs"].append(entry)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(key, entry["status"], entry["wall_seconds"], flush=True)
    if any(r["status"] == "failed" for r in report["runs"]):
        raise SystemExit("A manufacturer CAD check failed; inspect report.json")


if __name__ == "__main__":
    main()
