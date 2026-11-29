# Paddle extraction quality and a model-download path without Hugging Face

Measured on 29 November 2026 using original public MedTech PDFs. No generated
PDFs, hosted OCR service or paid LLM API was used in this evaluation.

The tested PaddleOCR-VL extraction path can keep its existing model quality when
its assets are acquired from official Paddle BOS archives. All 15 runtime files
matched the previously tested files byte for byte. Fresh inference from these
archives passed the 14 selected assertions on the DARCO screw table and Advanta
assay page. This is evidence for those model assets and selected facts, not
equivalence of every document or every cell in the complete application.

PP-StructureV3 is a different pipeline. Its conventional OCR/layout/table path
did not preserve several important table relationships in this evaluation. It
should remain an experimental candidate rather than replace the current parser.

## Measured scope

| Configuration | Original inputs | Selected checks passed | Failed | Untested |
| --- | --- | ---: | ---: | ---: |
| PP-StructureV3, standard table path | Eight PDFs, 16 physical pages | 11 | 12 | 0 |
| Separate two-column IFU supplement | One PDF, two physical pages | 5 | 1 | 0 |
| PP-StructureV3, cell-to-HTML table path | Three PDFs, four physical pages | 7 | 10 | 6 |
| Existing PaddleOCR-VL 1.6 worker, fresh BOS model files | Two PDFs, two physical pages | 14 | 0 | 0 |

The first and third rows use the same frozen 23 historical assertions. Six are
untested in the cell-to-HTML run because their source documents were not selected
for that focused diagnostic. On the same three inputs, the standard table path
passed nine and failed eight of the 17 relevant checks; changing table mode did
not resolve the observed problems. The IFU supplement has its own six assertions.
The fresh vision run has 14 relevant assertions; it is not a new 23-check suite.

These are deliberately selected failures and positive controls, with correlated
checks in the same tables. They are not accuracy percentages, random samples,
complete transcriptions, a global model ranking or evidence about all 100 public
documents in the larger project. The historical application comparison used
version 0.3.0; it is not a controlled comparison with the current reviewed app.
Earlier PaddleOCR-VL results of 18 passed, four failed and one untested are
retained in [the earlier comparison](OPEN_SOURCE_COMPARISON.md), separately.

All nine PP-StructureV3 source runs completed, covering 18 original physical
pages. The sources, URLs, physical page windows and SHA-256 values are in
[the manifest](../benchmarks/paddle_structure/cases.json). Page selections are
evaluation inputs, not templates or hardcoded layouts in the extraction model.

## Concrete extraction errors

| Source | Original requirement | Observed PP-StructureV3 output |
| --- | --- | --- |
| DARCO, physical page 4 | 6.5 mm has separate Short and Long ranges | The Long row receives 7.5 mm, an incorrect diameter relationship |
| Advanta, physical page 21 | Table 5 totals belong to N1/N2/RNase P as 24.0/24.0/48.0 | Totals are duplicated/merged and 48.0 is misplaced with the preceding row |
| Philips configuration guide, physical page 42 | Ten-column Arrhythmia and VTach associations | Several cells and rows are merged or shifted |
| LISA SSCP, physical pages 4 and 5 | UDI row values and a cross-page table identity | The selected page-5 row is incorrect; the raw backend emits no verified logical join |
| Stryker knee price schedule, physical pages 1 and 2 | Serial rows 1 through 130, with fourteen-column associations | Fourteen-column shapes are emitted, but serials are merged rather than preserved as separate first-column rows |
| Boston Scientific cryoablation IFU, physical page 3 | Component 1 is Cutting Tip | The selected component row is not preserved correctly |

The two IFU reading-order anchor checks passed: left-column material precedes
the selected right-column headings. Several table rows also passed. This does
not validate every word, figure label, footnote or reading-order relationship.
One supplementary gold-label capitalization was corrected against the original
native glyphs before final scoring; its correction is recorded in the supplement.
The historical 23 assertions were unchanged.

The raw PP-StructureV3 export omits the visible REVOKED word on the Advanta page.
The raw PaddleOCR-VL path also requires the application's independent native
document-status retention. Do not let visual background filtering erase status
evidence. Presence of that word is not, by itself, regulatory-status verification.

