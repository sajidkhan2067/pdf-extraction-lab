"""Additional risks and scoped corrections to the historical 105-case register.

Each new tuple is (challenge, acceptance criteria). Listing a case never claims
that its acceptance criteria were tested. Original public sources are required.
"""

BASE_COMMIT = "d01314dc992dd38229bb6fd913295f38cab97a2a"

# Group, priority, then (challenge, required source-backed acceptance).
ADDITIONS = [
    (
        "PDF representation and visibility",
        "P0",
        [
            (
                "File extension, MIME and actual content disagree",
                "Reject or route by validated content; never mark a non-PDF upload as successful PDF extraction.",
            ),
            (
                "PDF has a header but no readable physical pages",
                "Return an explicit unreadable/empty-file outcome, without a complete extraction manifest.",
            ),
            (
                "Incremental updates retain older revisions of the same objects",
                "Compare against the latest rendered revision; do not index superseded values as current body content.",
            ),
            (
                "Text consists of vector outlines with no usable text layer",
                "Recognize the lack of usable native glyphs; compare OCR against an independently transcribed visible region.",
            ),
            (
                "Valid-looking Unicode maps to the wrong visible digits",
                "Exact critical digits must agree with the rendered source even when character-quality diagnostics look normal.",
            ),
            (
                "Ligatures and compatibility normalization change source strings",
                "Retain the original string alongside normalized search text; verify symbol, identifier and unit distinctions.",
            ),
            (
                "ActualText, tag text and visible glyphs disagree",
                "Retain distinct evidence channels and surface disagreement; do not silently treat replacement text as visible truth.",
            ),
            (
                "A stale hidden OCR layer disagrees with the scanned image",
                "Compare visible text and native evidence; gate contradictory values and retain the source crop.",
            ),
            (
                "A drawn black rectangle covers still-extractable native text",
                "Keep covered native text out of automatic visible-content answers; surface unresolved visibility rather than guessing.",
            ),
            (
                "Clipping masks hide text that remains in the content stream",
                "Validate extracted regions against the visible clip and preserve the reason for excluded hidden text.",
            ),
            (
                "Transparency, white-on-white text or paint order hides glyphs",
                "Distinguish visible content from hidden diagnostic evidence; a native string alone cannot certify visibility.",
            ),
            (
                "Widget appearance and stored field value disagree",
                "Retain both appearance/state and value with their field association; require review on contradiction.",
            ),
            (
                "UserUnit, shear or text-level rotation changes coordinates",
                "Compare source highlights with rendered glyph regions across transformations; reject invented alignment.",
            ),
            (
                "One physical sheet contains a two-page spread or booklet",
                "Preserve physical-sheet identity while ordering logical regions; do not invent physical PDF pages.",
            ),
        ],
    ),
    (
        "Layout, scope and association",
        "P0",
        [
            (
                "Landscape page occurs inside a continuing portrait section",
                "Check section continuity and exact source coordinates across the orientation change.",
            ),
            (
                "Column count changes within one page",
                "Source-reviewed order follows each one-, two- or three-column region without interleaving unrelated paragraphs.",
            ),
            (
                "Book gutter, bleed-through or shadows resemble a column boundary",
                "Check the complete visible text and its order; report unreadable regions instead of silently dropping them.",
            ),
            (
                "A floating figure splits a paragraph into several wrapping regions",
                "Reconstruct paragraph order while keeping figure labels separate; cite every contributing region.",
            ),
            (
                "Publisher branding or repeated cover text outranks the actual title",
                "Match the manually identified title and retain competing candidates and title evidence for review.",
            ),
            (
                "A multiline heading is split into several parser blocks",
                "Preserve the full heading and its descendants without creating spurious sibling sections.",
            ),
            (
                "Bold prose or an inline label is promoted to a section heading",
                "Compare the heading tree with source annotation; keep the remaining paragraph in its correct scope.",
            ),
            (
                "Negation or a conditional qualifier is lost at a line/page break",
                "Retain exact negation and qualifier text with the fact it modifies; a fluent opposite statement must fail.",
            ),
            (
                "A truncated or hyphenated heading changes subsequent section scope",
                "Check both heading text and all affected membership boundaries against source-reviewed scope.",
            ),
            (
                "Appendices or references restart a numbering scheme",
                "Distinguish numbering scopes and prevent a later section from inheriting an unrelated earlier parent.",
            ),
            (
                "Footnote anchor and explanation are in different columns or pages",
                "Retain the anchor-to-note relation and both source locations; do not append the note to unrelated prose.",
            ),
            (
                "Bibliography columns and DOI links resemble normal body sections",
                "Keep references and link evidence identifiable; validate order and prevent accidental section-state changes.",
            ),
            (
                "List items continue over pages with repeated or missing numbering",
                "Preserve list nesting, item identity and continuation without fabricating missing steps.",
            ),
            (
                "Code or equation indentation is interpreted as ordinary prose",
                "Retain meaningful line structure and source type; unverified semantics remain reviewable.",
            ),
        ],
    ),
    (
        "Table continuity and meaning",
        "P0",
        [
            (
                "A table spans many pages and crosses parser-batch boundaries",
                "Compare all annotated rows, cells, headers and source pages before and after every batch boundary.",
            ),
            (
                "A continued table changes width, header depth or units",
                "Join only with supported schema correspondence; retain changed units and flag ambiguous fragments.",
            ),
            (
                "A row splits across pages while the second fragment repeats its key",
                "Associate fragments only with source evidence; distinguish a continued row from a distinct duplicate-key row.",
            ),
            (
                "Two nearby unrelated tables reuse the same caption identifier",
                "A negative source pair must remain separate even if caption text, column count and position match.",
            ),
            (
                "Continued-table columns are reordered rather than merely resized",
                "Verify value-to-header correspondence; do not append rows by positional column count alone.",
            ),
            (
                "Uncaptioned continuation is interrupted by prose or a full-page figure",
                "Retain unjoined fragments unless source evidence supports identity and schema; no silent cross-table merge.",
            ),
            (
                "Table notes or a spanning explanation are mistaken for data rows",
                "Preserve note scope separately from data and totals; no spurious numeric record should be created.",
            ),
            (
                "Blank, ditto and carry-forward cells have different meanings",
                "Keep original missingness markers; infer inherited values only as separately labelled, reviewed derivations.",
            ),
            (
                "One cell contains paired option/value lists of unequal length",
                "Retain the original pairing evidence and flag ambiguity rather than aligning lists by guessed order.",
            ),
            (
                "Repeated group headings or subtotals are removed as duplicate headers",
                "Source-reviewed group boundaries, subtotal roles and all original values remain available.",
            ),
            (
                "Units come from a row group, caption or remote footnote",
                "Every value carries the supported unit scope and source; missing scope remains explicitly unknown.",
            ),
            (
                "A footnote changes a denominator, population or measurement definition",
                "Associate the qualifier with all affected values; numeric equality without its qualifier must not pass.",
            ),
            (
                "A matrix has interacting row groups and nested column groups",
                "Validate the full row-group/header path for every annotated cell, including blank header intersections.",
            ),
            (
                "Duplicate row keys make horizontal-panel alignment ambiguous",
                "Withhold the join when keys are not unique or contexts differ; preserve both original panels.",
            ),
            (
                "An oversized table cannot be expanded into a dense grid",
                "Retain sparse source cells and an explicit unsupported-size outcome; bound memory and report partial structure.",
            ),
            (
                "A table mixes raster cells with native text cells",
                "Compare all regions against the rendered source and avoid duplicate OCR/native values or missing cells.",
            ),
            (
                "Diagonal or vertical headers cross several merged cells",
                "Verify header association and spans from source geometry; ambiguous roles remain flagged.",
            ),
            (
                "All numeric tokens are correct but attached to the wrong cells",
                "Cell-by-cell value, row, column, group, unit and source association must match gold; token overlap alone fails.",
            ),
        ],
    ),
    (
        "Critical values, language and symbols",
        "P0",
        [
            (
                "A faint decimal point turns 10.0 into 100",
                "Compare exact visible digits and punctuation for critical values; totals or plausible ranges do not certify them.",
            ),
            (
                "O/0, I/l/1, B/8 or S/5 are confused in identifiers",
                "Compare exact source identifiers including check digits where defined; never silently substitute similar characters.",
            ),
            (
                "Leading zeros and significant trailing zeros are dropped",
                "Keep raw identifiers and decimal strings exactly; typed conversion must remain separate and explicit.",
            ),
            (
                "Inequalities, plus/minus, powers and scientific exponents change meaning",
                "Preserve the full expression and its source relationship; unverified math cannot become a scalar answer.",
            ),
            (
                "Micro/milli prefixes or superscript unit powers are lost",
                "Verify value and unit together, including prefix case and powers; do not silently normalize different units.",
            ),
            (
                "Parentheses mean a negative number, interval or reference",
                "Retain the raw string until context establishes its role; avoid unconditional numeric coercion.",
            ),
            (
                "Zero, not reported, not applicable, blank and dash are conflated",
                "Preserve each source missingness state and prevent missing values from being indexed as zero.",
            ),
            (
                "A dose or range is separated from its compound unit across lines",
                "Keep both bounds, qualifiers and the complete unit associated with the same source fact.",
            ),
            (
                "Ambiguous dates and version numbers are parsed as measurements",
                "Keep original date/version strings and record interpretation separately; no unstated locale assumption.",
            ),
            (
                "English narrative contains a foreign-language table",
                "Apply the configured metadata-only policy to the foreign body and retain title/caption evidence; test actual embedding text for leakage.",
            ),
            (
                "Short labels and mixed locales defeat document-level language detection",
                "Use explicit unknown/mixed states and reviewed policy; do not infer body-language eligibility from a few English words.",
            ),
            (
                "Inline superscripts, subscripts or chemical notation lose attachment",
                "Retain exact source regions and semantic uncertainty; flattened text is not certified formula or chemical meaning.",
            ),
        ],
    ),
    (
        "Visual and scientific content",
        "P1",
        [
            (
                "A formula model omits an entire line or term",
                "Original text and source image survive; omitted source literals are flagged where detectable, and unreviewed formulas remain gated.",
            ),
            (
                "A chart uses log scales, dual axes or colour-dependent legends",
                "Validate axes, scale, series and extracted points together; retain only a crop when semantic extraction is unsupported.",
            ),
            (
                "A medical image or screenshot carries unextracted text and labels",
                "Keep the image and its caption as evidence; distinguish visible text extraction from interpretation of medical image content.",
            ),
            (
                "Flowchart meaning depends on arrows and decision branches",
                "Retain node/edge and branch-label relationships or declare semantics unsupported; label text alone cannot certify the process.",
            ),
            (
                "Barcode or QR identifier disagrees with printed UDI text",
                "Keep both decoded and printed evidence with source regions and flag disagreement; no automatic choice of one value.",
            ),
            (
                "Signature, handwritten date or stamp is mistaken for verified status",
                "Retain the visual mark and transcription uncertainty; do not infer identity, approval or current document validity.",
            ),
        ],
    ),
    (
        "Provenance, retrieval and execution",
        "P0",
        [
            (
                "A title or section citation points outside its true source scope",
                "Source-reviewed title, heading path and cited regions agree; valid page bounds alone are insufficient.",
            ),
            (
                "A joined row or cell has evidence on more than one page",
                "Keep every original fragment location and do not assign the combined content only to its first page.",
            ),
            (
                "Merged PDFs restart printed labels and document title context",
                "Keep physical positions unique and expose logical-document boundaries and duplicate printed labels without guessed lookup.",
            ),
            (
                "The same filename is uploaded with revised content",
                "A changed digest creates a new extraction generation; stale vectors and metadata cannot masquerade as the revision.",
            ),
            (
                "Cached parsing uses different models, OCR options or preprocessing",
                "Record effective model/configuration fingerprints and invalidate incompatible checkpoints; test missing-model fallback explicitly.",
            ),
            (
                "Timeout or worker death leaves partial output looking complete",
                "Report page/region completion accurately, retain evidence and block affected answers; resume must not duplicate or omit content.",
            ),
            (
                "The parser and source renderer disagree about pages or visible regions",
                "Surface the discrepancy and do not certify alignment merely because conversion returned success.",
            ),
            (
                "Device, model revision or numerical nondeterminism changes extraction",
                "Pin assets and compare independent runs by source assertions; do not infer parity from software version alone.",
            ),
            (
                "Chunking separates a value from its unit, negation or qualifying note",
                "Validate answerable facts in the actual retrieval export with all qualifiers and source associations intact.",
            ),
            (
                "Partially selected pages or metadata-only content become full-content vectors",
                "Retrieval manifests expose partial scope and the configured content policy; embedding inputs contain no excluded body.",
            ),
            (
                "A rotated scan combines a split row, missing headers and a batch boundary",
                "Use an original compound-case source with independent row/header/page gold; fail ambiguous joins and preserve incomplete scope.",
            ),
        ],
    ),
    (
        "Page region grids and reading order",
        "P0",
        [
            (
                "Independent text panels form a grid of rows and columns",
                "Source-reviewed panel identity and row-first or column-first order agree; do not interpret the grid automatically as a data table.",
            ),
            (
                "Short aligned text rows are prose, addresses or author affiliations",
                "Classify and order each region with source evidence; alignment alone must not create table cells or join unrelated lines.",
            ),
            (
                "Independent articles occupy neighbouring columns",
                "Keep each article's title, paragraphs and local flow separate; do not continue one article into an unrelated column.",
            ),
            (
                "Repeated full-width bands interrupt otherwise separate columns",
                "Check reading order around every heading, abstract, figure and table band; do not apply one global left-to-right or top-to-bottom sort.",
            ),
            (
                "Several reading flows coexist inside one page region",
                "Retain flow membership and supported order edges; cross-flow text must not be merged solely by proximity.",
            ),
            (
                "Row-first and column-first reading orders are both plausible",
                "Retain region identities and expose unresolved order for review; do not label an arbitrary flattening as verified.",
            ),
            (
                "Gaps, indents and short wrapped lines resemble separate rows",
                "Source-reviewed line-to-paragraph grouping preserves the intended sentence, qualifier and list membership.",
            ),
            (
                "A mathematical matrix resembles an ordinary data-table grid",
                "Retain matrix/formula identity and source geometry; do not assert numeric table semantics from alignment alone.",
            ),
        ],
    ),
]

