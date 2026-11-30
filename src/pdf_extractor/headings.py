"""Use Docling's numbering stage once across independently parsed batches."""

from .models import Finding


def reconcile(blocks):
    selected = [
        b
        for b in blocks
        if b.active
        and not b.furniture
        and b.kind == "section_header"
        and b.attributes.get("native_structure")
    ]
    if not selected:
        return []
    from docling.datamodel.pipeline_options import HeadingHierarchyOptions
    from docling.models.stages.heading_hierarchy.heading_hierarchy_model import (
        HeadingHierarchyModel,
    )
    from docling_core.types.doc import DoclingDocument

    # This is a derived heading-only view. Full immutable native documents and
    # their parent/child references remain in the evidence archive.
    view = DoclingDocument(name="Document-wide heading view")
    pairs = [
        (block, view.add_heading(text=block.raw_text, level=block.level or 1)) for block in selected
    ]
    HeadingHierarchyModel(
        options=HeadingHierarchyOptions(
            enabled=True,
            use_bookmarks=False,
            use_style=False,
        )
    ).assign_heading_levels(view)
    changed = []
    for block, inferred in pairs:
        level = (
            block.level
            if block.attributes.get("heading_evidence") == "pdf_outline"
            else inferred.level
        )
        block.attributes["document_heading_level"] = level
        if level != block.level:
            block.attributes["heading_level_overlay"] = {
                "native_level": block.attributes["native_structure"]["parser_level"],
                "previous_level": block.level,
                "derived_level": level,
                "method": "docling_document_wide_numbering",
                "verified": False,
            }
            block.level = level
            changed.append(block.id)
    return (
        [
            Finding(
                code="DOCUMENT_HEADING_LEVELS_RECONCILED",
                severity="info",
                message="Docling's numbering inference was applied across all retained headings to reconcile batch-relative levels. Native documents and original levels are retained; inferred scope remains unverified.",
                element_ids=changed,
            )
        ]
        if changed
        else []
    )
