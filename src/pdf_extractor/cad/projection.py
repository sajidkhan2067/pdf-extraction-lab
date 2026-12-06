"""Preserve native CAD values; retain Docling predictions as separate evidence."""

import re

from ..models import Block, Finding, Source


def key(text):
    text = re.sub(r"(?<=\d)\s+(?=\d)", "\x00", text)
    return re.sub(r"\s", "", text)


def apply(result, manifest):
    parsed = [b for b in result.blocks if b.active]
    for block in result.blocks:
        block.active = False
        block.attributes["cad_parser_evidence_retained"] = True
    result.table_fragments, result.tables = [], []
    pages = {p.page: p for p in result.pages if p.status != "excluded"}
    blocks = []
    for layout in manifest.layouts:
        selected = [p for p in layout["pages"] if p in pages]
        if selected:
            page = selected[0]
            blocks.append(
                Block(
                    id=f"cad:layout:{page}",
                    kind="section_header",
                    level=1,
                    raw_text=layout["display_label"],
                    sources=[
                        Source(
                            page=page,
                            bbox=(40, 43, 555, 68),
                            native_ref=f"cad:layout:{layout['name']}",
                        )
                    ],
                    attributes={
                        "cad_layout": layout["name"],
                        "role_evidence": "generated_layout_label",
                    },
                )
            )
    for annotation in manifest.annotations:
        if not annotation.visible:
            continue
        for i, piece in enumerate(annotation.pieces):
            page, box = piece["page"], piece["bbox"]
            if page not in pages:
                continue
            a, b = piece["text_span"]
            text = annotation.text[a:b]
            identifier = f"{annotation.id}:part:{i}"
            source = Source(page=page, bbox=box, native_ref=annotation.id)
            nearby = [
                line["text"]
                for line in pages[page].native_lines
                if box[0] - 1 <= (line["bbox"][0] + line["bbox"][2]) / 2 <= box[2] + 1
                and box[1] - 1 <= (line["bbox"][1] + line["bbox"][3]) / 2 <= box[3] + 1
            ]
            if key(" ".join(nearby)) != key(text):
                result.findings.append(
                    Finding(
                        code="CAD_RENDITION_TEXT_DISAGREEMENT",
                        severity="error",
                        message="Native CAD text and the generated PDF text layer disagree. Native values are retained, with this region blocked for Q/A.",
                        element_ids=[identifier],
                        sources=[source],
                        evidence={"scope": "cad_annotation"},
                    )
                )
            predictions = [
                p
                for p in parsed
                if key(p.raw_text) == key(text)
                and any(
                    s.page == page
                    and s.bbox
                    and s.bbox[0] - 2 <= (box[0] + box[2]) / 2 <= s.bbox[2] + 2
                    and s.bbox[1] - 2 <= (box[1] + box[3]) / 2 <= s.bbox[3] + 2
                    for s in p.sources
                )
            ]
            hint = piece["role_hint"]
            evidence = "attribute_tag_hint" if hint != "text" else "native_cad_annotation"
            level = 2 if hint == "section_header" else None
            if (
                hint == "text"
                and len(predictions) == 1
                and predictions[0].kind in {"title", "section_header"}
            ):
                hint, level = predictions[0].kind, predictions[0].level
                evidence = "docling_on_text_rendition"
            block = Block(
                id=identifier,
                kind=hint,
                level=level,
                raw_text=text,
                sources=[source],
                attributes={
                    "cad_annotation_id": annotation.id,
                    "cad_layout": annotation.layout,
                    "cad_entity_handles": annotation.handles,
                    "cad_layer": annotation.layer,
                    "cad_attribute_tag": annotation.tag,
                    "cad_source_text_span": [a, b],
                    "cad_text_derivation": annotation.text_derivation,
                    "cad_order_derivation": annotation.order_derivation,
                    "cad_viewport": annotation.viewport,
                    "role_evidence": evidence,
                    "role_verified": False,
                    "docling_prediction_ids": [p.id for p in predictions],
                },
            )
            blocks.append(block)
    result.blocks.extend(blocks)
    from .grid_projection import apply as project_grids

    project_grids(result, manifest)
    for issue in manifest.issues:
        if issue.annotation_ids:
            targets = [
                b
                for b in result.blocks
                if b.active and b.attributes.get("cad_annotation_id") in issue.annotation_ids
            ]
            if targets:
                result.findings.append(
                    Finding(
                        code=issue.code,
                        severity=issue.severity,
                        message=issue.message,
                        element_ids=[b.id for b in targets],
                        sources=[s for b in targets for s in b.sources],
                        evidence={
                            "scope": "cad_annotation",
                            "layout": issue.layout,
                            "entity_handles": issue.handles,
                        },
                    )
                )
            continue
        affected = [
            p
            for layout in manifest.layouts
            if issue.layout is None or layout["name"] == issue.layout
            for p in layout["pages"]
            if p in pages
        ]
        if affected or issue.layout is None:
            result.findings.append(
                Finding(
                    code=issue.code,
                    severity=issue.severity,
                    message=issue.message,
                    sources=[Source(page=p) for p in affected],
                    evidence={"layout": issue.layout, "entity_handles": issue.handles},
                )
            )
    result.findings.append(
        Finding(
            code="CAD_HIERARCHY_UNVERIFIED",
            severity="warning",
            message="CAD entity order is not a guaranteed reading order. Heading roles use attribute-tag hints or Docling on the reflowed text rendition; original drawing hierarchy is not established.",
        )
    )
    result.findings.append(
        Finding(
            code="CAD_TEXT_RENDITION",
            severity="info",
            message="PDF citations refer to generated annotation text pages. CAD layouts and entity handles are retained separately. Drawing appearance, sheet placement and geometry are not reproduced.",
            evidence={"manifest": "cad/manifest.json", "verified": False},
        )
    )
