# Fresh Office and ZIP branch checks

This benchmark uses ten original public Office documents with SHA-256 pins.
See [the extraction guide](../../docs/OFFICE_EXTRACTION.md) for handling policies,
corner-case coverage and unresolved limitations.

The original files are downloaded unchanged. A ZIP is assembled from their bytes
only to compare direct and archive-member behavior. That container and its two
controlled unsupported/nested members are not counted as independent public
documents. Controlled XLSX/DOCX regression packages are also separate from the
public evaluation. No generated PDF is used.

```bash
python -m pip install -e '.[dev]'
python -m benchmarks.formats.fetch --manifest benchmarks/office_split/sources.json
python -m benchmarks.office_split.run --output results/office_split/new-run
python -m pytest tests/test_formats.py tests/test_office_corners.py tests/test_branch_scope.py -q
```

Use a new output directory on each run. The fetcher rejects hash changes rather
than silently overwriting the baseline with a publisher's updated document.
The new J&J workbook version is pinned separately in this manifest.

The native Office paths do not require Docling/OCR model weights. Their Python
dependencies must still be installed. The separate PDF/scan path needs its
approved models and OCR language data.

`measured/execution.json` records each public run, known risks, citation contract
checks, workbook preservation and ZIP comparisons. The independent openpyxl
decoder checks the same source bytes; it is not human visual ground truth.
Archive context intentionally changes generation and citation IDs. Comparisons
normalize that context before checking all canonical content and retrieval
records; the actual archive/member hashes and provenance are checked separately.
`measured/verification.json` records software checks and absent-corpus skips.
Historical combined-branch evidence remains under `benchmarks/formats/measured`.
