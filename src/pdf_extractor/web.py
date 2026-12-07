"""Local FastAPI upload, review, source preview and export endpoints."""

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import cad, pdf_backend, visio, vision, visual_review
from .exports import atomic, write
from .models import Options, Result
from .pagination import resolve
from .service import extract
from .storage import JobStore


class Review(BaseModel):
    status: str
    note: str = ""


class AlternativeReview(BaseModel):
    status: Literal["pending", "accepted", "rejected"]
    note: str = ""
    header_rows: dict[str, int] | None = None


def create_app(data_dir=Path("data"), max_upload_mb=100):
    app = FastAPI(title="PDF Extraction Lab")
    store = JobStore(data_dir)
    pool = ThreadPoolExecutor(max_workers=1)
    review_lock = threading.RLock()
    static = Path(__file__).parent / "static"
    app.state.store = store
    for job in store.list():
        if job["status"] in {"running", "queued"}:
            store.update(
                job["id"],
                status="interrupted",
                message="Processing stopped; resume to reuse parser checkpoints.",
            )

    def directory(identifier):
        try:
            return store.directory(identifier)
        except FileNotFoundError as exc:
            raise HTTPException(404, "Job not found") from exc

    def process(identifier, path, options):
        job = store.read(identifier)
        store.update(identifier, status="running", message="Starting extraction")

        def progress(message, done, total):
            store.update(identifier, message=message, done=done, total=total)

        try:
            result = extract(
                path, store.directory(identifier), options, progress, filename=job["filename"]
            )
            store.update(
                identifier,
                status="complete",
                summary=result.summary,
                done=1,
                total=1,
                message="Complete. Results are unverified; inspect findings.",
            )
        except Exception as exc:
            store.update(
                identifier,
                status="failed",
                error=str(exc)[:1500],
                message="Extraction failed; the reason is shown below.",
            )

    @app.get("/api/health")
    def health():
        return {
            "status": "ok",
            "processing": "local",
            "scope": "single_user",
            "pdf_backend": "pdfium",
            "office_backend": "anydoc",
            "cad": cad.capability(),
            "visio": visio.capability(),
            "vision": vision.capability(),
        }

    @app.get("/api/jobs")
    def jobs():
        return store.list()

    @app.post("/api/jobs", status_code=202)
    async def upload(
        file: Annotated[UploadFile, File()], options: str = Form("{}"), password: str = Form("")
    ):
        filename = Path((file.filename or "document.pdf").replace("\\", "/")).name
        suffix = Path(filename).suffix.lower()
        if suffix not in {
            ".pdf",
            ".docx",
            ".doc",
            ".dwg",
            ".dxf",
            ".dws",
            ".dwt",
            ".dsw",
            ".vsd",
            ".vsdx",
            ".ipj",
        }:
            raise HTTPException(
                400,
                "Upload PDF, DOCX, DOC, DWG, DXF, VSD, VSDX or IPJ. Other drawing formats need an approved export.",
            )
        try:
            settings = Options.model_validate_json(options)
            settings.password = password or None
        except Exception as exc:
            raise HTTPException(400, "Invalid extraction options") from exc
        job = store.create(filename, settings.model_dump(mode="json"))
        path = store.directory(job["id"]) / ("upload" + suffix)
        size = 0
        with path.open("wb") as stream:
            while data := await file.read(1024 * 1024):
                size += len(data)
                if size > max_upload_mb * 1024 * 1024:
                    path.unlink(missing_ok=True)
                    store.update(job["id"], status="failed", error="Upload exceeds the size limit")
                    raise HTTPException(413, "Upload exceeds the configured size limit")
                stream.write(data)
        if not size:
            store.update(job["id"], status="failed", error="Empty upload")
            raise HTTPException(400, "The upload is empty")
        pool.submit(process, job["id"], path, settings)
        return job

    @app.get("/api/jobs/{identifier}")
    def job_detail(identifier: str):
        directory(identifier)
        return store.read(identifier)

    @app.post("/api/jobs/{identifier}/resume", status_code=202)
    def resume(identifier: str, password: str = Form("")):
        folder = directory(identifier)
        job = store.read(identifier)
        if job["status"] not in {"failed", "interrupted"}:
            raise HTTPException(409, "Only failed or interrupted jobs can be resumed")
        path = next(folder.glob("upload.*"), None)
        if path is None:
            raise HTTPException(409, "Original upload unavailable; upload the document again")
        options = Options(**job["options"], password=password or None)
        store.update(identifier, status="queued", error=None)
        pool.submit(process, identifier, path, options)
        return store.read(identifier)

    @app.get("/api/jobs/{identifier}/result")
    def result(identifier: str):
        with review_lock:
            path = directory(identifier) / "document.json"
            if not path.exists():
                raise HTTPException(409, "Extraction is not complete")
            review_path = path.parent / "review.json"
            if review_path.exists():
                payload = json.loads(path.read_text())
                reviews = json.loads(review_path.read_text())
                for finding in payload["findings"]:
                    saved = reviews.get(finding["id"])
                    if saved:
                        finding["review_note"] = saved["note"]
                        finding["status"] = saved["status"]
                return payload
            return FileResponse(path, media_type="application/json")

    @app.get("/api/jobs/{identifier}/pagination")
    def pagination(identifier: str):
        path = directory(identifier) / "pagination.json"
        if not path.exists():
            raise HTTPException(409, "Re-extract this document to create its page map")
        return FileResponse(path, media_type="application/json")

    @app.get("/api/jobs/{identifier}/resolve-page")
    def resolve_page(
        identifier: str,
        kind: Literal["physical_page", "physical_index", "pdf_label", "printed_label"],
        value: str,
    ):
        path = directory(identifier) / "document.json"
        if not path.exists():
            raise HTTPException(409, "Extraction is not complete")
        payload = Result.model_validate_json(path.read_text())
        try:
            return resolve(payload.pages, kind, value)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc

    @app.post("/api/jobs/{identifier}/findings/{finding_id}")
    def review(identifier: str, finding_id: str, body: Review):
        with review_lock:
            folder = directory(identifier)
            path = folder / "document.json"
            if not path.exists():
                raise HTTPException(409, "Extraction is not complete")
            if body.status not in {"open", "acknowledged", "confirmed_error", "false_positive"}:
                raise HTTPException(400, "Unknown review status")
            result = Result.model_validate_json(path.read_text())
            finding = next((f for f in result.findings if f.id == finding_id), None)
            if finding is None:
                raise HTTPException(404, "Finding not found")
            finding.status = body.status
            finding.review_note = body.note[:5000]
            review_path = folder / "review.json"
            reviews = json.loads(review_path.read_text()) if review_path.exists() else {}
            reviews[finding_id] = {"status": body.status, "note": body.note[:5000]}
            atomic(review_path, json.dumps(reviews, indent=2))
            write(result, folder)
            return {"saved": True, "finding_id": finding_id, "status": body.status}

    @app.get("/api/jobs/{identifier}/page/{page_number}.png")
    def page_image(identifier: str, page_number: int, element: str = "", finding: str = ""):
        folder = directory(identifier)
        path = folder / "source.pdf"
        if not path.exists():
            raise HTTPException(404, "No PDF preview for this native document")
        result = Result.model_validate_json((folder / "document.json").read_text())
        selected = set(element.split(","))
        sources = [s for b in result.blocks if b.id in selected for s in b.sources]
        sources += [
            s
            for t in result.table_fragments
            for c in t.cells
            if c.id in selected
            for s in c.sources
        ]
        sources += [s for f in result.findings if f.id == finding for s in f.sources]
        if not 1 <= page_number <= len(result.pages):
            raise HTTPException(404, "Page outside document")
        highlights = [s.bbox for s in sources if s.page == page_number and s.bbox]
        image = pdf_backend.render(path, page_number, dpi=110, highlights=highlights)
        return Response(pdf_backend.png_bytes(image), media_type="image/png")

    @app.post("/api/jobs/{identifier}/alternatives/{candidate_id}")
    def review_alternative(identifier: str, candidate_id: str, body: AlternativeReview):
        folder = directory(identifier)
        if store.read(identifier)["status"] != "complete":
            raise HTTPException(409, "Extraction must complete before selecting an alternative")
        with review_lock:
            try:
                result = visual_review.decide(
                    folder, candidate_id, body.status, body.note, body.header_rows
                )
            except KeyError as exc:
                raise HTTPException(404, "Alternative not found") from exc
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            store.update(identifier, summary=result.summary)
        return {"saved": True, "candidate_id": candidate_id, "status": body.status}

    @app.get("/api/jobs/{identifier}/download/{name}")
    def download(identifier: str, name: str):
        if name not in {
            "document.json",
            "document.md",
            "issues.json",
            "chunks.jsonl",
            "extraction.zip",
            "review.json",
            "pagination.json",
            "page_map.csv",
            "alternatives.json",
            "retrieval.jsonl",
            "retrieval_manifest.json",
            "citations.jsonl",
            "native_manifest.json",
            "source.pdf",
            "cad_manifest.json",
            "visio_manifest.json",
            "ipj_manifest.json",
        }:
            raise HTTPException(404, "Unknown export")
        path = directory(identifier) / name
        if not path.exists():
            raise HTTPException(404, "Export unavailable")
        return FileResponse(path, filename=name)

    @app.get("/api/jobs/{identifier}/images/{name}")
    def image(identifier: str, name: str):
        if not re.fullmatch(r"figure_\d{5}\.png", name):
            raise HTTPException(404, "Image not found")
        path = directory(identifier) / "images" / name
        if not path.exists():
            raise HTTPException(404, "Image not found")
        return FileResponse(path, media_type="image/png")

    app.mount("/", StaticFiles(directory=static, html=True), name="ui")
    return app