UPDATES = {
    "C008": {
        "status": "not_validated",
        "handling": "Reader recovery warnings exist for M038/M044/M053/M059, but the recorded summaries do not establish this specific corrupt-xref/truncated-stream test. It remains unvalidated.",
        "evidence": ["results/backend_validation.json"],
    },
    "C009": {
        "status": "source_observed",
        "handling": "Reader-warning retention and native inspection were checked; repaired content completeness is not certified.",
        "evidence": ["results/backend_validation.json", "tests/test_local_engines.py"],
    },
    "C010": {
        "status": "source_observed",
        "source_id": "M005",
        "handling": "Attachment presence is observed and flagged. Recursive attachment extraction remains unsupported.",
        "evidence": ["results/production_selected_checks.json"],
    },
    "C011": {
        "status": "source_observed",
        "source_id": "M005",
        "handling": "Optional-layer presence is observed and flagged. Alternate visibility states are not semantically validated.",
        "evidence": ["results/production_selected_checks.json"],
    },
    "C013": {
        "status": "spot_checked",
        "handling": "Three original DOCX files parsed with local Anydoc; selected heading/table counts, title, spans and native provenance checked. Arbitrary Word features remain unvalidated.",
        "evidence": ["results/office_validation.json", "tests/test_local_engines.py"],
    },
    "C014": {
        "status": "spot_checked",
        "handling": "One original legacy DOC parsed locally through Anydoc with three tables. LibreOffice belongs only to the optional Docling route. This is not full legacy-Word fidelity.",
        "evidence": ["results/office_validation.json", "tests/test_local_engines.py"],
    },
    "C018": {
        "handling": "Selected research-paper column-order anchors pass after preserving Docling traversal. Arbitrary multi-column layouts remain unvalidated.",
        "evidence": ["benchmarks/research_papers/measured/final_evaluation.json"],
    },
    "C022": {
        "status": "not_validated",
        "handling": "Rotated scan geometry was checked at 90/270 degrees, but the recorded rotated sources have zero native characters. Rotated native-text extraction remains unvalidated.",
        "evidence": ["results/backend_validation.json", "tests/test_local_engines.py"],
    },
    "C023": {
        "status": "spot_checked",
        "source_id": "M023",
        "handling": "Selected printed-number OCR on five rotated scanned pages in M023/M024 was source checked. Full scan-body and table fidelity remains unvalidated.",
        "evidence": ["results/pagination/evaluation.json"],
    },
    "C025": {
        "status": "spot_checked",
        "source_id": "M010",
        "handling": "Original M010 CropBox and display dimensions plus coordinate checks passed. Hidden/clipped content semantics are not thereby certified.",
        "evidence": ["results/backend_validation.json", "tests/test_local_engines.py"],
    },
    "C028": {
        "status": "unresolved",
        "handling": "PRISMA numbered-box scope can leak into following text. Version 0.4.3 flags and gates affected paths; correct general box-boundary recovery remains unresolved.",
        "evidence": ["docs/RESEARCH_PAPER_VALIDATION.md"],
    },
    "C033": {
        "evidence": ["benchmarks/research_papers/measured/final_evaluation.json"],
        "handling": "Selected heading/paragraph relationships pass in MedTech and research papers. Entire section trees have not been exhaustively gold-scored.",
    },
    "C054": {
        "evidence": ["benchmarks/research_papers/measured/final_evaluation.json"],
        "handling": "Selected LISA and PRISMA continuations preserve original cell pages. These do not certify all repeated-header continuations.",
    },
    "C057": {
        "handling": "Primary parser still misses Advanta Table 5. A selected reviewed visual alternative recovered this example; arbitrary watermarked tables remain unresolved.",
        "evidence": ["results/production_selected_checks.json"],
    },
    "C058": {
        "handling": "Selected native RAG subrows were recovered with exact glyph/row evidence. DARCO primary option relationships still flatten; reviewed visual selection only corrected the specific tested page.",
        "evidence": [
            "benchmarks/research_papers/measured/final_evaluation.json",
            "results/production_selected_checks.json",
        ],
    },
    "C090": {
        "handling": "Selected joined LISA cells retain page 5 and PRISMA item 24a retains page 8. Arbitrary split-cell source alignment is not certified.",
        "evidence": [
            "benchmarks/research_papers/measured/final_evaluation.json",
            "results/production_selected_checks.json",
        ],
    },
    "C091": {
        "status": "spot_checked",
        "handling": "Physical pages, PDF labels and printed candidates are separate; 12 selected rendered-source checks passed. Detector counts over 2,103 pages are not all-page numbering accuracy.",
        "evidence": ["results/pagination/evaluation.json"],
    },
    "C096": {
        "status": "not_validated",
        "handling": "M027/M033 retain 116/297 form/annotation blocks. Counts do not establish the specific checkbox/off/hidden-state cases or their semantics, which remain unvalidated.",
        "evidence": ["results/backend_validation.json", "tests/test_local_engines.py"],
    },
    "C099": {
        "status": "unresolved",
        "handling": "Four optional formula candidates were produced; one lost a constraint line. Candidates remain gated. Chemical/reaction semantics are unvalidated.",
        "evidence": ["benchmarks/research_papers/measured/formula_execution.json"],
    },
    "C164": {
        "status": "unresolved",
        "priority": "P0",
        "handling": "Observed TableFormer page-6 candidate omits the line containing 512; version 0.4.3 retains source text and reports the missing numeric literal. This is a detected remaining model defect.",
        "evidence": ["benchmarks/research_papers/measured/formula_execution.json"],
    },
}

