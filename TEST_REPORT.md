# Public MedTech PDF validation

Report date: 2026-11-27

100 unique public PDFs; 2103 source pages inspected; 509 pages selected for structured extraction. 74 complete documents and 26 sampled long documents. No generated PDF fixtures.

35/35 selected source assertions across 10 documents. 128 software/source-integrity tests passed, including 100 input-hash checks. These are not overall accuracy measures.

## Processing outcomes

| Outcome | Documents |
| --- | --- |
| extracted_with_findings | 69 |
| extracted_no_detected_issues | 27 |
| partial_xfa_native_content | 4 |

## Known unresolved cases

- M004, pages [2]: Cover title text was detected as a small one-column table. This is a layout false positive, retained with an ambiguity finding.
- M005, pages [21]: Table 5 is not reconstructed as a structured table despite near-complete text coverage.
- M004, pages [4]: Short/long screw alternatives are flattened inside cells; paired subrow semantics remain unverified.
- M021, pages [1]: Decorative background contributes extraneous OCR text. Selected certificate fields match; complete text precision is not established.
- M020, pages [1, 2]: Very dense price schedule disagrees with the native drawn grid; row and column associations require review.
- M036, pages [1, 2, 3, 4, 5, 6]: Headerless continuation fragments and internal group headings remain candidates rather than one certified logical table.

The public PDFs do not validate the user's private templates. Selected facts are not complete page transcriptions. The corpus informed repairs and is not held out. Unknown errors may escape every check. Native-token recall does not establish correct structure. See the HTML report and CORNER_CASES.md for the full evidence boundary.