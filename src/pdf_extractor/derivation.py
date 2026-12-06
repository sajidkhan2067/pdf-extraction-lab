"""Rebuild derived structure and retrieval records from retained parser evidence."""

from . import (
    chunking,
    headings,
    layout,
    quality,
    roles,
    source_grid,
    source_subrows,
    status_marks,
    tables,
)


def assemble(result, working, options, is_pdf=True):
    status_marks.collect(result)
    result.findings.extend(roles.repair(result.blocks, result.table_fragments))
    result.findings.extend(
        layout.restore_native(
            result.blocks,
            [t for t in result.table_fragments if not t.geometry_method.startswith("cad_")],
            result.pages,
        )
    )
    if is_pdf:
        result.findings.extend(
            source_grid.reconcile(
                working,
                [
                    t
                    for t in result.table_fragments
                    if not t.geometry_method.startswith(("paddle", "cad_"))
                ],
                result.pages,
            )
        )
        result.findings.extend(
            source_subrows.reconcile(
                working,
                [
                    t
                    for t in result.table_fragments
                    if not t.geometry_method.startswith(("paddle", "cad_"))
                ],
                result.pages,
            )
        )
        layout.outline_hints(working, result.blocks)
    result.blocks, ff = layout.order_blocks(result.blocks, result.pages)
    result.findings.extend(ff)
    result.findings.extend(layout.infer_document_title(result.blocks, result.pages))
    result.findings.extend(headings.reconcile(result.blocks))
    title = next(
        (b.raw_text for b in result.blocks if b.kind == "title" and b.active and b.raw_text), None
    )
    if title:
        result.title = title
    result.sections, ff = layout.assemble_sections(
        result.blocks, result.title, {p.page for p in result.pages if p.status != "excluded"}
    )
    result.findings.extend(ff)
    result.tables, ff = tables.assemble(result.table_fragments, result.blocks, result.pages)
    result.findings.extend(ff)
    result.paragraph_links = layout.paragraph_links(result.blocks)
    quality.validate(result)
    result.chunks = chunking.build(result, options.chunk_chars)
