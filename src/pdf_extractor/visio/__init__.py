"""Optional local Visio-to-PDF route with retained originals and honest citations."""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .. import workers
from ..models import Finding, Source
from .contracts import KIND, MAX_PDF_BYTES, Manifest, VisioError
from .inputs import identify


def executable():
    configured = os.environ.get("PDF_LAB_SOFFICE")
    selected = configured or shutil.which("soffice") or shutil.which("libreoffice")
    if not selected:
        return None
    path = Path(selected)
    return path if path.is_absolute() and path.is_file() and os.access(path, os.X_OK) else None


def capability():
    return {
        "converter_available": executable() is not None,
        "binary_reader_available": importlib.util.find_spec("olefile") is not None,
        "suffixes": [".vsd", ".vsdx"],
        "rendition_kind": KIND,
        "qa_verified": False,
        "notice": "Local LibreOffice Draw conversion. Citations refer to converted PDF pages; original page/shape mapping and diagram relationships remain unverified.",
    }


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def invalidate(output):
    for name in (
        "document.json",
        "document.md",
        "issues.json",
        "chunks.jsonl",
        "retrieval.jsonl",
        "retrieval_manifest.json",
        "citations.jsonl",
        "visio_manifest.json",
        "native_manifest.json",
        "pagination.json",
        "page_map.csv",
        "source.pdf",
        "extraction.zip",
    ):
        (output / name).unlink(missing_ok=True)
    for pattern in ("batch_*.json", "ocr_*.json", "primary_*.json"):
        for path in (output / "raw").glob(pattern):
            path.unlink()


def prepare(path, output, options):
    invalidate(output)
    folder = output / "visio"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "rendition.pdf", "converter.json"):
        (folder / name).unlink(missing_ok=True)
    if options.cad_layouts:
        raise VisioError("VISIO_LAYOUT_SELECTION: use converted PDF --pages, not CAD layout names")
    if options.vision_fallback:
        raise VisioError("VISIO_VISION_ROUTE_UNSUPPORTED: conversion must retain its source gate")
    source_format = identify(path)
    binary = executable()
    if binary is None:
        raise VisioError(
            "VISIO_CONVERTER_REQUIRED: install LibreOffice Draw or set PDF_LAB_SOFFICE"
        )
    original = folder / ("original." + source_format)
    if original.resolve() != path.resolve():
        shutil.copyfile(path, original)
    source_hash = sha256(original)
    # Never reuse a profile or a successful PDF from a previous conversion.
    with tempfile.TemporaryDirectory(prefix="conversion-", dir=folder) as temporary:
        temporary = Path(temporary).resolve()
        profile = temporary / "profile"
        (profile / "user").mkdir(parents=True)
        (profile / "user/registrymodifications.xcu").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<oor:items xmlns:oor="http://openoffice.org/2001/registry">'
            '<item oor:path="/org.openoffice.Office.Common/Security/Scripting">'
            '<prop oor:name="MacroSecurityLevel" oor:op="fuse"><value>3</value></prop>'
            '<prop oor:name="DisableMacrosExecution" oor:op="fuse"><value>true</value></prop>'
            "</item></oor:items>"
        )
        try:
            workers.run(
                [
                    sys.executable,
                    "-m",
                    "pdf_extractor.visio.worker",
                    str(binary),
                    str(original.resolve()),
                    str(temporary),
                    str(profile),
                    str((folder / "converter.json").resolve()),
                ],
                folder / "worker.log",
                timeout=options.visio_timeout_seconds,
                env=workers.module_environment(),
            )
        except subprocess.TimeoutExpired as exc:
            raise VisioError(
                "VISIO_CONVERSION_TIMEOUT: converter and its process group were stopped"
            ) from exc
        except RuntimeError as exc:
            raise VisioError("VISIO_CONVERSION_FAILED: inspect visio/worker.log") from exc
        converted = temporary / (original.stem + ".pdf")
        if not converted.is_file() or not 0 < converted.stat().st_size <= MAX_PDF_BYTES:
            raise VisioError("VISIO_CONVERSION_EMPTY: converter did not produce a bounded PDF")
        from ..pdf_backend import reader

        document = reader(converted)
        pages = len(document.pages)
        if document.is_encrypted:
            raise VisioError("VISIO_CONVERSION_ENCRYPTED: converted PDF must be readable")
        manifest = Manifest(
            source_format=source_format,
            source_sha256=source_hash,
            rendition_sha256=sha256(converted),
            converted_pages=pages,
            converter={
                "name": "LibreOffice Draw",
                "input_filter": "Visio Document",
                "output_filter": "draw_pdf_Export",
                "executable_sha256": sha256(binary),
                **json.loads((folder / "converter.json").read_text()),
            },
        )
        if sha256(path) != source_hash or sha256(original) != source_hash:
            raise VisioError("VISIO_ARTIFACT_IDENTITY: original changed during conversion")
        shutil.copyfile(converted, folder / "rendition.pdf")
    (folder / "manifest.json").write_text(manifest.model_dump_json(indent=2))
    return folder / "rendition.pdf", manifest


def lineage(manifest):
    return {
        "kind": KIND,
        "schema_version": manifest.schema_version,
        "source_format": manifest.source_format,
        "source_sha256": manifest.source_sha256,
        "rendition_sha256": manifest.rendition_sha256,
        "manifest": "visio/manifest.json",
        "pdf": "source.pdf",
        "page_reference_kind": "converted_visio_pdf",
        "converted_pages": manifest.converted_pages,
        "conversion_verified": False,
        "original_page_mapping": "unverified",
        "native_shape_mapping": "not_available",
        "converter": manifest.converter,
    }


def findings(result):
    return [
        Finding(
            code="VISIO_CONVERSION_UNVERIFIED",
            severity="error",
            message="Visio import can lose labels, fields, fonts, hidden/background content or objects. Diagram connections, hierarchy and original page/shape mapping are not certified. Text is retained for inspection; converted content is blocked for automatic Q/A.",
            sources=[Source(page=p.page) for p in result.pages],
            element_ids=[b.id for b in result.blocks],
            evidence={"conversion_verified": False, "page_reference_kind": "converted_visio_pdf"},
        )
    ]


def verify(result, output):
    manifest = Manifest.model_validate_json((output / "visio/manifest.json").read_text())
    if (
        manifest.source_sha256 != result.sha256
        or manifest.rendition_sha256 != result.source_derivation.get("rendition_sha256")
        or manifest.source_format != result.source_derivation.get("source_format")
    ):
        raise VisioError("VISIO_ARTIFACT_IDENTITY: manifest does not belong to this extraction")
    for file, expected in (
        (output / "visio" / ("original." + manifest.source_format), manifest.source_sha256),
        (output / "visio/rendition.pdf", manifest.rendition_sha256),
        (output / "source.pdf", manifest.rendition_sha256),
    ):
        if not file.is_file() or sha256(file) != expected:
            raise VisioError("VISIO_ARTIFACT_IDENTITY: original or converted PDF changed")
