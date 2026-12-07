"""The CAD branch exposes its drawing adapters without ZIP batch ingestion."""

import importlib.util
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from pdf_extractor.models import Options, Result
from pdf_extractor.retrieval import build
from pdf_extractor.service import extract
from pdf_extractor.web import create_app


def test_cad_modules_present_and_zip_adapter_not_packaged():
    assert importlib.util.find_spec("pdf_extractor.cad") is not None
    assert importlib.util.find_spec("pdf_extractor.archives") is None
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import pdf_extractor.service,pdf_extractor.web; assert 'pdf_extractor.archives' not in sys.modules",
        ],
        check=True,
        capture_output=True,
    )


def test_zip_upload_rejected_without_processing_archive_members(tmp_path):
    source = tmp_path / "batch.zip"
    source.write_bytes(b"no archive processing should run")
    with pytest.raises(ValueError, match="UNSUPPORTED_FORMAT"):
        extract(source, tmp_path / "out", Options())
    with TestClient(create_app(tmp_path / "jobs")) as client:
        response = client.post("/api/jobs", files={"file": (source.name, source.read_bytes())})
        assert response.status_code == 400
        assert "cad" in client.get("/api/health").json()


def test_derivations_owned_by_the_zip_branch_cannot_be_mislabelled_as_original_pages():
    result = Result(
        document_id="d",
        filename="scan.tiff",
        title="Scan",
        sha256="a" * 64,
        options={},
        source_derivation={"kind": "scan_image_pdf_wrapper"},
    )
    with pytest.raises(ValueError, match="UNSUPPORTED_SOURCE_DERIVATION"):
        build(result)
