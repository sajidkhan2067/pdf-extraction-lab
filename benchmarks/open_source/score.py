"""Selected source facts, not whole-document or population accuracy.

Numerical checks require the expected row and column association in an emitted
table. Mere text presence is insufficient. The same fixed rules apply to every
normalized backend. Missing/unprocessed inputs remain untested.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from . import normalize
from .run import DEFAULT_CASES, DEFAULT_OUTPUT, ROOT, dump

ENGINES = (
    "baseline",
    "mineru",
    "mineru_standard",
    "marker",
    "marker_balanced",
    "marker_vlm",
    "paddle",
)


def row_check(document: dict, check: dict) -> tuple[bool, object]:
    def comparable(value: str) -> str:
        # Bracket-adjacent whitespace introduced by wrapping is harmless.
        # Every nonspace glyph and numeric decimal place is retained.
        value = normalize.text(value)
        value = re.sub(r"\s+([)\]])", r"\1", value)
        return re.sub(r"([(\[])\s+", r"\1", value)

    rows = [
        row
        for table in document["tables"]
        if table["page"] == check["page"]
        for row in table["grid"]
    ]
    expected = [comparable(value) for value in check["row"]]
    if any([comparable(value) for value in row] == expected for row in rows):
        return True, expected
    # Evidence only: show candidates sharing the stable row identifier. This
    # does not excuse lost, combined, shifted or invented values.
    locator = check.get("locator", expected[0])
    matches = [row for row in rows if any(locator in value for value in row)]
    return False, matches[:8]


def evaluate(document: dict, check: dict) -> tuple[bool, object]:
    if check["kind"] == "row":
        return row_check(document, check)
    if check["kind"] == "not_table":
        matches = [t["id"] for t in document["tables"] if t["page"] == check["page"]]
        return not matches, matches
    if check["kind"] == "heading":
        matches = [
            b
            for b in document["blocks"]
            if b["page"] == check["page"] and normalize.text(check["text"]) in b["text"]
        ]
        passed = any(
            b["kind"]
            in {
                "section_header",
                "paragraph_title",
                "SectionHeader",
                "doc_title",
            }
            for b in matches
        )
        return passed, [{"kind": b["kind"], "text": b["text"]} for b in matches]
    if check["kind"] == "text":
        joined = " ".join(b["text"] for b in document["blocks"] if b["page"] == check["page"])
        present = [value for value in check["values"] if value in joined]
        return len(present) == len(check["values"]), present
    if check["kind"] == "join":
        joins = document["explicit_joins"]
        passed = any(
            set(check["pages"]).issubset(join.get("pages", []))
            or join.get("page") == check["pages"][-1]
            and join.get("continues_prev")
            for join in joins
        )
        return bool(passed), joins
    raise ValueError(f"Unknown check type: {check['kind']}")


def load_documents(output: Path, cases: dict, engine: str) -> dict[str, dict]:
    documents = {}
    storage = {
        "mineru_standard": ("mineru_standard/mineru", "mineru"),
        "marker_balanced": ("marker_balanced/marker", "marker"),
        "marker_vlm": ("marker_vlm/marker", "marker"),
    }
    directory, adapter = storage.get(engine, (engine, engine))
    for source in cases["sources"]:
        key = source["key"]
        if engine == "baseline":
            path = ROOT / "results/medtech/runs" / source["sha256"][:16] / "document.json"
            if path.exists():
                documents[key] = normalize.baseline(
                    json.loads(path.read_text()), source["selected_pages"]
                )
            continue
        folder = output / directory / key
        execution = folder / "execution.json"
        if not execution.exists():
            continue
        status = json.loads(execution.read_text())["status"]
        if status != "completed":
            continue
        if adapter == "mineru":
            documents[key] = normalize.mineru(folder / "output.zip")
        elif adapter == "marker":
            path = next(
                p for p in (folder / "output").glob("*/*.json") if not p.name.endswith("_meta.json")
            )
            documents[key] = normalize.marker(path)
        elif adapter == "paddle":
            documents[key] = normalize.paddle(folder)
    return documents


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--checks", type=Path, default=Path(__file__).with_name("checks.json"))
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())
    checks = json.loads(args.checks.read_text())["checks"]
    records, totals = [], {}
    for engine in ENGINES:
        documents = load_documents(args.output, cases, engine)
        for key, document in documents.items():
            dump(args.output / "normalized" / engine / f"{key}.json", document)
        counts = {"pass": 0, "fail": 0, "untested": 0}
        for check in checks:
            document = documents.get(check["source"])
            if document is None:
                status, observed = "untested", None
            else:
                passed, observed = evaluate(document, check)
                status = "pass" if passed else "fail"
            counts[status] += 1
            records.append({"engine": engine, **check, "status": status, "observed": observed})
        totals[engine] = counts
    summary = {
        "scope": "Selected source assertions on a purposive failure regression set",
        "accuracy_claim": False,
        "baseline": "Retained v0.3.0 application output; not rerun or timed here",
        "totals": totals,
        "checks": records,
    }
    dump(args.output / "selected_checks.json", summary)
    print(json.dumps(totals, indent=2))


if __name__ == "__main__":
    main()
