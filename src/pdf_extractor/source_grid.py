"""Reconcile painted source grids only with complete row text and visible borders."""

import pdfplumber

from . import grid_alignment, painted_rules
from .citations import source_problem
from .layout import canonical
from .models import Cell, Finding, Source
from .pdf_backend import display_box


def overlap(a, b):
    area = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - area
    return area / max(1, union)


def source_cells(grid, table, mapped):
    if len(grid.cells) > 20_000:
        raise ValueError("Source grid exceeds the bounded cell budget")
    xs = sorted({round(box[i], 2) for box in grid.cells for i in (0, 2)})
    ys = sorted({round(box[i], 2) for box in grid.cells for i in (1, 3)})
    if len(xs) != len(grid.columns) + 1 or len(ys) != len(grid.rows) + 1:
        raise ValueError("Source grid does not form a consistent lattice")
    values, cells = grid.extract(), []
    x_index, y_index = {v: i for i, v in enumerate(xs)}, {v: i for i, v in enumerate(ys)}
    for box in sorted(grid.cells, key=lambda b: (b[1], b[0])):
        left, top, right, bottom = [round(v, 2) for v in box]
        row, col = y_index[top], x_index[left]
        er, ec = y_index[bottom], x_index[right]
        if er <= row or ec <= col:
            raise ValueError("Invalid physical cell span")
        cells.append(
            Cell(
                id=f"{table.id}:grid:r{row}c{col}",
                row=row,
                col=col,
                row_span=er - row,
                col_span=ec - col,
                raw_text=canonical(values[row][col] or ""),
                sources=[
                    Source(
                        page=table.page,
                        bbox=mapped(box),
                        native_ref=f"pdfplumber:painted-grid:p{table.page}:b{round(grid.bbox[1], 2)}:r{row}c{col}",
                    )
                ],
            )
        )
    return cells


