"""Small, loss-aware adapters for comparison, not application ingestion adapters.

Never infer that two table fragments were joined just because their columns
match. Never invent cell bounding boxes where a backend only gives table boxes.
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from zipfile import ZipFile

from bs4 import BeautifulSoup


def text(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).split())


def html_text(value: str) -> str:
    return text(BeautifulSoup(value, "html.parser").get_text(" ", strip=True))


def expand_cells(cells: list[dict]) -> list[list[str]]:
    """Expand explicit row/column spans without guessing absent cells."""
    if not cells:
        return []
    height = max(c["row"] + c.get("row_span", 1) for c in cells)
    width = max(c["col"] + c.get("col_span", 1) for c in cells)
    if height > 10000 or width > 1000:
        raise ValueError("Unreasonable table dimensions in backend output")
    grid = [[""] * width for _ in range(height)]
    occupied = set()
    for cell in cells:
        for row in range(cell["row"], cell["row"] + cell.get("row_span", 1)):
            for col in range(cell["col"], cell["col"] + cell.get("col_span", 1)):
                if (row, col) in occupied:
                    raise ValueError(f"Overlapping table cells at row={row}, col={col}")
                occupied.add((row, col))
                grid[row][col] = text(cell["raw_text"])
    return grid


def html_tables(html: str) -> list[list[list[str]]]:
    grids = []
    for table in BeautifulSoup(html, "html.parser").find_all("table"):
        cells = []
        occupied = set()
        rows = [r for r in table.find_all("tr") if r.find_parent("table") is table]
        for row_index, row in enumerate(rows):
            col = 0
            for cell in row.find_all(["th", "td"], recursive=False):
                while (row_index, col) in occupied:
                    col += 1
                rs, cs = int(cell.get("rowspan", 1)), int(cell.get("colspan", 1))
                if rs < 1 or cs < 1 or rs > 10000 or cs > 1000:
                    raise ValueError("Unsupported table span")
                cells.append(
                    {
                        "row": row_index,
                        "col": col,
                        "row_span": rs,
                        "col_span": cs,
                        "raw_text": cell.get_text(" ", strip=True),
                    }
                )
                occupied.update(
                    (r, c) for r in range(row_index, row_index + rs) for c in range(col, col + cs)
                )
                col += cs
        grids.append(expand_cells(cells))
    return grids


def baseline(document: dict, pages: list[int]) -> dict:
    selected = set(pages)
    tables = [
        {
            "id": table["id"],
            "page": table["page"],
            "bbox": table["bbox"],
            "grid": expand_cells(table["cells"]),
            "headers": table["headers"],
            "caption": table["caption"],
            "cell_provenance": True,
            "coordinate_space": "display_page_points_top_left",
        }
        for table in document["table_fragments"]
        if table["page"] in selected
    ]
    blocks = [
        {
            "id": block["id"],
            "kind": block["kind"],
            "text": text(block["raw_text"]),
            "page": source["page"],
            "bbox": source.get("bbox"),
        }
        for block in document["blocks"]
        if block["active"]
        for source in block["sources"]
        if source["page"] in selected
    ]
    fragment_pages = {table["id"]: table["page"] for table in document["table_fragments"]}
    joins = []
    for table in document["tables"]:
        original_pages = sorted({fragment_pages[ref] for ref in table["fragment_ids"]})
        if len(original_pages) > 1 and set(original_pages).intersection(selected):
            joins.append({"id": table["id"], "pages": original_pages, "joins": table["joins"]})
    return {"tables": tables, "blocks": blocks, "explicit_joins": joins}


def mineru(path: Path) -> dict:
    with ZipFile(path) as archive:
        document = json.loads(archive.read("middle_json.json"))
    tables, blocks, joins = [], [], []
    for page in document["pages"]:
        physical = page["page_idx"] + 1
        for block in page["blocks"]:
            identifier = f"p{physical}:{block['index']}"
            content = block.get("content", [])
            if block["type"] == "table":
                for part in content:
                    if part["type"] == "table_body":
                        for grid in html_tables(part["content"]):
                            tables.append(
                                {
                                    "id": identifier,
                                    "page": physical,
                                    "bbox": block["bbox"],
                                    "grid": grid,
                                    "cell_provenance": False,
                                    "coordinate_space": "normalized_0_1_top_left",
                                    "continues_prev": block.get("continues_prev"),
                                }
                            )
                if block.get("continues_prev"):
                    joins.append(
                        {
                            "id": identifier,
                            "page": physical,
                            "continues_prev": block["continues_prev"],
                        }
                    )

            def plain(parts: list) -> str:
                return " ".join(
                    p["content"]
                    if isinstance(p.get("content"), str)
                    else plain(p.get("content", []))
                    for p in parts
                )

            blocks.append(
                {
                    "id": identifier,
                    "page": physical,
                    "kind": block["type"],
                    "text": text(plain(content)),
                    "bbox": block["bbox"],
                }
            )
    return {"tables": tables, "blocks": blocks, "explicit_joins": joins}


def marker(path: Path) -> dict:
    document = json.loads(path.read_text())
    tables, blocks = [], []

    def visit(block: dict) -> None:
        identifier = block.get("id", "")
        match = re.match(r"/page/(\d+)/", identifier)
        if match:
            physical = int(match[1]) + 1
            kind, html = block["block_type"], block.get("html", "")
            if kind == "Table":
                for grid in html_tables(html):
                    tables.append(
                        {
                            "id": identifier,
                            "page": physical,
                            "bbox": block.get("bbox"),
                            "grid": grid,
                            "cell_provenance": False,
                            "coordinate_space": "page_points_top_left",
                        }
                    )
            if kind != "Page":
                blocks.append(
                    {
                        "id": identifier,
                        "page": physical,
                        "kind": kind,
                        "text": html_text(html),
                        "bbox": block.get("bbox"),
                    }
                )
        for child in block.get("children") or []:
            visit(child)

    visit(document)
    return {"tables": tables, "blocks": blocks, "explicit_joins": []}


def paddle(folder: Path) -> dict:
    tables, blocks = [], []
    for page_dir in sorted(folder.glob("page_*")):
        physical = int(page_dir.name.split("_")[-1])
        for path in page_dir.glob("*.json"):
            document = json.loads(path.read_text())
            document = document.get("res", document)
            for index, block in enumerate(document["parsing_res_list"]):
                identifier = f"p{physical}:{index}"
                html = block["block_content"]
                if block["block_label"] == "table":
                    for grid in html_tables(html):
                        tables.append(
                            {
                                "id": identifier,
                                "page": physical,
                                "bbox": block["block_bbox"],
                                "grid": grid,
                                "cell_provenance": False,
                                "coordinate_space": "rendered_image_pixels_top_left",
                            }
                        )
                blocks.append(
                    {
                        "id": identifier,
                        "page": physical,
                        "kind": block["block_label"],
                        "text": html_text(html),
                        "bbox": block["block_bbox"],
                    }
                )
    # Shared global group IDs are scoped to a contiguous original-page window.
    selected = json.loads((folder / "execution.json").read_text())["physical_pages_1_based"]
    window_for_page = {}
    start = previous = None
    for physical in selected:
        if previous is None or physical != previous + 1:
            start = physical
        window_for_page[physical] = start
        previous = physical
    grouped: dict[tuple, set[int]] = {}
    for page_dir in (folder / "restructured").glob("page_*"):
        physical = int(page_dir.name.split("_")[-1])
        for path in page_dir.glob("*.json"):
            document = json.loads(path.read_text())
            document = document.get("res", document)
            for block in document["parsing_res_list"]:
                group_id = block.get("global_group_id")
                if block["block_label"] == "table" and group_id is not None:
                    key = (window_for_page[physical], group_id)
                    grouped.setdefault(key, set()).add(physical)
    joins = [
        {"id": f"window{key[0]}:group{key[1]}", "pages": sorted(pages)}
        for key, pages in grouped.items()
        if len(pages) > 1
    ]
    return {
        "tables": tables,
        "blocks": blocks,
        "explicit_joins": joins,
        "join_evaluation": "Shared global_group_id in official restructure output",
    }
