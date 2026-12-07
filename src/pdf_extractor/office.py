"""Anydoc Office AST adapter, preserving spans and native document references."""

import json
import re
import sys
import zipfile
from pathlib import Path

from lxml import etree
from PIL import Image

from . import workers
from .models import Block, Cell, Finding, Source, Table
from .office_text import paragraph_text


def inline_text(items):
    output = []
    for item in items or []:
        kind = item["kind"]
        output.append(
            inline_text(item.get("content"))
            if kind == "link"
            else "\n"
            if kind == "line_break"
            else "☑"
            if kind == "checkbox" and item.get("checked")
            else "☐"
            if kind == "checkbox"
            else item.get("alt") or ""
            if kind == "image"
            else f"[note:{item['note_id']}]"
            if kind == "note_ref"
            else item.get("text") or ""
        )
    return "".join(output)


def block_text(block):
    if block.get("content") is not None:
        return inline_text(block["content"])
    if block.get("list"):
        return "\n".join(block_text(b) for item in block["list"]["items"] for b in item["blocks"])
    if block.get("table"):
        return "\n".join(
            block_text(b)
            for row in block["table"]["grid"]
            for slot in row
            if slot["kind"] == "origin"
            for b in slot["cell"]["blocks"]
        )
    return block.get("text") or "\n".join(block_text(b) for b in block.get("blocks") or [])


def adapt(data):
    blocks, fragments, findings = [], [], []

    def source(ref):
        return Source(native_ref=f"anydoc:{ref}", coordinate_space="native_document")

    def walk(items, prefix="blocks", context=None):
        for i, item in enumerate(items):
            ref = f"{prefix}/{i}"
            identifier = f"native:anydoc:{ref}"
            kind = item["kind"]
            if kind == "block_quote":
                walk(item.get("blocks") or [], ref + "/blocks", context)
                continue
            if kind == "list":
                for j, entry in enumerate(item["list"]["items"]):
                    walk(
                        entry["blocks"],
                        f"{ref}/list/items/{j}/blocks",
                        {
                            **(context or {}),
                            "list_marker": item["list"]["marker"],
                            "list_ordinal": item["list"]["start"] + j,
                            "marker_label": entry.get("marker_label"),
                        },
                    )
                continue
            label = (
                "section_header" if kind == "heading" else "table" if kind == "table" else "text"
            )
            attrs = {
                "parser": "anydoc",
                "ast_ref": ref,
                "inlines": item.get("content"),
                **(context or {}),
            }
            text = block_text(item)
            inlines = item.get("content") or []
            bold_prefix = "".join(
                v.get("text") or "" for v in inlines if (v.get("style") or {}).get("bold")
            ).strip()
            if (
                prefix == "blocks"
                and i == 0
                and (kind == "heading" or (bold_prefix == text.strip() and len(text) < 200))
            ):
                label = "title"
            elif (
                kind == "paragraph"
                and re.match(r"^(Part|Section)\s+\d+\b", text.strip(), re.I)
                and re.match(r"^(Part|Section)\s+\d+\b", bold_prefix, re.I)
            ):
                label = "section_header"
                attrs["heading_evidence"] = "bold_numbered_part_inferred"
                findings.append(
                    Finding(
                        code="OFFICE_HEADING_INFERRED",
                        message="A bold numbered Part or Section label supplies an inferred heading; review its scope.",
                        element_ids=[identifier],
                    )
                )
            blocks.append(
                Block(
                    id=identifier,
                    kind=label,
                    raw_text="" if kind == "table" else text,
                    level=item.get("level") or (1 if label == "section_header" else None),
                    sources=[source(ref)],
                    attributes=attrs,
                )
            )
            if kind != "table":
                continue
            table = item["table"]
            grid = table["grid"]
            fragment = Table(
                id=identifier,
                page=None,
                num_rows=len(grid),
                num_cols=max(map(len, grid), default=0),
                geometry_method="native_office_ast",
            )
            for r, row in enumerate(grid):
                for c, slot in enumerate(row):
                    if slot["kind"] != "origin":
                        continue
                    cell = slot["cell"]
                    cell_ref = f"{ref}/table/grid/{r}/{c}"
                    fragment.cells.append(
                        Cell(
                            id=f"{identifier}:r{r}c{c}",
                            row=r,
                            col=c,
                            row_span=cell["row_span"],
                            col_span=cell["col_span"],
                            raw_text="\n".join(block_text(b) for b in cell["blocks"]),
                            column_header=r < table["header_rows"],
                            sources=[source(cell_ref)],
                        )
                    )
                    if any(b["kind"] == "table" for b in cell["blocks"]):
                        findings.append(
                            Finding(
                                code="NESTED_OFFICE_TABLE",
                                severity="error",
                                message="A nested table remains in the raw AST and parent cell text; nested grid semantics require review.",
                                element_ids=[identifier],
                            )
                        )
            fragments.append(fragment)
            if table["kind"] == "layout":
                findings.append(
                    Finding(
                        code="OFFICE_LAYOUT_TABLE",
                        message="Anydoc classifies this table as layout scaffolding. Its grid and content are retained for review.",
                        element_ids=[identifier],
                    )
                )

    walk(data["blocks"])
    body_blocks = blocks.copy()
    for note_index, note in enumerate(data.get("notes", [])):
        before = len(blocks)
        walk(
            note["blocks"],
            f"notes/{note_index}/blocks",
            {
                "note_id": note["id"],
                "note_kind": note["kind"],
                "processing_mode": "supplemental_unverified",
            },
        )
        marker = f"[note:{note['id']}]"
        owners = [
            b.id
            for b in body_blocks
            if marker in b.raw_text
            or any(marker in c.raw_text for t in fragments if t.id == b.id for c in t.cells)
        ]
        if owners or blocks[before:]:
            findings.append(
                Finding(
                    code="OFFICE_NOTE_SCOPE_UNVERIFIED",
                    severity="error",
                    message="The native note and its references are retained, but note-to-section scope is not certified. Note content and dependent passages remain blocked for automatic Q/A.",
                    element_ids=[*owners, *(b.id for b in blocks[before:])],
                )
            )
    findings.append(
        Finding(
            code="OFFICE_NATIVE_PROVENANCE",
            severity="info",
            message="Office content has native AST references, not physical PDF pages. Pagination, floating-object layout, revisions and field calculations are not certified. Embedded payloads are retained without execution.",
        )
    )
    return blocks, fragments, findings


