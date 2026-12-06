# CAD annotation extraction on the Docling branch

Version `0.5.1a3` adds an optional validated local reader, supported viewport
instances and complete native line grids. See the
[reader/grid update and setup](CAD_READER_GRID_UPDATE.md) for current validation,
reader configuration and resource-limit differences from the legacy path.

This optional route accepts DWG and DXF drawings and creates a searchable PDF
containing their native text annotations. It then runs the configured Docling
pipeline on that PDF and projects the native CAD strings into the canonical
output, retaining the model predictions separately. The output includes source
citations, native attribute tags, layout names and entity handle chains.

The PDF is a **reflowed annotation text rendition**. Original drawing geometry,
sheet positions, columns, rotations, fonts and plot appearance are not reproduced.
Native insertion points, extrusion, rotation, text height and layer are recorded separately.
This matches a text-only ingestion use case; it is not a CAD plotting service.

## Accepted files

| Input | Behavior |
| --- | --- |
| DXF, ASCII or binary | Read native data with ezdxf; no external converter |
| DWG | Configured ACadSharp bridge when present, otherwise configured LibreDWG `dwg2dxf`; followed by the DXF path |
| DWS / DWT | Accepted when the bytes identify a supported DWG/DXF container |
| DSW | Accepted only if the bytes actually identify CAD data; a Microsoft workspace is explicitly rejected |
| SLDDrw, EDRW, IDW, DGN, DWF, STEP and other native formats | Require a suitable source-application export; not implemented by this adapter |

The filename does not establish the format. A PDF, ZIP or programming workspace
renamed to `.dwg` or `.dsw` does not become a CAD drawing. Standard PDF/DOC/DOCX
routes remain available. CAD is an optional dependency, reported in `/api/health`.

## Setup and use

Use the existing Python environment and install the CAD extra:

```bash
python -m pip install -e '.[dev,cad]'
export PDF_LAB_CAD_FONT=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
pdf-lab extract drawing.dxf --output extracted-cad
pdf-lab extract drawing.dxf --cad-layout Model --output extracted-model
pdf-lab serve
```

The upload UI accepts CAD files, previews the generated PDF, and offers its PDF,
native CAD manifest and complete export ZIP. `--cad-layout` can be repeated and
uses exact layout names. Omitting it inventories all layouts. Invalid, empty or
duplicate selections are rejected. PDF `--pages` refers to generated text pages.

For DWG, install an approved local converter and set its absolute executable
path on the server:

```bash
export PDF_LAB_DWG2DXF=/opt/libredwg/bin/dwg2dxf
pdf-lab extract drawing.dwg --output extracted-dwg
```

No converter is downloaded during document processing. The measured experiment
built LibreDWG from source commit
`50443bce347feac3521aa59956948f84aa155a2d`, reporting version
`0.15.9520-0-g50443bc`. The executable hash and reported version are saved for
each DWG conversion. The following reproduces that local build with a C compiler,
Git, CMake and Ninja installed:

```bash
git clone https://github.com/LibreDWG/libredwg.git libredwg
cd libredwg
git checkout --detach 50443bce347feac3521aa59956948f84aa155a2d
git submodule update --init jsmn
cmake -S . -B build -G Ninja \
  -DBUILD_TESTING=OFF -DBUILD_SHARED_LIBS=OFF \
  -DENABLE_LTO=OFF -DCMAKE_BUILD_TYPE=Release
cmake --build build --target dwg2dxf -j 2
export PDF_LAB_DWG2DXF="$PWD/build/dwg2dxf"
```

ezdxf is MIT licensed, ReportLab uses a BSD license, and the optional LibreDWG
executable is GPLv3 or later. Converter binaries and fonts are not bundled in
this repository. A deployment must account for its chosen dependencies and
their distribution terms. PyMuPDF, a hosted converter and a remote LLM are not
used by this CAD route. Docling still needs its approved local model artifacts.

The tested runtime is Linux CPU. A Linux container can package the Python extra,
approved font, converter and offline Docling model artifacts. This update did
not build a container or test AWS/serverless execution. It does not establish
throughput or memory requirements for a production workload.

## Processing and value preservation

The adapter keeps these operations separate:

