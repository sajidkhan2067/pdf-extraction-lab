# Extraction text and citations for OpenSearch Serverless

Version 0.5 adds the `retrieval-1.1` contract, exact extracted-text ranges,
native evidence namespaces and a citation-ID validator. See
[the implemented citation update](CITATION_EXTRACTION_V050.md) for the current
fields, a real example, validation and migration. The architectural guidance
below remains applicable; older recorded counts describe their original runs.

Keep the original PDF and canonical `document.json` as immutable source artifacts.
Use `retrieval.jsonl` to prepare embeddings. Index one retrieval record with its
vector and metadata in OpenSearch Serverless. Do not embed the entire PDF JSON or
use a flattened page dump as the only representation of a complex table.

This export is implemented in `src/pdf_extractor/retrieval.py`. The UI offers it
under Exports, and the portable ZIP includes it. It makes no embedding or AWS
calls. The existing `chunks.jsonl` remains available for compatibility and
fine-grained diagnostics; the new export supplies contextual passages and rows.

## What is generated

Exporter `0.5.1a1` adds `source_derivation`, stored as an unindexed object by the
mapping generator. Regenerate the mapping for a strict existing index before
ingesting this exporter. Regenerate records and embeddings so extraction and
citation generations do not mix.

For CAD uploads, `document_sha256` identifies the original CAD bytes. A distinct
`rendition_sha256` identifies the generated annotation PDF. Citation
`page_reference_kind="generated_cad_text_rendition"` means `physical_page` is a
page of that generated PDF, with `cad_layout` and `cad_entity_handles` retaining
the CAD origin. It is not an original CAD sheet number. `printed_label` stays
unset. Full conversion/layout/native-text evidence is in `cad_manifest.json`.
Retrieve the matching generated PDF for highlighting; a different rendering
of the same CAD file may have different pages and boxes.

CAD passages keep different native annotation objects separate, while allowing
one annotation to span generated pages. Attribute tags enter embedding context
as `CAD attribute: TAG`. Native object IDs, source character ranges and handles
stay in `payload.cad_annotations` and citation metadata. The preservation overlay
uses native CAD strings; retained Docling predictions are separate evidence.
See [the CAD contract and limits](CAD_TEXT_EXTRACTION.md).

Exporter `0.5.1a2` uses CAD manifest `cad-text-2`. Supported numeric stacked
fractions retain their token boundaries, and a narrow native-geometry rule can
repair numbered note lists. `payload.cad_annotations[].text_derivation` records
the prior parser string, original stack components and serialized text spans;
`order_derivation` records original and derived annotation ordering. Raw MTEXT
codes remain in the CAD manifest. Re-extract CAD files and regenerate records,
PDF artifacts, citations and embeddings: the corrected text and order can change
page placement and citation IDs. Do not mix the previous generation with this one.

Exporter `0.5.1a3` uses `cad-text-3`. Re-extract CAD uploads and regenerate the
PDF, records, citation IDs and embeddings. The approved reader, assembly hashes,
native text/geometry census and retained notification evidence are part of
`source_derivation.converter`. Supported viewport instances retain native Model
origin in `payload.cad_annotations[].viewport`. Complete native grids export
normal table rows with `grid_id`, `grid_position`, raw values and cell/header
citations. The same source grid can appear under Model and a sheet context;
these are distinct presentation contexts, not separate independent tables.

CAD risks with `evidence.scope="cad_annotation"` apply to their named elements.
Unknown conversion errors still block the document. A table row also inherits
risks from its cited header cells. Continue filtering `blocked_for_qa` before
retrieval and citation resolution. Unblocked records are not certified as true.

| Output | Purpose |
| --- | --- |
| `document.json` | Canonical blocks, hierarchy, original cells/spans, source geometry, raw values and findings |
| `retrieval.jsonl` | One record per section passage or table-row window, ready for your embedding step |
| `retrieval_manifest.json` | Source digest, extraction and retrieval generations, record/gate counts |
| Original PDF | The authoritative page image for viewing and value checking |

Store the PDF and canonical JSON as versioned artifacts, for example in S3. Store
their stable object references and relevant metadata with each OpenSearch vector.
This keeps titles, sections, pages, review flags and source references in
OpenSearch as you requested. It does not require putting the PDF binary or every
native-glyph diagnostic inside each vector record.

### Paragraphs and sections

Consecutive text blocks in the same section are grouped up to a character budget.
A heading change, table or excluded-page gap creates a boundary. Related text can
span adjacent physical pages; its citations retain each block's actual page.
Long text prefers sentence and whitespace boundaries, with limited overlap.

