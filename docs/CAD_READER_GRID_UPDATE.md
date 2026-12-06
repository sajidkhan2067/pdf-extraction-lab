# CAD reader, viewport and grid update

Version `0.5.1a3` on `refactor/docling-citations-v050` addresses the remaining
MedTech DWG extraction issues with an optional local reader, native export
checks, supported sheet text instances, explicit line-grid recovery and scoped
retrieval gates. The Python extraction pipeline and web UI retain their existing
entry points. This remains a native annotation text service, not a CAD plotter.

## Enable the reader

**The new DWG reader requires server configuration.** Without it, an existing
`PDF_LAB_DWG2DXF` configuration continues to use LibreDWG and retain its errors.
DXF inputs need no external reader.

Install the Python CAD extra and use an approved .NET 10 SDK to build the pinned
MIT-licensed ACadSharp dependency. The lock file fixes ACadSharp to `3.8.67` and
its NuGet content hash. Microsoft lists .NET 10 as an active LTS release;
[its support policy](https://dotnet.microsoft.com/en-us/platform/support/policy/dotnet-core)
also explains the servicing obligations of a self-contained deployment.

```bash
python -m pip install -e '.[cad,dev]'
python scripts/build_cad_bridge.py --output build/cad_bridge
export PDF_LAB_CAD_BRIDGE="$PWD/build/cad_bridge/CadTextBridge"
export PDF_LAB_CAD_FONT=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf
pdf-lab extract drawing.dwg --output extracted-cad
./run.sh
```

Use `--dotnet /approved/path/dotnet` for an explicit SDK and
`--nuget-config /approved/NuGet.Config` for an internal package feed. The build
script publishes Linux x64 with its runtime; no SDK, NuGet request or dependency
download is needed while processing documents. Package the complete publish
directory, the Python extra, approved fonts and the existing offline Docling
models in the server/container image. A converter filename alone is insufficient:
the app host, its DLLs and runtime files must stay together.

`/api/health` reports `dwg_reader="acadsharp_bridge"` when configured. An
explicit bridge path takes precedence over `PDF_LAB_DWG2DXF`. Reader failures
are explicit; there is no silent hosted fallback. The tested deployment is Linux
CPU with .NET 10.0.15. This update does not qualify AWS Lambda/Fargate resource
requirements or claim that the existing Docker recipe includes the bridge.

## Reader and export validation

The small optional C# process reads DWG with `Failsafe=false` and retains unknown
entities for diagnostics. It snapshots native data before DXF export. Python
then verifies the exported data independently of the writer:

| Snapshot | Checks |
| --- | --- |
| TEXT/MTEXT/ATTRIB/ATTDEF | Native handle, raw string, type, owner and attribute tag |
| Text placement | Insertion point, height, orientation, layer, invisibility and supported formatting geometry |
| INSERTs | Block identity, insertion, scale, rotation, extrusion and array settings |
| LINEs | Native endpoints used by explicit-grid recovery |
| VIEWPORTs | Position, scale inputs, direction, target, twist, flags, activity and frozen layers |
| Layers/layouts | Visibility/plot state and layout-to-block ownership |

The bridge, reader DLL, original DWG, intermediate DXF and evidence hashes are
recorded. `cad/reader_evidence.json` retains the native inventories, runtime and
every notification. Missing or changed text/context creates a blocking finding.
Floating-point context comparisons allow machine precision and a small absolute
tolerance; source text strings are compared exactly, without numeric conversion.

Exact known notifications about visual styles, encrypted solid geometry and
dimension-association export metadata are retained as warnings outside this
annotation snapshot. They do not establish a complete editable drawing export.
The native cached annotation text remains authoritative; dimensions and fields
are not recalculated. A table-style extension map is exempt only when no native
ACAD_TABLE exists. Null sort-table references are distinct from missing nonzero
entity handles. New messages, reader errors, exceptions, truncated diagnostics,
unknown graphical entities and other unresolved metadata remain blocking.

These are explicit extraction-scope decisions, not a generic warning filter.
There is no claim that source files are complete or that original authors used
correct values. Separate independent PDF facts remain necessary for accuracy
evaluation.

## Sheet text and viewport boundaries

Supported positive-size rectangular orthographic top views map native Model
annotations into the selected paper layout. Transformation and clipping bounds,
viewport handle, frozen layers, source annotation and estimated paper bounds
remain in the manifest. The Model inventory retains its original values and IDs;
sheet instances have distinct IDs and explicit native origin.

Manifest insertion coordinates retain native entity semantics, including OCS
for TEXT/ATTRIB and WCS for MTEXT. Estimated annotation bounds and native grid
bounds use CAD world coordinates and drawing units; viewport `paper_bounds`
use native paper-layout units. These are not PDF boxes. Canonical citation
`bbox` values use generated PDF points with a top-left origin, as declared in
each citation's `coordinate_space`.

The mapper uses text bounds and a one-text-height margin. Font substitution can
affect those estimates. It copies only fully contained annotations. Partially
clipped text, unknown bounds, overlapping viewports, perspective, non-top views,
front/back clipping and nonrectangular clipping remain unresolved and gated.
An off viewport is not mistaken for a visible sheet view. Plot-disabled and
viewport-frozen layers are excluded from that sheet instance.

This is **text membership**, not a rendering of the original sheet. PDF page
numbers still identify the generated annotation rendition. Native layout names
and viewport/entity references provide additional context; they do not invent
original CAD page numbers. Missing Model content also remains a risk for each
dependent sheet view.

## Complete native line grids

The adapter recognizes a restricted complete rectangular grid from explicit
axis-aligned native LINE entities. It requires complete boundary rules, a
compatible text header with one label per column, and uniquely located nonempty
body-cell annotations. It preserves native fractions, brackets, unit strings,
line breaks and header character spans. No missing value is synthesized.

The detected grid is projected into the existing canonical table, logical row,
CSV and retrieval-row contracts. Each cell and header points to its actual
generated PDF page/region and native annotation handles. Generic PDF glyph/grid
repair cannot overwrite these native cell strings. The same native table can
appear in Model and a supported viewport; those are separate presentation
contexts of one source table.

Sparse control-panel frames are not automatically treated as tables. Likely
grids with colliding/missing values or ambiguous headers retain native text with
an explicit relationship warning. Merged/ragged cells, arbitrary borderless
tables, native ACAD_TABLE semantics and joining separate original CAD sheets are
not solved by this rule. A tabulated multiline annotation can still remain exact
plain text rather than a structured grid. The earlier PDF table pipeline remains
separate.

## Retrieval and citation safety

Original/derived hashes, generated physical pages, boxes, native handles and
text ranges remain mandatory. `payload.cad_annotations` now also carries
viewport origin, native grid ID and grid position. Header citations participate
in row eligibility, so a row cannot use a known-damaged header as unchecked
context.

An error explicitly scoped to CAD annotations blocks its named elements and
dependent cells instead of every unrelated record on the same generated page.
Unknown document-level conversion failures still block the document. Partial
sheet coverage remains a sheet risk. `blocked_for_qa` continues to gate citation
resolution; acknowledging a warning does not certify its content.

Re-extract and re-embed existing CAD uploads. `cad-text-3`, the new reader,
viewport instances and grid rows can change generated pages, record IDs and
citations. Do not mix the previous records with new PDF artifacts.

## Validation and practical limits

The [new measured summary](../benchmarks/medtech_cad/measured/a3/summary.json)
and [execution report](../benchmarks/medtech_cad/measured/a3/execution.json)
record a fresh real Docling run on all 19 pinned public Amico DWGs. The
[source manifest](../benchmarks/medtech_cad/sources.json) and original selected
PDF checks remain unchanged. No generated PDF is used as evaluation input.
The generated annotation rendition is an output of the adapter, not a ground
truth drawing.

The run preserves all 1,058 original annotations, checks 52 selected external
facts from five published PDFs, and checks the detected grid's cell strings and
citations. It checks reader-to-export text/context preservation separately from
independent correctness. The report also separates native annotations from
additional sheet instances and table rows, whose extra records change the
retrieval denominator. Unblocked means no detected blocking risk, not certified
accuracy or answer entailment.

The tested output has 999 of 1,058 original annotations represented in eligible
Q/A records, compared with 19 previously. There are 1,845 total records, including
new sheet instances and table rows; 215 remain blocked. The complete native
valve grid has 11 columns and nine data rows. The
[example retrieval row](../benchmarks/medtech_cad/measured/a3/table_row_example.json)
retains both the source values and individual header/value citations.

The [rejected libdxfrw probe](../benchmarks/medtech_cad/measured/a3/rejected_reader.json)
records another public open-source reader considered during the work. Its
export failures and missing dimension text disqualified it as the fallback.

Limits remain: 100 MiB source input, 100,000 expanded Python entities, 20,000
annotations including viewport instances, 10 million annotation characters,
1,000 generated pages/layouts, a 180-second CAD wall/CPU budget and a 120-second
reader subprocess timeout. The bridge separately bounds its native census to
200,000 entities, native text to 20,000 objects/10 million UTF-16 characters,
notifications to 10,000, DXF output to 256 MiB and evidence to 64 MiB.

The bridge has a 256-MiB managed heap budget and a 16-GiB virtual-address cap on
POSIX. Virtual reservation is not a physical RAM requirement or a physical-memory
guarantee. CoreCLR's anonymous JIT mappings conflict with a global file-size
limit, so the bridge's durable outputs use a bounded stream; the Python PDF
worker restores its 256-MiB file cap after the bridge exits. Legacy/DXF workers
retain their 4-GiB address-space cap. The process boundary and these limits are
not a complete OS/container security sandbox.

The original drawing hierarchy, arbitrary title-block recognition, unavailable
external references, outlined/raster-only text and arbitrary CAD semantics remain
outside the validated profile. The reported remaining blocks are preserved.

## Reproduce

After configuring the approved bridge and offline Docling model bundle:

```bash
export PYTHONPATH=src:.
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
python -m benchmarks.medtech_cad.fetch
python -m benchmarks.medtech_cad.run --output results/medtech_cad/fresh_a3
python -m benchmarks.medtech_cad.a3_report \
  --runs results/medtech_cad/fresh_a3 \
  --previous results/medtech_cad/final_notes \
  --output results/medtech_cad/a3_comparison
python -m pytest -q
```

`--previous` refers to a reproduced `0.5.1a2` run on the same pinned originals.
The historical reports remain separate. Python tests include controlled
negative cases; their count is not a count of independently verified public
documents. Binaries, SDKs, full corpus files and model weights are not bundled
in Git.
