# Extraction and citation handoff in version 0.5.0

This branch implements native-evidence and citation changes from the
DoclingDocument review. It produces extracted text with traceable evidence for
your RAG stage. Embeddings, answer generation and AWS ingestion are not implemented.

## Implemented changes

- Successful Docling batch documents are retained unchanged in the export ZIP.
  A manifest records source/artifact hashes, native document IDs and original
  physical-page maps. The app JSON is a derived view of this preserved evidence.
- Blocks retain native parents, children, group ancestry, body/furniture
  membership, original levels and caption/footnote/reference links. All native
  fields remain available in the archived DoclingDocument.
- Native parentage takes precedence where present. Docling's numbering inference
  runs across retained headings to reconcile batch-relative levels. Changed levels
  are unverified overlays; original native documents remain unchanged.
- Supplemental native/form/annotation evidence cannot re-sort Docling's body.
  Its uncertain placement/scope is kept separate and gated. Conflicting native
  parentage is exposed rather than silently treated as correct.
- Rich table-cell descendants stay inside tables instead of creating unrelated
  body headings or duplicate passages. General nested tables remain unverified.
- Prose citations have exact extracted-string ranges. Tables retain cell/header
  references and raw values. Explicit native table notes are carried with rows
  and their source pages; unprojected note references block the row.
- Missing, excluded, invalid or ambiguously mapped source locations are gated.
  Missing/modified native evidence prevents a complete export.
- Citation IDs can be checked against exactly the records retrieved for an
  answer. Unknown, blocked or altered citation metadata is rejected.

Independent batches remain separate native documents with explicit page maps.
This does not claim one globally perfect inferred document graph.

## Outputs and migration

| Output | Purpose |
| --- | --- |
| Original PDF | Immutable source object, for example S3 with an object version |
| `document.json` | Derived text, sections, cells, locations, overlays and findings |
| `native_manifest.json` and referenced JSON files in the ZIP | Preserved native structure, source identity and page maps |
| `retrieval.jsonl` | Embedding input, source text, context, citations and gates |
| `citations.jsonl` | Citation registry, source metadata and supporting chunk IDs |
| `retrieval_manifest.json` | Generation identity and counts; no vectors generated |

Canonical schema is `2.3`, retrieval schema `retrieval-1.1`, and exporter version
`0.5.0`. Old canonical JSON remains readable. Re-extract old jobs or replay their
retained raw Docling outputs to produce the new evidence/metadata. Regenerate
downstream vectors and metadata as a new retrieval generation.

Source URI and object version participate in retrieval-generation identity.
Changing a source reference cannot silently reuse the old generation. Native
cell references now use real pointers such as `#/tables/1/data/table_cells/31`,
replacing the older `/cell/31` pseudo-path.

## Exact range and source contract

| Citation field | Meaning |
| --- | --- |
| `text_span` | Start/end in the record's exact `text` |
| `embedding_text_span` | Start/end in its context-prefixed `embedding_text` |
| `source_text_span` | Start/end in the canonical block's extracted `raw_text` |
| `source_quote` | Extracted segment, labelled `extracted_text_unverified` |
| `span_unit`, `span_end` | Unicode code points, zero-based, end exclusive |
| `physical_page`, `bbox` | Original PDF position and available source region |
| `native_document_id`, `native_ref` | Preserved native document and item/cell |
| `native_charspan` | Parser-provided native-item span, separate from corrected output offsets |

In a multi-page passage, ranges identify each block's own text and source page.
Overlapping windows retain correct offsets even for repeated text. A native item
spanning pages without established text/page alignment is gated.

Ranges index extracted strings, not PDF bytes or tokens. Python uses
`text[start:end]`. JavaScript uses UTF-16 indexing, so convert these offsets with
`Array.from(text).slice(start, end).join("")` or a code-point index conversion.
Do not rewrite or normalize strings and then reuse their original offsets.

Table citations have cell/header/note roles and column indexes; they do not
automatically have prose spans. Quotes are bounded, with `quote_truncated`
explicitly marked; the canonical cell retains the full string. Retrieve all
required row windows before interpreting a partial row. Page-only references
declare page resolution. Native Word references have no invented physical page;
use a versioned PDF rendering when PDF-page citations are required for Word.

## Real example

[The source-backed example](../examples/rag_citations/chexnet_pneumonia.json)
contains the CheXNet Pneumonia value `0.7680`, physical PDF page 3, Table 2. Its
cell highlight was checked on the rendered original. The native pointer is
`#/tables/1/data/table_cells/31`.