Fresh PaddleOCR-VL inference recovered all 14 selected DARCO/Advanta row checks,
including the true 6.5/7.5 mm Short/Long relationships and the 24.0/24.0/48.0 total
row. Its units and footnotes can still contain model formatting, and its table
sources have table-region resolution rather than invented exact cell rectangles.

## Runtime findings

The separate PP-StructureV3 CPU environment uses PaddleOCR 3.7.0, PaddleX 3.7.2,
and PaddlePaddle 3.2.2 with oneDNN enabled and four CPU threads. The initial 3.3.1
environment failed with a oneDNN PIR conversion error; disabling oneDNN instead
requested a roughly 19 GB allocation. These failed setup runs produced no scored
page output and were not counted as extraction accuracy failures. Upstream has
[a matching runtime issue](https://github.com/PaddlePaddle/PaddleOCR/issues/18162).

Successful standard runs used approximately 4.4 to 5.6 GiB peak process RSS where
instrumented. The dense two-page price window took about 141 seconds including
process startup. These are diagnostics on this CPU host, not an AWS sizing result
or controlled latency ranking. Fresh BOS vision runs used the existing separate
Paddle 3.3.1 / Transformers 5.24.0 BF16 worker, not the PP-StructureV3 environment.

Both benchmark workers block and record Python TCP/UDP connections and use local
model directories. Successful inference recorded zero Python network attempts.
This is not a complete native-code egress audit or proof of a container firewall.
Production must enforce its own network boundaries.

## Implemented model setup

Version 0.4.2 adds:

- `config/vision_models_bos.json`: exact official archive URLs, byte counts,
  archive digests and per-file digests for the existing visual worker.
- `src/pdf_extractor/model_assets.py`: streaming download, strict HTTPS host and
  redirect checks, pinned archive verification, allowlisted data-only extraction,
  offline cache verification and atomic installation.
- `scripts/prefetch_vision_models_bos.py`: a setup command that imports no
  Hugging Face client. Its `--verify-only` mode makes no network calls.
- An updated optional vision Docker recipe and local setup instructions.
- Reproducible PP-StructureV3 and fresh BOS vision benchmarks, with measured
  failures retained in the evidence rather than hidden by source-specific repair.

The official VL archive contains Python implementation files and model-hub cache
metadata. The new installer excludes those and copies only the individually
pinned runtime data and bundled license. The 15 runtime files match the tested
reference; 16 files are verified when the license is included. Changing hosting
does not change the model's identity or independently establish company approval.

```bash
.venv/bin/python scripts/prefetch_vision_models_bos.py --directory models
.venv/bin/python scripts/prefetch_vision_models_bos.py --directory models --verify-only
```

Both packages were acquired from the official BOS host and verified. The new
installer's network/download/extraction path was additionally exercised on the
actual PP-DocLayoutV3 archive; the complete vision bundle was verified offline
and used for the fresh source-page inference above. Unit tests cover changed
archives, changed cached data, forbidden sources and exclusion of Python files.

The current production PDF parser remains Docling with native checks and optional
reviewed visual alternatives. Docling still requires its separate approved model
bundle. This update removes Hugging Face downloads from Paddle model setup; it
does not claim that an unconfigured primary Docling installation is offline.
A complete Paddle-primary adapter, section hierarchy, continued-table validation,
printed page labels and OpenSearch citation contracts still need end-to-end
comparison before replacing that production path.

## Evidence and limits

[The benchmark README](../benchmarks/paddle_structure/README.md) gives the commands.
Compact measured evidence is saved under
`benchmarks/paddle_structure/results/`: selected checks, raw normalized outputs,
model identity comparison, file provenance, setup outcomes and fresh vision
results. Full local page renderings and engine JSON remain under `results/` in
the working extraction environment. Original PDFs and model weights are not
redistributed in the repository.

Validation: 238 software tests passed; Ruff and JavaScript syntax checks passed.
Those tests verify software behavior, not clinical correctness. Docker images
were not built, AWS was not deployed, and private company documents were not
tested. Handwriting, formulas, chart interpretation, seals, dewarping, confidence
calibration and complete document-wide semantics remain outside this run.
