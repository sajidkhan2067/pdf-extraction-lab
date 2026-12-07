"""Exercise pinned upstream originals without generated input PDFs or model weights."""

import argparse
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

from pdf_extractor import pdf_backend, retrieval
from pdf_extractor.citations import source_problem
from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]
SOURCES = Path(__file__).with_name("sources.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a fresh output directory")
    args.output.mkdir(parents=True)
    report = {
        "application_version": retrieval.EXPORTER_VERSION,
        "accuracy_claim": False,
        "scope": "Original LibreOffice/libvisio regression files and an Aspose.Diagram multi-page example. These are public format examples, not MedTech documents. Native PDF extraction of actual conversions, without learned model inference. Checks establish artifact/citation integrity and blocked Q/A status, not conversion fidelity to Microsoft Visio.",
        "runs": [],
    }
    for source in json.loads(SOURCES.read_text()):
        path = ROOT / source["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]
        folder = args.output / source["key"]
        result = extract(path, folder, Options(engine="native", verify_scans=False))
        records = retrieval.build(result)
        manifest = json.loads((folder / "visio_manifest.json").read_text())
        assert manifest["converted_pages"] == len(result.pages)
        assert result.sha256 == manifest["source_sha256"] == source["sha256"]
        assert (
            hashlib.sha256((folder / "source.pdf").read_bytes()).hexdigest()
            == manifest["rendition_sha256"]
        )
        assert all(r["blocked_for_qa"] for r in records)
        assert all(c.blocked_for_qa for c in result.chunks)
        assert not (folder / "cad_manifest.json").exists()
        pages = {p.page: p for p in result.pages}
        failures, references = [], 0
        blocks = {b.id: b for b in result.blocks}
        for record in records:
            for citation in record["citations"]:
                references += 1
                assert citation["page_reference_kind"] == "converted_visio_pdf"
                assert citation["original_visio_page"] is None
                assert citation["original_visio_shape_id"] is None
                assert citation["rendition_sha256"] == manifest["rendition_sha256"]
                span = citation["text_span"]
                if span:
                    a, b = citation["source_text_span"]
                    assert (
                        record["text"][slice(*span)] == blocks[citation["element_id"]].raw_text[a:b]
                    )
        for block in result.blocks:
            failures.extend(problem for s in block.sources if (problem := source_problem(s, pages)))
        with zipfile.ZipFile(folder / "extraction.zip") as archive:
            assert archive.read("visio/original." + manifest["source_format"]) == path.read_bytes()
            assert archive.read("source.pdf") == (folder / "source.pdf").read_bytes()
            assert "visio_manifest.json" in archive.namelist()
        row = {
            "source": source["filename"],
            "source_sha256": source["sha256"],
            "source_format": manifest["source_format"],
            "converted_pages": len(result.pages),
            "converter": manifest["converter"],
            "blocks": len(result.blocks),
            "records": len(records),
            "blocked_records": sum(r["blocked_for_qa"] for r in records),
            "citations_checked": references,
            "findings": dict(Counter(f.code for f in result.findings)),
            "native_pdf_text_characters": sum(len(p.native_text) for p in result.pages),
            "failures": failures,
        }
        report["runs"].append(row)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(row["source"], row["converted_pages"], "pages", row["records"], "records", flush=True)
        if failures:
            raise SystemExit("Source-reference contract failed")
        # Store a rendered first page for manual inspection of the converter result.
        pdf_backend.render(folder / "source.pdf", 1, dpi=100).save(folder / "preview.png")


if __name__ == "__main__":
    main()
