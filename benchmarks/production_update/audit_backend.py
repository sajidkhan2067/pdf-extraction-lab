"""Inspect every original public PDF with the new backend, without synthesizing PDFs."""

import json
import tempfile
import time
from contextlib import closing
from pathlib import Path

import pypdfium2 as pdfium

from pdf_extractor import pdf_backend, preflight

ROOT = Path(__file__).resolve().parents[2]


def main():
    sources = json.loads((ROOT / "results/medtech/sources.json").read_text())
    records = []
    started = time.perf_counter()
    for index, source in enumerate(sources, 1):
        original = ROOT / source["path"]
        entry = {key: source[key] for key in ("id", "key", "url", "sha256", "pages")}
        try:
            with tempfile.TemporaryDirectory(prefix="pdf_backend_audit_") as folder:
                pages, extras, findings = preflight.inspect(
                    original, None, Path(folder) / "source.pdf"
                )
                entry.update(
                    status="completed",
                    observed_pages=len(pages),
                    page_count_matches=len(pages) == source["pages"],
                    native_characters=sum(len(p.native_text) for p in pages),
                    native_lines=sum(len(p.native_lines) for p in pages),
                    form_annotation_blocks=len(extras),
                    image_pages=sum(p.image_count > 0 for p in pages),
                    invisible_text_pages=sum(p.invisible_text for p in pages),
                    rotations=sorted({p.rotation for p in pages}),
                    finding_codes=sorted({f.code for f in findings}),
                )
            geometry = []
            with pdf_backend.open_pdf(original) as document:
                for number in range(len(document)):
                    with closing(document[number]) as page:
                        left, bottom, right, top = page.get_bbox()
                        width, height = page.get_size()
                        # PDFium's device mapping is independent evidence for our
                        # CropBox/rotation formula, using 1/1000 point resolution.
                        conv = pdfium.PdfPosConv(
                            page, (0, 0, round(width * 1000), round(height * 1000), 0)
                        )
                        for x, y in [(left, bottom), (left, top), (right, top), (right, bottom)]:
                            actual = pdf_backend.display_box(
                                (x, y, x, y), page.get_bbox(), page.get_rotation()
                            )
                            px, py = conv.to_bitmap(x, y)
                            geometry.append(
                                max(abs(actual[0] - px / 1000), abs(actual[1] - py / 1000))
                            )
            entry["coordinate_max_error_points"] = round(max(geometry, default=0), 6)
            entry["coordinate_check_pass"] = entry["coordinate_max_error_points"] < 0.01
        except Exception as exc:
            entry.update(status="failed", error=f"{type(exc).__name__}: {str(exc)[:250]}")
        records.append(entry)
        (ROOT / "results/backend_validation.json").write_text(
            json.dumps(
                {
                    "scope": "All source pages; native inspection and coordinate checks, not semantic extraction accuracy",
                    "documents": records,
                    "elapsed_seconds": round(time.perf_counter() - started, 3),
                },
                indent=2,
            )
        )
        if index % 10 == 0 or entry["status"] != "completed":
            print(index, "/", len(sources), entry["id"], entry["status"], flush=True)
    print(
        "Completed",
        len(records),
        "documents;",
        sum(r.get("observed_pages", 0) for r in records),
        "pages",
        flush=True,
    )


if __name__ == "__main__":
    main()
