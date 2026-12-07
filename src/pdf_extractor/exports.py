"""Atomic portable exports. Raw strings remain authoritative in JSON."""

import csv
import io
import json
import re
import zipfile
from pathlib import Path


def atomic(path: Path, text: str):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def safe_csv(value):
    value = str(value)
    return (
        "'" + value
        if value.lstrip().startswith(("=", "+", "-", "@"))
        and not re.fullmatch(r"\s*[+-]?[\d,.]+\s*", value)
        else value
    )


def csv_text(table):
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow([safe_csv(x) for x in table.headers])
    writer.writerows([[safe_csv(x) for x in row] for row in table.rows])
    return stream.getvalue()


def write(result, output):
    if result.source_derivation.get("kind") == "cad_annotation_text_rendition":
        atomic(output / "cad_manifest.json", (output / "cad/manifest.json").read_text())
    elif result.source_derivation.get("kind") == "visio_pdf_conversion":
        from . import visio

        visio.verify(result, output)
        atomic(output / "visio_manifest.json", (output / "visio/manifest.json").read_text())
    elif result.source_derivation.get("kind") == "inventor_project_metadata":
        from . import ipj

        ipj.verify(result, output)
        atomic(output / "ipj_manifest.json", (output / "ipj/manifest.json").read_text())
    from . import citations, native, retrieval
    from .pagination import citation

    output.mkdir(parents=True, exist_ok=True)
    native_data = native.manifest(result, output)
    if any(
        not d["artifact_verified"] or not d["identity_verified"] for d in native_data["documents"]
    ):
        raise ValueError(
            "Native parser artifact is missing or changed; restore the retained evidence before exporting"
        )
    atomic(output / "native_manifest.json", json.dumps(native_data, indent=2, ensure_ascii=False))
    page_map = [
        {**citation(p).model_dump(mode="json"), "numbering": p.numbering.model_dump(mode="json")}
        for p in result.pages
    ]
    atomic(
        output / "pagination.json",
        json.dumps(
            {
                "standard": "pdf-extraction-lab-pagination-1.0",
                "physical_page_base": 1,
                "physical_index_base": 0,
                "pages": page_map,
                "segments": result.pagination_segments,
                "source_derivation": result.source_derivation,
                "notice": "Observed printed labels are unverified. Missing labels are not inferred. Physical pages remain the source key.",
            },
            indent=2,
            ensure_ascii=False,
        ),
    )
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(
        [
            "physical_page",
            "physical_index",
            "pdf_label",
            "printed_label",
            "printed_status",
            "printed_confidence",
            "method",
            "raw_evidence",
            "ocr_status",
        ]
    )
    for p in result.pages:
        selected = p.numbering.selected
        writer.writerow(
            [
                safe_csv(x)
                for x in [
                    p.page,
                    p.page - 1,
                    p.label,
                    selected.label if selected else "",
                    p.numbering.status,
                    p.numbering.confidence,
                    selected.method if selected else "",
                    selected.raw_text if selected else "",
                    p.numbering.ocr_status,
                ]
            ]
        )
    atomic(output / "page_map.csv", "\ufeff" + stream.getvalue())
    atomic(output / "document.json", result.model_dump_json(indent=2))
    atomic(
        output / "alternatives.json",
        json.dumps(
            [c.model_dump(mode="json") for c in result.visual_candidates],
            indent=2,
            ensure_ascii=False,
        ),
    )
    atomic(
        output / "issues.json",
        json.dumps(
            [f.model_dump(mode="json") for f in result.findings], indent=2, ensure_ascii=False
        ),
    )
    atomic(output / "chunks.jsonl", "\n".join(c.model_dump_json() for c in result.chunks))
    records = retrieval.build(result)
    atomic(
        output / "citations.jsonl",
        "\n".join(json.dumps(c, ensure_ascii=False) for c in citations.registry(records)),
    )
    atomic(
        output / "retrieval.jsonl", "\n".join(json.dumps(r, ensure_ascii=False) for r in records)
    )
    atomic(
        output / "retrieval_manifest.json",
        json.dumps(retrieval.manifest(result, records), indent=2),
    )
    lines = [
        "# " + result.title,
        "",
        "> Automatically extracted. Review findings against original sources.",
        "",
    ]
    table_index = {t.id: t for t in result.table_fragments}
    for block in result.blocks:
        if not block.active or block.furniture:
            continue
        if block.kind in {"title", "section_header"}:
            lines.append("#" * min(6, (block.level or 1) + 1) + " " + block.raw_text)
        elif block.kind == "table" and block.id in table_index:
            table = table_index[block.id]
            if table.headers:

                def clean(x):
                    return x.replace("|", "\\|").replace("\n", " ")

                lines.extend(
                    [
                        "**" + (table.caption or "Table fragment") + "**",
                        "| " + " | ".join(map(clean, table.headers)) + " |",
                        "| " + " | ".join("---" for _ in table.headers) + " |",
                    ]
                )
                lines.extend("| " + " | ".join(map(clean, row)) + " |" for row in table.rows)
        elif block.attributes.get("formula_candidate"):
            candidate = block.attributes["formula_candidate"]
            lines.extend(
                [
                    "**Formula transcription candidate (unverified)**",
                    "",
                    "```latex",
                    candidate["latex"],
                    "```",
                    "",
                    "Source text: " + block.raw_text,
                ]
            )
        elif block.raw_text:
            lines.append(block.raw_text)
        elif block.attributes.get("image_file"):
            lines.append(f"![Source figure]({block.attributes['image_file']})")
        else:
            continue
        lines.extend(
            [
                "",
                f"<!-- block: {block.id}; physical source pages: {','.join(str(s.page) for s in block.sources if s.page) or 'native document'} -->",
                "",
            ]
        )
    atomic(output / "document.md", "\n".join(lines))
    tables = output / "tables"
    tables.mkdir(exist_ok=True)
    expected = set()
    for i, table in enumerate(result.tables, 1):
        name = f"table_{i:03}.csv"
        expected.add(name)
        atomic(tables / name, "\ufeff" + csv_text(table))
    for stale in tables.glob("table_[0-9][0-9][0-9].csv"):
        if stale.name not in expected:
            stale.unlink()
    temporary = output / "extraction.zip.tmp"
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in [
            "document.json",
            "document.md",
            "issues.json",
            "chunks.jsonl",
            "pagination.json",
            "page_map.csv",
            "alternatives.json",
            "retrieval.jsonl",
            "retrieval_manifest.json",
            "native_manifest.json",
            "citations.jsonl",
        ]:
            archive.write(output / name, name)
        for name in sorted(expected):
            archive.write(tables / name, "tables/" + name)
        for block in result.blocks:
            image = block.attributes.get("image_file")
            if image and (output / image).exists():
                archive.write(output / image, image)
        if (output / "review.json").exists():
            archive.write(output / "review.json", "review.json")
        retained = {
            "raw/primary_input.json",
            "raw/primary_document.json",
            "raw/anydoc.json",
            "visual_review.jsonl",
        }
        retained.update(c.raw_file for c in result.visual_candidates)
        retained.update(d.artifact for d in result.native_documents)
        if result.source_derivation.get("kind") == "cad_annotation_text_rendition":
            retained.update({"source.pdf", "cad_manifest.json"})
            retained.update(
                str(p.relative_to(output)) for p in (output / "cad").iterdir() if p.is_file()
            )
        elif result.source_derivation.get("kind") == "visio_pdf_conversion":
            retained.update({"source.pdf", "visio_manifest.json"})
            retained.update(
                str(p.relative_to(output)) for p in (output / "visio").iterdir() if p.is_file()
            )
        elif result.source_derivation.get("kind") == "inventor_project_metadata":
            retained.add("ipj_manifest.json")
            retained.update(
                str(p.relative_to(output)) for p in (output / "ipj").iterdir() if p.is_file()
            )
        retained.update(
            str(p.relative_to(output)) for p in (output / "raw" / "assets").glob("*.bin")
        )
        retained.update(
            str(p.relative_to(output)) for p in (output / "raw" / "office_parts").glob("*.xml")
        )
        retained.update(
            str(p.relative_to(output))
            for p in (output / "raw").glob("review_before_selection_*.json")
        )
        for name in sorted(retained):
            path = output / name
            if path.is_file() and path.resolve().is_relative_to(output.resolve()):
                archive.write(path, name)
    temporary.replace(output / "extraction.zip")
