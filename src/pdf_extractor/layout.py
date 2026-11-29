"""Reading order, source glyph restoration, furniture and heading evidence."""

import re
import unicodedata
from collections import Counter, defaultdict

from . import pdf_backend
from .models import Block, Finding, Source


def canonical(text):
    return " ".join(unicodedata.normalize("NFKC", text).split())


def tokens(text):
    return Counter(re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold()))


def bounds(block):
    return next((s.bbox for s in block.sources if s.bbox), (0, 0, 0, 0))


def language(text):
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 10:
        return "und"
    if sum("\u4e00" <= c <= "\u9fff" for c in letters) > len(letters) * 0.3:
        return "zh"
    if sum("\u0400" <= c <= "\u04ff" for c in letters) > len(letters) * 0.3:
        return "cyrillic"
    if re.search(r"\b(the|and|this|with|device|for|shall|patient)\b", text, re.I):
        return "en"
    return "und"


def restore_native(blocks, tables, pages):
    findings = []
    page_index = {p.page: p for p in pages}
    for obj in [*blocks, *(c for t in tables for c in t.cells)]:
        source = next((s for s in obj.sources if s.page and s.bbox), None)
        page = page_index.get(source.page) if source else None
        if not page or page.invisible_text or page.bad_character_fraction > 0.01:
            continue
        x0, y0, x1, y1 = source.bbox
        lines = [
            line
            for line in page.native_lines
            if x0 - 2 <= (line["bbox"][0] + line["bbox"][2]) / 2 <= x1 + 2
            and y0 - 2 <= (line["bbox"][1] + line["bbox"][3]) / 2 <= y1 + 2
        ]
        raw = " ".join(line["text"] for line in lines)

        def alnum(s):
            return re.sub(r"[^\w]", "", unicodedata.normalize("NFKC", s).casefold())

        if raw and obj.raw_text and alnum(raw) == alnum(obj.raw_text) and raw != obj.raw_text:
            if isinstance(obj, Block):
                obj.attributes["text_before_native_restore"] = obj.raw_text
            else:
                obj.parser_text = obj.raw_text
            obj.raw_text = raw
            findings.append(
                Finding(
                    code="SOURCE_GLYPHS_RESTORED",
                    severity="info",
                    message="Matching native glyph evidence restored source punctuation or spacing; parser text is retained.",
                    sources=[source],
                    element_ids=[obj.id],
                )
            )
        if isinstance(obj, Block) and lines:
            obj.attributes.update(
                font_size=max(line["size"] for line in lines),
                bold=any(line["bold"] for line in lines),
            )
    return findings


def _xy(items):
    if len(items) < 3:
        return sorted(items, key=lambda b: (bounds(b)[1], bounds(b)[0]))
    intervals = sorted((bounds(b)[0], bounds(b)[2]) for b in items if bounds(b)[2] > bounds(b)[0])
    gaps, edge = [], intervals[0][1] if intervals else 0
    for start, end in intervals[1:]:
        if start - edge > 16:
            gaps.append((edge, start))
        edge = max(edge, end)
    if gaps:
        left, right = max(gaps, key=lambda g: g[1] - g[0])
        cut = (left + right) / 2
        a = [b for b in items if bounds(b)[2] <= cut]
        z = [b for b in items if bounds(b)[0] >= cut]
        if a and z and len(a) + len(z) == len(items):
            return _xy(a) + _xy(z)
    return sorted(items, key=lambda b: (bounds(b)[1], bounds(b)[0]))


