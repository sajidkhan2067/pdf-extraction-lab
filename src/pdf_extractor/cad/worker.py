"""Isolated CAD conversion worker, with bounded resources and no remote services."""

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
from pathlib import Path

from .contracts import MAX_BYTES, CadError, Issue, Manifest


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def identify(path):
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise CadError("CAD_INPUT_SIZE: provide a nonempty CAD file up to 100 MB")
    with path.open("rb") as stream:
        prefix = stream.read(65536)
    if re.match(rb"AC10[0-9]{2}", prefix):
        return "dwg"
    if prefix.startswith(b"AutoCAD Binary DXF\r\n\x1a\x00"):
        return "dxf"
    text = prefix.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    if re.search(r"(?:^|\n)\s*0\s*\nSECTION\s*\n", text):
        return "dxf"
    if b"Microsoft Developer Studio Workspace" in prefix:
        raise CadError(
            "DSW_IS_WORKSPACE: this is a programming workspace; upload a DWG/DXF drawing"
        )
    raise CadError(
        "CAD_FORMAT_UNRECOGNIZED: content is not a recognized DWG or DXF; a filename extension is insufficient"
    )


def convert_dwg(source, folder):
    if os.environ.get("PDF_LAB_CAD_BRIDGE"):
        from .bridge import convert

        return convert(source, folder)
    configured = os.environ.get("PDF_LAB_DWG2DXF", "")
    executable = Path(configured)
    if not configured or not executable.is_absolute() or not executable.is_file():
        raise CadError(
            "CAD_DWG_CONVERTER_REQUIRED: configure an approved absolute PDF_LAB_DWG2DXF executable; DXF needs no external converter"
        )
    executable = executable.resolve()
    version = subprocess.run(
        [str(executable), "--version"], capture_output=True, text=True, timeout=10, check=True
    ).stdout[:200]
    destination, log = folder / "converted.dxf", folder / "dwg_conversion.log"
    with log.open("wb") as stream:
        subprocess.run(
            [str(executable), "-y", "-o", str(destination), str(source)],
            stdout=stream,
            stderr=subprocess.STDOUT,
            timeout=120,
            check=True,
            cwd=folder,
        )
    if identify(destination) != "dxf":
        raise CadError("CAD_DWG_CONVERSION_INVALID: converter did not produce a valid DXF")
    return destination, {
        "name": "LibreDWG dwg2dxf",
        "version": version.strip(),
        "binary_sha256": digest(executable),
        "log": "cad/dwg_conversion.log",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--layouts", default="null")
    args = parser.parse_args()
    try:
        kind = identify(args.source)
        if os.name == "posix":
            import resource

            resource.setrlimit(resource.RLIMIT_CPU, (180, 180))
            # CoreCLR reserves virtual address space beyond its managed heap.
            # The approved bridge separately caps that heap at 256 MiB.
            address_limit = (
                16 if kind == "dwg" and os.environ.get("PDF_LAB_CAD_BRIDGE") else 4
            ) * 1024**3
            resource.setrlimit(resource.RLIMIT_AS, (address_limit, address_limit))
            if not (kind == "dwg" and os.environ.get("PDF_LAB_CAD_BRIDGE")):
                resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
        import ezdxf

        from .inventory import collect
        from .rendition import render

        args.output.mkdir(parents=True, exist_ok=True)
        manifest = Manifest(source_sha256=digest(args.source), source_format=kind)
        dxf = args.source
        if kind == "dwg":
            dxf, manifest.converter = convert_dwg(args.source, args.output)
            if os.name == "posix":
                # The bridge bounds durable outputs with LimitedWriteStream.
                # A global FSIZE limit also affects CoreCLR's anonymous JIT
                # mappings; restore the PDF worker's file cap after it exits.
                resource.setrlimit(resource.RLIMIT_FSIZE, (256 * 1024**2, 256 * 1024**2))
            log = (args.output / "dwg_conversion.log").read_text(errors="replace")
            if re.search(r"warning|error|unsupported|skip|unknown", log, re.I):
                manifest.issues.append(
                    Issue(
                        code="CAD_DWG_CONVERSION_DIAGNOSTICS",
                        message="DWG converter reported unresolved content; inspect the retained log.",
                    )
                )
        manifest.dxf_sha256 = digest(dxf)
        doc = ezdxf.readfile(dxf)
        manifest.dxf_version, manifest.source_encoding = doc.dxfversion, doc.encoding
        audit = doc.audit()
        if audit.has_errors or audit.has_fixes:
            manifest.issues.append(
                Issue(
                    code="CAD_DXF_AUDIT_CHANGES",
                    message=f"DXF audit reports {len(audit.errors)} errors and {len(audit.fixes)} fixes; source completeness is not established.",
                )
            )
        if manifest.converter.get("reader_evidence"):
            from .bridge import audit as audit_bridge

            audit_bridge(
                doc, json.loads((args.output / "reader_evidence.json").read_text()), manifest
            )
        collect(doc, manifest, json.loads(args.layouts))
        manifest.converter.update(
            ezdxf=importlib.metadata.version("ezdxf"),
            reportlab=importlib.metadata.version("reportlab"),
        )
        render(manifest, args.output / "rendition.pdf", args.source.stem)
        (args.output / "manifest.json").write_text(manifest.model_dump_json(indent=2) + "\n")
    except Exception as error:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / "failure.json").write_text(
            json.dumps({"error": f"{type(error).__name__}: {error}"}) + "\n"
        )
        raise SystemExit(1) from error


if __name__ == "__main__":
    main()
