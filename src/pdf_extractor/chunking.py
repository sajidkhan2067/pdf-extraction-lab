"""Retrieval records retain title, heading path, header roles and cell evidence."""

import re
from decimal import Decimal

from . import risks
from .models import Chunk
from .pagination import citation

BLOCKING_CODES = risks.BLOCKING_CODES


def processing_risk(mode):
    return {
        "template_only": "XFA_PARTIAL_NATIVE_RECOVERY",
        "template_form_data": "XFA_PARTIAL_NATIVE_RECOVERY",
        "figure_text_unverified": "FIGURE_TEXT_UNVERIFIED",
        "formula_unverified": "FORMULA_TRANSCRIPTION_UNVERIFIED",
        "supplemental_unverified": "SUPPLEMENTAL_LAYOUT_UNVERIFIED",
    }.get(mode, "UNVERIFIED_PROCESSING_MODE")


def parse_number(raw):
    text = raw.strip().replace("−", "-")
    if text in {"", "-", "–", "—", "N/A", "NA"}:
        return None
    negative = text.startswith("(") and text.endswith(")")
    if negative:
        text = text[1:-1]
    if not re.fullmatch(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?", text):
        raise ValueError("Ambiguous or unit-bearing value: retain the source string")
    value = Decimal(text.replace(",", ""))
    return -value if negative else value


def build(result, limit):
    chunks = []
    owner = {c.id: c for t in result.table_fragments for c in t.cells}

    def emit(kind, text, sources, section, elements, mode="content", context=None):
        for start in range(0, len(text), limit):
            chunks.append(
                Chunk(
                    id=f"{result.document_id}:chunk:{len(chunks) + 1:06}",
                    document_id=result.document_id,
                    document_sha256=result.sha256,
                    kind=kind,
                    text=text[start : start + limit],
                    sources=sources,
                    section_path=section,
                    element_ids=elements,
                    context=context or {"document_title": result.title},
                    processing_mode=mode,
                )
            )

    for block in result.blocks:
        if (
            block.active
            and not block.furniture
            and block.raw_text
            and block.kind not in {"table", "table_detail"}
        ):
            prefix = (
                "Document: " + result.title + "\nSection: " + " > ".join(block.section_path) + "\n"
            )
            emit(
                block.kind,
                prefix + block.raw_text,
                block.sources,
                block.section_path,
                [block.id],
                block.attributes.get("processing_mode", "content"),
            )
    for table in result.tables:
        for row, ids in zip(table.rows, table.row_cell_ids, strict=True):
            for col, value in enumerate(row):
                cells = [owner[x] for x in ids[col] if x in owner]
                sources = list({s.model_dump_json(): s for c in cells for s in c.sources}.values())
                text = f"Document: {result.title}\nSection: {' > '.join(table.section_path)}\nTable: {table.caption}\nRow: {row[0]}\nColumn: {table.headers[col]}\nRaw value: {value}"
                emit(
                    "table_cell",
                    text,
                    sources,
                    table.section_path,
                    [table.id, *table.fragment_ids, *ids[col]],
                    context={
                        "document_title": result.title,
                        "table_caption": table.caption,
                        "column_header": table.headers[col],
                        "row_key": row[0],
                    },
                )
    index = risks.Index(result)
    for chunk in chunks:
        pages = {s.page for s in chunk.sources if s.page}
        chunk.page_references = [citation(p) for p in result.pages if p.page in pages]
        state = index.assess(chunk.element_ids, pages)
        codes = state.codes
        chunk.blocked_for_qa = state.blocked or chunk.processing_mode != "content"
        if chunk.processing_mode != "content":
            codes.add(processing_risk(chunk.processing_mode))
        chunk.extraction_risks = sorted(codes)
        marks = sorted(
            {
                b.raw_text
                for b in result.blocks
                if b.active
                and b.kind == "document_status"
                and any(s.page in pages for s in b.sources)
            }
        )
        if marks:
            chunk.context["observed_status_marks"] = "; ".join(marks)
    return chunks
