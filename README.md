# PDF Extraction Lab

This is the separate `feature/cad-extraction` branch. It keeps native CAD
conversion and its validation. ZIP batch ingestion and current XLSX/DOC/DOCX
work are in [the ZIP and Office branch](https://github.com/sajidkhan2067/pdf-extraction-lab/tree/feature/zip-ingestion).
See [branch scope](docs/BRANCH_SCOPE.md); the original combined branch is preserved.

Version `0.5.1a4` adds [local VSD/VSDX conversion](docs/VISIO_SUPPORT.md) and
[native IPJ project metadata](docs/INVENTOR_PROJECTS.md) here. Visio citations
refer to converted PDF pages; IPJ uses XML references without PDF pagination.
Their unverified text/configuration is retained with explicit Q/A gates.

The Docling citation branch (`0.5.1a3`) adds optional **DWG/DXF native annotation
extraction through a searchable text PDF**, with CAD layout/entity references.
Drawing geometry is omitted. See [CAD setup, provenance and limitations](docs/CAD_TEXT_EXTRACTION.md)
and the [public CAD checks](benchmarks/cad/README.md). The
[manufacturer MedTech DWG evaluation](benchmarks/medtech_cad/README.md) adds
19 original drawings, independent selected PDF facts, fraction-boundary fixes
and a constrained native note-order repair. Converter and viewport risks remain
blocking where unresolved.

The [CAD reader, viewport and grid update](docs/CAD_READER_GRID_UPDATE.md) adds
an optional local ACadSharp bridge, native export checks, supported sheet text
instances and explicit CAD table grids. Configure the bridge on the server to
use that reader; legacy LibreDWG configuration remains available with its risks.

The core introduced in version 0.5.0 is a modular Python extraction and review application. Upload a PDF, inspect text,
sections, table cells and source pages, record review decisions, then export
JSON, Markdown, CSV and contextual retrieval chunks.

The current evaluation uses **100 actual public MedTech PDFs**. No generated
PDF fixtures are used. These are public proxies for document diversity, not
verified matches to your private set of approximately 100 templates.

The pipeline accepts variable page counts and computes layout for each uploaded
document. It does not require a fixed template or a fixed number of pages.
Its heuristics and learned models can still misinterpret unfamiliar layouts.
See [dynamic layouts and validation limits](docs/DYNAMIC_LAYOUTS.md),
[architecture](ARCHITECTURE.md), and [development](docs/DEVELOPMENT.md).
The [page-numbering standard](docs/PAGE_NUMBERING.md) defines physical pages,
PDF labels, observed printed numbers, ambiguity and source-reference lookup.
The [repository follow-up](docs/REPOSITORY_VALIDATION.md) records the current
earlier software run separately from the original public benchmark.
The current [local-engine guide](docs/LOCAL_ENGINES.md) and
[version 0.4 validation](docs/ENGINE_UPDATE_VALIDATION.md) describe the PDFium,
Anydoc and optional local vision update.

## Run locally on Linux

Use Python 3.11 or 3.12. Python 3.12 was used for validation.

```bash
sudo apt-get update
sudo apt-get install -y python3-venv tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd
chmod +x setup.sh run.sh
./setup.sh
./run.sh
```

Open **http://127.0.0.1:8000**. Select a document and click **Extract document**.
The default parser downloads its models on first use. No paid API key is needed.
Document processing is local. The first extraction takes longer to load models;
dense tables and scanned documents can take several minutes per batch on a CPU.

The Docker recipe is an alternative:

```bash
docker compose up --build
```

Docker files are provided but were not built in this environment. The Python
service, browser interface and API were exercised directly.

DOC and DOCX use Anydoc locally by default. Four original public Office files,
including one legacy DOC, have end-to-end checks. The optional Docling legacy-DOC
path still requires LibreOffice. English OCR is the default. Other scans need the matching
Tesseract language packs. Original non-English text is retained without translation;
language hints are approximate and are not a complete language classifier.

## Review workflow

1. Upload the original PDF. Optionally select physical page ranges and a password.
2. Read the extraction summary and findings. Selected-page runs are partial runs.
3. Click text, table cells or findings to open the original page and highlight.
4. Check headers, units, merged cells and each tentative continuation join.
5. Mark findings as open, acknowledged, confirmed error or false positive. Notes
   save when edited. These decisions persist locally and are included in exports.
6. Download the full export or individual files.

Automated findings identify some errors and also produce false positives. An
empty findings list does not establish correctness. Acknowledging a finding does
not certify the content or automatically release a blocked retrieval chunk.

The public examples loader reuses real completed corpus runs:

```bash
.venv/bin/python scripts/load_examples.py
```

Examples are not bundled as generated PDFs. Fetch and evaluate their public
sources first. Original public documents retain their publishers' terms and
are not redistributed in this source archive.

## Paddle model acquisition without Hugging Face

The optional PaddleOCR-VL worker now has a pinned official Paddle BOS download
path. Model data is hash-verified, remote Python implementations are excluded,
and setup files are reused offline. This changes Paddle model acquisition, not
the production PDF parser. Docling still needs its own approved model bundle.
The separate PP-StructureV3 comparison does not establish replacement parity.
See [the measured Paddle comparison](docs/PADDLE_STRUCTURE_COMPARISON.md) and
[local setup](docs/LOCAL_ENGINES.md).

## Research-paper extraction update

Six original public papers, **82 full pages**, were extracted through actual
Docling inference. Fixes preserve the parser's column order, avoid corrupted
native-text replacements, infer prominent titles, separate diagram labels from
body sections, recover a source-supported subrow alignment, and join the PRISMA
checklist across pages while retaining each cell's original page.

The selected development assertions improved from **14/37 to 37/37**. These are
targeted regression checks, not global accuracy. Boxed sidebar scope, unreadable
symbols and unreviewed equations are explicitly flagged or blocked for Q/A.
The [research-paper report](docs/RESEARCH_PAPER_VALIDATION.md) includes actual
before/after evidence, remaining defects and reproduction commands.

Optional **Transcribe equations for review** retains a separate local Docling
CodeFormulaV2 candidate without replacing the original extracted text. Provision
the optional model before enabling it. Formula candidates remain unverified;
one tested candidate omitted a whole line. See the report before using them.

## Output and provenance

Version 0.5 preserves native Docling structures and adds extracted text-range
citations, an answer citation-ID validator, original page maps and portable
native evidence. Read the [citation and RAG handoff update](docs/CITATION_EXTRACTION_V050.md)
for measured checks, a real page/cell example, migration and remaining limits.

For embedding preparation and OpenSearch Serverless metadata/citations, use
[the retrieval handoff guide](docs/OPENSEARCH_HANDOFF.md). The app now exports
section passages and complete table rows in `retrieval.jsonl`, with a generation
manifest. Embedding and AWS ingestion belong to your next pipeline stage.

- `document.json`: typed canonical result, sections, original blocks, physical
  page references, source cells, spans, fragments, logical tables and findings.
- `native_manifest.json`: native document IDs, original source/page maps and
  artifact integrity. Complete native JSON documents are retained in the ZIP.
- `citations.jsonl`: citation IDs, extracted-text ranges, original locations and
  supporting chunk IDs. Validate against actually retrieved records.
- `document.md`: convenient readable text and page-local table views.
- `tables/*.csv`: logical tables with spreadsheet formula-like values escaped.
  Exact original strings remain available in JSON.
- `chunks.jsonl`: document title, heading path, table caption, header, row key,
  raw value, source references, review state and detected risks.
- `issues.json`, `review.json`: diagnostics and reviewer decisions.
- `pagination.json`, `page_map.csv`: separately named physical positions, PDF
  labels and observed printed labels, with evidence and unresolved states.
- `images/`: source figure crops. Chart, signature, handwriting and formula
  meaning are not certified.
- `alternatives.json`: optional local visual candidates and review selections.
- `raw/`: parser checkpoints, raw model output, XFA packets and OCR diagnostics
  retained locally. Selected primary/alternative evidence and native Office
  AST/assets/parts are also included in the ZIP.

Every chunk starts with `review_state="unverified"`. `blocked_for_qa=true`
marks a known severe risk, such as contradictory table structure, missing table
content, poor OCR or partial dynamic-form content. Keep those chunks out of
automatic Q/A. `blocked_for_qa=false` means no blocking risk was detected; it
is not proof of correctness. This delivery exports evidence for retrieval; it
does not deploy a vector database or a complete answer-generation service.

Raw glyph strings are preserved. Explicit numeric conversion accepts only
unambiguous English-style numbers using `Decimal`. Missing dashes stay distinct
from zero. Ranges, inequalities, units and ambiguous spacing remain raw strings.

## Pipeline and modules

| Module | Responsibility |
| --- | --- |
| `models` | Typed options, blocks, cells, sections, findings and result contracts |
| `pdf_backend` | PDFium rendering and glyph evidence, pypdf objects and canonical boxes |
| `office`, `office_worker` | Local Anydoc Office AST and native package evidence |
| `vision`, `vision_worker`, `visual_review` | Bounded local visual alternatives and reversible page selection |
| `preflight` | All-page native inspection, form/layer hints, geometry, visible dark bands |
| `parsing` | Replaceable parser protocol, Docling adapter, native fallback |
| `layout` | Native glyph restoration, column ordering, furniture, heading state |
| `native`, `headings` | Native evidence, qualified references and Docling document-wide numbering overlays |
| `source_grid` | Independent drawn-grid comparison and supported span repairs |
| `roles`, `source_subrows` | Source-supported caption/figure roles and conservative native row alignment |
| `tables` | Header normalization, key/value and contents roles, continuation assembly |
| `xfa` | Partial embedded-form XML text recovery without running scripts |
| `ocr`, `quality` | Independent OCR, native coverage and structural omission checks |
| `chunking` | Contextual records, numeric conversion and known-risk Q/A gate |
| `citations` | Source-location checks and answer citation-ID validation |
| `exports`, `storage` | Atomic exports, review files and local job persistence |
| `service` | Bounded orchestration and source/options-aware checkpoints |
| `web`, `cli` | Upload/review API, interface and command line |

Section state survives page and parser-batch boundaries. Unprocessed intervening
pages reset unknown heading context. A table join retains each cell's original
page and box. Unsupported multi-page cell provenance is flagged rather than
assigned invented page coordinates. Matching drawn grids can repair spans;
conflicting grids trigger review. Original parser cells remain available.

The normal batch size is eight pages. Each new parser batch has a configurable
600-second timeout. A partial conversion or timeout is not reported as complete
structured extraction: the batch uses an explicit native fallback finding.
Successful source/options/version-matched parser checkpoints can be reused.

## Reproduce the public MedTech evaluation

```bash
.venv/bin/python scripts/public_corpus.py --fetch-manifest
.venv/bin/python scripts/evaluate_medtech.py --workers 2
.venv/bin/python scripts/audit_medtech.py
.venv/bin/python scripts/coverage_catalogue.py
.venv/bin/python scripts/build_medtech_report.py
.venv/bin/pytest -q
.venv/bin/ruff check src scripts tests
```

The exact URLs, content digests, all source-page inspections and selected page
groups are in `results/medtech/`. A changed public source fails digest verification
instead of silently replacing the original evaluation input. Some source URLs
may later become unavailable. Missing assets are skipped by asset-dependent tests;
they are not counted as successful public extraction tests.

The current [`CORNER_CASES.md`](CORNER_CASES.md) lists 188 patterns and 12 unvalidated
compound scenarios. It distinguishes source observations, selected source checks,
software rules, unresolved cases and unvalidated cases. The
[corner-case audit and acceptance plan](docs/CORNER_CASE_VALIDATION_PLAN.md)
reconciles later evidence and defines the remaining work, including mixed columns,
rows of text panels and table relationships. Adding a case is not a passing test.
The [DoclingDocument alignment review](docs/DOCLING_DOCUMENT_ALIGNMENT.md)
documents which native structures the current custom adapter preserves and loses.
The report separates input hashes, processing outcomes, software invariants and
selected facts. It does not turn these measures into a global accuracy percentage.
The examples used for fixes and checks are not a held-out test set.

## CLI

```bash
.venv/bin/pdf-lab extract document.pdf --output extracted
.venv/bin/pdf-lab extract document.pdf --pages 1,2,8 --output selected
.venv/bin/pdf-lab serve --host 127.0.0.1 --port 8000
```

The web password field keeps passwords out of persisted settings. An unlocked
working PDF remains in that local job directory for source preview.

This is a single-user local application. A shared deployment needs authentication,
tenant-specific storage and permissions, resource controls and operational monitoring.
Those are not claimed as provided or validated here.

The rendered comparison also uses Tesseract. Agreement can share the main OCR
engine's errors and is not independent ground truth.

## Remaining boundaries

The primary parser still misses a watermarked table and flattens some subrow
relationships. Optional visual selection corrected those specific cases in the
version 0.4 checks. Decorative backgrounds can add OCR noise, a dense
price schedule has structural disagreement, and some headerless continuations
remain separate. Rendered OCR corrected one incomplete visible heading on a
page without usable native text. The report
shows these instead of treating successful file processing as successful parsing.

Unreadable, missing or blacked-out information cannot be recovered with a
correctness guarantee. Full diagram semantics, handwriting, arbitrary nested
tables, every future PDF and all your private templates remain unverified.

## Comparison with other local parsers

See the [open-source comparison report](docs/OPEN_SOURCE_COMPARISON.md) for actual
runs of MinerU, PaddleOCR-VL and Marker on selected original public MedTech PDFs,
including known failures and positive controls from this application. The report
distinguishes lightweight and VLM configurations, runtime failures, source facts
and licensing restrictions. The [benchmark harness](benchmarks/open_source/README.md)
contains pinned candidate versions, source hashes and reproducible checks.

## Research references

- [Docling heading hierarchy](https://docling-project.github.io/docling/usage/heading_levels/):
  heading depth needs more evidence than a header label; this app enables it.
- [Docling advanced options](https://docling-project.github.io/docling/usage/advanced_options/):
  table matching and accurate-mode options are configurable.
- [Amazon Textract best practices](https://docs.aws.amazon.com/textract/latest/dg/textract-best-practices.html):
  merged cells, differing table structure and confidence-sensitive review remain concerns.
- [OmniDocBench](https://github.com/opendatalab/OmniDocBench):
  evaluates text, tables, formulas and reading order separately. It was reviewed
  for evaluation design; this app was not run on the full OmniDocBench benchmark.

No AWS service or hosted LLM is claimed as benchmarked by this local implementation.
The optional local PaddleOCR-VL update is covered separately in the version 0.4 report. Third-party packages, models and public documents
retain their own licenses. The included MIT license covers this app's original code.
