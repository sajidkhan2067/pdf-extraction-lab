"""Real public inputs: separate extraction, preservation, citations and selected accuracy facts."""

import argparse
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.utils.datetime import from_ISO8601, to_excel

from benchmarks.formats.fetch import ROOT, sources
from benchmarks.native_citations.audit import inspect, pointer
from pdf_extractor import archives, retrieval
from pdf_extractor.citations import source_problem
from pdf_extractor.models import Options, Result
from pdf_extractor.service import extract


def normalized(value):
    return re.sub(r"\s+", " ", value).strip()


def evaluate(result, folder):
    records = retrieval.build(result)
    audit = inspect(result, folder)
    pages = {p.page: p for p in result.pages}
    for block in result.blocks:
        if block.active:
            audit["failures"].extend(p for s in block.sources if (p := source_problem(s, pages)))
    extra_refs = 0
    if (folder / "raw/anydoc.json").exists():
        data = json.loads((folder / "raw/anydoc.json").read_text())
        for record in records:
            for citation in record["citations"]:
                ref = citation["native_ref"] or ""
                if ref.startswith("anydoc:") and not ref.startswith("anydoc:asset:"):
                    pointer(data, "#/" + ref.removeprefix("anydoc:"))
                    extra_refs += 1
    if (folder / "raw/workbook.json").exists():
        data = json.loads((folder / "raw/workbook.json").read_text())
        index = {(s["name"], c["address"]): c for s in data["sheets"] for c in s["cells"]}
        for record in records:
            for citation in record["citations"]:
                if citation.get("worksheet_cell"):
                    assert (citation["worksheet"], citation["worksheet_cell"]) in index
                    extra_refs += 1
    selected = []
    for check in json.loads(Path(__file__).with_name("checks.json").read_text())["checks"]:
        if check["source"] != folder.name:
            continue
        candidates = [
            r
            for r in records
            if check["page"] in r["physical_pages"]
            and normalized(check["text"]) in normalized(r["text"])
            and (
                not check.get("row_key")
                or check["row_key"] == r["payload"].get("raw_values", [None])[0]
            )
        ]
        selected.append(
            {
                **check,
                "passed": bool(candidates),
                "eligible_for_qa": any(not r["blocked_for_qa"] for r in candidates),
                "cited_pages": sorted(
                    {
                        c["physical_page"]
                        for r in candidates
                        for c in r["citations"]
                        if check["page"] == c["physical_page"]
                    }
                ),
            }
        )
    return {
        "status": "completed",
        "pages_total": len(result.pages),
        "pages_processed": sum(p.status == "processed" for p in result.pages),
        "blocks": len(result.blocks),
        "chunks": len(result.chunks),
        "records": len(records),
        "blocked_records": sum(r["blocked_for_qa"] for r in records),
        "tables": len(result.tables),
        "rows": sum(len(t.rows) for t in result.tables),
        "findings": dict(Counter(f.code for f in result.findings)),
        "citation_contract": audit,
        "additional_native_locations_checked": extra_refs,
        "selected_checks": selected,
    }


