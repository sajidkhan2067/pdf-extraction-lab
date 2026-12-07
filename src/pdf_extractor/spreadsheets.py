"""Exact OOXML cell inventory. Formulas are retained, never executed or recalculated."""

import json
import posixpath
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from openpyxl.styles.numbers import BUILTIN_FORMATS

from .models import Block, Finding, Source
from .office_text import decode_xstring
from .packages import Package

NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CELL = re.compile(r"([A-Z]{1,3})([1-9][0-9]{0,6})\Z")
MAX_CELLS = 100_000
MAX_TEXT = 10_000_000


def cell_position(value):
    match = CELL.fullmatch(value or "")
    if not match:
        raise ValueError("INVALID_WORKSHEET_CELL: expected an A1 cell address")
    col = 0
    for char in match[1]:
        col = col * 26 + ord(char) - 64
    row = int(match[2])
    if col > 16_384 or row > 1_048_576:
        raise ValueError("INVALID_WORKSHEET_CELL: address exceeds Excel limits")
    return row, col


def rich_text(element):
    if element is None:
        return ""
    return "".join(element.xpath("./s:t/text() | ./s:r/s:t/text()", namespaces=NS))


def _target(target):
    if "\\" in target or ":" in target:
        raise ValueError("UNSUPPORTED_WORKSHEET_TARGET: invalid package relationship")
    name = posixpath.normpath(target.lstrip("/") if target.startswith("/") else "xl/" + target)
    if not name.startswith("xl/") or ".." in name.split("/"):
        raise ValueError("UNSUPPORTED_WORKSHEET_TARGET: relationship leaves the workbook")
    return name


