# Comparison with local document extraction candidates

Evaluation date: 28 November 2026. No paid parsing API or hosted LLM was used.

The current application is a Docling-based extraction and review system, not a
new OCR model. Some alternative models recover difficult table structures that
the current application misses. Other alternatives regress on cells that the
application repairs correctly from the original PDF grid. A parser replacement
must therefore be judged on the source values and relationships, not on how
complete its Markdown looks.

## What was compared

| Configuration | Actual local computation | Role |
|---|---|---|
| Application v0.3.0 | Docling 2.151.1, TableFormer, Tesseract 5.5.0, native glyph/grid recovery | Retained current application output |
| MinerU 4.2.3 Basic | ONNX CPU layout, OCR and table models | Lightweight candidate |
| MinerU 4.2.3 Standard | ONNX plus local MinerU2.5-Pro-2605-1.2B Q8 GGUF | VLM-assisted candidate |
| Marker 2.2.1 Fast | Local Indra ONNX | Lightweight candidate |
| Marker 2.2.1 Balanced | Native/Indra routing with local Surya 2.5 available | Hybrid candidate |
| Marker 2.2.1 full-page VLM | `--mode vllm`, using CPU llama.cpp and Surya 2.5 GGUF | Explicit visual candidate |
| PaddleOCR 3.7.0, PaddleOCR-VL 1.6 | PP-DocLayoutV3 plus local Transformers 5.24.0 recognition, BF16 | Visual candidate |

The Marker option named `vllm` identifies its full-page visual mode. This
experiment's engine is CPU llama.cpp, not the GPU vLLM runtime. Its optional
secondary LLM enhancement remains off in every configuration.

MinerU Standard uses the model selected by its installed registry:
`jinzhenj/MinerU2.5-Pro-2605-1.2B-GGUF`, revision
`9185688a0495e1577d521a757c7c0b62dd38ca48`. Runtime and model versions are different.
The upstream full-precision model card declares Apache 2.0; the selected GGUF
repository currently has no model card. The code's additional license terms
still apply independently.

Hardware: Linux x64, AMD EPYC, nine available logical CPUs, approximately 9.7 GiB
RAM, no GPU. PyTorch was 2.9.1+cpu. Candidate environments were separated using
overlays sharing that existing CPU PyTorch installation. Some runs overlapped.
The elapsed times are execution diagnostics, not a controlled speed ranking.

All six candidate configuration suites finished. In the main comparison, 47 of
48 original-source document-window runs completed; the Paddle price-schedule
window reached its CPU time limit. The application's eight baseline source
records reuse retained output. Initial probes and failed setup attempts are
recorded separately rather than counted as extra successful documents.

## Source set and scoring limits

The same 16 physical source pages from eight original public MedTech PDFs were
selected. Every input is identified by its original URL, SHA-256 and physical
page window in [cases.json](../benchmarks/open_source/cases.json). There are no
generated PDF fixtures. Paddle receives unedited 200 DPI renderings of the
original selected pages; the other pipelines receive the original PDFs with page
selection arguments. Their internal rendering strategies are not identical.

| Original public document | Physical pages | Challenge |
|---|---:|---|
| Stryker DARCO surgical technique | 2, 4 | Cover layout and diameter/thread/length subrows |
| FDA-hosted Advanta assay IFU | 21 | Diagonal watermark, merged table headers and exact decimals |
| Philips IntelliVue configuration manual | 42 | Hierarchical headers and merged cells |
| LISA patient SSCP | 4, 5 | UDI table continuing across a page boundary |
| PREDICT protocol | 25 | Visible heading missing from the native text layer |
| Stryker India knee price schedule | 1, 2 | Fourteen columns and many rows across pages |
| Medtronic ISO certificate | 1 | Decorative background, identifiers and dates |
| MDCG ongoing guidance programme | 1 through 6 | Headerless table continuations |

The 23 selected assertions are source-reviewed facts and structural requirements,
not a complete transcription or a percentage estimate of document accuracy.
Known failures were deliberately included. Several assertions concern the same
table and are correlated. The MDCG continuation pages are inspected separately;
there is no assumption that all six pages must become one logical table.

The application baseline reuses its retained v0.3.0 output on these physical
pages. It may have had additional surrounding pages in the earlier document run.
It was not rerun and timed as an isolated parser in this comparison. That context
difference limits any claim of a controlled whole-pipeline contest.

The scorer requires the correct value in the correct emitted table row and
column. It preserves decimal places and explicit missing-value markers. It does
not turn a blank parent cell into a row span by guessing, and it does not accept
the right numbers merely appearing in prose. Bracket-adjacent whitespace and
ordinary whitespace normalization are harmless formatting differences.

Final selected outcomes and execution details are saved in
[selected_checks.json](../benchmarks/open_source/results/selected_checks.json) and
[execution_summary.json](../benchmarks/open_source/results/execution_summary.json).
Untested or failed processes must not be read as accuracy scores of zero.

A supplemental [row coverage audit](../benchmarks/open_source/results/row_coverage.json)
checks original price-schedule serials 1 through 52 on page 1, and 53 through 130
on page 2. It is separate from the 23 selected assertions. Complete serials do
not prove that every cell is correct; missing or repeated serials expose row
segmentation and coverage problems that a single example row can miss.