The example includes source SHA-256, cell box, native document ID and a
server-generated label. Table labels use their caption rather than claiming a
floating table belongs semantically to the nearest preceding section. Inferred
section paths remain searchable context with unverified scope evidence.

The example remains `review_state=unverified` and has a native-text-gap diagnostic.
The selected row was checked; the complete source is not certified. Its actual
public URL is used as the source URI. No S3 upload or indexing occurred.

## RAG integration

```python
from pdf_extractor.citations import resolve

# Apply tenant/access, active-generation and known-risk filters first.
retrieved_records = search_results
allowed_ids = {
    c["citation_id"]
    for r in retrieved_records
    if not r["blocked_for_qa"] and r["record_type"] != "metadata_only"
    for c in r["citations"]
}

# These two names belong to your next implementation stage.
answer = generate_answer(retrieved_records, allowed_ids)
references = resolve(retrieved_records, answer["citation_ids"])
```

Give the model the evidence and allowed IDs. It selects IDs; your application
constructs title/page/source labels. Require support for factual claims and
abstain where evidence is insufficient. `resolve` checks membership and metadata
integrity against trusted retrieved records. It does not establish answer
entailment, source authenticity or medical meaning. Hashes are not signatures or
access controls. Verify source SHA-256 when opening the original.

The registry is a lookup artifact. Validate against records actually retrieved
for the answer, rather than granting access to every registry entry.

```bash
pdf-lab export-retrieval extracted/document.json \
  --output prepared \
  --source-uri 's3://your-bucket/immutable-source.pdf' \
  --source-version-id 'your-object-version' \
  --document-title 'Verified document title'
```

Embed `embedding_text` using your approved model and store its metadata/citations
with the vector. Existing strict AOSS mappings remain compatible: added nested
citation/payload fields are stored as disabled objects. AWS was not deployed.
Metadata-only exports have no body quotes and are blocked from factual Q/A.
Language-policy determination remains separate; heuristic language hints do not
establish it automatically.

## Validation

| Check | Recorded outcome | Scope |
| --- | --- | --- |
| Fresh Docling inference | Six original PDFs, 82 pages, no parser fallback | Actual local model execution |
| Final projection replay | Same retained outputs with latest adapter/export | No LLM reinterpretation or new source content |
| Selected paper assertions | 37/37 passed | Selected titles, order, sections, numeric rows and pages |
| Native evidence | 18 batch documents; integrity/identity verified | Archived bytes and original page maps |
| Native item/cell references | 4,064 checked, zero failures | References resolve in preserved documents |
| Prose citation ranges | 2,589 checked, zero mismatches | Text, embedding strings, source slices and quotes agree |
| Retrieval output | 600 records, 3,919 unique citation IDs; 156 gated | Construction and detected-risk accounting |
| Native hierarchical chunker | 537 chunks processed on the same outputs | Native metadata/provenance exercised without tokenizer downloads |
| Eight selected numeric rows | Raw native tables 6/8; app projection 8/8 | Narrow benefit of the supported development-example row repair |
| Native Word regressions | Two original DOCX conversions with 115 groups | Parentage, rich-cell and evidence packaging checks |
| Full software suite | 299 passed; two upstream deprecation warnings | Contracts/regressions, not 299 layout classes |
| Ruff and JavaScript syntax | Passed | Static validation |

The baseline uses identical native predictions and selected table facts. It is
not a global standalone-Docling accuracy comparison. These are development
documents, not a held-out set. Reference/range checks do not establish that every
source word or value was transcribed correctly.

Docling 2.151.1 ran locally on CPU with four threads and offline model settings.
Primary model-data hashes matched the earlier tested bundle. The optional
formula model was not newly benchmarked. Separate rendered OCR auditing and
printed-number OCR were disabled in this six-paper run; Docling's own OCR was
available. Small-region Tesseract orientation warnings occurred while conversion
completed. Docker and AWS were not exercised.

Evidence is in [the measured directory](../benchmarks/native_citations/measured).
Original PDFs, model weights and complete extraction jobs are excluded from Git.

## Remaining boundaries

Plausible wrong digits, implicit units/notes, unfamiliar flows, floating-table
semantics, boxed-sidebar scope, unreadable symbols, formula completeness and
other unvalidated cases remain possible. PRISMA sidebar scope and replacement
footnote symbols remain flagged. Supported subrow repairs remain gated pending
an appropriate review/release process; acknowledgement does not verify facts.

A citation can locate the source correctly while its extracted interpretation
is wrong. No guarantee is made that every error is detected. Use source review
for consequential facts and independent representative company documents for
production acceptance.
