# PDF corner-case audit and validation plan

Audit of application commit `d01314dc992dd38229bb6fd913295f38cab97a2a`, version
0.4.3. This update reviews recorded evidence and defines acceptance tests. It
does not perform a new PDF extraction experiment or claim new parsing accuracy.

The six-paper run covered selected research-paper features. The original
105-case register also contained many observations and unvalidated cases. Neither
the number of documents nor passing software tests establishes corner-case
coverage. Several entries had become stale after the Office and geometry updates.

The current [register](../CORNER_CASES.md) contains **188 named patterns** and
**12 unvalidated compound scenarios**. Adding names is planning work, not
successful validation. Unforeseen patterns and combinations remain possible.

## Evidence we actually have

| Evidence set | Recorded result | Practical limit |
| --- | --- | --- |
| Original 105-pattern register | 14 spot checked, 37 observed only, 36 not validated, 12 software/API only, 6 unresolved | Historical state before later scoped updates; not 105 executed acceptance tests |
| Original MedTech selected facts | 35/35 selected assertions | Development examples; not full transcriptions or complete table/section gold |
| Research-paper experiment | Six original PDFs, 82 full pages; 37/37 selected assertions after fixes | Mostly born-digital papers; no exhaustive all-cell/all-heading ground truth |
| Printed numbering | 12/12 selected source checks; detector states recorded across 2,103 pages | Detector states are not all-page label accuracy |
| Office ingestion | Three DOCX and one DOC; selected structural/provenance checks | Does not validate all Word constructs or stable physical Word pagination |
| PDF geometry | 100 originals inspected; coordinate comparisons and selected cropped/rotated sources checked | Geometry agreement is not correct reading order, scope or extraction of every visible glyph |
| Software suite recorded for 0.4.3 | 259 passed | Software contracts and selected regressions, not 259 independent PDF layout classes |

The source reviews in the development workflow are not an independently
annotated and adjudicated production gold set. The counts above use different
units and versions, and must not be added together into an accuracy percentage.

After reconciling recorded evidence and adding the new risks, current catalogue
states are **19 spot checked, 39 observed only, 109 not validated, 12 software/API
only, and 9 unresolved**. A spot-checked pattern still has a narrowly stated
scope. The 12 compound scenarios are all unvalidated. Machine-readable evidence
paths and file digests are in [coverage.json](../benchmarks/corner_cases/coverage.json).
The historical MedTech `coverage.json` is preserved separately.

For example, the recorded rotated PDFs have zero native characters. Their
successful geometry checks cannot validate rotated native-text extraction.
Likewise, retaining form-field counts cannot validate checkbox visibility/state,
and generic reader warnings do not establish a specific corrupt-stream test.

## Multiple columns and rows must be handled per region

Research papers and ordinary pages can have any of these arrangements:

| Page arrangement | Required interpretation | Current evidence boundary |
| --- | --- | --- |
| One continuous paragraph flow in two columns | Read down the first column, then continue in the next | Selected two-column examples checked |
| One column changes into two or three below a full-width heading | Infer new local regions and order around the spanning band | Mixed three-column regional layouts not independently validated |
| Repeated full-width abstracts, figures, tables or headings | Recompute regional flow at every band | Selected author-banner and float examples only |
| Rows of independent cards, boxes or panels | Preserve panel identity; determine supported row-first or column-first order | Not validated; this may be genuinely ambiguous from appearance alone |
| Multiple independent articles or sidebars | Keep each flow and heading scope separate | General multi-flow scoping unresolved; PRISMA demonstrates box-scope leakage |
| Short aligned text, author affiliations or addresses | Determine paragraph/list roles without assuming a data table | Not comprehensively validated |
| Actual table rows and columns | Reconstruct cells, spans, header paths, row groups, units and footnotes | Selected tables checked; many difficult arrangements remain unvalidated |
| Mathematical matrix or aligned equations | Preserve formula identity and attachment | Meaning and formula completeness remain unverified |

Counting columns once per page or sorting every block by `(y, x)` cannot define
all these reading flows. The current application preserves Docling's explicit
body order when available and otherwise uses geometric fallback. This was
measured on selected examples; a general regional flow graph is further work.

For that work, first preserve the native `DoclingDocument` hierarchy, body order,
groups and provenance. The current adapter only partially projects that
structure into the app's own contracts. The
[DoclingDocument alignment review](DOCLING_DOCUMENT_ALIGNMENT.md) identifies the
losses and the proposed correction. Extend preserved structural evidence with
explicit missing relationships, including:

