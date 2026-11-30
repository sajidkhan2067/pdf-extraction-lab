"""Separate merged native table text only where independent rows support it."""

import re
import unicodedata
from statistics import median

from . import pdf_backend
from .models import Cell, Finding, Source


def _glyphs(text):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))


def supported_parts(cell, values):
    if all(re.fullmatch(r"[+-]?\d+(?:[.,]\d+)*%?", value) for value in values):
        return True
    if cell.row_header or not all(re.fullmatch(r"[A-Za-z][\w.+/\-]*", value) for value in values):
        return False
    prefix = values[0]
    while prefix and not all(value.startswith(prefix) for value in values):
        prefix = prefix[:-1]
    # A shared identifier stem supports separate model/device IDs. Ordinary
    # multi-line narrative and category labels remain untouched.
    return len(prefix) >= 2 and any(mark in prefix for mark in "-_/.")


def row_centers(table):
    """At least two ordinary cells must independently locate each source row."""
    cells = [
        (c, c.sources[0].bbox)
        for c in table.cells
        if c.row_span == 1 and c.sources and c.sources[0].bbox and not c.column_header
    ]
    heights = [box[3] - box[1] for _, box in cells if box[3] > box[1]]
    if not heights:
        return {}
    ordinary = median(heights) * 1.4
    centers = {}
    for row in range(table.num_rows):
        values = [
            (box[1] + box[3]) / 2
            for cell, box in cells
            if cell.row == row and box[3] - box[1] <= ordinary
        ]
        if len(values) >= 2:
            centers[row] = median(values)
    return centers


def propose(table, read_box):
    """A proposal retains exactly the original non-whitespace glyph sequence."""
    centers = row_centers(table)
    occupied = {
        (r, c): cell.id
        for cell in table.cells
        for r in range(cell.row, cell.row + cell.row_span)
        for c in range(cell.col, cell.col + cell.col_span)
    }
    changes = []
    for cell in table.cells:
        if cell.column_header or cell.col_span != 1 or not cell.sources or not cell.sources[0].bbox:
            continue
        box = cell.sources[0].bbox
        rows = [
            r
            for r, y in centers.items()
            if cell.row <= r <= cell.row + 3 and box[1] - 1 <= y <= box[3] + 1
        ]
        if len(rows) < 2 or rows != list(range(cell.row, cell.row + len(rows))):
            continue
        if any(occupied.get((r, cell.col)) not in {None, cell.id} for r in rows):
            continue
        if any(centers[b] <= centers[a] for a, b in zip(rows, rows[1:], strict=False)):
            continue
        edges = [
            box[1],
            *[(centers[a] + centers[b]) / 2 for a, b in zip(rows, rows[1:], strict=False)],
            box[3],
        ]
        boxes = [(box[0], edges[i], box[2], edges[i + 1]) for i in range(len(rows))]
        values = [" ".join(read_box(b).split()) for b in boxes]
        if not all(values) or len(set(values)) < 2:
            continue
        if any(re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", v) for v in values):
            continue
        if _glyphs("".join(values)) != _glyphs(cell.raw_text):
            continue
        if not supported_parts(cell, values):
            continue
        changes.append((cell, rows, boxes, values))
    return changes


def reconcile(path, tables, pages):
    findings = []
    page_index = {p.page: p for p in pages}
    candidates = [
        t
        for t in tables
        if t.page
        and t.bbox
        and t.page in page_index
        and page_index[t.page].rotation == 0
        and not page_index[t.page].invisible_text
        and page_index[t.page].bad_character_fraction < 0.01
        and not t.geometry_method.startswith("native_ruled_grid")
    ]
    if not candidates:
        return findings
    with pdf_backend.open_pdf(path) as document:
        for table in candidates:
            page = document[table.page - 1]
            text = page.get_textpage()
            try:
                crop = page_index[table.page].pdf_crop_box or page.get_bbox()

                def read(box, text=text, crop=crop):
                    return text.get_text_bounded(
                        box[0] + crop[0], crop[3] - box[3], box[2] + crop[0], crop[3] - box[1]
                    )

                changes = propose(table, read)
                if not changes:
                    continue
                if not table.parser_cells:
                    table.parser_cells = [c.model_copy(deep=True) for c in table.cells]
                remove = {cell.id for cell, _, _, _ in changes}
                cells = [c for c in table.cells if c.id not in remove]
                for original, rows, boxes, values in changes:
                    for row, box, value in zip(rows, boxes, values, strict=True):
                        cells.append(
                            Cell(
                                id=f"{original.id}:native-row:{row}",
                                row=row,
                                col=original.col,
                                raw_text=value,
                                row_header=original.row_header,
                                parser_text=original.raw_text,
                                sources=[
                                    Source(
                                        page=table.page,
                                        bbox=box,
                                        native_ref=f"pdfium:subrow:{original.id}:{row}",
                                    )
                                ],
                            )
                        )
                table.cells = cells
                table.geometry_method = "native_text_row_alignment"
                findings.append(
                    Finding(
                        code="TABLE_NATIVE_SUBROWS_RECOVERED",
                        severity="info",
                        message="Separate native text lines align with independently located rows. Original non-whitespace glyphs and model cells are retained; the row repair remains unverified.",
                        sources=[Source(page=table.page, bbox=table.bbox)],
                        element_ids=[table.id],
                        evidence={"split_cells": len(changes), "verified": False},
                    )
                )
            except Exception as error:
                findings.append(
                    Finding(
                        code="TABLE_NATIVE_SUBROWS_CHECK_FAILED",
                        message=f"Native row comparison failed: {type(error).__name__}; model values remain available.",
                        element_ids=[table.id],
                    )
                )
            finally:
                text.close()
                page.close()
    return findings
