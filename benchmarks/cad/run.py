"""Fresh CAD to text PDF to Docling checks on pinned public originals."""

import argparse
import hashlib
import json
import time
from collections import Counter
from pathlib import Path

from benchmarks.native_citations.audit import inspect
from pdf_extractor import retrieval
from pdf_extractor.cad.contracts import Manifest
from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[2]
EXPECTED_REJECTIONS = {"ezdxf_acad_table_simple", "ezdxf_Minimal_DXF_AC1006", "ezdxf_bin_dxf_r12"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Fresh inference requires a new output directory")
    args.output.mkdir(parents=True)
    report = {
        "scope": "Native CAD annotation text rendition and provenance checks on public engineering test drawings. Not a drawing plot, not complete CAD semantic recognition, and not a MedTech production accuracy claim.",
        "application_version": retrieval.EXPORTER_VERSION,
        "accuracy_claim": False,
        "runs": [],
    }
    for source in json.loads(Path(__file__).with_name("sources.json").read_text()):
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Pinned CAD original changed")
        key = source["key"]
        entry = {"source": key, "source_sha256": source["sha256"], "source_url": source["url"]}
        start = time.perf_counter()
        print(key, "starting", flush=True)
        folder = args.output / key
        try:
            result = extract(
                path,
                folder,
                Options(engine="docling", threads=3, verify_scans=False, page_number_ocr=False),
                lambda m, *args: print(m, flush=True),
            )
            if key in EXPECTED_REJECTIONS:
                raise AssertionError("An unsupported test drawing was reported as successful")
            manifest = Manifest.model_validate_json((folder / "cad/manifest.json").read_text())
            by_id = {b.id: b for b in result.blocks if b.active}
            preserved = 0
            for annotation in manifest.annotations:
                for i, piece in enumerate(annotation.pieces):
                    block = by_id[f"{annotation.id}:part:{i}"]
                    a, b = piece["text_span"]
                    assert block.raw_text == annotation.text[a:b], "Native CAD characters changed"
                    assert block.sources[0].page == piece["page"]
                    assert block.sources[0].bbox == tuple(piece["bbox"])
                    preserved += 1
            records = retrieval.build(result)
            refs = [c for r in records for c in r["citations"]]
            assert all(c["page_reference_kind"] == "generated_cad_text_rendition" for c in refs)
            assert all(c["rendition_sha256"] == manifest.pdf_sha256 for c in refs)
            assert all(c["document_sha256"] == source["sha256"] for c in refs)
            assert all(p.engine == "docling" for p in result.pages), (
                "Parser fallback is not a successful Docling run"
            )
            audit = inspect(result, folder)
            assert not audit["failures"], audit["failures"]
            gold = None
            if key in {"libredwg_Text", "libredwg_2018_Text"}:
                expected = "This a multiline text to check if libredwg is able to read this in the current file format version"
                gold = any(a.text == expected and "1C0" in a.handles for a in manifest.annotations)
                assert gold, "AutoCAD property-dump text/handle fact differs"
            entry.update(
                status="completed",
                pages=len(result.pages),
                annotations=len(manifest.annotations),
                visible_annotations=sum(a.visible for a in manifest.annotations),
                exact_native_text_pieces_checked=preserved,
                records=len(records),
                blocked_records=sum(r["blocked_for_qa"] for r in records),
                findings=dict(Counter(f.code for f in result.findings)),
                source_property_dump_fact=gold,
                source_derivation=result.source_derivation,
                citation_contract=audit,
            )
        except Exception as error:
            expected = key in EXPECTED_REJECTIONS and "CAD_NO_NATIVE_TEXT" in str(error)
            entry.update(
                status="expected_rejection" if expected else "failed",
                error=f"{type(error).__name__}: {error}",
            )
        entry["wall_seconds"] = round(time.perf_counter() - start, 3)
        report["runs"].append(entry)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(key, entry["status"], entry["wall_seconds"], flush=True)
    if any(r["status"] == "failed" for r in report["runs"]):
        raise SystemExit("A public CAD contract failed; inspect report.json")


if __name__ == "__main__":
    main()
