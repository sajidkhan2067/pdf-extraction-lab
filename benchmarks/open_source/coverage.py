"""Supplementary source row-ID coverage, separate from selected factual checks.

Original price-schedule page 1 has serials 1 through 52, page 2 has 53 through
130. These bounds were read from the original rendered pages. Complete serials
do not prove every cell is correct. Missing/duplicate serials reveal omissions
or row structure problems even when an isolated example row looks right.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from .run import DEFAULT_CASES, DEFAULT_OUTPUT, dump
from .score import ENGINES, load_documents, row_check


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    cases = json.loads(DEFAULT_CASES.read_text())
    results, tail_checks = [], []
    for engine in ENGINES:
        document = load_documents(args.output, cases, engine).get("knee_prices")
        tail_check = {
            "page": 2,
            "locator": "5530G513E",
            "row": [
                "130",
                "IMP/MD/2020/000112",
                "Orthopeadic Implants",
                "Implant",
                "5530G513E",
                "TRIATHLON CR X3 INSERT #5 13MM",
                "1",
                "10,810.0",
                "NA",
                "5%",
                "13,340",
                "NA",
                "12,130",
                "",
            ],
        }
        passed, observed = row_check(document, tail_check) if document else (False, None)
        tail_checks.append(
            {
                "engine": engine,
                "source": "knee_prices",
                "physical_page": 2,
                "scope": "Selected final-row association, not all cells",
                "status": ("pass" if passed else "fail") if document else "untested",
                "expected": tail_check["row"],
                "observed": observed,
            }
        )
        for physical, first, last in [(1, 1, 52), (2, 53, 130)]:
            record = {
                "engine": engine,
                "physical_page": physical,
                "source": "knee_prices",
                "expected_first_serial": first,
                "expected_last_serial": last,
                "expected_count": last - first + 1,
            }
            if document is None:
                results.append({**record, "status": "untested"})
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
            results.append(
                {
                    **record,
                    "status": "pass" if not (missing or unexpected or duplicate) else "fail",
                    "observed_unique_count": len(counts),
                    "missing": missing,
                    "unexpected": unexpected,
                    "duplicate": duplicate,
                }
            )
    dump(
        args.output / "row_coverage.json",
        {
            "scope": "Supplemental exact first-column serial coverage, not whole-table accuracy",
            "checks": results,
            "selected_tail_row": tail_checks,
        },
    )
    for record in results:
        print(
            record["engine"],
            record["physical_page"],
            record["status"],
            record.get("observed_unique_count"),
            "/",
            record["expected_count"],
        )


if __name__ == "__main__":
    main()
