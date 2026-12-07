"""Explicit identity for Visio imports and their converted PDF pages."""

from typing import Any, Literal

from pydantic import BaseModel, Field

SUFFIXES = frozenset({".vsd", ".vsdx"})
KIND = "visio_pdf_conversion"
MAX_BYTES = 100 * 1024 * 1024
MAX_PDF_BYTES = 256 * 1024 * 1024
MAX_PAGES = 1000


class VisioError(ValueError):
    """An unsupported or failed import must not look like a successful extraction."""


class Manifest(BaseModel):
    schema_version: str = "visio-conversion-1"
    kind: Literal["visio_pdf_conversion"] = KIND
    source_format: Literal["vsd", "vsdx"]
    source_sha256: str
    rendition_sha256: str
    converted_pages: int = Field(ge=1, le=MAX_PAGES)
    converter: dict[str, Any]
    original_page_mapping: str = "unverified"
    native_shape_mapping: str = "not_available"
    conversion_verified: Literal[False] = False
