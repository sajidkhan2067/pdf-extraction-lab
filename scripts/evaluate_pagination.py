"""Validate numbering on original public inputs, separately from layout accuracy."""

import argparse
import hashlib
import json
import tempfile
from collections import Counter
from pathlib import Path

from pdf_extractor import page_labels, pagination, preflight
from pdf_extractor.exports import atomic
from pdf_extractor.models import Options, Result

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--ocr-ids", nargs="*", default=[])
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    sources = json.loads((ROOT / "results/medtech/sources.json").read_text())
    rows, totals, checks = [], Counter(), []
    destination = ROOT / "results/pagination"
    destination.mkdir(parents=True, exist_ok=True)
    gold_file = ROOT / "tests/pagination_gold.json"
    gold = json.loads(gold_file.read_text()) if gold_file.exists() else []
    for source in sources:
        if args.only and source["id"] not in args.only:
            continue
        path = ROOT / source["path"]
        if hashlib.sha256(path.read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("Public source hash changed: " + source["id"])
        saved = ROOT / "results/medtech/runs" / source["sha256"][:16] / "document.json"
        options = Options(page_number_ocr=source["id"] in args.ocr_ids, verify_scans=False)
        result = Result(
            document_id=source["sha256"][:24],
            filename=path.name,
            title=source["title"],
            sha256=source["sha256"],
            options=options.model_dump(),
        )
        if saved.exists():
            # Reuse original all-page native lines, not model-extracted layout text.
            result.pages = Result.model_validate_json(saved.read_text()).pages
            labels, findings = page_labels.read(path, len(result.pages))
            result.findings.extend(findings)
            for p, label in zip(result.pages, labels, strict=True):
                p.label = label
        else:
            with tempfile.TemporaryDirectory(prefix="pdf_lab_pagination_") as folder:
                result.pages, _, result.findings = preflight.inspect(
                    path, None, Path(folder) / "working.pdf"
                )
            if any(f.code == "XFA_FORM_REVIEW" for f in result.findings):
                for p in result.pages:
                    p.engine = "xfa_xml"
        raw = destination / "cache" / source["sha256"][:16]
        raw.mkdir(parents=True, exist_ok=True)
        pagination.analyze(
            result,
            path,
            raw,
            {p.page for p in result.pages},
            options,
            lambda message, done, total, source_id=source["id"]: print(
                source_id, message, flush=True
            ),
        )
        counts = Counter(p.numbering.status for p in result.pages)
        totals.update(counts)
        pages = [
            {
                **pagination.citation(p).model_dump(mode="json"),
                "numbering": p.numbering.model_dump(mode="json"),
            }
            for p in result.pages
        ]
        document_result = {
            "source_id": source["id"],
            "url": source["url"],
            "sha256": source["sha256"],
            "source_pages": len(pages),
            "ocr_enabled": options.page_number_ocr,
            "states": dict(counts),
            "pages": pages,
            "segments": result.pagination_segments,
            "findings": [f.model_dump(mode="json") for f in result.findings],
        }
        documents = destination / "documents"
        documents.mkdir(exist_ok=True)
        atomic(
            documents / (source["id"] + ".json"),
            json.dumps(document_result, indent=2, ensure_ascii=False),
        )
        rows.append(
            {
                key: value
                for key, value in document_result.items()
                if key not in {"pages", "segments", "findings"}
            }
            | {"details_file": "documents/" + source["id"] + ".json"}
        )
        for expected in [g for g in gold if g["source_id"] == source["id"]]:
            actual = pages[expected["physical_page"] - 1]
            passed = all(
                actual[key] == value
                for key, value in expected.items()
                if key in {"printed_label", "pdf_label", "printed_status"}
            )
            checks.append(
                {**expected, "passed": passed, "actual_printed_label": actual["printed_label"]}
            )
        print(source["id"], dict(counts), flush=True)
    payload = {
        "date": "2026-11-27",
        "public_pdfs": len(rows),
        "physical_pages": sum(r["source_pages"] for r in rows),
        "states": dict(totals),
        "selected_source_checks": checks,
        "checks_passed": sum(c["passed"] for c in checks),
        "checks_total": len(checks),
        "documents": rows,
        "notice": "Page-numbering evaluation only. Native lines may reuse the prior all-page source inspection. OCR is enabled only for the listed inputs. Selected source checks are not global accuracy.",
    }
    atomic(destination / "evaluation.json", json.dumps(payload, indent=2, ensure_ascii=False))
    print(
        json.dumps(
            {k: v for k, v in payload.items() if k not in {"documents", "selected_source_checks"}},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
