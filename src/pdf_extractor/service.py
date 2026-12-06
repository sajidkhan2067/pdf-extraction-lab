"""Pipeline orchestration with bounded batches and source/options-aware checkpoints."""

import hashlib
import importlib.metadata
import json
import shutil
import subprocess
import time
import zipfile
from pathlib import Path

from . import (
    cad,
    chunking,
    exports,
    native,
    ocr,
    office,
    pagination,
    pdf_backend,
    preflight,
    quality,
    scans,
    spreadsheets,
    vision,
    xfa,
)
from .cad.contracts import SUFFIXES
from .formats import DOCUMENT_SUFFIXES, FORMAT_NOTICE, IMAGE_SUFFIXES, SHEET_SUFFIXES
from .models import Block, Finding, Options, Result, Source
from .packages import Package
from .parsing import DoclingParser, adapt, native_blocks


def _figures(result, path, output):
    folder = output / "images"
    folder.mkdir(exist_ok=True)
    for i, block in enumerate(result.blocks):
        if block.kind != "picture" or not block.active:
            continue
        source = next((s for s in block.sources if s.page and s.bbox), None)
        if not source:
            continue
        try:
            name = f"images/figure_{i:05}.png"
            pdf_backend.render(path, source.page, dpi=140, box=source.bbox).save(output / name)
            block.attributes["image_file"] = name
        except Exception as exc:
            result.findings.append(
                Finding(
                    code="FIGURE_EXPORT_FAILED",
                    message=f"Source crop failed: {type(exc).__name__}.",
                    element_ids=[block.id],
                    sources=block.sources,
                )
            )


