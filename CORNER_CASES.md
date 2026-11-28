# Corner-case catalogue

This is a broad failure catalogue, not an exhaustive proof. A public document containing a pattern does not establish correct extraction of that pattern. 'Spot checked' covers only the selected assertions in manual_checks.json. 'Unit only' uses model objects or API rules, never generated PDF fixtures. Untested combinations remain untested.

## Input and representation

| ID | Challenge | Evidence state | Handling or boundary |
| --- | --- | --- | --- |
| C001 | Born-digital PDF | source observed; M004 | Native evidence and structured layout parsing. |
| C002 | Image-only scanned PDF | spot checked; M023 | Rendered OCR; selected identifier checked against source. |
| C003 | Native text over a large decorative background | source observed; M021 | Independent OCR disagreement; extra OCR text remains a known problem. |
| C004 | Document mixing visible content and black bands | source observed; M017 | Dark-band review hint; no inference of blacked-out content. |
| C005 | XFA placeholder page | source observed; M026 | Embedded XML recovery, explicitly partial. |
| C006 | Encrypted PDF with a correct password | not validated | Password path implemented; no public password fixture used. |
| C007 | Encrypted PDF with missing or wrong password | not validated | Explicit password-required error; not public-corpus tested. |
| C008 | Corrupt xref or truncated object stream | not validated | Reader errors and repaired-file warning; no damaged public source benchmark. |
| C009 | Damaged but reader-repairable PDF | not validated | Repair status reported; cannot certify recovered objects. |
| C010 | Embedded PDF portfolio or attachments | not validated | Attachment count reported; no recursive parsing. |
| C011 | Optional content layers | not validated | Layer existence reported; visibility-dependent content needs review. |
| C012 | Tagged PDF logical structure conflicts with visible layout | not validated | Not a validated tag-tree fidelity implementation. |
| C013 | Native DOCX headings and tables | not validated | Docling adapter implemented; this corpus contains only public PDFs. |
| C014 | Legacy binary DOC | not validated | LibreOffice required; not executed here. |
| C015 | Empty or unsupported upload | unit only | HTTP input validation checked without generating a PDF. |
| C016 | Malformed or excessive table dimensions | unit only | Allocation bound and original-cell retention checked with model objects. |

## Page layout and reading order

| ID | Challenge | Evidence state | Handling or boundary |
| --- | --- | --- | --- |
| C017 | Single-column narrative | source observed; M017 | Page-local layout with document-wide section state. |
| C018 | Two-column text with tables and figures | spot checked; M012 | Selected left-before-right ordering checked on page 4. |
| C019 | Three or more interleaved text columns | not validated | Recursive gutter logic exists; no independent public gold check. |
| C020 | Landscape tabular pages | source observed; M036 | Displayed page geometry retained. |
| C021 | Mixed page sizes in one file | not validated | Each page carries its own size; no separate gold case. |
| C022 | Rotated native pages | not validated | Rotation mapping implemented; no public gold case in this run. |
| C023 | Rotated scanned text | not validated | OCR routing; independent quality may flag failure; no public gold case. |
| C024 | Skewed or warped scans | not validated | No certified deskew or dewarping implementation. |
| C025 | CropBox differs from MediaBox | not validated | Reader display geometry used; no public gold coordinate test. |
| C026 | Figure inserted into a text column | source observed; M012 | Retained source crop; chart semantics remain unverified. |
| C027 | Full-width table among text | source observed; M011 | Spanning bands preserved while ordering column regions. |
| C028 | Sidebar or floating callout overlaps body | not validated | Geometric ordering can be ambiguous; no certified relation graph. |
| C029 | Vertical marginal text or printer marks | source observed; M012 | Retained source; may be excluded as furniture imperfectly. |
| C030 | Background graphics resemble characters | source observed; M021 | Known extra-text defect; source review required. |
| C031 | Large blank gaps | source observed; M004 | Blank space does not itself create a section. |
| C032 | Overlapping text layers or exact duplicate glyphs | not validated | Not exhaustively deduplicated; underlying page evidence retained. |

## Headings and document scope

