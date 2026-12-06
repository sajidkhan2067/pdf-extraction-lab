"""Known-loss and intake-boundary regressions, separate from public corpus evaluation."""

import io
import json
import stat
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook
from PIL import Image
from pypdf import PdfReader

from pdf_extractor import archives, chunking, retrieval, scans, spreadsheets, tables
from pdf_extractor.citations import registry, resolve
from pdf_extractor.models import Block, Cell, Options, Result, Source, Table
from pdf_extractor.packages import Package
from pdf_extractor.service import extract


def workbook(tmp_path):
    book = Workbook()
    sheet = book.active
    sheet.title = "Valve's readings"
    sheet["A1"] = "Tolerance"
    sheet["B1"] = "00001234567890"
    sheet["A2"] = "0.05"
    sheet["B2"] = 0.04
    sheet["C2"] = "=B2*2"
    sheet["D2"] = 0.05
    sheet["D2"].number_format = "0.00%"
    sheet["E2"] = False
    sheet["A4"] = "Merged field"
    sheet.merge_cells("A4:C4")
    sheet["B5"] = "hidden secret"
    sheet.row_dimensions[5].hidden = True
    hidden = book.create_sheet("Hidden")
    hidden.sheet_state = "hidden"
    hidden["A1"] = "private"
    path = tmp_path / "device.xlsx"
    book.save(path)
    return path


def test_workbook_exact_cells_formula_visibility_and_citations(tmp_path):
    path = workbook(tmp_path)
    output = tmp_path / "out"
    result = extract(path, output, Options())
    data = json.loads((output / "raw/workbook.json").read_text())
    cells = {c["address"]: c for c in data["sheets"][0]["cells"]}
    assert cells["B1"]["text"] == "00001234567890"
    assert cells["B2"]["stored_value"] == "0.04"
    assert cells["C2"]["formula"] == "B2*2" and cells["C2"]["stored_value"] is None
    assert cells["D2"]["stored_value"] == "0.05" and cells["D2"]["number_format"] == "0.00%"
    assert cells["E2"]["stored_value"] == "0"
    assert data["sheets"][0]["merged_ranges"] == ["A4:C4"] and "B4" not in cells
    records = retrieval.build(result)
    registry(records)
    for address in ["C2", "D2", "B5"]:
        matches = [
            r for r in records if any(c.get("worksheet_cell") == address for c in r["citations"])
        ]
        assert matches and all(r["blocked_for_qa"] for r in matches)
    safe = next(r for r in records if "00001234567890" in r["text"])
    assert not safe["blocked_for_qa"] and not safe["physical_pages"]
    citation = next(c for c in safe["citations"] if c.get("worksheet_cell") == "B1")
    assert citation["native_ref"] == "xlsx:'Valve''s readings'!B1"
    assert "cell B1" in resolve([safe], [citation["citation_id"]])[0]["label"]
    with zipfile.ZipFile(output / "extraction.zip") as export:
        assert export.read("raw/original.xlsx") == path.read_bytes()
        assert "raw/workbook.json" in export.namelist()
    metadata = retrieval.build(result, retrieval.Config(metadata_only=True))
    assert all(r["payload"] == {} and "hidden secret" not in r["embedding_text"] for r in metadata)


def test_workbook_pages_are_rejected_instead_of_invented(tmp_path):
    with pytest.raises(ValueError, match="WORKSHEET_HAS_NO_PDF_PAGES"):
        extract(workbook(tmp_path), tmp_path / "out", Options(pages=[1]))


@pytest.mark.parametrize("address", ["A0", "A01", "XFE1", "A1048577", "../A1", "a1"])
def test_invalid_cell_addresses_rejected(address):
    with pytest.raises(ValueError, match="INVALID_WORKSHEET_CELL"):
        spreadsheets.cell_position(address)


