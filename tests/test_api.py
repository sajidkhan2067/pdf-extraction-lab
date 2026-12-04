"""Exercise upload, extraction, source rendering and review with a public PDF."""

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pdf_extractor.web import create_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path))


def test_rejects_unsupported_and_empty_uploads(client):
    assert client.post("/api/jobs", files={"file": ("notes.txt", b"notes")}).status_code == 400
    assert client.post("/api/jobs", files={"file": ("empty.pdf", b"")}).status_code == 400


def test_rejects_invalid_paths_and_review_status(client):
    assert client.get("/api/jobs/not-a-job").status_code == 404
    assert client.get("/api/jobs/not-a-job/download/secrets").status_code == 404


def test_granite_upload_reports_unprepared_models_without_native_success(
    client, tmp_path, monkeypatch
):
    source = next(
        s
        for s in json.loads((ROOT / "results/medtech/sources.json").read_text())
        if s.get("key") == "pmcf_evaluation"
    )
    path = ROOT / source["path"]
    if not path.exists():
        pytest.skip("Download the original public MedTech source first")
    monkeypatch.setenv("PDF_LAB_GRANITE_MODELS_PATH", str(tmp_path / "no-models"))
    response = client.post(
        "/api/jobs",
        files={"file": ("original.pdf", path.read_bytes(), "application/pdf")},
        data={"options": json.dumps({"engine": "granite", "pages": [5]})},
    )
    assert response.status_code == 202
    for _ in range(100):
        job = client.get(f"/api/jobs/{response.json()['id']}").json()
        if job["status"] == "failed":
            break
        time.sleep(0.01)
    assert job["status"] == "failed"
    assert "GRANITE_MODEL_NOT_PREPARED" in job["error"]


def test_public_pdf_upload_preview_exports_and_saved_review(client):
    sources = json.loads((ROOT / "results/medtech/sources.json").read_text())
    source = next(s for s in sources if s["key"] == "pmcf_evaluation")
    path = ROOT / source["path"]
    if not path.exists():
        pytest.skip("Download the public MedTech corpus first")
    response = client.post(
        "/api/jobs",
        files={"file": ("Public_PM CF.pdf", path.read_bytes(), "application/pdf")},
        data={"options": json.dumps({"engine": "native", "pages": [5], "verify_scans": False})},
    )
    assert response.status_code == 202
    identifier = response.json()["id"]
    for _ in range(200):
        job = client.get(f"/api/jobs/{identifier}").json()
        if job["status"] in {"complete", "failed"}:
            break
        time.sleep(0.05)
    assert job["status"] == "complete", job
    result = client.get(f"/api/jobs/{identifier}/result").json()
    assert result["summary"]["pages_processed"] == 1
    assert result["summary"]["pages_excluded"] == 9
    assert {s["page"] for b in result["blocks"] for s in b["sources"] if s["page"]} == {5}
    assert client.get(f"/api/jobs/{identifier}/page/5.png").headers["content-type"] == "image/png"
    assert client.get(f"/api/jobs/{identifier}/page/500.png").status_code == 404
    for name in [
        "document.json",
        "document.md",
        "issues.json",
        "chunks.jsonl",
        "extraction.zip",
        "pagination.json",
        "page_map.csv",
        "citations.jsonl",
        "native_manifest.json",
    ]:
        assert client.get(f"/api/jobs/{identifier}/download/{name}").status_code == 200
    mapping = client.get(f"/api/jobs/{identifier}/pagination").json()
    assert len(mapping["pages"]) == 10
    lookup = client.get(
        f"/api/jobs/{identifier}/resolve-page", params={"kind": "physical_index", "value": "4"}
    )
    assert lookup.json()["matches"][0]["physical_page"] == 5
    assert (
        client.get(
            f"/api/jobs/{identifier}/resolve-page", params={"kind": "physical_page", "value": "0"}
        ).status_code
        == 400
    )
    assert (
        client.get(
            f"/api/jobs/{identifier}/resolve-page", params={"kind": "page", "value": "1"}
        ).status_code
        == 422
    )
    finding = result["findings"][0]
    saved = client.post(
        f"/api/jobs/{identifier}/findings/{finding['id']}",
        json={"status": "confirmed_error", "note": "Review status persistence check"},
    )
    assert saved.status_code == 200
    updated = client.get(f"/api/jobs/{identifier}/result").json()
    assert updated["findings"][0]["status"] == "confirmed_error"
    assert (
        client.get(f"/api/jobs/{identifier}/download/review.json").json()[finding["id"]]["note"]
        == "Review status persistence check"
    )
    assert client.post(f"/api/jobs/{identifier}/resume").status_code == 409
