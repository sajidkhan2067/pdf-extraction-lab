"""Typed canonical contracts. Source evidence survives derived assembly."""

from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field, model_validator


class Options(BaseModel):
    engine: Literal["docling", "granite", "native"] = "docling"
    granite_model: Literal["500m", "2b"] = "500m"
    granite_device: Literal["cpu", "cuda"] = "cpu"
    granite_fine_route: bool = True
    granite_max_new_tokens: int = Field(default=16384, ge=256, le=32768)
    office_engine: Literal["anydoc", "docling"] = "anydoc"
    formula_enrichment: bool = False
    vision_fallback: bool = False
    vision_max_pages: int = Field(default=2, ge=1, le=10)
    vision_timeout_seconds: float = Field(default=600, ge=30, le=3600)
    vision_max_new_tokens: int = Field(default=8192, ge=512, le=16384)
    pages: list[int] | None = None
    batch_pages: int = Field(default=8, ge=1, le=40)
    batch_timeout_seconds: float = Field(default=600, ge=30, le=3600)
    threads: int = Field(default=2, ge=1, le=16)
    ocr_languages: list[str] = Field(default_factory=lambda: ["eng"])
    verify_scans: bool = True
    detect_printed_pages: bool = True
    page_number_ocr: bool = True
    page_number_margin: float = Field(default=0.13, ge=0.03, le=0.25)
    chunk_chars: int = Field(default=3000, ge=256, le=16000)
    password: str | None = Field(default=None, exclude=True, repr=False)

    @model_validator(mode="before")
    @classmethod
    def granite_batch_defaults(cls, value):
        if isinstance(value, dict) and value.get("engine") == "granite":
            return {"batch_pages": 1, "batch_timeout_seconds": 1200, **value}
        return value


class Source(BaseModel):
    page: int | None = Field(default=None, ge=1, description="One-based physical PDF page")
    bbox: tuple[float, float, float, float] | None = None
    native_ref: str | None = None
    native_document_id: str | None = None
    native_charspan: tuple[int, int] | None = Field(
        default=None,
        description="Parser-provided native-item span, not an offset in corrected output text",
    )
    coordinate_space: str = "display_page_points_top_left"


class NativeDocument(BaseModel):
    id: str
    engine: str = "docling"
    artifact: str
    artifact_sha256: str
    source_sha256: str
    page_map: list[int] = Field(default_factory=list)
    native_schema: str = "DoclingDocument"
    native_version: str = ""


class Finding(BaseModel):
    id: str = ""
    code: str
    severity: Literal["info", "warning", "error"] = "warning"
    message: str
    sources: list[Source] = Field(default_factory=list)
    element_ids: list[str] = Field(default_factory=list)
    evidence: dict[str, Any] = Field(default_factory=dict)
    status: Literal["open", "acknowledged", "confirmed_error", "false_positive"] = "open"
    review_note: str = ""


class PageNumberCandidate(BaseModel):
    label: str
    raw_text: str
    scheme: Literal["decimal", "roman", "prefixed_decimal"]
    value: int
    prefix: str = ""
    total: int | None = None
    source: Source
    region: Literal["header", "footer"]
    method: Literal["native_text", "rendered_ocr"]
    explicit: bool = False
    reliable: bool = True
    ocr_confidence: float | None = None
    score: float = 0
    evidence: list[str] = Field(default_factory=list)


class PageNumbering(BaseModel):
    status: Literal[
        "not_checked", "not_detected", "candidate", "observed", "ambiguous", "unavailable"
    ] = "not_checked"
    selected: PageNumberCandidate | None = None
    candidates: list[PageNumberCandidate] = Field(default_factory=list)
    confidence: Literal["none", "low", "medium", "high"] = "none"
    pdf_label_agrees: bool | None = None
    ocr_status: str = "not_needed"
    review_state: Literal["unverified"] = "unverified"


class Page(BaseModel):
    page: int = Field(ge=1, description="One-based physical PDF page, never a printed label")
    width: float
    height: float
    rotation: int = 0
    pdf_crop_box: tuple[float, float, float, float] | None = None
    label: str = ""
    native_text: str = ""
    native_lines: list[dict[str, Any]] = Field(default_factory=list)
    image_coverage: float = 0
    image_count: int = 0
    invisible_text: bool = False
    bad_character_fraction: float = 0
    status: str = "pending"
    engine: str = ""
    native_token_recall: float | None = None
    numbering: PageNumbering = Field(default_factory=PageNumbering)

    @computed_field
    @property
    def physical_page(self) -> int:
        return self.page

    @computed_field
    @property
    def physical_index(self) -> int:
        return self.page - 1

    @computed_field
    @property
    def pdf_label(self) -> str | None:
        return self.label or None


