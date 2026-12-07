"""One declared upload contract shared by CLI, API and archive ingestion."""

WORD_SUFFIXES = frozenset({".doc", ".docx"})
SHEET_SUFFIXES = frozenset({".xlsx", ".xlsm"})
IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"})
DOCUMENT_SUFFIXES = frozenset({".pdf", *WORD_SUFFIXES, *SHEET_SUFFIXES, *IMAGE_SUFFIXES})
UPLOAD_SUFFIXES = DOCUMENT_SUFFIXES | {".zip"}
FORMAT_NOTICE = "Upload PDF, DOC, DOCX, XLSX, XLSM, a scan image or ZIP. Legacy XLS needs an XLSX/PDF export. Unsupported archive members are listed separately."
