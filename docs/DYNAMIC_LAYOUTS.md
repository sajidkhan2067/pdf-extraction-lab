# Variable page counts, layouts and validation limits

The application processes variable-length documents. Its runtime is not a set
of fixed page-number templates. It cannot guarantee correct extraction from
every unseen layout, and the public evaluation is not such a guarantee.

## What changes automatically

| Input change | Runtime behavior | Remaining risk |
| --- | --- | --- |
| More or fewer pages | Inspect the actual file and process all pages by default | Longer files need proportionally more resources; parser batches can time out |
| Native pages mixed with scans | Choose native/OCR routing per page | Bad OCR or misleading hidden text can survive the checks |
| One column followed by multiple columns | Recompute block order using detected geometry on each page | Sidebars, overlap and interleaved regions can defeat ordering rules |
| Heading continues across pages or batches | Maintain a document-wide heading stack after parsing | A missed heading or inconsistent unnumbered depth can give the wrong parent |
| Table continues onto the next page | Compare fragment captions, schemas, header and boundary evidence | A candidate join may be wrong; headerless or changing-schema tables may stay separate |
| Different page sizes or rotations | Use each page's own dimensions and source coordinates | Unusual transformations and rotated cells need review |
| Same document uploaded again | Reuse matching successful checkpoints | Changed content or semantic options invalidate parser checkpoints |
| Page ranges deliberately skipped | Mark excluded pages and reset unknown heading context across gaps | Partial extraction cannot establish what happened on omitted pages |

These behaviors are implemented in `service.py`, `layout.py` and `tables.py`.
The system also has fixed rules, such as geometric thresholds, English heading
and caption patterns, selected MedTech diagnostic patterns and model parameters.
It does not learn a new template from an upload or automatically verify itself.

## What was actually run

The retained public benchmark has 100 distinct source hashes and 2,103 physical
source pages. All source pages were inspected for native features. Structured
extraction covered 509 selected pages: 74 complete documents and 26 selected-page
runs. It covers 41 semantic document categories, not 100 independent templates.

Examples of related families with different lengths are below. IDs resolve to
source URLs and SHA-256 hashes in `results/medtech/sources.json`; exact selected
pages and outcomes are in `results/medtech/evaluation.json`.

| Family | Actual source lengths | Structured run scope |
| --- | --- | --- |
| Declarations of conformity | 2 and 3 pages, for example M022 and M024 | Complete documents |
| Reprocessing instructions | 4 and 5 pages, for example M025 and M045 | Complete documents |
| IVD instructions | 1, 2, 3, 4, 5, 7, 8 and 10 pages among shorter examples | Complete shorter documents; longer IFUs sampled |
| Clinical protocols | M017: 28 pages; M018: 79 pages | M017 complete; M018 selected pages |
| PMA safety/effectiveness summaries | M006: 37 pages; M007: 85 pages | Selected pages |
| Manufacturer SSCPs | M014: 16 pages; M015: 30 pages | M014 complete; M015 selected pages |

Related families and revisions provide useful variation. They are not a
controlled test proving every length or layout change to one private template.
Many examples were used while developing fixes, so this is not a held-out
generalization benchmark.

Supplementary `test_dynamic_documents.py` checks the normal, unspecified-page
extraction path on the original public M022, M024 and M017 files. These tests use
native-only mode to check page accounting and preservation of available native
text through the last page. They deliberately do not claim to validate heading,
table or OCR accuracy. Structural unit tests separately exercise section state
over 40 page references and context reset after skipped pages, using model
objects rather than generated PDFs.

## What is still unresolved

The retained source review includes six explicit counterexamples: a decorative
cover mistaken for a table, a watermarked assay table missing structured cells,
flattened screw subrows, extra OCR noise over a certificate background, a dense
implant-price table with grid disagreement, and headerless table continuations
that remain uncertain. See `TEST_REPORT.md` and
`results/medtech/manual_checks.json` for details.

The 105-pattern catalogue distinguishes observation, selected source checks,
unit tests, unresolved cases and 36 unvalidated patterns. For example, arbitrary
interleaved three-or-more-column pages have not received independent gold reading
order validation. Nor have all nested tables, every language, DOC/DOCX output or
every possible dynamic PDF form. XFA recovery does not execute conditional
visibility, calculations or Adobe rendering.

The 35 selected source assertions across 10 documents are not a document-wide
accuracy estimate. Input hash checks and successful software tests do not
measure whether every extracted value and relationship is correct. No finding
can be interpreted as proof that no error exists.

## Acceptance for a new document family

1. Collect real, previously unseen files, including short and long versions,
   layout changes, difficult scans and table continuations.
2. Annotate source page/box evidence, heading parents, reading order and complete
   table cells, spans, units and header relationships. Keep a held-out subset.
3. Measure text omission and insertion, reading order, heading hierarchy, table
   structure, exact numeric strings, continuation precision/recall and source
   reference correctness separately.
4. Review disagreements against the original rendered pages, retain failures
   and add source-backed regression cases. Do not tune on the held-out set.
5. Set explicit acceptance thresholds for the intended Q/A use. Preserve review
   and blocking state in the index; do not treat an empty findings list as
   approval.

The same generic pipeline can be used on that family without hard-coding its
page count. Whether its extraction is acceptable must be established with those
source checks.