- Precedence within one reading flow, with the source of the ordering evidence.
- Membership in a paragraph, independent panel, sidebar or logical section.
- Table cell position, header hierarchy and row-group membership.
- Caption-of, footnote-of and continues-from relations with original locations.

Use detected gutters, spanning bands, alignment, font evidence, visible rules
and parser hierarchy together. Keep competing orders explicit when they remain
ambiguous. A topological ordering can serialize supported precedence edges;
cycles or unresolved alternatives need review. This is an architectural target,
not a claim that version 0.4.3 already implements or validates that complete graph.
Docling's native representation should remain the foundation for its PDF path;
the target is to preserve and validate its evidence before adding missing links.
The current 14/37 to 37/37 evidence compares application versions, not native
Docling against the application. A direct three-configuration comparison is
specified in the alignment review and remains to be run.

The new cases C181-C188 make row grids, independent articles, local band changes,
multiple flows and ambiguous order explicit. C019, C070, C119-C123 and C134-C151
cover interacting column, spread and table boundaries.

## Highest-priority gaps

| Priority | Gap | Required next validation |
| --- | --- | --- |
| P0 | Correct-looking but wrong digits, missing decimal, micro/milli unit or lost negation | Exact critical-field transcription plus qualifier/unit association on original visible sources; include disagreement and negative controls |
| P0 | Correct values assigned to the wrong row/header | Compare cell relations, header paths and source boxes; token totals or plausible arithmetic cannot pass this case |
| P0 | Table continuation across a parser boundary or changed schema | Annotate all rows and headers on both sides; test correct joins and rejection of unrelated lookalikes |
| P0 | Three columns, panel rows and mixed local flows | Independently annotate regions, flow membership and precedence, including intentionally ambiguous pages |
| P0 | Sidebar or partial heading assigns following text to the wrong section | Annotate the exact start/end of section membership and verify downstream retrieval metadata |
| P0 | Hidden native text conflicts with the visible page | Keep channels separate; verify visible-source policy and prevent unsupported hidden values from answering a question |
| P0 | Wrong page/title/cell citation after joining or chunking | Verify the fact, qualifier and every contributing source region together |
| P0 | Non-English body enters vectors despite metadata-only policy | Test the actual embedding input; heuristic language labels do not establish the configured policy |
| P0 | Timeout, missing model, stale checkpoint or changed upload yields false completeness | Verify explicit partial/fallback status, generation identity and all page accounting before retrieval |
| P1 | Charts, handwriting, chemical diagrams and unfamiliar visual semantics | Preserve evidence and explicitly limit automatic extraction to validated tasks |

P0 identifies potential silent corruption of facts or evidence. It does not mean
that every named problem is detectable automatically. Unknown errors can escape
all diagnostics; `blocked_for_qa=false` never becomes a correctness certificate.

## Source-backed acceptance protocol

1. **Define the task and output.** Distinguish visible text, structure, raw values,
   qualifiers, formulas and source references. Keep source strings and derived
   interpretations separately. Define what is intentionally unsupported.
2. **Acquire original public documents.** Record URL, retrieval information,
   source SHA-256, complete physical page count and the actual presence of each
   claimed feature. No generated or damaged-by-us PDF substitutes are allowed
   in the original-document benchmark. Unsupported cases can use original
   public conformance/problem files with their origin stated.
3. **Create independent gold at the required scope.** Annotate selected complete
   pages/regions, every critical value and the relationships the case tests.
   A heading test needs membership boundaries, not just a matching title string.
   Use independent reviewers and adjudicate consequential disagreements before
   treating production gold as an acceptance authority.
4. **Separate development and held-out sources.** Keep publisher families and
   document lineages separate where possible. A report revision or adjacent
   pages used for tuning are not independent held-out evidence.
5. **Test variation within each pattern.** Use different original documents and
   natural page counts, resolutions and layouts. Exercise both sides of actual
   parser-batch boundaries. Model-object tests can check rules, but cannot stand
   in for original-source layout tests.
6. **Test negative cases and interactions.** Include similar-looking tables that
   must stay separate, bold prose that must not become a heading, and text-panel
   grids that must not become data tables. Then run the compound scenarios.
7. **Measure extraction and containment separately.** Correct extraction, detected
   uncertainty, explicit unsupported output and silent error are different
   outcomes. Flagging a known defect does not mean the information was extracted
   correctly. Preserving a crop does not mean its semantics were parsed.
