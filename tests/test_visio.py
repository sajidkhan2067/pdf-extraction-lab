"""Visio container, failure, original identity and converted-citation regressions."""

import hashlib
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pdf_extractor import exports, retrieval, visio
from pdf_extractor.models import Options
from pdf_extractor.service import extract
from pdf_extractor.visio.contracts import VisioError
from pdf_extractor.visio.inputs import identify
from pdf_extractor.web import create_app

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "corpus/visio_public/Visio11TextFieldsWithUnits.vsd"
MULTIPAGE = ROOT / "corpus/visio_public/aspose_pages.vsdx"


def package(tmp_path, extra=None, content_type="application/vnd.ms-visio.drawing.main+xml"):
    path = tmp_path / "drawing.vsdx"
    parts = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Override PartName="/visio/document.xml" ContentType="'
        + content_type
        + '"/></Types>',
        "visio/document.xml": "<VisioDocument/>",
        "visio/pages/pages.xml": "<Pages/>",
        **(extra or {}),
    }
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in parts.items():
            archive.writestr(name, value)
    return path


@pytest.mark.parametrize("payload", [b"", b"%PDF-1.7", b"PK\x03\x04", b"plain text"])
def test_a_vsd_extension_does_not_make_an_arbitrary_file_a_drawing(tmp_path, payload):
    path = tmp_path / "drawing.vsd"
    path.write_bytes(payload)
    with pytest.raises(VisioError, match="VISIO_(INPUT_SIZE|CONTAINER_INVALID)"):
        identify(path)


@pytest.mark.parametrize("name", ["../bad.xml", "/absolute.xml", "a\\b.xml", "a//b.xml"])
def test_unsafe_visio_package_parts_are_rejected_before_conversion(tmp_path, name):
    with pytest.raises(VisioError, match="VISIO_PACKAGE_PATH"):
        identify(package(tmp_path, {name: "<x/>"}))


def test_unsupported_macro_package_and_duplicate_parts_are_rejected(tmp_path):
    path = package(tmp_path, content_type="application/vnd.ms-visio.drawing.macroEnabled.main+xml")
    with pytest.raises(VisioError, match="VISIO_CONTENT_TYPE"):
        identify(path)
    path = package(tmp_path)
    with pytest.warns(UserWarning), zipfile.ZipFile(path, "a") as archive:
        archive.writestr("visio/document.xml", "<duplicate/>")
    with pytest.raises(VisioError, match="VISIO_PACKAGE_DUPLICATE"):
        identify(path)


def test_word_package_renamed_to_vsdx_is_not_accepted(tmp_path):
    path = tmp_path / "word.vsdx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", "<document/>")
    with pytest.raises(VisioError, match="VISIO_CONTAINER_INVALID"):
        identify(path)


def test_missing_converter_invalidates_previous_success(tmp_path, monkeypatch):
    source = package(tmp_path)
    output = tmp_path / "out"
    (output / "visio").mkdir(parents=True)
    for path in [
        output / "document.json",
        output / "extraction.zip",
        output / "source.pdf",
        output / "visio/manifest.json",
        output / "visio/rendition.pdf",
    ]:
        path.write_bytes(b"stale")
    monkeypatch.setattr(visio, "executable", lambda: None)
    with pytest.raises(VisioError, match="VISIO_CONVERTER_REQUIRED"):
        visio.prepare(source, output, Options())
    assert not (output / "document.json").exists()
    assert not (output / "source.pdf").exists()
    assert not (output / "extraction.zip").exists()
    assert not (output / "visio/manifest.json").exists()
    assert not (output / "visio/rendition.pdf").exists()


@pytest.mark.parametrize("failure", ["timeout", "empty"])
def test_converter_failure_cannot_reuse_a_pdf_or_profile(tmp_path, monkeypatch, failure):
    source = package(tmp_path)
    monkeypatch.setattr(visio, "executable", lambda: Path(sys.executable))
    profiles = []

    def worker(command, log, timeout, env):
        assert timeout == 15
        assert command[1:3] == ["-m", "pdf_extractor.visio.worker"]
        profile = Path(command[6])
        profiles.append(profile)
        assert "DisableMacrosExecution" in (profile / "user/registrymodifications.xcu").read_text()
        if failure == "timeout":
            raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(visio.workers, "run", worker)
    code = "VISIO_CONVERSION_TIMEOUT" if failure == "timeout" else "VISIO_CONVERSION_EMPTY"
    for _ in range(2):
        with pytest.raises(VisioError, match=code):
            visio.prepare(source, tmp_path / "out", Options(visio_timeout_seconds=15))
    assert len(set(profiles)) == 2 and all(not p.exists() for p in profiles)
    assert not (tmp_path / "out/visio/manifest.json").exists()