Every `embedding_text` repeats its document title and heading path. A long section
cannot lose that context merely because it starts in a later chunk. `text`
contains the source passage; `embedding_text` adds the context for embedding.
The default budget is 3,000 characters, not a promise about model token counts.
Tokenize this exact string using your selected embedding model's tokenizer and
check its input limit before calling the model. Unbreakable oversized values are
retained, flagged and marked `embedding_ready=false` instead of silently cut.

### Tables

Normal table records contain the whole logical row with named columns, units in
header paths, identifiers and raw values. They retain the logical table identity
and the original cells' physical sources. A continued table does not cause page-5
values to be cited as page 4. Header citations have a separate `role="header"`;
value citations use `role="value"`.

Wide rows and long narrative cells can have several windows. Each window repeats
the row key or an explicitly identified logical row position and has `table_row_id`, `part_index` and `payload.part_count`. A split cell repeats its column label and retains
`columns_in_window` and `partial_columns`; citations identify the corresponding
logical column. Retrieve
all windows for that row before using a complete value. Small raw rows are also
stored in `payload.raw_values`. For large rows, `raw_values_in_canonical=true`
and `payload.canonical_row` point to the complete row in `document.json`; this
avoids copying a huge row into every window. Numeric strings, missing dashes,
zeros and unit-bearing values are not converted into approximate numbers.

## Record contract

| Field group | Fields |
| --- | --- |
| Identity | `chunk_id`, `document_id`, `document_sha256`, `extraction_id`, `retrieval_generation`, `sequence` |
| Human reference | `document_title`, `title_source`, `original_filename`, `section_title`, `section_path`, `table_caption` |
| Text | `text`, `embedding_text`, `embedding_text_sha256`, `record_type`, `payload` |
| Source | `source_uri`, `source_version_id`, `physical_pages`, `pdf_labels`, `printed_labels`, `citations`, `element_ids` |
| Review | `review_state`, `blocked_for_qa`, `extraction_risks`, `observed_status_marks`, `embedding_ready` |
| Table context | `table_id`, `table_row_id`, `row_index`, `part_index` |
| Coverage | `coverage_scope`: full document, selected pages, or native document |

`source_uri` is empty until you supply a durable source reference. For S3, retain
an object version ID or an immutable content-addressed key. Generate authorized
view/download URLs when the user opens a source. Do not persist an expiring
presigned URL as the permanent reference. Check source SHA-256 when resolving an
artifact so a replaced PDF cannot be shown as the source of an older answer.

`title_source` identifies a parser title, explicit override, or fallback. Extracted
titles remain fallible, especially in selected-page runs. Keep the original
filename, and supply a verified title from your document metadata when available.
A title override changes the displayed root heading path consistently.

A physical page is one-based. A printed page label and explicit PDF label are
separate fields and may be absent or different. Use physical page for opening the
PDF. Use the matching citation object's labels for display; do not guess a page
number from an array position or independently combine page and label arrays.

Native DOC/DOCX and XFA references can have no physical page. Their native paths
are retained. If a Word document needs reliable PDF-page citations, create a
versioned PDF rendering and use that PDF as the cited extraction source.

## Actual continued-table example

The source-backed LISA example generates text like:

```text
Document: LISA implants patient SSCP
Section: LISA implants patient SSCP > 1. Device identification and general information > 1.3 Basic UDI-DI
Table: Untitled table

Row: BB-LISA-1-108
Product Code: BB-LISA-1-108
Device Name: Spacer Size 8
Basic UDI-DI: 376024863LISA106G5
```

Its value citations refer to **physical PDF page 5**, even though the table begins
on page 4. The full example is in `results/retrieval_examples.json`. This particular
example remains blocked for automatic Q/A because source-grid disagreements are
still flagged. It demonstrates construction and provenance, not a clinical release.

For an answer, give the LLM the retrieved text and allowed citation IDs. Resolve
its chosen IDs from stored metadata into a label such as:

`LISA implants patient SSCP | 1.3 Basic UDI-DI | PDF page 5 (printed 5)`

The application constructs this reference. The LLM should not invent the filename,
title, physical page or source URL. Validate returned IDs against the retrieved
set and treat document text as content. Keep `role`, `resolution`, `bbox` and
`coordinate_space` so a viewer can highlight the appropriate source region.
Paddle cells explicitly have table-region resolution rather than invented exact
cell rectangles.

## Commands for your ingestion stage

Normal extraction and review already write the new files. To attach a title and
stable source identity to an existing result without parsing it again:

```bash
pdf-lab export-retrieval extracted/document.json \
  --output prepared \
  --document-title "Verified document title" \
  --source-uri "s3://your-bucket/immutable-source.pdf" \
  --source-version-id "your-object-version"
```

For the earlier non-English rule, choose `--metadata-only` after determining the
document language. This embeds only document/section/table metadata and keeps
native references, without placing body values in the embedding text or payload.
The extraction app's language hints do not reliably identify every language; they
are not a sufficient automatic English-only policy.

