"""Original-source graph regressions and citation-contract negative controls."""

import json
from pathlib import Path
from zipfile import ZipFile

import pytest
from docling_core.types.doc import DoclingDocument

from pdf_extractor import (
    chunking,
    citations,
    exports,
    headings,
    layout,
    native,
    quality,
    retrieval,
    roles,
)
from pdf_extractor.derivation import assemble
from pdf_extractor.models import Block, Cell, Options, Page, Result, Source, Table
from pdf_extractor.parsing import adapt

FIXTURES = Path(__file__).parent / "fixtures/native_structure"


def original(name, folder):
    fixture = json.loads((FIXTURES / f"{name}.json").read_text())
    data = fixture["docling"]
    path = folder / "raw/batch_0000.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(data, ensure_ascii=False))
    blocks, tables = adapt(data, [])
    result = Result(
        document_id="source",
        filename=name + ".docx",
        title="Clinical Evaluation Report",
        sha256=fixture["source"]["sha256"],
        options={},
        blocks=blocks,
        table_fragments=tables,
    )
    native.retain(result, path, [], folder)
    return result, data, path


def simple(blocks, pages=None):
    result = Result(
        document_id="source",
        filename="original.pdf",
        title="Original",
        sha256="a" * 64,
        options={},
        blocks=blocks,
        pages=pages or [Page(page=1, width=612, height=792, status="processed")],
    )
    result.chunks = chunking.build(result, 3000)
    return result


def paragraph(id, text, page=1):
    return Block(
        id=id,
        kind="text",
        raw_text=text,
        sources=[Source(page=page, bbox=(20, 30, 300, 90))],
        section_path=["Original", "Results"],
        section_id="results",
    )


def pointer(data, reference):
    value = data
    for key in reference.removeprefix("#/").split("/"):
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def test_original_docling_graph_is_unchanged_and_packaged(tmp_path):
    result, data, path = original("clinical_evaluation", tmp_path)
    assemble(result, path, Options(office_engine="docling"), False)
    exports.write(result, tmp_path)
    manifest = json.loads((tmp_path / "native_manifest.json").read_text())
    assert manifest["documents"][0]["artifact_verified"] is True
    with ZipFile(tmp_path / "extraction.zip") as archive:
        retained = json.loads(archive.read("raw/batch_0000.json"))
        assert retained == data
        restored = DoclingDocument.model_validate(retained)
        assert len(restored.groups) == len(data["groups"])
        assert len(restored.texts) == len(data["texts"])
        assert "citations.jsonl" in archive.namelist()


def test_original_section_parentage_is_retained_in_active_projection(tmp_path):
    result, _, path = original("clinical_evaluation", tmp_path)
    assemble(result, path, Options(office_engine="docling"), False)
    text = next(b for b in result.blocks if b.raw_text == "Add intended use.")
    assert text.section_path[-2:] == ["3. Product Information", "3.1 Intended Use"]
    context = text.attributes["native_structure"]
    assert context["parent_ref"] in [a["ref"] for a in context["ancestors"]]
    assert text.attributes["section_scope_evidence"] == "native_parentage"
    records = retrieval.build(result)
    record = next(r for r in records if text.id in r["element_ids"])
    assert record["payload"]["context_sources"][-1]["text"] == "3.1 Intended Use"


def test_original_rich_cell_groups_do_not_become_body_headings_or_duplicate_passages(tmp_path):
    result, data, path = original("hc_ita", tmp_path)
    roles.repair(result.blocks, result.table_fragments)
    details = [b for b in result.blocks if b.kind == "table_detail"]
    assert details and any(b.raw_text.startswith("51. Dosage") for b in details)
    assert all(b.attributes["parent_table_ref"].startswith("#/tables/") for b in details)
    assert len(data["groups"]) == 103
    assemble(result, path, Options(office_engine="docling"), False)
    records = retrieval.build(result)
    emitted = {
        id for r in records if r["record_type"] == "section_passage" for id in r["element_ids"]
    }
    assert not emitted.intersection(b.id for b in details)
    assert any("Dosage" in c.raw_text for t in result.table_fragments for c in t.cells)


def test_cell_native_references_resolve_to_actual_original_json_cells(tmp_path):
    result, data, _ = original("hc_ita", tmp_path)
    for table in result.table_fragments:
        for cell in table.cells:
            source = cell.sources[0]
            assert pointer(data, source.native_ref)["text"] == cell.raw_text
            assert source.native_document_id == result.native_documents[0].id


def test_tampered_native_evidence_cannot_be_exported_as_intact(tmp_path):
    result, _, path = original("clinical_evaluation", tmp_path)
    path.write_text("{}")
    assert native.manifest(result, tmp_path)["documents"][0]["artifact_verified"] is False
    with pytest.raises(ValueError, match="missing or changed"):
        exports.write(result, tmp_path)


