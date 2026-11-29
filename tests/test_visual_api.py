"""Exercise page-alternative decisions through the actual local HTTP API."""

import hashlib
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pdf_extractor import exports, vision
from pdf_extractor.models import Result, Source, VisualCandidate
from pdf_extractor.web import create_app

ROOT = Path(__file__).resolve().parents[1]


def test_visual_selection_api_and_invalid_header_boundary(tmp_path):
    sources = json.loads((ROOT / "results/medtech/sources.json").read_text())
    source = next(s for s in sources if s["id"] == "M004")
    path = ROOT / source["path"]
    if not path.exists():
        pytest.skip("Fetch the original public source manifest first")
    app = create_app(tmp_path)
    with TestClient(app) as client:
        health = client.get("/api/health").json()
        assert health["pdf_backend"] == "pdfium"
        assert health["office_backend"] == "anydoc"
        assert health["vision"]["adoption"] == "explicit_review"
        response = client.post(
            "/api/jobs",
            files={"file": ("original.pdf", path.read_bytes(), "application/pdf")},
            data={
                "options": json.dumps(
                    {
                        "engine": "native",
                        "pages": [4],
                        "verify_scans": False,
                        "page_number_ocr": False,
                    }
                )
            },
        )
        identifier = response.json()["id"]
        for _ in range(200):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.03)
        assert job["status"] == "complete"
        folder = app.state.store.directory(identifier)
        result = Result.model_validate_json((folder / "document.json").read_text())
        raw = json.loads((ROOT / "tests/fixtures/engines/darco_page4_paddle.json").read_text())
        blocks, tables = vision.adapt(raw, 4, 612, 792, "visual:p4")
        result.visual_candidates = [
            VisualCandidate(
                id="visual:p4",
                source=Source(page=4),
                blocks=blocks,
                tables=tables,
                raw_file="raw/test.json",
            )
        ]
        exports.write(result, folder)
        route = f"/api/jobs/{identifier}/alternatives/visual:p4"
        assert (
            client.post(
                route, json={"status": "accepted", "header_rows": {tables[0].id: 1}}
            ).status_code
            == 200
        )
        selected = client.get(f"/api/jobs/{identifier}/result").json()
        assert selected["visual_candidates"][0]["status"] == "accepted"
        assert ["6.5mm", "Long", "70mm-120mm"] in selected["tables"][0]["rows"]
        assert client.get(f"/api/jobs/{identifier}/page/4.png").status_code == 200
        saved = hashlib.sha256((folder / "document.json").read_bytes()).hexdigest()
        response = client.post(route, json={"status": "accepted", "header_rows": {tables[0].id: 6}})
        assert response.status_code == 400
        assert "merged cell" in response.json()["detail"]
        assert hashlib.sha256((folder / "document.json").read_bytes()).hexdigest() == saved
        assert client.post(route, json={"status": "rejected"}).status_code == 200
        assert client.get(f"/api/jobs/{identifier}/download/alternatives.json").status_code == 200
        assert (
            client.post(
                f"/api/jobs/{identifier}/alternatives/missing", json={"status": "accepted"}
            ).status_code
            == 404
        )
