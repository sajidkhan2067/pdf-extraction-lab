"""Score PP-StructureV3 using the same frozen assertions as prior candidates.

Selected assertions are neither a full transcription nor a population accuracy
estimate. Completed page extraction without a table join fails a join assertion;
a timed-out or failed source remains untested, not an accuracy score of zero.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from benchmarks.open_source import normalize
from benchmarks.open_source.run import ROOT, dump
from benchmarks.open_source.score import evaluate

from .run import DEFAULT_CASES, DEFAULT_OUTPUT


def row_coverage(document: dict | None) -> list[dict]:
    records = []
    for physical, first, last in [(1, 1, 52), (2, 53, 130)]:
        record = {"physical_page": physical, "expected_count": last - first + 1}
        if document is None:
            records.append({**record, "status": "untested"})
            continue
        observed = [
            int(row[0])
            for table in document["tables"]
            if table["page"] == physical
            for row in table["grid"]
            if row and row[0].isascii() and row[0].isdigit()
        ]
        counts = Counter(observed)
        expected = set(range(first, last + 1))
        missing = sorted(expected - counts.keys())
        unexpected = sorted(counts.keys() - expected)
        duplicate = sorted(key for key, count in counts.items() if count > 1)
        records.append(
            {
                **record,
                "status": "fail" if missing or unexpected or duplicate else "pass",
                "observed_unique_count": len(counts),
                "missing": missing,
                "unexpected": unexpected,
                "duplicate": duplicate,
                "table_columns": [
                    len(table["grid"][0]) if table["grid"] else 0
                    for table in document["tables"]
                    if table["page"] == physical
                ],
            }
        )
    return records


def supplemental_check(document: dict, check: dict) -> tuple[bool, object]:
    if check["kind"] != "ordered_text":
        return evaluate(document, check)
    text = " ".join(block["text"] for block in document["blocks"] if block["page"] == check["page"])
    positions = [text.find(anchor) for anchor in check["anchors"]]
    passed = all(position >= 0 for position in positions) and all(
        left < right for left, right in zip(positions, positions[1:], strict=False)
    )
    return passed, dict(zip(check["anchors"], positions, strict=True))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    cases = json.loads(DEFAULT_CASES.read_text())
    checks = json.loads((ROOT / "benchmarks/open_source/checks.json").read_text())["checks"]
    documents, executions = {}, []
    for source in cases["sources"]:
        key = source["key"]
        folder = args.output / key
        path = folder / "execution.json"
        if not path.exists():
            continue
        record = json.loads(path.read_text())
        executions.append(record)
        if record["status"] == "completed":
            documents[key] = normalize.paddle(folder)
            dump(args.output / "normalized" / f"{key}.json", documents[key])
    counts = {"pass": 0, "fail": 0, "untested": 0}
    records = []
    for check in checks:
        document = documents.get(check["source"])
        if document is None:
            status, observed = "untested", None
        else:
            passed, observed = evaluate(document, check)
            status = "pass" if passed else "fail"
        counts[status] += 1
        records.append({**check, "status": status, "observed": observed})
    historical = json.loads(
        (ROOT / "benchmarks/open_source/results/selected_checks.json").read_text()
    )
    advanta = documents.get("advanta")
    status_marker = (
        any("REVOKED" in block["text"].upper() for block in advanta["blocks"])
        if advanta is not None
        else None
    )
    supplement = json.loads(Path(__file__).with_name("supplement_checks.json").read_text())
    extra_counts = {"pass": 0, "fail": 0, "untested": 0}
    extra_records = []
    for check in supplement["checks"]:
        document = documents.get(check["source"])
        if document is None:
            status, observed = "untested", None
        else:
            passed, observed = supplemental_check(document, check)
            status = "pass" if passed else "fail"
        extra_counts[status] += 1
        extra_records.append({**check, "status": status, "observed": observed})
    result = {
        "engine": "PP-StructureV3, PaddleOCR 3.7.0, CPU",
        "scope": "Frozen 23 selected assertions; purposive failures and positive controls",
        "accuracy_claim": False,
        "original_source_pages_only": True,
        "totals": counts,
        "checks": records,
        "two_column_supplement": {"totals": extra_counts, "checks": extra_records},
        "historical_comparators": {
            "warning": "Different runtimes and retained output; not controlled latency or current-app parity",
            "application_v030": historical["totals"]["baseline"],
            "paddleocr_vl_16": historical["totals"]["paddle"],
        },
        "row_coverage": row_coverage(documents.get("knee_prices")),
        "advanta_revoked_word_retained": status_marker,
        "execution": executions,
        "unvalidated": [
            "All cell values and source words beyond the selected assertions",
            "Confidence calibration and production error rate",
            "Complete heading depth, multicolumn reading order and section attachment",
            "Automatic cross-page table joining with the application adapter",
            "Formulas, charts, seals, handwriting and dewarping",
            "User's private production corpus and internal company approval",
        ],
    }
    dump(args.output / "evaluation.json", result)
    print(json.dumps({"totals": counts, "row_coverage": result["row_coverage"]}, indent=2))


if __name__ == "__main__":
    main()
