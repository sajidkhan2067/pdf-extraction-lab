"""Project native CAD grids into existing table and source citation contracts."""

from ..models import Block, Cell, Finding, Source, Table


def apply(result, manifest):
    annotations = {a.id: a for a in manifest.annotations}
    native_blocks = {b.id: b for b in result.blocks if b.active}
    pages = {p.page for p in result.pages if p.status != "excluded"}
    for grid in manifest.grids:
        cells, blocks, members, valid = [], [], set(), True
        for position in grid["cells"]:
            annotation = annotations[position["annotation_id"]]
            a, b = position["text_span"]
            pieces = [
                p
                for p in annotation.pieces
                if p["page"] in pages and max(p["text_span"][0], a) < min(p["text_span"][1], b)
            ]
            if not pieces:
                valid = False
                break
            sources = [
                Source(page=p["page"], bbox=p["bbox"], native_ref=annotation.id) for p in pieces
            ]
            identifier = f"{grid['id']}:cell:{position['row']}:{position['col']}"
            header = position["row"] == 0
            cells.append(
                Cell(
                    id=identifier,
                    row=position["row"],
                    col=position["col"],
                    raw_text=position["raw_text"],
                    column_header=header,
                    row_header=not header and position["col"] == 0,
                    sources=sources,
                )
            )
            # Cell blocks provide the same native handles and source text spans
            # that ordinary CAD passages use. They are not duplicate passages.
            original = next(
                native_blocks[f"{annotation.id}:part:{i}"]
                for i, p in enumerate(annotation.pieces)
                if p in pieces and f"{annotation.id}:part:{i}" in native_blocks
            )
            for finding in result.findings:
                if original.id in finding.element_ids:
                    finding.element_ids.append(identifier)
            blocks.append(
                Block(
                    id=identifier,
                    kind="table_detail",
                    raw_text=position["raw_text"],
                    sources=sources,
                    attributes={
                        **original.attributes,
                        "cad_source_text_span": [a, b],
                        "cad_grid_id": grid["id"],
                        "cad_grid_position": [position["row"], position["col"]],
                    },
                )
            )
            members.add(annotation.id)
        if not valid:
            member_ids = {c["annotation_id"] for c in grid["cells"]}
            affected = [
                b
                for b in native_blocks.values()
                if b.attributes.get("cad_annotation_id") in member_ids
            ]
            if not affected:
                continue
            result.findings.append(
                Finding(
                    code="CAD_GRID_SELECTED_PAGES_INCOMPLETE",
                    severity="error",
                    message="Only part of a native CAD grid is included in the selected generated pages. Table assembly was withheld.",
                    sources=[s for b in affected for s in b.sources],
                    element_ids=[b.id for b in affected],
                    evidence={"scope": "cad_annotation"},
                )
            )
            continue
        all_sources = list({s.model_dump_json(): s for c in cells for s in c.sources}.values())
        table = Table(
            id=grid["id"],
            page=None,
            num_rows=grid["num_rows"],
            num_cols=grid["num_cols"],
            cells=cells,
            geometry_method="cad_explicit_native_grid_v1",
            caption="CAD native grid (" + grid["layout"] + ")",
        )
        result.table_fragments.append(table)
        result.blocks.extend(blocks)
        result.blocks.append(
            Block(
                id=grid["id"],
                kind="table",
                sources=all_sources,
                attributes={
                    "cad_layout": grid["layout"],
                    "cad_grid_id": grid["id"],
                    "cad_grid_evidence": {k: v for k, v in grid.items() if k != "cells"},
                },
            )
        )
        for block in native_blocks.values():
            if block.attributes.get("cad_annotation_id") in members:
                block.kind = "table_detail"
        result.findings.append(
            Finding(
                code="CAD_NATIVE_GRID_RECONSTRUCTED",
                severity="info",
                message="A complete explicit native line grid supplies column boundaries, one header row and uniquely located cell text. Native strings and generated-page citations are retained; inferred roles are not certified.",
                element_ids=[grid["id"]],
                sources=all_sources,
                evidence={
                    "method": grid["method"],
                    "native_bbox": grid["native_bbox"],
                    "verified": False,
                },
            )
        )
