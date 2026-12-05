"""Selected source-reviewed facts and retained uncertainty, with page citations."""

import argparse
import json
import re
from pathlib import Path

from pdf_extractor import retrieval
from pdf_extractor.models import Result


def plain(value):
    return re.sub(r"\s+", "", value)


def check(result, records, case):
    page, kind = case["page"], case["kind"]
    fragments = [t for t in result.table_fragments if t.page == page]
    table = next((t for t in fragments if t.id == case.get("table")), None)
    if kind == "shape":
        return bool(table and [table.num_rows, table.num_cols] == case["shape"])
    if kind == "blank_rows":
        return bool(
            table
            and sum(
                not any(c.raw_text.strip() for c in table.cells if c.row == row)
                for row in range(table.num_rows)
            )
            == case["count"]
        )
    if kind == "row":
        expected = [plain(v) for v in case["values"]]
        for fragment in fragments:
            for row in range(fragment.num_rows):
                cells = sorted((c for c in fragment.cells if c.row == row), key=lambda c: c.col)
                if [plain(c.raw_text) for c in cells if c.raw_text.strip()] != expected:
                    continue
                ids = {c.id for c in cells if c.raw_text.strip()}
                refs = [
                    c
                    for r in records
                    for c in r["citations"]
                    if c["element_id"] in ids and c["role"] == "value"
                ]
                return ids <= {c["element_id"] for c in refs} and all(
                    c["physical_page"] == page and c["bbox"] for c in refs
                )
        return False
    if kind == "text":
        return any(
            plain(case["text"]) in plain(r["text"])
            and any(c["physical_page"] == page and c["bbox"] for c in r["citations"])
            for r in records
        )
    if kind == "no_native_grid_repair":
        frame = next(p for p in result.pages if p.page == page)
        return not frame.native_text and all(
            not t.geometry_method.startswith("native_ruled_grid") for t in fragments
        )
    if kind == "unresolved_conflict_blocked":
        ids = {
            e
            for f in result.findings
            if f.severity == "error"
            and f.code in {"TABLE_VECTOR_GRID_DISAGREEMENT", "TABLE_VECTOR_TEXT_DISAGREEMENT"}
            for e in f.element_ids
        } & {t.id for t in fragments}
        affected = [r for r in records if ids & set(r["element_ids"])]
        return bool(ids and affected) and all(r["blocked_for_qa"] for r in affected)
    raise ValueError("Unknown development check: " + kind)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    checks = json.loads(Path(__file__).with_name("checks.json").read_text())
    report = json.loads((args.runs / "report.json").read_text())
    output = {"basis": checks["basis"], "accuracy_claim": False, "checks": []}
    for run in report["runs"]:
        result = Result.model_validate_json(
            (args.runs / run["source"] / run["engine"] / "document.json").read_text()
        )
        records = retrieval.build(result)
        for case in checks["checks"]:
            if case["source"] != run["source"]:
                continue
            output["checks"].append(
                {**case, "engine": run["engine"], "passed": check(result, records, case)}
            )
    output["passed"] = sum(c["passed"] for c in output["checks"])
    output["total"] = len(output["checks"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=2) + "\n")
    print(output["passed"], "/", output["total"], "selected development contracts", flush=True)
    if output["passed"] != output["total"]:
        raise SystemExit("Selected contract failed; inspect evaluation output")


if __name__ == "__main__":
    main()
