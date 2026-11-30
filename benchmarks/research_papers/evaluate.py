"""Score source-reviewed paper assertions separately from coverage diagnostics."""

import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from benchmarks.open_source.normalize import expand_cells

from .run import ROOT, SOURCES


def plain(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def active(document, page=None):
    return [
        b
        for b in document["blocks"]
        if b["active"]
        and not b["furniture"]
        and (page is None or any(s.get("page") == page for s in b["sources"]))
    ]


def evaluate(document, check):
    blocks = active(document, check.get("page"))
    kind = check["kind"]
    if kind == "title":
        return plain(document["title"]).rstrip(".") == plain(check["expected"]).rstrip(
            "."
        ), document["title"]
    if kind == "no_controls":
        count = sum(
            len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", b["raw_text"])) for b in blocks
        )
        return count == 0, count
    if kind == "order":
        text = plain(" ".join(b["raw_text"] for b in blocks))
        positions = [text.find(x) for x in check["anchors"]]
        return all(x >= 0 for x in positions) and positions == sorted(positions), positions
    if kind == "section":
        matches = [b for b in blocks if check["anchor"] in plain(b["raw_text"])]
        return bool(matches) and all(check["expected"] in b["section_path"] for b in matches), [
            b["section_path"] for b in matches
        ]
    if kind == "row":
        rows = [
            r
            for t in document["table_fragments"]
            if t["page"] == check["page"]
            for r in expand_cells(t["cells"])
        ]
        selected = [
            [plain(r[c]) for c in check["columns"]] for r in rows if len(r) > max(check["columns"])
        ]
        return [plain(x) for x in check["row"]] in selected, [
            r for r in selected if check["row"][0] in r[0]
        ]
    if kind == "caption":
        captions = [t["caption"] for t in document["table_fragments"] if t["page"] == check["page"]]
        return check["expected"] in captions, captions
    if kind == "join":
        pages = {t["id"]: t["page"] for t in document["table_fragments"]}
        groups = [sorted({pages[id] for id in t["fragment_ids"]}) for t in document["tables"]]
        return check["pages"] in groups, groups
    if kind == "joined_row_page":
        cells = {c["id"]: c for t in document["table_fragments"] for c in t["cells"]}
        rows = [
            (row, ids)
            for table in document["tables"]
            if len(table["fragment_ids"]) > 1
            for row, ids in zip(table["rows"], table["row_cell_ids"], strict=True)
            if row[check["column"]] == check["anchor"]
        ]
        pages = [
            s["page"]
            for _, refs in rows
            for ids in refs
            for id in ids
            for s in cells[id]["sources"]
        ]
        return bool(rows) and set(pages) == {check["page"]}, pages
    if kind == "no_figure_headings":
        incorrect = [
            b["raw_text"]
            for b in blocks
            if b["kind"] == "section_header" and b["raw_text"] in check["labels"]
        ]
        return not incorrect, incorrect
    if kind == "figure_gate":
        ids = {b["id"] for b in blocks if b["kind"] == "figure_text"}
        chunks = [c for c in document["chunks"] if ids.intersection(c["element_ids"])]
        return bool(ids) and bool(chunks) and all(c["blocked_for_qa"] for c in chunks), len(chunks)
    if kind == "no_duplicate_title":
        paths = [b["section_path"] for b in blocks if b["kind"] == "title"]
        return bool(paths) and all(p == [document["title"]] for p in paths), paths
    raise ValueError(kind)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ROOT / "results/research_papers/baseline")
    parser.add_argument("--improved", type=Path, default=ROOT / "results/research_papers/improved")
    parser.add_argument(
        "--output", type=Path, default=ROOT / "results/research_papers/evaluation.json"
    )
    args = parser.parse_args()
    checks = json.loads(Path(__file__).with_name("checks.json").read_text())["checks"]
    records, diagnostics, totals = [], [], {}
    for name, root in [("baseline", args.baseline), ("improved", args.improved)]:
        counts = {"pass": 0, "fail": 0, "untested": 0}
        for source in json.loads(SOURCES.read_text()):
            path = root / source["key"] / "document.json"
            doc = json.loads(path.read_text()) if path.exists() else None
            if doc:
                if doc["sha256"] != source["sha256"]:
                    raise ValueError("Source mismatch")
                diagnostics.append(
                    {
                        "version": name,
                        "source": source["key"],
                        "pages": len(doc["pages"]),
                        "kinds": dict(Counter(b["kind"] for b in active(doc))),
                        "control_characters": sum(
                            len(re.findall(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", b["raw_text"]))
                            for b in active(doc)
                        ),
                        "replacement_characters": sum(
                            b["raw_text"].count("\ufffd") for b in active(doc)
                        ),
                        "all_physical_citations_in_bounds": all(
                            s["page"] is None or 1 <= s["page"] <= len(doc["pages"])
                            for b in doc["blocks"]
                            for s in b["sources"]
                        ),
                    }
                )
            for check in checks:
                if check["source"] != source["key"]:
                    continue
                passed, observed = evaluate(doc, check) if doc else (False, None)
                status = ("pass" if passed else "fail") if doc else "untested"
                counts[status] += 1
                records.append({"version": name, **check, "status": status, "observed": observed})
        totals[name] = counts
    result = {
        "scope": f"{len(checks)} selected source-reviewed assertions, not global accuracy; improved assembly uses identical model outputs unless an execution record says fresh inference",
        "accuracy_claim": False,
        "totals": totals,
        "checks": records,
        "diagnostics": diagnostics,
    }
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(totals)
    for r in records:
        if r["version"] == "improved" and r["status"] == "fail":
            print(r["id"], str(r["observed"])[:300])
    if totals["improved"]["fail"] or totals["improved"]["untested"]:
        raise SystemExit("Current extraction has failing or untested source assertions")


if __name__ == "__main__":
    main()
