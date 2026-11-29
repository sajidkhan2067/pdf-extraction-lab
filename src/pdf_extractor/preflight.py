"""Full-document native inspection, input validation and physical source mapping."""

import logging
from contextlib import closing
from pathlib import Path

import numpy as np

from . import page_labels, pdf_backend
from .models import Block, Finding, Page, Source


def black_bands(path, number):
    """A review hint for raster redactions or large dark design elements."""
    pixels = np.asarray(pdf_backend.render(path, number, dpi=36).convert("L"))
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


def _extras(document, number, geometry):
    """Read AcroForm values and textual annotations without running actions."""
    blocks = []
    page = document.pages[number - 1]
    crop = geometry["pdf_crop_box"]
    rotation = geometry["rotation"]
    for index, reference in enumerate(page.get("/Annots", [])):
        item = reference.get_object()
        box = item.get("/Rect")
        source = Source(
            page=number,
            bbox=pdf_backend.display_box(tuple(float(v) for v in box), crop, rotation)
            if box
            else None,
            native_ref=f"annotation:{getattr(reference, 'idnum', index)}",
        )
        if item.get("/Subtype") == "/Widget":
            field = item
            seen = set()
            names, value, kind = [], None, None
            flags = None
            while field is not None and id(field) not in seen:
                seen.add(id(field))
                if field.get("/T") is not None:
                    names.append(str(field["/T"]))
                value = value if value is not None else field.get("/V")
                kind = kind if kind is not None else field.get("/FT")
                flags = flags if flags is not None else field.get("/Ff")
                parent = field.get("/Parent")
                field = parent.get_object() if parent else None
            if hasattr(value, "get_object"):
                value = value.get_object()
            name = ".".join(reversed(names))
            blocks.append(
                Block(
                    id=f"p{number}:field:{index}",
                    kind="form_field",
                    raw_text=f"{name}: {value if value is not None else ''}",
                    sources=[source],
                    attributes={
                        "field_name": str(name or ""),
                        "field_value": str(value if value is not None else ""),
                        "field_type": str(kind or ""),
                        "field_flags": int(flags or 0),
                        "appearance_state": str(item.get("/AS", "")),
                    },
                )
            )
        elif item.get("/Contents"):
            blocks.append(
                Block(
                    id=f"p{number}:annotation:{index}",
                    kind="annotation",
                    raw_text=str(item["/Contents"]),
                    sources=[source],
                )
            )
    return blocks


def _inspect(path: Path, password: str | None, working_path: Path):
    pages, blocks, findings = [], [], []
    document = pdf_backend.working_copy(path, working_path, password)
    labels, label_findings = page_labels.read(working_path, len(document.pages))
    findings.extend(label_findings)
    root = document.root_object
    acro = root.get("/AcroForm")
    if acro and acro.get_object().get("/XFA") is not None:
        findings.append(
            Finding(
                code="XFA_FORM_REVIEW",
                message="Dynamic XFA form content needs a separate native XML path; ordinary PDF pages may show only a placeholder.",
            )
        )
    names = root.get("/Names")
    embedded = names.get_object().get("/EmbeddedFiles") if names else None
    if embedded or root.get("/AF"):
        findings.append(
            Finding(
                code="EMBEDDED_ATTACHMENTS",
                message="Embedded attachments are not recursively extracted.",
            )
        )
    if root.get("/OCProperties"):
        findings.append(
            Finding(
                code="OPTIONAL_CONTENT_LAYERS",
                message="The PDF has optional layers. Extraction and rendering may expose different visibility states.",
            )
        )
    with pdf_backend.open_pdf(working_path) as source:
        if len(source) != len(document.pages):
            raise ValueError("PDF_PAGE_COUNT_DISAGREEMENT: readers disagree on the physical pages")
        for number in range(1, len(source) + 1):
            with closing(source[number - 1]) as page:
                info = pdf_backend.native_page(page)
            drawings = info.pop("drawings")
            text = info["native_text"]
            if info["image_coverage"] > 0.5 or (not text.strip() and drawings):
                bands = black_bands(working_path, number)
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
                    label=labels[number - 1],
                    **info,
                    bad_character_fraction=bad / max(1, len(text)),
                    status="blank"
                    if not text.strip() and not info["image_count"] and not drawings
                    else "pending",
                )
            )
            unit = float(document.pages[number - 1].get("/UserUnit", 1))
            if unit != 1:
                findings.append(
                    Finding(
                        code="NONSTANDARD_USER_UNIT",
                        severity="error",
                        message="This page uses a nonstandard PDF user unit. Canvas coordinates are retained; physical print dimensions and parser alignment require review.",
                        sources=[Source(page=number)],
                        evidence={"user_unit": unit},
                    )
                )
            try:
                blocks.extend(_extras(document, number, info))
            except Exception as exc:
                findings.append(
                    Finding(
                        code="FORM_METADATA_FAILED",
                        severity="error",
                        message=f"Form or annotation metadata could not be read: {type(exc).__name__}.",
                        sources=[Source(page=number)],
                    )
                )
    return pages, blocks, findings


def inspect(path: Path, password: str | None, working_path: Path):
    """Inspect every page and retain reader recovery warnings as source risks."""
    messages = []

    class Capture(logging.Handler):
        def emit(self, record):
            if record.levelno >= logging.WARNING and len(messages) < 50:
                messages.append(record.getMessage()[:300])

    # pypdf may emit recovery warnings while lazily resolving objects. Capture
    # the whole inspection, including decryption, annotations and form fields.
    with pdf_backend.PDF_LOCK:
        logger = logging.getLogger("pypdf")
        handler = Capture()
        propagate = logger.propagate
        logger.addHandler(handler)
        logger.propagate = False
        try:
            pages, blocks, findings = _inspect(path, password, working_path)
        finally:
            logger.removeHandler(handler)
            logger.propagate = propagate
    if messages:
        findings.append(
            Finding(
                code="PDF_READER_RECOVERY",
                message="The PDF reader reported object or encryption recovery warnings. Missing or altered source objects cannot be ruled out.",
                evidence={"reader": "pypdf", "warnings": messages},
            )
        )
    return pages, blocks, findings