@pytest.mark.parametrize("name", ["../outside.json", "/tmp/outside.json", "raw/../../outside.json"])
def test_native_archive_paths_remain_inside_the_job(tmp_path, name):
    with pytest.raises(ValueError):
        native.artifact_path(tmp_path, name)


def test_batch_namespace_includes_original_physical_page_map(tmp_path):
    _, data, _ = original("clinical_evaluation", tmp_path)
    assert native.document_key(data, [1, 2]) != native.document_key(data, [8, 9])
    assert native.document_key(data, [1, 2]) == native.document_key(data, [1, 2])


def test_explicit_furniture_membership_survives_generic_text_label():
    # Model-object contract negative control, not a generated PDF or accuracy case.
    data = {
        "body": {"children": []},
        "furniture": {"children": [{"$ref": "#/texts/0"}]},
        "texts": [{"self_ref": "#/texts/0", "label": "text", "text": "Running header"}],
        "pages": {},
    }
    blocks, _ = adapt(data, [])
    assert blocks[0].furniture is True
    assert blocks[0].attributes["native_structure"]["content_layer"] == "furniture"


def test_docling_levels_are_not_replaced_by_decimal_depth():
    # Contract check for PART/numbering scopes, independent of extraction accuracy.
    blocks = [
        Block(
            id="part",
            kind="section_header",
            raw_text="PART I",
            level=1,
            attributes={
                "native_structure": {
                    "document_id": "native",
                    "self_ref": "#/texts/0",
                    "parser_level": 1,
                }
            },
        ),
        Block(
            id="child",
            kind="section_header",
            raw_text="1 Scope",
            level=2,
            attributes={
                "native_structure": {
                    "document_id": "native",
                    "self_ref": "#/texts/1",
                    "parser_level": 2,
                }
            },
        ),
    ]
    headings.reconcile(blocks)
    layout.assemble_sections(blocks, "Original", set())
    assert blocks[1].level == 2
    assert blocks[1].section_path == ["Original", "PART I", "1 Scope"]
    assert blocks[1].attributes["native_structure"]["parser_level"] == 2


def test_passage_ranges_map_each_extracted_character_to_its_original_block_and_page():
    a = paragraph("a", "Results from the first physical page.", 1)
    b = paragraph("b", "The second page includes a different measured value.", 2)
    result = simple([a, b], [Page(page=i, width=612, height=792) for i in [1, 2]])
    record = retrieval.build(result)[0]
    for citation in record["citations"]:
        original = {"a": a, "b": b}[citation["element_id"]]
        start, end = citation["text_span"]
        source_start, source_end = citation["source_text_span"]
        assert record["text"][start:end] == original.raw_text[source_start:source_end]
        assert citation["source_quote"] == record["text"][start:end]
        assert citation["physical_page"] == original.sources[0].page
    assert {c["physical_page"] for c in record["citations"]} == {1, 2}


def test_overlapping_long_text_windows_keep_exact_offsets_for_repeated_text():
    block = paragraph("a", "Repeated source sentence has value 12.00 mg. " * 70)
    records = retrieval.build(simple([block]), retrieval.Config(max_chars=400, overlap_chars=60))
    assert len(records) > 2
    for record in records:
        for citation in record["citations"]:
            a, b = citation["source_text_span"]
            x, y = citation["text_span"]
            assert block.raw_text[a:b] == record["text"][x:y] == citation["source_quote"]


def test_unknown_and_blocked_answer_citation_ids_are_rejected():
    records = retrieval.build(simple([paragraph("a", "Measured value: 12.00 mg.")]))
    id = records[0]["citations"][0]["citation_id"]
    assert citations.resolve(records, [id])[0]["physical_page"] == 1
    with pytest.raises(ValueError, match="Unknown or blocked"):
        citations.resolve(records, ["cite:invented"])
    records[0]["blocked_for_qa"] = True
    with pytest.raises(ValueError, match="Unknown or blocked"):
        citations.resolve(records, [id])


def test_metadata_only_export_has_no_body_quote_or_answerable_citation():
    records = retrieval.build(
        simple([paragraph("a", "Excluded foreign body SECRET-25")]),
        retrieval.Config(metadata_only=True),
    )
    assert records[0]["blocked_for_qa"] is True
    assert all(
        c["source_quote"] is None and c["text_span"] is None for c in records[0]["citations"]
    )
    assert "SECRET-25" not in json.dumps(records)


@pytest.mark.parametrize("condition", ["empty", "outside_box", "excluded", "ambiguous_pages"])
def test_unavailable_or_ambiguous_locations_cannot_supply_automatic_answer_citations(condition):
    block = paragraph("a", "Value with an uncertain source location.")
    result = simple([block], [Page(page=i, width=612, height=792) for i in [1, 2]])
    if condition == "empty":
        block.sources = []
    elif condition == "outside_box":
        block.sources[0].bbox = (800, 20, 900, 50)
    elif condition == "excluded":
        result.pages[0].status = "excluded"
    else:
        block.sources.append(Source(page=2))
    result.chunks = chunking.build(result, 3000)
    assert retrieval.build(result)[0]["blocked_for_qa"] is True