def replace_part(path, name, transform):
    with zipfile.ZipFile(path) as original:
        parts = {n: original.read(n) for n in original.namelist()}
    parts[name] = transform(parts[name])
    with zipfile.ZipFile(path, "w") as archive:
        for part, content in parts.items():
            archive.writestr(part, content)


def test_duplicate_cells_and_external_sheet_relationship_fail(tmp_path):
    path = workbook(tmp_path)
    replace_part(
        path,
        "xl/worksheets/sheet1.xml",
        lambda b: b.replace(b"</row>", b'<c r="A1" t="n"><v>999</v></c></row>', 1),
    )
    with pytest.raises(ValueError, match="DUPLICATE_WORKSHEET_CELL"):
        spreadsheets.inventory(path)
    path = workbook(tmp_path)
    replace_part(
        path,
        "xl/_rels/workbook.xml.rels",
        lambda b: b.replace(b'Target="', b'TargetMode="External" Target="', 1),
    )
    with pytest.raises(ValueError, match="INVALID_WORKSHEET_RELATIONSHIP"):
        spreadsheets.inventory(path)


@pytest.mark.parametrize(
    "name", ["../escape.pdf", "/tmp/file.pdf", "C:/file.pdf", "a/../b.pdf", "a\\b.pdf", "a//b.pdf"]
)
def test_archive_unsafe_paths_rejected(tmp_path, name):
    path = tmp_path / "archive.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(name, b"payload")
    with pytest.raises(ValueError, match="UNSAFE_ARCHIVE_PATH"):
        archives.prepare(path, tmp_path / "out")
    assert not (tmp_path / "escape.pdf").exists()


def test_archive_duplicate_names_and_symlink_rejected(tmp_path):
    path = tmp_path / "archive.zip"
    with pytest.warns(UserWarning), zipfile.ZipFile(path, "w") as archive:
        archive.writestr("same.pdf", b"first")
        archive.writestr("same.pdf", b"second")
    with pytest.raises(ValueError, match="DUPLICATE_PACKAGE_MEMBER"):
        Package(path)
    with zipfile.ZipFile(path, "w") as archive:
        link = zipfile.ZipInfo("link.pdf")
        link.create_system = 3
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(link, b"../outside")
    with pytest.raises(ValueError, match="UNSAFE_ARCHIVE_MEMBER"):
        Package(path)


def test_archive_lists_nested_unsupported_and_failed_members(tmp_path):
    path = tmp_path / "archive.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("nested.zip", b"not expanded")
        archive.writestr("script.exe", b"not executed")
        archive.writestr("folder/damaged.pdf", b"invalid PDF")
    data = archives.extract(path, tmp_path / "out", Options())
    assert [m["status"] for m in data["members"]] == [
        "nested_archive_not_expanded",
        "unsupported",
        "failed",
    ]
    assert "error" in data["members"][-1]


def test_archive_content_and_member_limits(tmp_path, monkeypatch):
    from pdf_extractor import packages

    path = tmp_path / "archive.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("one.txt", b"12345")
        archive.writestr("two.txt", b"67890")
    monkeypatch.setattr(packages, "MAX_TOTAL_BYTES", 9)
    with pytest.raises(ValueError, match="PACKAGE_EXPANSION_LIMIT"):
        Package(path)


def test_corrupt_archive_member_does_not_hide_other_members_and_resume_checks_identity(tmp_path):
    path = tmp_path / "archive.zip"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("damaged.txt", b"12345")
        archive.writestr("document.pdf", b"retained bytes")
    path.write_bytes(path.read_bytes().replace(b"12345", b"xxxxx"))
    out = tmp_path / "out"
    manifest = archives.prepare(path, out)
    assert [m["status"] for m in manifest["members"]] == ["unreadable", "ready"]
    archives.resume_manifest(path, out)
    target = out / manifest["members"][1]["file"]
    target.write_bytes(b"altered")
    with pytest.raises(ValueError, match="ARCHIVE_MEMBER_CHANGED"):
        archives.resume_manifest(path, out)
    path.write_bytes(b"changed archive")
    with pytest.raises(ValueError, match="ARCHIVE_SOURCE_CHANGED"):
        archives.resume_manifest(path, out)


