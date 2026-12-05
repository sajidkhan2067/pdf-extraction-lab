"""Citation-preserving passages for embeddings, independent of a vector vendor.

Canonical extraction stays in document.json. These records group paragraphs by
section and keep table rows together; they are not the canonical source of truth.
No embedding model, vector database, or answer model is called here.
"""

import hashlib
import json
import re
from dataclasses import dataclass

from . import chunking, pagination, passage_flows, risks
from .citations import source_problem

SCHEMA = "retrieval-1.1"
EXPORTER_VERSION = "0.6.0a3"


@dataclass(frozen=True)
class Config:
    max_chars: int = 3000
    overlap_chars: int | None = None
    source_uri: str | None = None
    source_version_id: str | None = None
    document_title: str | None = None
    metadata_only: bool = False
    include_unverified_figure_text: bool = False


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


def split_spans(text, budget, overlap=0):
    """Offsets always index the exact extracted string, including overlap."""
    overlap = min(overlap, budget // 3)
    start = 0
    while start < len(text):
        if len(text) - start <= budget:
            yield start, len(text)
            return
        upper = start + budget
        choices = [
            m.end()
            for m in re.finditer(r"\n\n|(?<=[.!?])\s+", text[start:upper])
            if m.end() > budget // 2
        ]
        end = start + choices[-1] if choices else text.rfind(" ", start + budget // 2, upper)
        if end <= start:
            match = re.search(r"\s", text[upper:])
            end = upper + match.end() if match else len(text)
        yield start, end
        if end == len(text):
            return
        next_start = end
        if overlap:
            beginning = max(start + 1, end - overlap)
            match = re.search(r"\s", text[beginning:end])
            if match:
                next_start = beginning + match.end()
        start = next_start if next_start > start else end


def split_text(text, budget, overlap=0):
    """Split on whitespace, prefer sentences, never cut an unbroken value/ID."""
    for start, end in split_spans(text, budget, overlap):
        yield text[start:end]


def generation(result):
    """Semantic revision excludes elapsed times, findings IDs and review notes."""
    return digest(
        {
            "schema": SCHEMA,
            "exporter_version": EXPORTER_VERSION,
            "source": result.sha256,
            "title": result.title,
            "native_documents": [d.model_dump(mode="json") for d in result.native_documents],
            "pages": [(p.page, p.status, p.label, p.numbering.model_dump()) for p in result.pages],
            "blocks": [
                (
                    b.id,
                    b.kind,
                    b.raw_text,
                    b.section_id,
                    b.section_path,
                    b.active,
                    b.furniture,
                    b.attributes.get("native_structure"),
                    b.attributes.get("processing_mode", "content"),
                    [s.model_dump() for s in b.sources],
                )
                for b in result.blocks
            ],
            "tables": [t.model_dump() for t in result.table_fragments],
            "joins": [t.joins for t in result.tables],
            "risks": [
                (f.code, f.severity, f.element_ids, [s.model_dump() for s in f.sources])
                for f in result.findings
            ],
        }
    )[:32]


def row_windows(headers, values, budget, overlap):
    """Pack named fields, repeating the field label when a cell is split."""
    windows, text, columns, partial_columns = [], [], [], set()
    for col, value in enumerate(values):
        label = headers[col] + ": "
        portions = list(split_text(value, max(64, budget - len(label)), overlap)) or [""]
        if len(portions) > 1:
            partial_columns.add(col)
        for portion in portions:
            field = label + portion
            if text and sum(len(t) + 1 for t in text) + len(field) > budget:
                windows.append(("\n".join(text), columns))
                text, columns = [], []
            text.append(field)
            columns.append(col)
    if text:
        windows.append(("\n".join(text), columns))
    return windows, sorted(partial_columns)


def build(result, config=None):
    config = config or Config(max_chars=result.options.get("chunk_chars", 3000))
    overlap = (
        min(180, config.max_chars // 4) if config.overlap_chars is None else config.overlap_chars
    )
    if config.max_chars < 256 or not 0 <= overlap < config.max_chars / 2:
        raise ValueError("Use max_chars >= 256 and overlap_chars < half the limit")
    title = config.document_title or result.title or result.filename
    extracted_title = any(
        b.active and b.kind == "title" and b.raw_text == result.title for b in result.blocks
    )
    title_source = (
        "override" if config.document_title else "parser" if extracted_title else "fallback"
    )
    extraction_id = generation(result)
    retrieval_generation = digest(
        [
            extraction_id,
            config.max_chars,
            overlap,
            title,
            config.metadata_only,
            config.include_unverified_figure_text,
            config.source_uri,
            config.source_version_id,
            SCHEMA,
        ]
    )[:32]
    records, risk_index = [], {}
    # Compatibility chunks are derived snapshots, possibly from an older policy.
    # Recompute eligibility from canonical findings and processing modes instead.
    for block in result.blocks:
        mode = block.attributes.get("processing_mode", "content")
        if mode != "content":
            risk_index[block.id] = {"blocked": True, "risks": {chunking.processing_risk(mode)}}
    finding_index = risks.Index(result)
    page_index = {p.page: p for p in result.pages}
    owner = {c.id: (t, c) for t in result.table_fragments for c in t.cells}
    native_ids = {d.id for d in result.native_documents}
    section_index = {s.id: s for s in result.sections}
    block_index = {b.id: b for b in result.blocks}
    native_index = {
        (
            b.attributes["native_structure"]["document_id"],
            b.attributes["native_structure"]["self_ref"],
        ): b
        for b in result.blocks
        if b.attributes.get("native_structure")
    }

    def context_sources(section_id):
        result_sources, seen = [], set()
        while section_id in section_index and section_id not in seen:
            seen.add(section_id)
            section = section_index[section_id]
            heading = block_index.get(section_id.removeprefix("section:"))
            if heading is None and section_id == "root":
                heading = next((b for b in result.blocks if b.active and b.kind == "title"), None)
            if heading:
                result_sources.append(
                    {
                        "element_id": heading.id,
                        "text": heading.raw_text,
                        "sources": [s.model_dump(mode="json") for s in heading.sources],
                    }
                )
            section_id = section.parent_id
        return list(reversed(result_sources))

    def context(path, caption=None):
        path = [title, *path[1:]] if path and path[0] == result.title else path
        lines = [f"Document: {title}", "Section: " + " > ".join(path or [title])]
        if caption:
            lines.append("Table: " + caption)
        return "\n".join(lines)

    def emit(
        kind,
        text,
        path,
        section_id,
        evidence,
        elements,
        payload=None,
        caption=None,
        table_id=None,
        row=None,
        part=0,
    ):
        path = [title, *path[1:]] if path and path[0] == result.title else path
        prefix = context(path, caption)
        body = prefix if config.metadata_only else text
        embedding_text = body if config.metadata_only else prefix + "\n\n" + body
        citations = []
        for entry in evidence:
            element_id, source, role, resolution = entry[:4]
            page = page_index.get(source.page)
            label = (
                pagination.citation(page).model_dump()
                if page
                else {
                    "physical_page": source.page,
                    "physical_index": source.page - 1 if source.page else None,
                    "pdf_label": None,
                    "printed_label": None,
                    "printed_status": "unavailable",
                    "printed_confidence": "none",
                    "display": f"PDF page {source.page} (page metadata unavailable)"
                    if source.page
                    else "Native document location",
                }
            )
            ref = {
                **label,
                "document_title": title,
                "section_path": path,
                "table_caption": caption,
                "element_id": element_id,
                "bbox": source.bbox,
                "native_ref": source.native_ref,
                "native_document_id": source.native_document_id,
                "native_charspan": source.native_charspan,
                "native_charspan_space": "native_parser_item",
                "document_sha256": result.sha256,
                "source_uri": config.source_uri,
                "source_version_id": config.source_version_id,
                "coordinate_space": source.coordinate_space,
                "role": role,
                "resolution": resolution,
                "column_index": entry[4] if len(entry) > 4 else None,
                "text_span": entry[5].get("text_span")
                if len(entry) > 5 and not config.metadata_only
                else None,
                "source_text_span": entry[5].get("source_text_span")
                if len(entry) > 5 and not config.metadata_only
                else None,
                "source_quote": None,
                "quote_truncated": False,
                "quote_kind": "extracted_text_unverified",
                "span_unit": "unicode_codepoints",
                "span_end": "exclusive",
                "source_alignment": entry[5].get("alignment", resolution)
                if len(entry) > 5
                else resolution,
            }
            if not config.metadata_only:
                quote = entry[5].get("quote") if len(entry) > 5 else None
                if quote is None and element_id in owner:
                    quote = owner[element_id][1].raw_text
                if quote is not None:
                    ref["source_quote"] = quote[: config.max_chars]
                    ref["quote_truncated"] = len(quote) > config.max_chars
            ref["embedding_text_span"] = (
                [ref["text_span"][0] + len(prefix) + 2, ref["text_span"][1] + len(prefix) + 2]
                if ref["text_span"] is not None
                else None
            )
            if not source.bbox and source.page:
                ref["resolution"] = "page"
            ref["citation_id"] = "cite:" + digest([result.sha256, extraction_id, ref])[:24]
            citations.append(ref)
        citations = list({c["citation_id"]: c for c in citations}.values())
        state = finding_index.assess(elements, {c["physical_page"] for c in citations})
        risks = state.codes
        risks.update(set().union(*(risk_index.get(e, {}).get("risks", set()) for e in elements)))
        blocked = state.blocked or any(
            risk_index.get(e, {}).get("blocked", False) for e in elements
        )
        if not citations:
            risks.add("SOURCE_CITATION_MISSING")
            blocked = True
        if any(c["source_alignment"] == "multi_page_block" for c in citations):
            risks.add("SOURCE_TEXT_PAGE_ALIGNMENT_UNCERTAIN")
            blocked = True
        for entry in evidence:
            problem = source_problem(entry[1], page_index)
            if problem:
                risks.add(problem)
                blocked = True
        if config.metadata_only:
            risks.add("METADATA_ONLY_CONTENT")
            blocked = True
        if any(
            c["native_document_id"] and c["native_document_id"] not in native_ids for c in citations
        ):
            risks.add("NATIVE_DOCUMENT_NOT_RETAINED")
            blocked = True
        if any(
            c["physical_page"] in page_index
            and page_index[c["physical_page"]].status in {"excluded", "failed"}
            for c in citations
        ):
            risks.add("SOURCE_PAGE_NOT_PROCESSED")
            blocked = True
        oversized = len(embedding_text) > config.max_chars
        if oversized:
            risks.add("RETRIEVAL_TEXT_OVERSIZE")
            blocked = True
        if any(c["physical_page"] and c["physical_page"] not in page_index for c in citations):
            risks.add("SOURCE_PAGE_METADATA_MISSING")
            blocked = True
        pages = sorted({c["physical_page"] for c in citations if c["physical_page"] is not None})
        marks = sorted(
            {
                b.raw_text
                for b in result.blocks
                if b.active
                and b.kind == "document_status"
                and any(s.page in pages for s in b.sources)
            }
        )
        record = {
            "schema_version": SCHEMA,
            "exporter_version": EXPORTER_VERSION,
            "chunk_id": "chunk:"
            + digest(
                [retrieval_generation, kind, elements, row, part, embedding_text, len(records)]
            )[:40],
            "document_id": result.document_id,
            "document_sha256": result.sha256,
            "extraction_id": extraction_id,
            "retrieval_generation": retrieval_generation,
            "sequence": len(records),
            "record_type": "metadata_only" if config.metadata_only else kind,
            "document_title": title,
            "title_source": title_source,
            "original_filename": result.filename,
            "section_id": section_id,
            "section_title": path[-1] if path else title,
            "section_path": path,
            "table_id": table_id,
            "table_row_id": f"{result.document_id}:{table_id}:row:{row}"
            if row is not None
            else None,
            "table_caption": caption,
            "row_index": row,
            "part_index": part,
            "text": body,
            "embedding_text": embedding_text,
            "embedding_text_sha256": hashlib.sha256(embedding_text.encode("utf-8")).hexdigest(),
            "embedding_char_count": len(embedding_text),
            "embedding_ready": not oversized,
            "physical_pages": pages,
            "pdf_labels": sorted({c["pdf_label"] for c in citations if c["pdf_label"]}),
            "printed_labels": sorted({c["printed_label"] for c in citations if c["printed_label"]}),
            "citations": citations,
            "element_ids": list(dict.fromkeys(elements)),
            "payload": {}
            if config.metadata_only
            else {**(payload or {}), "context_sources": context_sources(section_id)},
            "review_state": "unverified",
            "blocked_for_qa": blocked,
            "extraction_risks": sorted(risks),
            "observed_status_marks": marks,
            "source_uri": config.source_uri,
            "source_version_id": config.source_version_id,
            "coverage_scope": "selected_pages"
            if any(p.status == "excluded" for p in result.pages)
            else "full_document"
            if result.pages
            else "native_document",
        }
        records.append(record)

    buffer = []

    def flush(keep_heading_only=False):
        if not buffer:
            return
        if not (keep_heading_only or config.metadata_only) and all(
            b.kind in {"title", "section_header"} for b, _, _, _ in buffer
        ):
            buffer.clear()
            return
        first = buffer[0][0]
        evidence, segments, cursor = [], [], 0
        for block, text, start, end in buffer:
            segment = {
                "element_id": block.id,
                "text_span": [cursor, cursor + len(text)],
                "source_text_span": [start, end],
                "kind": block.kind,
                "native_group_path": group_path_for_export(block),
            }
            segments.append(segment)
            evidence.extend(
                (
                    block.id,
                    source,
                    "content",
                    "block",
                    None,
                    {
                        **segment,
                        "quote": text,
                        "alignment": "multi_page_block"
                        if len({s.page for s in block.sources if s.page}) > 1
                        else "block",
                    },
                )
                for source in block.sources
            )
            cursor += len(text) + 2
        emit(
            "section_passage",
            "\n\n".join(text for _, text, _, _ in buffer),
            first.section_path,
            first.section_id,
            evidence,
            [b.id for b, _, _, _ in buffer],
            {"block_ids": list(dict.fromkeys(b.id for b, _, _, _ in buffer)), "segments": segments},
        )
        buffer.clear()

    logical_for_fragment = {fragment: t for t in result.tables for fragment in t.fragment_ids}
    fragment_index = {t.id: t for t in result.table_fragments}
    emitted_tables = set()

    def empty_table(table, fragments):
        evidence = [
            (f.id, source, "table", "table_region")
            for f in fragments
            if f.id in block_index
            for source in block_index[f.id].sources
        ]
        emit(
            "table_metadata",
            "No structured rows were recovered.\nColumn labels: " + " | ".join(table.headers),
            table.section_path,
            table.section_id,
            evidence,
            [table.id, *(f.id for f in fragments)],
            {"canonical_table_id": table.id, "structured_rows_available": False},
            table.caption or "Untitled table",
            table.id,
        )
        records[-1]["blocked_for_qa"] = True
        records[-1]["extraction_risks"] = sorted(
            set(records[-1]["extraction_risks"]) | {"TABLE_ROWS_UNAVAILABLE"}
        )

    def emit_table(table):
        if not table.rows or not any(value.strip() for row in table.rows for value in row):
            empty_table(
                table, [fragment_index[f] for f in table.fragment_ids if f in fragment_index]
            )
            return
        caption = table.caption or "Untitled table"
        associated, unresolved = {}, []
        for fragment_id in table.fragment_ids:
            block = block_index.get(fragment_id)
            info = block.attributes.get("native_structure", {}) if block else {}
            for identifier in block.attributes.get("caption_refs", []) if block else []:
                if identifier in block_index:
                    associated[("caption", identifier)] = block_index[identifier]
            for role, field in [("caption", "caption_refs"), ("footnote", "footnote_refs")]:
                for ref in info.get(field, []):
                    target = native_index.get((info.get("document_id"), ref))
                    if target:
                        associated[(role, target.id)] = target
                    elif role == "footnote":
                        unresolved.append(ref)
        notes = [
            b.raw_text for (role, _), b in associated.items() if role == "footnote" and b.raw_text
        ]
        note_text = "".join("Table note (extracted): " + note + "\n" for note in notes)
        attached = [
            (
                b.id,
                s,
                role,
                "block",
                None,
                {
                    "quote": b.raw_text,
                    "alignment": "multi_page_block"
                    if len({x.page for x in b.sources if x.page}) > 1
                    else "block",
                },
            )
            for (role, _), b in associated.items()
            for s in b.sources
        ]
        associated_payload = [
            {
                "role": role,
                "element_id": b.id,
                "text": b.raw_text,
                "sources": [s.model_dump(mode="json") for s in b.sources],
            }
            for (role, _), b in associated.items()
        ]
        budget = max(64, config.max_chars - len(context(table.section_path, caption)) - 2)
        for row_index, (values, references) in enumerate(
            zip(table.rows, table.row_cell_ids, strict=True)
        ):
            if not any(value.strip() for value in values):
                continue  # Empty physical rows remain in the canonical grid.
            evidence_by_col, elements = (
                {},
                [table.id, *table.fragment_ids, *[b.id for b in associated.values()]],
            )
            for col, (_value, refs) in enumerate(zip(values, references, strict=True)):
                evidence = evidence_by_col.setdefault(col, [])
                for ref in refs:
                    if ref not in owner:
                        continue
                    fragment, cell = owner[ref]
                    elements.append(ref)
                    resolution = (
                        "table_region"
                        if fragment.geometry_method.startswith("paddle")
                        or fragment.geometry_method.endswith("_table_region_only")
                        else "cell"
                    )
                    evidence.extend((ref, s, "value", resolution, col) for s in cell.sources)
                    header_fragments = (
                        [fragment]
                        if any(c.column_header for c in fragment.cells)
                        else list(
                            {
                                owner[x][0].id: owner[x][0]
                                for ids in table.row_cell_ids[:1]
                                for rr in ids
                                for x in rr
                                if x in owner
                            }.values()
                        )
                    )
                    for header in header_fragments:
                        evidence.extend(
                            (
                                c.id,
                                s,
                                "header",
                                "table_region"
                                if header.geometry_method.startswith("paddle")
                                or header.geometry_method.endswith("_table_region_only")
                                else "cell",
                                col,
                            )
                            for c in header.cells
                            if c.column_header and c.col <= cell.col < c.col + c.col_span
                            for s in c.sources
                        )
            row_key = values[0] if values and values[0] and len(values[0]) <= 128 else None
            anchor = note_text + (
                f"Row: {row_key}\n" if row_key else f"Logical row position: {row_index + 1}\n"
            )
            portions, partial_columns = row_windows(
                table.headers, values, max(64, budget - len(anchor)), overlap
            )
            retain_values = len(json.dumps(values, ensure_ascii=False)) <= config.max_chars * 2
            for part, (portion, columns) in enumerate(portions):
                evidence = [
                    *attached,
                    *[entry for col in columns for entry in evidence_by_col.get(col, [])],
                ]
                if row_key and 0 not in columns:
                    evidence.extend(
                        (entry[0], entry[1], "row_key", entry[3], 0)
                        for entry in evidence_by_col.get(0, [])
                        if entry[2] == "value"
                    )
                emit(
                    "table_row",
                    anchor + portion,
                    table.section_path,
                    table.section_id,
                    evidence,
                    elements,
                    {
                        "headers": table.headers,
                        "raw_values": values if retain_values else None,
                        "raw_values_in_canonical": not retain_values,
                        "canonical_row": {
                            "document_sha256": result.sha256,
                            "table_id": table.id,
                            "row_index": row_index,
                        },
                        "cell_ids": references,
                        "row_group_id": f"{table.id}:row:{row_index}",
                        "window_is_partial_row": len(portions) > 1,
                        "part_count": len(portions),
                        "columns_in_window": sorted(set(columns)),
                        "partial_columns": partial_columns,
                        "associated_items": associated_payload,
                        "geometry_sources": [
                            {
                                "cell_id": ref,
                                "fragment_id": owner[ref][0].id,
                                "method": owner[ref][0].geometry_method,
                                "parser_cell_ids": owner[ref][0]
                                .geometry_evidence.get("cell_lineage", {})
                                .get(ref, []),
                                "verified": False,
                            }
                            for ref in dict.fromkeys(entry[0] for entry in evidence)
                            if ref in owner and owner[ref][0].geometry_evidence
                        ],
                        "form_evidence": [
                            fragment_index[f].form_evidence
                            for f in table.fragment_ids
                            if f in fragment_index and fragment_index[f].form_evidence
                        ],
                        "form_value_status": (
                            "not_established"
                            if values
                            and values[0].rstrip().endswith(":")
                            and not any(value.strip() for value in values[1:])
                            else "parser_text_unverified"
                        )
                        if any(
                            fragment_index[f].form_evidence
                            for f in table.fragment_ids
                            if f in fragment_index
                        )
                        else None,
                        "section_scope_evidence": {
                            "method": block_index[table.fragment_ids[0]].attributes.get(
                                "section_scope_evidence", "inferred_from_heading_order"
                            )
                            if table.fragment_ids and table.fragment_ids[0] in block_index
                            else "unknown",
                            "verified": False,
                        },
                        "caption_link_evidence": block_index[table.fragment_ids[0]].attributes.get(
                            "caption_link_evidence",
                            {"method": "native_or_existing", "verified": False},
                        )
                        if table.fragment_ids and table.fragment_ids[0] in block_index
                        else {},
                        "unprojected_footnote_refs": unresolved,
                    },
                    caption,
                    table.id,
                    row_index,
                    part,
                )
                if unresolved:
                    records[-1]["blocked_for_qa"] = True
                    records[-1]["extraction_risks"] = sorted(
                        set(records[-1]["extraction_risks"]) | {"ASSOCIATED_CONTENT_NOT_PROJECTED"}
                    )

    leads = passage_flows.list_contexts(result.blocks)
    for block in result.blocks:
        if not block.active or block.furniture:
            continue
        if (
            block.attributes.get("processing_mode") == "figure_text_unverified"
            and not config.include_unverified_figure_text
        ):
            flush()
            continue
        if block.kind == "table_detail":
            flush()
            continue
        if block.kind == "table":
            flush()
            table = logical_for_fragment.get(block.id)
            if table and table.id not in emitted_tables:
                emit_table(table)
                emitted_tables.add(table.id)
            elif not table and block.id in fragment_index:
                empty_table(fragment_index[block.id], [fragment_index[block.id]])
            continue
        if not block.raw_text.strip():
            continue
        prefix = context(block.section_path)
        budget = max(64, config.max_chars - len(prefix) - 2)
        if buffer:
            prior = buffer[-1][0]
            current_risk = finding_index.assess([block.id], [s.page for s in block.sources])
            prior_risk = finding_index.assess([prior.id], [s.page for s in prior.sources])
            if (
                not passage_flows.compatible(prior, block)
                or block.kind in {"title", "section_header"}
                or current_risk.blocked != prior_risk.blocked
            ):
                flush()
        context_blocks = leads.get(block.id, [])
        reserved = sum(len(b.raw_text) + 2 for b in context_blocks)
        if buffer and any(
            not any(
                item.id == lead.id and start == 0 and end == len(lead.raw_text)
                for item, _, start, end in buffer
            )
            for lead in context_blocks
        ):
            flush()
        portion_budget = budget if reserved >= budget else max(64, budget - reserved)
        for start, end in split_spans(block.raw_text, portion_budget, overlap):
            portion = block.raw_text[start:end]
            if buffer and sum(len(text) + 2 for _, text, _, _ in buffer) + len(portion) > budget:
                flush()
            if not buffer:
                buffer.extend((b, b.raw_text, 0, len(b.raw_text)) for b in context_blocks)
            buffer.append((block, portion, start, end))
    flush(keep_heading_only=not records)
    return records


def group_path_for_export(block):
    native = block.attributes.get("native_structure", {})
    return [
        {"native_document_id": native.get("document_id"), **a}
        for a in native.get("ancestors", [])
        if a["ref"].startswith("#/groups/")
    ]


def manifest(result, records):
    emitted = {identifier for r in records for identifier in r["element_ids"]}
    return {
        "schema_version": SCHEMA,
        "exporter_version": EXPORTER_VERSION,
        "document_id": result.document_id,
        "document_sha256": result.sha256,
        "extraction_id": records[0]["extraction_id"] if records else generation(result),
        "retrieval_generation": records[0]["retrieval_generation"] if records else None,
        "records": len(records),
        "blocked_for_qa": sum(r["blocked_for_qa"] for r in records),
        "embedding_ready": sum(r["embedding_ready"] for r in records),
        "embedding_generated": False,
        "vectors_generated": 0,
        "embedding_input": "retrieval.jsonl",
        "legacy_chunks_use": "diagnostics_and_compatibility",
        "empty_table_rows_kept_in_canonical": sum(
            not any(value.strip() for value in row) for table in result.tables for row in table.rows
        ),
        "excluded_unverified_figure_block_ids": [
            b.id
            for b in result.blocks
            if b.active
            and not b.furniture
            and b.attributes.get("processing_mode") == "figure_text_unverified"
            and b.id not in emitted
        ],
        "notice": "Embed embedding_text with your selected model after checking its token limit. Preserve citations and apply review/access filters during retrieval. Known-risk gates do not certify correctness.",
    }
