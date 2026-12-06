# Extraction and review architecture

This is a modular, local Python application for extracting evidence from PDFs
and reviewing it before retrieval. It processes actual pages in bounded batches,
reconstructs document relationships, and preserves references back to the source.
It does not use a fixed MedTech document template.

## Processing flow

```mermaid
flowchart TD
    A[Upload or CLI] --> B[Inspect every physical page]
    B --> C{Usable native text?}
    C -->|Yes| D[Layout and table parser]
    C -->|No or unreliable| E[Rendered OCR and parser]
    D --> F[Canonical blocks and cells]
    E --> F
    F --> G[Order blocks and assemble sections]
    G --> H[Normalize and link table fragments]
    H --> I[Compare source evidence and flag risks]
    I --> J[Source review and exports]
    J --> K[Contextual retrieval chunks]
```

This diagram shows the main PDF path. Native-only mode is an explicitly limited
fallback. Embedded XFA XML is a separate partial recovery path. DOCX uses a native
document adapter; legacy DOC uses local Anydoc as well. LibreOffice belongs only to the optional
Docling legacy-Word path.

The upload boundary also routes XLSX/XLSM to a native cell inventory, raster
images to a lossless frame-to-page wrapper, and ZIP to separate member jobs.
Native workbook/Word references do not claim PDF pagination. Scan wrappers and
CAD renditions have different, explicitly typed source derivations.

## Boundaries and contracts

| Layer | Modules | Contract |
| --- | --- | --- |
| Entry points | `web`, `cli` | File, options, job directory and progress callback |
| PDF boundary | `pdf_backend` | Serialized PDFium glyph/render calls and pypdf page/object access |
| Office | `office`, `office_worker` | Local AST, explicit spans and native references without invented pages |
| Workbook | `spreadsheets` | Exact stored cell strings, formulas/caches, visibility and worksheet addresses; no calculation or semantic header inference |
| Container intake | `formats`, `packages`, `archives` | Declared formats, bounded package reads, independent member identities and an explicit skipped/failed inventory |
| Scan input | `scans` | Lossless image embedding, one TIFF frame per page, original-image retention and a typed page map |
| Visual alternatives | `vision`, `vision_worker`, `visual_review` | Offline child processes, raw candidates and reversible whole-page selection |
| Inspection | `preflight` | Physical pages, native lines, fonts, geometry, form and layer hints |
| Parser interface | `parsing` | Replaceable `Parser` protocol returning typed blocks and table fragments |
| CAD input | `cad.contracts`, `cad.worker`, `cad.bridge`, `cad.inventory`, `cad.text`, `cad.ordering`, `cad.viewports`, `cad.grids`, `cad.grid_projection`, `cad.rendition`, `cad.projection` | Bounded native reader/export checks, annotation inventory, token-aware fractions, supported viewport instances, complete explicit grids, generated text PDF, preserved values and source derivation |
| Relationship reconstruction | `layout`, `roles`, `tables` | Explicit parser order, geometric fallback, heading paths, visual roles and logical tables |
| Source comparison | `source_grid`, `source_subrows`, `gtin`, `ocr`, `quality` | Evidence, conservative repairs, native printed-label checks and explicit findings |
| Partial form recovery | `xfa` | XML-backed text with XPath references rather than invented page coordinates |
| Page identity | `page_labels`, `pagination` | Explicit PDF metadata, printed-number observations, typed citation lookup and conflicts |
| Retrieval records | `chunking` | Raw values, contextual metadata, source references and known-risk gate |
| Persistence | `storage`, `exports` | Atomic job metadata, review state and portable outputs |

`models.py` defines Pydantic contracts for `Options`, `Page`, `Source`, `Block`,
`Cell`, `Table`, `LogicalTable`, `Section`, `Finding`, `Chunk` and `Result`.
Derived tables retain references to original cells. Supported cell repairs retain
the original parser cells too. Strings and exact raw values remain available
even when a readable Markdown or CSV representation simplifies their layout.

