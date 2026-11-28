# Repository follow-up validation

On 2026-11-27 the complete local software suite passed: **175 tests passed**,
with two upstream FastAPI/Starlette deprecation warnings. Ruff reported
**all checks passed** for `src`, `scripts` and `tests`.

This includes the original 128-test suite, three public-document integration
tests for variable page counts, and 44 additional pagination checks and
source-backed regressions. The public corpus report retains its
original 128-test count; this follow-up does not claim that the expensive
structured corpus benchmark was rerun or expanded.

The pagination pass separately covers all 2,103 pages in the same 100 public
PDFs. It reports 1,580 observed labels, 361 pages with no detected candidate,
156 with weak candidates, two ambiguous pages and four XFA placeholder pages
whose printed form numbering is unavailable. These are detector states, not
accuracy percentages. OCR was enabled for the five scanned pages in M023 and
M024. All 12 selected checks against rendered source pages passed.

The [page-numbering standard](PAGE_NUMBERING.md) defines the implemented fields,
lookup behavior, conflicts and limitations. The public evaluation is retained
in `results/pagination/evaluation.json`. JavaScript syntax validation also
passed with `node --check src/pdf_extractor/static/app.js`.

| New integration input | Physical pages | Path exercised | Result |
| --- | --- | --- | --- |
| M022, Stryker Power-PRO declaration | 2 | No page selection, native mode, two-page batches | Passed |
| M024, Stryker Prime stretcher declaration | 3 | No page selection, native mode, two-page batches | Passed |
| M017, PREDICT clinical protocol | 28 | No page selection, native mode, two-page batches | Passed |

The tests verify that all original physical pages are included and every page
with available native text remains represented in the extracted blocks. No
generated PDF was used. These are page-accounting tests, not semantic heading,
table, reading-order or OCR accuracy checks.

For the prior structured runs, retained source digests, selected page scopes,
outcomes, known errors and selected manual assertions remain under
`results/medtech/`. See `TEST_REPORT.md` and `docs/DYNAMIC_LAYOUTS.md` before
interpreting those measures.
