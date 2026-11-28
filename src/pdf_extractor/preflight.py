"""Full-document native inspection, input validation and physical source mapping."""

from pathlib import Path

import numpy as np
import pymupdf as fitz

from . import page_labels
from .models import Block, Finding, Page, Source


def black_bands(page):
    """A review hint for raster redactions or large dark design elements."""
    pix = page.get_pixmap(dpi=36, colorspace=fitz.csGRAY)
    pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width)
    dark = pixels < 35
    rows = dark.mean(axis=1) > 0.45
    runs, start = [], None
    for y, active in enumerate([*rows, False]):
        if active and start is None:
            start = y
        elif not active and start is not None:
            if y - start >= 2:
                columns = np.where(dark[start:y].mean(axis=0) > 0.5)[0]
                if len(columns):
                    runs.append(
                        (float(columns[0]) * 2, start * 2.0, float(columns[-1] + 1) * 2, y * 2.0)
                    )
            start = None
    return runs if len(runs) >= 2 else []


def box_on_page(page, box):
    rect = fitz.Rect(box)
    if page.rotation:
        rect = rect * page.rotation_matrix
    return tuple(rect)


def inspect(path: Path, password: str | None, working_path: Path):
    pages, blocks, findings = [], [], []
    try:
        document = fitz.open(path)
    except Exception as exc:
        raise ValueError("INVALID_PDF: the PDF reader could not open this file") from exc
    with document:
        if document.needs_pass and (not password or not document.authenticate(password)):
            raise ValueError("PASSWORD_REQUIRED: a valid document password is required")
        if not len(document):
            raise ValueError("EMPTY_PDF: the PDF contains no pages")
        document.save(working_path, garbage=3, deflate=True, encryption=fitz.PDF_ENCRYPT_NONE)
        labels, label_findings = page_labels.read(working_path, len(document))
        findings.extend(label_findings)
        if document.is_repaired:
            findings.append(
                Finding(
                    code="PDF_REPAIRED",
                    message="The reader repaired the PDF. Missing objects cannot be ruled out.",
                )
            )
        acro_kind, acro_ref = document.xref_get_key(document.pdf_catalog(), "AcroForm")
        if acro_kind == "xref":
            xfa_kind, _ = document.xref_get_key(int(acro_ref.split()[0]), "XFA")
            if xfa_kind != "null":
                findings.append(
                    Finding(
                        code="XFA_FORM_REVIEW",
                        message="Dynamic XFA form content needs a separate native XML path; ordinary PDF pages may show only a placeholder.",
                    )
                )
        if document.embfile_count():
            findings.append(
                Finding(
                    code="EMBEDDED_ATTACHMENTS",
                    message="Embedded attachments are not recursively extracted.",
                    evidence={"count": document.embfile_count()},
                )
            )
        if document.get_ocgs():
            findings.append(
                Finding(
                    code="OPTIONAL_CONTENT_LAYERS",
                    message="The PDF has optional layers. Extraction and rendering may expose different visibility states.",
                )
            )
        for number, page in enumerate(document, 1):
            text = page.get_text()
            lines = []
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    spans = line.get("spans", [])
                    if not spans:
                        continue
                    lines.append(
                        {
                            "text": "".join(s["text"] for s in spans),
                            "bbox": box_on_page(page, line["bbox"]),
                            "size": max(s["size"] for s in spans),
                            "bold": any(s["flags"] & 16 for s in spans),
                        }
                    )
            images = page.get_image_info()
            area = sum((fitz.Rect(im["bbox"]) & page.rect).get_area() for im in images)
            invisible = any(
                t.get("type") == 3 or t.get("opacity", 1) == 0 for t in page.get_texttrace()
            )
            if area / max(1, page.rect.get_area()) > 0.5 or (
                not text.strip() and page.get_drawings()
            ):
                bands = black_bands(page)
                if bands:
                    findings.append(
                        Finding(
                            code="BLACK_BANDS_REVIEW",
                            message="Large dark bands may be redactions or design elements. Review visible text and nearby OCR headings. Blacked-out content is not reconstructed.",
                            sources=[Source(page=number, bbox=box) for box in bands],
                            evidence={
                                "band_count": len(bands),
                                "heuristic_not_redaction_certification": True,
                            },
                        )
                    )
            bad = sum(c == "\ufffd" or (ord(c) < 32 and c not in "\n\r\t") for c in text)
            pages.append(
                Page(
                    page=number,
                    width=page.rect.width,
                    height=page.rect.height,
                    rotation=page.rotation,
                    label=labels[number - 1],
                    native_text=text,
                    native_lines=lines,
                    image_coverage=min(1, area / max(1, page.rect.get_area())),
                    image_count=len(images),
                    invisible_text=invisible,
                    bad_character_fraction=bad / max(1, len(text)),
                    status="blank"
                    if not text.strip() and not images and not page.get_drawings()
                    else "pending",
                )
            )
            for index, widget in enumerate(page.widgets() or []):
                value = str(widget.field_value or "")
                blocks.append(
                    Block(
                        id=f"p{number}:field:{index}",
                        kind="form_field",
                        raw_text=f"{widget.field_name}: {value}",
                        sources=[
                            Source(
                                page=number,
                                bbox=box_on_page(page, widget.rect),
                                native_ref=f"widget:{widget.xref}",
                            )
                        ],
                        attributes={
                            "field_name": widget.field_name,
                            "field_value": value,
                            "field_type": widget.field_type_string,
                        },
                    )
                )
            for index, annotation in enumerate(page.annots() or []):
                content = annotation.info.get("content", "")
                if content:
                    blocks.append(
                        Block(
                            id=f"p{number}:annotation:{index}",
                            kind="annotation",
                            raw_text=content,
                            sources=[Source(page=number, bbox=box_on_page(page, annotation.rect))],
                        )
                    )
    return pages, blocks, findings