Version 0.5 retains successful native Docling documents as immutable evidence
with qualified IDs and original physical-page maps. `native.py` verifies these
artifacts; blocks retain native ancestry, layers and links. `headings.py` applies
Docling's numbering inference across batches as an explicit derived overlay.
`citations.py` validates source locations and answer IDs against retrieved records.
The app's custom result is a projection, not a replacement for native evidence.
See [the version 0.5 citation contract](docs/CITATION_EXTRACTION_V050.md).

## Dynamic layouts and page boundaries

`Options.pages=None` is the normal upload behavior. The orchestrator enumerates
all physical pages from the uploaded file. Explicit page selections are optional
and recorded as partial runs. The benchmark's recorded page selections belong to
the evaluation harness and do not control normal uploads.

Native/OCR routing is decided for each page. Consecutive pages with the same
routing are grouped up to `batch_pages`, which defaults to eight. Docling's
explicit body traversal is preserved when all active page-body blocks have its
parser references. It is also preserved when supplemental native/form/annotation
evidence exists; uncertain supplemental placement/scope is retained separately
and gated. Pages with no Docling body use geometric fallback. All methods remain fallible.

Section assembly runs after parsing the batches, using one document-wide heading
stack with native parentage taking precedence when present. Docling's numbering
pass reconciles batch-relative levels; original levels remain in native evidence.
Model levels and matching PDF outlines provide additional evidence.
Unprocessed gaps reset unknown parent context. Missing headings or incorrect
model classifications can still attach text to the wrong section. Unnumbered
heading depth is particularly vulnerable when parser batches infer different
hierarchies.

Table normalization retains row and column spans, header paths, captions and
cell references. Continuation assembly compares candidate fragments using
caption identity, schemas, headings and boundary evidence. It supports candidate
vertical and horizontal joins. Inferred joins remain unverified. Headerless,
nested, interrupted or changing-schema tables can remain separate or be wrong.

See [DYNAMIC_LAYOUTS.md](docs/DYNAMIC_LAYOUTS.md) for measured coverage and limits.

## Evidence and review

The [page-numbering standard](docs/PAGE_NUMBERING.md) keeps physical page
position, explicit PDF labels and observed printed numbers separate. Physical
position is the source key. Pagination observations retain candidates and do
not fill missing labels or select the first duplicate. `pagination.json` and
`page_map.csv` expose the mapping; chunks retain typed page references.

PDF references use physical one-based page numbers and display-page point
coordinates with a top-left origin. Document-native and XFA sources can instead
have a `native_ref` without page coordinates. The source viewer renders the
original page and highlights the recorded box when available.

The source-grid comparator examines drawn grids independently of the layout
model. A span repair requires matching dimensions, strong geometric overlap and
at least 98% token agreement. Disagreement produces a finding. Native token
recall checks omission of available text, not table relationships or precision.
The rendered comparison uses Tesseract like the main OCR path, so agreement is
correlated evidence, not independent ground truth.

Native glyph restoration refuses control-character evidence, broken line-end
word wraps and spacing-only prose changes. A first-page title can be inferred
from a prominent unnumbered heading; its original role and source survive.
Figure children and supported caption-like headings are isolated before section
assembly. Unresolved numbered-box scope is flagged and blocked for Q/A.

`source_subrows` splits a merged native-text cell only when two other cells
independently locate each row, target coordinates are unoccupied, all source
glyphs agree exactly apart from NFKC/whitespace, and values are numeric scalars or
short identifiers sharing a delimiter-bearing stem. Ordinary narrative, missing
text and digit conflicts reject repair. Parser cells are retained. Such repairs
remain unverified and blocked for Q/A.