def extract(
    path: Path,
    output: Path,
    options: Options | None = None,
    progress=None,
    filename=None,
    container=None,
):
    options = options or Options()
    if path.suffix.lower() not in DOCUMENT_SUFFIXES:
        raise ValueError("UNSUPPORTED_FORMAT: " + FORMAT_NOTICE)
    if path.stat().st_size > 100 * 1024 * 1024:
        raise ValueError("DOCUMENT_INPUT_LIMIT: document exceeds 100 MiB")
    if path.suffix.lower() == ".docx":
        with Package(path) as package:
            package.xml("word/document.xml")
    notify = progress or (lambda message, done, total: None)
    start = time.perf_counter()
    output.mkdir(parents=True, exist_ok=True)
    raw = output / "raw"
    raw.mkdir(exist_ok=True)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    result = Result(
        document_id=digest[:24],
        filename=filename or path.name,
        title=Path(filename or path.name).stem,
        sha256=digest,
        options=options.model_dump(mode="json"),
        container_provenance=container or {},
    )
    parser = DoclingParser(options)
    is_cad = path.suffix.lower() in SUFFIXES
    cad_manifest = None
    original = path
    if path.suffix.lower() in IMAGE_SUFFIXES:
        notify("Wrapping scan frames in a lossless PDF", 0, 1)
        path, result.source_derivation = scans.prepare(path, output)
    if is_cad:
        notify("Converting native CAD annotations to a searchable text PDF", 0, 1)
        path, cad_manifest = cad.prepare(path, output, options)
        result.source_derivation = cad.lineage(cad_manifest)
        retained = output / "cad" / ("original." + cad_manifest.source_format)
        if original.resolve() != retained.resolve():
            shutil.copyfile(original, retained)
    is_pdf = path.suffix.lower() == ".pdf"
    notify("Inspecting native source pages", 0, 1)
    if is_pdf:
        working = output / "source.pdf"
        # Preflight reads the upload and writes a distinct decrypted working copy.
        upload = path if path.resolve() != working.resolve() else output / "source_input.pdf"
        if upload != path:
            shutil.copyfile(path, upload)
        result.pages, extras, result.findings = preflight.inspect(upload, options.password, working)
        chosen = options.pages or list(range(1, len(result.pages) + 1))
        if len(chosen) != len(set(chosen)) or any(p < 1 or p > len(result.pages) for p in chosen):
            raise ValueError(
                "INVALID_PAGE_SELECTION: use unique physical page numbers within the file"
            )
        chosen = sorted(chosen)
        if options.engine == "native":
            result.findings.append(
                Finding(
                    code="NATIVE_ENGINE_LIMITED",
                    message="Native text mode does not run learned layout, heading or table recognition. Use structured extraction when these relationships matter.",
                    sources=[Source(page=n) for n in chosen],
                )
            )
        for page in result.pages:
            if page.page not in chosen:
                page.status = "excluded"
        batches = []
        for number in chosen:
            page = result.pages[number - 1]
            force = (
                page.bad_character_fraction > 0.01
                or (page.invisible_text and page.image_coverage > 0.5)
                or (page.image_coverage > 0.9 and len(page.native_text.strip()) < 200)
                or (not page.native_text.strip() and page.status != "blank")
            )
            if (
                batches
                and batches[-1][1] == force
                and number == batches[-1][0][-1] + 1
                and len(batches[-1][0]) < options.batch_pages
            ):
                batches[-1][0].append(number)
            else:
                batches.append(([number], force))
        for i, (numbers, force) in enumerate(batches):
            notify(f"Parsing physical pages {numbers[0]} to {numbers[-1]}", i, len(batches))
            selected = [result.pages[n - 1] for n in numbers]
            cache, meta = raw / f"batch_{i:04}.json", raw / f"batch_{i:04}.meta.json"
            subset = output / "batch.pdf"
            try:
                if options.engine == "native":
                    bb, tt = native_blocks(selected), []
                else:
                    fingerprint = {
                        "sha256": digest,
                        "source_derivation": result.source_derivation,
                        "pages": numbers,
                        "force": force,
                        # A timeout affects interruption, not successful parser output.
                        "options": options.model_dump(
                            mode="json",
                            exclude={
                                "batch_timeout_seconds",
                                "detect_printed_pages",
                                "page_number_ocr",
                                "page_number_margin",
                                "office_engine",
                                "vision_fallback",
                                "vision_max_pages",
                                "vision_timeout_seconds",
                                "vision_max_new_tokens",
                            },
                        ),
                        "docling": importlib.metadata.version("docling"),
                    }
                    if (
                        cache.exists()
                        and meta.exists()
                        and json.loads(meta.read_text()) == fingerprint
                    ):
                        bb, tt = adapt(json.loads(cache.read_text()), numbers)
                    else:
                        pdf_backend.subset(working, numbers, subset)
                        bb, tt = parser.parse(subset, numbers, cache, force=force)
                        exports.atomic(meta, json.dumps(fingerprint))
                    native.retain(result, cache, numbers, output)
                result.blocks.extend(bb)
                result.table_fragments.extend(tt)
                for page in selected:
                    page.engine = options.engine
                    if page.status != "blank":
                        page.status = "processed"
            except Exception as exc:
                result.blocks.extend(native_blocks(selected))
                for page in selected:
                    page.engine = "native_fallback"
                    page.status = "processed" if page.native_text.strip() else "failed"
                result.findings.append(
                    Finding(
                        code="PARSER_FAILED",
                        severity="error",
                        message=f"Structured parsing failed ({type(exc).__name__}); output uses an explicit native fallback.",
                        sources=[Source(page=n) for n in numbers],
                        evidence={"pages": numbers, "detail": str(exc)[:250]},
                    )
                )
            finally:
                subset.unlink(missing_ok=True)
        result.blocks.extend(b for b in extras if any(s.page in chosen for s in b.sources))
        if any(f.code == "XFA_FORM_REVIEW" for f in result.findings):
            bb, ff = xfa.recover(working, raw)
            result.findings.extend(ff)
            if bb:
                for b in result.blocks:
                    if any(
                        s.page and "please wait" in result.pages[s.page - 1].native_text.casefold()
                        for s in b.sources
                    ):
                        b.active = False
                result.blocks.extend(bb)
                for page in result.pages:
                    if "please wait" in page.native_text.casefold():
                        page.engine = "xfa_xml"
        content = quality.page_text(result.blocks, result.table_fragments)
        for page in result.pages:
            if (
                page.status == "excluded"
                or page.engine == "xfa_xml"
                or not options.verify_scans
                or (
                    page.image_coverage <= 0.5
                    and page.bad_character_fraction <= 0.01
                    and page.native_text.strip()
                )
            ):
                continue
            notify(f"Comparing rendered OCR on page {page.page}", page.page, len(result.pages))
            try:
                checkpoint = raw / f"ocr_{page.page:05}.json"
                data = (
                    json.loads(checkpoint.read_text())
                    if checkpoint.exists()
                    else ocr.recognize(working, page.page, options.ocr_languages)
                )
                exports.atomic(checkpoint, json.dumps(data))
                result.findings.extend(ocr.findings_for(page, data, content.get(page.page, "")))
                if (
                    page.engine.startswith("native")
                    and not page.native_text.strip()
                    and data["text"]
                ):
                    result.blocks.append(
                        Block(
                            id=f"p{page.page}:ocr_fallback",
                            kind="text",
                            raw_text=data["text"],
                            sources=[Source(page=page.page)],
                            attributes={"method": "rendered_ocr_fallback"},
                        )
                    )
                    page.engine, page.status = "rendered_ocr_fallback", "processed"
            except Exception as exc:
                result.findings.append(
                    Finding(
                        code="OCR_CHECK_FAILED",
                        severity="error",
                        message=f"Rendered OCR check failed: {type(exc).__name__}.",
                        sources=[Source(page=page.page)],
                    )
                )
        result.findings.extend(quality.recover_native_gaps(result))
    elif path.suffix.lower() in SHEET_SUFFIXES:
        working = path
        if options.pages:
            raise ValueError(
                "WORKSHEET_HAS_NO_PDF_PAGES: select cells after extraction or upload a published PDF"
            )
        notify("Reading native worksheet cells, formulas and visibility", 0, 1)
        result.blocks, result.table_fragments, ff = spreadsheets.parse(path, output)
        result.findings.extend(ff)
        shutil.copyfile(path, raw / ("original" + path.suffix.lower()))
    else:
        working = path
        shutil.copyfile(path, raw / ("original" + path.suffix.lower()))
        if options.pages:
            raise ValueError(
                "OFFICE_HAS_NO_PDF_PAGES: native Word citations do not claim print pagination"
            )
        if options.office_engine == "anydoc":
            result.blocks, result.table_fragments, ff = office.parse(path, output)
            result.findings.extend(ff)
        else:
            if path.suffix.lower() == ".doc":
                if not shutil.which("libreoffice"):
                    raise ValueError(
                        "LIBREOFFICE_REQUIRED: legacy DOC requires LibreOffice or a DOCX/PDF upload"
                    )
                subprocess.run(
                    [
                        "libreoffice",
                        "--headless",
                        "--convert-to",
                        "docx",
                        "--outdir",
                        str(output),
                        str(path),
                    ],
                    check=True,
                    capture_output=True,
                    timeout=120,
                )
                working = output / (path.stem + ".docx")
            if working.suffix.lower() == ".docx":
                try:
                    with zipfile.ZipFile(working) as archive:
                        if (
                            sum(i.file_size for i in archive.infolist()) > 512 * 1024 * 1024
                            or "word/document.xml" not in archive.namelist()
                        ):
                            raise ValueError("invalid or oversized DOCX package")
                except zipfile.BadZipFile as exc:
                    raise ValueError("INVALID_DOCX: not a valid Word package") from exc
            result.blocks, result.table_fragments = parser.parse(
                working, [], raw / "native_document.json"
            )
            native.retain(result, raw / "native_document.json", [], output)
    notify("Reconstructing headings, source grids and continuation links", 0, 1)
    if is_pdf:
        if not is_cad:
            pagination.analyze(result, working, raw, set(chosen), options, notify)
        pagination.mark_furniture(result)
    # Keep the unassembled input and primary output for reversible page selection.
    if cad_manifest is not None:
        from .cad.projection import apply

        apply(result, cad_manifest)
    exports.atomic(raw / "primary_input.json", result.model_dump_json(indent=2))
    from .derivation import assemble

    assemble(result, working, options, is_pdf)
    if is_pdf:
        _figures(result, working, output)
    exports.atomic(raw / "primary_document.json", result.model_dump_json(indent=2))
    if is_pdf:
        vision.collect(result, working, output, options, notify)
        for i, finding in enumerate(result.findings, 1):
            if not finding.id:
                finding.id = f"finding-{i:05}"
        result.chunks = chunking.build(result, options.chunk_chars)
    result.summary.update(
        visual_candidates=len(result.visual_candidates),
        visual_pending=sum(c.status == "pending" for c in result.visual_candidates),
        errors=sum(f.severity == "error" for f in result.findings),
        warnings=sum(f.severity == "warning" for f in result.findings),
    )
    result.summary.update(
        elapsed_seconds=round(time.perf_counter() - start, 3),
        chunks=len(result.chunks),
        chunks_blocked_for_qa=sum(c.blocked_for_qa for c in result.chunks),
        versions={
            p: importlib.metadata.version(p)
            for p in ["docling", "pypdfium2", "pypdf", "pdfplumber", "firecrawl-anydoc"]
        },
    )
    exports.write(result, output)
    notify("Extraction complete; inspect findings and sources", 1, 1)
    return result
