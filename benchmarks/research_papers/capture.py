"""Capture compact measured evidence from actual local extraction runs."""

import hashlib
import json
import shutil
from collections import Counter
from pathlib import Path

from .run import ROOT, SOURCES


def main():
    output = Path(__file__).with_name("measured")
    output.mkdir(exist_ok=True)
    results = ROOT / "results/research_papers"
    for original, name in [
        ("final_evaluation.json", "final_evaluation.json"),
        ("evaluation.json", "replay_evaluation.json"),
        ("baseline/execution.json", "baseline_execution.json"),
        ("improved/execution.json", "replay_execution.json"),
        ("final/execution.json", "final_execution.json"),
        ("formula_final/execution.json", "formula_execution.json"),
    ]:
        shutil.copyfile(results / original, output / name)
    documents, raw_digests = [], []
    for source in json.loads(SOURCES.read_text()):
        key = source["key"]
        for batch in sorted((results / "baseline" / key / "raw").glob("batch_*.json")):
            if batch.name.endswith(".meta.json"):
                continue
            raw_digests.append(
                {
                    "source": key,
                    "batch": batch.name,
                    "sha256": hashlib.sha256(batch.read_bytes()).hexdigest(),
                }
            )
        before = json.loads((results / "baseline" / key / "document.json").read_text())
        after = json.loads((results / "final" / key / "document.json").read_text())
        documents.append(
            {
                "source": key,
                "source_sha256": source["sha256"],
                "pages": source["pages"],
                "titles": {"before": before["title"], "after": after["title"]},
                "after_findings_by_code": dict(Counter(f["code"] for f in after["findings"])),
                "after_summary": after["summary"],
                "table_repairs": [
                    {
                        "id": t["id"],
                        "page": t["page"],
                        "caption": t["caption"],
                        "original_model_cells_retained": bool(t["parser_cells"]),
                        "new_rows": [
                            {
                                "row": c["row"],
                                "col": c["col"],
                                "raw_text": c["raw_text"],
                                "parser_text": c["parser_text"],
                            }
                            for c in t["cells"]
                            if ":native-row:" in c["id"]
                        ],
                    }
                    for t in after["table_fragments"]
                    if t["geometry_method"] == "native_text_row_alignment"
                ],
            }
        )
    (output / "observations.json").write_text(
        json.dumps(
            {
                "scope": "Development sample, not held-out or global accuracy",
                "documents": documents,
                "raw_baseline_batches_replayed": raw_digests,
                "unresolved": [
                    "PRISMA numbered-box section scope remains unverified and gated",
                    "PRISMA page-9 replacement footnote glyph is retained and flagged",
                    "CodeFormulaV2 omits TableFormer page-6 constraint line containing 512",
                    "Inline mathematics, full citation graphs and all source cells not exhaustively evaluated",
                ],
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    )
    print(len(documents), "paper observations and compact execution evidence captured")


if __name__ == "__main__":
    main()
