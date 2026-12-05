"""Readable text rendition, explicitly reflowed rather than a drawing-sheet plot."""

import hashlib
import os
import re
from pathlib import Path

from .contracts import MAX_PAGES, CadError, Issue
from .ordering import numbered_notes


def font_path():
    configured = os.environ.get("PDF_LAB_CAD_FONT")
    candidates = (
        [Path(configured)]
        if configured
        else [
            Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
            Path("/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf"),
        ]
    )
    for path in candidates:
        if path.is_file():
            return path
    raise CadError(
        "CAD_FONT_REQUIRED: configure PDF_LAB_CAD_FONT with an approved Unicode TrueType font"
    )


def role(annotation):
    tag = re.sub(r"[^A-Z0-9]", "", annotation.tag.upper())
    if tag in {"TITLE", "DRAWINGTITLE", "SHEETTITLE"}:
        return "title"
    if tag in {"SUBTITLE", "HEADER", "SECTION", "SECTIONTITLE"}:
        return "section_header"
    return "text"


def render(manifest, destination, title):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    path = font_path()
    face = TTFont("CadUnicode", str(path), validate=1)
    pdfmetrics.registerFont(face)
    manifest.font_sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
    visible = [a for a in manifest.annotations if a.visible]
    for value in [title, *(x["name"] for x in manifest.layouts), *(a.text for a in visible)]:
        if any((ord(c) < 32 and c not in "\t\r\n") or c in "\x7f\ufffd" for c in value):
            raise CadError("CAD_TEXT_CONTROL_CHARACTER: text cannot be rendered faithfully")
        missing = sorted(
            {ord(c) for c in value if not c.isspace() and ord(c) not in face.face.charWidths}
        )
        if missing:
            raise CadError(
                "CAD_FONT_GLYPH_MISSING: configure a font covering "
                + ", ".join(f"U+{c:04X}" for c in missing[:20])
            )
    pdf = canvas.Canvas(
        str(destination), pagesize=(595.276, 841.89), invariant=1, pageCompression=1
    )
    pdf.setTitle(title + " - CAD annotation text rendition")
    page, cursor, current = 0, 0.0, None

    def start(layout):
        nonlocal page, cursor, current
        if page:
            pdf.showPage()
        page += 1
        if page > MAX_PAGES:
            raise CadError("CAD_PAGE_LIMIT: text rendition exceeds the page budget")
        current, cursor = layout, 765.0
        layout["pages"].append(page)
        pdf.setFont("CadUnicode", 16)
        pdf.drawString(40, 805, "CAD annotations")
        pdf.setFont("CadUnicode", 10)
        label = "Layout: " + layout["name"]
        if pdfmetrics.stringWidth(label, "CadUnicode", 10) > 515:
            while pdfmetrics.stringWidth(label + "...", "CadUnicode", 10) > 515:
                label = label[:-1]
            label += "..."
        layout["display_label"] = label
        pdf.drawString(40, 785, label)
        pdf.setFont("CadUnicode", 8)
        pdf.drawString(
            40,
            25,
            f"Generated text rendition | PDF page {page} | Original sheet pagination is not implied",
        )

    for layout in manifest.layouts:
        annotations = numbered_notes([a for a in visible if a.layout == layout["name"]])
        repaired_groups = {
            tuple(a.order_derivation["rendition_group_order"])
            for a in annotations
            if a.order_derivation
        }
        for group in sorted(repaired_groups):
            manifest.issues.append(
                Issue(
                    code="CAD_NUMBERED_NOTES_ORDERED",
                    severity="info",
                    message=f"A {len(group)}-item native note list was reordered where its numbering and aligned planar coordinates agree. General CAD reading order remains unverified.",
                    layout=layout["name"],
                )
            )
        if not annotations and not any(i.layout == layout["name"] for i in manifest.issues):
            continue
        start(layout)
        for annotation in annotations:
            kind = role(annotation)
            size = 16 if kind == "title" else 13 if kind == "section_header" else 10
            maximum = max(
                (
                    pdfmetrics.stringWidth(token, "CadUnicode", size)
                    for token in annotation.text.split()
                ),
                default=0,
            )
            if maximum > 515:
                size *= 515 / maximum
                if size < 6:
                    raise CadError(
                        "CAD_TEXT_TOKEN_TOO_WIDE: an unbroken value cannot fit legibly without splitting it"
                    )
            leading, offset = size * 1.5, 0
            text = annotation.text
            while offset < len(text):
                if cursor < 55 + leading:
                    start(current)
                end = offset
                width = 0.0
                while end < len(text) and text[end] not in "\r\n":
                    glyph = "    " if text[end] == "\t" else text[end]
                    added = pdfmetrics.stringWidth(glyph, "CadUnicode", size)
                    if width + added > 515 and end > offset:
                        break
                    width += added
                    end += 1
                if end < len(text) and text[end] not in "\r\n":
                    spaces = list(re.finditer(r"\s", text[offset + 1 : end]))
                    if spaces:
                        end = offset + 1 + spaces[-1].end()
                stop = end
                if end < len(text) and text[end] in "\r\n":
                    end += 1
                    if text[stop:end] == "\r" and end < len(text) and text[end] == "\n":
                        end += 1
                line = text[offset:stop].expandtabs(4)
                pdf.setFont("CadUnicode", size)
                pdf.drawString(40, cursor, line)
                if line.strip():
                    annotation.pieces.append(
                        {
                            "page": page,
                            "bbox": [
                                40.0,
                                841.89 - cursor - size * 1.1,
                                40.0 + max(1, pdfmetrics.stringWidth(line, "CadUnicode", size)),
                                841.89 - cursor + size * 0.35,
                            ],
                            "text_span": [offset, end],
                            "role_hint": kind,
                        }
                    )
                offset, cursor = max(end, offset + 1), cursor - leading
            cursor -= 8
    pdf.save()
    # Keep each native annotation together on a page, including its original
    # whitespace, rather than making PDF line wrapping into semantic boundaries.
    for annotation in visible:
        grouped = {}
        for piece in annotation.pieces:
            prior = grouped.get(piece["page"])
            if prior is None:
                grouped[piece["page"]] = piece.copy()
            else:
                a, b = prior["bbox"], piece["bbox"]
                prior["bbox"] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]
                prior["text_span"] = [prior["text_span"][0], piece["text_span"][1]]
        annotation.pieces = list(grouped.values())
    manifest.pdf_sha256 = hashlib.sha256(destination.read_bytes()).hexdigest()
