"""Retrieval must preserve source association and values through text preparation."""

from pathlib import Path

import pytest

from pdf_extractor import chunking, layout, retrieval, tables
from pdf_extractor.aoss import mapping
from pdf_extractor.models import Block, Finding, Page, Result, Source

ROOT = Path(__file__).resolve().parents[1]


def result_with(blocks, pages=None):
    result = Result(
        document_id="doc",
        filename="Original.pdf",
        title="Manual",
        sha256="a" * 64,
        options={},
        blocks=blocks,
        pages=pages or [Page(page=1, width=612, height=792)],
    )
    result.chunks = chunking.build(result, 3000)
    return result


def block(identifier, text, page=1, section="s"):
    return Block(
        id=identifier,
        kind="text",
        raw_text=text,
        sources=[Source(page=page, bbox=(10, 20, 300, 80))],
        section_id=section,
        section_path=["Manual", "Safety"],
    )


def test_long_text_repeats_title_context_and_never_cuts_unbroken_values():
    text = " ".join(f"Sentence number {n} has source evidence." for n in range(80))
    result = result_with([block("long", text)])
    records = retrieval.build(result, retrieval.Config(max_chars=600, overlap_chars=60))
    assert len(records) > 2
    assert all(
        r["embedding_text"].startswith("Document: Manual\nSection: Manual > Safety\n\n")
        for r in records
    )
    assert all(r["embedding_char_count"] <= 600 for r in records)
    assert all(
        r["citations"][0]["physical_page"] == 1 and r["citations"][0]["bbox"] == (10, 20, 300, 80)
        for r in records
    )
    assert all(
        f"Sentence number {n} has source evidence." in " ".join(r["text"] for r in records)
        for n in range(80)
    )
    huge = "9" * 1000
    records = retrieval.build(
        result_with([block("number", huge)]), retrieval.Config(max_chars=500, overlap_chars=30)
    )
    assert len(records) == 1 and huge in records[0]["text"]
    assert records[0]["embedding_ready"] is False and records[0]["blocked_for_qa"] is True


def test_adjacent_pages_in_same_section_keep_both_exact_citations():
    result = result_with(
        [block("a", "First page paragraph.", 1), block("b", "Continuation on the second page.", 2)],
        [Page(page=i, width=612, height=792) for i in [1, 2]],
    )
    record = retrieval.build(result)[0]
    assert record["physical_pages"] == [1, 2]
    assert {c["physical_page"] for c in record["citations"]} == {1, 2}
    assert {c["element_id"]: c["physical_page"] for c in record["citations"]} == {"a": 1, "b": 2}


def test_section_change_and_excluded_gap_do_not_merge_unrelated_text():
    a, b, c = (
        block("a", "First section.", 1),
        block("b", "Other section.", 2, "other"),
        block("c", "After excluded pages.", 5, "other"),
    )
    pages = [
        Page(page=i, width=612, height=792, status="excluded" if i in [3, 4] else "processed")
        for i in range(1, 6)
    ]
    records = retrieval.build(result_with([a, b, c], pages))
    assert len(records) == 3 and all(r["coverage_scope"] == "selected_pages" for r in records)


def test_immutable_ids_ignore_timing_but_change_for_content_or_chunking():
    result = result_with([block("a", "Source value 25")])
    original = retrieval.build(result)
    result.summary["elapsed_seconds"] = 999
    assert retrieval.build(result)[0]["chunk_id"] == original[0]["chunk_id"]
    changed_config = retrieval.build(result, retrieval.Config(max_chars=2000))
    assert changed_config[0]["extraction_id"] == original[0]["extraction_id"]
    assert changed_config[0]["retrieval_generation"] != original[0]["retrieval_generation"]
    result.blocks[0].raw_text = "Source value 26"
    assert retrieval.build(result)[0]["extraction_id"] != original[0]["extraction_id"]


def test_actual_continued_table_row_keeps_udi_associations_and_page_five():
    result = Result.model_validate_json(
        (ROOT / "tests/fixtures/engines/lisa_continuation_subset.json").read_text()
    )
    result.blocks, _ = layout.order_blocks(result.blocks, result.pages)
    layout.assemble_sections(result.blocks, result.title, {4, 5})
    result.tables, _ = tables.assemble(result.table_fragments, result.blocks, result.pages)
    result.chunks = chunking.build(result, 3000)
    records = retrieval.build(result)
    row = next(
        r for r in records if r["record_type"] == "table_row" and "Spacer Size 8" in r["text"]
    )
    assert row["payload"]["raw_values"] == ["BB-LISA-1-108", "Spacer Size 8", "376024863LISA106G5"]
    assert {c["physical_page"] for c in row["citations"] if c["role"] == "value"} == {5}
    assert row["document_title"] == result.title and row["table_id"]


def test_native_word_has_location_references_and_no_invented_page_numbers():
    b = block("word", "Native paragraph")
    b.sources = [Source(native_ref="anydoc:blocks/3", coordinate_space="native_document")]
    result = result_with([b])
    result.pages = []
    record = retrieval.build(result)[0]
    assert record["physical_pages"] == []
    assert record["citations"][0]["physical_page"] is None
    assert record["citations"][0]["native_ref"] == "anydoc:blocks/3"
    assert record["coverage_scope"] == "native_document"


def test_title_override_and_metadata_only_do_not_embed_body_values():
    result = result_with([block("a", "Foreign body value SECRET-25")])
    record = retrieval.build(
        result, retrieval.Config(document_title="Verified device manual", metadata_only=True)
    )[0]
    assert record["title_source"] == "override"
    assert record["document_title"] == "Verified device manual"
    assert record["section_path"] == ["Verified device manual", "Safety"]
    assert "SECRET-25" not in record["embedding_text"] and record["payload"] == {}
    assert record["record_type"] == "metadata_only"


