"""Evidence-based corrections for captions and text inside source figures."""

import re

from .layout import bounds, canonical
from .models import Finding

CAPTION = re.compile(r"^(Table|Figure|Fig\.)\s+([A-Z]?\d+(?:\.\d+)*[a-z]?|[IVXLC]+)[.:]\s+", re.I)
NUMBERED_HEADING = re.compile(r"^\d+(?:\.\d+)*[.)]?\s+")


def _same_page(a, b):
    return bool({s.page for s in a.sources if s.page} & {s.page for s in b.sources if s.page})


def _near_caption(block, box):
    x0, y0, x1, y1 = bounds(block)
    overlap = max(0, min(x1, box[2]) - max(x0, box[0]))
    width = min(x1 - x0, box[2] - box[0])
    gap = min(abs(y1 - box[1]), abs(y0 - box[3]))
    return width > 0 and overlap / width >= 0.4 and gap <= 65


def repair(blocks, tables):
    findings = []
    for block in blocks:
        ancestors = block.attributes.get("native_structure", {}).get("ancestors", [])
        containers = [a for a in ancestors if a.get("label") == "table"]
        if not containers:
            continue
        block.attributes["parent_table_ref"] = containers[-1]["ref"]
        if block.kind not in {"table", "picture", "caption"}:
            block.attributes.setdefault("parser_label", block.kind)
            block.kind, block.level = "table_detail", None
        elif block.kind == "table":
            findings.append(
                Finding(
                    code="NESTED_TABLE_STRUCTURE_UNVERIFIED",
                    severity="error",
                    message="A table is nested inside another native table. Its source graph is retained; flattened row/header relationships require review.",
                    sources=block.sources,
                    element_ids=[block.id],
                )
            )
    pictures = [b for b in blocks if b.active and b.kind == "picture"]
    by_id = {b.id: b for b in blocks}
    for block in blocks:
        match = CAPTION.match(block.raw_text.strip())
        if not block.active or block.kind not in {"text", "section_header"} or not match:
            continue
        if len(block.raw_text) > 800:
            continue
        if match[1].casefold() == "table":
            targets = [
                t.bbox for t in tables if t.bbox and any(s.page == t.page for s in block.sources)
            ]
        else:
            targets = [bounds(p) for p in pictures if _same_page(block, p)]
        if any(_near_caption(block, box) for box in targets):
            block.attributes.setdefault("parser_label", block.kind)
            block.kind, block.level = "caption", None
            findings.append(
                Finding(
                    code="CAPTION_ROLE_REPAIRED",
                    severity="info",
                    message="A caption prefix and adjacent source visual identify a caption rather than a section heading. The parser role is retained.",
                    sources=block.sources,
                    element_ids=[block.id],
                )
            )
    for block in blocks:
        if block.kind in {"formula", "equation"}:
            block.attributes["processing_mode"] = "formula_unverified"
            candidate = block.attributes.get("formula_candidate")
            if candidate:
                # Only an omission hint. LaTeX grouping, equation numbers and
                # inline math prevent this from being semantic validation.
                literals = set(re.findall(r"\d{2,}(?:[.,]\d+)*", block.raw_text))
                compact = re.sub(r"\s+", "", candidate["latex"])
                missing = sorted(value for value in literals if value not in compact)
                if missing:
                    candidate["missing_source_numeric_literals"] = missing
                    findings.append(
                        Finding(
                            code="FORMULA_CANDIDATE_OMISSION",
                            message="Some source numeric literals are absent from the formula candidate. Compare the original region; formatting and equation labels can also differ. This check does not validate mathematical meaning.",
                            sources=block.sources,
                            element_ids=[block.id],
                            evidence={"missing_source_numeric_literals": missing},
                        )
                    )
        parent = by_id.get(block.attributes.get("parent_figure"))
        if (
            not parent
            and block.kind == "section_header"
            and not NUMBERED_HEADING.match(block.raw_text)
        ):
            label = canonical(block.raw_text).casefold()
            repeated_numbered = any(
                other.kind == "section_header"
                and _same_page(block, other)
                and NUMBERED_HEADING.match(other.raw_text)
                and canonical(NUMBERED_HEADING.sub("", other.raw_text)).casefold() == label
                for other in blocks
            )
            if repeated_numbered:
                for picture in pictures:
                    if not _same_page(block, picture):
                        continue
                    box, visual = bounds(block), bounds(picture)
                    overlap = max(0, min(box[2], visual[2]) - max(box[0], visual[0]))
                    if overlap > 0 and visual[1] - 25 <= box[1] and box[3] <= visual[3] + 3:
                        parent = picture
                        break
        if parent and block.kind in {"text", "section_header", "list_item", "formula", "equation"}:
            block.attributes.setdefault("parser_label", block.kind)
            block.attributes["parent_figure"] = parent.id
            block.attributes["processing_mode"] = "figure_text_unverified"
            block.kind, block.level = "figure_text", None
            findings.append(
                Finding(
                    code="FIGURE_TEXT_ISOLATED",
                    severity="info",
                    message="Text inside a source figure is retained with that figure, without creating body sections. Visual text requires review before automatic Q/A.",
                    sources=block.sources,
                    element_ids=[block.id],
                )
            )
    return findings