def test_image_wrapper_is_lossless_and_maps_two_tiff_frames(tmp_path):
    pytest.importorskip("img2pdf")
    source = tmp_path / "scan.tiff"
    first = Image.new("RGB", (40, 30), (0, 20, 240))
    second = Image.new("RGB", (30, 40), (255, 40, 0))
    first.save(source, save_all=True, append_images=[second], compression="tiff_deflate")
    output = tmp_path / "out"
    output.mkdir()
    pdf, manifest = scans.prepare(source, output)
    assert [f["frame"] for f in manifest["frames"]] == [1, 2]
    assert manifest["page_reference_kind"] == "image_frame_pdf_wrapper"
    reader = PdfReader(pdf)
    assert len(reader.pages) == 2
    for page, expected in zip(reader.pages, [first, second], strict=True):
        with Image.open(io.BytesIO(page.images[0].data)) as embedded:
            assert embedded.convert("RGB").tobytes() == expected.tobytes()
    assert (output / "scan/original.tiff").read_bytes() == source.read_bytes()


def test_image_frame_citation_and_archive_context_do_not_claim_cad_pages():
    result = Result(
        document_id="d",
        sha256="a" * 64,
        filename="scan.png",
        title="Scan",
        options={},
        container_provenance={"member": "scan.png"},
        source_derivation={
            "kind": "scan_image_pdf_wrapper",
            "rendition_sha256": "b" * 64,
            "page_reference_kind": "image_frame_pdf_wrapper",
        },
        blocks=[Block(id="b", kind="text", raw_text="Dose: 0.05", sources=[Source(page=1)])],
    )
    from pdf_extractor.models import Page

    result.pages = [Page(page=1, width=100, height=100, status="processed")]
    record = retrieval.build(result)[0]
    citation = record["citations"][0]
    assert citation["image_frame"] == 1 and "CAD" not in citation["display"]
    assert citation["container_provenance"] == {"member": "scan.png"}
    registry([record])


def test_document_level_loss_blocks_chunks_and_retrieval_consistently():
    from pdf_extractor.models import Finding

    result = Result(
        document_id="d",
        filename="form.doc",
        title="Form",
        sha256="a" * 64,
        options={},
        blocks=[
            Block(
                id="b",
                kind="text",
                raw_text="Retained body",
                sources=[Source(native_ref="anydoc:blocks/0")],
            )
        ],
        findings=[
            Finding(
                code="LEGACY_DOC_VISIBLE_CONTENT_UNVERIFIED",
                severity="error",
                message="Visible title missing",
            )
        ],
    )
    result.chunks = chunking.build(result, 3000)
    assert result.chunks and all(c.blocked_for_qa for c in result.chunks)
    assert all(r["blocked_for_qa"] for r in retrieval.build(result))


def test_word_form_merged_cells_emit_once_and_empty_rows_do_not_emit():
    source = Source(native_ref="anydoc:blocks/0/table/grid/0/0", coordinate_space="native_document")
    cell = Cell(
        id="c",
        row=0,
        col=0,
        col_span=4,
        raw_text="Title of Clinical investigation",
        sources=[source],
    )
    table = Table(
        id="t", page=None, num_rows=2, num_cols=4, geometry_method="native_office_ast", cells=[cell]
    )
    result = Result(
        document_id="d",
        filename="form.doc",
        title="Form",
        sha256="a" * 64,
        options={},
        blocks=[Block(id="t", kind="table", sources=[source])],
        table_fragments=[table],
    )
    result.tables, result.findings = tables.assemble([table], result.blocks, [])
    result.chunks = chunking.build(result, 3000)
    assert len(result.chunks) == 1
    records = retrieval.build(result)
    assert len(records) == 1 and records[0]["text"].count("Column ") == 1
    assert len(result.table_fragments[0].rows) == 2


