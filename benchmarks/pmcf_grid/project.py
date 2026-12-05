"""Replay identical native predictions and audit grid/citation contracts."""

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from benchmarks.native_citations.audit import inspect
from benchmarks.structure_fixes.run import replay
from pdf_extractor import retrieval


def row_text(cells):
    rows = {}
    for cell in sorted(cells, key=lambda c: (c.row, c.col)):
        if cell.raw_text.strip():
            rows.setdefault(cell.row, []).append(cell.raw_text)
    return [re.sub(r"\s+", "", " ".join(values)) for values in rows.values()]


def assess(result, folder):
    records = retrieval.build(result)
    selected = {p.page for p in result.pages if p.status != "excluded"}
    cited = {c["physical_page"] for r in records for c in r["citations"]}
    audit = inspect(result, folder)
    if not cited <= selected:
        audit["failures"].append("Citation outside selected original physical pages")
    repaired = []
    for table in result.table_fragments:
        if table.geometry_method != "native_ruled_grid_exact_row_agreement":
            continue
        evidence = table.geometry_evidence
        same = row_text(table.parser_cells) == row_text(table.cells)
        if not same:
            audit["failures"].append("Repaired table changed complete row text: " + table.id)
        repaired.append(
            {
                "table": table.id,
                "physical_page": table.page,
                "model_shape": evidence["model_shape"],
                "source_shape": evidence["source_shape"],
                "complete_ordered_rows_preserved": same,
                "render": evidence["render"],
                "cells_with_lineage": len(evidence["cell_lineage"]),
            }
        )
    return {
        "source_sha256": result.sha256,
        "selected_physical_pages": sorted(selected),
        "citation_physical_pages": sorted(cited),
        "records": len(records),
        "blocked_for_qa": sum(r["blocked_for_qa"] for r in records),
        "findings": dict(Counter(f.code for f in result.findings)),
        "error_findings": [
            {"code": f.code, "element_ids": f.element_ids, "evidence": f.evidence}
            for f in result.findings
            if f.severity == "error"
        ],
        "native_documents": [d.model_dump(mode="json") for d in result.native_documents],
        "tables": [
            {
                "id": t.id,
                "page": t.page,
                "shape": [t.num_rows, t.num_cols],
                "geometry_method": t.geometry_method,
            }
            for t in result.table_fragments
        ],
        "repairs": repaired,
        "citation_contract": audit,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new output directory; retain before/after evidence")
    args.output.mkdir(parents=True)
    execution = json.loads((args.input / "execution.json").read_text())
    report = {
        "scope": "Identical raw predictions on selected original public PDF pages. Citation and grid contracts, not full-document or answer accuracy.",
        "application_version": retrieval.EXPORTER_VERSION,
        "accuracy_claim": False,
        "runs": [],
    }
    for run in execution["runs"]:
        if run["status"] != "completed":
            raise ValueError("Incomplete inference must not count as success")
        source, engine = run["source"], run["engine"]
        folder = args.output / source / engine
        result = replay(args.input / source / engine, folder)
        if hashlib.sha256((folder / "source.pdf").read_bytes()).hexdigest() != run["source_sha256"]:
            raise ValueError("Original source SHA changed")
        data = {"source": source, "engine": engine, **assess(result, folder)}
        report["runs"].append(data)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(source, engine, data["records"], data["blocked_for_qa"], "blocked", flush=True)
    if any(r["citation_contract"]["failures"] for r in report["runs"]):
        raise SystemExit("Evidence contract failed; inspect report.json")


if __name__ == "__main__":
    main()
