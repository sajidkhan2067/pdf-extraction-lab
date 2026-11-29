"""Optional local visual alternatives. Model output never overwrites values.

Whole-page alternatives retain surrounding headings and other table regions.
Their adoption is an explicit review decision. Adjacent pages remain separate
source pages, and the normal continuation checks run after adoption.
"""

import hashlib
import importlib.util
import json
import os
import sys
import time
from functools import lru_cache
from pathlib import Path

from lxml import html

from . import pdf_backend, tables, workers
from .models import Block, Cell, Finding, Source, Table, VisualCandidate

TRIGGERS = {
    "PARSER_FAILED",
    "EMPTY_EXTRACTION",
    "UNRESOLVED_TABLE_CAPTION",
    "TABLE_SUBROW_ALIGNMENT_UNVERIFIED",
    "TABLE_VECTOR_GRID_DISAGREEMENT",
    "TABLE_VECTOR_TEXT_DISAGREEMENT",
    "MISSING_TABLE_TEXT",
    "BROKEN_CHARACTER_MAPPING",
    "OCR_LOW_QUALITY",
    "NATIVE_OCR_NUMERIC_DISAGREEMENT",
    "OVERLAPPING_CELLS",
}
ADAPTER_VERSION = "1"


@lru_cache(maxsize=4)
def _model_digest(paths_and_stats):
    digest = hashlib.sha256()
    for name, _, _ in paths_and_stats:
        path = Path(name)
        digest.update(path.name.encode())
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
    return digest.hexdigest()


