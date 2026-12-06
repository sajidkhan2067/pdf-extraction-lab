# Multi-format extraction and validation

Version `0.5.2a1` extends the Docling branch with a native workbook adapter,
lossless scan wrappers and ZIP document batches. It also fixes duplicated Word
form chunks, restores corroborated printed barcode labels and improves a
constrained multi-page table join. There is no claim of universal accuracy.

## Intake and source locations

| Input | Extraction | Citation location | Limits |
| --- | --- | --- | --- |
| Direct PDF, including scans and Excel exports | Existing Docling layout/table path, native glyph checks and Tesseract checks | Original one-based physical PDF page, box and observed printed label | OCR and complex grids can remain wrong or blocked |
| DOCX | Local Anydoc AST plus retained Office XML parts | Native paragraph/table-cell reference | No invented PDF pages; text boxes, revisions and embedded content can block extraction |
| Binary DOC | Local Anydoc body/table recovery | Native AST reference | A public form lost its visible title; this path is explicitly blocked for automatic Q/A |
| XLSX, XLSM | Exact native cell inventory | Worksheet name and A1 cell address | No formula calculation, semantic header inference, chart interpretation or Excel display renderer |
| PNG, JPEG, TIFF, BMP, WebP | Lossless image embedding followed by the PDF pipeline | Source image frame plus PDF-wrapper page/box | Multi-frame input is supported for TIFF; animations are rejected |
| ZIP | Bounded inventory and separate supported-member jobs | Each member's own references plus archive/member hashes | Unsupported, nested, encrypted and unreadable members remain listed |
| Binary XLS | Explicit rejection | None | Export with an approved application to XLSX or a published PDF |

DOCX and XLSX are themselves ZIP packages, but they are routed to their native
document adapters. A user ZIP is never concatenated into one document. A failed
or unsupported member does not become fabricated text.

Other Docling capabilities are not automatically capabilities of this app.
PPT/PPTX, RTF, emails, arbitrary XML, CSV and other unspecified formats are not
enabled by this update. XLSM shares the OOXML reader but has no real public
macro-enabled workbook in this evaluation; macro execution is never performed.

## What changed

The native workbook adapter reads original OOXML strings, scalar literals,
formula definitions, cached results, number formats, merges, sheet names and
visibility. It retains the original package and `raw/workbook.json`. A stored
number is not silently relabelled as Excel's displayed percentage, date or
currency. Formula cells and unresolved display values are blocked for Q/A;
cached values are retained as unverified evidence. Shared/array formula metadata
is retained without pretending to expand or evaluate it. Exact original strings
and leading-zero text identifiers survive extraction.

The adapter accepts transitional SpreadsheetML. Unsupported workbook namespaces,
duplicate sheet names, duplicate cell addresses and invalid relationships are
rejected so an unsupported file cannot appear to have a successful empty or
conflicting cell inventory. Strict OOXML requires an approved compatible export.

The output is a **cell inventory**, not an inferred business table. Sheet names
provide section context; formatted worksheet titles and arbitrary header/data
relationships are not certified. Chart, drawing and unsupported sheet content
produce findings. Hidden cells/sheets are retained and gated. Filters, named
ranges, validation rules, comments, pivots, conditional formatting and external
refresh can change what an Excel user sees; the original package remains the
authority. No external relationship is fetched and no macro is run.

Scan inputs use `img2pdf 0.6.3` to preserve image pixels in a PDF container.
The original image, frame metadata and hashes are retained under `scan/`.
Each TIFF frame maps to exactly one PDF page. EXIF orientation is preserved;
the fixed 200-DPI presentation scale does not claim an original physical paper
size. Detected printed numbers remain observations. A wrapper page is not
presented as an original PDF page. A lossless wrapper does not make OCR lossless.

Word form grids retain their complete canonical cells and spans. Empty cells
and repeated references to the same merged origin no longer create separate
cell chunks. Headerless native Word form rows display their distinct nonempty
origins once. The original grid is preserved in JSON. On the public serious
breach form, cell chunks fell from 1,172 to 56. Its missing visible title now
produces a document-level Q/A block. The other public NHS DOCX with text boxes
also remains blocked. Exporting to DOCX/PDF is a route for another extraction
pass, not a promise of perfect conversion.

