"""Printed-number regressions with original public documents and source checks."""

import json
from pathlib import Path

import pytest

from pdf_extractor import page_labels, pagination
from pdf_extractor.models import Options, Result
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[1]
GOLD = json.loads((ROOT / "tests/pagination_gold.json").read_text())
SOURCES = json.loads((ROOT / "results/medtech/sources.json").read_text())


@pytest.mark.parametrize("source_id", sorted({g["source_id"] for g in GOLD}))
def test_printed_numbers_against_rendered_public_source_checks(source_id, tmp_path):
    source = next(s for s in SOURCES if s["id"] == source_id)
    original = ROOT / source["path"]
    saved = ROOT / "results/medtech/runs" / source["sha256"][:16] / "document.json"
    if not original.exists() or not saved.exists():
        pytest.skip("Fetch and evaluate the original public corpus first")
    result = Result.model_validate_json(saved.read_text())
    labels, findings = page_labels.read(original, len(result.pages))
    assert not findings
    for p, label in zip(result.pages, labels, strict=True):
        p.label = label
    options = Options(page_number_ocr=source_id in {"M023", "M024"})
    pagination.analyze(
        result,
        original,
        tmp_path,
        {p.page for p in result.pages},
        options,
        lambda message, done, total: None,
    )
    for case in [g for g in GOLD if g["source_id"] == source_id]:
        actual = pagination.citation(result.pages[case["physical_page"] - 1])
        assert actual.printed_label == case["printed_label"], case["evidence"]
        assert actual.pdf_label == case["pdf_label"]
        assert actual.physical_page == case["physical_page"]
        assert actual.physical_index == case["physical_page"] - 1
        assert actual.printed_status == "observed"


def test_public_full_service_exports_page_labels_and_cell_citations(tmp_path):
    source = next(s for s in SOURCES if s["id"] == "M025")
    original = ROOT / source["path"]
    if not original.exists():
        pytest.skip("Fetch the public source manifest first")
    result = extract(
        original, tmp_path, Options(engine="native", verify_scans=False, page_number_ocr=False)
    )
    assert [p.numbering.selected.label for p in result.pages] == ["1", "2", "3", "4"]
    assert all(p.numbering.pdf_label_agrees is True for p in result.pages)
    assert (tmp_path / "page_map.csv").is_file()
    assert all(
        ref.printed_label == str(ref.physical_page)
        for c in result.chunks
        for ref in c.page_references
    )