def reconcile(path, tables, pages):
    findings, cache, raw_cache, validators = [], {}, {}, {}
    index = {p.page: p for p in pages}
    candidates = [
        t
        for t in tables
        if t.page in index
        and t.bbox
        and t.num_rows >= 3
        and t.num_cols >= 1
        and index[t.page].rotation == 0
        and len(index[t.page].native_text) > 100
        and not index[t.page].invisible_text
        and index[t.page].bad_character_fraction < 0.01
    ]
    if not candidates:
        return findings
    with pdfplumber.open(path) as document:
        previous_page = None
        for table in sorted(candidates, key=lambda t: t.page):
            try:
                if previous_page is not None and previous_page != table.page:
                    document.pages[previous_page - 1].close()
                    cache.clear()
                    raw_cache.clear()
                    validators.clear()
                previous_page = table.page
                page, frame = document.pages[table.page - 1], index[table.page]

                def mapped(box, crop=frame.pdf_crop_box, height=page.height):
                    if crop is None:
                        return box
                    x0, y0, x1, y1 = box
                    return display_box((x0, height - y1, x1, height - y0), crop, 0)

                if table.page not in cache:
                    cache[table.page] = painted_rules.find_tables(page)
                matches = [
                    g for g in cache[table.page] if overlap(mapped(g.bbox), table.bbox) >= 0.8
                ]
                if not matches:
                    # Preserve uncertainty when a previous grid conflict cannot
                    # be corroborated by actual painted ruling lines.
                    if table.page not in raw_cache:
                        raw_cache[table.page] = page.find_tables()
                    raw_matches = [
                        g
                        for g in raw_cache[table.page]
                        if overlap(mapped(g.bbox), table.bbox) >= 0.8
                    ]
                    if any(
                        (len(g.rows), len(g.columns)) != (table.num_rows, table.num_cols)
                        for g in raw_matches
                    ):
                        findings.append(
                            Finding(
                                code="TABLE_VECTOR_GRID_DISAGREEMENT",
                                severity="error",
                                message="A grid conflict has no confirmed painted source grid. Original cells remain active and blocked.",
                                element_ids=[table.id],
                                sources=[Source(page=table.page, bbox=table.bbox)],
                                evidence={"reason": "no_confirmed_painted_grid"},
                            )
                        )
                    continue
                if len(matches) != 1:
                    findings.append(
                        Finding(
                            code="TABLE_VECTOR_GRID_DISAGREEMENT",
                            severity="error",
                            message="Multiple source grids overlap the model table; no automatic replacement was made.",
                            element_ids=[table.id],
                            evidence={"reason": "ambiguous_source_grids"},
                        )
                    )
                    continue
                grid = matches[0]
                cells = source_cells(grid, table, mapped)
                evidence = grid_alignment.align(table.cells, cells)
                dimensions = {
                    "model_shape": [table.num_rows, table.num_cols],
                    "source_shape": [len(grid.rows), len(grid.columns)],
                }
                if evidence is None:
                    findings.append(
                        Finding(
                            code="TABLE_VECTOR_TEXT_DISAGREEMENT",
                            severity="error",
                            message="Complete ordered source rows disagree with the model. Values, units and row relationships were not replaced.",
                            sources=[Source(page=table.page, bbox=table.bbox)],
                            element_ids=[table.id],
                            evidence={**dimensions, "reason": "exact_row_text_mismatch"},
                        )
                    )
                    continue
                if table.page not in validators:
                    validators[table.page] = painted_rules.BorderEvidence(path, frame)
                visible = validators[table.page].check([mapped(box) for box in grid.cells])
                if not visible["supported"] or any(
                    source_problem(s, index) for c in cells for s in c.sources
                ):
                    findings.append(
                        Finding(
                            code="TABLE_VECTOR_GRID_DISAGREEMENT",
                            severity="error",
                            message="Source cell boundaries could not be confirmed on the rendered page. Original cells remain active.",
                            element_ids=[table.id],
                            evidence={**dimensions, "render": visible},
                        )
                    )
                    continue
                old = {c.id: c for c in table.cells}
                header_rows = set()
                for cell in cells:
                    parents = [old[i] for i in evidence["cell_lineage"].get(cell.id, [])]
                    if parents:
                        cell.parser_text = " ".join(c.raw_text for c in parents)
                        cell.column_header = all(c.column_header for c in parents)
                        cell.row_header = all(c.row_header for c in parents)
                        if cell.column_header:
                            header_rows.add(cell.row)
                    if table.form_evidence:
                        cell.column_header = cell.row == 0
                for cell in cells:
                    if not cell.raw_text:
                        cell.column_header = (
                            cell.row == 0 if table.form_evidence else cell.row in header_rows
                        )
                geometry = {
                    "method": "painted_rules_exact_ordered_rows",
                    **dimensions,
                    **evidence,
                    "render": visible,
                    "source_bbox": mapped(grid.bbox),
                    "verified": False,
                }
                if table.geometry_method == "native_ruled_grid_exact_row_agreement" and [
                    c.model_dump(exclude={"parser_text"}) for c in table.cells
                ] == [c.model_dump(exclude={"parser_text"}) for c in cells]:
                    continue
                if not table.parser_cells:
                    table.parser_cells = [c.model_copy(deep=True) for c in table.cells]
                if table.form_evidence:
                    original = table.form_evidence["heading_cell_id"]
                    mapped_header = [
                        c.id for c in cells if original in evidence["cell_lineage"].get(c.id, [])
                    ]
                    if len(mapped_header) == 1:
                        table.form_evidence.update(
                            parser_heading_cell_id=original, heading_cell_id=mapped_header[0]
                        )
                table.cells, table.num_rows, table.num_cols = (
                    cells,
                    len(grid.rows),
                    len(grid.columns),
                )
                table.bbox = mapped(grid.bbox)
                table.geometry_method = "native_ruled_grid_exact_row_agreement"
                table.geometry_evidence = geometry
                findings.append(
                    Finding(
                        code="TABLE_VECTOR_GRID_RECONCILED",
                        severity="info",
                        message="Painted rules, rendered borders and complete ordered row text support this source grid. Original model cells remain available; this is not an accuracy certificate.",
                        element_ids=[table.id],
                        sources=[Source(page=table.page, bbox=table.bbox)],
                        evidence=geometry,
                    )
                )
            except Exception as error:
                findings.append(
                    Finding(
                        code="TABLE_VECTOR_GRID_CHECK_FAILED",
                        severity="error",
                        message=f"Independent grid check failed: {type(error).__name__}. Original model cells remain active.",
                        element_ids=[table.id],
                    )
                )
    return findings
