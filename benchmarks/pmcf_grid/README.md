# PMCF painted-grid repair, 0.6.0a3

The two remaining Granite conflicts on physical page 5 of MDCG 2020-8 are
resolved with source evidence. The manufacturer section has 14 physical rows
and one column. The device description section has five physical rows and one
column. Granite had represented label/value pairs as two logical columns.

The old independent grid detector also counted white PDF rectangles and large
gray shading panels as cell edges. This produced a phantom 6-by-3 grid for the
second form, including a false split through a two-line instruction. Inspection
of the original rendered page confirms a 5-by-1 physical grid.

## Implemented checks

1. Keep painted strokes and long axes of thin painted border rectangles. Exclude
   white fills, shading panels and border end caps.
2. Require a unique overlapping source grid, with an intersection-over-union of
   at least 0.8 and a consistent cell lattice.
3. Require complete nonempty rows in the same order to agree with the parser.
   Whitespace may differ, and blank rows may be recovered. Signs, decimal marks,
   punctuation, case-sensitive units and separation between numbers must agree.
   A bag of matching words or numbers is insufficient.
4. Check every cell boundary against a PDFium rendering of the original page.
   At least 85% of every segment must have border contrast. Rendering is bounded
   to 12 megapixels, one page at a time, with at most 20,000 cells.
5. Preserve original model cells, native documents and page maps. Record cell
   lineage, row mapping, old/new shape and border evidence separately. Unknown
   values are not filled. Failed text, geometry or render checks remain errors.

The guard on native glyph restoration also prevents replacing `0.05` with
`0.04`, dropping a minus sign or decimal mark, changing unit case, or introducing
spaces inside a numeric literal. Empty canonical rows are retained but do not
become empty retrieval records. `0`, `-` and `N/A` remain values.

## Fresh public document testing

All eight files are publisher originals, identified by URL, physical page count
and SHA-256 in [sources.json](sources.json). No generated PDFs or substituted
documents were used. This update extracted **12 distinct selected physical
pages**, with **18 page conversions in 13 runs**. Five sources used both
standard Docling and local Granite 500M; three additional sources used standard
Docling. These are selected-page tests, not extraction of all 143 corpus pages.

| Public original | Physical pages extracted | Engines | Relevant challenge |
| --- | --- | --- | --- |
| MDCG 2020-8 PMCF evaluation | 5 | Docling, Granite | Gray form bands, white fills, logical versus painted columns |
| MDCG 2020-7 PMCF plan | 5 | Docling, Granite | Merged revision header and two fully blank rows |
| MDCG 2020-13 clinical evaluation assessment | 7, 8 | Docling, Granite | Uneven columns, checkboxes, long cells, page continuation |
| DARCO operative technique | 5 | Docling, Granite | Device images beside text; screw and K-wire measurements |
| FDA Amulet IFU | 9 | Docling, Granite | Trial counts, device columns, physical page 9 versus printed 5 |
| Stryker knee price list | 1, 2 | Docling | Dense multi-page pricing, merged cells, odd native digit spacing |
| ClinicalTrials.gov PREDICT protocol | 1, 13 | Docling | Scanned text, lists and visibly redacted text |
| FDA K110789 ZipFix summary | 1, 6 | Docling | Scan/OCR overlay, form fields, handwriting and multiple page labels |

The local CPU runtime used Docling 2.151.1, docling-core 2.109.0,
Transformers 5.26.0 and PyTorch 2.15.0+cpu. Granite is pinned to revision
`54ee27705cf09546fe711a6641a30fc65db52bf9`, with fine visual routing and an
8,192-token generation cap. [inference.json](measured/inference.json) records
each model identity, runtime, original page map and conversion duration. Every
run completed with its requested engine; fallback is not counted as success.
2B, CUDA, AWS and full-document inference were not tested in this update.

The before/after projection uses **identical raw native predictions**, with
matching artifact hashes and original physical-page maps. It isolates the
projection change from model generation differences.