def test_citation_source_identity_and_versions_are_server_supplied():
    result = simple([paragraph("a", "A source-grounded value.")])
    records = retrieval.build(
        result,
        retrieval.Config(
            source_uri="s3://bucket/immutable.pdf",
            source_version_id="v1",
            document_title="Verified title",
        ),
    )
    id = records[0]["citations"][0]["citation_id"]
    resolved = citations.resolve(records, [id])[0]
    assert resolved["source_uri"] == "s3://bucket/immutable.pdf"
    assert resolved["source_version_id"] == "v1"
    assert resolved["document_sha256"] == result.sha256
    assert resolved["document_title"] == "Verified title"


def test_unicode_offsets_and_embedding_prefix_are_explicit():
    result = simple([paragraph("unicode", "A result with μg, β and an astral symbol 🧪.")])
    record = retrieval.build(result)[0]
    citation = record["citations"][0]
    a, b = citation["embedding_text_span"]
    assert record["embedding_text"][a:b] == citation["source_quote"]
    assert citation["span_unit"] == "unicode_codepoints" and citation["span_end"] == "exclusive"


def test_cross_page_caption_reference_uses_the_actual_caption_id():
    # Model-object reference-mapping contract, not a generated PDF.
    data = {
        "body": {"children": [{"$ref": "#/tables/0"}, {"$ref": "#/texts/0"}]},
        "tables": [
            {
                "self_ref": "#/tables/0",
                "label": "table",
                "captions": [{"$ref": "#/texts/0"}],
                "data": {},
                "prov": [{"page_no": 1}],
            }
        ],
        "texts": [
            {
                "self_ref": "#/texts/0",
                "label": "caption",
                "text": "Table 1. Continued caption",
                "prov": [{"page_no": 2}],
            }
        ],
        "pages": {"1": {"size": {"height": 792}}, "2": {"size": {"height": 792}}},
    }
    blocks, _ = adapt(data, [4, 5])
    assert blocks[0].attributes["caption_refs"] == [blocks[1].id]
    assert blocks[1].sources[0].page == 5


def test_registry_connects_ids_to_supporting_retrieval_records():
    records = retrieval.build(simple([paragraph("a", "Value with original evidence.")]))
    registry = citations.registry(records)
    assert registry[0]["supporting_chunk_ids"] == [records[0]["chunk_id"]]


def test_native_section_flows_remain_separate_while_list_groups_share_passages(tmp_path):
    result, _, path = original("clinical_evaluation", tmp_path)
    assemble(result, path, Options(office_engine="docling"), False)
    blocks = {b.id: b for b in result.blocks}
    records = retrieval.build(result)
    grouped, combined_soft_groups = 0, 0
    for record in records:
        if record["record_type"] != "section_passage":
            continue
        paths, section_paths = set(), set()
        for id in record["element_ids"]:
            info = blocks[id].attributes["native_structure"]
            group = tuple(a["ref"] for a in info["ancestors"] if a["ref"].startswith("#/groups/"))
            paths.add(group)
            section_paths.add(
                tuple(a["ref"] for a in info["ancestors"] if a.get("label") == "section")
            )
            grouped += bool(group)
        assert len(section_paths) <= 1
        combined_soft_groups += len(paths) > 1
        for segment in record["payload"]["segments"]:
            assert "native_group_path" in segment
    assert grouped > 0
    assert combined_soft_groups > 0


def test_changed_page_metadata_cannot_reuse_an_old_citation_id():
    records = retrieval.build(simple([paragraph("a", "Value with original evidence.")]))
    id = records[0]["citations"][0]["citation_id"]
    records[0]["citations"][0]["physical_page"] = 8
    with pytest.raises(ValueError, match="metadata changed"):
        citations.resolve(records, [id])


def test_changed_native_page_map_cannot_masquerade_as_the_original_namespace(tmp_path):
    result, _, _ = original("clinical_evaluation", tmp_path)
    result.native_documents[0].page_map = [5]
    assert native.manifest(result, tmp_path)["documents"][0]["identity_verified"] is False
    with pytest.raises(ValueError, match="missing or changed"):
        exports.write(result, tmp_path)


