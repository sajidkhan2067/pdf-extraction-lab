"""Replaceable parser interface and adapters for Docling and native evidence."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from .models import Block, Cell, Options, Page, Source, Table
from .pdf_backend import PDF_LOCK

CONVERTER_LOCK = PDF_LOCK


class Parser(Protocol):
    def parse(self, path: Path, pages: list[int], output: Path, force: bool = False): ...


def _box(box, height):
    if not box:
        return None
    if box.get("coord_origin") == "BOTTOMLEFT":
        return box["l"], height - box["t"], box["r"], height - box["b"]
    return box["l"], box["t"], box["r"], box["b"]


def adapt(data: dict, page_map: list[int]):
    blocks, tables = [], []
    visited = set()

    def sources(item):
        result = []
        for prov in item.get("prov", []):
            local = prov["page_no"]
            height = data["pages"][str(local)]["size"]["height"]
            result.append(
                Source(
                    page=page_map[local - 1] if page_map else None,
                    bbox=_box(prov.get("bbox"), height) if page_map else None,
                    native_ref=item["self_ref"],
                )
            )
        return result or [Source(native_ref=item["self_ref"], coordinate_space="native_document")]

    def walk(reference, parent_figure=None):
        if reference in visited:
            return
        visited.add(reference)
        path = reference.removeprefix("#/").split("/")
        item = data[path[0]] if len(path) == 1 else data[path[0]][int(path[1])]
        kind = item.get("label")
        child_figure = parent_figure
        if kind and path[0] not in {"body", "furniture", "groups"}:
            provenance = sources(item)
            prefix = (
                (f"p{provenance[0].page}:" if provenance[0].page else f"batch{page_map[0]}:native:")
                if page_map
                else "native:"
            )
            identifier = prefix + item["self_ref"]
            if kind == "picture":
                child_figure = identifier
            block = Block(
                id=identifier,
                kind=kind,
                raw_text=item.get("orig") or item.get("text", ""),
                sources=provenance,
                level=item.get("level"),
                attributes={
                    "parser_text": item.get("text", ""),
                    "parser_ref": item["self_ref"],
                    "caption_refs": [prefix + x["$ref"] for x in item.get("captions", [])],
                    **({"parent_figure": parent_figure} if parent_figure else {}),
                },
            )
            blocks.append(block)
            if kind == "formula" and data.get("_pdf_lab", {}).get("formula_enrichment"):
                block.attributes["formula_candidate"] = {
                    "latex": item.get("text", ""),
                    "source_text": item.get("orig", ""),
                    "review_state": "unverified",
                    "model": "Docling CodeFormulaV2",
                }
            if page_map and provenance[0].page is None:
                block.attributes["provenance_warning"] = "page_mapping_unknown"
            if kind == "table":
                native = item.get("data", {})
                table = Table(
                    id=identifier,
                    page=provenance[0].page,
                    bbox=provenance[0].bbox,
                    num_rows=native.get("num_rows", 0),
                    num_cols=native.get("num_cols", 0),
                )
                ambiguous = len({s.page for s in provenance if s.page}) > 1
                if ambiguous:
                    table.page, table.bbox = None, None
                    block.attributes["provenance_warning"] = "multi_page_cell_mapping_unknown"
                local = (item.get("prov") or [{}])[0].get("page_no", 1)
                height = data.get("pages", {}).get(str(local), {}).get("size", {}).get("height", 0)
                for index, cell in enumerate(native.get("table_cells", [])):
                    table.cells.append(
                        Cell(
                            id=f"{identifier}:cell:{index}",
                            row=cell["start_row_offset_idx"],
                            col=cell["start_col_offset_idx"],
                            row_span=cell.get("row_span", 1),
                            col_span=cell.get("col_span", 1),
                            raw_text=cell.get("text", ""),
                            column_header=cell.get("column_header", False),
                            row_header=cell.get("row_header", False),
                            sources=[
                                Source(
                                    page=table.page,
                                    bbox=_box(cell.get("bbox"), height)
                                    if page_map and not ambiguous
                                    else None,
                                    native_ref=f"{item['self_ref']}/cell/{index}",
                                    coordinate_space="native_document"
                                    if not page_map or ambiguous
                                    else "display_page_points_top_left",
                                )
                            ],
                        )
                    )
                tables.append(table)
        for child in item.get("children", []):
            walk(child["$ref"], child_figure)

    walk("#/body")
    if data.get("furniture"):
        walk("#/furniture")
    return blocks, tables


@lru_cache(maxsize=8)
def converter(
    threads: int,
    languages: tuple[str, ...],
    force: bool,
    timeout: float = 600,
    formula_enrichment: bool = False,
):
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import (
        HeadingHierarchyOptions,
        PdfPipelineOptions,
        TesseractCliOcrOptions,
    )
    from docling.document_converter import DocumentConverter, PdfFormatOption

    options = PdfPipelineOptions()
    options.document_timeout = timeout
    options.accelerator_options = AcceleratorOptions(
        num_threads=threads, device=AcceleratorDevice.CPU
    )
    options.ocr_options = TesseractCliOcrOptions(lang=list(languages), force_full_page_ocr=force)
    options.heading_hierarchy_options = HeadingHierarchyOptions(enabled=True)
    options.do_formula_enrichment = formula_enrichment
    return DocumentConverter(
        format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)}
    )


class DoclingParser:
    def __init__(self, options: Options):
        self.options = options

    def parse(self, path: Path, pages: list[int], output: Path, force=False):
        with CONVERTER_LOCK:
            result = converter(
                self.options.threads,
                tuple(self.options.ocr_languages),
                force,
                self.options.batch_timeout_seconds,
                self.options.formula_enrichment,
            ).convert(path)
            data = result.document.export_to_dict()
            data["_pdf_lab"] = {"formula_enrichment": self.options.formula_enrichment}
        output.write_text(json.dumps(data, ensure_ascii=False))
        if result.status.value != "success":
            raise RuntimeError(
                f"Structured conversion returned {result.status.value}; partial raw output was retained"
            )
        return adapt(data, pages)


def native_blocks(pages: list[Page]):
    return [
        Block(
            id=f"p{p.page}:native:{i}",
            kind="text",
            raw_text=line["text"],
            sources=[Source(page=p.page, bbox=line["bbox"])],
            attributes={"font_size": line["size"], "bold": line["bold"], "parser": "native"},
        )
        for p in pages
        for i, line in enumerate(p.native_lines)
    ]
