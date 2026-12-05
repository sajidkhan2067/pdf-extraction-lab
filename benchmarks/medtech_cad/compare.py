"""Compare identical public originals without mistaking self-checks for accuracy."""

import argparse
import json
from pathlib import Path

from benchmarks.medtech_cad.evaluate import order_checks, selected_checks
from benchmarks.medtech_cad.fetch import load_sources
from pdf_extractor import retrieval
from pdf_extractor.cad.contracts import Manifest
from pdf_extractor.models import Result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    before_report = json.loads((args.before / "report.json").read_text())
    after_report = json.loads((args.after / "report.json").read_text())
    sources = load_sources()["dwg"]
    expected = {s["key"] for s in sources}
    for report in [before_report, after_report]:
        assert {r["source"] for r in report["runs"]} == expected
        assert all(r["status"] == "completed" for r in report["runs"])
    documents, unchanged_raw, changed_text, fraction_tokens, boundaries = [], 0, 0, 0, 0
    for source in sources:
        key = source["key"]
        before = Manifest.model_validate_json((args.before / key / "cad/manifest.json").read_text())
        after = Manifest.model_validate_json((args.after / key / "cad/manifest.json").read_text())
        assert before.source_sha256 == after.source_sha256 == source["sha256"]
        assert before.dxf_sha256 == after.dxf_sha256
        assert len(before.annotations) == len(after.annotations)
        for a, b in zip(before.annotations, after.annotations, strict=True):
            assert a.model_dump(
                exclude={"text", "pieces", "text_derivation", "order_derivation", "extrusion"}
            ) == b.model_dump(
                exclude={"text", "pieces", "text_derivation", "order_derivation", "extrusion"}
            ), "Native annotation identity, raw codes or geometry changed"
            unchanged_raw += 1
            if a.text != b.text:
                assert b.text_derivation["parser_plain_text"] == a.text
                changed_text += 1
            stacks = b.text_derivation.get("stacks", [])
            fraction_tokens += len(stacks)
            boundaries += sum(s["leading_boundary_inserted"] for s in stacks)
        old_result = Result.model_validate_json((args.before / key / "document.json").read_text())
        old_checks = selected_checks(key, before, old_result, retrieval.build(old_result))
        final = next(r for r in after_report["runs"] if r["source"] == key)
        documents.append(
            {
                "source": key,
                "before_selected_values_passed": sum(c["value_passed"] for c in old_checks),
                "after_selected_values_passed": sum(
                    c["value_passed"] for c in final["selected_checks"]
                ),
                "selected_values_checked": len(old_checks),
                "after_citation_checks_passed": sum(
                    c["canonical_and_citation_passed"] for c in final["selected_checks"]
                ),
                "before_order_checks": order_checks(key, old_result),
                "after_order_checks": final["order_checks"],
            }
        )
    summary = {
        "measured_on": "2026-12-05",
        "before_commit": "686b423ef782e5fe76eabdc7888467292d18bdfb",
        "before_version": before_report["application_version"],
        "after_version": after_report["application_version"],
        "accuracy_claim": False,
        "documents": len(sources),
        "reference_pdfs_acquired": after_report["reference_pdf_count"],
        "independently_checked_pdf_count": 5,
        "raw_native_annotations_unchanged": unchanged_raw,
        "serialized_annotation_text_changed": changed_text,
        "numeric_fraction_tokens_serialized": fraction_tokens,
        "leading_fraction_boundaries_inserted": boundaries,
        "selected_values_checked": sum(d["selected_values_checked"] for d in documents),
        "before_selected_values_passed": sum(d["before_selected_values_passed"] for d in documents),
        "after_selected_values_passed": sum(d["after_selected_values_passed"] for d in documents),
        "after_selected_citation_checks_passed": sum(
            d["after_citation_checks_passed"] for d in documents
        ),
        "before_order_checks_passed": sum(
            c["passed"] for d in documents for c in d["before_order_checks"]
        ),
        "after_order_checks_passed": sum(
            c["passed"] for d in documents for c in d["after_order_checks"]
        ),
        "generated_pdf_pages": sum(r["pages"] for r in after_report["runs"]),
        "exact_native_text_pieces_checked": sum(
            r["exact_native_text_pieces_checked"] for r in after_report["runs"]
        ),
        "passage_range_citations_checked": sum(
            r["citation_contract"]["passage_range_citations_checked"] for r in after_report["runs"]
        ),
        "native_docling_references_checked": sum(
            r["citation_contract"]["native_item_references_checked"] for r in after_report["runs"]
        ),
        "citation_contract_failures": sum(
            len(r["citation_contract"]["failures"]) for r in after_report["runs"]
        ),
        "before_records": sum(r["records"] for r in before_report["runs"]),
        "before_blocked_records": sum(r["blocked_records"] for r in before_report["runs"]),
        "after_records": sum(r["records"] for r in after_report["runs"]),
        "after_blocked_records": sum(r["blocked_records"] for r in after_report["runs"]),
        "scope": "Selected independent facts from five PDFs; all other equality and citation checks are preservation checks. One manufacturer portfolio, not all MedTech CAD types. A completed run with blocked records is not certified for Q/A.",
        "per_document": documents,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_document"}, indent=2))


if __name__ == "__main__":
    main()
