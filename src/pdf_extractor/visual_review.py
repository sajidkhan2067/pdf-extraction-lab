"""Reversible, explicit page-alternative selection and derived export rebuilds."""

import json
import time
from pathlib import Path

from . import chunking, exports
from .derivation import assemble
from .models import Finding, Options, Result, Source


def decide(folder: Path, candidate_id, status, note="", header_rows=None):
    if status not in {"accepted", "rejected", "pending"}:
        raise ValueError("Unknown alternative review status")
    current = Result.model_validate_json((folder / "document.json").read_text())
    candidate = next((c for c in current.visual_candidates if c.id == candidate_id), None)
    if candidate is None:
        raise KeyError("Visual alternative not found")
    choices = header_rows if header_rows is not None else candidate.header_rows
    index = {t.id: t for t in candidate.tables}
    if any(
        key not in index
        or not isinstance(value, int)
        or value < 0
        or value > min(10, index[key].num_rows)
        for key, value in choices.items()
    ):
        raise ValueError("Invalid header-row selection")
    if any(
        cell.row < choices[key] < cell.row + cell.row_span
        for key, table in index.items()
        if key in choices
        for cell in table.cells
    ):
        raise ValueError("Header-row selection cuts through a merged cell")
    candidate.status, candidate.review_note, candidate.header_rows = status, note[:5000], choices
    result = Result.model_validate_json((folder / "raw" / "primary_input.json").read_text())
    result.visual_candidates = current.visual_candidates
    accepted = {c.source.page: c for c in result.visual_candidates if c.status == "accepted"}
    removed = {
        b.id
        for b in result.blocks
        if any(s.page in accepted for s in b.sources)
        and b.kind not in {"form_field", "annotation", "document_status"}
    }
    result.blocks = [b for b in result.blocks if b.id not in removed]
    result.table_fragments = [t for t in result.table_fragments if t.id not in removed]
    for finding in result.findings:
        if finding.element_ids and set(finding.element_ids) <= removed:
            finding.severity = "info"
            finding.evidence["superseded_primary_extraction"] = True
        elif finding.code == "PARSER_FAILED" and all(s.page in accepted for s in finding.sources):
            finding.severity = "info"
            finding.evidence["superseded_primary_extraction"] = True
    for number, alternative in accepted.items():
        result.blocks.extend(b.model_copy(deep=True) for b in alternative.blocks)
        for table in alternative.tables:
            table = table.model_copy(deep=True)
            if table.id in alternative.header_rows:
                count = alternative.header_rows[table.id]
                for cell in table.cells:
                    cell.column_header = cell.row < count
            result.table_fragments.append(table)
        result.pages[number - 1].engine = "paddleocr_vl_reviewed_selection"
        result.pages[number - 1].status = "processed"
        result.findings.append(
            Finding(
                code="VISUAL_MODEL_SELECTION",
                message="A reviewer selected this local model alternative. Cell evidence has table-region resolution; values and inferred heading levels remain unverified.",
                sources=[Source(page=number)],
                evidence={"candidate_id": alternative.id, "review_note": alternative.review_note},
            )
        )
    options = Options(**result.options)
    assemble(result, folder / "source.pdf", options)
    # Preserve fallback failures and budget decisions from the extraction run.
    result.findings.extend(
        f.model_copy(deep=True)
        for f in current.findings
        if f.code
        in {"VISUAL_FALLBACK_FAILED", "VISUAL_BUDGET_EXHAUSTED", "VISUAL_FALLBACK_UNAVAILABLE"}
    )
    for alternative in result.visual_candidates:
        if alternative.status == "pending":
            result.findings.append(
                Finding(
                    code="VISUAL_ALTERNATIVE_PENDING",
                    severity="error",
                    message="An alternative awaits source review. Primary extraction remains active on this page.",
                    sources=[alternative.source],
                    evidence={"candidate_id": alternative.id},
                )
            )
    for i, finding in enumerate(result.findings, 1):
        finding.id = f"finding-{i:05}"
    result.chunks = chunking.build(result, options.chunk_chars)
    result.summary.update(
        visual_candidates=len(result.visual_candidates),
        visual_pending=sum(c.status == "pending" for c in result.visual_candidates),
        visual_accepted=len(accepted),
        chunks=len(result.chunks),
        chunks_blocked_for_qa=sum(c.blocked_for_qa for c in result.chunks),
        errors=sum(f.severity == "error" for f in result.findings),
        warnings=sum(f.severity == "warning" for f in result.findings),
        versions=current.summary.get("versions", {}),
    )
    from .service import _figures

    _figures(result, folder / "source.pdf", folder)
    review = folder / "review.json"
    if review.exists():
        # Finding numbering changes when evidence is rebuilt. Preserve the old
        # decisions without assigning them to different new findings.
        review.rename(folder / "raw" / f"review_before_selection_{time.time_ns()}.json")
    history = folder / "visual_review.jsonl"
    with history.open("a") as stream:
        stream.write(
            json.dumps(
                {
                    "candidate_id": candidate_id,
                    "status": status,
                    "note": note[:5000],
                    "header_rows": choices,
                    "time_unix": time.time(),
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    exports.write(result, folder)
    return result
