"""Repair only contiguous numbered notes confirmed by native planar geometry."""

import re


def numbered_notes(annotations):
    """Keep general CAD storage order; repair tightly constrained local lists.

    All candidates must share a layer, owner, text height, zero rotation and
    default extrusion. Numbers must be exactly 1..N in physical top-down order,
    within one aligned, regularly spaced column. This is not sheet reading order.
    """
    output = list(annotations)

    def number(annotation):
        match = re.match(r"^\s*([1-9][0-9]{0,2})[.)]\s+\S", annotation.text)
        if (
            annotation.entity_type == "TEXT"
            and annotation.visible
            and annotation.height
            and annotation.height > 0
            and len(annotation.insert) == 3
            and annotation.extrusion == [0, 0, 1]
            and abs((annotation.rotation or 0) % 360) < 1e-6
            and "\n" not in annotation.text
            and "\r" not in annotation.text
            and match
        ):
            return int(match[1])
        return None

    start = 0
    while start < len(output):
        first = output[start]
        if number(first) is None:
            start += 1
            continue
        stop = start + 1
        while stop < len(output):
            current = output[stop]
            if number(current) is None or (
                current.layout,
                current.layer,
                current.handles[:-1],
                current.height,
            ) != (first.layout, first.layer, first.handles[:-1], first.height):
                break
            stop += 1
        group = output[start:stop]
        arranged = sorted(group, key=lambda a: -a.insert[1])
        height = first.height
        gaps = [a.insert[1] - b.insert[1] for a, b in zip(arranged, arranged[1:], strict=False)]
        if (
            3 <= len(group) <= 64
            and [number(a) for a in arranged] == list(range(1, len(group) + 1))
            and max(a.insert[0] for a in group) - min(a.insert[0] for a in group) <= height / 2
            and max(a.insert[2] for a in group) - min(a.insert[2] for a in group) <= height / 100
            and all(height / 2 <= gap <= height * 4 for gap in gaps)
            and [a.id for a in arranged] != [a.id for a in group]
        ):
            evidence = {
                "method": "numbered_notes_native_geometry_v1",
                "native_group_order": [a.id for a in group],
                "rendition_group_order": [a.id for a in arranged],
                "verified": False,
            }
            for annotation in group:
                annotation.order_derivation = evidence
            output[start:stop] = arranged
        start = stop
    return output
