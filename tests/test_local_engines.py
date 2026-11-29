"""Engine boundary regressions, using original public files and retained outputs.

No generated PDFs. Frozen model records test adapters, not end-to-end accuracy.
"""

import json
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pytest

from pdf_extractor import chunking, exports, layout, pdf_backend, preflight, tables, vision, workers
from pdf_extractor.models import Options, Result
from pdf_extractor.service import extract
from pdf_extractor.visual_review import decide

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/engines"
SOURCES = json.loads((ROOT / "results/medtech/sources.json").read_text())


def public_source(identifier):
    entry = next(s for s in SOURCES if s["id"] == identifier)
    path = ROOT / entry["path"]
    if not path.exists():
        pytest.skip("Fetch the public source manifest first")
    return path, entry


@pytest.mark.parametrize("identifier", ["M010", "M023", "M024"])
def test_crop_rotation_and_display_coordinates_on_original_pdf(identifier, tmp_path):
    path, _ = public_source(identifier)
    pages, _, _ = preflight.inspect(path, None, tmp_path / "source.pdf")
    with pdf_backend.open_pdf(path) as document:
        with closing(document[0]) as page:
            width, height = page.get_size()
            bitmap = page.render(scale=2)
            conv = bitmap.get_posconv(page)
            crop = page.get_bbox()
            for x, y in [(crop[0], crop[1]), (crop[2], crop[3])]:
                box = pdf_backend.display_box((x, y, x, y), crop, page.get_rotation())
                px, py = conv.to_bitmap(x, y)
                assert abs(box[0] - px / 2) < 1
                assert abs(box[1] - py / 2) < 1
            bitmap.close()
    assert (pages[0].width, pages[0].height) == (width, height)
    if identifier == "M010":
        assert pages[0].pdf_crop_box == (54, 90, 558, 702)
        assert (width, height) == (504, 612)
    else:
        assert pages[0].rotation in (90, 270)


def test_real_source_highlight_and_crop_are_non_destructive():
    path, _ = public_source("M004")
    box = (85, 260, 440, 480)
    original = pdf_backend.render(path, 4, dpi=72)
    marked = pdf_backend.render(path, 4, dpi=72, highlights=[box])
    assert not np.array_equal(np.asarray(original), np.asarray(marked))
    assert np.array_equal(np.asarray(original)[:200], np.asarray(marked)[:200])
    assert pdf_backend.render(path, 4, dpi=72, box=box).size == (355, 220)
    assert np.array_equal(np.asarray(original), np.asarray(pdf_backend.render(path, 4, dpi=72)))


@pytest.mark.parametrize("identifier,count", [("M027", 116), ("M033", 297)])
def test_public_form_fields_are_retained(identifier, count, tmp_path):
    path, _ = public_source(identifier)
    _, fields, _ = preflight.inspect(path, None, tmp_path / "source.pdf")
    assert len(fields) == count
    assert all(b.sources[0].page and b.sources[0].native_ref for b in fields)


def test_public_xfa_and_reader_recovery_are_explicit(tmp_path):
    from pdf_extractor import xfa

    path, _ = public_source("M044")
    _, _, findings = preflight.inspect(path, None, tmp_path / "source.pdf")
    assert {"XFA_FORM_REVIEW", "PDF_READER_RECOVERY"} <= {f.code for f in findings}
    blocks, findings = xfa.recover(tmp_path / "source.pdf", tmp_path)
    assert len(blocks) == 1726
    assert all(s.page is None and s.native_ref for b in blocks for s in b.sources)
    assert any(f.code == "XFA_PARTIAL_NATIVE_RECOVERY" for f in findings)


