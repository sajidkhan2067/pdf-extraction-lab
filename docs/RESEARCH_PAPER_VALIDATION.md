# Research-paper extraction validation

Recorded November 29, 2026, America/Regina. Version 0.4.3, based on private
repository parent `a9629422f97b4e69d67fb8dab2c0a35c54518daa` (0.4.2).

The application was run on six original public research papers, **82 full
physical pages**. All six completed through actual local Docling inference,
without native parser fallback. The selected source-reviewed assertions improved
from **14 passing / 23 failing** to **37 passing / 0 failing**.

These are 37 development regression assertions, selected while investigating
the papers. They are not a global extraction accuracy percentage, a held-out
benchmark, a complete transcription comparison, or proof of correct scientific
meaning. The corpus was used to discover and fix bugs. There was no model
fine-tuning and no claim of coverage of every PDF corner case.

## Original sample documents

| Paper | Pages processed | Layout and content examined | Original public PDF |
| --- | ---: | --- | --- |
| BERT | 16 | Two columns, author banner, title, hyphenated word wraps, subsections, tables and appendices | [ACL Anthology](https://aclanthology.org/N19-1423.pdf) |
| Attention Is All You Need | 15 | Diagrams, diagram labels, equations, multi-column numeric tables | [arXiv v7](https://arxiv.org/pdf/1706.03762v7) |
| Retrieval-Augmented Generation | 19 | Equations, table groups, merged model labels and scalar subrows, section flow | [arXiv v4](https://arxiv.org/pdf/2005.11401v4) |
| CheXNet | 7 | Medical imaging figures, two-column text, diagnostic performance and decimal precision | [arXiv v3](https://arxiv.org/pdf/1711.05225v3) |
| TableFormer | 10 | Two columns, dense tables, nested headers, formulas and figure captions | [CVF publisher PDF](https://openaccess.thecvf.com/content/CVPR2022/papers/Nassar_TableFormer_Table_Structure_Understanding_With_Transformers_CVPR_2022_paper.pdf) |
| PRISMA 2020 statement | 15 | Medical reporting guidance, sidebars, long tables continued across pages, footnotes | [PLOS Medicine](https://journals.plos.org/plosmedicine/article/file?id=10.1371/journal.pmed.1003583&type=printable) |

All input PDFs were downloaded from those public endpoints. Exact source URLs,
final URLs, bytes, SHA-256 digests and physical page counts are frozen in
[sources.json](../benchmarks/research_papers/sources.json). Original PDFs are not
redistributed in the repository. No generated PDF fixture was used.

Original pages were rendered and visually inspected for selected assertions,
including BERT pages 1, 2, 4 and 5; Attention pages 4 and 8; RAG pages 1 and 6;
CheXNet pages 1 and 3; TableFormer pages 1, 6 and 7; and PRISMA pages 4, 7 and 8.
The 82-page processing run is broader than this manual review. Pages and cells
outside the selected checks were not exhaustively transcribed or certified.

## Measured checks

| Source-reviewed assertion category | Checks | Before passing | After passing |
| --- | ---: | ---: | ---: |
| Document title | 6 | 0 | 6 |
| Active non-furniture block text has no non-text control bytes | 6 | 0 | 6 |
| Selected reading-order anchors | 7 | 6 | 7 |
| Selected paragraph section membership | 4 | 2 | 4 |
| Selected numeric table rows, exact strings | 8 | 6 | 8 |
| PRISMA table caption, join and original row page | 3 | 0 | 3 |
| Figure labels do not create body headings; figure text is gated | 2 | 0 | 2 |
| Root title is not duplicated in the section path | 1 | 0 | 1 |
| **Total** | **37** | **14** | **37** |

An entire selected numeric row must match its stated column positions for that
assertion to pass. This does not evaluate every cell in the paper. Whitespace
and Unicode compatibility normalization are allowed for comparisons; digits and
trailing zeros are preserved. For example, `0.7680` must not become `0.768`.

The assertion list and corrections to initially misread gold entries are in
[checks.json](../benchmarks/research_papers/checks.json). Machine-readable
[results](../benchmarks/research_papers/measured/final_evaluation.json) include
observed values for both passing and failing assertions, separately from
diagnostics. Physical citation bounds were also checked; valid page numbers
alone do not prove that a box, section or value is attached correctly.

## Errors found and fixes implemented

| Observed source case | Before | Current behavior |
| --- | --- | --- |
| BERT, physical page 1 | A second geometric ordering step disrupted Docling's body order around the author banner and columns. | Preserve explicit Docling body traversal when it covers all active body blocks; retain geometry fallback for native/mixed output. |
| All six papers | The native restoration step reintroduced broken word endings and control bytes from native character maps. | Reject control-byte evidence, broken hyphenated wraps and spacing-only prose replacements; retain parser text and native font evidence. |
| All six first pages | The document title was a filename despite a prominent first-page heading. | Conservatively infer the title from a large unnumbered heading, retaining original parser role and source. |
| Attention, physical page 4 | Diagram labels such as `Multi-Head Attention` created body sections. | Keep figure text with its visual parent, prevent PDF-outline hints from promoting it back, and block unreviewed figure text for Q/A. |
| PRISMA, physical pages 7 and 8 | `Table 1` was classified as a section heading; its short continued caption did not match the original descriptive caption. | Use nearby source geometry and caption prefixes; join adjacent same-identity fragments only with matching schema and aligned geometry. Cells retain their original page. |
| RAG, physical page 6, Table 2 | Two model names and the scalar cell `41.5 44.2` were flattened across two rows. | Separate `RAG-Tok.` / `RAG-Seq.` and `41.5` / `44.2` only with independent row evidence and exact source glyph agreement. Preserve original cells and mark the repair unverified. |
| PRISMA, numbered boxes | The section stack can extend a sidebar heading beyond the visual box. | Flag affected section paths with `CALLOUT_SECTION_SCOPE_UNVERIFIED` and block them for Q/A; automatic box-boundary recovery remains unresolved. |
| PRISMA, physical page 9 | A footnote symbol is the replacement character `�`. | Retain the exact string, expose `EXTRACTED_CHARACTER_UNCERTAIN`, and block the affected content rather than guess the symbol. |

This fixes application processing around Docling. It does not retrain Docling or
establish that its raw predictions are always correct. None of the production
rules contain a paper title, source hash or specific benchmark numeric value.

The RAG repair is deliberately narrow. At least two other cells must locate each
row. Target positions must be unoccupied. Native clips must reproduce the
original non-whitespace glyph sequence exactly, after NFKC normalization. Only
numeric scalars or short identifiers sharing a delimiter-bearing stem qualify.
Digit disagreements, missing clips, ordinary narrative and units reject repair.
The original parser cells and strings survive, and the repaired table is gated.

## Output examples with page references

Selected corrected source-backed table rows include:

| Source | Physical PDF page | Row | Selected original values |
| --- | ---: | --- | --- |
| CheXNet | 3 | Pneumonia | `0.633`, `0.713`, `0.7680` |
| CheXNet | 3 | Hernia | `0.767`, `0.914`, `0.9164` |
| Attention | 8 | Transformer (big) | `28.4`, `41.8` |
| RAG, Table 2 | 6 | RAG-Tok. | `17.3`, `22.2`, `40.1`, `41.5`, `72.5`, `89.5` |
| RAG, Table 2 | 6 | RAG-Seq. | `14.7`, `21.4`, `40.8`, `44.2`, `72.5`, `89.5` |
| PRISMA, joined Table 1 | 8 | Item 24a | Retains physical page 8 for the row's original cells, although the table starts on page 7. |

The app exports exact original strings and cell provenance in `document.json`.
`document.md` and CSVs are readable views. `retrieval.jsonl` carries document
title, heading path, table metadata, exact value/header source references, physical
pages, detected risks and review state for your OpenSearch stage. Records with
known blocking risks must remain out of automatic answers. The exporter revision
is now 0.4.3, so regenerate downstream retrieval records after upgrading.

## Optional equation enrichment: tested, with a real failure

The primary 82-page comparison has formula enrichment **off**. An additional
fresh-inference probe enabled local Docling CodeFormulaV2 on Attention physical
page 4, CheXNet page 2 and TableFormer page 6. Four candidates were produced.
This is a functionality probe, not a four-equation semantic accuracy score.

Attention's candidate recovered the fraction and square root in scaled
dot-product attention, but includes spaced letters and alignment markup.
TableFormer's second candidate omitted the entire second constraint line,
including `512`. That is a demonstrated candidate defect. A numeric-omission
hint now reports the missing literal; it does not detect all missing terms,
validate LaTeX syntax, or validate scientific meaning.

`raw_text` is retained. The model transcription lives separately in
`block.attributes.formula_candidate`, with model name and `review_state`.
The UI Text tab and Markdown show the candidate explicitly as unverified.
Formula records are blocked for Q/A even when no omission is detected. Different
processing modes do not merge into a normal-prose retrieval passage.

Provision models once in an approved environment, then reuse the local bundle:

```bash
docling-tools models download layout tableformer --output-dir models/docling
# Optional, only if equation candidates are wanted:
docling-tools models download code_formula --output-dir models/docling
export DOCLING_ARTIFACTS_PATH="$PWD/models/docling"
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
pdf-lab extract paper.pdf --formula-enrichment --output extracted
```

In a restricted company environment, transfer the approved bundle through your
existing model-acquisition process instead of running downloads there. Runtime
uses that local directory. Model hashes in
[environment.json](../benchmarks/research_papers/environment.json) identify the
tested bytes. The optional formula model adds roughly 611 MB; the downloaded
layout/table bundle was roughly 669 MB, excluding runtime dependencies.

## Evaluation method and software verification

1. Run all six complete originals with 0.4.2 processing to retain raw Docling
   output and a before-fix baseline.
2. Inspect original renders and selected source facts. Freeze the 37 assertions.
3. Replay identical retained raw model output through the new adapter/assembly
   to isolate processing fixes. All 37 selected assertions pass.
4. Run all 82 pages again in a new output directory with actual Docling model
   inference. All 37 pass again, with no native parser fallback.
5. Exercise optional formula enrichment on three original source pages. Preserve
   and flag a demonstrated candidate omission.
6. Add source-backed regression tests and rejection checks, then run the full
   software suite, Ruff and JavaScript syntax validation.

Docling 2.151.1, PDFium through pypdfium2 5.15.2, pypdf 6.21.4 and pdfplumber
0.11.9 were used. Layout and TableFormer were loaded locally on CPU, four
threads, batches up to eight consecutive pages. Routing can produce smaller
batches. Model downloads occurred before inference. The same primary model
digests were used before and after; formula probes used a separate optional model.
No hosted LLM API, AWS parser or paid service was used in these runs.

`verify_scans=False` and `page_number_ocr=False` disable the app's separate
rendered OCR audit and printed-number OCR in these experiments. They do not
disable Docling's own OCR when routed to it. Most sample content is born-digital;
this is not a broad scan/handwriting benchmark. Normal UI defaults retain those
independent audit options. Printed page numbers, physical positions and PDF
labels remain separate. This task did not establish new all-page printed-number
ground truth.

Docling also emitted Tesseract orientation warnings for small PRISMA regions with
too few characters. Conversion still completed. Neither a successful conversion
nor native-token agreement certifies those regions.

Full software validation: **259 passed**, with two existing dependency
deprecation warnings. Ruff and JavaScript syntax checks passed. The tests include
source-backed fixtures for column order, control bytes, title safety, visual
heading isolation, continuation guards, row-repair refusal on digit conflicts,
source-page preservation, formula gating and the observed omitted formula line.
These software tests are distinct from the 37 paper assertions.

Compact execution and assertion evidence is in
[the measured directory](../benchmarks/research_papers/measured).
Full PDFs, model files, source renders and complete local extraction jobs are
excluded from Git. They can be reproduced using
[the benchmark instructions](../benchmarks/research_papers/README.md).

## Remaining limitations

- Numbered sidebar scope is detected as uncertain, not reconstructed correctly
  for every boxed layout. PRISMA demonstrates the limitation.
- The PRISMA replacement footnote glyph remains unresolved. It is not guessed.
- Display-formula transcription can omit content. Inline math, superscripts,
  subscripts, reference links and scientific semantics are not fully validated.
- Figures retain original crops and unverified text. Chart values, arrows,
  diagram relationships and image semantics are not certified.
- Only selected table rows and one specific continuation were source-checked.
  All headers, spans, tables, captions and appendices are not certified.
- Two-column examples do not establish arbitrary three-column, rotated,
  handwritten, low-resolution, redacted or every future layout performance.
- Absence of a finding does not establish correctness. Passing the development
  checks is not permission to use unreviewed extraction for consequential answers.

For production acceptance, use representative company documents with independent
human ground truth and separate scores for text, order, headings, table structure,
cell values, equations and citation alignment. This update improves demonstrated
errors and makes several remaining failures explicit; it does not promise 100%
first-pass extraction.
