"""Lossless image-to-PDF wrappers with explicit one-frame-to-one-page provenance."""

import hashlib
import json
import shutil
import sys
import warnings
from pathlib import Path

from PIL import Image

from . import workers


def _convert(source, output):
    import img2pdf

    if source.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("SCAN_INPUT_LIMIT: image exceeds 100 MiB")
    frames, total = [], 0
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(source) as image:
            image_format = image.format
            if image_format not in {"PNG", "JPEG", "TIFF", "BMP", "WEBP"}:
                raise ValueError("UNSUPPORTED_SCAN_ENCODING: expected a supported raster image")
            count = getattr(image, "n_frames", 1)
            if count > 200 or (count > 1 and image.format != "TIFF"):
                raise ValueError(
                    "SCAN_FRAME_LIMIT: at most 200 TIFF frames; animated images are unsupported"
                )
            for index in range(count):
                image.seek(index)
                width, height = image.size
                total += width * height
                if width * height > 50_000_000 or total > 200_000_000:
                    raise ValueError(
                        "SCAN_PIXEL_LIMIT: frame exceeds 50 MP or document exceeds 200 MP"
                    )
                frames.append(
                    {
                        "frame": index + 1,
                        "width_pixels": width,
                        "height_pixels": height,
                        "mode": image.mode,
                        "exif_orientation": image.getexif().get(274, 1),
                    }
                )

    # A fixed display scale avoids corrupt/missing DPI metadata changing geometry.
    # Pixels are embedded losslessly; this scale does not claim an original paper size.
    def layout(width, height, dpi):
        return (width * 72 / 200, height * 72 / 200, width * 72 / 200, height * 72 / 200)

    with (output / "source.pdf").open("wb") as stream:
        img2pdf.convert(
            str(source), outputstream=stream, layout_fun=layout, engine=img2pdf.Engine.internal
        )
    data = {
        "schema_version": "image-wrapper-1",
        "kind": "scan_image_pdf_wrapper",
        "source_format": image_format.lower(),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "rendition_sha256": hashlib.sha256((output / "source.pdf").read_bytes()).hexdigest(),
        "page_reference_kind": "image_frame_pdf_wrapper",
        "display_dpi": 200,
        "frames": frames,
        "img2pdf_version": img2pdf.__version__,
        "manifest": "scan/manifest.json",
        "pdf": "source.pdf",
    }
    (output / "scan/manifest.json").write_text(json.dumps(data, indent=2), encoding="utf-8")


def prepare(path, output):
    folder = output / "scan"
    folder.mkdir(exist_ok=True)
    for old in [output / "source.pdf", folder / "manifest.json"]:
        old.unlink(missing_ok=True)
    try:
        workers.run(
            [
                sys.executable,
                "-m",
                "pdf_extractor.scans",
                str(path.resolve()),
                str(output.resolve()),
            ],
            folder / "wrapper.log",
            timeout=120,
            env=workers.module_environment(),
        )
    except Exception as exc:
        detail = (folder / "wrapper.log").read_text(errors="replace").splitlines()
        raise ValueError(
            "SCAN_WRAPPER_FAILED: " + (detail[-1][:1000] if detail else str(exc))
        ) from exc
    data = json.loads((folder / "manifest.json").read_text())
    if data["source_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
        raise ValueError("SCAN_SOURCE_CHANGED: source changed during wrapping")
    shutil.copyfile(path, folder / ("original" + path.suffix.lower()))
    return output / "source.pdf", data


if __name__ == "__main__":
    if sys.platform != "win32":
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (4 * 1024**3, 4 * 1024**3))
        resource.setrlimit(resource.RLIMIT_CPU, (120, 120))
        resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
    _convert(Path(sys.argv[1]), Path(sys.argv[2]))