@pytest.mark.parametrize("global_error", [False, True])
def test_known_errors_are_preserved_in_retrieval_gate(global_error):
    result = result_with([block("a", "Value needs checking")])
    result.findings = [
        Finding(
            code="VALUE_ERROR",
            severity="error",
            message="Detected conflict",
            sources=[] if global_error else [Source(page=1)],
        )
    ]
    result.chunks = chunking.build(result, 3000)
    record = retrieval.build(result)[0]
    assert record["blocked_for_qa"] is True and "VALUE_ERROR" in record["extraction_risks"]


@pytest.mark.parametrize("profile", ["classic", "nextgen"])
def test_explicit_aoss_mapping_covers_every_exported_field(profile):
    record = retrieval.build(result_with([block("a", "Text to embed")]))[0]
    data = mapping(1024, profile)
    props = data["mappings"]["properties"]
    assert set(record) <= set(props)
    assert data["mappings"]["dynamic"] == "strict"
    assert props["citations"] == {"type": "object", "enabled": False}
    assert props["source_derivation"] == {"type": "object", "enabled": False}
    assert props["embedding"]["dimension"] == 1024
    assert ("method" in props["embedding"]) == (profile == "classic")


@pytest.mark.parametrize(
    "dimension,profile", [(0, "nextgen"), (20000, "classic"), (1024, "unknown")]
)
def test_invalid_embedding_configuration_is_rejected(dimension, profile):
    with pytest.raises(ValueError):
        mapping(dimension, profile)


def test_repeated_text_windows_have_unique_stable_ids():
    result = result_with([block("repeat", "The repeated source sentence is retained. " * 100)])
    records = retrieval.build(result, retrieval.Config(max_chars=400))
    assert len({r["chunk_id"] for r in records}) == len(records)
    assert [r["sequence"] for r in records] == list(range(len(records)))
    assert [r["chunk_id"] for r in records] == [
        r["chunk_id"] for r in retrieval.build(result, retrieval.Config(max_chars=400))
    ]
    assert retrieval.build(result, retrieval.Config(max_chars=256))


def test_wide_row_windows_keep_row_identity_without_quadratic_payloads():
    from pdf_extractor.models import Cell, Table

    header = [
        Cell(
            id=f"h{c}",
            row=0,
            col=c,
            column_header=True,
            raw_text=f"Field {c}",
            sources=[Source(page=1)],
        )
        for c in range(10)
    ]
    values = ["SKU-123"] + [
        "A long source description with units and qualifiers. " * 4 for _ in range(9)
    ]
    cells = [
        Cell(id=f"v{c}", row=1, col=c, raw_text=value, sources=[Source(page=1)])
        for c, value in enumerate(values)
    ]
    t = Table(id="table", page=1, num_rows=2, num_cols=10, cells=header + cells)
    tables.normalize(t)
    result = result_with(
        [
            Block(
                id="table",
                kind="table",
                sources=[Source(page=1)],
                section_path=["Manual", "Safety"],
            )
        ]
    )
    result.table_fragments = [t]
    result.tables, _ = tables.assemble([t], result.blocks, result.pages)
    result.chunks = chunking.build(result, 3000)
    rows = retrieval.build(result, retrieval.Config(max_chars=500))
    assert len(rows) > 2 and all("Row: SKU-123" in r["text"] for r in rows)
    assert len({r["table_row_id"] for r in rows}) == 1
    assert all(r["payload"]["window_is_partial_row"] for r in rows)
    assert all(
        r["payload"]["raw_values_in_canonical"] and r["payload"]["raw_values"] is None for r in rows
    )
    assert result.tables[0].rows[0] == values


def test_split_cell_text_repeats_column_label_and_preserves_its_column():
    windows, partial = retrieval.row_windows(
        ["ID", "Clinical description"],
        ["SKU-123", "A source sentence with a complete qualifier. " * 30],
        300,
        30,
    )
    assert len(windows) > 2 and partial == [1]
    assert all("Clinical description: " in text for text, columns in windows if 1 in columns)
    assert all(columns == [1] for _, columns in windows[1:])


def test_unmapped_physical_page_is_retained_and_explicitly_blocked():
    record = retrieval.build(
        result_with([block("unmapped", "Source page metadata is absent.", 7)])
    )[0]
    assert record["physical_pages"] == [7]
    assert record["citations"][0]["physical_page"] == 7
    assert record["citations"][0]["printed_label"] is None
    assert record["blocked_for_qa"] and "SOURCE_PAGE_METADATA_MISSING" in record["extraction_risks"]


def test_header_only_or_unresolved_table_still_has_blocked_metadata_record():
    from pdf_extractor.models import Cell, Table

    fragment = Table(
        id="header_only",
        page=1,
        num_rows=1,
        num_cols=1,
        cells=[
            Cell(
                id="header",
                row=0,
                col=0,
                raw_text="Device identifier",
                column_header=True,
                sources=[Source(page=1)],
            )
        ],
    )
    result = result_with(
        [Block(id="header_only", kind="table", sources=[Source(page=1)], section_path=["Manual"])]
    )
    result.table_fragments = [fragment]
    result.tables, _ = tables.assemble([fragment], result.blocks, result.pages)
    records = retrieval.build(result)
    assert len(records) == 1 and records[0]["record_type"] == "table_metadata"
    assert records[0]["blocked_for_qa"] and "Device identifier" in records[0]["text"]
    result.tables = []
    assert retrieval.build(result)[0]["extraction_risks"] == ["TABLE_ROWS_UNAVAILABLE"]
