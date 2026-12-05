"""Coverage and structural diagnostics, with explicit known-risk retrieval gates."""

import re
from collections import defaultdict

from .citations import source_problem
from .layout import tokens
from .models import Block, Finding, Source
from .tables import TABLE_ID


def page_text(blocks, tables):
    content = defaultdict(list)
    for block in blocks:
        if block.active:
            for source in block.sources:
                if source.page:
                    content[source.page].append(block.raw_text)
    for table in tables:
        content[table.page].extend(c.raw_text for c in table.cells)
    return {p: "\n".join(lines) for p, lines in content.items()}


def recover_native_gaps(result):
    content, findings = page_text(result.blocks, result.table_fragments), []
    for page in result.pages:
        if (
            page.status == "excluded"
            or page.engine == "xfa_xml"
            or page.invisible_text
            or page.bad_character_fraction > 0.01
        ):
            continue
        available = tokens(content.get(page.page, ""))
        for i, line in enumerate(page.native_lines):
            words = tokens(line["text"])
            if (
                sum(words.values()) < 2
                or len(line["text"]) < 8
                or sum((words - available).values()) / max(1, sum(words.values())) < 0.85
            ):
                continue
            x0, y0, x1, y1 = line["bbox"]
            containing = [
                t
                for t in result.table_fragments
                if t.page == page.page
                and t.bbox
                and t.bbox[0] <= (x0 + x1) / 2 <= t.bbox[2]
                and t.bbox[1] <= (y0 + y1) / 2 <= t.bbox[3]
            ]
            source = Source(page=page.page, bbox=line["bbox"])
            if containing:
                findings.append(
                    Finding(
                        code="MISSING_TABLE_TEXT",
                        severity="error",
                        message="Native text inside a table region is absent from recovered cells.",
                        sources=[source],
                        element_ids=[t.id for t in containing],
                        evidence={"native_text": line["text"]},
                    )
                )
            else:
                block = Block(
                    id=f"p{page.page}:recovered:{i}",
                    kind="text",
                    raw_text=line["text"],
                    sources=[source],
                    attributes={
                        "font_size": line["size"],
                        "bold": line["bold"],
                        "method": "native_gap_recovery",
                    },
                )
                result.blocks.append(block)
                available.update(words)
                findings.append(
                    Finding(
                        code="NATIVE_TEXT_RECOVERED",
                        message="Omitted native text was recovered; its role and reading position need review.",
                        element_ids=[block.id],
                        sources=[source],
                    )
                )
    return findings


