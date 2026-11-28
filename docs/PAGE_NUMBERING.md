# Page-numbering standard, version 1.0

This document defines this application's page-reference contract. It follows
the PDF distinction between page position and optional page labels. It does
not claim certification to the PDF specification or perfect recognition of
numbers printed on a page.

## Identity and terminology

| Field | Meaning | Rules |
| --- | --- | --- |
| `Page.physical_page` | One-based position in the actual source PDF | First page is 1; never renumber after an omitted or unnumbered page |
| `Page.physical_index` | Zero-based array index | Always `physical_page - 1` |
| `Page.pdf_label` | Optional explicit PDF `/PageLabels` metadata | Preserve decoded text; absent metadata is `null` |
| `Page.numbering.selected.label` | Supported observed printed label | Separate from metadata; absent when unknown, weak or ambiguous |
| `Page.numbering.candidates` | Original header/footer observations | Preserve raw text, physical page, display-coordinate box, method and evidence |
| `Source.page` | Existing source-reference field | Always the one-based physical page; never a printed or metadata label |

The immutable source key is the **full document SHA-256 plus physical page**.
References to page regions add a bounding box in display-page points with a
top-left origin. `Page.page` is retained as the backward-compatible physical
page field. `Page.label` remains the backward-compatible explicit metadata
label, using an empty string for absent metadata. Computed identity fields are
derived rather than independently editable.

Example: the 12th PDF page can have `physical_page=12`, `physical_index=11`,
`pdf_label="9"` and an observed printed label `"9"`. Another file can have the
same printed label on several physical pages. Neither case changes source keys.

DOCX document references and XFA XML references without rendered PDF pages do
not receive fabricated physical page mappings. A PDF's XFA placeholder still
has a physical position, but its printed form numbering is `unavailable`.

## Metadata labels

`page_labels.py` uses pypdf's structured PDF reader to decode explicit label
metadata, including its prefixes and string encoding. Physical-number defaults
from a reader are not presented as supplied labels when `/PageLabels` is absent.
Uncovered pages before the first supplied range remain unlabeled. Malformed,
cyclic, unsupported or oversized label trees produce `PDF_PAGE_LABEL_READ_FAILED`
and retain physical mapping.

Standard metadata styles, including Roman, decimal, alphabetic and prefix-only
labels, remain strings. Exact PDF-label lookup is case-sensitive and preserves
leading-zero distinctions. For example `"01"`, `"1"`, `"A"` and `"a"` are
different metadata labels. Duplicate metadata labels are allowed and reported.

## Printed-number observations

`pagination.py` examines the displayed top and bottom margin bands. The default
band is 13% of page height; `page_number_margin` configures it. Supported printed
forms include:

- Explicit `Page 9`, `p. 9`, `pg. 9`, `Page 9 of 20` and `Page 9/20`.
- Standalone `9 of 20`, or slash totals with corroborating evidence.
- Isolated decimal numbers, canonical Roman numerals and simple prefix forms
  such as `A-12`, `A.12` and `2-4`.
- Page markers split into nearby text lines, and folios separated from footer
  text by a vertical bar.

The detector compares consecutive observations and permits mirrored odd/even
positions. Bare values and standalone slash fractions require corroboration
from a number sequence or agreeing metadata. Cross-reference wording such as
`see ... on page 101` does not become a printed folio merely because it is near
a page edge. The original footer/header text remains available as evidence.

For selected pages without usable native numbering evidence on scans or
unreliable native layers, the OCR path reads rendered margin bands at 200 DPI.
Its results retain point-coordinate boxes and OCR confidence. `page_number_ocr`
controls this separately from the broader OCR comparison option. Failed,
disabled and unselected OCR work is recorded; no neighboring offset fills it in.
Ordinary native-text detection still inspects all available source pages,
including pages excluded from structured content extraction.

Supported candidate scores rank heuristic evidence. They are **not calibrated
probabilities**. Multiple conflicting supported labels make the page ambiguous.
Metadata agreement helps rank evidence but cannot overwrite a conflicting
printed observation. Unknown labels are never inferred by adding a constant
offset. A restart is not assumed to be a recognition error.

## States and review