The printed GS1 label repair applies only to a matching native ruled grid.
It requires the same valid 14-digit GTIN in the model text, adjacent identifier
cell and native printed `(01)` label. Only OCR bar artifacts are removed;
identifier digits are never synthesized or substituted. Original parser cells
remain available. Unknown disagreements remain blocking.

Table continuation now uses visual boundary geometry when parser traversal
places a header date after the table. Repeated schemas, section context,
boundary alignment and distinct valid GTINs can support a tentative join even
when product keys are unsorted. It does not join arbitrary tables based on
similar headers alone, and the inferred join retains review findings.

Document-level errors now block both preview chunks and retrieval records
consistently. Native/model grid text disagreement is also a blocking risk.
Ordinary informational or warning findings do not automatically block everything.

## Public evidence

The [source manifest](../benchmarks/formats/sources.json),
[measured summary](../benchmarks/formats/measured/summary.json) and
[execution report](../benchmarks/formats/measured/execution.json) record:

| Evaluation | Measured result |
| --- | --- |
| Original public inputs | 18: seven XLSX, three ZIP, two DOCX, one DOC, one TIFF, three PDF and one legacy XLS |
| Completed primary text extractions | 14, including partial/blocked results |
| ZIP inventories | Three; two contain unsupported XML/schema material, one contains two PDFs |
| Archived PDF coverage | Only pages 1 and 2 of each PDF, four pages out of 620; full page metadata retained |
| Direct public PDFs | All 19 pages across three files, including a five-page scanned FDA submission and an eight-page NHS PDF exported by Excel PDFMaker |
| Workbook preservation | 3,734 populated cells, 687 formula cells and 405 merged ranges retained; zero checked decoder mismatches |
| Selected visual PDF facts | 12 of 12 checks passed |
| Public TIFF transcript | Exact match after whitespace normalization, one image |
| Publisher workbook/PDF consistency | 114 of 114 product/GTIN pairs match; six PDF fragments form one logical table |
| Citation contracts | 4,192 passage ranges, 2,979 native Docling references and 3,978 additional native Office locations checked; zero failures |
| Retrieval output | 728 records, 250 blocked |

Workbook preservation uses a second decoder of the same originals. It is not
independent human ground truth. The GTIN workbook and PDF are dated one day
apart; their matching identifier pairs are cross-publication consistency,
not a claim about every description, barcode image or product value. The
selected PDF checks and TIFF transcript provide narrow independent text checks.
No generated PDF is a benchmark input. LibreOffice renders of original Office
files were used internally to inspect visible omissions, not counted as public
PDF test documents.

The [direct Docling XLSX probe](../benchmarks/formats/measured/docling_xlsx_probe.json)
records the initial coverage differences, especially formula cells with blank
cached results. It is not a global accuracy ranking between libraries.
The [worksheet example](../benchmarks/formats/measured/worksheet_record_example.json)
shows the actual retrieval payload and native cell citations.
That example uses a 512-character embedding window with zero overlap to keep
the complete record small; the corpus run uses the normal 3,000-character limit.

A fresh [CAD regression](../benchmarks/formats/measured/cad_regression.json)
also reprocessed all 19 pinned public DWGs with the final software. It retained
all 1,058 native annotations, passed 52 selected external facts and preserved
the 999 eligible original annotations, with no citation failures. CAD's 215
blocked records remain blocked. The optional bridge still needs server setup
as described in [the CAD update](CAD_READER_GRID_UPDATE.md).

## Corner-case coverage and remaining limits

