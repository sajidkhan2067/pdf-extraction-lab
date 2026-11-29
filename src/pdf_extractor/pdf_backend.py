"""PDFium rendering/native evidence and pypdf objects behind one PDF boundary.

All boxes refer to the visible, rotated page with a top-left origin. PDFium
handles are never shared between threads. Its process-wide lock is also used
by the Docling converter, which may load PDFium internally.
"""

import ctypes
import io
import shutil
import threading
from contextlib import closing, contextmanager

import pypdfium2 as pdfium
from PIL import Image, ImageDraw
from pypdf import PdfReader, PdfWriter
from pypdfium2 import raw

PDF_LOCK = threading.RLock()


def reader(path, password=None):
    try:
        document = PdfReader(path, strict=False)
        if document.is_encrypted and not document.decrypt(password or ""):
            raise ValueError("PASSWORD_REQUIRED: a valid document password is required")
        if not len(document.pages):
            raise ValueError("EMPTY_PDF: the PDF contains no pages")
        return document
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError("INVALID_PDF: the PDF reader could not open this file") from exc


def working_copy(path, destination, password=None):
    document = reader(path, password)
    if document.is_encrypted:
        writer = PdfWriter(clone_from=document)
        writer.write(destination)
        writer.close()
    else:
        shutil.copyfile(path, destination)
    return document


def subset(path, pages, destination):
    """Write selected one-based physical pages in the requested order."""
    original = reader(path)
    writer = PdfWriter()
    for page in pages:
        writer.add_page(original.pages[page - 1])
    writer.write(destination)
    writer.close()


@contextmanager
def open_pdf(path):
    with PDF_LOCK:
        with pdfium.PdfDocument(path) as document:
            yield document


def display_box(box, crop, rotation):
    """Map PDF bottom-left canvas coordinates through CropBox and /Rotate."""
    left, bottom, right, top = crop

    def point(x, y):
        return {
            0: (x - left, top - y),
            90: (y - bottom, x - left),
            180: (right - x, y - bottom),
            270: (top - y, right - x),
        }[rotation % 360]

    x0, y0, x1, y1 = box
    points = [point(x, y) for x in (x0, x1) for y in (y0, y1)]
    return (
        min(p[0] for p in points),
        min(p[1] for p in points),
        max(p[0] for p in points),
        max(p[1] for p in points),
    )


def clip_box(box, width, height):
    x0, y0, x1, y1 = box
    return max(0, x0), max(0, y0), min(width, x1), min(height, y1)


def union_area(rectangles):
    """Union, rather than sum, avoids double counting overlapping image tiles."""
    rectangles = [r for r in rectangles if r[2] > r[0] and r[3] > r[1]]
    xs = sorted({x for r in rectangles for x in (r[0], r[2])})
    area = 0.0
    for left, right in zip(xs, xs[1:], strict=False):
        spans = sorted((r[1], r[3]) for r in rectangles if r[0] < right and r[2] > left)
        end, height = float("-inf"), 0.0
        for bottom, top in spans:
            height += max(0, top - max(bottom, end))
            end = max(end, top)
        area += (right - left) * height
    return area


