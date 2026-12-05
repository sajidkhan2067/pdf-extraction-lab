"""Source-supported form projections from actual public parser outputs."""

import json
from copy import deepcopy
from pathlib import Path

import pytest

from pdf_extractor import chunking, forms, layout, native, retrieval, tables
from pdf_extractor.models import Page, Result
from pdf_extractor.parsing import adapt

FIXTURES = Path(__file__).parent / "fixtures/forms"


def original(engine="granite"):
    fixture = json.loads((FIXTURES / f"pmcf_{engine}_page5.json").read_text())
    data = fixture["docling"]
    blocks, fragments = adapt(data, [5])
    return fixture, blocks, fragments, [Page.model_validate(fixture["page"])]


@pytest.mark.parametrize("engine", ["docling", "granite"])
def test_public_form_headings_follow_original_page_and_keep_native_cells_unchanged(engine):
    fixture, blocks, fragments, pages = original(engine)
    before = [t.model_dump(include={"num_rows", "num_cols", "cells"}) for t in fragments]
    findings = forms.project(blocks, fragments, pages)
    assert len(findings) == 2
    assert before == [t.model_dump(include={"num_rows", "num_cols", "cells"}) for t in fragments]
    headings = [b for b in blocks if b.attributes.get("derived_structure")]
    assert [h.raw_text for h in headings] == [
        "Section A. Manufacturer contact details",
        "Section B. Medical Device description and specification",
    ]
    for heading in headings:
        assert heading.sources[0].page == 5
        assert heading.sources[0].bbox[3] > heading.sources[0].bbox[1]
        parent = heading.attributes["derived_structure"]["anchor_block_id"]
        assert blocks[blocks.index(heading) + 1].id == parent
        assert heading.attributes["derived_structure"]["field_values_verified"] is False
    assert fixture["source"]["synthetic"] is False


def test_duplicate_field_labels_are_retained_inactive_at_the_same_visible_location():
    _, blocks, fragments, pages = original()
    forms.project(blocks, fragments, pages)
    duplicates = [b for b in blocks if "duplicate_of_form_table" in b.attributes]
    assert len(duplicates) == 13 and all(not b.active for b in duplicates)
    assert all(b.raw_text and b.sources and b.attributes.get("parser_ref") for b in duplicates)
    # Repeated labels in the form are not globally deduplicated.
    assert sum(c.raw_text == "Address:" for c in fragments[1].cells) == 2


def test_a_same_word_outside_the_form_does_not_become_a_duplicate():
    _, blocks, fragments, pages = original()
    extra = next(b for b in blocks if b.raw_text == "Address:").model_copy(deep=True)
    extra.id = "outside"
    extra.sources[0].bbox = (20, 20, 60, 30)
    blocks.append(extra)
    forms.project(blocks, fragments, pages)
    assert extra.active and "duplicate_of_form_table" not in extra.attributes


@pytest.mark.parametrize("condition", ["invisible", "broken_mapping", "unemphasized", "ambiguous"])
def test_unsupported_or_ambiguous_native_heading_evidence_is_not_promoted(condition):
    _, blocks, fragments, pages = original()
    page = pages[0]
    if condition == "invisible":
        page.invisible_text = True
    elif condition == "broken_mapping":
        page.bad_character_fraction = 0.5
    elif condition == "unemphasized":
        for line in page.native_lines:
            line["bold"] = False
            line["size"] = 10
    else:
        page.native_lines.extend(
            deepcopy(line)
            for line in page.native_lines.copy()
            if line["text"].startswith("Section ")
        )
    assert not forms.project(blocks, fragments, pages)
    assert not any(t.form_evidence for t in fragments)


def test_ordinary_numeric_table_is_not_reclassified_as_a_form():
    fixture = json.loads((FIXTURES.parent / "granite/chexnet_page3.json").read_text())
    blocks, fragments = adapt(fixture["docling"], [3])
    page = Page(page=3, width=612, height=792, status="processed")
    assert not forms.project(blocks, fragments, [page])
    assert not fragments[0].form_evidence


def test_two_tables_claiming_the_same_form_header_do_not_receive_an_arbitrary_projection():
    _, blocks, fragments, pages = original()
    duplicate = fragments[1].model_copy(deep=True)
    duplicate.id = "duplicate-table"
    parent = next(b for b in blocks if b.id == fragments[1].id).model_copy(deep=True)
    parent.id = duplicate.id
    blocks.append(parent)
    fragments.append(duplicate)
    findings = forms.project(blocks, fragments, pages)
    assert len(findings) == 1  # The independent Section B is still supported.
    assert not fragments[1].form_evidence and not duplicate.form_evidence
    assert not any(
        b.attributes.get("derived_structure") and b.raw_text.startswith("Section A.")
        for b in blocks
    )


def test_form_projection_is_idempotent_and_keeps_heading_scope_for_fields():
    _, blocks, fragments, pages = original()
    forms.project(blocks, fragments, pages)
    forms.project(blocks, fragments, pages)
    assert len({b.id for b in blocks}) == len(blocks)
    assert sum(bool(b.attributes.get("derived_structure")) for b in blocks) == 2
    blocks, _ = layout.order_blocks(blocks, pages)
    sections, _ = layout.assemble_sections(blocks, "Original form", {5})
    logical, _ = tables.assemble(fragments, blocks, pages)
    result = Result(
        document_id="doc",
        filename="source.pdf",
        title="Original form",
        sha256="a" * 64,
        options={},
        blocks=blocks,
        pages=pages,
        sections=sections,
        table_fragments=fragments,
        tables=logical,
    )
    result.chunks = chunking.build(result, 3000)
    rows = retrieval.build(result)
    product = next(
        r for r in rows if r["record_type"] == "table_row" and "Product or trade name:" in r["text"]
    )
    assert product["section_path"][-1] == "Section B. Medical Device description and specification"
    assert product["payload"]["raw_values"] == ["Product or trade name:", ""]
    assert product["payload"]["form_value_status"] == "not_established"
    assert "Section A." not in product["embedding_text"]


def test_derived_form_geometry_does_not_rewrite_the_immutable_native_document(tmp_path):
    fixture, blocks, fragments, pages = original()
    path = tmp_path / "native.json"
    path.write_text(json.dumps(fixture["docling"]))
    result = Result(
        document_id="doc",
        filename="source.pdf",
        title="Original form",
        sha256=fixture["source"]["sha256"],
        options={},
        blocks=blocks,
        table_fragments=fragments,
        pages=pages,
    )
    native.retain(result, path, [5], tmp_path)
    before = path.read_bytes()
    forms.project(blocks, fragments, pages)
    assert path.read_bytes() == before
    assert native.manifest(result, tmp_path)["documents"][0]["artifact_verified"]
