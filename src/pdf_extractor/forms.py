"""Project explicit form section labels without repairing uncertain field values."""

import re
from collections import Counter
from statistics import median

from .layout import bounds, canonical
from .models import Block, Finding, Source

SECTION_LABEL = re.compile(r"^Section\s+[A-Z0-9]+[.:]\s+\S", re.I)


def _inside(box, region, margin=3):
    return (
        region[0] - margin <= box[0] <= box[2] <= region[2] + margin
        and region[1] - margin <= box[1] <= box[3] <= region[3] + margin
    )


def project(blocks, tables, pages):
    """Require native heading emphasis and several literal field labels."""
    findings = []
    page_index = {p.page: p for p in pages}
    block_index = {b.id: b for b in blocks}
    header_counts = Counter(
        (table.page, canonical(cell.raw_text))
        for table in tables
        for cell in table.cells
        if cell.row == 0 and cell.col == 0 and SECTION_LABEL.match(canonical(cell.raw_text))
    )
    for table in tables:
        parent = block_index.get(table.id)
        page = page_index.get(table.page)
        cells = sorted((c for c in table.cells if c.raw_text.strip()), key=lambda c: (c.row, c.col))
        if (
            not parent
            or not parent.active
            or not page
            or page.invisible_text
            or page.bad_character_fraction >= 0.01
            or not table.bbox
            or table.num_cols not in {1, 2}
            or not cells
            or cells[0].row != 0
            or cells[0].row_span != 1
            or not SECTION_LABEL.match(canonical(cells[0].raw_text))
            or header_counts[(table.page, canonical(cells[0].raw_text))] != 1
            or sum(c.raw_text.rstrip().endswith(":") for c in cells[1:]) < 3
        ):
            continue
        first = cells[0]
        literal_labels = {canonical(c.raw_text) for c in cells[1:]}
        field_sizes = [
            line["size"]
            for line in page.native_lines
            if canonical(line["text"]) in literal_labels
            and line["text"].rstrip().endswith(":")
            and line.get("size", 0) > 0
        ]
        lines = [
            line
            for line in page.native_lines
            if canonical(line["text"]) == canonical(first.raw_text)
            and (
                line.get("bold")
                or (field_sizes and line.get("size", 0) >= median(field_sizes) * 1.1)
            )
            and table.bbox[0] - 5 <= line["bbox"][0] <= line["bbox"][2] <= table.bbox[2] + 5
            and table.bbox[1] - 65 <= line["bbox"][1] <= table.bbox[3]
        ]
        if len(lines) != 1:
            continue
        line = lines[0]
        region = (table.bbox[0], min(table.bbox[1], line["bbox"][1]), *table.bbox[2:])
        labels = Counter(canonical(c.raw_text) for c in cells)
        native_labels = Counter(
            canonical(item["text"]) for item in page.native_lines if _inside(item["bbox"], region)
        )
        # A header match alone is insufficient evidence for a form projection.
        if any(native_labels[text] < count for text, count in labels.items() if text.endswith(":")):
            continue
        nearby = [
            b
            for b in blocks
            if b.active
            and not b.furniture
            and b.kind in {"text", "list_item", "section_header"}
            and any(s.page == table.page for s in b.sources)
            and _inside(bounds(b), region)
        ]
        headings = [b for b in nearby if canonical(b.raw_text) == canonical(first.raw_text)]
        if len(headings) > 1:
            continue
        if headings:
            heading = headings[0]
            heading.attributes.setdefault("parser_label", heading.kind)
            heading.kind = "section_header"
            heading.level = heading.level or 1
            blocks.remove(heading)
        else:
            heading = Block(
                id=table.id + ":form-heading",
                kind="section_header",
                level=1,
                raw_text=first.raw_text,
                sources=[
                    Source(
                        page=table.page,
                        bbox=line["bbox"],
                        native_ref=first.sources[0].native_ref if first.sources else None,
                        native_document_id=first.sources[0].native_document_id
                        if first.sources
                        else None,
                    )
                ],
            )
        evidence = {
            "method": "explicit_form_label_and_native_typography",
            "anchor_block_id": table.id,
            "heading_cell_id": first.id,
            "source_bbox": line["bbox"],
            "verified": False,
            "field_values_verified": False,
        }
        heading.attributes["derived_structure"] = evidence
        table.form_evidence = evidence
        parent.attributes["form_section"] = evidence
        blocks.insert(blocks.index(parent), heading)
        duplicates = []
        for block in nearby:
            if block is heading or canonical(block.raw_text) not in labels:
                continue
            matching = [
                item
                for item in page.native_lines
                if canonical(item["text"]) == canonical(block.raw_text)
                and _inside(item["bbox"], bounds(block), margin=4)
            ]
            if len(matching) == 1:
                block.active = False
                block.attributes["duplicate_of_form_table"] = table.id
                block.attributes["duplicate_evidence"] = "same_literal_and_native_source_position"
                duplicates.append(block.id)
        findings.append(
            Finding(
                code="FORM_SECTION_PROJECTED",
                severity="info",
                message="An explicit section label and a unique emphasized native line support a derived form heading. Duplicate prose labels are retained inactive. Field values and grid relationships are not certified.",
                sources=heading.sources,
                element_ids=[heading.id, table.id],
                evidence={**evidence, "duplicate_block_ids": duplicates},
            )
        )
    return findings
