"""Regressions discovered in actual published PDFs. Download the manifest first."""

import hashlib
import json
from pathlib import Path

import pytest

from pdf_extractor.layout import canonical
from pdf_extractor.models import Result
from pdf_extractor.quality import validate
from pdf_extractor.tables import assemble
from pdf_extractor.xfa import recover

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "results/medtech/sources.json"
SOURCES = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []


def document(key):
    entry = next(s for s in SOURCES if s["key"] == key)
    path = ROOT / "results/medtech/runs" / entry["sha256"][:16] / "document.json"
    if not path.exists():
        pytest.skip("Run the public corpus evaluation first")
    return Result.model_validate_json(path.read_text())


@pytest.mark.parametrize("source", SOURCES, ids=lambda s: s["id"])
def test_public_source_digest(source):
    path = ROOT / source["path"]
    if not path.exists():
        pytest.skip("Download the manifest's public corpus first")
    data = path.read_bytes()
    assert b"%PDF-" in data[:1024]
    assert hashlib.sha256(data).hexdigest() == source["sha256"]
    assert source["synthetic"] is False


def test_contents_entries_are_not_lost_as_headers():
    result = document("darco")
    table = next(t for t in result.table_fragments if t.page == 3)
    assert table.headers == ["Entry", "Page", "Title"]
    assert [[canonical(x) for x in row] for row in table.rows] == [
        ["Preface", "4", "Introduction"],
        ["", "4", "System Basics"],
        ["Chapter 1", "5-7", "Surgical Technique"],
    ]


def test_monitor_values_follow_merged_vector_cells():
    result = document("philips_config")
    table = next(t for t in result.table_fragments if t.page == 42)
    assert table.rows[0] == ["Arrhythmia", "x", "x", "On", "On", "Off", "Off", "Off", "Off", "On"]
    assert "MP2/X2 / Profile Adult" in table.headers[3]
    assert table.parser_cells


def test_missing_watermarked_table_is_visible_despite_native_token_recall():
    result = document("advanta")
    validate(result)
    assert any(
        f.code == "UNRESOLVED_TABLE_CAPTION" and "Table 5" in f.evidence["caption"]
        for f in result.findings
    )
    page = next(p for p in result.pages if p.page == 21)
    assert page.native_token_recall > 0.98


def test_public_udi_continuation_keeps_original_cell_pages():
    result = document("lisa_sscp")
    tables, _ = assemble(result.table_fragments, result.blocks, result.pages)
    joined = next(t for t in tables if len(t.fragment_ids) == 2 and "Basic UDI-DI" in t.headers)
    index = next(i for i, row in enumerate(joined.rows) if canonical(row[0]) == "BB-LISA-1-108")
    assert canonical(joined.rows[index][2]) == "376024863LISA106G5"
    cells = {c.id: c for f in result.table_fragments for c in f.cells}
    assert {s.page for cid in joined.row_cell_ids[index][2] for s in cells[cid].sources} == {5}
    assert all(j["verified"] is False for j in joined.joins)


def test_xfa_text_has_xml_sources_and_no_fabricated_page_coordinates(tmp_path):
    source = next((s for s in SOURCES if s["family"] == "electronic_submission_template"), None)
    if not source or not (ROOT / source["path"]).exists():
        pytest.skip("Download a public eSTAR form first")
    blocks, findings = recover(ROOT / source["path"], tmp_path)
    assert len(blocks) > 1000
    assert any("eSTAR" in b.raw_text for b in blocks)
    assert not any("iVBORw0KGgo" in b.raw_text for b in blocks)
    assert all(
        s.page is None and s.coordinate_space == "xfa_xml" for b in blocks for s in b.sources
    )
    assert any(f.code == "XFA_PARTIAL_NATIVE_RECOVERY" for f in findings)