def workbook_preservation(path, folder):
    # A second decoder of the same file is preservation evidence, not human truth.
    book = load_workbook(path, data_only=False)
    data = json.loads((folder / "raw/workbook.json").read_text())
    rows = {(s["name"], c["address"]): c for s in data["sheets"] for c in s["cells"]}
    checked, formulas, mismatches = 0, 0, []
    for sheet in book:
        for row in sheet:
            for cell in row:
                if cell.value is None:
                    continue
                checked += 1
                native = rows.get((sheet.title, cell.coordinate))
                if native is None:
                    mismatches.append(f"Missing {sheet.title}!{cell.coordinate}")
                    continue
                if cell.data_type == "f":
                    formulas += 1
                    if not native["has_formula"]:
                        mismatches.append(f"Formula missing {sheet.title}!{cell.coordinate}")
                    elif (
                        isinstance(cell.value, str)
                        and native["formula"] is not None
                        and native["formula"] != cell.value.removeprefix("=")
                    ):
                        mismatches.append(
                            f"Formula definition differs {sheet.title}!{cell.coordinate}"
                        )
                elif isinstance(cell.value, str):
                    if cell.value != native["text"]:
                        mismatches.append(f"String differs {sheet.title}!{cell.coordinate}")
                elif isinstance(cell.value, (int, float)) and not isinstance(cell.value, bool):
                    if Decimal(str(cell.value)) != Decimal(native["stored_value"]):
                        mismatches.append(f"Numeric value differs {sheet.title}!{cell.coordinate}")
                elif isinstance(cell.value, bool):
                    if native["type"] != "b" or native["stored_value"] != (
                        "1" if cell.value else "0"
                    ):
                        mismatches.append(f"Boolean value differs {sheet.title}!{cell.coordinate}")
                elif cell.data_type == "d":
                    same = (
                        from_ISO8601(native["stored_value"]) == cell.value
                        if native["type"] == "d"
                        else Decimal(str(to_excel(cell.value, book.epoch)))
                        == Decimal(native["stored_value"])
                    )
                    if not same:
                        mismatches.append(f"Date value differs {sheet.title}!{cell.coordinate}")
    return {
        "method": "independent_openpyxl_decoder_of_same_original",
        "populated_cells_checked": checked,
        "formula_cells_retained": formulas,
        "merged_ranges_retained": sum(len(s["merged_ranges"]) for s in data["sheets"]),
        "mismatches": mismatches,
        "accuracy_measure": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new directory for a fresh public run")
    args.output.mkdir(parents=True)
    report = {
        "application_version": retrieval.EXPORTER_VERSION,
        "accuracy_claim": False,
        "scope": "Original public files only. The CMF ZIP has two large PDFs: only physical pages 1 and 2 of each are parsed in this evaluation, with full original page metadata retained. XML/XSD/XSL archive members are inventoried as unsupported; legacy XLS rejection is explicit. Corpus checks do not certify arbitrary documents.",
        "runs": [],
    }
    for entry in sources():
        if entry["suffix"] == ".txt":
            continue
        path, folder = ROOT / entry["path"], args.output / entry["key"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"]
        record = {
            "source": entry["key"],
            "source_sha256": entry["sha256"],
            "format": entry["suffix"],
        }
        print(entry["key"], "starting", flush=True)
        try:
            if entry["suffix"] == ".zip":
                manifest = archives.extract(
                    path,
                    folder,
                    Options(pages=[1, 2]) if entry["key"] == "jj_cmf_archive" else Options(),
                )
                record.update(
                    status="archive_inventory_completed",
                    members=[
                        {k: v for k, v in m.items() if k not in {"file", "output"}}
                        for m in manifest["members"]
                    ],
                    child_evaluations=[],
                )
                for member in manifest["members"]:
                    if member["status"] == "complete":
                        child = folder / member["output"]
                        result = Result.model_validate_json((child / "document.json").read_text())
                        record["child_evaluations"].append(
                            {"member": member["name"], **evaluate(result, child)}
                        )
            else:
                result = extract(
                    path, folder, Options(), lambda message, *args: print(message, flush=True)
                )
                record.update(evaluate(result, folder))
                if entry["suffix"] in {".xlsx", ".xlsm"}:
                    record["workbook_preservation"] = workbook_preservation(path, folder)
                if entry["key"] == "tesseract_phototest":
                    truth = next(e for e in sources() if e["key"] == "tesseract_ground_truth")
                    expected = normalized((ROOT / truth["path"]).read_text())
                    observed = normalized(
                        " ".join(b.raw_text for b in result.blocks if b.active and not b.furniture)
                    )
                    record["published_transcript"] = {
                        "ground_truth_sha256": truth["sha256"],
                        "whitespace_normalized_exact_match": observed == expected,
                        "expected_characters": len(expected),
                        "observed_characters": len(observed),
                    }
        except Exception as exc:
            status = (
                "expected_unsupported"
                if entry.get("expected_status") == "unsupported"
                and "UNSUPPORTED_FORMAT" in str(exc)
                else "failed"
            )
            record.update(status=status, error=f"{type(exc).__name__}: {exc}")
        report["runs"].append(record)
        (args.output / "report.json").write_text(json.dumps(report, indent=2) + "\n")
        print(entry["key"], record["status"], flush=True)
    if any(r["status"] == "failed" for r in report["runs"]):
        raise SystemExit("Inspect failed public format evaluations")


if __name__ == "__main__":
    main()