def order_blocks(blocks, pages):
    """Preserve spanning bands, recursively order disjoint column regions."""
    findings, output = [], []
    page_index = {p.page: p for p in pages}
    by_page = defaultdict(list)
    native = []
    for b in blocks:
        p = next((s.page for s in b.sources if s.page), None)
        (by_page[p] if p else native).append(b)
    repeated = Counter()
    native_repeated = Counter()
    for page in pages:
        native_repeated.update(
            {
                canonical(line["text"]).casefold()
                for line in page.native_lines
                if line["text"].strip()
                and (line["bbox"][1] < page.height * 0.1 or line["bbox"][3] > page.height * 0.9)
            }
        )
    for p, group in by_page.items():
        page = page_index[p]
        repeated.update(
            {
                canonical(b.raw_text).casefold()
                for b in group
                if b.raw_text
                and (bounds(b)[1] < page.height * 0.1 or bounds(b)[3] > page.height * 0.9)
            }
        )
    for p, group in sorted(by_page.items()):
        page = page_index[p]
        header_images = [
            bounds(b)
            for b in group
            if b.active
            and b.kind == "picture"
            and bounds(b)[3] < page.height * 0.15
            and bounds(b)[2] - bounds(b)[0] < page.width * 0.4
        ]
        for b in group:
            if b.kind == "document_status":
                b.furniture = False
                continue
            box = bounds(b)
            if b.kind == "text" and any(
                image[0] - 2 <= box[0] <= box[2] <= image[2] + 2
                and image[1] - 2 <= box[1] <= box[3] <= image[3] + 2
                for image in header_images
            ):
                b.furniture = True
                b.attributes["furniture_evidence"] = "text_inside_small_header_image"
            if b.kind in {"page_header", "page_footer", "page_number"} or (
                len(pages) >= 3
                and max(
                    repeated[canonical(b.raw_text).casefold()],
                    native_repeated[canonical(b.raw_text).casefold()],
                )
                >= 3
                and (box[1] < page.height * 0.1 or box[3] > page.height * 0.9)
            ):
                b.furniture = True
        body = [b for b in group if b.active and not b.furniture]
        full = sorted(
            [b for b in body if bounds(b)[2] - bounds(b)[0] > page.width * 0.76],
            key=lambda b: bounds(b)[1],
        )
        remaining = [b for b in body if b not in full]
        arranged = []
        for barrier in full:
            before = [
                b for b in remaining if (bounds(b)[1] + bounds(b)[3]) / 2 < bounds(barrier)[1]
            ]
            arranged.extend(_xy(before))
            remaining = [b for b in remaining if b not in before]
            arranged.append(barrier)
        arranged.extend(_xy(remaining))
        if [b.id for b in body] != [b.id for b in arranged]:
            findings.append(
                Finding(
                    code="READING_ORDER_REPAIRED",
                    severity="info",
                    message="Geometry reordered column regions around spanning bands. Check sidebars and overlapping regions.",
                    sources=[Source(page=p)],
                )
            )
        output.extend(arranged + [b for b in group if b.furniture or not b.active])
    output.extend(native)
    return output, findings


def outline_hints(path, blocks):
    outline = pdf_backend.outline(path)
    index = {(p, canonical(t).casefold()): level for level, t, p in outline}
    for b in blocks:
        for s in b.sources:
            level = index.get((s.page, canonical(b.raw_text).casefold()))
            if level:
                b.kind, b.level = "section_header", level
                b.attributes["heading_evidence"] = "pdf_outline"


def assemble_sections(blocks, title, processed_pages):
    from .models import Section

    root = Section(id="root", title=title, level=0, parent_id=None, path=[title])
    sections, stack, findings = [root], [root], []
    previous_page = None
    for block in blocks:
        if not block.active or block.furniture:
            continue
        page = next((s.page for s in block.sources if s.page), None)
        if (
            page
            and previous_page
            and page > previous_page + 1
            and any(p not in processed_pages for p in range(previous_page + 1, page))
        ):
            stack = [root]
            findings.append(
                Finding(
                    code="SECTION_CONTEXT_GAP",
                    message="Unprocessed intervening pages may contain heading changes. Unknown section context was reset.",
                    sources=[Source(page=page)],
                )
            )
        if page:
            previous_page = page
        if block.kind in {"title", "section_header"} and block.raw_text.strip():
            number = re.match(r"^(\d+(?:\.\d+)*)(?:[.)]?\s+)", block.raw_text)
            level = len(number[1].split(".")) if number else block.level or 1
            block.level = level
            while len(stack) > 1 and stack[-1].level >= level:
                stack.pop()
            if level > stack[-1].level + 1:
                findings.append(
                    Finding(
                        code="HEADING_LEVEL_GAP",
                        message="The detected heading skips a hierarchy level; parentage needs review.",
                        sources=block.sources,
                        element_ids=[block.id],
                    )
                )
            section = Section(
                id="section:" + block.id,
                title=block.raw_text,
                level=level,
                parent_id=stack[-1].id,
                path=stack[-1].path + [block.raw_text],
            )
            sections.append(section)
            stack.append(section)
        block.section_id, block.section_path = stack[-1].id, stack[-1].path.copy()
        block.language = language(block.raw_text)
        stack[-1].block_ids.append(block.id)
        if page and page not in stack[-1].pages:
            stack[-1].pages.append(page)
    return sections, findings


def paragraph_links(blocks):
    body = [
        b
        for b in blocks
        if b.active and not b.furniture and b.kind == "text" and b.raw_text.strip()
    ]
    links = []
    for a, b in zip(body, body[1:], strict=False):
        pa = next((s.page for s in a.sources if s.page), None)
        pb = next((s.page for s in b.sources if s.page), None)
        if (
            pa
            and pb == pa + 1
            and a.section_id == b.section_id
            and not re.search(r"[.!?:]\s*$", a.raw_text)
            and b.raw_text.lstrip()[:1].islower()
        ):
            links.append(
                {
                    "from": a.id,
                    "to": b.id,
                    "method": "adjacent_page_text_evidence",
                    "verified": False,
                }
            )
    return links
