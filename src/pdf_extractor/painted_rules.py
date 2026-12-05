"""Distinguish painted ruling lines from PDF cell/background rectangles."""

from math import sqrt

import numpy as np
from pdfplumber.utils import obj_to_edges

from . import pdf_backend


def ink(color):
    """Support device gray/RGB/CMYK; unknown and white paints are not evidence."""
    if isinstance(color, (int, float)):
        rgb = [color] * 3
    elif isinstance(color, (tuple, list)) and len(color) in {1, 3, 4}:
        if len(color) == 4:
            c, m, y, k = color
            rgb = [(1 - channel) * (1 - k) for channel in [c, m, y]]
        else:
            rgb = list(color) * (3 if len(color) == 1 else 1)
    else:
        return False
    return all(0 <= value <= 1 for value in rgb) and min(rgb) < 0.98


def edges(page):
    result = []
    for obj in [*page.lines, *page.curves, *page.rects]:
        if obj.get("stroke") and ink(obj.get("stroking_color")):
            result.extend(obj_to_edges(obj))
        elif (
            obj.get("object_type") == "rect"
            and obj.get("fill")
            and ink(obj.get("non_stroking_color"))
        ):
            # Word/Office often paints borders as thin black filled rectangles.
            # The long axis is a rule; end caps and large shading panels are not.
            orientation = (
                "h"
                if obj["height"] <= 2 and obj["width"] >= 3
                else "v"
                if obj["width"] <= 2 and obj["height"] >= 3
                else None
            )
            if orientation:
                result.extend(e for e in obj_to_edges(obj) if e["orientation"] == orientation)
    return result


def find_tables(page):
    painted = edges(page)
    vertical = [e for e in painted if e["orientation"] == "v"]
    horizontal = [e for e in painted if e["orientation"] == "h"]
    if len(vertical) < 2 or len(horizontal) < 2:
        return []
    return page.find_tables(
        {
            "vertical_strategy": "explicit",
            "horizontal_strategy": "explicit",
            "explicit_vertical_lines": vertical,
            "explicit_horizontal_lines": horizontal,
        }
    )


class BorderEvidence:
    """Corroborate cell boundaries against the rendered original, with a pixel cap."""

    def __init__(self, path, page):
        self.path, self.page, self.image = path, page, None
        self.dpi = min(144, 72 * sqrt(12_000_000 / (page.width * page.height)))

    def check(self, boxes):
        if self.dpi < 72 or len(boxes) > 20_000:
            return {"supported": False, "reason": "render_or_grid_limit"}
        if self.image is None:
            self.image = np.asarray(
                pdf_backend.render(self.path, self.page.page, dpi=self.dpi).convert("L")
            )
        h, w = self.image.shape
        sx, sy = w / self.page.width, h / self.page.height
        segments = set()
        for x0, y0, x1, y1 in boxes:
            segments.update(
                (
                    ("h", round(y0, 2), round(x0, 2), round(x1, 2)),
                    ("h", round(y1, 2), round(x0, 2), round(x1, 2)),
                    ("v", round(x0, 2), round(y0, 2), round(y1, 2)),
                    ("v", round(x1, 2), round(y0, 2), round(y1, 2)),
                )
            )
        coverage = []
        for orientation, position, start, end in segments:
            data, along, across = (
                (self.image, sx, sy) if orientation == "h" else (self.image.T, sy, sx)
            )
            # Omit intersections: a crossing rule alone cannot prove a segment.
            a, b = round(start * along) + 2, round(end * along) - 2
            p = round(position * across)
            a, b = max(0, a), min(data.shape[1], b)
            if b - a < 4 or not 0 <= p < data.shape[0]:
                return {"supported": False, "reason": "unresolvable_segment"}
            band = data[max(0, p - 2) : min(data.shape[0], p + 3), a:b].min(axis=0).astype(float)
            distance = max(4, round(2.5 * across))
            adjacent = np.maximum(
                data[max(0, p - distance), a:b], data[min(data.shape[0] - 1, p + distance), a:b]
            ).astype(float)
            coverage.append(float(np.mean((band < 242) & (band + 12 < adjacent))))
        minimum = min(coverage, default=0)
        return {
            "supported": minimum >= 0.85,
            "method": "pdfium_rule_contrast",
            "dpi": round(self.dpi, 3),
            "segments_checked": len(segments),
            "minimum_coverage": round(minimum, 4),
            "required_coverage": 0.85,
        }