## Concrete findings

| Configuration | Passed | Failed | Untested |
|---|---:|---:|---:|
| Current application | 12 | 11 | 0 |
| MinerU Basic | 13 | 10 | 0 |
| MinerU Standard | 17 | 6 | 0 |
| Marker Fast | 11 | 12 | 0 |
| Marker Balanced | 12 | 11 | 0 |
| Marker full-page VLM | 17 | 6 | 0 |
| PaddleOCR-VL | 18 | 4 | 1 |

These are the 23 selected checks only. They are correlated, deliberately include
the application's known failures, and have unequal tested coverage where a
process timed out. The counts are not whole-document accuracy percentages or a
global model leaderboard. The supplemental row and watermark audits are separate.

The watermarked Advanta table is a clear reason to evaluate visual recognition.
The application misses Table 5 as a structured table. MinerU Basic detects the
table, but its total row expands a `24.0` cell across all three value columns,
losing the source's `48.0`. Marker Fast detects an extra column by splitting the
RNase P heading. MinerU Standard, PaddleOCR-VL and Marker full-page VLM recover
the selected values and four-column associations. This selected success does not
certify all text on that page: MinerU Standard changes the table footnote from
"Includes overage" to "Includes average".

The source page also visibly carries a `REVOKED` watermark. In this selected
page's exports, the application retains that word in its text, while all six
candidate configurations omit it from exported text. Their original source
images still show it. See [watermark_retention.json](../benchmarks/open_source/results/watermark_retention.json).
This is a text-retention observation, not verification of regulatory status.
Background removal can remove a meaningful status marker, so a MedTech RAG
schema should preserve document-status evidence separately from body text.

The DARCO screw table shows why preserving spans matters. The application
flattens the two Short/Long subrows. MinerU Basic produces misleading diameter
associations. MinerU Standard and Marker Fast retain blank diameter cells on the
Long rows instead of explicit rowspans. PaddleOCR-VL emits the two true diameter
rowspans and the four selected thread-to-length relationships. It still
classifies the DARCO cover as a table.

The Philips manual provides a positive control. The current application repairs
the drawn grid and preserves the selected ten-column Arrhythmia and VTach HR
relationships. MinerU Basic and Standard emit twelve columns. Marker Fast and
Balanced combine or shift several values. Those regressions mean that recovering
another difficult table is insufficient reason to replace the current parser
unconditionally.

On the dense price schedule, MinerU Basic and Standard retain all 130 first-column
serials across the selected pages and preserve the selected first and final
fourteen-column row associations. Marker full-page VLM also retains all serials,
but emits fifteen columns on page 1 and thirteen on page 2. On the final row it
changes product code `5530G513E` to `5530513E`. Full row-ID coverage therefore does
not certify correct identifiers or cell associations. Paddle did not complete
this document within its local CPU budget.

MinerU preserves an explicit page 4 to page 5 continuation link for the LISA UDI
table. The application also joins it and retains the original page for each
cell. Marker Fast does not emit that logical join with the secondary LLM feature
off. Correct per-page rows and correct cross-page table identity are separate
requirements.

The MDCG programme has five columns and wide subgroup-label rows. Page 2 begins
with four more Notified Bodies Oversight records before changing to Standards
and then Clinical Investigations and Evaluation. This was checked against the
original page image. MinerU emits continuation links across all five page
boundaries; the application keeps six uncertain fragments, while Marker Fast
splits the source into eleven table blocks. A continuation link alone does not
prove that each downstream record inherits the correct subgroup and column
headers. That subgroup-context inheritance remains outside the 23 assertions.
Paddle's completed run groups all six pages through its official restructure
helper. Marker full-page VLM retains six table fragments with the same selected
five-column shapes, without an explicit logical continuation link in this export.

On the certificate, all completed candidates preserve the selected identifier
and dates. The application's output contains extra OCR strings from decoration.
The lightweight alternatives are visibly cleaner on this selected page, though
not perfectly clean. This is a manual observation, not an OCR precision score.

The PREDICT heading is recovered and classified as a section heading by the
current application. MinerU retains its text as image-related content. Marker
Fast puts it in a list group. Marker Balanced and full-page VLM classify it as a
section heading; PaddleOCR-VL classifies it as a figure title. Text retention
alone does not give the correct section tree.

## Runtime and operational observations

Paddle's first native CPU initialization was terminated with exit status 137
before producing extraction output. The exact cause was not established. A
Transformers BF16 alternative loaded successfully and produced useful outputs,
but a multi-document process later exited with status 139 after partial results.
The benchmark was then changed to isolate each new document in a bounded worker,
preserving raw output and recording failed processes independently. These are
specific runtime observations in this constrained environment, not proof that a
model cannot run successfully on CPU or GPU elsewhere.

