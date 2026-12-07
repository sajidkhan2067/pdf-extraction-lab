"""Package small measured results without bundling public documents or model weights."""

import argparse
import json
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook

from benchmarks.formats.fetch import ROOT, sources
from benchmarks.formats.run import workbook_preservation
from pdf_extractor import retrieval
from pdf_extractor.models import Result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads((args.runs / "report.json").read_text())
    for run in report["runs"]:
        if run["format"] == ".xlsx":
            entry = next(e for e in sources() if e["key"] == run["source"])
            run["workbook_preservation"] = workbook_preservation(
                ROOT / entry["path"], args.runs / entry["key"]
            )
    text_runs = [r for r in report["runs"] if r["status"] == "completed"]
    children = [c for r in report["runs"] for c in r.get("child_evaluations", [])]
    evaluations = text_runs + children
    preservation = [r["workbook_preservation"] for r in text_runs if "workbook_preservation" in r]
    facts = [c for r in text_runs for c in r["selected_checks"]]
    spreadsheet = next(e for e in sources() if e["key"] == "jj_acclarent_excel")
    workbook = load_workbook(ROOT / spreadsheet["path"], read_only=True)
    pairs = {
        (str(row[0]), str(row[1]))
        for row in list(workbook.active.values)[14:]
        if row[0] is not None
    }
    document = json.loads((args.runs / "jj_acclarent_print/document.json").read_text())
    pdf_pairs = {(r[0], r[1]) for t in document["tables"] for r in t["rows"]}
    summary = {
        "application_version": report["application_version"],
        "accuracy_claim": False,
        "original_public_files_tested": len(report["runs"]),
        "formats": dict(Counter(r["format"] for r in report["runs"])),
        "successful_primary_extractions": len(text_runs),
        "archive_inventories": len(
            [r for r in report["runs"] if r["status"] == "archive_inventory_completed"]
        ),
        "archive_document_extractions": len(children),
        "expected_unsupported_legacy_xls": sum(
            r["status"] == "expected_unsupported" for r in report["runs"]
        ),
        "unexpected_failures": [r["source"] for r in report["runs"] if r["status"] == "failed"],
        "original_pdf_pages_parsed": sum(
            r["pages_processed"] for r in text_runs if r["format"] == ".pdf"
        )
        + sum(r["pages_processed"] for r in children),
        "source_image_frames_parsed": sum(
            r["pages_processed"] for r in text_runs if r["format"] == ".tif"
        ),
        "zip_pdf_pages_selected": sum(r["pages_processed"] for r in children),
        "zip_pdf_pages_total": sum(r["pages_total"] for r in children),
        "populated_workbook_cells_checked": sum(r["populated_cells_checked"] for r in preservation),
        "formula_cells_retained": sum(r["formula_cells_retained"] for r in preservation),
        "merged_ranges_retained": sum(r["merged_ranges_retained"] for r in preservation),
        "workbook_preservation_mismatches": [m for r in preservation for m in r["mismatches"]],
        "selected_visual_pdf_facts_passed": sum(c["passed"] for c in facts),
        "selected_visual_pdf_facts_checked": len(facts),
        "published_tif_transcript_exact_match": next(
            r["published_transcript"]["whitespace_normalized_exact_match"]
            for r in text_runs
            if r["source"] == "tesseract_phototest"
        ),
        "cross_published_product_gtin_pairs": {
            "workbook_pairs": len(pairs),
            "pdf_pairs": len(pdf_pairs),
            "matched": len(pairs & pdf_pairs),
            "missing_from_pdf": sorted(pairs - pdf_pairs),
            "pdf_table_fragments": len(document["table_fragments"]),
            "pdf_logical_tables": len(document["tables"]),
            "meaning": "Identifier-pair consistency between two publisher files, dated one day apart; not a whole-document accuracy score.",
        },
        "native_docling_references_checked": sum(
            r["citation_contract"]["native_item_references_checked"] for r in evaluations
        ),
        "additional_native_office_locations_checked": sum(
            r["additional_native_locations_checked"] for r in evaluations
        ),
        "passage_ranges_checked": sum(
            r["citation_contract"]["passage_range_citations_checked"] for r in evaluations
        ),
        "citation_contract_failures": [
            f for r in evaluations for f in r["citation_contract"]["failures"]
        ],
        "records": sum(r["records"] for r in evaluations),
        "blocked_records": sum(r["blocked_records"] for r in evaluations),
        "findings": dict(sum((Counter(r["findings"]) for r in evaluations), Counter())),
        "scope": report["scope"],
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (args.output / "execution.json").write_text(json.dumps(report, indent=2) + "\n")
    # Keep one complete useful native-cell citation example, not the corpus.
    canonical = Result.model_validate_json(
        (args.runs / "jj_acclarent_excel/document.json").read_text()
    )
    records = retrieval.build(canonical, retrieval.Config(max_chars=512, overlap_chars=0))
    sample = next(r for r in records if "10705031135659" in r["text"] and not r["blocked_for_qa"])
    (args.output / "worksheet_record_example.json").write_text(json.dumps(sample, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    if (
        summary["unexpected_failures"]
        or summary["citation_contract_failures"]
        or summary["workbook_preservation_mismatches"]
        or not all(c["passed"] for c in facts)
    ):
        raise SystemExit("Public evaluation has unresolved validation failures")


if __name__ == "__main__":
    main()
