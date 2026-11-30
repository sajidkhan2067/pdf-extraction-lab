"""Fresh local formula candidates on unchanged public source pages.

This is a partial-page functionality probe, not a formula accuracy benchmark.
Original source text must survive and formula retrieval must remain blocked.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path

from pdf_extractor.models import Options
from pdf_extractor.retrieval import build
from pdf_extractor.service import extract

from .run import ROOT, SOURCES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", default=ROOT / "results/research_papers/formula_application", type=Path
    )
    args = parser.parse_args()
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    sources = {s["key"]: s for s in json.loads(SOURCES.read_text())}
    records = []
    output = args.output
    for key, page in [("attention", 4), ("chexnet", 2), ("tableformer", 6)]:
        source = sources[key]
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Source digest mismatch")
        result = extract(
            path,
            output / key,
            Options(
                pages=[page],
                formula_enrichment=True,
                threads=4,
                verify_scans=False,
                page_number_ocr=False,
            ),
        )
        formulas = [b for b in result.blocks if b.kind in {"formula", "equation"}]
        records.append(
            {
                "source": key,
                "source_sha256": source["sha256"],
                "physical_pages": [page],
                "engine": result.pages[page - 1].engine,
                "formula_candidates": [
                    {
                        "id": b.id,
                        "source_text": b.raw_text,
                        "candidate": b.attributes.get("formula_candidate"),
                        "source_pages": [s.page for s in b.sources],
                    }
                    for b in formulas
                ],
                "all_formula_records_blocked": all(
                    r["blocked_for_qa"]
                    for r in build(result)
                    if any(b.id in r["element_ids"] for b in formulas)
                ),
                "findings": [
                    f.model_dump(mode="json")
                    for f in result.findings
                    if f.code == "FORMULA_CANDIDATE_OMISSION"
                ],
                "warning": "Candidates are unverified. A successful probe is not semantic math accuracy.",
            }
        )
        output.mkdir(parents=True, exist_ok=True)
        (output / "execution.json").write_text(json.dumps(records, indent=2) + "\n")
        print(key, len(formulas), "formula candidates", flush=True)
    if any(
        r["engine"] != "docling"
        or not r["formula_candidates"]
        or not r["all_formula_records_blocked"]
        for r in records
    ):
        raise RuntimeError("Formula application probe failed")


if __name__ == "__main__":
    main()
