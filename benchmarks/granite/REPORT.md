# Granite Docling V2 local comparison, 2026-12-04

The branch implements an optional local Granite engine, but these results do not
justify replacing the standard Docling default. Both backends preserved the seven
selected table rows. Granite had a significant form-structure problem on the PMCF
page and was substantially slower in this CPU application configuration.

## What actually ran

- Four original public PDFs, with one selected physical page converted per file
  by each backend. Original file SHA-256 values were checked before extraction.
- Eight successful conversions with no parser fallback. These were fresh model
  runs, not replayed checkpoints. Subsequent adapter and citation fixes were
  evaluated against those same retained predictions, without new inference.
- Granite Docling V2 500M, revision
  `54ee27705cf09546fe711a6641a30fc65db52bf9`, CPU float32, fine route, four threads,
  8,192 generated-token cap, 1,200-second batch timeout. Runtime versions and file
  hashes are recorded in [fresh_execution.json](measured/fresh_execution.json).
- Standard Docling 2.151.1 with the existing layout/TableFormer/Tesseract path.
  Scan-audit OCR and printed-page-number OCR were disabled for both runs.
- No generated PDFs, hosted inference API, 2B inference, CUDA inference or AWS
  deployment. The 2B configuration is covered by software checks only.

## Selected content results

| Original source and physical page | Check | Standard Docling | Granite 500M |
| --- | --- | --- | --- |
| [CheXNet](https://arxiv.org/pdf/1711.05225), page 3 | Pneumonia row: `0.633`, `0.713`, `0.7680` | All selected values retained | All selected values retained |
| [Attention Is All You Need](https://arxiv.org/pdf/1706.03762), page 1 | Title, Abstract and opening abstract phrase in order | Passed | Passed |
| DARCO surgical technique, page 5 | Six selected screw/K-wire size pairs and placement heading | Passed | Passed |
| PMCF evaluation template, page 5 | Section A and B form labels and their scope | Labels preserved in cells; neither recognized as a section heading | Labels preserved; only A recognized as a section heading; duplicated prose/table fields |

Exact DARCO/PMCF source URLs, hashes and original physical pages are in the
[execution record](measured/fresh_execution.json). Source manifests are referenced
by [cases.json](cases.json). The Attention first page has a multi-column author
layout and an abstract. This check does not establish body-column reading order.
The row comparisons normalize whitespace and case, preserving numeric strings
and units. Raw native table rows and application-projected rows are checked
separately in [projection.json](measured/projection.json).

The PMCF labels are not missing text. Their representation fails to establish
the requested section hierarchy. Granite also disagreed with the drawn table
grid, producing `TABLE_VECTOR_GRID_DISAGREEMENT`. Existing conservative Q/A
gating blocked all 19 Granite retrieval records on that page, versus 1 of 22 for
standard Docling. This does not prove all 19 records are wrong: it shows the
current broad gating policy responds to a detected structural disagreement.
Neither the model nor that detector establishes a perfect form interpretation.

## Observed application wall time

| Selected page | Standard Docling | Granite 500M |
| --- | ---: | ---: |
| CheXNet page 3 | 13.241 s | 203.301 s |
| Attention page 1 | 1.785 s | 149.775 s |
| DARCO page 5 | 3.341 s | 74.827 s |
| PMCF page 5 | 5.786 s | 94.101 s |

These are observed application runs, including setup, preflight and derivation.
Standard Docling reuses a converter in the parent process; Granite initializes
a bounded worker per batch. The measurements are not a controlled comparison of
model throughput, and must not be projected onto GPU hardware. Granite worker
peak RSS was approximately 3.7 GiB. This excludes the parent process and does not
define a production memory minimum. See [runtime.json](measured/runtime.json).

## Citation and integration results

- All eight runs passed the native artifact identity checks and original physical
  page mapping checks, including selected pages 3 and 5 remaining pages 3 and 5.
- The audit resolved 323 native item references, checked 90 exact passage ranges,
  and rejected invented citation IDs. There were no citation-contract failures.
  These are checks against retained extraction evidence, not independent proof
  that every source word or scientific fact was extracted correctly.
- Granite's selected tables did not provide exact cell bounding boxes. Their
  citations explicitly declare `resolution=table_region`. Standard Docling
  provided cell geometry on the selected CheXNet and DARCO tables. A table crop
  from Granite's CheXNet box was visually checked against the original PDF.
- A bare CheXNet caption below its table lacked a native link. The adapter now
  adds a conservative, explicitly unverified adjacency link while preserving the
  original native JSON. Nonoverlapping and ambiguous neighbors are rejected.
- An actual [Pneumonia row export](../../examples/granite/chexnet_pneumonia.json)
  shows the source page, native references and declared citation resolution.

Full results are in [citation_audit.json](measured/citation_audit.json). Correctly
constructed citations can still refer to incorrectly extracted text. Zero blocked
records is not an accuracy certificate.

## Software verification and outstanding limits

`pytest`: **190 passed, 129 skipped, 0 failures**. The skips require unavailable
original corpus files or prior corpus evaluation outputs. Ruff, JavaScript syntax
and whitespace checks passed. Exact counts, skip reasons and runtime versions are
in [software_checks.json](measured/software_checks.json).
The failure-path checks cover missing predictions, incomplete page batches,
unterminated output and invalidation of an old checkpoint after a failed rerun.

This experiment does not validate full-document accuracy, scanned/handwritten
pages, complete multi-column reading order, multi-page table continuation,
cross-page section scope, retrieval quality, or generated-answer correctness.
Non-cover selected-page runs also do not establish document-title extraction.
The prior v0.5.0 chunk fragmentation issue remains. Model switching does not fix
it. Retain this branch as an experiment until a larger source-reviewed corpus
and the actual deployment hardware demonstrate the required behavior.
