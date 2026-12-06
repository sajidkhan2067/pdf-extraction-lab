"""Selected external facts, native values and citation contracts stay separate."""

import json
import re
from pathlib import Path


def normalized(value):
    # Retain boundaries between numeric tokens; never erase all whitespace.
    return re.sub(r"\s+", " ", value).strip()


def selected_checks(key, manifest, result, records):
    checks = json.loads(Path(__file__).with_name("checks.json").read_text())["checks"]
    results = []
    active = {b.id: b for b in result.blocks if b.active}
    for check in checks:
        if check["source"] != key:
            continue
        annotations = [a for a in manifest.annotations if a.handles == check["handles"]]
        value = normalized(annotations[0].text) if len(annotations) == 1 else None
        passed = value is not None and (
            value == check["expected"] if check["match"] == "exact" else check["expected"] in value
        )
        blocks = [
            b
            for b in active.values()
            if annotations and b.attributes.get("cad_annotation_id") == annotations[0].id
        ]
        quoted = {
            ref["element_id"]: ref
            for record in records
            for ref in record["citations"]
            if ref["element_id"] in {b.id for b in blocks}
        }
        results.append(
            {
                "check_id": check["id"],
                "expected": check["expected"],
                "observed": value,
                "value_passed": bool(passed),
                "canonical_and_citation_passed": bool(blocks)
                and all(
                    b.id in quoted
                    and quoted[b.id]["physical_page"] == b.sources[0].page
                    and quoted[b.id]["document_sha256"] == manifest.source_sha256
                    and quoted[b.id]["rendition_sha256"] == manifest.pdf_sha256
                    for b in blocks
                ),
                "reference_pdf": check["reference_pdf"],
                "reference_page": check["reference_page"],
                "generated_pages": sorted({b.sources[0].page for b in blocks}),
            }
        )
    return results


def preservation(manifest, result):
    active = {b.id: b for b in result.blocks if b.active}
    checked = 0
    for annotation in manifest.annotations:
        for index, piece in enumerate(annotation.pieces):
            block = active[f"{annotation.id}:part:{index}"]
            a, b = piece["text_span"]
            assert block.raw_text == annotation.text[a:b], "Native CAD characters changed"
            assert block.sources[0].page == piece["page"]
            assert block.sources[0].bbox == tuple(piece["bbox"])
            assert block.attributes["cad_text_derivation"] == annotation.text_derivation
            assert block.attributes["cad_order_derivation"] == annotation.order_derivation
            checked += 1
    cells = {c.id: c for table in result.table_fragments for c in table.cells}
    for grid in manifest.grids:
        for cell in grid["cells"]:
            identifier = f"{grid['id']}:cell:{cell['row']}:{cell['col']}"
            if identifier not in cells:
                continue
            assert cells[identifier].raw_text == cell["raw_text"], "Native CAD cell text changed"
    return checked


def order_checks(key, result):
    checks = json.loads(Path(__file__).with_name("checks.json").read_text())["order_checks"]
    output = []
    for check in checks:
        if check["source"] != key:
            continue
        expected = check["handles"]
        observed = [
            b.attributes["cad_entity_handles"]
            for b in result.blocks
            if b.active and b.attributes.get("cad_entity_handles") in expected
        ]
        output.append(
            {
                "check_id": check["id"],
                "passed": observed == expected,
                "expected_handles": expected,
                "observed_handles": observed,
                "reference_pdf": check["reference_pdf"],
                "reference_page": 1,
            }
        )
    return output