| Module | Responsibility |
| --- | --- |
| `cad.contracts` | Typed annotations, diagnostics, quotas and versioned manifest |
| `cad.worker` | Byte identification, resource limits, DWG subprocess, audit and artifact hashes |
| `cad.bridge` / `tools/CadTextBridge` | Optional strict reader, immutable native snapshot, text/context export checks and scoped notifications |
| `cad.inventory` | Native TEXT/MTEXT/ATTRIB/constant ATTDEF, nested blocks, arrays and available cached dimension/leader annotations |
| `cad.text` | Native stack-token serialization with fraction boundaries and explicit unsupported-stack evidence |
| `cad.ordering` | Local numbered-note ordering when numbering, orientation and aligned native geometry agree |
| `cad.viewports` | Supported rectangular orthographic text instances; explicit exclusions and unresolved clipping/overlap |
| `cad.grids`, `cad.grid_projection` | Complete explicit native line-grid recovery, source spans, canonical cells and row citations |
| `cad.rendition` | Unicode PDF, word wrapping, page allocation and exact source string spans |
| `cad.projection` | Native strings as canonical text, retained inactive Docling predictions, provenance and known-risk findings |

Hidden annotations remain in the manifest and are omitted from the text PDF.
Layer visibility and inherited INSERT visibility are applied. Nested instances
retain distinct handle/instance chains. Missing external references are reported
without opening external files or making network requests. Fields are never
executed. Block cycles and expansion limits stop conversion.

`raw_text` retains the native source representation, including MTEXT codes.
`text` retains ezdxf's plain-text representation except for explicit stack-token
serialization. Flattening `3` followed by a stacked `9/32` into `39/32` changes
the value. `cad-text-2` inserts a token boundary and emits `3 9/32`. Unsigned
proper integer fractions with `/` or `#` dividers are serialized using `/`,
without arithmetic, rounding or unit conversion. Numerators and denominators
are retained verbatim and are limited to 16 ASCII digits each. Zero denominators,
signed/decimal/improper stacks and caret-style tolerances remain unresolved and
emit blocking `CAD_STACKED_TEXT_UNINTERPRETED`. This intentionally narrow rule
does not establish arbitrary mathematical semantics.

`text_derivation` retains the prior parser string and each native stack's
numerator, denominator, divider and exact span in the serialized annotation.
Original MTEXT codes are never overwritten. Ordinary literal text such as
`39/32` is not changed by guessing that it means a mixed number. Dynamic
expressions and undecoded Unicode escapes remain explicit errors.

Each rendered annotation keeps a generated page, PDF box and character span.
The projection compares its native string to the PDF text layer in that region.
Numeric, sign, punctuation and unit-case changes trigger a blocking
`CAD_RENDITION_TEXT_DISAGREEMENT`; native source strings remain available.
The generic PDF glyph restorer does not rewrite native CAD strings.

This is not a claim that Docling alone recovered all text. Native CAD text
preservation is the authority for annotation strings. Docling's predictions
remain in the native JSON and inactive canonical blocks. A parser fallback is
recorded as a failure in the benchmark, never as successful Docling inference.

## Titles, subtitles, headers and reading order

CAD files generally do not encode a Word-like section hierarchy. A `TITLE`,
`DRAWING_TITLE` or `SHEET_TITLE` attribute can provide a title hint; `SUBTITLE`,
`HEADER`, `SECTION` and `SECTION_TITLE` can provide heading hints. Other heading
roles may come from an exact-text, overlapping Docling prediction on the text
rendition. All such roles retain their method and `role_verified=false`.

`CAD_HIERARCHY_UNVERIFIED` remains a warning. Original drawing hierarchy and
general reading order are not established by reflowing entity text. Plain text without
usable structure stays plain text. Layer names, heights and entity references
are retained for a future drawing-specific structure adapter. Sectioned output
is useful when these hints exist; arbitrary title-block recognition is not solved.

A local numbered-note repair handles 3 to 64 contiguous visible single-line
TEXT objects from the same owner, layout and layer, with equal positive text
height, zero rotation and default extrusion. Numbers must be exactly `1..N`
in the native top-down geometry, within half a text height horizontally and
one hundredth of a text height in depth. Vertical gaps must be half to four
text heights. Only agreement of these checks permits reordering. Duplicated
numbers, missing numbers, multiple columns, incompatible orientations or
contradicting coordinates keep storage order. The source inventory keeps its
original sequence and IDs. `order_derivation` records source and rendition
ordering, and `CAD_NUMBERED_NOTES_ORDERED` explains the local change. The rule
does not merge notes, correct source spelling or establish their parent section.

Different native annotation objects do not merge into a single RAG passage.
An individual long annotation can span generated pages; its page-specific blocks
retain the original character ranges. This favors exact source relationships
and can produce small records for short labels.

## Citation and export contract

- `document_sha256` identifies the original CAD file.
- `source_derivation.rendition_sha256` identifies the generated PDF.
- `physical_page` and `bbox` locate that exact generated PDF.
- `page_reference_kind=generated_cad_text_rendition` prevents confusing it with
  original sheet pagination; `printed_label` is unset.
