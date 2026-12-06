"""Record reader, viewport, grid and citation checks separately from accuracy."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from benchmarks.medtech_cad.fetch import load_sources


def read(path):
    return json.loads(path.read_text())


def native_key(annotation):
    return annotation["layout"], tuple(annotation["handles"])


def eligible(folder, native_keys):
    keys = set()
    for line in (folder / "retrieval.jsonl").read_text().splitlines():
        record = json.loads(line)
        if not record["blocked_for_qa"]:
            keys.update(
                (c["cad_layout"], tuple(c["cad_entity_handles"]))
                for c in record["citations"]
                if (c.get("cad_layout"), tuple(c.get("cad_entity_handles", []))) in native_keys
            )
    return len(keys)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    execution = read(args.runs / "report.json")
    before = read(args.previous / "report.json")
    assert len(execution["runs"]) == len(before["runs"]) == 19
    assert all(r["status"] == "completed" for r in execution["runs"])
    comparisons = []
    text_objects, geometry_objects, layer_count, layout_count = 0, 0, 0, 0
    for source in load_sources()["dwg"]:
        key = source["key"]
        old = read(args.previous / key / "cad/manifest.json")
        new = read(args.runs / key / "cad/manifest.json")
        assert old["source_sha256"] == new["source_sha256"] == source["sha256"]
        old_annotations = {native_key(a): a for a in old["annotations"]}
        current = {native_key(a): a for a in new["annotations"] if not a["viewport"]}
        assert old_annotations.keys() == current.keys(), "Native handles/layouts changed"
        assert all(
            old_annotations[k]["raw_text"] == current[k]["raw_text"]
            and old_annotations[k]["text"] == current[k]["text"]
            for k in current
        )
        evidence = args.runs / key / "cad/reader_evidence.json"
        assert (
            hashlib.sha256(evidence.read_bytes()).hexdigest()
            == new["converter"]["reader_evidence_sha256"]
        )
        census = new["converter"]["native_text_census"]
        assert not census["mismatched_handles"]
        context = new["converter"]["native_context_census"]
        # Context/audit disagreement may correctly keep a document blocked.
        text_objects += census["checked"]
        geometry_objects += context["entities_checked"]
        layer_count += context["layers_checked"]
        layout_count += context["layouts_checked"]
        comparisons.append(
            {
                "source": key,
                "raw_native_annotations_preserved": len(current),
                "before_eligible_native_annotations": eligible(args.previous / key, set(current)),
                "after_eligible_native_annotations": eligible(args.runs / key, set(current)),
                "context_mismatches": context["mismatch_count"],
                "unresolved_notifications": new["converter"]["notification_counts"]["unresolved"],
            }
        )
    runs = execution["runs"]
    summary = {
        "application_version": execution["application_version"],
        "previous_commit": "30e14643fa6fd5095cfd56fa14cc581a39c7a6b1",
        "accuracy_claim": False,
        "public_dwg_files": len(runs),
        "raw_native_annotations_preserved": sum(
            c["raw_native_annotations_preserved"] for c in comparisons
        ),
        "before_eligible_native_annotations": sum(
            c["before_eligible_native_annotations"] for c in comparisons
        ),
        "after_eligible_native_annotations": sum(
            c["after_eligible_native_annotations"] for c in comparisons
        ),
        "source_text_objects_checked_against_export": text_objects,
        "source_context_entities_checked": geometry_objects,
        "source_layers_checked": layer_count,
        "source_layouts_checked": layout_count,
        "selected_external_facts_passed": sum(
            c["value_passed"] for r in runs for c in r["selected_checks"]
        ),
        "selected_external_facts_checked": sum(len(r["selected_checks"]) for r in runs),
        "viewport_states": dict(sum((Counter(r["viewport_states"]) for r in runs), Counter())),
        "native_grids_recovered": sum(r["native_grids"] for r in runs),
        "generated_grid_contexts": sum(r["generated_grid_contexts"] for r in runs),
        "native_grid_cells_checked": sum(r["native_grid_cells_checked"] for r in runs),
        "generated_pdf_pages": sum(r["pages"] for r in runs),
        "exact_annotation_text_pieces_checked": sum(
            r["exact_native_text_pieces_checked"] for r in runs
        ),
        "passage_range_citations_checked": sum(
            r["citation_contract"]["passage_range_citations_checked"] for r in runs
        ),
        "native_docling_references_checked": sum(
            r["citation_contract"]["native_item_references_checked"] for r in runs
        ),
        "citation_contract_failures": sum(len(r["citation_contract"]["failures"]) for r in runs),
        "before_records": sum(r["records"] for r in before["runs"]),
        "before_blocked_records": sum(r["blocked_records"] for r in before["runs"]),
        "after_records": sum(r["records"] for r in runs),
        "after_blocked_records": sum(r["blocked_records"] for r in runs),
        "remaining_findings": dict(sum((Counter(r["findings"]) for r in runs), Counter())),
        "scope": "One manufacturer portfolio; 52 external selected facts from five PDFs. Export comparisons check preservation, not independent source correctness. Record counts change because sheet text instances and table rows are now represented. Unblocked does not mean certified correct.",
        "per_document": comparisons,
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (args.output / "execution.json").write_text(json.dumps(execution, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_document"}, indent=2))


if __name__ == "__main__":
    main()