| ID | Challenge | Evidence state | Handling or boundary |
| --- | --- | --- | --- |
| C033 | Numbered section and subsection paths | spot checked; M014 | Selected table inherits the 1.3 heading scope. |
| C034 | Roman-numbered sections | source observed; M006 | Parser levels and outline hints; complete hierarchy not gold-scored. |
| C035 | Unnumbered styled headings | source observed; M004 | Model heading classification and hierarchy stage enabled. |
| C036 | Section continuing across parser batches | spot checked; M017 | Subsection 1.4 on physical pages 8 and 9 checked. |
| C037 | Section continues over several physical pages | source observed; M014 | Global state persists until another heading; arbitrary parentage still unverified. |
| C038 | Forty-page uninterrupted section state | unit only | State logic tested using model objects, not generated PDFs. |
| C039 | Excluded pages may contain missing headings | unit only | Context reset at unprocessed gaps; no invented parent continuity. |
| C040 | Table of contents mistaken for header rows | spot checked; M004 | Contents entries retained after role repair. |
| C041 | Running header resembles a section title | source observed; M011 | Repeated margin text and parser furniture labels suppressed. |
| C042 | Visible heading partially lost to OCR | spot checked; M017 | The specific Annual-progress heading was recovered through rendered OCR routing and source checked. |
| C043 | Section label inside a form grid | unresolved; M001 | Preserved cell plus warning; nested scope not automatically reconstructed. |
| C044 | Two independent numbering schemes restart | not validated | No certified semantic disambiguation across appendices. |
| C045 | Heading implied by meaning without typographic cues | not validated | No general semantic heading oracle. |
| C046 | PDF bookmark points to the wrong visible heading | not validated | Exact-title outline hints only; bad bookmarks can still mislead. |
| C047 | Heading depth skips a level | source observed; M014 | A warning exposes missing parent levels; no fabricated heading title. |
| C048 | Paragraph continues across page break | spot checked; M014 | Pages 7 and 8 linked without replacing original blocks. |

## Tables and relationships

| ID | Challenge | Evidence state | Handling or boundary |
| --- | --- | --- | --- |
| C049 | Cover title mistaken for a small one-column table | unresolved; M004 | Title/table ambiguity is flagged; the source cells are retained rather than silently deleted. |
| C050 | Simple component/value table | spot checked; M005 | Selected decimal values and total checked. |
| C051 | Nested grouped column headers | spot checked; M006 | Selected mean/SD cells and header associations checked. |
| C052 | Merged cells spanning multiple columns | spot checked; M011 | Drawn-grid agreement repairs selected profile settings. |
| C053 | Row-spanning header cells | source observed; M011 | Native vector-grid spans retained where dimensions and text agree. |
| C054 | Repeated headers across adjacent pages | spot checked; M014 | A specific UDI continuation assembled with per-cell source pages. |
| C055 | Continuation without repeated headers | unresolved; M036 | Aligned fragments flagged; automatic merge withheld. |
| C056 | Very dense multi-page fourteen-column schedule | unresolved; M020 | Layout and vector grid disagree; affected chunks blocked for Q/A. |
| C057 | Watermark prevents table structure detection | unresolved; M005 | Table 5 omission flagged even though text coverage is high. |
| C058 | Multiple options or subrows flattened in one cell | unresolved; M004 | Short/long alternatives flagged; pair mapping remains unverified. |
| C059 | Blank form grid with no recovered cells | source observed; M001 | Source region retained as a finding, not an empty logical data table. |
| C060 | Header-only form awaiting user values | source observed; M027 | No values invented for blank fields. |
| C061 | Key/value grid misclassified as column headers | source observed; M014 | Generic model header roles can be wrong; complete form semantics unverified. |
| C062 | Long identifiers wrapped over several lines | source observed; M007 | Raw strings and cell evidence retained; full identifier precision not scored. |
| C063 | More than one table on a page | source observed; M012 | Separate fragment identities and source boxes. |
| C064 | Table embedded within a figure or diagram | source observed; M012 | Source crop retained; model may use figure caption for the table region. |
| C065 | Horizontal panels with repeated row keys | not validated | Key-based assembly implemented; no public source gold case. |
| C066 | Row split across a page boundary | not validated | Blank-key ambiguity flags review; general row stitching not implemented. |
| C067 | Nested table inside a table cell | not validated | Not a certified nested-table representation. |
| C068 | Continuation after an intervening full-page image | not validated | Explicit continued marker required; not public gold-tested. |
| C069 | A second table reuses the same caption number | not validated | Caption, scope and gap checks reduce joins; no universal guarantee. |
| C070 | Borderless table indistinguishable from columns of prose | not validated | Learned table detection; vector fallback cannot establish its grid. |
| C071 | Internal group heading spans an entire table | source observed; M036 | Preserved as source cells; row role may remain ambiguous. |
| C072 | Table changes schema halfway through continuation | not validated | Schema conflict finding withholds merge. |
| C073 | Invalid spans and overlapping grid positions | unit only | Error findings retain original cells; model-object tests. |

