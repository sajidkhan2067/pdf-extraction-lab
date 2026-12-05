"""Exact row alignment and lineage for a proposed physical source grid."""

import re
import unicodedata
from collections import defaultdict


def text_key(text):
    text = unicodedata.normalize("NFKC", text)
    # Never equate two adjacent numeric values with their concatenation.
    text = re.sub(r"(?<=\d)\s+(?=\d)", "\x00", text)
    return re.sub(r"\s", "", text)


def rows(cells):
    groups = defaultdict(list)
    for cell in cells:
        if cell.raw_text.strip():
            groups[cell.row].append(cell)
    result = []
    for row, values in sorted(groups.items()):
        key, spans = "", []
        for cell in sorted(values, key=lambda c: c.col):
            value = text_key(cell.raw_text)
            if key and value and key[-1].isdigit() and value[0].isdigit():
                key += "\x00"
            start = len(key)
            key += value
            spans.append((cell, start, len(key)))
        result.append((row, key, spans))
    return result


def align(model, source):
    """Allow cell repartition and blank rows; preserve complete ordered row text."""
    if any(
        re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\ufffd]", c.raw_text) for c in [*model, *source]
    ):
        return None
    old, new = rows(model), rows(source)
    if not old or [r[1] for r in old] != [r[1] for r in new]:
        return None
    lineage, row_map = {}, []
    for (old_row, _, old_spans), (new_row, _, new_spans) in zip(old, new, strict=True):
        row_map.append({"model_row": old_row, "source_row": new_row})
        for cell, start, end in new_spans:
            lineage[cell.id] = [old.id for old, a, b in old_spans if max(a, start) < min(b, end)]
    return {"cell_lineage": lineage, "row_map": row_map, "nonempty_rows_checked": len(old)}