GROUP_ACCEPTANCE = {
    "Input and representation": "A valid original source produces complete accounted page scope, or an explicit unsupported/failed outcome; compare visible content and native evidence where they differ.",
    "Page layout and reading order": "Independently annotated regions, paragraph order and source coordinates must match for the selected originals; all omitted or ambiguous regions remain explicit.",
    "Headings and document scope": "Compare heading text, parent/child edges and the exact source range of every selected paragraph/table; test both correct continuation and incorrect-continuation rejection.",
    "Tables and relationships": "Check table detection, row/column spans, every annotated value/header/unit relation, join identity and original cell pages separately; plausible tokens do not establish structure.",
    "Text, values and OCR": "Compare raw source transcription and exact critical values, identifiers, punctuation and unit scope; retain uncertainty and prohibit unstated correction or coercion.",
    "Evidence and operational limits": "Compare exported citations, scope, versions and completion/review states with actual source and execution evidence; unavailable content cannot be certified or invented.",
}

# These require independent original-document gold, not generated PDF mutations.
SCENARIOS = [
    (
        "X001",
        "Rotated scan with three columns, a sidebar and running headers",
        ["C023", "C019", "C028", "C041"],
    ),
    (
        "X002",
        "Long continued table with reordered columns and footnote units",
        ["C134", "C138", "C144", "C145"],
    ),
    (
        "X003",
        "Repeated table number after an appendix/document numbering restart",
        ["C137", "C129", "C172"],
    ),
    (
        "X004",
        "Split table row with duplicate keys and paired option lists",
        ["C066", "C136", "C142", "C147"],
    ),
    (
        "X005",
        "Valid native digits conflict with a hidden layer and covered text",
        ["C110", "C113", "C114", "C116"],
    ),
    (
        "X006",
        "English report with a non-English scanned table and short labels",
        ["C084", "C085", "C161", "C162"],
    ),
    (
        "X007",
        "Rotated two-page spread with changing columns and a cropped page",
        ["C119", "C121", "C022", "C025"],
    ),
    (
        "X008",
        "Merged documents with duplicate printed numbers and restarted scopes",
        ["C091", "C172", "C044"],
    ),
    (
        "X009",
        "Multiline formula candidate mixed with prose and source-scope ambiguity",
        ["C099", "C164", "C133", "C170"],
    ),
    (
        "X010",
        "Long-table batch failure followed by resume with a changed source/config",
        ["C134", "C174", "C175", "C173"],
    ),
    (
        "X011",
        "Correct numeric tokens with wrong headers and detached qualifiers",
        ["C151", "C144", "C145", "C178"],
    ),
    (
        "X012",
        "Huge PDF with embedded attachments, oversized tables and worker failure",
        ["C010", "C104", "C148", "C175"],
    ),
]