8. **Validate retrieval exports too.** Check the exact text submitted for embedding,
   qualifiers, section paths, original cell sources and generation metadata.
   A correct canonical table can still become a misleading retrieval passage.
9. **Publish per-case results and remaining failures.** Record not-run and skipped
   sources explicitly. Retain software/model/configuration versions and effective
   options. Do not turn unknown/unrun cases into passes.

## Metrics and release decisions

| Dimension | Measure | Additional acceptance check |
| --- | --- | --- |
| Region/page accounting | Annotated-region recall and explicit processed/excluded/failed scope | Every selected critical region accounted for; no silent dropped page |
| Text | Character/word error and omission/duplication | Exact critical numbers, identifiers and negations; retain original strings |
| Reading order | Annotated precedence/flow errors and order edit distance | Separate failures around bands, panels and column changes |
| Heading structure | Heading precision/recall, parent-child edges and membership boundaries | Correct scope for every annotated paragraph/table |
| Table structure | Cell relations, spans and structure metrics such as GriTS/TEDS | Exact value-to-row/header/group/unit association |
| Continuation | Correct join and false-join counts | Original fragments and per-cell physical source pages survive |
| Values and qualifiers | Exact field/value/unit/footnote matching | Do not average away a consequential wrong value |
| Formulas and visual meaning | Task-specific source comparison | Syntax or numeric-presence checks alone cannot certify semantics |
| Citations | Fact-to-page/region/title alignment | In-bounds coordinates alone are insufficient |
| Error containment | Detected versus silent errors, false positives and partial-state accuracy | Known severe risks stay gated; undetected errors remain possible |
| Runtime | Peak resources, timeouts, failures and deterministic replay scope | Partial work must not be labelled complete |

These are proposed acceptance dimensions, not metrics newly measured in this
audit. Thresholds must be set for a specified task and representative source set.
An exact-match target on annotated critical facts is useful, but even zero
observed errors in a finite held-out set does not guarantee zero future errors.

Keep separate per-document states for text coverage, order, heading scope,
tables, values and citations. States should distinguish `not_checked`,
`selected_checks_passed`, `review_required` and `failed`. Those are proposed
quality-report extensions; the current `unverified`/known-risk gate remains
the implemented review boundary.

## Compound cases and a concrete execution order

All 12 scenarios in [summary.json](../benchmarks/corner_cases/summary.json) are
unvalidated. For example, a rotated scan with a multi-page table, split rows,
missing headers and a parser-batch boundary has not passed because a rotated
scan and a two-page digital table passed separately.

Start with exact values/units, row-header association, local reading flows and
section scope. Then cover continuation and negative joins, visibility and
provenance, retrieval/policy preservation, and execution failures. Use pairwise
feature coverage to organize the search, plus explicitly dangerous combinations
of three or more features. Pairwise coverage is a planning technique, not proof
of every interaction.

For source discovery, use publisher originals and open biomedical articles,
including PMC Open Access; reference benchmark annotations can guide feature
selection. Public benchmark success still needs a separate representative
MedTech acceptance set. Company-specific documents can add evidence later,
without changing what the public tests currently establish.

## Reproduce this audit

```bash
.venv/bin/python scripts/coverage_catalogue.py
.venv/bin/pytest -q tests/test_corner_case_audit.py
.venv/bin/ruff check scripts/coverage_catalogue.py benchmarks/corner_cases tests/test_corner_case_audit.py
```

The audit verifies evidence-file availability/digests, stable historical IDs and
honest status relationships. It does not rerun Docling, OCR or the 259-test
application suite. The legacy MedTech evidence files are not overwritten.

## Primary references used for the audit design

- [pypdf: extracting text](https://pypdf.readthedocs.io/en/latest/user/extract-text.html)
  documents positional text, image-only content, ambiguous layout and extraction
  memory limits.
- [PDF Association: AI and PDF](https://pdfa.org/faq-ai-and-pdf)
  distinguishes visible page content, non-page content and PDF features relevant
  to AI ingestion.
- [Docling pipeline options](https://docling-project.github.io/docling/reference/pipeline_options/)
  separates OCR, layout, heading, table and enrichment controls. Available options
  do not certify task accuracy.
- [OmniDocBench](https://github.com/opendatalab/OmniDocBench)
  provides a primary benchmark design covering text, tables, formulas and order.
  The full benchmark was not run in this project.

The register is deliberately open-ended. New source failures should add a
reproducible case, explicit acceptance, regression evidence and a stated limit.