@pytest.mark.parametrize(
    "filename,headings,tables_min",
    [
        ("hc_ita.docx", 7, 13),
        ("clinical_evaluation.docx", 45, 10),
        ("serious_breach.doc", 0, 3),
        ("device_reporting.docx", 0, 1),
    ],
)
def test_real_public_office_documents(filename, headings, tables_min, tmp_path):
    path = ROOT / "corpus/office_public" / filename
    if not path.exists():
        pytest.skip("Fetch results/office_sources.json with the Office downloader")
    result = extract(path, tmp_path, Options(page_number_ocr=False))
    assert len(result.table_fragments) >= tables_min
    assert sum(b.kind == "section_header" for b in result.blocks) == headings
    assert all(
        s.page is None and s.coordinate_space == "native_document"
        for b in result.blocks
        for s in b.sources
    )
    assert (tmp_path / "raw/anydoc.json").is_file()
    if filename == "hc_ita.docx":
        assert result.title.startswith("Application for New Investigational")
        assert any(c.col_span == 5 for t in result.table_fragments for c in t.cells)
        assert any(b.attributes.get("image_file") for b in result.blocks)
    with ZipFile(tmp_path / "extraction.zip") as archive:
        assert "raw/anydoc.json" in archive.namelist()


def test_model_table_adapter_preserves_darco_subrows_and_honest_provenance():
    data = json.loads((FIXTURES / "darco_page4_paddle.json").read_text())
    _, fragments = vision.adapt(data, 4, 612, 792, "visual:p4")
    table = fragments[0]
    assert ["6.5mm", "Long", "70mm-120mm"] in table.rows
    assert ["7.5mm", "Short", "35mm-120mm"] in table.rows
    assert any(c.row_span == 2 for c in table.cells)
    assert all(c.sources[0].bbox == table.bbox for c in table.cells)
    assert table.geometry_method == "paddle_table_region_only"


def test_model_table_adapter_preserves_advanta_blank_dashes_and_spans():
    data = json.loads((FIXTURES / "advanta_page21_paddle.json").read_text())
    _, fragments = vision.adapt(data, 21, 612, 792, "visual:p21")
    assert len(fragments) == 2
    table = fragments[1]
    assert table.num_cols == 4
    assert any(c.col_span == 3 for c in table.cells)
    assert ["Total", "24.0", "24.0", "48.0"] in table.rows
    assert any(row[1:] == ["—", "2.4", "—"] for row in table.rows)


@pytest.mark.parametrize(
    "content",
    [
        "<table><tr><td>truncated",
        '<table><tr><td rowspan="999999">bad</td></tr></table>',
        '<table><tr><td rowspan="3">absent rows</td></tr></table>',
    ],
)
def test_incomplete_or_oversized_model_tables_fail_explicitly(content):
    data = {
        "width": 100,
        "height": 100,
        "parsing_res_list": [
            {"block_label": "table", "block_bbox": [0, 0, 100, 100], "block_content": content},
        ],
    }
    with pytest.raises(ValueError):
        vision.adapt(data, 1, 612, 792, "candidate")


def test_local_worker_timeout_retains_log_and_stops_process(tmp_path):
    log = tmp_path / "worker.log"
    with pytest.raises(subprocess.TimeoutExpired):
        workers.run(
            [sys.executable, "-u", "-c", 'import time; print("started"); time.sleep(30)'],
            log,
            timeout=0.3,
        )
    assert log.read_text().strip() == "started"
    assert workers.local_environment()["ORT_DISABLE_TELEMETRY"] == "1"


def test_selected_page_header_noise_does_not_break_real_continuation():
    result = Result.model_validate_json((FIXTURES / "lisa_continuation_subset.json").read_text())
    result.blocks, _ = layout.order_blocks(result.blocks, result.pages)
    layout.assemble_sections(result.blocks, result.title, {4, 5})
    logical, _ = tables.assemble(result.table_fragments, result.blocks, result.pages)
    joined = next(t for t in logical if len(t.fragment_ids) == 2)
    assert ["BB-LISA-1-108", "Spacer Size 8", "376024863LISA106G5"] in joined.rows
    cells = {c.id: c for t in result.table_fragments for c in t.cells}
    row = joined.rows.index(["BB-LISA-1-108", "Spacer Size 8", "376024863LISA106G5"])
    assert all(cells[ref].sources[0].page == 5 for col in joined.row_cell_ids[row] for ref in col)
    assert joined.joins[0]["verified"] is False