def test_blank_form_retains_blocked_table_metadata():
    table = Table(
        id="t",
        page=None,
        num_rows=1,
        num_cols=1,
        cells=[
            Cell(
                id="c",
                row=0,
                col=0,
                raw_text="",
                sources=[Source(native_ref="anydoc:blocks/0/table/grid/0/0")],
            )
        ],
    )
    result = Result(
        document_id="d",
        filename="blank.docx",
        title="Blank form",
        sha256="a" * 64,
        options={},
        blocks=[Block(id="t", kind="table", sources=[Source(native_ref="anydoc:blocks/0")])],
        table_fragments=[table],
    )
    result.tables, result.findings = tables.assemble([table], result.blocks, [])
    records = retrieval.build(result)
    assert len(records) == 1 and records[0]["record_type"] == "table_metadata"
    assert records[0]["blocked_for_qa"] and records[0]["document_title"] == "Blank form"


def test_workbook_api_returns_native_cell_citations_and_registered_formats(tmp_path):
    import time

    from fastapi.testclient import TestClient

    from pdf_extractor.web import create_app

    path = workbook(tmp_path)
    with TestClient(create_app(tmp_path / "jobs")) as client:
        assert ".xlsx" in client.get("/api/health").json()["supported_upload_suffixes"]
        response = client.post(
            "/api/jobs",
            files={
                "file": (
                    "device.xlsx",
                    path.read_bytes(),
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                )
            },
        )
        assert response.status_code == 202
        identifier = response.json()["id"]
        for _ in range(100):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.05)
        assert job["status"] == "complete"
        result = client.get(f"/api/jobs/{identifier}/result").json()
        assert result["pages"] == []
        data = client.get(f"/api/jobs/{identifier}/download/retrieval.jsonl").text
        records = [json.loads(line) for line in data.splitlines()]
        assert any(c.get("worksheet_cell") == "B2" for r in records for c in r["citations"])


def test_barcode_ocr_bars_removed_only_for_the_same_printed_valid_gtin():
    from pdf_extractor.gtin import restore_barcode_labels

    key, barcode = "10705031135659", "(01)10705031135659"
    table = Table(
        id="t",
        page=1,
        num_rows=2,
        num_cols=2,
        cells=[
            Cell(id="key", row=1, col=0, raw_text=key),
            Cell(id="barcode", row=1, col=1, raw_text=barcode + " || IM |"),
        ],
    )
    values = [["UDI-DI", "UDI Barcode"], [key, barcode]]
    assert restore_barcode_labels(table, values) == ["barcode"]
    assert table.cells[1].raw_text == barcode
    assert table.parser_cells[1].raw_text.endswith(" || IM |")
    table.cells[1].raw_text = "(01)10705031135658 | IM"
    assert restore_barcode_labels(table, values) == []
    assert table.cells[1].raw_text == "(01)10705031135658 | IM"


def test_unsorted_distinct_gtin_grid_continuation_uses_geometry_not_parser_order():
    from pdf_extractor.models import Page
    from pdf_extractor.tables import _boundary

    keys = [
        "10705031135659",
        "10705031135666",
        "10705031200258",
        "10705031200272",
        "10705031200289",
        "10705031200296",
    ]
    first = Table(
        id="a",
        page=1,
        num_rows=4,
        num_cols=1,
        headers=["UDI-DI"],
        rows=[[v] for v in keys[:3]],
        bbox=(40, 100, 550, 780),
        section_id="s",
    )
    second = Table(
        id="b",
        page=2,
        num_rows=4,
        num_cols=1,
        headers=["UDI-DI"],
        rows=[[v] for v in keys[3:]],
        bbox=(40, 40, 550, 780),
        section_id="s",
    )
    blocks = [
        Block(id="a", kind="table", sources=[Source(page=1, bbox=first.bbox)]),
        Block(
            id="header-date",
            kind="text",
            raw_text="12/05/2026",
            sources=[Source(page=1, bbox=(450, 20, 550, 40))],
        ),
        Block(id="b", kind="table", sources=[Source(page=2, bbox=second.bbox)]),
    ]
    pages = {n: Page(page=n, width=612, height=792) for n in [1, 2]}
    assert _boundary(first, second, blocks, pages)
    second.rows[0] = [keys[0]]
    assert not _boundary(first, second, blocks, pages)
    second.rows[0] = [keys[3][:-1] + "9"]
    assert not _boundary(first, second, blocks, pages)