| State | Meaning |
| --- | --- |
| `not_checked` | Printed detection was disabled, or a legacy extraction needs to be rerun |
| `not_detected` | The supported detector found no number candidate; this does not prove the page has no printed number |
| `candidate` | Some evidence exists, but is insufficient to select a label |
| `observed` | A label passed the detector's evidence rules; it remains unverified |
| `ambiguous` | Multiple supported labels conflict; no label is selected |
| `unavailable` | The source representation cannot establish visible form numbering, as with partial XFA recovery |

Every observation has `review_state="unverified"`. `confidence` is a qualitative
heuristic rating. A finding acknowledgement does not turn a page label into a
verified label. This version has finding review and source highlighting, but
does not offer a separate manual label-correction editor.

Conflicts, duplicates, discontinuities, restarts and changing totals produce
typed findings. A numbering gap reports an observed discontinuity. It does not
establish that the source PDF has lost a physical page. Numbering segments
describe observed consecutive labels without filling unknown pages.

Recognized standalone page-number blocks can be marked as page furniture so
they do not become section content. A larger line with unrelated header/footer
text is retained. Original blocks and observations remain in JSON.

## Citations, exports and API

Source navigation always uses a physical page. Citation text explicitly names
its terms, for example `PDF page 12 (PDF label 9; printed 9)`. Contextual retrieval
chunks include typed `page_references` with the physical position, optional
metadata and printed labels, printed status and heuristic confidence.

New exports are:

- `pagination.json`: one entry for every physical page, candidates, evidence,
  states and numbering segments.
- `page_map.csv`: one row per physical page with separately named reference
  fields. Formula-like strings are escaped for spreadsheets; JSON preserves raw
  values.

Both are included in `extraction.zip`. The source viewer displays physical,
metadata and printed labels separately and calls out a detected conflict.

`GET /api/jobs/{id}/pagination` retrieves the complete page map.
`GET /api/jobs/{id}/resolve-page?kind=printed_label&value=9` resolves a typed
reference. Supported `kind` values are `physical_page`, `physical_index`,
`pdf_label` and `printed_label`; there is no ambiguous generic `page` namespace.

Resolution returns `resolved`, `ambiguous` or `not_found`, with **every match**.
It never returns only the first duplicate. Printed-label lookup normalizes
supported numeric representations, such as Roman case and decimal leading
zeros; prefix case remains significant. Exact PDF-label lookup does not apply
that normalization. Weak and ambiguous printed candidates are excluded from
printed-label lookup. Physical-page lookup still works when a label is unknown.

## Validation and boundaries

`scripts/evaluate_pagination.py` runs this detector separately from the document
layout benchmark. It verifies original public input hashes, can reuse the prior
all-page native inspection, and records the scope of rendered OCR explicitly.
It does not rerun or certify all table/section extraction.

The retained pagination pass covers 100 original public PDFs and 2,103 pages.
The aggregate report links to per-source evidence under
`results/pagination/documents/`.
Rendered OCR was enabled for M023 and M024, five scanned pages in total. The
12 source checks in `tests/pagination_gold.json` were inspected on rendered
original pages. They include an initial printed zero, a certificate whose
physical page 2 prints 1, physical page 71 printing 66, matching metadata and
native folios, and scanned `pg.` footers. They are selected checks, not an
overall precision or recall estimate or a held-out benchmark.

The public pass leaves ambiguous observations on M005 physical page 38, which
contains competing embedded page totals, and M038 physical page 2, whose table
of contents has several explicit page references near a margin. Those pages
retain candidates and findings instead of receiving a guessed label.

Structural tests additionally cover Roman/decimal transitions, prefix labels,
restarts, gaps, duplicate resolution, invalid totals, hidden native layers,
low-confidence OCR, mirrored positions, exact metadata lookup and label-tree
failure handling. Unicode-prefix preservation is tested with structured reader
objects; it is not independently gold-validated on a public Unicode-label PDF.

Unusual side folios, decorative or handwritten numbers, badly cropped or
unreadable margins, arbitrary composite labels and alphabetic printed folios
are not comprehensively recognized. A number outside the configured margin can
remain undetected. Automated observation is not a correctness guarantee.

## References

- [PDF page labels in the PyMuPDF documentation](https://pymupdf.readthedocs.io/en/latest/document.html#get-page-labels).
- [Page labels can identify multiple pages](https://pymupdf.readthedocs.io/en/latest/document.html#get-page-numbers).
- [pypdf page-label interface](https://pypdf.readthedocs.io/en/stable/modules/PdfReader.html#pypdf.PdfReader.page_labels).
