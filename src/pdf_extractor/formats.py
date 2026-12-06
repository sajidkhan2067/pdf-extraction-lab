"""One declared upload contract shared by CLI, API and archive ingestion."""

from .cad.contracts import SUFFIXES as CAD_SUFFIXES

WORD_SUFFIXES = frozenset({".doc", ".docx"})
SHEET_SUFFIXES = frozenset({".xlsx", ".xlsm"})
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"})
DOCUMENT_SUFFIXES = frozenset(
    {".pdf", *WORD_SUFFIXES, *SHEET_SUFFIXES, *IMAGE_SUFFIXES, *CAD_SUFFIXES}
)
UPLOAD_SUFFIXES = DOCUMENT_SUFFIXES | {".zip"}
FORMAT_NOTICE = "Upload PDF, DOC, DOCX, XLSX, XLSM, a scan image, DWG, DXF or ZIP. Legacy XLS needs an XLSX/PDF export; other CAD formats need an approved export."