## Text, values and OCR

| ID | Challenge | Evidence state | Handling or boundary |
| --- | --- | --- | --- |
| C074 | Decimal values with units in a header | spot checked; M005 | Selected values and microlitre header retained. |
| C075 | Trailing zero and mean/SD pairs | spot checked; M006 | Selected exact source strings checked. |
| C076 | Negative signs versus typographic minus | unit only | Explicit numeric parser and source strings; no float coercion. |
| C077 | Missing dash versus numeric zero | unit only | Missing remains distinct from zero. |
| C078 | Locale-ambiguous numbers | unit only | Ambiguous commas/decimals rejected by numeric conversion. |
| C079 | Inequalities, ranges and unit-bearing strings | unit only | Raw strings retained; simple numeric coercion rejects them. |
| C080 | Spaces inside a printed number | source observed; M020 | Raw evidence retained; strict conversion refuses ambiguous spacing. |
| C081 | Percentage, comparator and confidence range in one cell | source observed; M014 | Text retained; no certified semantic decomposition. |
| C082 | Degree symbols and symbol labels | source observed; M012 | Original text and source crop retained. |
| C083 | Scientific gene and variant identifiers | source observed; M007 | Selected columns checked, complete transcription not established. |
| C084 | Multiple languages in one document | source observed; M016 | Raw text retained without translation; language hints are heuristic. |
| C085 | Non-English scans without language packs | not validated | English OCR cannot certify them; install appropriate packs. |
| C086 | Tiny, blurred or severely compressed print | not validated | Quality diagnostics may flag it; no comprehensive public gold corpus. |
| C087 | Handwritten values or signature transcription | not validated | Source crop only; handwriting and identity are unverified. |
| C088 | Handwritten signature on an otherwise typed form | source observed; M023 | Retained visually, never treated as verified identity or transcription. |
| C089 | Correct alphabet but wrong native character mapping | not validated | Can evade bad-character tests; rendered comparison is imperfect. |

## Evidence and operational limits

| ID | Challenge | Evidence state | Handling or boundary |
| --- | --- | --- | --- |
| C090 | Cell still points to page 5 after merging | spot checked; M014 | Explicit original source-page assertion and browser inspection. |
| C091 | Printed pagination differs from physical page count | source observed; M017 | Citations use physical pages; printed numbers are source text. |
| C092 | Document is marked revoked or outdated | source observed; M005 | Source text preserved; corpus membership is not a clinical-use endorsement. |
| C093 | Document version and certificate dates | source observed; M021 | Source hashes prevent silent replacement; selected dates checked. |
| C094 | Conditional XFA visibility and computed fields | source observed; M026 | Explicit partial mode; calculations and hidden branches not executed. |
| C095 | XFA contains base64 images and scripts | source observed; M026 | Only text-bearing fields and dataset leaves read; image/script execution excluded. |
| C096 | AcroForm checkboxes with off or hidden states | not validated | Widget values exposed where supplied; all state semantics not gold-tested. |
| C097 | PDF annotations affect interpretation | not validated | Annotation content preserved; no complete editorial relationship graph. |
| C098 | Chart or isotherm values embedded in graphics | source observed; M012 | Crop and labels retained; scientific meaning not extracted as certified data. |
| C099 | Equation, chemical structure or reaction diagram | not validated | No certified formula or chemical-semantic extraction. |
| C100 | Document-wide source digest integrity | unit only | Every downloaded public PDF checked against its recorded SHA-256. |
| C101 | Upload, source preview and portable exports | unit only | API exercised with an actual public PDF. |
| C102 | Reviewer status survives reload and export | unit only | Persistence checked through the API and browser. |
| C103 | High token recall hides a structural failure | source observed; M005 | Documented counterexample: complete-looking text without Table 5 structure. |
| C104 | A thousand pages of full learned OCR/layout extraction | not validated | Bounded batches are implemented; this scale is not claimed as tested. |
| C105 | All private templates and every future corner-case combination | not validated | Public proxies cannot establish this coverage or universal accuracy. |
