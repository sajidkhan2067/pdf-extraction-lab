"""Independent ruled-grid check. Repairs need matching dimensions and text."""

import pdfplumber

from .gtin import restore_barcode_labels
from .layout import canonical, tokens
from .models import Cell, Finding, Source
from .pdf_backend import display_box


def overlap(a, b):
    area = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - area
    return area / max(1, union)


def reconcile(path, tables, pages):
    findings, cache = [], {}
    index = {p.page: p for p in pages}
    candidates = [
        t
        for t in tables
        if t.page
        and t.bbox
        and t.num_rows >= 3
        and t.num_cols >= 2
        and index[t.page].rotation == 0
        and len(index[t.page].native_text) > 100
        and not index[t.page].invisible_text
        and index[t.page].bad_character_fraction < 0.01
    ]
    if not candidates:
        return findings
    with pdfplumber.open(path) as document:
        for t in candidates:
            try:
                page = document.pages[t.page - 1]
                crop = index[t.page].pdf_crop_box

                def mapped(box, crop=crop, page=page):
                    if crop is None:
                        return box
                    x0, y0, x1, y1 = box
                    return display_box((x0, page.height - y1, x1, page.height - y0), crop, 0)

                if t.page not in cache:
                    cache[t.page] = page.find_tables()
                matches = [g for g in cache[t.page] if overlap(mapped(g.bbox), t.bbox) >= 0.8]
                if len(matches) != 1:
                    continue
                grid = matches[0]
                if len(grid.rows) != t.num_rows or len(grid.columns) != t.num_cols:
                    findings.append(
                        Finding(
                            code="TABLE_VECTOR_GRID_DISAGREEMENT",
                            severity="error",
                            message="The drawn grid and layout model disagree on table dimensions. Cell relationships require review; automatic replacement was withheld.",
                            sources=[Source(page=t.page, bbox=t.bbox)],
                            element_ids=[t.id],
                            evidence={
                                "layout_rows": t.num_rows,
                                "layout_columns": t.num_cols,
                                "vector_rows": len(grid.rows),
                                "vector_columns": len(grid.columns),
                            },
                        )
                    )
                    continue
                values = grid.extract()
                changed = restore_barcode_labels(t, values)
                if changed:
                    for cell in t.cells:
                        if cell.id in changed:
                            box = grid.rows[cell.row].cells[cell.col]
                            cell.sources = [
                                Source(
                                    page=t.page,
                                    bbox=mapped(box),
                                    native_ref=f"pdfplumber:printed-barcode-label:r{cell.row}c{cell.col}",
                                )
                            ]
                    findings.append(
                        Finding(
                            code="BARCODE_READABLE_TEXT_RESTORED",
                            severity="info",
                            message="Native printed GS1 labels and the same valid adjacent GTIN replace OCR bar artifacts. No barcode image is decoded and no identifier digit is synthesized. Original parser cells remain available.",
                            element_ids=changed,
                            evidence={
                                "method": "matching_native_grid_printed_label_and_gtin",
                                "verified": False,
                            },
                        )
                    )
                old, new = (
                    tokens(" ".join(c.raw_text for c in t.cells)),
                    tokens(" ".join(x for row in values for x in row if x)),
                )
                common = sum((old & new).values())
                if (
                    not old
                    or not new
                    or min(common / sum(old.values()), common / sum(new.values())) < 0.98
                ):
                    findings.append(
                        Finding(
                            code="TABLE_VECTOR_TEXT_DISAGREEMENT",
                            message="Native grid text and model text disagree. The original model cells remain active.",
                            element_ids=[t.id],
                        )
                    )
                    continue
                xs = sorted({round(c[0], 2) for c in grid.cells} | {round(grid.bbox[2], 2)})
                ys = sorted({round(c[1], 2) for c in grid.cells} | {round(grid.bbox[3], 2)})
                if len(xs) != t.num_cols + 1 or len(ys) != t.num_rows + 1:
                    continue
                depth = max((c.row + c.row_span for c in t.cells if c.column_header), default=0)
                cells = []
                old_index = {(c.row, c.col): c for c in t.cells}
                for r, row in enumerate(grid.rows):
                    for c, box in enumerate(row.cells):
                        if box is None:
                            continue
                        sr = min(range(len(ys)), key=lambda i: abs(ys[i] - box[1]))
                        er = min(range(len(ys)), key=lambda i: abs(ys[i] - box[3]))
                        sc = min(range(len(xs)), key=lambda i: abs(xs[i] - box[0]))
                        ec = min(range(len(xs)), key=lambda i: abs(xs[i] - box[2]))
                        if sr != r or sc != c or er <= r or ec <= c:
                            raise ValueError("inconsistent source grid")
                        original = old_index.get((r, c))
                        cells.append(
                            Cell(
                                id=f"{t.id}:grid:r{r}c{c}",
                                row=r,
                                col=c,
                                row_span=er - r,
                                col_span=ec - c,
                                raw_text=canonical(values[r][c] or ""),
                                parser_text=(
                                    original.parser_text
                                    if original.parser_text is not None
                                    else original.raw_text
                                )
                                if original
                                else None,
                                column_header=r < depth,
                                row_header=original.row_header if original else False,
                                sources=[
                                    Source(
                                        page=t.page,
                                        bbox=mapped(box),
                                        native_ref=f"pdfplumber:ruled-grid:r{r}c{c}",
                                    )
                                ],
                            )
                        )

                def signature(cc):
                    return sorted(
                        (c.row, c.col, c.row_span, c.col_span, canonical(c.raw_text)) for c in cc
                    )

                if signature(cells) == signature(t.cells):
                    continue
                if not t.parser_cells:
                    t.parser_cells = [c.model_copy(deep=True) for c in t.cells]
                t.cells, t.geometry_method = cells, "native_ruled_grid_text_agreement"
                findings.append(
                    Finding(
                        code="TABLE_VECTOR_GRID_RECONCILED",
                        severity="info",
                        message="Matching grid dimensions and native text support revised cell spans. Original model cells are retained; confirm merged values and headers.",
                        element_ids=[t.id],
                        sources=[Source(page=t.page, bbox=t.bbox)],
                        evidence={"text_agreement_minimum": 0.98, "verified": False},
                    )
                )
            except Exception as exc:
                findings.append(
                    Finding(
                        code="TABLE_VECTOR_GRID_CHECK_FAILED",
                        message=f"Independent grid check failed: {type(exc).__name__}. Original model cells remain active.",
                        element_ids=[t.id],
                    )
                )
    return findings