def model_identity(directory):
    files = sorted(
        p
        for p in Path(directory).iterdir()
        if p.is_file() and p.suffix in {".json", ".yml", ".safetensors", ".pdiparams"}
    )
    stats = tuple((str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files)
    return {"sha256": _model_digest(stats), "file_count": len(files)}


def configuration():
    cache = Path.home() / ".paddlex" / "official_models"
    executable = os.getenv("PDF_LAB_VISION_PYTHON")
    if not executable and importlib.util.find_spec("paddleocr"):
        executable = sys.executable
    return {
        "python": executable,
        "layout_model": str(
            Path(os.getenv("PDF_LAB_LAYOUT_MODEL", str(cache / "PP-DocLayoutV3"))).expanduser()
        ),
        "vision_model": str(
            Path(os.getenv("PDF_LAB_VISION_MODEL", str(cache / "PaddleOCR-VL-1.6"))).expanduser()
        ),
    }


def capability():
    settings = configuration()
    ready = bool(
        settings["python"]
        and Path(settings["python"]).is_file()
        and all(Path(settings[key]).is_dir() for key in ("layout_model", "vision_model"))
    )
    return {
        "configured": ready,
        "processing": "local",
        "model": "PaddleOCR-VL-1.6-0.9B",
        "adoption": "explicit_review",
        "runtime_checked": False,
    }


def _html_table(content, identifier, source):
    if content.count("<table") != content.count("</table>") or content.count(
        "<tr"
    ) != content.count("</tr>"):
        raise ValueError("Incomplete table markup, possibly generation truncation")
    root = html.fromstring(content, parser=html.HTMLParser(no_network=True))
    elements = [root] if root.tag == "table" else root.xpath(".//table")
    if len(elements) != 1 or elements[0].xpath(".//table"):
        raise ValueError("Expected one unnested table")
    cells, occupied, width, height = [], set(), 0, 0
    rows = elements[0].xpath(".//tr")
    for r, row in enumerate(rows):
        col = 0
        for c in row.xpath("./th|./td"):
            while (r, col) in occupied:
                col += 1
            rs, cs = int(c.get("rowspan", 1)), int(c.get("colspan", 1))
            if rs < 1 or cs < 1 or rs > 1000 or cs > 100 or (r + rs) * (col + cs) > 100_000:
                raise ValueError("Invalid or oversized generated cell span")
            positions = {(rr, cc) for rr in range(r, r + rs) for cc in range(col, col + cs)}
            if positions & occupied:
                raise ValueError("Overlapping generated cell spans")
            occupied.update(positions)
            # A model table box is not a per-cell box. Preserve table-level
            # evidence explicitly, including the HTML cell reference.
            cell_source = source.model_copy(update={"native_ref": f"{identifier}:html:r{r}c{col}"})
            cells.append(
                Cell(
                    id=f"{identifier}:r{r}c{col}",
                    row=r,
                    col=col,
                    row_span=rs,
                    col_span=cs,
                    raw_text=" ".join(c.itertext()).strip(),
                    column_header=c.tag == "th" or bool(c.xpath("ancestor::thead")),
                    sources=[cell_source],
                )
            )
            width, height = max(width, col + cs), max(height, r + rs)
            col += cs
    if height != len(rows) or not cells:
        raise ValueError("Generated table is empty or spans absent rows")
    return Table(
        id=identifier,
        page=source.page,
        bbox=source.bbox,
        num_rows=height,
        num_cols=width,
        cells=cells,
        geometry_method="paddle_table_region_only",
    )


def adapt(data, page, width, height, candidate_id):
    image_width, image_height = float(data["width"]), float(data["height"])
    if image_width <= 0 or image_height <= 0:
        raise ValueError("Invalid visual page dimensions")
    blocks, fragments = [], []
    labels = {
        "doc_title": "title",
        "paragraph_title": "section_header",
        "figure_title": "caption",
        "table_title": "caption",
        "image": "picture",
        "header": "page_header",
        "footer": "page_footer",
        "number": "page_number",
        "footnote": "footnote",
        "display_formula": "formula",
    }
    entries = data.get("parsing_res_list", [])
    if not entries:
        raise ValueError("The visual parser returned no content blocks")
    for i, item in enumerate(entries):
        bbox = item.get("block_bbox")
        if not bbox or len(bbox) != 4:
            raise ValueError("Missing visual block coordinates")
        box = (
            bbox[0] * width / image_width,
            bbox[1] * height / image_height,
            bbox[2] * width / image_width,
            bbox[3] * height / image_height,
        )
        box = pdf_backend.clip_box(box, width, height)
        if box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError("Visual block outside source page")
        identifier = f"{candidate_id}:block:{i}"
        source = Source(page=page, bbox=box, native_ref=f"paddle:block:{item.get('block_id', i)}")
        label, content = item.get("block_label", "text"), item.get("block_content", "")
        block = Block(
            id=identifier,
            kind="table" if label == "table" else labels.get(label, "text"),
            raw_text="" if label == "table" else content,
            sources=[source],
            attributes={
                "parser": "paddleocr-vl-1.6",
                "visual_candidate_id": candidate_id,
                "source_label": label,
                "model_order": item.get("block_order"),
                "provenance_resolution": "region",
            },
        )
        blocks.append(block)
        if label == "table":
            table = _html_table(content, identifier, source)
            tables.normalize(table)
            fragments.append(table)
    return blocks, fragments


def uncertain_pages(result):
    reasons = {}
    for finding in result.findings:
        if finding.code not in TRIGGERS:
            continue
        for source in finding.sources:
            if source.page and result.pages[source.page - 1].status != "excluded":
                reasons.setdefault(source.page, set()).add(finding.code)
    return {page: sorted(codes) for page, codes in sorted(reasons.items())}


def collect(result, path, output, options, notify):
    if not options.vision_fallback:
        return
    targets = uncertain_pages(result)
    if not targets:
        return
    if not capability()["configured"]:
        result.findings.append(
            Finding(
                code="VISUAL_FALLBACK_UNAVAILABLE",
                severity="error",
                message="Local visual fallback was requested but its Python environment or cached model directories are unavailable. No hosted service was called.",
                sources=[Source(page=n) for n in targets],
            )
        )
        return
    config = configuration()
    try:
        identities = {key: model_identity(config[key]) for key in ("layout_model", "vision_model")}
    except OSError as exc:
        result.findings.append(
            Finding(
                code="VISUAL_FALLBACK_FAILED",
                severity="error",
                message=f"Local visual model files could not be read: {type(exc).__name__}. Primary extraction remains active.",
                sources=[Source(page=n) for n in targets],
            )
        )
        return
    for position, (number, reasons) in enumerate(targets.items()):
        if position >= options.vision_max_pages:
            result.findings.append(
                Finding(
                    code="VISUAL_BUDGET_EXHAUSTED",
                    message="Additional uncertain pages exceed the configured visual fallback page budget.",
                    sources=[Source(page=number)],
                )
            )
            continue
        page = result.pages[number - 1]
        identifier = f"visual:p{number}"
        folder = output / "raw" / f"visual_{number:05}"
        folder.mkdir(exist_ok=True)
        fingerprint = {
            "source_sha256": result.sha256,
            "physical_page": number,
            "dpi": 200,
            "max_new_tokens": options.vision_max_new_tokens,
            "adapter_version": ADAPTER_VERSION,
            "engine": "paddleocr-vl-1.6",
            "recognition": "transformers",
            "dtype": "bfloat16",
            "device": "cpu",
            "models": identities,
        }
        manifest = folder / "complete.json"
        notify(
            f"Reading visual alternative for physical page {number}",
            position,
            min(len(targets), options.vision_max_pages),
        )
        started = time.perf_counter()
        try:
            cached = json.loads(manifest.read_text()) if manifest.exists() else None
            if not cached or cached["fingerprint"] != fingerprint:
                manifest.unlink(missing_ok=True)
                image = folder / "source.png"
                pdf_backend.render(path, number, dpi=200).save(image)
                destination = folder / "model_output"
                destination.mkdir(exist_ok=True)
                # Remove earlier incomplete outputs before retrying this page.
                for stale in destination.glob("*_res.json"):
                    stale.unlink()
                request = folder / "request.json"
                request.write_text(
                    json.dumps(
                        {
                            **config,
                            "image": str(image.resolve()),
                            "output": str(destination.resolve()),
                            "max_new_tokens": options.vision_max_new_tokens,
                        }
                    )
                )
                env = workers.module_environment()
                env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
                workers.run(
                    [config["python"], "-m", "pdf_extractor.vision_worker", str(request.resolve())],
                    folder / "worker.log",
                    options.vision_timeout_seconds,
                    env,
                )
                files = list(destination.glob("*_res.json"))
                if len(files) != 1:
                    raise ValueError("Visual worker did not produce exactly one raw page")
                cached = {
                    "fingerprint": fingerprint,
                    "file": str(files[0].relative_to(output)),
                    "wall_seconds": round(time.perf_counter() - started, 3),
                }
            raw_path = output / cached["file"]
            blocks, fragments = adapt(
                json.loads(raw_path.read_text()), number, page.width, page.height, identifier
            )
            manifest.write_text(json.dumps(cached, indent=2))
            result.visual_candidates.append(
                VisualCandidate(
                    id=identifier,
                    source=Source(page=number, bbox=(0, 0, page.width, page.height)),
                    reasons=reasons,
                    blocks=blocks,
                    tables=fragments,
                    raw_file=cached["file"],
                    settings={
                        **fingerprint,
                        "wall_seconds": cached["wall_seconds"],
                        "cell_provenance": "table_region_only",
                    },
                )
            )
            result.findings.append(
                Finding(
                    code="VISUAL_ALTERNATIVE_PENDING",
                    severity="error",
                    message="A local vision model produced an alternative for this page. Compare all values and header roles with the source before adopting it. Primary extraction remains active.",
                    sources=[Source(page=number)],
                    evidence={"candidate_id": identifier},
                )
            )
        except Exception as exc:
            result.findings.append(
                Finding(
                    code="VISUAL_FALLBACK_FAILED",
                    severity="error",
                    message=f"Local visual fallback failed or timed out: {type(exc).__name__}. Primary extraction remains active.",
                    sources=[Source(page=number)],
                    evidence={"detail": str(exc)[:250]},
                )
            )