| Selected result | 0.6.0a2 | 0.6.0a3 |
| --- | --- | --- |
| PMCF evaluation, Granite grid errors | 2 | 0 |
| PMCF evaluation, Granite blocked records | 18 of 19 | 1 of 19 |
| PMCF evaluation, Docling blocked records | 1 of 19 | 1 of 19 |
| PMCF plan, Docling blocked records | 5 of 19 | 0 of 19 |
| PMCF plan, Granite records | 9 | 7, after omitting two fully blank rows |

The remaining PMCF evaluation record has no recovered structured rows and
remains blocked. Seven table projections passed complete ordered row preservation
and rendered border checks. No repaired table changed its ordered nonempty row
text. The Amulet study's four count pairs and DARCO's six measurement pairs were
also checked against the source renderings, with their original page citations.

The audit checked **18 native documents, 2,427 native item references and 129
exact passage citation ranges**, with zero contract failures. These checks
validate provenance construction and text ranges, not the correctness of every
extracted fact. See [before.json](measured/before.json),
[after.json](measured/after.json) and the actual
[PMCF product-name retrieval record](measured/pmcf_product_row.json).

## Observed failures and limits

The selected source contracts passed **44 of 45 checks**. This is a development
check count, not an extraction accuracy percentage. The failed FDA check remains
visible in [selected_checks.json](measured/selected_checks.json):

- FDA K110789 physical page 1 retains `Date Prepared` and `May 24, 2011` in its
  original cells, but the parser classified them as column headers. Retrieval
  consequently uses them as labels for unrelated rows. This error is **not
  blocked by the existing automatic gates**. It needs a separate field/value-role
  solution; the grid repair does not claim to solve it.
- Clinical assessment page 7 and both knee pricing tables have mismatched row
  relationships. Their original cells remain active and their affected records
  remain blocked. Matching numbers somewhere in a table does not justify repair.
- Granite emits the clinical assessment page-8 Section B heading as ordinary
  text. Selected text survives with a page citation, but the hierarchy is not
  fully correct.
- FDA handwriting and OCR artefacts remain in some text. Printed page labels
  can remain unresolved candidates, including Amulet's printed 5 on physical
  page 9. The original physical page remains the citation anchor.
- Scan-only, borderless, rotated, corrupted-text and unconfirmed grids do not
  receive this native painted-grid repair. A matching source text layer and
  render are useful corroboration but cannot prove all source characters correct.

The software suite passed **255 tests**, with **126 skipped** because older
corpus files or optional engines/assets were unavailable in the recovered
environment. All 36 new regression tests passed with the pinned PMCF original
present. Skips are not treated as validation. A Stryker declaration URL returned
404 and is recorded in [acquisition_failures.json](acquisition_failures.json);
it is not among the eight tested sources.

## Reproduce

Prepare the runtime and offline models as described in the
[Granite guide](../../docs/GRANITE_EXPERIMENT.md). Standard Docling also needs its
approved local layout and TableFormer artifacts. Then run:

```bash
python -m benchmarks.pmcf_grid.acquire
python -m benchmarks.pmcf_grid.acquire --verify-only
export PDF_LAB_GRANITE_MODELS_PATH="$PWD/models/granite"
export DOCLING_ARTIFACTS_PATH="$PWD/models/docling"
python -m benchmarks.pmcf_grid.run --output results/pmcf_grid/fresh
python -m benchmarks.pmcf_grid.project \
  --input results/pmcf_grid/fresh --output results/pmcf_grid/after
python -m benchmarks.pmcf_grid.evaluate \
  --runs results/pmcf_grid/after --output results/pmcf_grid/selected_checks.json
pytest -q
ruff check .
```

`evaluate` deliberately returns a failure exit status for a failed selected
contract, including the recorded FDA role error. Do not remove that check to
report a clean result. Acquisition fails on a changed source hash. Fresh inference
and projection require unused output directories so prior evidence is retained.
For the recorded before projection, use the same project command with
`PYTHONPATH` pointing to the `src` directory of commit
`24b940b93fe7ef39206a60bd94019b72d5b05667` and a separate output directory.

Adopting this exporter requires regeneration of retrieval records and embeddings.
Keep the original PDF and native/canonical evidence versioned. Do not mix old
and new extraction/citation generations in one active document version.