- `cad_layout` and `cad_entity_handles` identify the native CAD origin.
- `payload.cad_annotations` includes annotation IDs, attribute tags, character
  ranges and text/order derivations. Original text and raw codes remain in
  `cad_manifest.json`.

The ZIP includes original CAD bytes, the text PDF, intermediate DXF for DWG,
converter diagnostics, the CAD manifest and native Docling evidence. Citations
are bound to original and derived artifact hashes before their IDs are generated.
Re-rendering with different settings or fonts can change pages, boxes and IDs.

The OpenSearch mapping generator includes the new `source_derivation` object.
Refresh a strict index mapping, regenerate records and re-embed after adopting
this exporter. No AWS resources or vectors were created by this update.

## Limits and coverage

Conversion runs in a child process. Defaults include a 180-second wall timeout,
a 180-second CPU limit, a 4-GiB address-space limit and a 256-MiB per-file output
limit on POSIX. Inputs are limited to 100 MiB; expansion to 100,000 entities;
native annotations to 20,000 and 10 million characters; block depth to 32; and
generated pages/layouts to 1,000. Exceeding a quota rejects the run instead of
silently truncating it. A missing Unicode glyph or an unbroken value that cannot
fit legibly also rejects conversion.

The following are handling states, not an assertion that every possible CAD
corner case has been tested:

| Challenge | Current handling / evidence |
| --- | --- |
| ASCII and binary DXF identification | Byte detection; public files include both kinds |
| DWG 2000, 2007 and 2018 samples | Real local conversions; version/hash/log retained |
| TEXT, MTEXT, attributes | Public native annotation and exact-string regressions |
| Nested blocks, rotations and mirrored/negative extrusion text | Native strings retained; original visual placement is not reproduced |
| MINSERT arrays | Public 75-annotation test with distinct instance chains |
| Cached dimension text | Public nested-dimension test; unresolved geometry emits an error |
| Multicolumn and multi-page MTEXT | Public R2000/R2007/R2018 files; text rendition reflows content |
| Fractions and stacked tolerances | Proper unsigned integer fractions keep token boundaries; unsupported stacks remain gated |
| Numbered note storage order | Narrow planar geometry/numbering agreement repairs local lists; ambiguous groups remain unchanged |
| Unicode/codepages | Native decoding and font coverage checked; unresolved escapes are gated |
| Hidden/frozen layers and invisible attributes | Inventory retains hidden text; visible output excludes it |
| Paper layouts and viewports | Supported rectangular orthographic text instances; partial/unsupported/overlapping views remain gated |
| Explicit native line grids | Complete rectangular grids with unique cells and a compatible header; ambiguous relationships withheld |
| XCLIP and annotative contexts | Context detection emits blocking diagnostics; clipping is not applied |
| XREF/missing blocks | Reported; external data is not fetched |
| ACAD_TABLE, images, OLE and underlays | Opaque content is flagged; a file without native text is rejected |
| GD&T tolerance entities / proxies | Treated as opaque; specialized interpretation is not implemented |
| Dynamic fields | Expressions retained literally and gated; not executed |
| Long annotations and values | Page-spanning native ranges; unbroken values are not silently split |
| Corruption/audit fixes | Audit diagnostics remain blocking; no claim of lossless recovery |
| Unknown/encrypted/version-incompatible input | Parser/converter failure is explicit; not a successful extraction |
| Cyclic blocks / expansion attack / timeout | Unit controls and process quotas reject or stop the run |
| Failed retry | Successful output markers/exports are invalidated before worker conversion |
| Missing converter/font/extra | Explicit failure; no automatic paid or hosted fallback |
| SolidWorks/Inventor/BIM/3D model formats | Unimplemented native backends; require an appropriate export |
| Production-specific drawing conventions | Unvalidated until representative original documents are tested |

See [the measured public CAD run](../benchmarks/cad/README.md). Comparing a
native inventory with its own PDF rendition tests preservation, not independent
correctness of every source annotation. An empty findings list cannot prove
completeness, hierarchy or mathematical correctness.

The [manufacturer MedTech evaluation](../benchmarks/medtech_cad/README.md)
adds 19 real DWGs and selected independent facts from five public drawing PDFs.
Its source files cover one medical gas equipment portfolio. Same-product DWG
and PDF downloads can describe different revisions; the later valve table is
explicitly excluded as a whole-table ground truth for its older DWG. Original
sheet reconstruction remains outside the text rendition. `0.5.1a3` recovers a
restricted complete explicit grid and supported viewport text contexts; other
spatial relationships remain unresolved. Unknown conversion errors remain
blocking. See the new report for the qualified reader profile.
