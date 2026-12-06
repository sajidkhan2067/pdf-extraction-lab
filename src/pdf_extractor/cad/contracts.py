"""Native CAD annotations and explicit generated-PDF provenance."""

from typing import Any

from pydantic import BaseModel, Field

VERSION = "cad-text-3"
SUFFIXES = frozenset({".dwg", ".dxf", ".dws", ".dwt", ".dsw"})
MAX_BYTES = 100 * 1024 * 1024
MAX_ENTITIES = 100_000
MAX_ANNOTATIONS = 20_000
MAX_CHARACTERS = 10_000_000
MAX_PAGES = 1000


class CadError(ValueError):
    """A conversion failure must not be presented as an extracted document."""


class Annotation(BaseModel):
    id: str
    layout: str
    entity_type: str
    handles: list[str]
    layer: str
    raw_text: str
    text: str
    text_derivation: dict[str, Any] = Field(default_factory=dict)
    order_derivation: dict[str, Any] = Field(default_factory=dict)
    tag: str = ""
    insert: list[float] = Field(default_factory=list)
    extrusion: list[float] = Field(default_factory=list)
    bounds: list[float] = Field(default_factory=list)
    viewport: dict[str, Any] = Field(default_factory=dict)
    height: float | None = None
    rotation: float | None = None
    visible: bool = True
    pieces: list[dict[str, Any]] = Field(default_factory=list)


class Issue(BaseModel):
    code: str
    severity: str = "error"
    message: str
    layout: str | None = None
    handles: list[str] = Field(default_factory=list)
    annotation_ids: list[str] = Field(default_factory=list)


class Manifest(BaseModel):
    schema_version: str = VERSION
    rendition_kind: str = "cad_annotation_text_rendition"
    source_sha256: str
    source_format: str
    dxf_sha256: str = ""
    dxf_version: str = ""
    source_encoding: str = ""
    pdf_sha256: str = ""
    font_sha256: str = ""
    converter: dict[str, Any] = Field(default_factory=dict)
    layouts: list[dict[str, Any]] = Field(default_factory=list)
    viewports: list[dict[str, Any]] = Field(default_factory=list)
    grid_rules: list[dict[str, Any]] = Field(default_factory=list)
    grids: list[dict[str, Any]] = Field(default_factory=list)
    annotations: list[Annotation] = Field(default_factory=list)
    issues: list[Issue] = Field(default_factory=list)
    counters: dict[str, int] = Field(default_factory=dict)
