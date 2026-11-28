"""Independent rendered OCR diagnostic. Its agreement is not a gold label."""

import csv
import io
import re
import subprocess
import tempfile
from pathlib import Path

import pymupdf as fitz

from .layout import tokens
from .models import Finding, Source


def recognize_page_bands(path, page, languages, margin=0.13):
    """Read displayed header/footer bands and map OCR pixels back to page points."""
    lines = []
    scale = 200 / 72
    with tempfile.TemporaryDirectory(prefix="pdf_lab_page_number_") as folder:
        with fitz.open(path) as document:
            source = document[page - 1]
            # Render the displayed page before cropping to keep rotation coordinates consistent.
            image = source.get_pixmap(dpi=200).pil_image()
            for index, (start, end) in enumerate([(0, margin), (1 - margin, 1)]):
                top, bottom = int(image.height * start), int(image.height * end)
                crop = image.crop((0, top, image.width, bottom))
                destination = Path(folder) / f"band_{index}.png"
                crop.save(destination)
                result = subprocess.run(
                    [
                        "tesseract",
                        str(destination),
                        "stdout",
                        "-l",
                        "+".join(languages),
                        "--psm",
                        "6",
                        "tsv",
                    ],
                    capture_output=True,
                    text=True,
                    timeout=30,
                    check=True,
                )
                records = csv.DictReader(
                    io.StringIO(result.stdout), delimiter="\t", quoting=csv.QUOTE_NONE
                )
                grouped = {}
                for row in records:
                    if not row.get("text", "").strip() or float(row.get("conf", -1)) < 0:
                        continue
                    key = tuple(row.get(k) for k in ["block_num", "par_num", "line_num"])
                    grouped.setdefault(key, []).append(row)
                for words in grouped.values():
                    x0 = min(int(w["left"]) for w in words)
                    y0 = min(int(w["top"]) for w in words) + top
                    x1 = max(int(w["left"]) + int(w["width"]) for w in words)
                    y1 = max(int(w["top"]) + int(w["height"]) for w in words) + top
                    lines.append(
                        {
                            "text": " ".join(w["text"] for w in words),
                            "bbox": [x0 / scale, y0 / scale, x1 / scale, y1 / scale],
                            "confidence": sum(float(w["conf"]) for w in words) / len(words),
                        }
                    )
    return lines


def recognize(path, page, languages):
    with tempfile.TemporaryDirectory(prefix="pdf_lab_ocr_") as folder:
        image = Path(folder) / "page.png"
        with fitz.open(path) as document:
            document[page - 1].get_pixmap(dpi=160).save(image)
        result = subprocess.run(
            ["tesseract", str(image), "stdout", "-l", "+".join(languages), "--psm", "3", "tsv"],
            capture_output=True,
            text=True,
            timeout=120,
            check=True,
        )
        records = list(
            csv.DictReader(io.StringIO(result.stdout), delimiter="\t", quoting=csv.QUOTE_NONE)
        )
        words = [r for r in records if r.get("text", "").strip() and float(r.get("conf", -1)) >= 0]
        return {
            "text": " ".join(r["text"] for r in words),
            "mean_confidence": sum(float(w["conf"]) for w in words) / max(1, len(words)),
            "words": words,
        }


def findings_for(page, ocr, extracted):
    findings, source = [], [Source(page=page.page)]
    if ocr["mean_confidence"] < 65 or not ocr["words"]:
        findings.append(
            Finding(
                code="OCR_LOW_QUALITY",
                message="Independent rendered OCR is weak or empty. Small print, orientation, blur or graphics may explain this.",
                sources=source,
                evidence={"mean_confidence": round(ocr["mean_confidence"], 2)},
            )
        )
    expected, parsed = tokens(ocr["text"]), tokens(extracted)
    if expected and sum((expected & parsed).values()) / sum(expected.values()) < 0.8:
        findings.append(
            Finding(
                code="OCR_TEXT_DISAGREEMENT",
                message="Rendered OCR and extracted text disagree; neither is treated as ground truth.",
                sources=source,
            )
        )
    number = re.compile(r"(?<!\w)[+-]?\d+(?:[.,]\d+)*(?:%?)(?!\w)")
    native_numbers = set(number.findall(page.native_text))
    ocr_numbers = set(number.findall(ocr["text"]))
    if native_numbers and ocr_numbers and native_numbers != ocr_numbers:
        findings.append(
            Finding(
                code="NATIVE_OCR_NUMERIC_DISAGREEMENT",
                message="Native-layer and rendered-OCR numbers differ. Values on this page require source review.",
                sources=source,
                evidence={
                    "native_only": sorted(native_numbers - ocr_numbers)[:25],
                    "ocr_only": sorted(ocr_numbers - native_numbers)[:25],
                },
            )
        )
    return findings
