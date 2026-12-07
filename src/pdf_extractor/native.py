"""Immutable Docling evidence and batch-safe references alongside derived views."""

import hashlib
import json
from pathlib import Path, PurePosixPath

from .models import NativeDocument


def document_key(data, pages):
    payload = json.dumps([data, pages], sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return "docling:" + hashlib.sha256(payload.encode()).hexdigest()[:32]


def retain(result, path, pages, output):
    result.schema_version = "2.3"
    data = json.loads(path.read_text())
    descriptor = NativeDocument(
        id=document_key(data, pages),
        artifact=path.relative_to(output).as_posix(),
        artifact_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        source_sha256=result.sha256,
        page_map=pages,
        native_schema=data.get("schema_name", "DoclingDocument"),
        native_version=data.get("version", ""),
    )
    if not any(d.id == descriptor.id for d in result.native_documents):
        result.native_documents.append(descriptor)


def artifact_path(root, name):
    relative = PurePosixPath(name)
    if relative.is_absolute() or ".." in relative.parts or "\\" in name:
        raise ValueError("Native artifact path must remain inside the extraction")
    path = root / Path(*relative.parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Native artifact path escapes the extraction")
    return path


def manifest(result, root):
    entries = []
    for document in result.native_documents:
        path = artifact_path(root, document.artifact)
        intact = (
            path.is_file()
            and hashlib.sha256(path.read_bytes()).hexdigest() == document.artifact_sha256
        )
        identity = (
            intact
            and document.source_sha256 == result.sha256
            and document.id
            == document_key(
                json.loads(path.read_text()),
                document.page_map,
            )
        )
        active = sorted(
            {
                s.page
                for b in result.blocks
                if b.active and not b.furniture
                for s in b.sources
                if s.native_document_id == document.id and s.page
            }
        )
        entries.append(
            {
                **document.model_dump(mode="json"),
                "artifact_verified": intact,
                "identity_verified": identity,
                "active_physical_pages": active,
            }
        )
    return {
        "schema_version": "native-evidence-1.0",
        "document_sha256": result.sha256,
        "source_derivation": result.source_derivation,
        "documents": entries,
        "notice": "Native parser documents are immutable evidence. Derived corrections and section/table links remain separate and unverified. For CAD and Visio, page maps refer to generated or converted PDF pages described by source_derivation. Original PDFs use physical PDF positions. Native Office and IPJ metadata use native references without PDF pages.",
    }
