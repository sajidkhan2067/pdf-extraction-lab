"""Check variable-length uploads using original public PDFs, without generated files.

Native mode validates page accounting and available text, not semantic layout.
"""

import json
from pathlib import Path

import pytest

from pdf_extractor.models import Options
from pdf_extractor.service import extract

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "results/medtech/sources.json"
SOURCES = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []


@pytest.mark.parametrize("source_id", ["M022", "M024", "M017"])
def test_unspecified_pages_preserve_every_public_source_page(source_id, tmp_path):
    source = next((s for s in SOURCES if s["id"] == source_id), None)
    if source is None or not (ROOT / source["path"]).exists():
        pytest.skip("Fetch the original public corpus manifest first")

    result = extract(
        ROOT / source["path"],
        tmp_path / "extracted",
        Options(engine="native", verify_scans=False, page_number_ocr=False, batch_pages=2),
    )

    assert len(result.pages) == source["pages"]
    assert [page.page for page in result.pages] == list(range(1, source["pages"] + 1))
    assert all(page.status in {"processed", "blank"} for page in result.pages)
    assert all(page.engine == "native" for page in result.pages)

    # Every nonempty native page must still be represented in the extracted blocks.
    for page in result.pages:
        if page.native_text.strip():
            text = " ".join(
                block.raw_text
                for block in result.blocks
                if any(ref.page == page.page for ref in block.sources)
            )
            assert text.strip(), f"Native source text lost on page {page.page}"
    assert (tmp_path / "extracted/document.json").is_file()
