"""Explicit text membership for supported orthographic rectangular viewports."""

import math

from .contracts import MAX_ANNOTATIONS, MAX_CHARACTERS, CadError, Issue


def expand(doc, manifest):
    from ezdxf.math import Vec3

    native = [a for a in manifest.annotations if a.layout == "Model" and a.visible]
    layout_names = {item["name"] for item in manifest.layouts}
    source_grids = list(manifest.grids)
    for layout in doc.layouts:
        if layout.name == "Model" or layout.name not in layout_names:
            continue
        for vp in layout.query("VIEWPORT"):
            if vp.dxf.get("id", 1) <= 1:
                continue
            flags = vp.dxf.get("flags", 0)
            info = {
                "handle": vp.dxf.handle,
                "layout": layout.name,
                "native_status": vp.dxf.get("status", 0),
                "flags": flags,
                "method": "orthographic_rectangular_text_membership_v1",
                "members": [],
                "partial_annotation_ids": [],
                "bounds_unavailable": [],
                "source_layout": "Model",
                "verified": False,
            }
            manifest.viewports.append(info)
            if vp.dxf.get("status", 0) <= 0 or flags & 131072:
                info["status"] = "off"
                continue
            direction = vp.dxf.get("view_direction_vector", Vec3(0, 0, 1))
            unsupported = (
                flags & (1 | 2 | 4 | 65536)
                or vp.dxf.get("clipping_boundary_handle", "0") not in {"0", "", None}
                or abs(direction.x) > 1e-8
                or abs(direction.y) > 1e-8
                or direction.z <= 0
                or vp.dxf.get("width", 0) <= 0
                or vp.dxf.get("height", 0) <= 0
                or vp.dxf.get("view_height", 0) <= 0
            )
            if unsupported:
                info["status"] = "unsupported"
                manifest.issues.append(
                    Issue(
                        code="CAD_VIEWPORT_NOT_EXPANDED",
                        layout=layout.name,
                        handles=[vp.dxf.handle],
                        message="Perspective, non-top view, clipping planes, nonrectangular clipping or invalid viewport geometry is unsupported. Model annotations remain available separately.",
                    )
                )
                continue
            matrix = vp.get_transformation_matrix()
            if not all(math.isfinite(v) for v in matrix):
                raise CadError("CAD_NONFINITE_GEOMETRY: invalid viewport transformation")
            center, width, height = vp.dxf.center, vp.dxf.width, vp.dxf.height
            clip = [
                center.x - width / 2,
                center.y - height / 2,
                center.x + width / 2,
                center.y + height / 2,
            ]
            info.update(
                matrix=list(matrix), clip_rectangle=clip, frozen_layers=list(vp.frozen_layers)
            )
            cloned = {}
            for annotation in native:
                layer = doc.layers.get(annotation.layer) if annotation.layer in doc.layers else None
                if annotation.layer.casefold() in {n.casefold() for n in vp.frozen_layers} or (
                    layer and not layer.dxf.get("plot", 1)
                ):
                    continue
                if not annotation.bounds:
                    info["bounds_unavailable"].append(annotation.id)
                    continue
                x0, y0, x1, y1 = annotation.bounds
                points = [
                    matrix.transform(Vec3(x, y, 0))
                    for x, y in [(x0, y0), (x0, y1), (x1, y0), (x1, y1)]
                ]
                box = [
                    min(p.x for p in points),
                    min(p.y for p in points),
                    max(p.x for p in points),
                    max(p.y for p in points),
                ]
                if box[2] < clip[0] or box[0] > clip[2] or box[3] < clip[1] or box[1] > clip[3]:
                    continue
                margin = abs((annotation.height or 0) * vp.get_scale())
                if not (
                    clip[0] + margin < box[0]
                    and clip[1] + margin < box[1]
                    and box[2] < clip[2] - margin
                    and box[3] < clip[3] - margin
                ):
                    info["partial_annotation_ids"].append(annotation.id)
                    continue
                clone = annotation.model_copy(deep=True)
                clone.id = f"cad:viewport:{vp.dxf.handle}:{annotation.id}"
                clone.layout, clone.pieces = layout.name, []
                clone.handles = [f"viewport:{vp.dxf.handle}", *annotation.handles]
                clone.viewport = {
                    "source_annotation_id": annotation.id,
                    "handle": vp.dxf.handle,
                    "source_layout": "Model",
                    "paper_bounds": box,
                    "bounds_method": "estimated_text_bounds_with_one_height_margin",
                }
                manifest.annotations.append(clone)
                cloned[annotation.id] = clone.id
                info["members"].append(
                    {
                        "source_annotation_id": annotation.id,
                        "annotation_id": clone.id,
                        "paper_bounds": box,
                    }
                )
            for grid in source_grids:
                if grid["layout"] == "Model" and all(
                    c["annotation_id"] in cloned for c in grid["cells"]
                ):
                    copy = {
                        **grid,
                        "id": f"{grid['id']}:viewport:{vp.dxf.handle}",
                        "layout": layout.name,
                        "viewport_handle": vp.dxf.handle,
                        "cells": [
                            {**c, "annotation_id": cloned[c["annotation_id"]]}
                            for c in grid["cells"]
                        ],
                    }
                    manifest.grids.append(copy)
            info["status"] = (
                "partial"
                if info["partial_annotation_ids"] or info["bounds_unavailable"]
                else "mapped"
            )
            manifest.issues.append(
                Issue(
                    code="CAD_VIEWPORT_PARTIAL_TEXT"
                    if info["status"] == "partial"
                    else "CAD_VIEWPORT_TEXT_MAPPED",
                    severity="error" if info["status"] == "partial" else "info",
                    layout=layout.name,
                    handles=[vp.dxf.handle],
                    message="Native model annotations were mapped through a rectangular orthographic viewport. Partial or uncertain text was withheld from the sheet view; the full Model inventory remains available. This is text membership, not a CAD plot.",
                )
            )
            if (
                len(manifest.annotations) > MAX_ANNOTATIONS
                or sum(len(a.text) for a in manifest.annotations) > MAX_CHARACTERS
            ):
                raise CadError("CAD_TEXT_LIMIT: viewport expansion exceeds the annotation budget")
    # Overlapping opaque viewports can conceal text. Per-window membership is
    # still evidence, but it does not establish composite sheet visibility.
    mapped = [v for v in manifest.viewports if v["status"] in {"mapped", "partial"}]
    for index, first in enumerate(mapped):
        for second in mapped[index + 1 :]:
            if first["layout"] != second["layout"]:
                continue
            a, b = first["clip_rectangle"], second["clip_rectangle"]
            if min(a[2], b[2]) > max(a[0], b[0]) and min(a[3], b[3]) > max(a[1], b[1]):
                manifest.issues.append(
                    Issue(
                        code="CAD_VIEWPORT_OVERLAP_UNRESOLVED",
                        layout=first["layout"],
                        handles=[first["handle"], second["handle"]],
                        message="Overlapping viewport membership is retained, but composite visibility/occlusion is unresolved.",
                    )
                )
    # Missing model content remains missing in each dependent sheet view.
    model_errors = [i for i in manifest.issues if i.layout == "Model" and i.severity == "error"]
    for info in mapped:
        targets = {m["source_annotation_id"]: m["annotation_id"] for m in info["members"]}
        for issue in model_errors:
            ids = [targets[i] for i in issue.annotation_ids if i in targets]
            if issue.annotation_ids and not ids:
                continue
            manifest.issues.append(
                issue.model_copy(update={"layout": info["layout"], "annotation_ids": ids})
            )
