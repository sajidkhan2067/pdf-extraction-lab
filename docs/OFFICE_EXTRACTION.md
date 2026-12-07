# Word and Excel extraction on the ZIP branch

This work lives on `feature/zip-ingestion`, version `0.5.2a2`. Drawing conversion
lives on [`feature/cad-extraction`](https://github.com/sajidkhan2067/pdf-extraction-lab/tree/feature/cad-extraction).
The existing combined branch is preserved. See [branch scope](BRANCH_SCOPE.md).

## Choose the native source when available

| Input | Processing | Reliable source location | Interpretation limits |
| --- | --- | --- | --- |
| XLSX / XLSM | Bounded OOXML inventory, without recalculation | Original hash, worksheet and A1 cell | Stored values, formulas, caches, formats, merges and visibility are retained. Header meanings, displayed values and chart semantics are not certified. |
| DOCX | Local Anydoc AST, original package, supplementary XML | Original hash and paragraph/table-cell AST reference; XML part/XPath for supplementary text | Native headings, lists and cell spans can be retained. Floating layout, revision state, notes and embedded objects can remain uncertain. |
| Binary DOC | Local Anydoc body/table recovery | Original hash and native AST reference | All native DOC results remain blocked for automatic Q/A after a public form lost visible text. |
| Office-exported PDF | Existing PDF extraction path | Original one-based physical PDF page, box and observed printed label | Native cell/formula relationships may already be lost. Repeated print headers and split tables are inferred from PDF evidence. |
| ZIP | Inventory, then a separate extraction for each supported member | Archive hash, member path/hash and that member's native references | No cross-member text concatenation or nested-archive expansion. CAD members are unsupported here. |

Do not convert a workbook to PDF as the only extraction route when the XLSX is
available. Preserve its native cells. Use a published PDF alongside it if printed
page references are needed. Native DOC/DOCX and XLSX results have no physical PDF
pages. Word page numbers depend on a renderer, fonts and print settings. Excel
pagination depends on print areas, scaling, breaks and repeated print titles.

For binary DOC, export through an approved application to DOCX or PDF and process
the export as a new, identified artifact. Keep both hashes and conversion lineage
in your surrounding ingestion system. This branch does not automate or certify
that conversion. The optional Docling legacy-DOC route requires LibreOffice and
does not remove the need to validate conversion losses.

## Value preservation and Q/A eligibility

Use `document.json`, `raw/anydoc.json`, `raw/workbook.json` and the retained original
for evidence. Markdown and CSV are convenient views, not the authoritative
representations of merged grids or encoded scalar values. For example, numeric
`0.05`, text `"0.050"`, an empty formula cache and cached numeric zero remain
distinct in the workbook inventory. A percentage/date number format is retained
beside the stored scalar rather than silently rewriting the scalar as a displayed
value. The workbook's 1900/1904 date-system setting is also retained.

Spreadsheet text retains both decoded `text` and `encoded_text`. Office carriage
return and protected-underscore escapes are decoded once. Other escape-shaped
content is kept literally with a blocking finding, so uncertain decoding cannot
silently change an identifier. Invalid numeric/Boolean encodings, duplicate cells
or conflicting row addresses are rejected.

Formula expressions, cached results and shared/array metadata are retained, but
not evaluated. Formula caches can be stale. Hidden material, unresolved display
formats, error cells and other declared cell risks remain blocked. External links
are not refreshed; embedded macro payloads are retained without execution.
Workbook grids remain cell inventories. The app does not claim to reconstruct
every business table or worksheet heading hierarchy from formatting.

Word comments remain supplemental, blocked material. A reviewer's proposed dose
must not become an approved value merely because it occurs in a comment. Tabs
and breaks in headers, footers and comments preserve boundaries between values.
Native footnote/endnote array references use array indices, independently of the
note ID. Notes and dependent passages remain blocked where note scope has not
been reconstructed. Nested Word table text survives in the raw AST and parent
cell, but uncertified nested grid relationships block the affected table. A
header-only document receives an explicit empty-body error.

An eligible record means that the implemented checks found no blocking risk. It
does not mean independently verified truth. These checks cannot detect every
omitted object or incorrect heading relationship.

## Corner-case coverage

Public inputs establish behavior on real files. Controlled Office packages
exercise specific boundary conditions and are counted separately. No generated
PDF is used in the fresh Office evaluation.

| Case | Evidence or behavior | Remaining limit |
| --- | --- | --- |
| Several worksheets, sparse rows, merged cells and native formulas | Seven public workbooks; controlled cell/span tests | No inferred semantic table or calculated result |
| GTINs and leading zeros | Public UDI workbook plus identifier regressions | Numeric identifiers cannot regain zeros already lost by the authoring application |
| Dates, percentages and number formats | Native literals/formats retained; controlled 1904 epoch | Exact Excel display rendering is not implemented |
| Formula zero versus missing cache; shared formulas | Controlled original-XML assertions | Cache freshness and dependency correctness remain unknown |
| Escape-shaped strings, CRs and literal underscores | Controlled raw/decoded assertions and blocking checks | Unrecognized escape encodings stay unverified |
| Invalid numbers, Boolean encodings and conflicting row/cell addresses | Controlled explicit-rejection tests | Invalid files need a corrected source/export |
| Hidden rows, sheets, errors and unsupported worksheet schemas | Controlled visibility/schema and Q/A-gating tests | Full UI/filter/pivot/conditional-format state is not reconstructed |
| Workbook charts, drawings, external links and macros | Retained original and findings; controlled no-network test | No chart transcription, link refresh or macro execution |
| Native Word headings, forms and merged cells | Health Canada ITA and NHS public forms; native origin-cell tests | Inferred heading scope can be wrong; nonempty merged origins emit once |
| Word tabs, breaks, comments and non-contiguous note IDs | Controlled exact-text, native-reference and gating assertions | Comment/note content is not automatically certified body text |
| Nested Word tables and empty body | Controlled preservation and blocking tests | Nested relationships and image-only body text need another route |
| Floating text boxes and tracked/embedded content | Public NHS DOCX remains blocked; original XML retained | Visible-state completeness is not solved |
| Binary DOC headers, floating titles and body tables | Public serious-breach form reproduces a known omission | Whole native DOC result remains blocked |
| Same document direct and inside ZIP | Ten unmodified public originals; canonical content and citation-location comparison | Generation/citation IDs intentionally include archive context and differ |
| Unsafe ZIP paths, duplicate names, links, encrypted/corrupt entries and budgets | Existing package/archive tests and explicit inventories/rejections | Nested archives are not expanded; exceeding budgets requires a different intake route |

Encrypted Office files, legacy XLS, XLSB, strict/unsupported OOXML namespaces,
unsupported embedded formats and arbitrarily damaged files are not universal
success cases. They need an approved compatible export or explicit rejection.
Resource limits are listed in [multi-format validation](MULTI_FORMAT_VALIDATION.md).

## Fresh public results

The [pinned source manifest](../benchmarks/office_split/sources.json),
[execution report](../benchmarks/office_split/measured/execution.json) and
[summary](../benchmarks/office_split/measured/summary.json) describe ten original
public files: seven XLSX, two DOCX and one DOC. Nine match the older source hashes.
The publisher changed the J&J workbook, so the new version has its own hash/path
and is not compared as though it were the older bytes.

The fresh run checked 3,734 populated workbook cells, including 687 formula cells,
and retained 405 merged ranges. A second decoder found no checked mismatches.
It also checked 3,774 passage citation ranges and 3,978 native Office locations
without contract failures. The ten direct extractions match their ZIP-member
versions after normalizing archive provenance; actual archive provenance and
original-byte hashes are checked separately. The generated ZIP is an integration
container of the same originals, not an additional independent public sample.

The run produced 456 retrieval records, 212 blocked. The public binary DOC and
the text-box DOCX remain fully blocked. The other blocks include formula/cache,
display and visibility risks. These counts measure preservation and implemented
gates, not a document accuracy percentage. The fresh run does not repeat the
historical 100-PDF corpus or full DWG inference.

Run instructions are in [the Office benchmark](../benchmarks/office_split/README.md).
The split checks record 215 passed / 134 skipped on the ZIP branch, and
279 passed / 134 skipped on the CAD branch. Skips require the older PDF corpus or
its evaluated artifacts, which are absent in this environment. They are not
passes. [Verification details](../benchmarks/office_split/measured/verification.json)
separate these checks from historical reports.

## Retrieval handoff

Keep the supplied `retrieval.jsonl` fields and `citations.jsonl` registry with
their extraction generation. Index only the records your Q/A eligibility policy
permits, and return citation IDs from the retrieved generation. For Word,
citations identify the document/section title and native AST/XML location. For
Excel, citations include `worksheet` and `worksheet_cell`. A worksheet name is
context, not a certified business heading. ZIP records also carry
`container_provenance`; changing it intentionally changes generation and citation
IDs. Do not display an invented PDF page for either native Office format.
See [the OpenSearch handoff](OPENSEARCH_HANDOFF.md).

Primary format references: Microsoft's
[SpreadsheetML escape notes](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-oi29500/d34ae755-c53f-4a44-a363-c6dd3ee018a4),
[Word comments](https://learn.microsoft.com/en-us/office/open-xml/word/how-to-retrieve-comments-from-a-word-processing-document)
and [Word tab characters](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.wordprocessing.tabchar?view=openxml-3.0.1).