def native_page(page):
    """Extract source glyph lines, font evidence, images and invisible text.

    Text order is diagnostic. Learned layout remains responsible for semantic
    order. Large horizontal gaps split lines so unrelated columns do not merge.
    """
    width, height = page.get_size()
    crop, rotation = page.get_bbox(), page.get_rotation()
    images, drawings = [], 0
    invisible = False
    for obj in page.get_objects():
        if obj.type == raw.FPDF_PAGEOBJ_IMAGE:
            images.append(clip_box(display_box(obj.get_bounds(), crop, rotation), width, height))
        elif obj.type in {raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_SHADING}:
            drawings += 1
        elif obj.type == raw.FPDF_PAGEOBJ_TEXT:
            mode = raw.FPDFTextObj_GetTextRenderMode(obj)
            color = [ctypes.c_uint() for _ in range(4)]
            transparent = raw.FPDFPageObj_GetFillColor(obj, *color) and color[3].value == 0
            invisible |= mode in {3, 7} or (mode in {0, 4} and transparent)
    lines, pending, text = [], [], []
    font_cache = {}

    def flush():
        if not pending:
            return
        value = "".join(c[0] for c in pending).strip()
        boxes = [c[1] for c in pending if c[0].strip() and c[1]]
        if value and boxes:
            lines.append(
                {
                    "text": value,
                    "bbox": (
                        min(b[0] for b in boxes),
                        min(b[1] for b in boxes),
                        max(b[2] for b in boxes),
                        max(b[3] for b in boxes),
                    ),
                    "size": max(c[2] for c in pending),
                    "bold": any(c[3] for c in pending),
                }
            )
        pending.clear()

    with closing(page.get_textpage()) as tp:
        for i in range(tp.count_chars()):
            code = raw.FPDFText_GetUnicode(tp, i)
            char = chr(code) if 0 < code <= 0x10FFFF else "\ufffd"
            if char in "\r\n":
                text.append(char)
                flush()
                continue
            size = raw.FPDFText_GetFontSize(tp, i)
            flag = ctypes.c_int()
            # Font identity is cached by text object, not by character size.
            obj = raw.FPDFText_GetTextObject(tp, i)
            key = ctypes.cast(obj, ctypes.c_void_p).value if obj else None
            if key not in font_cache:
                length = raw.FPDFText_GetFontInfo(tp, i, None, 0, flag)
                buf = ctypes.create_string_buffer(length) if length else None
                if buf is not None:
                    raw.FPDFText_GetFontInfo(tp, i, buf, length, flag)
                name = buf.value.decode("utf-8", "replace").lower() if buf else ""
                font_cache[key] = bool(flag.value & (1 << 18)) or any(
                    token in name for token in ("bold", "black", "demi")
                )
            box = display_box(tp.get_charbox(i), crop, rotation)
            if char.strip() and (box[2] < 0 or box[3] < 0 or box[0] > width or box[1] > height):
                # Clipped glyphs outside the visible page are not visible source text.
                continue
            text.append(char)
            prior = next((c for c in reversed(pending) if c[0].strip()), None)
            if prior and char.strip():
                a = prior[1]
                gap = box[0] - a[2]
                dy = abs((box[1] + box[3] - a[1] - a[3]) / 2)
                if gap > max(12, size * 1.8) or dy > max(4, size * 0.85):
                    flush()
            pending.append((char, box, size, font_cache[key]))
        flush()
    return {
        "width": width,
        "height": height,
        "rotation": rotation,
        "pdf_crop_box": crop,
        "native_text": "".join(text).replace("\r\n", "\n"),
        "native_lines": lines,
        "image_count": len(images),
        "image_coverage": min(1, union_area(images) / max(1, width * height)),
        "invisible_text": bool(invisible),
        "drawings": drawings,
    }


def render(path, page_number, dpi=140, box=None, highlights=()):
    """Return a detached PIL image. Crop/highlight boxes use canonical coordinates."""
    with open_pdf(path) as document:
        if not 1 <= page_number <= len(document):
            raise IndexError("Page outside document")
        with closing(document[page_number - 1]) as page:
            width, height = page.get_size()
            if width * height * (dpi / 72) ** 2 > 50_000_000:
                raise ValueError("RENDER_PIXEL_LIMIT: requested page exceeds 50 million pixels")
            bitmap = page.render(scale=dpi / 72, rev_byteorder=True)
            image = bitmap.to_pil().convert("RGB").copy()
            bitmap.close()
    sx, sy = image.width / width, image.height / height
    if highlights:
        overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")
        for bounds in highlights:
            x0, y0, x1, y1 = clip_box(bounds, width, height)
            if x1 > x0 and y1 > y0:
                draw.rectangle(
                    (x0 * sx, y0 * sy, x1 * sx, y1 * sy),
                    fill=(255, 178, 38, 46),
                    outline=(242, 128, 13, 255),
                    width=2,
                )
        image = Image.alpha_composite(image.convert("RGBA"), overlay).convert("RGB")
    if box is not None:
        x0, y0, x1, y1 = clip_box(box, width, height)
        if x1 <= x0 or y1 <= y0:
            raise ValueError("Empty source crop")
        image = image.crop((round(x0 * sx), round(y0 * sy), round(x1 * sx), round(y1 * sy)))
    return image


def png_bytes(image):
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    return stream.getvalue()


def outline(path):
    document = reader(path)
    output = []

    def walk(items, level=1):
        for item in items:
            if isinstance(item, list):
                walk(item, level + 1)
            else:
                try:
                    page = document.get_destination_page_number(item)
                    if page is not None and page >= 0:
                        output.append((level, item.title, page + 1))
                except (KeyError, ValueError, TypeError):
                    continue

    walk(document.outline)
    return output