The Paddle Transformers run on the two dense price-schedule pages did not return
a completed result within its 600-second document budget. Its selected value
and row-coverage checks are therefore untested, rather than assigned accuracy
failures. The time budget is an operational constraint of this experiment.
The Paddle configuration also uses its 4,096-token output budget per region.
Large HTML tables may need a larger budget or source-guided tiling; those
alternatives were not measured here. Marker full-page VLM uses its default
12,288-token full-page budget with a 16,384-token local-server context.

An initial MinerU probe triggered an unwanted ONNX Runtime telemetry connection
and automatic approval review blocked it. Subsequent runs disable ONNX Runtime
telemetry before import with `ORT_DISABLE_TELEMETRY=1`, and MinerU telemetry with
`MINERU_TELEMETRY_DISABLED=1`. The model downloads are independent of document
parsing; the subsequent parsing and VLM inference are local.

The original PDFs, raw exports, source renderings, logs and normalized grids are
retained locally under `results/open_source_comparison`. Model weights and copies
of original source documents are not added to the repository. The compact
checked-in evidence records the reviewed facts and operational outcomes.

Software verification passed 185 tests, including ten comparison-integrity
tests, and lint passed. These software checks are separate from source-content
accuracy. Runtime attempts and verification evidence are recorded in
[trial_events.json](../benchmarks/open_source/results/trial_events.json).

The completed document-worker retry also preserves the selected LISA UDI rows
and an explicit cross-page group link in Paddle's official restructure output.

## How to choose for this project

Keep the application's provenance schema, physical/printed page-number
distinction, section and continuation checks, native grid recovery and review
interface. Evaluate a visual parser as an alternate extractor for uncertain
regions and page windows. Keep alternate outputs separate until source evidence
supports reconciliation. A majority vote between OCR models is not verification,
particularly because some candidates share related layout and OCR components.

For a strict requirement for permissively licensed code and model weights,
PaddleOCR-VL is a strong candidate among those examined. The observed gains on
the screw spans and watermarked table justify integrating it as an optional
backend after runtime packaging is validated on the intended hardware. MinerU
Standard is a useful alternate pipeline and preserves continuation information.
Marker's full visual mode must be distinguished from its lightweight mode when
evaluating its quality.

Do not silently overwrite critical numeric cells from any alternate output.
Retain the original string, source page and region, parser/model version, and
all candidate associations. Check page coverage, row/column structure, repeated
headers, spans, units and page continuations. Send disagreements, truncation and
unsupported regions to review. A failed or unknown extraction is preferable to
presenting an invented association as verified.

This comparison does not establish exhaustive corner-case handling, calibrated
error detection, zero hallucinations, random-layout generalization or 100%
accuracy. It does not benchmark DOCX/DOC, other languages, handwriting, all
MedTech templates or complete long-document extraction. A fresh held-out corpus
and complete source annotations are required before making broader claims.

## Licensing and primary references

All candidates here can be run locally for this research without buying a hosted
API. They do not all have unrestricted commercial terms.

| Component | Observed license scope |
|---|---|
| Current application's original code | MIT; dependencies and model weights retain their own terms |
| Docling code | MIT |
| PyMuPDF used by this app and the benchmark renderer | AGPL or a commercial license; the app's MIT license does not relicense it |
| PaddleOCR code and PaddleOCR-VL-1.6 model | Apache 2.0 declarations |
| MinerU code | Apache 2.0 with additional conditions: online-service attribution and commercial-license thresholds |
| Marker code | Apache 2.0 |
| Marker model weights | Modified AI Pubs Open Rail-M; free categories include research, personal use and qualifying startups, with additional commercial restrictions |

MinerU's current license requires a separate commercial license above 100 million
monthly active users or USD 20 million total monthly revenue, considering
affiliates. Marker describes a USD 5 million funding/revenue threshold for free
startup use of model weights. These conditions make it inaccurate to call all
three alternatives unrestricted open source. Recheck the exact versions and
bundled weights when selecting a production dependency.

The current application is therefore not an entirely permissive dependency stack
either. A requirement for permissive licenses throughout would also require
replacing and validating its PyMuPDF-dependent components.

- [Docling repository and license](https://github.com/docling-project/docling)
- [MinerU code and license](https://github.com/opendatalab/MinerU/blob/master/LICENSE.md)
- [MinerU quality tiers and runtimes](https://github.com/opendatalab/MinerU/blob/master/docs/en/usage/tiers.md)
- [MinerU upstream VLM model card](https://huggingface.co/opendatalab/MinerU2.5-Pro-2605-1.2B)
- [GGUF source selected by the installed MinerU registry](https://huggingface.co/jinzhenj/MinerU2.5-Pro-2605-1.2B-GGUF)
- [PaddleOCR repository and license](https://github.com/PaddlePaddle/PaddleOCR)
- [PaddleOCR-VL-1.6 official model card](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6)
- [Marker modes and model license](https://github.com/datalab-to/marker)
- [Surya GGUF model source](https://huggingface.co/datalab-to/surya-ocr-2.5-gguf)
- [ONNX Runtime Python telemetry controls](https://onnxruntime.ai/docs/api/python/api_summary.html)
- [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright)

Reproduction commands, adapters and scoring rules are in
[the benchmark README](../benchmarks/open_source/README.md).