def test_scan_exif_rotation_and_invalid_frame_count(tmp_path):
    pytest.importorskip("img2pdf")
    source = tmp_path / "rotated.jpg"
    image = Image.new("RGB", (40, 20), "white")
    exif = Image.Exif()
    exif[274] = 6
    image.save(source, exif=exif)
    out = tmp_path / "out"
    out.mkdir()
    pdf, manifest = scans.prepare(source, out)
    assert manifest["frames"][0]["exif_orientation"] == 6
    page = PdfReader(pdf).pages[0]
    # The wrapper retains EXIF orientation in PDF rotation without JPEG re-encoding.
    assert page.rotation == 90 or float(page.mediabox.width) < float(page.mediabox.height)
    source = tmp_path / "too-many.tif"
    image = Image.new("1", (1, 1), 1)
    image.save(source, save_all=True, append_images=[image] * 200)
    with pytest.raises(ValueError, match="SCAN_FRAME_LIMIT"):
        scans.prepare(source, out)


def test_unsupported_workbook_schema_and_duplicate_sheet_names_cannot_conflict(tmp_path):
    path = workbook(tmp_path)
    replace_part(
        path,
        "xl/workbook.xml",
        lambda b: b.replace(
            b"http://schemas.openxmlformats.org/spreadsheetml/2006/main", b"urn:unknown:spreadsheet"
        ),
    )
    with pytest.raises(ValueError, match="UNSUPPORTED_WORKBOOK_SCHEMA"):
        spreadsheets.inventory(path)
    path = workbook(tmp_path)
    replace_part(
        path, "xl/workbook.xml", lambda b: b.replace(b'name="Hidden"', b'name="Valve\'s readings"')
    )
    with pytest.raises(ValueError, match="INVALID_WORKSHEET_NAMES"):
        spreadsheets.inventory(path)


def test_existing_public_word_uploads_through_zip_api(tmp_path):
    from fastapi.testclient import TestClient

    from pdf_extractor.web import create_app

    source = Path(__file__).resolve().parents[1] / "corpus/formats_public/device_reporting.docx"
    if not source.exists():
        pytest.skip("Public NHS document is fetched by the format benchmark")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("NHS/device.docx", source.read_bytes())
        archive.writestr("not-supported.xml", b"<data/>")
    import time

    with TestClient(create_app(tmp_path / "data")) as client:
        response = client.post(
            "/api/jobs", files={"file": ("batch.zip", buffer.getvalue(), "application/zip")}
        )
        assert response.status_code == 202
        identifier = response.json()["id"]
        for _ in range(100):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.05)
        assert job["status"] == "complete" and job["kind"] == "archive"
        manifest = client.get(f"/api/jobs/{identifier}/archive").json()
        member = manifest["members"][0]
        assert member["status"] == "complete"
        assert manifest["members"][1]["status"] == "unsupported"
        result = client.get(f"/api/jobs/{member['job_id']}/result").json()
        assert result["container_provenance"]["member"] == "NHS/device.docx"
        assert not result["pages"]
        assert (
            client.get(f"/api/jobs/{identifier}/download/archive_manifest.json").status_code == 200
        )