def inventory(path):
    sheets, character_count, cell_count = [], 0, 0
    with Package(path) as package:
        if "xl/workbook.xml" not in package.entries:
            raise ValueError("INVALID_XLSX: missing workbook part")
        workbook = package.xml("xl/workbook.xml")
        if workbook.tag != f"{{{NS['s']}}}workbook":
            raise ValueError("UNSUPPORTED_WORKBOOK_SCHEMA: expected transitional SpreadsheetML")
        relationships = {r.get("Id"): r for r in package.xml("xl/_rels/workbook.xml.rels")}
        strings = []
        if "xl/sharedStrings.xml" in package.entries:
            strings = [rich_text(e) for e in package.xml("xl/sharedStrings.xml")]
            if sum(map(len, strings)) > MAX_TEXT:
                raise ValueError(
                    "WORKSHEET_TEXT_LIMIT: shared strings exceed 10 million characters"
                )
        formats = dict(BUILTIN_FORMATS)
        styles = [0]
        if "xl/styles.xml" in package.entries:
            style = package.xml("xl/styles.xml")
            formats.update(
                {
                    int(e.get("numFmtId")): e.get("formatCode")
                    for e in style.findall("s:numFmts/s:numFmt", NS)
                }
            )
            styles = [int(e.get("numFmtId", "0")) for e in style.findall("s:cellXfs/s:xf", NS)] or [
                0
            ]
        declared_sheets = workbook.findall("s:sheets/s:sheet", NS)
        names = [s.get("name", "").casefold() for s in declared_sheets]
        if not names or any(not name for name in names) or len(set(names)) != len(names):
            raise ValueError(
                "INVALID_WORKSHEET_NAMES: missing or duplicate sheet names cannot identify citations"
            )
        if len(declared_sheets) > 256:
            raise ValueError("WORKSHEET_SHEET_LIMIT: workbook exceeds 256 sheets")
        for sheet in declared_sheets:
            name = sheet.get("name", "")
            relationship = relationships.get(sheet.get(f"{{{REL}}}id"))
            if relationship is None or relationship.get("TargetMode") == "External":
                raise ValueError(
                    "INVALID_WORKSHEET_RELATIONSHIP: sheet is not a local package part"
                )
            part = _target(relationship.get("Target", ""))
            xml = package.xml(part)
            if xml.tag != f"{{{NS['s']}}}worksheet":
                sheets.append(
                    {
                        "name": name,
                        "part": part,
                        "state": sheet.get("state", "visible"),
                        "unsupported": True,
                        "cells": [],
                    }
                )
                continue
            hidden_rows = {
                int(r.get("r"))
                for r in xml.findall("s:sheetData/s:row", NS)
                if r.get("hidden") in {"1", "true"}
            }
            hidden_cols = [
                (int(c.get("min")), int(c.get("max")))
                for c in xml.findall("s:cols/s:col", NS)
                if c.get("hidden") in {"1", "true"}
            ]
            merges = [e.get("ref") for e in xml.findall("s:mergeCells/s:mergeCell", NS)]
            cells, seen = [], set()
            for element in xml.findall("s:sheetData/s:row/s:c", NS):
                if len(seen) >= 500_000:
                    raise ValueError(
                        "WORKSHEET_CELL_LIMIT: sheet exceeds 500,000 stored cell nodes"
                    )
                address = element.get("r")
                row, col = cell_position(address)
                declared_row = element.getparent().get("r")
                if declared_row is not None and int(declared_row) != row:
                    raise ValueError(
                        "INVALID_WORKSHEET_ROW: cell address disagrees with its row container"
                    )
                if address in seen:
                    raise ValueError(
                        "DUPLICATE_WORKSHEET_CELL: one address has multiple definitions"
                    )
                seen.add(address)
                value = element.find("s:v", NS)
                stored = value.text if value is not None else None
                formula = element.find("s:f", NS)
                inline = element.find("s:is", NS)
                if value is None and formula is None and inline is None:
                    continue
                kind = element.get("t", "n")
                if kind not in {"n", "d", "s", "inlineStr", "str", "b", "e"}:
                    raise ValueError("UNSUPPORTED_WORKSHEET_CELL_TYPE: unknown cell encoding")
                if kind == "s":
                    try:
                        index = int(stored)
                        if index < 0:
                            raise ValueError
                        text = strings[index]
                    except (ValueError, TypeError, IndexError) as exc:
                        raise ValueError(
                            "INVALID_SHARED_STRING: worksheet string index is unavailable"
                        ) from exc
                elif kind == "inlineStr":
                    text = rich_text(inline)
                else:
                    text = stored or ""
                encoded_text, escape_uncertain = None, False
                if kind in {"s", "inlineStr", "str"}:
                    encoded_text = text
                    text, escape_uncertain = decode_xstring(text)
                if kind == "b" and stored not in {None, "0", "1"}:
                    raise ValueError(
                        "INVALID_WORKSHEET_BOOLEAN: Boolean value is neither zero nor one"
                    )
                if kind == "n" and stored is not None:
                    try:
                        if not Decimal(stored).is_finite():
                            raise InvalidOperation
                    except InvalidOperation as exc:
                        raise ValueError(
                            "INVALID_WORKSHEET_NUMBER: numeric cell has an invalid scalar"
                        ) from exc
                style_index = int(element.get("s", "0"))
                if not 0 <= style_index < len(styles):
                    raise ValueError("INVALID_WORKSHEET_STYLE: cell style is unavailable")
                cell = {
                    "address": address,
                    "row": row,
                    "column": col,
                    "type": kind,
                    "stored_value": stored,
                    "text": text,
                    "encoded_text": encoded_text,
                    "escape_uncertain": escape_uncertain,
                    "number_format": formats.get(
                        styles[style_index], f"unknown:{styles[style_index]}"
                    ),
                    "formula": formula.text if formula is not None else None,
                    "has_formula": formula is not None,
                    "formula_attributes": dict(formula.attrib) if formula is not None else {},
                    "hidden": row in hidden_rows or any(lo <= col <= hi for lo, hi in hidden_cols),
                }
                cell_count += 1
                character_count += len(text) + len(cell["formula"] or "")
                if cell_count > MAX_CELLS or character_count > MAX_TEXT:
                    raise ValueError("WORKSHEET_CONTENT_LIMIT: workbook exceeds cell/text limits")
                cells.append(cell)
            cells.sort(key=lambda c: (c["row"], c["column"]))
            sheets.append(
                {
                    "name": name,
                    "part": part,
                    "state": sheet.get("state", "visible"),
                    "cells": cells,
                    "merged_ranges": merges,
                    "hidden_rows": sorted(hidden_rows),
                    "hidden_columns": hidden_cols,
                    "has_drawings": bool(
                        xml.findall("s:drawing", NS) or xml.findall("s:legacyDrawing", NS)
                    ),
                    "has_filters": xml.find("s:autoFilter", NS) is not None,
                    "declared_table_parts": [
                        e.get(f"{{{REL}}}id") for e in xml.findall("s:tableParts/s:tablePart", NS)
                    ],
                }
            )
        properties = workbook.find("s:workbookPr", NS)
        return {
            "schema_version": "xlsx-native-1",
            "date1904": properties is not None and properties.get("date1904") in {"1", "true"},
            "sheets": sheets,
            "populated_cells": cell_count,
            "parts": sorted(package.entries),
            "declared_names": [
                dict(e.attrib, text=e.text)
                for e in workbook.findall("s:definedNames/s:definedName", NS)
            ],
        }


