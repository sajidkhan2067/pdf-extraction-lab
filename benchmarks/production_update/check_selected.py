"""Check targeted source facts and exercise explicit, reversible page selection."""

import json
from pathlib import Path

from pdf_extractor.models import Result
from pdf_extractor.visual_review import decide

ROOT = Path(__file__).resolve().parents[2]


def main():
    folder = ROOT / "results/v040/final"
    checks = []
    for name in ["darco", "advanta"]:
        output = folder / name
        before = Result.model_validate_json((output / "document.json").read_text())
        candidate = before.visual_candidates[0]
        header_counts = [1] if name == "darco" else [1, 2]
        selected = decide(
            output,
            candidate.id,
            "accepted",
            "Validation selection after inspection of original public source; not a clinical release",
            dict(zip((t.id for t in candidate.tables), header_counts, strict=True)),
        )
        if name == "darco":
            checks.append(
                {
                    "case": "DARCO physical page 4",
                    "source_sha256": selected.sha256,
                    "check": "Separate 6.5/7.5 mm Short/Long rows and ranges",
                    "passed": all(
                        row in selected.tables[0].rows
                        for row in [
                            ["6.5mm", "Short", "35mm-120mm"],
                            ["6.5mm", "Long", "70mm-120mm"],
                            ["7.5mm", "Short", "35mm-120mm"],
                            ["7.5mm", "Long", "70mm-120mm"],
                        ]
                    ),
                    "primary_limitation": "Alternative option subrows flatten without visual selection",
                }
            )
        else:
            checks.append(
                {
                    "case": "Advanta physical page 21",
                    "source_sha256": selected.sha256,
                    "check": "Table 5 matrix and totals, native REVOKED mark retained",
                    "passed": any(
                        ["Total", "24.0", "24.0", "48.0"] in t.rows for t in selected.tables
                    )
                    and any(
                        b.kind == "document_status" and b.raw_text == "REVOKED"
                        for b in selected.blocks
                    ),
                    "primary_limitation": "Primary layout parser omits the Table 5 grid",
                    "qa_status": "Blocked pending document status review",
                }
            )
        checks[-1]["selected_finding_codes"] = sorted(
            {f.code for f in selected.findings if f.severity != "info"}
        )
    result = Result.model_validate_json((folder / "philips_config/document.json").read_text())
    checks.append(
        {
            "case": "Philips physical page 42",
            "source_sha256": result.sha256,
            "check": "10 columns and Arrhythmia row associations remain correct",
            "passed": result.table_fragments[0].num_cols == 10
            and ["Arrhythmia", "x", "x", "On", "On", "Off", "Off", "Off", "Off", "On"]
            in result.tables[0].rows,
            "method": "Primary Docling plus independently matched native ruled grid",
        }
    )
    result = Result.model_validate_json((folder / "lisa_sscp/document.json").read_text())
    joined = next((t for t in result.tables if len(t.fragment_ids) == 2), None)
    checks.append(
        {
            "case": "LISA physical pages 4 and 5",
            "source_sha256": result.sha256,
            "check": "UDI continuation joins while source cells remain on physical page 5",
            "passed": joined is not None
            and ["BB-LISA-1-108", "Spacer Size 8", "376024863LISA106G5"] in joined.rows,
            "remaining_limitations": "Vector comparator reports three disagreements; automatic join is unverified",
        }
    )
    (ROOT / "results/production_selected_checks.json").write_text(
        json.dumps(
            {
                "scope": "Targeted checks after source inspection and test selection, not document-wide accuracy",
                "checks": checks,
            },
            indent=2,
        )
    )
    print(json.dumps(checks, indent=2))
    if not all(c["passed"] for c in checks):
        raise SystemExit("A targeted source check failed")


if __name__ == "__main__":
    main()
