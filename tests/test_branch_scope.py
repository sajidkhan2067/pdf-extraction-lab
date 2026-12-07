"""ZIP/Office entry points are independent of the drawing feature tree."""

import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from pdf_extractor.formats import DOCUMENT_SUFFIXES, UPLOAD_SUFFIXES
from pdf_extractor.models import Options, Result
from pdf_extractor.retrieval import build
from pdf_extractor.service import extract
from pdf_extractor.web import create_app


def test_imports_do_not_load_drawing_modules():
    command = "import sys; import pdf_extractor.service,pdf_extractor.web,pdf_extractor.cli; assert not any(n.startswith('pdf_extractor.cad') for n in sys.modules)"
    subprocess.run([sys.executable, "-c", command], check=True, capture_output=True)


@pytest.mark.parametrize("suffix", [".dwg", ".dxf", ".dws", ".dwt", ".dsw"])
def test_drawing_inputs_rejected_before_any_reader_runs(tmp_path, suffix):
    assert suffix not in UPLOAD_SUFFIXES and suffix not in DOCUMENT_SUFFIXES
    source = tmp_path / ("drawing" + suffix)
    source.write_bytes(b"no conversion should run")
    with pytest.raises(ValueError, match="UNSUPPORTED_FORMAT"):
        extract(source, tmp_path / "out", Options())
    with TestClient(create_app(tmp_path / "jobs")) as client:
        response = client.post("/api/jobs", files={"file": (source.name, source.read_bytes())})
        assert response.status_code == 400
        assert "cad" not in client.get("/api/health").json()


def test_other_branch_derivations_cannot_be_mislabelled_as_original_pdf():
    result = Result(
        document_id="d",
        filename="drawing.dwg",
        title="Drawing",
        sha256="a" * 64,
        options={},
        source_derivation={"kind": "cad_annotation_text_rendition"},
    )
    with pytest.raises(ValueError, match="UNSUPPORTED_SOURCE_DERIVATION"):
        build(result)