def test_supplemental_native_text_does_not_resort_the_docling_body():
    fixture = json.loads((FIXTURES.parent / "research_papers/bert_subset.json").read_text())
    result = Result.model_validate(fixture["result"])
    line = result.pages[0].native_lines[0]
    extra = Block(
        id="supplement",
        kind="text",
        raw_text=line["text"],
        sources=[Source(page=1, bbox=line["bbox"])],
    )
    result.blocks.append(extra)
    before = [b.id for b in result.blocks if b.attributes.get("parser_ref")]
    arranged, _ = layout.order_blocks(result.blocks, result.pages)
    after = [b.id for b in arranged if b.attributes.get("parser_ref") and not b.furniture]
    assert [id for id in before if id in after] == after
    assert extra.attributes["processing_mode"] == "supplemental_unverified"
    layout.assemble_sections(arranged, result.title, {1})
    assert extra.section_id == "root"
    result.blocks = arranged
    result.chunks = chunking.build(result, 3000)
    assert next(c for c in result.chunks if extra.id in c.element_ids).blocked_for_qa


def test_conflicting_native_parentage_is_exposed_and_gated():
    data = {
        "body": {"children": [{"$ref": "#/texts/0"}]},
        "pages": {},
        "texts": [
            {
                "self_ref": "#/texts/0",
                "label": "text",
                "text": "Conflicting parent",
                "parent": {"$ref": "#/groups/1"},
            }
        ],
    }
    blocks, _ = adapt(data, [])
    result = simple(blocks)
    quality.validate(result)
    assert any(f.code == "NATIVE_PARENT_CONFLICT" for f in result.findings)
    result.chunks = chunking.build(result, 3000)
    assert retrieval.build(result)[0]["blocked_for_qa"] is True


@pytest.mark.parametrize("linked", [True, False])
def test_explicit_table_notes_keep_their_text_and_page_or_block_the_row(linked):
    from pdf_extractor import tables

    table = Table(
        id="table",
        page=1,
        num_rows=2,
        num_cols=2,
        cells=[
            Cell(
                id="h0",
                row=0,
                col=0,
                raw_text="Sample",
                column_header=True,
                sources=[Source(page=1)],
            ),
            Cell(
                id="h1",
                row=0,
                col=1,
                raw_text="Concentration (mg)",
                column_header=True,
                sources=[Source(page=1)],
            ),
            Cell(id="v0", row=1, col=0, raw_text="A", sources=[Source(page=1)]),
            Cell(id="v1", row=1, col=1, raw_text="12.00", sources=[Source(page=1)]),
        ],
    )
    block = Block(
        id="table",
        kind="table",
        sources=[Source(page=1)],
        attributes={
            "native_structure": {
                "document_id": "native",
                "self_ref": "#/tables/0",
                "footnote_refs": ["#/texts/0" if linked else "#/texts/missing"],
            }
        },
    )
    note = Block(
        id="note",
        kind="footnote",
        raw_text="The value applies only to population B.",
        sources=[Source(page=2)],
        attributes={"native_structure": {"document_id": "native", "self_ref": "#/texts/0"}},
    )
    result = simple([block, note], [Page(page=i, width=612, height=792) for i in [1, 2]])
    result.table_fragments = [table]
    result.tables, _ = tables.assemble([table], result.blocks, result.pages)
    result.chunks = chunking.build(result, 3000)
    record = next(r for r in retrieval.build(result) if r["record_type"] == "table_row")
    if linked:
        assert note.raw_text in record["embedding_text"]
        assert any(c["role"] == "footnote" and c["physical_page"] == 2 for c in record["citations"])
        citation = next(c for c in record["citations"] if c["role"] == "value")
        assert (
            record["table_caption"]
            in citations.resolve([record], [citation["citation_id"]])[0]["label"]
        )
    else:
        assert record["blocked_for_qa"] is True
        assert "ASSOCIATED_CONTENT_NOT_PROJECTED" in record["extraction_risks"]


def test_source_object_revision_changes_the_retrieval_generation():
    result = simple([paragraph("a", "Stable content with a versioned source object.")])
    first = retrieval.build(
        result, retrieval.Config(source_uri="s3://bucket/source.pdf", source_version_id="v1")
    )[0]
    second = retrieval.build(
        result, retrieval.Config(source_uri="s3://bucket/source.pdf", source_version_id="v2")
    )[0]
    assert first["extraction_id"] == second["extraction_id"]
    assert first["retrieval_generation"] != second["retrieval_generation"]
    assert first["chunk_id"] != second["chunk_id"]


@pytest.mark.parametrize("local_page", [0, -1, 2])
def test_invalid_native_page_numbers_never_silently_map_to_another_physical_page(local_page):
    data = {
        "body": {"children": [{"$ref": "#/texts/0"}]},
        "texts": [
            {
                "self_ref": "#/texts/0",
                "label": "text",
                "text": "Invalid local page",
                "prov": [{"page_no": local_page}],
            }
        ],
        "pages": {str(local_page): {"size": {"height": 792}}},
    }
    with pytest.raises(ValueError, match="page provenance"):
        adapt(data, [8])