def test_review_selection_is_reversible_and_preserves_status_marks(tmp_path):
    from pdf_extractor.models import Source, VisualCandidate

    path, _ = public_source("M005")
    result = extract(
        path,
        tmp_path,
        Options(engine="native", pages=[21], verify_scans=False, page_number_ocr=False),
    )
    original = (tmp_path / "raw/primary_input.json").read_bytes()
    data = json.loads((FIXTURES / "advanta_page21_paddle.json").read_text())
    blocks, fragments = vision.adapt(data, 21, 612, 792, "visual:p21")
    result.visual_candidates = [
        VisualCandidate(
            id="visual:p21",
            source=Source(page=21),
            blocks=blocks,
            tables=fragments,
            raw_file="raw/test_candidate.json",
        )
    ]
    assert all(c.id not in {b.id for b in result.blocks} for c in blocks)
    exports.write(result, tmp_path)
    selected = decide(
        tmp_path, "visual:p21", "accepted", "Checked original source", {fragments[1].id: 2}
    )
    assert len(selected.table_fragments) == 2
    assert ["Total", "24.0", "24.0", "48.0"] in selected.tables[1].rows
    assert any(b.kind == "document_status" and b.raw_text == "REVOKED" for b in selected.blocks)
    assert any(
        c.blocked_for_qa and c.context.get("observed_status_marks") == "REVOKED"
        for c in selected.chunks
    )
    restored = decide(tmp_path, "visual:p21", "rejected")
    assert restored.table_fragments == result.table_fragments
    assert (tmp_path / "raw/primary_input.json").read_bytes() == original
    assert (tmp_path / "visual_review.jsonl").is_file()


def test_unavailable_vision_preserves_primary_and_reports_failure(monkeypatch, tmp_path):
    from pdf_extractor.models import Block, Finding, Page, Source

    result = Result(
        document_id="sample",
        filename="source.pdf",
        title="Source",
        sha256="a" * 64,
        options={},
        pages=[Page(page=1, width=612, height=792, status="processed")],
        blocks=[
            Block(
                id="original", kind="text", raw_text="Original value 25", sources=[Source(page=1)]
            )
        ],
        findings=[
            Finding(code="EMPTY_EXTRACTION", message="Test trigger", sources=[Source(page=1)])
        ],
    )
    monkeypatch.setattr(vision, "capability", lambda: {"configured": False})
    vision.collect(
        result,
        tmp_path / "not_opened.pdf",
        tmp_path,
        Options(vision_fallback=True),
        lambda *args: None,
    )
    assert result.blocks[0].raw_text == "Original value 25"
    assert result.visual_candidates == []
    assert result.findings[-1].code == "VISUAL_FALLBACK_UNAVAILABLE"


def test_wrong_visual_number_is_flagged_and_blocked_for_qa():
    from pdf_extractor import quality
    from pdf_extractor.models import Block, Page, Source

    result = Result(
        document_id="sample",
        filename="source.pdf",
        title="Source",
        sha256="a" * 64,
        options={},
        pages=[
            Page(
                page=1,
                width=612,
                height=792,
                native_text="Volume: 25",
                engine="paddleocr_vl_reviewed_selection",
                status="processed",
            )
        ],
        blocks=[Block(id="value", kind="text", raw_text="Volume: 26", sources=[Source(page=1)])],
    )
    quality.validate(result)
    finding = next(f for f in result.findings if f.code == "VISUAL_NATIVE_NUMERIC_DISAGREEMENT")
    assert finding.evidence == {"native_only": ["25"], "visual_only": ["26"]}
    assert chunking.build(result, 3000)[0].blocked_for_qa is True


def test_model_checksum_changes_when_model_content_changes(tmp_path):
    config = tmp_path / "config.json"
    config.write_text('{"revision":1}')
    first = vision.model_identity(tmp_path)
    config.write_text('{"revision":123}')
    assert first["sha256"] != vision.model_identity(tmp_path)["sha256"]


def test_production_modules_do_not_import_pymupdf():
    import ast
    import tomllib

    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert not any(
        "pymupdf" in dependency.lower() for dependency in metadata["project"]["dependencies"]
    )
    for path in (ROOT / "src/pdf_extractor").glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text())):
            imported = (
                [n.name for n in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
                if isinstance(node, ast.ImportFrom)
                else []
            )
            assert not {"fitz", "pymupdf"}.intersection(imported), path.name
