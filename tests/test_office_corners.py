"""Word/worksheet boundary regressions. These are not counted as public inputs."""

import json
import zipfile

import pytest
from docx import Document
from lxml import etree
from openpyxl import Workbook
from openpyxl.utils.datetime import CALENDAR_MAC_1904

from pdf_extractor import chunking, office, retrieval, spreadsheets
from pdf_extractor.models import Options, Result
from pdf_extractor.office_text import paragraph_text
from pdf_extractor.service import extract

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def replace_parts(path, updates):
    with zipfile.ZipFile(path) as archive:
        data = {name: archive.read(name) for name in archive.namelist()}
    data.update(updates)
    with zipfile.ZipFile(path, "w") as archive:
        for name, payload in data.items():
            archive.writestr(name, payload)


def make_sheet(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet["A1"] = "0.05"
    sheet["A2"] = "literal"
    sheet["B1"] = 0.04
    book.epoch = CALENDAR_MAC_1904
    path = tmp_path / "data.xlsx"
    book.save(path)
    return path


def test_worksheet_escape_decoding_preserves_raw_literals_and_gates_ambiguous_text(tmp_path):
    path = make_sheet(tmp_path)
    with zipfile.ZipFile(path) as archive:
        xml = etree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    xml.find(f'.//{{{S}}}c[@r="A1"]/{{{S}}}is/{{{S}}}t').text = "0.05_x000D_0.04"
    xml.find(f'.//{{{S}}}c[@r="A2"]/{{{S}}}is/{{{S}}}t').text = "_x005F_x000D_"
    row = xml.find(f'.//{{{S}}}row[@r="2"]')
    cell = etree.SubElement(row, f"{{{S}}}c", r="B2", t="inlineStr")
    etree.SubElement(etree.SubElement(cell, f"{{{S}}}is"), f"{{{S}}}t").text = "Patient_x0041_"
    replace_parts(path, {"xl/worksheets/sheet1.xml": etree.tostring(xml)})
    result = extract(path, tmp_path / "out", Options())
    data = json.loads((tmp_path / "out/raw/workbook.json").read_text())
    cells = {c["address"]: c for c in data["sheets"][0]["cells"]}
    assert data["date1904"] is True
    assert cells["A1"]["text"] == "0.05\r0.04" and cells["A1"]["encoded_text"] == "0.05_x000D_0.04"
    assert cells["A2"]["text"] == "_x000D_" and not cells["A2"]["escape_uncertain"]
    assert cells["B2"]["text"] == "Patient_x0041_" and cells["B2"]["escape_uncertain"]
    records = retrieval.build(result)
    assert all(
        r["blocked_for_qa"]
        for r in records
        if any(c.get("worksheet_cell") == "B2" for c in r["citations"])
    )


@pytest.mark.parametrize("kind,value", [("n", "NaN"), ("n", "0,05"), ("b", "2")])
def test_invalid_scalar_encoding_is_never_silently_coerced(tmp_path, kind, value):
    path = make_sheet(tmp_path)
    with zipfile.ZipFile(path) as archive:
        xml = etree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    cell = xml.find(f'.//{{{S}}}c[@r="B1"]')
    cell.set("t", kind)
    cell.find(f"{{{S}}}v").text = value
    replace_parts(path, {"xl/worksheets/sheet1.xml": etree.tostring(xml)})
    with pytest.raises(ValueError, match="INVALID_WORKSHEET_"):
        spreadsheets.inventory(path)


def test_shared_formula_and_cached_zero_remain_distinct_from_missing_cache(tmp_path):
    path = make_sheet(tmp_path)
    with zipfile.ZipFile(path) as archive:
        xml = etree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    first = xml.find(f'.//{{{S}}}c[@r="B1"]')
    etree.SubElement(first, f"{{{S}}}f", t="shared", si="4", ref="B1:B2").text = "A1*0"
    first.find(f"{{{S}}}v").text = "0"
    row = xml.find(f'.//{{{S}}}row[@r="2"]')
    second = etree.SubElement(row, f"{{{S}}}c", r="B2")
    etree.SubElement(second, f"{{{S}}}f", t="shared", si="4")
    replace_parts(path, {"xl/worksheets/sheet1.xml": etree.tostring(xml)})
    result = extract(path, tmp_path / "out", Options())
    cells = {
        c["address"]: c
        for c in json.loads((tmp_path / "out/raw/workbook.json").read_text())["sheets"][0]["cells"]
    }
    assert cells["B1"]["stored_value"] == "0" and cells["B2"]["stored_value"] is None
    assert cells["B2"]["has_formula"] and cells["B2"]["formula"] is None
    assert cells["B2"]["formula_attributes"] == {"t": "shared", "si": "4"}
    assert all(
        r["blocked_for_qa"]
        for r in retrieval.build(result)
        if any(c.get("worksheet_cell") in {"B1", "B2"} for c in r["citations"])
    )


def test_conflicting_row_container_is_rejected(tmp_path):
    path = make_sheet(tmp_path)
    with zipfile.ZipFile(path) as archive:
        data = archive.read("xl/worksheets/sheet1.xml")
    replace_parts(
        path, {"xl/worksheets/sheet1.xml": data.replace(b'<row r="1">', b'<row r="9">', 1)}
    )
    with pytest.raises(ValueError, match="INVALID_WORKSHEET_ROW"):
        spreadsheets.inventory(path)


def test_workbook_external_links_and_macro_payloads_are_retained_without_network(
    tmp_path, monkeypatch
):
    import requests

    def forbidden(*args, **kwargs):
        raise AssertionError("No document relationship may request HTTP")

    monkeypatch.setattr(requests.Session, "request", forbidden)
    path = make_sheet(tmp_path)
    replace_parts(
        path,
        {
            "xl/vbaProject.bin": b"opaque, never executed",
            "xl/externalLinks/externalLink1.xml": b"<externalLink/>",
        },
    )
    result = extract(path, tmp_path / "out", Options())
    assert any(f.code == "WORKSHEET_ACTIVE_CONTENT_RETAINED" for f in result.findings)
    with zipfile.ZipFile(tmp_path / "out/extraction.zip") as archive:
        assert archive.read("raw/original.xlsx") == path.read_bytes()


def test_word_headers_preserve_number_boundaries_across_tabs_and_breaks(tmp_path):
    document = Document()
    document.add_heading("Instructions", 0)
    document.add_paragraph("Dose: 0.05 mL")
    run = document.sections[0].header.paragraphs[0].add_run("0.05")
    run.add_tab()
    run.add_text("0.04")
    run.add_break()
    run.add_text("mL")
    path = tmp_path / "instructions.docx"
    document.save(path)
    result = extract(path, tmp_path / "out", Options())
    header = next(b for b in result.blocks if b.kind == "page_header")
    assert header.raw_text == "0.05\t0.04\nmL"
    assert header.sources[0].page is None and "word/header" in header.sources[0].native_ref
    assert result.pages == []


def test_word_paragraph_serializer_does_not_duplicate_nested_textboxes_or_tab_stops():
    xml = etree.fromstring(
        f'<w:p xmlns:w="{W}"><w:pPr><w:tabs><w:tab w:pos="1200"/></w:tabs></w:pPr><w:r><w:t>Outer</w:t></w:r><w:p><w:r><w:t>Inner</w:t></w:r></w:p></w:p>'.encode()
    )
    assert paragraph_text(xml) == "Outer"
    assert paragraph_text(xml.find(f"{{{W}}}p")) == "Inner"


def test_word_comments_cannot_be_used_as_approved_body_values(tmp_path):
    document = Document()
    document.add_heading("Instructions", 0)
    document.add_paragraph("Approved dose 0.05 mL")
    path = tmp_path / "instructions.docx"
    document.save(path)
    comment = f'<w:comments xmlns:w="{W}"><w:comment w:id="4"><w:p><w:r><w:t>Reviewer proposal: change dose to 0.04 mL</w:t></w:r></w:p></w:comment></w:comments>'.encode()
    replace_parts(path, {"word/comments.xml": comment})
    result = extract(path, tmp_path / "out", Options())
    records = retrieval.build(result)
    comments = [r for r in records if "Reviewer proposal" in r["text"]]
    assert comments and all(r["blocked_for_qa"] for r in comments)
    assert any("Approved dose 0.05" in r["text"] and not r["blocked_for_qa"] for r in records)
    assert any(f.code == "OFFICE_COMMENT_UNVERIFIED" for f in result.findings)


def test_header_only_word_file_does_not_imply_successful_body_extraction(tmp_path):
    document = Document()
    document.sections[0].header.paragraphs[0].text = "Instructions for use"
    path = tmp_path / "empty-body.docx"
    document.save(path)
    result = extract(path, tmp_path / "out", Options())
    assert any(f.code == "OFFICE_BODY_EMPTY" and f.severity == "error" for f in result.findings)
    assert not any(not r["blocked_for_qa"] for r in retrieval.build(result))


def test_nested_word_table_text_is_retained_but_relationships_remain_blocked(tmp_path):
    document = Document()
    document.add_heading("Device specification", 0)
    outer = document.add_table(rows=1, cols=1)
    outer.cell(0, 0).text = "Outer requirement"
    inner = outer.cell(0, 0).add_table(rows=1, cols=2)
    inner.cell(0, 0).text = "Pressure"
    inner.cell(0, 1).text = "0.05 kPa"
    path = tmp_path / "nested.docx"
    document.save(path)
    result = extract(path, tmp_path / "out", Options())
    assert any(f.code == "NESTED_OFFICE_TABLE" and f.severity == "error" for f in result.findings)
    assert any("0.05 kPa" in c.raw_text for t in result.table_fragments for c in t.cells)
    values = [r for r in retrieval.build(result) if "0.05 kPa" in r["text"]]
    assert values and all(r["blocked_for_qa"] for r in values)


def test_note_id_is_not_used_as_a_json_array_index_and_dependent_text_is_gated():
    paragraph = {
        "kind": "paragraph",
        "content": [{"kind": "text", "text": "Dose 0.05 "}, {"kind": "note_ref", "note_id": 42}],
    }
    note = {
        "id": 42,
        "kind": "footnote",
        "blocks": [
            {"kind": "paragraph", "content": [{"kind": "text", "text": "Contraindication"}]}
        ],
    }
    data = {"blocks": [paragraph], "notes": [note]}
    blocks, fragments, findings = office.adapt(data)
    note_block = next(b for b in blocks if b.attributes.get("note_id") == 42)
    assert note_block.sources[0].native_ref == "anydoc:notes/0/blocks/0"
    result = Result(
        document_id="d",
        filename="notes.docx",
        title="Notes",
        sha256="a" * 64,
        options={},
        blocks=blocks,
        table_fragments=fragments,
        findings=findings,
    )
    result.chunks = chunking.build(result, 3000)
    assert all(r["blocked_for_qa"] for r in retrieval.build(result))
