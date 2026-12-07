"""Native project metadata preserves XML values without fetching referenced files."""

import hashlib
import json
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from lxml import etree

from pdf_extractor import exports, ipj, retrieval
from pdf_extractor.models import Options
from pdf_extractor.service import extract
from pdf_extractor.web import create_app

ROOT = Path(__file__).resolve().parents[1]


def project(tmp_path, encoding="utf-8"):
    root = etree.fromstring(
        b'<InventorProject schemarevid="99"><ProjectPaths><ProjectPath pathtype="Workspace"><PathName>Workspace</PathName><Path>..\\design</Path></ProjectPath></ProjectPaths><Custom><Dose>0.05</Dose><Dose>0.04</Dose><Empty/><Url>https://example.invalid/no-fetch</Url><File>file:///no-fetch</File><IncludedProject>other.ipj</IncludedProject></Custom></InventorProject>'
    )
    root.find("ProjectPaths/ProjectPath/PathName").text = "Prójèct বাংলা"
    path = tmp_path / "configuration.ipj"
    path.write_bytes(etree.tostring(root, encoding=encoding, xml_declaration=True))
    return path


@pytest.mark.parametrize("encoding", ["utf-8", "utf-16"])
def test_project_values_unicode_duplicates_and_empty_nodes_are_retained_without_network(
    tmp_path, monkeypatch, encoding
):
    import requests

    def forbidden(*args, **kwargs):
        raise AssertionError("Project references cannot request a network resource")

    monkeypatch.setattr(requests.Session, "request", forbidden)
    path = project(tmp_path, encoding)
    result = extract(path, tmp_path / "out", Options())
    data = json.loads((tmp_path / "out/ipj/project.json").read_text())
    assert (
        data["schema_revision"] == "99"
    )  # Unknown versions are metadata, not certified Inventor semantics.
    assert [e["text"] for e in data["entries"] if e["tag"] == "Dose"] == ["0.05", "0.04"]
    assert any(e["tag"] == "Empty" and e["text"] is None for e in data["entries"])
    assert data["project_paths"][0]["name"] == "Prójèct বাংলা"
    assert data["project_paths"][0]["path"] == "..\\design"
    assert data["project_paths"][0]["exists"] is None
    assert not data["referenced_files_loaded"]
    assert result.pages == [] and result.table_fragments == []
    assert all(c.blocked_for_qa for c in result.chunks)
    records = retrieval.build(result)
    assert records and all(r["blocked_for_qa"] for r in records)
    root = etree.fromstring(path.read_bytes())
    for record in records:
        assert record["physical_pages"] == []
        for citation in record["citations"]:
            assert citation["page_reference_kind"] == "native_inventor_project"
            assert citation["physical_page"] is None and citation["bbox"] is None
            assert len(root.getroottree().xpath(citation["native_ref"].removeprefix("ipj:"))) == 1
    with zipfile.ZipFile(tmp_path / "out/extraction.zip") as archive:
        assert archive.read("ipj/original.ipj") == path.read_bytes()
        assert "source.pdf" not in archive.namelist()
        assert "ipj_manifest.json" in archive.namelist()


@pytest.mark.parametrize(
    "payload,code",
    [
        (b"", "IPJ_INPUT_SIZE"),
        (b"%PDF-1.7", "IPJ_XML_INVALID"),
        (b"<InventorProject>", "IPJ_XML_INVALID"),
        (b"<OtherProject/>", "IPJ_ROOT_INVALID"),
        (
            b'<!DOCTYPE InventorProject [<!ENTITY x SYSTEM "file:///no-read">]><InventorProject>&x;</InventorProject>',
            "IPJ_XML_DTD",
        ),
    ],
)
def test_invalid_xml_and_entity_declarations_do_not_become_metadata(tmp_path, payload, code):
    path = tmp_path / "project.ipj"
    path.write_bytes(payload)
    with pytest.raises(ipj.ProjectError, match=code):
        ipj.read(path)