Optional `Options.formula_enrichment=True` enables local CodeFormulaV2 in Docling.
The adapter keeps the original formula string and a separate unverified LaTeX
candidate. A numeric omission hint can identify some dropped content, but does
not validate math. Formula and figure-text processing modes stay separate from
normal prose in retrieval; their records are blocked for automatic Q/A.
See [the research-paper evaluation](docs/RESEARCH_PAPER_VALIDATION.md).

The review UI persists finding decisions and notes. `acknowledged` does not mean
correct. Every retrieval chunk starts as `unverified`; a detected severe risk
sets `blocked_for_qa=true`. Absence of a blocking flag is not a correctness
certificate. Automated checks do not detect every wrong value or association.

## Runtime and persistence

- The web application runs one processing worker in a thread pool and keeps job
  state in local directories keyed by opaque UUIDs. It is a single-user tool.
- Parser conversion runs with bounded page batches and configurable timeouts.
  A timeout or partial conversion yields a visible fallback finding.
- Successful parser checkpoints include the source SHA-256, physical page group,
  OCR choice, semantic options and Docling version. A successful checkpoint can
  be reused after interruption. This is page-batch resume, not incremental
  extraction of arbitrary edits to a document.
- Exports and metadata are written atomically. Raw model output and diagnostics
  remain in the job directory; the portable ZIP includes selected primary/alternative evidence and native Office
  AST/assets, while other raw checkpoints remain local.
- The web upload limit is 100 MB. There is no fixed total-page limit in the
  extraction loop, but CPU, memory, disk and time remain finite. Oversized table
  grids are retained as source cells with a finding instead of allocating an
  unbounded dense grid.

Current output files are `document.json`, `document.md`, table CSVs,
`chunks.jsonl`, `issues.json`, `review.json` and source figure crops. The app does
not deploy a vector database or an answer-generation model.

## Deployment choices

The provided implementation needs no paid API key and performs document
processing locally after dependencies and models are downloaded. Run it on a
workstation, or package the same Python service in a container on an AWS host.
The Docker recipe is provided but has not been built in this environment.

A future production deployment can separate upload storage, a job queue,
isolated workers, review storage and retrieval indexing. An AWS implementation
could use S3, SQS and ECS or AWS Batch with a database for jobs and review state.
Those services are architecture options, not implemented integrations. The
`Parser` protocol is the extension point for Textract or a hosted vision parser;
neither has been benchmarked in this implementation.

Before shared access, implement authentication, tenant isolation, authorization,
resource quotas and a policy for retaining originals. Before enabling clinical
or other consequential Q/A, define source-grounded acceptance criteria and a
review/release process using representative documents from the actual workflow.

## Version 0.4 selection path

```mermaid
flowchart TD
    A[Primary canonical evidence] --> B[Derived sections and tables]
    B --> C{Detected uncertainty}
    C -->|Optional worker| D[Local visual candidate]
    C -->|Primary active| E[Review and exports]
    D --> E
    E --> F{Page selection}
    F -->|Keep primary| B
    F -->|Choose alternative| G[Restore raw input and replace page]
    G --> B
```

`derivation.assemble` is shared by extraction and page-selection rebuilds. A vision
model never silently replaces primary values. Native status marks, forms and
annotations survive replacement. Candidate cell provenance is table-level. Raw
primary snapshots and decision history make selection reversible. A new export
regenerates chunk records after selection; downstream indexes must reindex the
affected extraction generation. See [LOCAL_ENGINES.md](docs/LOCAL_ENGINES.md).

## Retrieval export

`retrieval.py` builds a separate `retrieval-1.0` contract from canonical extraction.
It groups section text and serializes table rows with original value/header
citations. Every embedding string repeats context. Immutable generation IDs,
source hashes and known-risk gates accompany records. `aoss.py` generates explicit
Classic/NextGen mappings without performing AWS operations. See
[OPENSEARCH_HANDOFF.md](docs/OPENSEARCH_HANDOFF.md) for the indexing contract.
