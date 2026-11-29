"""Audit retrieval construction on retained public results, without new inference."""

import json
import re
from collections import Counter
from pathlib import Path

from pdf_extractor.models import Result
from pdf_extractor.retrieval import Config, build, manifest

ROOT = Path(__file__).resolve().parents[2]


def main():
    sources = json.loads((ROOT / "results/medtech/sources.json").read_text())
    records = []
    for source in sources:
        path = ROOT / "results/medtech/runs" / source["sha256"][:16] / "document.json"
        entry = {"source_id": source["id"], "source_sha256": source["sha256"]}
        if not path.exists():
            records.append({**entry, "status": "not_available"})
            continue
        try:
            result = Result.model_validate_json(path.read_text())
            rows = build(result, Config(document_title=source["title"], source_uri=source["url"]))
            expected = {
                b.id
                for b in result.blocks
                if b.active and not b.furniture and b.raw_text.strip() and b.kind != "table"
            }
            observed = {id for r in rows for id in r["element_ids"]}
            missing = sorted(expected - observed)
            page_bounds = all(
                c["physical_page"] is None or 1 <= c["physical_page"] <= len(result.pages)
                for r in rows
                for c in r["citations"]
            )
            unique = len({r["chunk_id"] for r in rows}) == len(rows)
            missing_tokens = []
            for block in result.blocks:
                if block.id not in expected:
                    continue
                needed = Counter(re.findall(r"\S+", block.raw_text))
                available = Counter(
                    re.findall(
                        r"\S+", " ".join(r["text"] for r in rows if block.id in r["element_ids"])
                    )
                )
                if needed - available:
                    missing_tokens.append(block.id)
            expected_rows = {
                (t.id, index)
                for t in result.tables
                if any(b.active and b.id in t.fragment_ids for b in result.blocks)
                for index in range(len(t.rows))
            }
            actual_rows = {
                (r["table_id"], r["row_index"]) for r in rows if r["record_type"] == "table_row"
            }
            rows_match = expected_rows == actual_rows
            entry.update(
                status="passed"
                if not missing and not missing_tokens and rows_match and page_bounds and unique
                else "failed",
                **manifest(result, rows),
                missing_active_text_blocks=missing,
                missing_text_token_blocks=missing_tokens,
                row_identity_coverage=rows_match,
                logical_rows=len(actual_rows),
                source_pages_in_bounds=page_bounds,
                unique_ids=unique,
                oversized_records=sum(not r["embedding_ready"] for r in rows),
                max_embedding_chars=max((r["embedding_char_count"] for r in rows), default=0),
            )
        except Exception as exc:
            entry.update(status="failed", error=f"{type(exc).__name__}: {exc}")
        records.append(entry)
    out = {
        "scope": "Current retrieval serializer on retained public canonical extractions; not a rerun or accuracy score for the underlying parsers",
        "documents": records,
        "available": sum(r["status"] != "not_available" for r in records),
        "passed": sum(r["status"] == "passed" for r in records),
        "failed": sum(r["status"] == "failed" for r in records),
    }
    (ROOT / "results/retrieval_corpus_audit.json").write_text(json.dumps(out, indent=2))
    print({k: v for k, v in out.items() if k != "documents"})
    if out["failed"]:
        raise SystemExit("Retrieval audit failures were retained in the report")


if __name__ == "__main__":
    main()