def test_cad_layout_names_are_not_interpreted_as_visio_pages(tmp_path):
    with pytest.raises(VisioError, match="VISIO_LAYOUT_SELECTION"):
        visio.prepare(package(tmp_path), tmp_path / "out", Options(cad_layouts=["Model"]))


def test_pinned_public_visio_sources_have_not_been_replaced():
    sources = json.loads((ROOT / "benchmarks/visio/sources.json").read_text())
    if any(not (ROOT / s["path"]).exists() for s in sources):
        pytest.skip("Fetch the pinned public Visio corpus first")
    for source in sources:
        assert hashlib.sha256((ROOT / source["path"]).read_bytes()).hexdigest() == source["sha256"]


@pytest.mark.skipif(
    not PUBLIC.exists() or visio.executable() is None,
    reason="Public VSD and LibreOffice Draw required",
)
def test_public_vsd_api_preserves_values_source_bytes_and_converted_page_identity(tmp_path):
    with TestClient(create_app(tmp_path / "jobs")) as client:
        health = client.get("/api/health").json()
        assert health["visio"]["converter_available"]
        response = client.post(
            "/api/jobs",
            files={"file": ("drawing.VSD", PUBLIC.read_bytes())},
            data={"options": json.dumps({"engine": "native", "verify_scans": False})},
        )
        assert response.status_code == 202
        identifier = response.json()["id"]
        for _ in range(600):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.05)
        assert job["status"] == "complete", job
        data = client.get(f"/api/jobs/{identifier}/result").json()
        assert data["source_derivation"]["kind"] == "visio_pdf_conversion"
        assert all(c["blocked_for_qa"] for c in data["chunks"])
        records = [
            json.loads(line)
            for line in client.get(
                f"/api/jobs/{identifier}/download/retrieval.jsonl"
            ).text.splitlines()
        ]
        assert records and all(r["blocked_for_qa"] for r in records)
        assert any("0 deg 0 min 1 sec" in r["text"] for r in records)
        for record in records:
            for citation in record["citations"]:
                assert citation["page_reference_kind"] == "converted_visio_pdf"
                assert citation["original_visio_page"] is None
                assert "cad_layout" not in citation
                assert citation["display"] == "Converted Visio PDF page 1"
        assert client.get(f"/api/jobs/{identifier}/download/visio_manifest.json").status_code == 200
        assert client.get(f"/api/jobs/{identifier}/download/cad_manifest.json").status_code == 404


@pytest.mark.skipif(
    not PUBLIC.exists() or visio.executable() is None,
    reason="Public VSD and LibreOffice Draw required",
)
def test_visio_export_rejects_original_or_pdf_tampering(tmp_path):
    result = extract(PUBLIC, tmp_path / "out", Options(engine="native", verify_scans=False))
    assert retrieval.build(result)
    original = tmp_path / "out/visio/original.vsd"
    original.write_bytes(original.read_bytes() + b"changed")
    with pytest.raises(VisioError, match="VISIO_ARTIFACT_IDENTITY"):
        exports.write(result, tmp_path / "out")


@pytest.mark.skipif(
    not MULTIPAGE.exists() or visio.executable() is None,
    reason="Public multi-page VSDX and LibreOffice Draw required",
)
def test_selected_converted_page_keeps_its_pdf_index_without_claiming_a_visio_page(tmp_path):
    result = extract(
        MULTIPAGE, tmp_path / "out", Options(engine="native", pages=[2], verify_scans=False)
    )
    assert len(result.pages) >= 2 and result.pages[0].status == "excluded"
    assert result.pages[1].status == "processed"
    records = retrieval.build(result)
    assert records and all(r["physical_pages"] == [2] for r in records)
    assert all(r["coverage_scope"] == "selected_pages" for r in records)
    for record in records:
        for citation in record["citations"]:
            assert citation["physical_page"] == 2
            assert citation["original_visio_page"] is None
            assert citation["display"] == "Converted Visio PDF page 2"
