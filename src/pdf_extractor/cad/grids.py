"""Recover complete rectangular native line grids without guessing missing cells."""

import re
from collections import defaultdict

from .contracts import Issue


def header_tokens(text):
    return [(m.group(), list(m.span())) for m in re.finditer(r"[^\s]+(?:[ \t][^\s]+)*", text)]


def recover(manifest):
    vertical, horizontal = defaultdict(list), defaultdict(list)
    for rule in manifest.grid_rules:
        a, b = rule["start"], rule["end"]
        if abs(a[0] - b[0]) < 1e-8 and abs(a[1] - b[1]) > 1e-8:
            key = (rule["layout"], round(min(a[1], b[1]), 6), round(max(a[1], b[1]), 6))
            vertical[key].append(rule)
        elif abs(a[1] - b[1]) < 1e-8:
            horizontal[rule["layout"]].append(rule)
    accepted = set()
    for (layout, bottom, top), rules in sorted(vertical.items()):
        xs = sorted({round(r["start"][0], 6) for r in rules})
        if not 3 <= len(xs) <= 129:
            continue
        hs = [
            r
            for r in horizontal[layout]
            if abs(min(r["start"][0], r["end"][0]) - xs[0]) < 1e-5
            and abs(max(r["start"][0], r["end"][0]) - xs[-1]) < 1e-5
            and bottom - 1e-5 <= r["start"][1] <= top + 1e-5
        ]
        ys = sorted({round(r["start"][1], 6) for r in hs}, reverse=True)
        if not 3 <= len(ys) <= 513 or abs(ys[0] - top) > 1e-5 or abs(ys[-1] - bottom) > 1e-5:
            continue
        if (len(xs) - 1) * (len(ys) - 1) > 20_000:
            continue
        candidates = [
            a
            for a in manifest.annotations
            if a.visible
            and a.layout == layout
            and len(a.insert) == 3
            and a.extrusion == [0, 0, 1]
            and abs((a.rotation or 0) % 360) < 1e-6
            and xs[0] < a.insert[0] < xs[-1]
            and bottom < a.insert[1] < top
        ]
        if len(candidates) < 6:
            continue
        ncols, nrows = len(xs) - 1, len(ys) - 1
        cells, headers, failed = {}, None, False
        for annotation in candidates:
            x, y = annotation.insert[:2]
            rows = [r for r in range(nrows) if ys[r + 1] + 1e-6 < y < ys[r] - 1e-6]
            cols = [c for c in range(ncols) if xs[c] + 1e-6 < x < xs[c + 1] - 1e-6]
            tokens = header_tokens(annotation.text)
            if (
                rows == [0]
                and len(tokens) == ncols
                and not any(re.fullmatch(r"[\d\W]+", text) for text, _ in tokens)
            ):
                if headers is not None:
                    failed = True
                headers = [
                    {
                        "row": 0,
                        "col": c,
                        "annotation_id": annotation.id,
                        "text_span": span,
                        "raw_text": text,
                    }
                    for c, (text, span) in enumerate(tokens)
                ]
                continue
            if len(rows) != 1 or len(cols) != 1:
                failed = True
                continue
            position = rows[0], cols[0]
            if position in cells:
                failed = True
            cells[position] = {
                "row": position[0],
                "col": position[1],
                "annotation_id": annotation.id,
                "text_span": [0, len(annotation.text)],
                "raw_text": annotation.text,
            }
        body_coverage = len({(r, c) for r, c in cells if r > 0}) / ((nrows - 1) * ncols)
        if headers is None and body_coverage < 0.8:
            continue
        if (
            headers is None
            or failed
            or set(cells) != {(r, c) for r in range(1, nrows) for c in range(ncols)}
        ):
            manifest.issues.append(
                Issue(
                    code="CAD_NATIVE_GRID_AMBIGUOUS",
                    layout=layout,
                    annotation_ids=[a.id for a in candidates],
                    message="An explicit ruled CAD grid has ambiguous headers, missing cells or colliding anchors. Relationship recovery was withheld; native text is retained.",
                )
            )
            continue
        identities = {a.id for a in candidates}
        if identities & accepted:
            continue
        accepted.update(identities)
        manifest.grids.append(
            {
                "id": f"cad:grid:{len(manifest.grids):04}",
                "layout": layout,
                "num_rows": nrows,
                "num_cols": ncols,
                "native_bbox": [xs[0], bottom, xs[-1], top],
                "x_boundaries": xs,
                "y_boundaries": ys,
                "rule_handles": [r["handles"] for r in [*rules, *hs]],
                "cells": [*headers, *(cells[k] for k in sorted(cells))],
                "method": "complete_native_line_grid_v1",
                "verified": False,
            }
        )