| Area | Public evidence or controlled regression | Remaining boundary |
| --- | --- | --- |
| ZIP member separation | Real two-PDF manufacturer archive; member hashes/citations | Not every archive type or recursive archive |
| ZIP paths and duplicates | Rejected absolute, parent, backslash, ambiguous and duplicate names; symlink test | This is bounded intake, not an OS sandbox |
| ZIP corruption and resume | Corrupt member listed while good member remains; source/member hash checks on resume | Damaged central directory can reject the whole archive |
| ZIP expansion | Entry, expanded-byte, per-member and compression limits | Encrypted members require a separate approved decryption step |
| ZIP unsupported content | Real EC XSD/XSL and NHS application-template XML archives | Inventory only; their schema/application semantics are not parsed |
| Word form spans | Public DOC/DOCX forms and merged-origin regression | Header roles can remain unknown |
| Word floating/revision content | Real text-box DOCX blocked; XML retained | Complete Word rendering, revisions, fields and arbitrary objects are not solved |
| Legacy Word | Missing visible title found in a public form; explicit block | Body/table recovery is partial, not full document coverage |
| Scalar Excel values | Seven public workbooks; exact original string/scalar inventory | Source-author mistakes and already rounded source numbers cannot be repaired |
| Excel formulas | 687 real formulas, missing-cache regression and original definitions | No recalculation, dependency validation or stale-cache certification |
| Excel formats and visibility | Public hidden cells, merges, leading-zero strings; percentage and Boolean regressions | Unsupported display formats, hidden content and formulas are gated |
| Excel drawings/structures | Public drawing findings; original package retained | Charts, shapes, pivots, arbitrary headers and rendered spreadsheet semantics remain limited |
| Scans and invisible text | Public FDA raster pages with existing text and numeric disagreement gates | Blur, handwriting, skew and unusual fonts remain fallible |
| Image frames and orientation | Real public TIFF transcript; controlled two-frame lossless embedding and JPEG EXIF tests | No animated-image interpretation or universal image-codec guarantee |
| Spreadsheet-to-PDF export | Original eight-page NHS Excel PDFMaker output | Two overlapping-cell findings remain; affected records stay blocked |
| Multi-page identifier table | Original six-page GTIN report with unsorted keys and native label repairs | Inferred continuation is still unverified; barcode images are not decoded |
| Citations and eligibility | Page/cell/frame/member checks and global error regression | Valid citation construction does not prove extraction correctness or answer entailment |

These tests cover concrete profiles and negative cases, not every possible file
that can be produced by Word, Excel, a scanner or a PDF writer. New documents
can have undetected errors. An eligible record means no blocking issue was
detected, not that the record is certified correct.

## Run and integrate

Install the updated project requirements. The new pure-local adapters add
`openpyxl 3.1.5` and `img2pdf 0.6.3`; package their dependencies in the container.
Existing approved offline Docling models and Tesseract language packs remain
necessary for the structured PDF/scan path. No document is uploaded to a hosted
parser or model service by these adapters.

```bash
python -m pip install -e '.[cad,dev]'
pdf-lab extract workbook.xlsx --output extracted-workbook
pdf-lab extract scan.tiff --output extracted-scan
pdf-lab extract bundle.zip --output extracted-bundle
./run.sh
```

The UI accepts the declared formats and shows a member inventory for ZIPs.
Open a member to inspect its document findings and citations. Leave PDF page
selection empty for a mixed-format ZIP; explicit selections apply to each
member, and native Office files reject invented PDF page selections. CLI ZIP
output has one `documents/member_NNNNN/` extraction per supported member and
an `archive_manifest.json` that lists failures and skipped members.

Limits: 100 MiB input/member, 2,000 ZIP entries, 512 MiB total expanded package,
50 selected documents per ZIP and no automatic nested expansion. Excess members
are listed rather than silently discarded. Workbooks allow 256 sheets,
100,000 populated cells, 500,000 stored cell nodes per sheet and 10 million
decoded characters. Scan wrappers allow 200 TIFF frames, 50 megapixels per frame,
200 megapixels total, a 120-second worker budget and 256-MiB PDF output cap on
POSIX. These limits do not qualify a specific AWS serverless deployment.

Re-extract and re-embed upgraded documents. `container_provenance` is a new
retrieval field with archive/member identity and is added to the strict
OpenSearch mapping. Update the existing mapping or create a new compatible
index before ingesting the new records. Switch on `source_derivation.kind`;
do not treat all derived files as CAD. Worksheet citations have no physical PDF
page; scan citations identify an image frame. Keep the correct original and
derived artifacts alongside each retrieval generation. The answer model should
return citation IDs from retrieved, eligible records, and the existing resolver
supplies the displayed title and exact location.