def parse(path: Path, output: Path):
    data = inventory(path)
    (output / "raw/workbook.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    blocks, findings = [], []
    findings.append(
        Finding(
            code="WORKSHEET_NATIVE_PROVENANCE",
            severity="info",
            message="Worksheet cells retain exact stored values, formats and native addresses. Formula results are cached and unverified. No calculation, external refresh or print pagination is performed; semantic headers are not inferred.",
        )
    )
    for si, sheet in enumerate(data["sheets"]):
        sheet_ref = "xlsx:'" + sheet["name"].replace("'", "''") + "'!"
        heading = Block(
            id=f"xlsx:sheet:{si}",
            kind="section_header",
            level=1,
            raw_text=sheet["name"],
            sources=[Source(native_ref=sheet_ref, coordinate_space="worksheet_cells")],
            attributes={"worksheet": sheet["name"], "parser": "xlsx_native"},
        )
        blocks.append(heading)
        if sheet.get("unsupported"):
            findings.append(
                Finding(
                    code="WORKSHEET_UNSUPPORTED_SHEET",
                    severity="error",
                    message="A non-worksheet sheet was retained by reference without text extraction.",
                    element_ids=[heading.id],
                )
            )
            continue
        for cell in sheet["cells"]:
            ref = sheet_ref + cell["address"]
            text = cell["text"]
            display = f"{cell['address']}: {text}"
            risks = []
            if cell["escape_uncertain"]:
                risks.append("WORKSHEET_ESCAPE_UNVERIFIED")
            if cell["has_formula"]:
                display = f"{cell['address']}: Formula ={cell['formula'] or '[shared/array formula definition in source]'}\nCached result: {text if cell['stored_value'] is not None else '[not stored]'}"
                risks.append("WORKSHEET_FORMULA_UNVERIFIED")
            elif cell["type"] in {"n", "d", "b", "e"}:
                display += f" [stored {cell['type']}; Excel format: {cell['number_format']}]"
                if cell["type"] == "e" or (
                    cell["type"] == "n"
                    and cell["number_format"] not in {"General", "0", "0.00", "#,##0", "#,##0.00"}
                ):
                    risks.append("WORKSHEET_DISPLAY_VALUE_UNVERIFIED")
            if cell["hidden"] or sheet["state"] != "visible":
                risks.append("WORKSHEET_HIDDEN_CONTENT")
            block = Block(
                id=f"xlsx:sheet:{si}:cell:{cell['address']}",
                kind="text",
                raw_text=display,
                sources=[Source(native_ref=ref, coordinate_space="worksheet_cells")],
                attributes={
                    "parser": "xlsx_native",
                    "worksheet": sheet["name"],
                    "worksheet_cell": cell,
                    "source_text": text,
                    "group_id": f"xlsx:sheet:{si}:row:{cell['row']}",
                },
            )
            blocks.append(block)
            for risk in risks:
                findings.append(
                    Finding(
                        code=risk,
                        severity="error",
                        message="This cell's formula, visibility or display value is not certified. Its exact native value and metadata remain available; automatic Q/A is blocked.",
                        element_ids=[block.id],
                        sources=block.sources,
                    )
                )
        if sheet.get("has_drawings"):
            findings.append(
                Finding(
                    code="WORKSHEET_DRAWINGS_UNEXTRACTED",
                    severity="error",
                    message="Worksheet drawing or chart text is not included in the native cell inventory. Upload a published PDF view when that visual content matters.",
                    element_ids=[heading.id],
                )
            )
    if any(
        "vbaProject" in p or p.startswith(("xl/externalLinks/", "xl/embeddings/"))
        for p in data["parts"]
    ):
        findings.append(
            Finding(
                code="WORKSHEET_ACTIVE_CONTENT_RETAINED",
                severity="warning",
                message="Macros, embedded payloads or external links remain in the original package. They are not executed or fetched; formula cells remain blocked.",
            )
        )
    return blocks, [], findings
