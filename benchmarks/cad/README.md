# Public CAD conversion and citation validation

Measured on 2026-12-05 on `refactor/docling-citations-v050`, exporter `0.5.1a1`.
The source manifest pins **28 public original engineering CAD test files** from
ezdxf and LibreDWG by repository commit, URL and SHA-256. This project did not
generate the input drawings. The PDFs are outputs of the conversion being tested.

**25 files completed CAD conversion and actual standard Docling inference on all
79 generated annotation PDF pages. Three files were explicitly rejected because
they had no recoverable visible native text.** No parser fallback counted as a
successful Docling run. These are engineering test drawings, not your private
MedTech production documents or evidence of all CAD-format coverage.

## Results

| Check | Measured result |
| --- | --- |
| Public CAD originals | 28, including five DWG files |
| Completed native CAD to PDF to Docling runs | 25 |
| Explicit no-native-text rejections | 3 |
| Generated annotation PDF pages | 79 |
| Native annotations inventoried, including hidden | 1,338 |
| Visible native annotations | 1,337 |
| Exact native text pieces and page/box mappings checked | 1,349 |
| Retained native Docling documents checked | 26 |
| Native Docling item references checked | 480 |
| Exact passage citation ranges checked | 1,381 |
| Citation contract failures | 0 |
| Retrieval records | 1,369 |
| Records blocked for known risks | 175 |
| Selected independent AutoCAD property-dump facts | 2 of 2 |
| Software tests | 207 passed; 125 skipped |
| New CAD tests included above | 33 passed |

These are preservation and contract counts, **not an accuracy percentage**.
Native inventory versus its own PDF rendition is not an independent full source
transcription. Two additional source facts come from the AutoCAD property dumps
in `2007/Text.txt` and `2018/Text.txt` in the pinned LibreDWG repository: the
native text string and handle `1C0` agree. This small independent check does not
establish correctness for every other entity.

The software skips concern unavailable older corpus files or optional engine
assets. They are not counted as passing checks. Unit controls additionally check
incorrect decimals, signs, unit case, hidden layers, cyclic blocks, budgets,
external references, dynamic fields, stacked tolerances, timeouts, stale exports
and citation hash tampering. They are not counted as public CAD documents.

## Source variety and observed limits

| Public source group | Challenge and outcome |
| --- | --- |
| `text.dxf` and negative-extrusion variant | 96 annotations each; paper viewport content is explicitly unresolved |
| `multi_insert_with_attribs.dxf` | 75 visible annotations across 25 distinct array instances; original attribute strings retained |
| `dimension_in_nested_blocks.dxf` | 20 native/cached annotations, with nested handle chains |
| MTEXT column examples, R2000/R2007/R2018 | Multi-column source text reflowed into a readable two-page rendition for each original |
| Complex inline MTEXT | Nine generated pages; stacked fraction/tolerance interpretation remains gated |
| SHX/TrueType mirror and stacked-text examples | Raw source strings retained; original font, rotation and placement are not reproduced |
| Oblique/rotated text and nested BricsCAD INSERTs | Native text retained, with native insertion metadata separate from PDF coordinates |
| Viewport and frozen-layer examples | Sheet/viewport visibility remains gated; Model content retains its own layout identity |
| Visibility example | One hidden annotation retained in inventory and omitted from visible output |
| XCLIP example | Clipping/context diagnostics retained; all affected records remain blocked |
| Image example | Embedded/raster text is opaque; affected records remain blocked |
| DWG 2007/2018 Text examples | Local LibreDWG conversion; 2018 audit changes remain blocking |
| DWG 2000/2018 general examples | Converter diagnostics and opaque content remain blocking |
| DWG 2000 simple sample | Native text conversion completed |
| ASCII R12 example | Undecoded Unicode escape interpretation remains gated |
| ACAD_TABLE-only, minimal R10 and binary R12 samples | No visible native annotations recovered; conversion explicitly rejected |

The font and renderer produce a **text rendition**, with original mathematical
codes retained in the CAD manifest. The app does not claim to reproduce a CAD
plot or resolve every title/subtitle. Hierarchy remains explicitly unverified.
Missing fonts, external references, proxy objects, rasterized/outlined text,
corrupt files, unsupported versions and source-specific conventions can still
prevent correct extraction. The [coverage matrix and implementation contract](../../docs/CAD_TEXT_EXTRACTION.md)
distinguish implemented behavior, gated content and unvalidated formats.

The measured CPU runtime used ezdxf 1.4.5, ReportLab 4.5.1 and Docling 2.151.1.
LibreDWG was built from commit `50443bce347feac3521aa59956948f84aa155a2d`.
Per-run timings include local reuse of installed/cached model assets and are not
serverless cold-start or production sizing measurements. CUDA, container builds
and AWS execution were not tested in this update.

See [summary.json](measured/summary.json), [execution.json](measured/execution.json)
and an actual [DWG-derived retrieval record](measured/dwg_text_record.json).
The record distinguishes the original CAD digest from the generated PDF digest,
with generated page, layout and native entity-handle citations.

## Reproduce

Prepare the optional runtime and approved local converter/font as described in
[the CAD guide](../../docs/CAD_TEXT_EXTRACTION.md). Configure local Docling assets
through `DOCLING_ARTIFACTS_PATH`. Then:

```bash
python -m benchmarks.cad.acquire
python -m benchmarks.cad.acquire --verify-only
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
python -m benchmarks.cad.run --output results/cad_validation/fresh
pytest -q
ruff check .
node --check src/pdf_extractor/static/app.js
```

Use a new benchmark output directory for each measured inference run. Changed
source digests, unexpected rejections, parser fallback, modified canonical
strings and citation-contract failures fail the benchmark. Expected no-text
rejections are recorded separately rather than counted as extracted documents.
Large public originals and full runtime outputs are not redistributed in Git.
Three small unchanged MIT-licensed DXF originals are retained as reproducible
software regression fixtures, with upstream attribution and hashes.