def test_project_depth_node_and_byte_limits_reject_instead_of_truncating(tmp_path, monkeypatch):
    path = project(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(ipj, "MAX_BYTES", 10)
        with pytest.raises(ipj.ProjectError, match="IPJ_INPUT_SIZE"):
            ipj.read(path)
    with monkeypatch.context() as patch:
        patch.setattr(ipj, "MAX_NODES", 2)
        with pytest.raises(ipj.ProjectError, match="IPJ_STRUCTURE_LIMIT"):
            ipj.read(path)
    with monkeypatch.context() as patch:
        patch.setattr(ipj, "MAX_DEPTH", 2)
        with pytest.raises(ipj.ProjectError, match="IPJ_STRUCTURE_LIMIT"):
            ipj.read(path)


def test_namespaces_custom_sections_and_repeated_path_values_stay_resolvable(tmp_path):
    path = tmp_path / "namespaced.ipj"
    path.write_text(
        '<InventorProject xmlns="urn:test-inventor"><ProjectPaths><ProjectPath pathtype="Library"><Path>A</Path><Path>B</Path></ProjectPath></ProjectPaths><Custom a="1">before<Child/><c:Extension xmlns:c="urn:custom">0.05</c:Extension>after</Custom></InventorProject>'
    )
    data = ipj.read(path)
    assert data["project_paths"][0]["path"] is None
    assert data["project_paths"][0]["ambiguous_fields"] == ["Path"]
    tree = etree.parse(str(path))
    for entry in data["entries"]:
        found = tree.xpath(entry["xpath"], namespaces=entry["namespaces"])
        assert len(found) == 1
        assert found[0].text == entry["text"] and found[0].tail == entry["tail"]


def test_page_options_failure_invalidates_previous_metadata_exports(tmp_path):
    source = project(tmp_path)
    extract(source, tmp_path / "out", Options())
    with pytest.raises(ipj.ProjectError, match="IPJ_NO_PAGINATION"):
        extract(source, tmp_path / "out", Options(pages=[1]))
    assert not (tmp_path / "out/document.json").exists()
    assert not (tmp_path / "out/extraction.zip").exists()


def test_changed_project_artifacts_cannot_be_reexported(tmp_path):
    result = extract(project(tmp_path), tmp_path / "out", Options())
    (tmp_path / "out/ipj/project.json").write_text("{}")
    with pytest.raises(ipj.ProjectError, match="IPJ_ARTIFACT_IDENTITY"):
        exports.write(result, tmp_path / "out")


def test_ipj_upload_api_returns_native_metadata_without_invented_pdf_pages(tmp_path):
    path = project(tmp_path)
    with TestClient(create_app(tmp_path / "jobs")) as client:
        response = client.post("/api/jobs", files={"file": ("project.IPJ", path.read_bytes())})
        assert response.status_code == 202
        identifier = response.json()["id"]
        for _ in range(200):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.02)
        assert job["status"] == "complete", job
        result = client.get(f"/api/jobs/{identifier}/result").json()
        assert result["pages"] == [] and result["source_derivation"]["kind"] == ipj.KIND
        assert client.get(f"/api/jobs/{identifier}/download/ipj_manifest.json").status_code == 200
        assert client.get(f"/api/jobs/{identifier}/download/source.pdf").status_code == 404


def test_original_public_ipj_files_are_hash_pinned_and_every_node_has_a_reference():
    sources = json.loads((ROOT / "benchmarks/ipj/sources.json").read_text())
    if any(not (ROOT / source["path"]).exists() for source in sources):
        pytest.skip("Fetch the pinned original public Inventor projects first")
    for source in sources:
        path = ROOT / source["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]
        data = ipj.read(path)
        tree = etree.parse(str(path))
        for entry in data["entries"]:
            nodes = tree.xpath(entry["xpath"])
            assert len(nodes) == 1 and nodes[0].text == entry["text"]