def validate(result):
    pages = {p.page: p for p in result.pages}
    for item in [
        *(b for b in result.blocks if b.active and not b.furniture),
        *(c for t in result.table_fragments for c in t.cells),
    ]:
        for source in item.sources:
            problem = source_problem(source, pages)
            if problem:
                result.findings.append(
                    Finding(
                        code=problem,
                        severity="error",
                        message="Source location is missing, unprocessed or outside the recorded page geometry. Citation alignment requires source review.",
                        sources=[source],
                        element_ids=[item.id],
                    )
                )
    content = page_text(result.blocks, result.table_fragments)
    for page in result.pages:
        if page.status == "excluded" or page.engine == "xfa_xml":
            continue
        native, parsed = tokens(page.native_text), tokens(content.get(page.page, ""))
        if native and not page.invisible_text and page.bad_character_fraction < 0.01:
            page.native_token_recall = round(
                sum((native & parsed).values()) / sum(native.values()), 4
            )
            if page.native_token_recall < 0.97:
                result.findings.append(
                    Finding(
                        code="NATIVE_TEXT_GAP",
                        message="Some native-layer tokens were not recovered. Native text may itself be wrong.",
                        sources=[Source(page=page.page)],
                        evidence={
                            "token_recall_diagnostic": page.native_token_recall,
                            "missing_tokens": list((native - parsed).elements())[:30],
                        },
                    )
                )
        if page.bad_character_fraction > 0.01:
            result.findings.append(
                Finding(
                    code="BROKEN_CHARACTER_MAPPING",
                    message="The native text contains unreliable character mappings; review rendered extraction.",
                    sources=[Source(page=page.page)],
                )
            )
        if (
            page.engine == "paddleocr_vl_reviewed_selection"
            and not page.invisible_text
            and page.bad_character_fraction < 0.01
        ):
            pattern = re.compile(r"(?<!\w)[+-]?\d+(?:[.,]\d+)*(?:%?)(?!\w)")
            native_numbers = set(pattern.findall(page.native_text))
            visual_numbers = set(pattern.findall(content.get(page.page, "")))
            if native_numbers != visual_numbers:
                result.findings.append(
                    Finding(
                        code="VISUAL_NATIVE_NUMERIC_DISAGREEMENT",
                        severity="error",
                        message="The selected visual alternative and native-layer numbers differ. Neither is treated as ground truth; check each changed value against the visible source.",
                        sources=[Source(page=page.page)],
                        evidence={
                            "native_only": sorted(native_numbers - visual_numbers)[:50],
                            "visual_only": sorted(visual_numbers - native_numbers)[:50],
                        },
                    )
                )
        if page.status not in {"blank", "failed"} and not content.get(page.page, "").strip():
            result.findings.append(
                Finding(
                    code="EMPTY_EXTRACTION",
                    severity="error",
                    message="A nonblank page has no recovered text.",
                    sources=[Source(page=page.page)],
                )
            )
    for block in result.blocks:
        if not block.active:
            continue
        if block.attributes.get("native_structure", {}).get("parent_consistent") is False:
            result.findings.append(
                Finding(
                    code="NATIVE_PARENT_CONFLICT",
                    severity="error",
                    message="The native item's declared parent conflicts with its body-tree location. Both references are retained; section and reading-flow context require review.",
                    sources=block.sources,
                    element_ids=[block.id],
                )
            )
        if block.kind == "section_header" and re.match(r"^Box\s+\d+[.:\s]", block.raw_text):
            affected = [
                b.id for b in result.blocks if b.active and block.raw_text in b.section_path
            ]
            result.findings.append(
                Finding(
                    code="CALLOUT_SECTION_SCOPE_UNVERIFIED",
                    message="A numbered box was interpreted as a section. Its visual boundary and the scope of following text may differ; review affected section paths before Q/A.",
                    sources=block.sources,
                    element_ids=affected or [block.id],
                    evidence={"heading": block.raw_text, "affected_blocks": len(affected)},
                )
            )
        if block.attributes.get("provenance_warning"):
            result.findings.append(
                Finding(
                    code="TABLE_PROVENANCE_AMBIGUOUS",
                    severity="error",
                    message="Source content has incomplete physical page provenance. Multi-page cells or unmapped elements are retained without invented page coordinates.",
                    sources=block.sources,
                    element_ids=[block.id],
                )
            )
        if block.kind in {"section_header", "title"} and re.search(
            r"\s[—=~|_]{1,}", block.raw_text
        ):
            result.findings.append(
                Finding(
                    code="OCR_HEADING_UNCERTAIN",
                    message="Unusual isolated symbols may indicate an incomplete OCR heading. Verify the title and its section scope on the original page.",
                    sources=block.sources,
                    element_ids=[block.id],
                )
            )
        if block.kind in {"picture", "formula", "equation"}:
            result.findings.append(
                Finding(
                    code="VISUAL_CONTENT_UNVERIFIED",
                    severity="info",
                    message="The source region is retained. Diagram meaning, handwriting, chart values and formula semantics are unverified.",
                    element_ids=[block.id],
                    sources=block.sources,
                )
            )
        caption_like = block.kind == "caption" or (
            len(block.raw_text) < 250
            and re.match(r"^\s*Table\s+[A-Z0-9IVXLC.\-]+[.:]\s*\S", block.raw_text, re.I)
        )
        match = TABLE_ID.search(block.raw_text) if caption_like else None
        if match and not any(
            t.identity == match[1].casefold() and any(s.page == t.page for s in block.sources)
            for t in result.table_fragments
        ):
            result.findings.append(
                Finding(
                    code="UNRESOLVED_TABLE_CAPTION",
                    severity="error",
                    message="A table caption has no matching structured table on its page. Data may survive only as loose text or an image.",
                    element_ids=[block.id],
                    sources=block.sources,
                    evidence={"caption": block.raw_text},
                )
            )
    for table in result.table_fragments:
        if table.num_cols == 1 and table.num_rows <= 2 and table.bbox:
            page = next((p for p in result.pages if p.page == table.page), None)
            title_lines = (
                [
                    line
                    for line in page.native_lines
                    if table.bbox[0] <= (line["bbox"][0] + line["bbox"][2]) / 2 <= table.bbox[2]
                    and table.bbox[1] <= (line["bbox"][1] + line["bbox"][3]) / 2 <= table.bbox[3]
                ]
                if page
                else []
            )
            if title_lines and max(line["size"] for line in title_lines) >= 16:
                result.findings.append(
                    Finding(
                        code="TABLE_OR_TITLE_AMBIGUOUS",
                        message="A small one-column grid contains large title-like text. It may be a layout false positive; its cells remain available for review.",
                        element_ids=[table.id],
                    )
                )
        for cell in table.cells:
            if cell.id == table.form_evidence.get("heading_cell_id"):
                continue
            if re.match(r"^Section\s+[A-Z0-9]+[.: ]", cell.raw_text, re.I):
                result.findings.append(
                    Finding(
                        code="SECTION_LABEL_INSIDE_TABLE",
                        message="A section label inside a form or table is preserved as a cell; the heading tree may omit its nested scope.",
                        element_ids=[table.id, cell.id],
                        sources=cell.sources,
                    )
                )
        for row in table.rows:
            if re.search(r"\bShort\s+Long\b|\bLong\s+Short\b", " ".join(row), re.I):
                result.findings.append(
                    Finding(
                        code="TABLE_SUBROW_ALIGNMENT_UNVERIFIED",
                        message="Alternative thread or length options may be flattened. Inspect paired subrow values against the original.",
                        element_ids=[table.id],
                        evidence={"row": row},
                    )
                )
    for item in [
        *(b for b in result.blocks if b.active and not b.furniture),
        *(c for t in result.table_fragments for c in t.cells),
    ]:
        uncertain = re.findall(r"[\ufffd\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", item.raw_text)
        if uncertain:
            result.findings.append(
                Finding(
                    code="EXTRACTED_CHARACTER_UNCERTAIN",
                    message="Extracted text contains a replacement or non-text control character. The original string is retained; verify the visible source instead of guessing a glyph.",
                    sources=item.sources,
                    element_ids=[item.id],
                    evidence={"uncertain_character_count": len(uncertain)},
                )
            )
    identifiers = [b.id for b in result.blocks]
    if len(identifiers) != len(set(identifiers)):
        duplicates = [
            identifier for identifier in set(identifiers) if identifiers.count(identifier) > 1
        ]
        result.findings.append(
            Finding(
                code="DUPLICATE_BLOCK_IDS",
                severity="error",
                message="Duplicate block identities were emitted.",
                element_ids=duplicates,
            )
        )
    sources = {b.id: b.sources for b in result.blocks}
    sources.update({c.id: c.sources for t in result.table_fragments for c in t.cells})
    for i, finding in enumerate(result.findings, 1):
        finding.id = f"finding-{i:05}"
        if not finding.sources:
            finding.sources = next((sources[x] for x in finding.element_ids if x in sources), [])
    result.summary.update(
        pages_total=len(result.pages),
        pages_processed=sum(p.status == "processed" for p in result.pages),
        pages_excluded=sum(p.status == "excluded" for p in result.pages),
        pages_failed=sum(p.status == "failed" for p in result.pages),
        pages_blank=sum(p.status == "blank" for p in result.pages),
        blocks=len(result.blocks),
        sections=max(0, len(result.sections) - 1),
        table_fragments=len(result.table_fragments),
        logical_tables=len(result.tables),
        images=sum(b.kind == "picture" for b in result.blocks),
        warnings=sum(f.severity == "warning" for f in result.findings),
        errors=sum(f.severity == "error" for f in result.findings),
        review_state="unverified",
        notice="Detected issues are not a complete inventory of errors. No detected issue does not prove correct extraction.",
    )
