"""Optional CAD adapter: native annotations, bounded conversion, explicit page lineage."""

import hashlib
import importlib.util
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

from .contracts import VERSION, CadError, Manifest


def capability():
    executable = Path(os.environ.get("PDF_LAB_CAD_BRIDGE") or os.environ.get("PDF_LAB_DWG2DXF", ""))
    libraries = all(importlib.util.find_spec(name) for name in ["ezdxf", "reportlab"])
    return {
        "dxf_available": bool(libraries),
        "dwg_available": bool(libraries and executable.is_absolute() and executable.is_file()),
        "dwg_reader": "acadsharp_bridge" if os.environ.get("PDF_LAB_CAD_BRIDGE") else "libredwg",
        "rendition_kind": "cad_annotation_text_rendition",
        "notice": "Native CAD text only. PDF pages are generated text pages mapped to CAD layouts; drawing geometry is not plotted.",
    }


def prepare(path, output, options):
    folder = output / "cad"
    folder.mkdir(parents=True, exist_ok=True)
    # Failed retries must not expose exports from an earlier successful run.
    for name in [
        "document.json",
        "document.md",
        "issues.json",
        "chunks.jsonl",
        "retrieval.jsonl",
        "retrieval_manifest.json",
        "citations.jsonl",
        "cad_manifest.json",
        "native_manifest.json",
        "source.pdf",
        "extraction.zip",
    ]:
        (output / name).unlink(missing_ok=True)
    for name in [
        "manifest.json",
        "failure.json",
        "rendition.pdf",
        "reader_evidence.json",
        "converted.dxf",
    ]:
        (folder / name).unlink(missing_ok=True)
    if options.vision_fallback:
        raise CadError(
            "CAD_VISION_ROUTE_UNSUPPORTED: use the native CAD text route without visual alternatives"
        )
    if not capability()["dxf_available"]:
        raise CadError("CAD_DEPENDENCIES_REQUIRED: install the optional [cad] extra")
    env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    with (folder / "worker.log").open("wb") as stream:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "pdf_extractor.cad.worker",
                str(path.resolve()),
                str(folder.resolve()),
                "--layouts",
                json.dumps(options.cad_layouts),
            ],
            stdout=stream,
            stderr=subprocess.STDOUT,
            env=env,
            start_new_session=True,
        )
        try:
            code = process.wait(timeout=options.cad_timeout_seconds)
        except subprocess.TimeoutExpired as error:
            if os.name == "posix":
                os.killpg(process.pid, signal.SIGKILL)
            else:
                process.kill()
            process.wait()
            raise CadError(
                "CAD_CONVERSION_TIMEOUT: no successful rendition was committed"
            ) from error
    if code or not (folder / "manifest.json").is_file():
        failure = folder / "failure.json"
        detail = (
            json.loads(failure.read_text())["error"]
            if failure.is_file()
            else "CAD_WORKER_FAILED: inspect cad/worker.log"
        )
        raise CadError(detail)
    manifest = Manifest.model_validate_json((folder / "manifest.json").read_text())
    for file, expected in [
        (path, manifest.source_sha256),
        (folder / "rendition.pdf", manifest.pdf_sha256),
    ]:
        if hashlib.sha256(file.read_bytes()).hexdigest() != expected:
            raise CadError("CAD_ARTIFACT_IDENTITY: source or rendition changed during conversion")
    return folder / "rendition.pdf", manifest


def lineage(manifest):
    return {
        "schema_version": VERSION,
        "kind": manifest.rendition_kind,
        "source_format": manifest.source_format,
        "source_sha256": manifest.source_sha256,
        "rendition_sha256": manifest.pdf_sha256,
        "dxf_sha256": manifest.dxf_sha256,
        "font_sha256": manifest.font_sha256,
        "manifest": "cad/manifest.json",
        "pdf": "source.pdf",
        "layouts": manifest.layouts,
        "converter": manifest.converter,
        "page_reference_kind": "generated_cad_text_rendition",
    }