class PageCitation(BaseModel):
    physical_page: int = Field(ge=1)
    physical_index: int = Field(ge=0)
    pdf_label: str | None = None
    printed_label: str | None = None
    printed_status: str = "not_checked"
    printed_confidence: str = "none"
    display: str


class Block(BaseModel):
    id: str
    kind: str
    raw_text: str = ""
    sources: list[Source] = Field(default_factory=list)
    active: bool = True
    furniture: bool = False
    level: int | None = None
    section_id: str = "root"
    section_path: list[str] = Field(default_factory=list)
    language: str = "und"
    attributes: dict[str, Any] = Field(default_factory=dict)


class Cell(BaseModel):
    id: str
    row: int
    col: int
    row_span: int = 1
    col_span: int = 1
    raw_text: str = ""
    column_header: bool = False
    row_header: bool = False
    sources: list[Source] = Field(default_factory=list)
    parser_text: str | None = None


class Table(BaseModel):
    id: str
    page: int | None
    bbox: tuple[float, float, float, float] | None = None
    num_rows: int
    num_cols: int
    cells: list[Cell] = Field(default_factory=list)
    parser_cells: list[Cell] = Field(default_factory=list)
    geometry_method: str = "layout_model"
    geometry_evidence: dict[str, Any] = Field(default_factory=dict)
    form_evidence: dict[str, Any] = Field(default_factory=dict)
    caption: str = ""
    identity: str | None = None
    continued: bool = False
    section_id: str = "root"
    section_path: list[str] = Field(default_factory=list)
    header_depth: int = 0
    headers: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    row_cell_ids: list[list[list[str]]] = Field(default_factory=list)


class LogicalTable(BaseModel):
    id: str
    caption: str
    fragment_ids: list[str]
    section_id: str
    section_path: list[str]
    headers: list[str]
    rows: list[list[str]]
    row_cell_ids: list[list[list[str]]]
    joins: list[dict[str, Any]] = Field(default_factory=list)


class Section(BaseModel):
    id: str
    title: str
    level: int
    parent_id: str | None
    path: list[str]
    pages: list[int] = Field(default_factory=list)
    block_ids: list[str] = Field(default_factory=list)


class Chunk(BaseModel):
    id: str
    document_id: str
    document_sha256: str
    kind: str
    text: str
    sources: list[Source]
    section_path: list[str]
    element_ids: list[str]
    context: dict[str, str] = Field(default_factory=dict)
    processing_mode: str = "content"
    review_state: str = "unverified"
    blocked_for_qa: bool = False
    extraction_risks: list[str] = Field(default_factory=list)
    page_references: list[PageCitation] = Field(default_factory=list)


class Result(BaseModel):
    schema_version: str = "2.3"
    document_id: str
    filename: str
    title: str
    sha256: str
    options: dict[str, Any]
    native_documents: list[NativeDocument] = Field(default_factory=list)
    pages: list[Page] = Field(default_factory=list)
    blocks: list[Block] = Field(default_factory=list)
    table_fragments: list[Table] = Field(default_factory=list)
    tables: list[LogicalTable] = Field(default_factory=list)
    sections: list[Section] = Field(default_factory=list)
    chunks: list[Chunk] = Field(default_factory=list)
    findings: list[Finding] = Field(default_factory=list)
    paragraph_links: list[dict[str, Any]] = Field(default_factory=list)
    pagination_segments: list[dict[str, Any]] = Field(default_factory=list)
    summary: dict[str, Any] = Field(default_factory=dict)
    visual_candidates: list["VisualCandidate"] = Field(default_factory=list)


class VisualCandidate(BaseModel):
    id: str
    source: Source
    engine: str = "paddleocr-vl-1.6"
    reasons: list[str] = Field(default_factory=list)
    status: Literal["pending", "accepted", "rejected"] = "pending"
    review_note: str = ""
    blocks: list[Block] = Field(default_factory=list)
    tables: list[Table] = Field(default_factory=list)
    raw_file: str
    settings: dict[str, Any] = Field(default_factory=dict)
    header_rows: dict[str, int] = Field(default_factory=dict)


Result.model_rebuild()
