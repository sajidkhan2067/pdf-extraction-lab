"""Validate native evidence and exported citation ranges, not scientific truth."""

import argparse
import json
from pathlib import Path

from docling_core.transforms.chunker.hierarchical_chunker import HierarchicalChunker
from docling_core.types.doc import DoclingDocument

from benchmarks.research_papers.evaluate import plain
from benchmarks.research_papers.run import ROOT, SOURCES
from pdf_extractor import citations, exports, native, retrieval
from pdf_extractor.models import Result


def pointer(data, ref):
    value = data
    for part in ref.removeprefix("#/").split("/"):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def inspect(result, folder):
    exports.write(result, folder)
    manifest = native.manifest(result, folder)
    data = {
        d.id: json.loads(native.artifact_path(folder, d.artifact).read_text())
        for d in result.native_documents
    }
    blocks = {b.id: b for b in result.blocks}
    references, ranges, failures = 0, 0, []
    sources = [s for b in result.blocks for s in b.sources]
    sources.extend(
        s for t in result.table_fragments for c in [*t.cells, *t.parser_cells] for s in c.sources
    )
    for source in sources:
        if source.native_document_id and source.native_ref and source.native_ref.startswith("#/"):
            try:
                pointer(data[source.native_document_id], source.native_ref)
                references += 1
            except (KeyError, IndexError, ValueError, TypeError):
                failures.append("Unresolvable native reference: " + str(source.native_ref))
    records = retrieval.build(result)
    registry = citations.registry(records)
    for record in records:
        for ref in record["citations"]:
            if ref["text_span"] is None:
                continue
            a, b = ref["text_span"]
            x, y = ref["source_text_span"]
            ea, eb = ref["embedding_text_span"]
            block = blocks[ref["element_id"]]
            quote = block.raw_text[x:y]
            if not (
                record["text"][a:b]
                == record["embedding_text"][ea:eb]
                == ref["source_quote"]
                == quote
            ):
                failures.append("Citation text-range mismatch: " + ref["citation_id"])
            ranges += 1
    rejected = False
    try:
        citations.resolve(records, ["cite:invented-not-in-retrieved-records"])
    except ValueError:
        rejected = True
    if not rejected:
        failures.append("Invented citation ID was not rejected")
    if not all(d["artifact_verified"] and d["identity_verified"] for d in manifest["documents"]):
        failures.append("Native evidence manifest mismatch")
    return {
        "native_documents": len(data),
        "native_item_references_checked": references,
        "passage_range_citations_checked": ranges,
        "retrieval_records": len(records),
        "unique_citation_ids": len(registry),
        "blocked_records": sum(r["blocked_for_qa"] for r in records),
        "native_artifacts_and_identity_verified": not any("manifest" in f for f in failures),
        "invented_id_rejected": rejected,
        "failures": failures,
    }


def native_baseline(result, folder, checks):
    """Native Docling chunk metadata and eight selected raw table facts only."""
    rows, chunk_count, provenance_count, failures = {}, 0, 0, []
    for descriptor in result.native_documents:
        document = DoclingDocument.model_validate(
            json.loads(native.artifact_path(folder, descriptor.artifact).read_text())
        )
        try:
            for chunk in HierarchicalChunker().chunk(document):
                chunk_count += 1
                for item in chunk.meta.doc_items:
                    for source in item.prov:
                        if descriptor.page_map:
                            if not 1 <= source.page_no <= len(descriptor.page_map):
                                failures.append("Native chunk local page outside original map")
                            else:
                                provenance_count += 1
        except Exception as error:
            failures.append("Native chunk serialization: " + type(error).__name__)
        for table in document.tables:
            if not table.prov or not descriptor.page_map:
                continue
            page = descriptor.page_map[table.prov[0].page_no - 1]
            rows.setdefault(page, []).extend(
                [[plain(cell.text) for cell in row] for row in table.data.grid]
            )
    selected = []
    for check in checks:
        if check["kind"] != "row":
            continue
        projected = [
            [row[c] for c in check["columns"]]
            for row in rows.get(check["page"], [])
            if len(row) > max(check["columns"])
        ]
        selected.append(
            {"check_id": check["id"], "passed": [plain(x) for x in check["row"]] in projected}
        )
    return {
        "native_hierarchical_chunks": chunk_count,
        "native_chunk_provenance_entries_checked": provenance_count,
        "selected_native_table_row_checks": selected,
        "failures": failures,
        "scope": "Same raw Docling predictions, native hierarchical chunking and selected raw table facts. Not a global standalone-Docling accuracy benchmark.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "results/research_papers/native_final")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("measured"))
    args = parser.parse_args()
    checks = json.loads((ROOT / "benchmarks/research_papers/checks.json").read_text())["checks"]
    records = []
    for source in json.loads(SOURCES.read_text()):
        folder = args.runs / source["key"]
        result = Result.model_validate_json((folder / "document.json").read_text())
        if result.sha256 != source["sha256"] or any(p.engine != "docling" for p in result.pages):
            raise ValueError("Source mismatch or parser fallback")
        record = {
            "source": source["key"],
            "source_sha256": source["sha256"],
            "pages": len(result.pages),
            **inspect(result, folder),
        }
        record["native_baseline"] = native_baseline(
            result, folder, [c for c in checks if c["source"] == source["key"]]
        )
        records.append(record)
        print(
            source["key"],
            record["native_item_references_checked"],
            "native references;",
            record["passage_range_citations_checked"],
            "exact text ranges;",
            len(record["failures"]),
            "failures",
            flush=True,
        )
    output = {
        "application_version": "0.5.0",
        "accuracy_claim": False,
        "scope": "Native graph and citation construction checks on six original public PDFs. No independent full transcription or answer-entailment accuracy claim.",
        "papers": records,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "audit.json").write_text(json.dumps(output, indent=2) + "\n")
    if any(r["failures"] or r["native_baseline"]["failures"] for r in records):
        raise SystemExit("Structure or citation checks failed; inspect audit.json")


if __name__ == "__main__":
    main()
