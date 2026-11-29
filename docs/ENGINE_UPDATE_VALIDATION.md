# Version 0.4.0 validation

Date: 2026-11-29. Source PDFs are original public MedTech documents. Office files
are original public downloads. No generated PDF fixtures were used.

This update replaces application PyMuPDF use with PDFium/pypdf, adds local Anydoc
Office ingestion, and adds optional bounded local PaddleOCR-VL alternatives with
reversible page selection. The earlier benchmark reports describe earlier app
versions and remain historical evidence.

## Measured scope

| Check | Outcome | What it establishes |
| --- | --- | --- |
| Software regression suite | 209 passed, zero failed or skipped in this workspace | Tested software contracts and source-backed regressions |
| Ruff and JavaScript syntax | Passed | Static checks, not extraction correctness |
| Native PDF inspection | 100 documents, 2,103 original pages completed | Physical page counts and reader/geometry handling |
| Coordinate comparison | All 100 documents passed | Display-box mapping agrees with PDFium device coordinates to under 0.01 point at checked page corners |
| Fresh Docling runs | Four PDFs, five selected physical pages | End-to-end structured parsing on selected cases |
| Fresh local PaddleOCR-VL runs | Two pages, two reviewable alternatives | Actual local CPU inference, not replayed expected answers |
| Native Office ingestion | Four DOC/DOCX files completed | Actual parsing of three DOCX files and one legacy DOC |
| DOM and HTTP interaction | Seven UI checks, no JavaScript errors | Result loading, alternative display/selection, summary refresh and source-link construction |

These measures are not a global parsing accuracy rate. The selected PDF cases
include known failures and positive controls used during development. They are
not a held-out evaluation of all MedTech templates. Public assets missing from a
fresh checkout cause asset-dependent tests to skip until downloaded.

The full-page PDF inspection includes actual `/Rotate` values of 90 and 270
degrees and a cropped source whose visible page is 504 by 612 points. New rendered
OCR checks on M023/M024 observed printed page numbers 1,2 and 1,2,3 respectively.
Physical PDF positions remain the citation key.

The reader reported recovery warnings for M038, M044, M053 and M059. These are
retained in findings, not treated as proof that the source was repaired perfectly.
Four XFA sources yielded native XML-backed text: M026 109 blocks, M044 1,726,
M053 2,033 and M059 1,497. These are explicitly partial form recoveries with no
invented page layout or executed calculations. Public AcroForm sources M027 and
M033 retained 116 and 297 form/annotation blocks in targeted regression checks.

## Source checks and remaining problems

| Original source | Observed behavior in the update | Remaining qualification |
| --- | --- | --- |
| DARCO, physical page 4 | Visual alternative retains separate Short/Long rows for 6.5 mm and 7.5 mm, with 35–120 mm and 70–120 mm ranges | Primary parser still flattens these relationships. Header roles were explicitly selected for the test. |
| Advanta, physical page 21 | Alternative supplies Table 5, N1/N2/RNase P totals 24.0/24.0/48.0, merged headers and missing-value dashes | Primary parser misses this table. Native REVOKED text survives selection and blocks Q/A pending status review. Model unit/footnote markup is retained. |
| Philips, physical page 42 | Primary native-grid reconciliation retains ten columns and Arrhythmia values in their correct columns | This positive control is why visual replacement is optional and reviewed. |
| LISA SSCP, physical pages 4 and 5 | Repeated footer and header-image OCR no longer interrupt the UDI continuation; cells remain mapped to their original page 5 | Three native-vector grid disagreements remain flagged. The automatic join remains unverified. |

Selection/rejection tests restore the original primary cells and preserve the
raw primary input. A deliberately changed visual number is detected by the
native/visual numeric comparison and blocks its affected retrieval chunk.
Malformed generated tables, oversized spans and worker timeouts fail explicitly.
These checks cannot detect every wrong cell relationship or omitted source item.

## Public Office files

| Publisher and document | Format | Measured output |
| --- | --- | --- |
| Health Canada, New Investigational Testing Authorization form | DOCX | Seven inferred numbered Part headings, 13 tables, merged cells and embedded image |
| OpenRegulatory, Clinical Evaluation Report | DOCX | Title plus 45 section headings, ten tables |
| Cambridge University Hospitals, Serious Breach Assessment Form | DOC | Three native tables |
| Cambridge University Hospitals, Medical Device Reporting Form | DOCX | One native table |

Office references are native document paths, not fabricated physical pages.
Headings inferred from bold numbered paragraphs have explicit findings. The
Office tests cover these files, not all legacy Word features or all templates.
Source URLs and digests are recorded in `results/office_sources.json`. Public
source terms still apply; original files are not redistributed in this repository.

## Reproduction and evidence

```bash
.venv/bin/python scripts/public_corpus.py --fetch-manifest
.venv/bin/python scripts/fetch_office_sources.py
.venv/bin/python benchmarks/production_update/audit_backend.py
.venv/bin/python benchmarks/production_update/run_selected.py --vision
.venv/bin/python benchmarks/production_update/check_selected.py
.venv/bin/pytest -q
.venv/bin/ruff check src scripts tests benchmarks
node --check src/pdf_extractor/static/app.js
```

Configure the optional worker and cached models as described in
[LOCAL_ENGINES.md](LOCAL_ENGINES.md). The final inference runs used cached local
models with Hugging Face offline settings. Models were downloaded earlier during
setup; no hosted parsing or paid LLM API was used. Official model revisions are
pinned, and inference checkpoints record model-file hashes and settings.

Machine-readable evidence:

- `results/backend_validation.json`: all 100 original PDF inspections.
- `results/production_runs.json`: fresh selected-page runs and model settings.
- `results/production_selected_checks.json`: targeted facts and qualifications.
- `results/office_sources.json`, `results/office_validation.json`: original Office
  sources and processing outcomes.
- `results/software_tests_v040.json`, `results/ui_validation_v040.json`: software/UI scope.
- `tests/fixtures/engines/manifest.json`: origin of retained structured model
  records used by adapter/continuation tests. Frozen outputs are adapter tests,
  not new inference accuracy measurements.

Docker images were not built and AWS was not deployed. A visual Chromium check
could not run because the executable was absent and the download returned HTTP
403. HTTP endpoints, source PNG geometry and UI DOM events were checked instead.
GPU behavior, unreadable or encrypted Word files, arbitrary handwriting, every
nested table, nonstandard PDF user units and the user's private production
corpus remain unverified. The UI displays detected risks, not an exhaustive list
of everything wrong in an arbitrary document.