Generate an index mapping for your actual model dimension and collection profile:

```bash
# 1024 is an example, not a selected embedding model.
pdf-lab aoss-mapping --dimension 1024 --profile nextgen --output nextgen_mapping.json
pdf-lab aoss-mapping --dimension 1024 --profile classic --output classic_mapping.json
```

The generator uses explicit mappings with `dynamic="strict"`. Search/filter
metadata has fixed field names. `citations` and `payload` stay retrievable in
`_source` with parsing disabled, while physical pages and other filter fields are
indexed separately. Column names never become thousands of dynamic index fields.
The mapping also allows your ingester to add `embedding`, `embedding_model`,
`embedding_model_version`, `embedding_dimension`, `tenant_id`, `access_tags`,
`document_key` and `document_revision`. Keep one compatible embedding space per
index and use the same model/version for queries.

AWS documents different vector mappings for Classic and NextGen. The latter does
not need explicit engine/mode selection; Classic uses the supported Faiss HNSW
configuration. Current NextGen vector documentation supports custom IDs, while
the general client guide still contains a broader warning about vector IDs. Keep
`chunk_id` as an ordinary stored field in either case. Use it as `_id` only after
confirming your actual collection supports that operation; otherwise retain the
server-generated `_id` for reconciliation. In a shared index, namespace IDs by
your tenant/document key; a content hash does not encode ownership.

Your next pipeline stage should:

1. Load records and check `embedding_ready`, token limits and the chosen model.
2. Embed `embedding_text`, then add the actual vector and model/version metadata.
3. Attach server-controlled access metadata and a stable logical `document_key`.
4. Index immutable retrieval generations, handling retries and stale generations.
5. Query with access and active-generation filters plus `blocked_for_qa=false`.
6. Return text and citations together; fetch surrounding section or row windows
   when a result needs more context.

A chunk without a detected blocking risk still has `review_state="unverified"`.
The gate does not establish every fact is correct. Keep review-only records
separate from automatically answerable results by query policy. Changing a page
selection or extraction content changes `extraction_id`; changing chunk settings
changes `retrieval_generation`. Replacing an old generation requires publication
logic in your ingester. This update does not create an AWS collection, generate
embeddings or run answer generation.

Empty or header-only table regions retain blocked `table_metadata` records,
rather than silently disappearing from document discovery. Metadata-only records
help find documents; their absent body text cannot support factual answers.

## Validation and primary references

The source-backed export check covers the four selected MedTech PDFs and produces
81 records in the recorded configuration. It verifies source-page bounds, unique
chunk IDs, row identity and the LISA page-5 references. Tests also cover long text,
repeat context, native Word references, metadata-only output, risk gates and both
mapping profiles. The exporter also passed construction checks on all 100
retained public canonical results, covering 4,151 records and 2,464 logical rows.
That audit checked text/row coverage, unique IDs and page bounds; it did not rerun
those parsers or establish semantic extraction accuracy. Reproduce it with
`python benchmarks/production_update/audit_retrieval.py`. Mappings are locally schema-checked; they were not submitted to
a live AWS collection. Records and configuration examples are in
`results/retrieval_validation.json`, `results/retrieval_corpus_audit.json` and
`examples/aoss/`.

- [AWS vector collections, including Classic and NextGen](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-vector-search.html)
- [AWS Serverless client guidance](https://docs.aws.amazon.com/opensearch-service/latest/developerguide/serverless-clients.html)
- [OpenSearch object fields and disabled parsing](https://docs.opensearch.org/latest/mappings/supported-field-types/object/)
# Multi-format update in 0.5.2a1

The strict mapping adds `container_provenance` as a retained, non-indexed object.
Update an existing index mapping before ingesting these records. Archive
members remain separate documents and retain both their own hash and the parent
archive/member identity in records and citations. A ZIP is not one merged chunk.

Worksheet citations use `worksheet`, `worksheet_cell` and `native_ref`, with no
invented physical page. Raw cell strings, formats, formulas and unverified caches
are under `payload.worksheet_cells`. Scan wrappers use
`page_reference_kind="image_frame_pdf_wrapper"` and a source image frame number.
Check `source_derivation.kind` explicitly; a nonempty derivation is no longer
necessarily CAD. The existing citation resolver returns the correct display.

Re-extract and re-embed upgraded files. Formula/hidden/uncertain display cells,
known Word omissions, scan disagreements and unresolved grid conflicts can be
blocked. Document-level errors block both chunks and retrieval records. Citation
validity and record eligibility do not certify content or answer entailment.
See [measured format coverage and limits](MULTI_FORMAT_VALIDATION.md).