def parse(path: Path, output: Path):
    package_findings, supplemental = [], []
    if path.suffix.lower() == ".docx":
        try:
            with zipfile.ZipFile(path) as archive:
                if (
                    sum(i.file_size for i in archive.infolist()) > 512 * 1024 * 1024
                    or "word/document.xml" not in archive.namelist()
                ):
                    raise ValueError("INVALID_DOCX: invalid or oversized Word package")
                parts = output / "raw" / "office_parts"
                parts.mkdir(exist_ok=True)
                for name in archive.namelist():
                    if not re.fullmatch(r"word/(document|header\d*|footer\d*|comments)\.xml", name):
                        continue
                    data = archive.read(name)
                    (parts / Path(name).name).write_bytes(data)
                    xml = etree.fromstring(
                        data, parser=etree.XMLParser(resolve_entities=False, no_network=True)
                    )
                    if name == "word/document.xml":
                        kinds = sorted(
                            {
                                etree.QName(e).localname
                                for e in xml.iter()
                                if isinstance(e.tag, str)
                                and etree.QName(e).localname
                                in {"ins", "del", "altChunk", "object", "txbxContent"}
                            }
                        )
                        if kinds:
                            package_findings.append(
                                Finding(
                                    code="OFFICE_COMPLEX_CONTENT",
                                    severity="error",
                                    message="Tracked changes, text boxes or embedded content require source review. The original XML is retained; the native AST may not represent their complete visible state.",
                                    evidence={"constructs": kinds},
                                )
                            )
                    else:
                        for i, paragraph in enumerate(xml.xpath('//*[local-name()="p"]')):
                            text = paragraph_text(paragraph)
                            if text.strip():
                                kind = (
                                    "page_header"
                                    if "header" in name
                                    else "page_footer"
                                    if "footer" in name
                                    else "annotation"
                                )
                                supplemental.append(
                                    Block(
                                        id=f"native:docx:{Path(name).name}:{i}",
                                        kind=kind,
                                        raw_text=text,
                                        furniture=kind != "annotation",
                                        sources=[
                                            Source(
                                                native_ref=f"docx:{name}:{xml.getroottree().getpath(paragraph)}",
                                                coordinate_space="native_document",
                                            )
                                        ],
                                        attributes={
                                            "office_part": name,
                                            **(
                                                {"processing_mode": "supplemental_unverified"}
                                                if kind == "annotation"
                                                else {}
                                            ),
                                        },
                                    )
                                )
                                if kind == "annotation":
                                    package_findings.append(
                                        Finding(
                                            code="OFFICE_COMMENT_UNVERIFIED",
                                            message="Reviewer comments are retained as supplemental material, not approved document body text. Their content is blocked for automatic Q/A.",
                                            element_ids=[supplemental[-1].id],
                                            sources=supplemental[-1].sources,
                                        )
                                    )
        except zipfile.BadZipFile as exc:
            raise ValueError("INVALID_DOCX: not a valid Word package") from exc
    raw = output / "raw" / "anydoc.json"
    workers.run(
        [
            sys.executable,
            "-m",
            "pdf_extractor.office_worker",
            str(path.resolve()),
            str(raw.resolve()),
        ],
        raw.with_suffix(".log"),
        timeout=120,
        env=workers.module_environment(),
    )
    data = json.loads(raw.read_text())
    blocks, fragments, findings = adapt(data)
    if not any(b.raw_text.strip() for b in blocks) and not any(
        c.raw_text.strip() for t in fragments for c in t.cells
    ):
        findings.append(
            Finding(
                code="OFFICE_BODY_EMPTY",
                severity="error",
                message="No body text or table values were recovered. Headers or images do not establish complete body extraction; retain the source and use an approved PDF export when needed.",
            )
        )
    for finding in package_findings:
        if not finding.element_ids:
            finding.element_ids = [b.id for b in blocks]
    findings.extend(package_findings)
    if path.suffix.lower() == ".doc":
        findings.append(
            Finding(
                code="LEGACY_DOC_VISIBLE_CONTENT_UNVERIFIED",
                severity="error",
                message="The binary DOC adapter retains body text and tables but may omit headers, footers and floating text. Public testing found a missing form title. Export the original to DOCX or a published PDF for a fuller pass; this native DOC result is blocked from automatic Q/A.",
            )
        )
    blocks.extend(supplemental)
    for asset in data.get("assets", []):
        # Decode only images to a safe, local PNG; other payloads remain opaque.
        if not asset["media_type"].startswith("image/"):
            continue
        ref = f"anydoc:asset:{asset['id']}:{asset['origin_part']}"
        block = Block(
            id=f"native:asset:{asset['id']}",
            kind="picture",
            sources=[Source(native_ref=ref, coordinate_space="native_document")],
            attributes={"asset": asset, "parser": "anydoc"},
        )

        # The AST records inline placements. A package asset without one can be
        # a header logo or floating object, so do not attach it to the last section.
        def references_asset(value, asset_id=asset["id"]):
            if isinstance(value, dict):
                if value.get("kind") == "asset" and value.get("asset_id") == asset_id:
                    return True
                return any(references_asset(v) for v in value.values())
            return isinstance(value, list) and any(references_asset(v) for v in value)

        owner = next((b for b in blocks if references_asset(b.attributes.get("inlines"))), None)
        block.furniture = owner is None
        block.attributes["placement"] = (
            "after_owner_paragraph" if owner else "native_asset_unplaced"
        )
        try:
            image_folder = output / "images"
            image_folder.mkdir(exist_ok=True)
            with Image.open(raw.parent / asset["file"]) as image:
                image.load()
                name = f"images/figure_{asset['id']:05}.png"
                image.convert("RGBA").save(output / name)
                block.attributes["image_file"] = name
        except Exception as exc:
            findings.append(
                Finding(
                    code="OFFICE_IMAGE_DECODE_FAILED",
                    message=f"Embedded image retained but preview failed: {type(exc).__name__}.",
                    element_ids=[block.id],
                )
            )
        if owner:
            blocks.insert(blocks.index(owner) + 1, block)
        else:
            blocks.append(block)
    return blocks, fragments, findings
