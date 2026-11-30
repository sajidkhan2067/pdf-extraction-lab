# DoclingDocument and the current application

The review below records version 0.4.3. The version 0.5 branch now implements
native evidence retention, parent/group/layer metadata, Docling numbering
reconciliation, rich-cell isolation and citation-range/ID validation. See
[the implemented update and measured limits](CITATION_EXTRACTION_V050.md).
Native chunkers were exercised as a baseline; contextual retrieval remains app
code. The complete risk catalogue is not thereby validated.

Code reviewed: application commit
`d01314dc992dd38229bb6fd913295f38cab97a2a`, version 0.4.3. This is a code and
documentation comparison, not a new extraction experiment or completed refactor.

The application uses Docling's PDF conversion pipeline. It does not reimplement
Docling's layout, OCR or TableFormer models. The resulting `DoclingDocument` is
serialized in full per parser batch, then adapted into the app's custom
`Block`, `Table`, `Section`, `Result` and retrieval contracts. That projection is
partially faithful to the native document structure.

## What the cited documentation says

The [DoclingDocument concept page](https://docling-project.github.io/docling/concepts/docling_document/)
describes content items, parent/child references, groups, body/furniture trees,
layout and provenance. Ordered children in the body tree encode reading order.
A representation that can express these relationships does not guarantee that
the converter identifies every relationship correctly in an arbitrary PDF.

## What version 0.4.3 actually does

| Native concept | Current implementation | Fidelity or limit |
| --- | --- | --- |
| Document conversion | `parsing.converter` creates Docling `DocumentConverter`; `DoclingParser.parse` calls `.convert(...).document.export_to_dict()` | Actual native Docling output, saved before application assembly |
| Text and item identity | `parsing.adapt` copies labels, original/model strings, parser references and detected levels into blocks | Keeps selected fields; not every item annotation or native type is projected |
| Reading order | Adapter recursively walks body children; `layout.order_blocks` preserves that traversal when every active body block has a parser reference | Original within-batch traversal is retained in this path; native/mixed output uses a geometric fallback |
| Parent/child hierarchy and groups | Adapter descends through group nodes but does not emit general group containers or retain arbitrary parent/child edges in its active block contract | Raw JSON retains them; active application output loses some relationships |
| Picture children | Adapter records `parent_figure`; role repair keeps supported figure text out of body sections | A special-case relationship, not full general hierarchy preservation |
| Body/furniture membership | Adapter walks both roots; later code uses item kinds and margin/repetition heuristics to mark furniture | Root/container membership is not propagated as an authoritative field for every descendant |
| Heading levels | Native `HeadingHierarchyOptions(enabled=True)` is enabled; block levels are copied | Application later applies outline hints and a document-wide heading stack; this is additional inference |
| Section membership | `layout.assemble_sections` rebuilds section paths from ordered headings and levels | Does not generally reuse native grouping; sidebar-scope leakage is a demonstrated remaining issue |
| Tables | Adapter copies dimensions, spans, header flags, strings and cell boxes; application adds normalization, supported repairs and continuation linking | Selected fields preserved; not a complete native table/annotation schema round trip |
| Provenance | Local parser page numbers are mapped to original physical pages; boxes are standardized to a top-left display space | Required for batched/partial extraction; ambiguous multi-page cell mapping remains explicitly unknown |
| Captions and other references | Caption references are copied; some semantic associations are rebuilt | General cross-item relationships are not preserved as one complete native graph |
| Retrieval | Custom `chunking.py` and `retrieval.py` produce contextual text and table rows | Docling's native hierarchical/hybrid chunkers are not the implementation of these exports |

Raw batch JSON being retained does not mean that every relationship survives
into `document.json` or `retrieval.jsonl`. The current architecture documentation
uses “canonical result” for the app's own schema; that must not be interpreted
as a lossless DoclingDocument serialization.

There is also a specific override to reassess: `assemble_sections` derives the
level of a dotted numeric heading from its number even when the parser already
provided a level. Mixed PART/chapter/decimal numbering can therefore lose native
relative hierarchy. This is a code-level risk identified in this review, not a
newly executed original-PDF regression.

## How this relates to columns and rows

The native body traversal already supplies a predicted item order. Re-sorting
it blindly can damage correct column order; version 0.4.3 fixed one such
postprocessing error on research papers. The native structure should therefore
be the first structural evidence used for mixed-column pages.

Columns of prose, independent text-panel grids and table cells still represent
different relationships. Preserving native order and groups helps avoid losing
evidence. It does not establish that Docling correctly inferred all local flows,
table cells or section boundaries. The newly catalogued region-grid cases remain
unvalidated and the sidebar defect remains unresolved.

The [heading-level documentation](https://docling-project.github.io/docling/usage/heading_levels/)
describes a separate stage that infers levels from document evidence. It should
not be read as a guarantee that every PDF has a fully correct nested section
tree. The documentation's concept examples use a Word document; PDF evidence
and model predictions can be different.

## Recommended correction to the design

1. Keep each native DoclingDocument as primary structural evidence on the PDF
   path. Preserve body, furniture, groups, item types, parent/child references,
   captions and all available provenance before deriving application views.
2. Keep the app's quality findings, review state, physical/printed page mapping,
   domain metadata and proposed continuation/repair relationships as explicit
   overlays. A corrected view must retain the native view and the reason for
   every changed relationship.
3. Derive active reading order, sections and retrieval from preserved native
   relationships where present. Infer missing links explicitly; do not silently
   discard a relationship and later guess it from a flat list.
4. Give native references a batch/source namespace and retain the original
   physical-page map. A native document composition API cannot by itself restore
   omitted physical pages or guarantee heading consistency between independent
   parser batches. Validate those boundaries separately.
5. Compare native structural chunking with the existing contextual row/passage
   export on the same frozen source outputs. Choose by measured qualifier,
   table-header and citation preservation. Respect the company's approved local
   tokenizer/model provisioning rather than triggering new runtime downloads.
6. Add graph-preservation regressions using original public converted documents:
   all expected nodes/references survive; parentage, group/list membership,
   furniture, order, captions, table spans and source mapping remain traceable.
   Then rerun original-source extraction and the held-out layout tests.

These corrections are planned work. This audit does not claim that a complete
native-graph-preserving refactor, native chunker replacement or new mixed-layout
accuracy evaluation has already been implemented.

## Recommendation after reviewing the features page

Use Docling as the extraction and native-structure foundation, with a thinner
application layer for source mapping, checks, review, supported table linking
and retrieval exports. Keep the useful application capabilities while reducing
duplicated layout/hierarchy inference and preserving native evidence first.
Keeping version 0.4.3 unchanged is not the recommended production target.

The [features page](https://docling-project.github.io/docling/#features) already
lists layout, reading order, tables, OCR, local execution and structured exports.
Native chunking is documented separately. These are feature claims, not an
accuracy guarantee for every source. The page also lists general metadata
extraction under coming-soon items; native title/section items should not be
confused with certified metadata recognition.

| Responsibility | Recommended owner |
| --- | --- |
| Primary PDF OCR, layout, reading order and table prediction | Configured Docling pipeline |
| Native structure, item identities and source evidence | Preserved DoclingDocument and original physical-page mapping |
| General hierarchical/token-aware chunking baseline | Evaluate native Docling chunkers before maintaining duplicate logic |
| Unsupported/ambiguous relationships, value checks and review gates | Thin application layer with explicit evidence and measured scope |
| Selected multi-page table linking and conservative source-backed repairs | Explicit application overlays that retain original fragments/model cells |
| Title/page references, generation IDs, metadata-only policy and AOSS export | Application retrieval contract derived from preserved evidence |
| Legacy DOC if avoiding LibreOffice | Keep the independently scoped Anydoc route; Docling's documented legacy Office route requires LibreOffice |

The [OpenSearch example](https://docling-project.github.io/docling/_generated/examples/rag_opensearch/)
shows native hierarchical chunking and an integration recipe. It uses local
OpenSearch and its own embedding/generation stack. That does not establish this
project's AWS OpenSearch Serverless configuration, company model policy or
critical-value/citation acceptance.

The earlier **14/37 to 37/37** comparison was between application versions using
Docling output. It was not a benchmark of bare Docling against the application.
The present evidence cannot establish that the custom pipeline is globally more
accurate than native Docling.

Before declaring a final extraction strategy, compare three configurations on
identical originals, model bytes and independently annotated cases:

1. Native DoclingDocument and native structural serialization/chunking baseline.
2. Current version 0.4.3 application processing.
3. Native evidence preserved with only the justified application overlays.

Measure raw text, region order, hierarchy, table/value relations, source alignment
and error containment separately. The comparison is proposed, not completed in
this audit. Feature documentation alone does not settle empirical accuracy.

## Inspect the implementation

- [Native conversion and adapter](https://github.com/sajidkhan2067/pdf-extraction-lab/blob/d01314dc992dd38229bb6fd913295f38cab97a2a/src/pdf_extractor/parsing.py)
- [Custom output contracts](https://github.com/sajidkhan2067/pdf-extraction-lab/blob/d01314dc992dd38229bb6fd913295f38cab97a2a/src/pdf_extractor/models.py)
- [Additional relationship assembly](https://github.com/sajidkhan2067/pdf-extraction-lab/blob/d01314dc992dd38229bb6fd913295f38cab97a2a/src/pdf_extractor/derivation.py)
- [Ordering and section paths](https://github.com/sajidkhan2067/pdf-extraction-lab/blob/d01314dc992dd38229bb6fd913295f38cab97a2a/src/pdf_extractor/layout.py)
- [Docling chunking concepts](https://docling-project.github.io/docling/concepts/chunking/)
