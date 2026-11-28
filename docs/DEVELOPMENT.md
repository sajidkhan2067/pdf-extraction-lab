# Development and reproducibility

## Project layout

- `src/pdf_extractor/`: typed extraction pipeline, adapters, storage, API and UI.
- `scripts/`: download original public PDFs, evaluate, audit and build reports.
- `tests/`: structural rules, API checks and source-backed regressions.
- `results/medtech/`: source manifest and retained measured summaries.
- `ARCHITECTURE.md`: component responsibilities and runtime behavior.
- `docs/DYNAMIC_LAYOUTS.md`: variable-layout evidence and limits.
- `CORNER_CASES.md`, `TEST_REPORT.md`: coverage states and known failures.

## Setup and commands

The standalone repository is intended to be `sajidkhan2067/pdf-extraction-lab`:

```bash
git clone https://github.com/sajidkhan2067/pdf-extraction-lab.git
cd pdf-extraction-lab
```

The project was exercised with Python 3.12 on Linux. Install the Tesseract
prerequisites from `README.md`, then run `./setup.sh` and `./run.sh` from this
folder. The service listens on `127.0.0.1:8000` by default. First use downloads
Docling models. No hosted LLM credentials are required.

```bash
.venv/bin/pytest -q
.venv/bin/ruff check src scripts tests
```

Source-backed tests skip when their original assets or completed runs are
missing. A fresh clone without assets does not reproduce the historical public
corpus validation by merely running pytest. To reproduce that work:

```bash
.venv/bin/python scripts/public_corpus.py --fetch-manifest
.venv/bin/python scripts/evaluate_medtech.py --workers 2
.venv/bin/python scripts/audit_medtech.py
.venv/bin/python scripts/coverage_catalogue.py
.venv/bin/python scripts/build_medtech_report.py
.venv/bin/pytest -q
```

`--fetch-manifest` downloads the recorded public URLs and verifies SHA-256
digests. A changed or unavailable source needs explicit investigation; do not
silently replace it and compare the new output with old assertions. The
evaluation can take substantial CPU time. Read `screening_plan.json` to see
which documents were complete runs and which had selected pages.

The optional public examples loader needs those original corpus runs:

```bash
.venv/bin/python scripts/load_examples.py
```

## Calling the service in Python

```python
from pathlib import Path

from pdf_extractor.models import Options
from pdf_extractor.service import extract

result = extract(
    Path("input.pdf"),
    Path("extracted"),
    Options(batch_pages=8, batch_timeout_seconds=600),
)
print(result.summary)
```

Omit `pages` to extract all physical pages. An explicit `pages=[1, 2, 8]` is a
partial run. `engine="native"` intentionally omits learned table and heading
recognition. It is useful for inspection and fallback, not equivalent to the
structured parser. Passwords are excluded from persisted option metadata.

## Extending the implementation

To reproduce page numbering separately from the structured-layout benchmark:

```bash
.venv/bin/python scripts/evaluate_pagination.py --ocr-ids M023 M024
```

This pass needs original source files. It reuses retained native page inspection
when available and otherwise inspects those originals again. Results, including
the enabled OCR scope, are written to `results/pagination/evaluation.json`.

Implement the parser contract in `parsing.py` when adding a new extraction
backend. Map its output into canonical source-backed blocks and cells. Retain
the original response and identify missing or unsupported provenance explicitly.
Keep relationship assembly and export logic independent of the backend.

For a bug found in a real document, record its URL, source digest, physical page
and exact expected evidence. Add a narrowly scoped regression with a clear
asset dependency. Structural model-object tests are useful for rules, but do not
replace original-document integration checks. No generated PDF test fixtures
are used by this project.

## Files excluded from Git

The repository contains original application code, documentation, public source
URLs/digests and measured summaries. Public source PDFs, uploaded documents,
working copies, full extraction jobs, model caches, virtual environments,
`node_modules`, archives and build outputs are excluded. Public documents and
third-party dependencies retain their publishers' licenses. The MIT license
covers this application's original code.

Local review decisions and original uploads are not committed. The supplied
Docker recipe remains unbuilt in this environment. Shared-host authentication,
tenant isolation, hosted parsing integrations and a complete vector Q/A service
remain separate implementation work.
