# Manufacturer MedTech DWG checks

This page records the historical `0.5.1a2` run. The later
[reader, viewport and native-grid update](../../docs/CAD_READER_GRID_UPDATE.md)
and its [measured summary](measured/a3/summary.json) record `0.5.1a3` separately.

Measured on 2026-12-05 on `refactor/docling-citations-v050`, exporter `0.5.1a2`,
against baseline commit `686b423ef782e5fe76eabdc7888467292d18bdfb` (`0.5.1a1`).

The corpus contains **19 actual public Amico manufacturer DWGs**, covering
medical gas outlets, alarms, isolation valves/gauges, manifolds and a gas control
panel. Source URLs, product associations and SHA-256 identities are pinned in
[sources.json](sources.json). These are one manufacturer's portfolio, not 19
independent document templates or a representative sample of every MedTech CAD
format. No evaluation input was a generated PDF or synthetic CAD file.

The run also acquired 15 published same-product drawing PDFs. Selected facts
were visually transcribed from **five** of them: Chemetron console outlet,
gas control panel, isolation-valve gauges, simplex manifold and dual-line
regulating station. [checks.json](checks.json) records the expected strings,
native handle chains, reference PDF hashes and physical reference pages. The
other ten PDFs are reference acquisitions, not ten independently scored tests.

## Findings and corrections

| Observed issue | Change and remaining limit |
| --- | --- |
| Native `3` followed by stacked `9/32` flattened to `39/32` | Serialize stack tokens with a boundary: `3 9/32`. Retain raw codes, prior parser text and token spans. No arithmetic or unit conversion. |
| Similar mixed numbers in outlet and alarm dimensions | Inserted 84 leading boundaries across the corpus; 99 numeric fraction tokens in 98 annotations were serialized. |
| Control-panel notes followed CAD storage order `1,2,4,3,7,6,5` | A constrained native geometry/numbering rule renders `1..7`. Original IDs, strings and inventory order remain available. |
| A later ball-valve PDF has a different table revision | Record the mismatch. Its USValve model numbers, J column and revised dimensions are not used to overwrite the older DWG. |
| Native spelling differs or is misspelled | Preserve source spelling. For example, `SIPPLY` is present in the original control-panel drawing; `Nitrougen` in the DWG legend differs from the PDF. |
| Separate numeric CAD entities form a valve table visually | Values and positions survive, but spatial row/header relationships are not reconstructed by the text rendition. |
| LibreDWG reports errors on 18 files | Keep conversion diagnostics blocking, including silhouette/3BD errors. Completing the run does not establish complete conversion. |
| Paper-space viewports are not reconstructed | Retain 22 viewport findings and generated-page/native-layout distinctions. Original sheet citations are not invented. |

Signed/decimal/caret/improper stacks, zero denominators and other unsupported
stack forms remain blocking. The new fraction rule accepts unsigned proper
integer components of at most 16 ASCII digits each, with `/` or `#` dividers.
The public corpus exercises `/`; diagonal `#` and unsupported forms have focused
unit tests, not manufacturer-corpus coverage claims.

The note-order rule requires visible contiguous single-line TEXT entities with
the same owner, layout, layer and positive text height; zero rotation; default
extrusion; a tightly aligned column; bounded vertical spacing; and numbers
exactly `1..N` in physical top-down order. It does not sort arbitrary text by
its numbers or establish general drawing reading order. Ambiguous cases remain
unchanged. See [the CAD contract](../../docs/CAD_TEXT_EXTRACTION.md) for bounds.

## Measured results

| Check | Before | After |
| --- | ---: | ---: |
| Real DWGs completing the actual Docling route | 19 | 19 |
| Selected externally transcribed value/text facts | 43/52 | 52/52 |
| Independently inspected numbered-note order | 0/1 | 1/1 |
| Retrieval records | 1,097 | 1,097 |
| Records blocked for Q/A | 1,097 | 1,077 |

All 1,058 native annotation raw strings, handle chains, IDs and previously
recorded source geometry were preserved. Eighty-four serialized annotation
strings changed with explicit derivation metadata. The generated text rendition
contains 69 pages. The final run checked 1,068 exact annotation text pieces,
1,107 passage-range citations and 656 native Docling references, with zero
citation-contract failures. Citations bind the original DWG hash and generated
PDF hash, generated physical page, box, CAD layout and native handles.

**These numbers are not a document-wide accuracy score.** The 52 selected facts
cover five reference PDFs. Raw-string equality and citation checks validate
preservation and traceability, not missing content, original title hierarchy,
complete transcription, full table semantics or answer correctness. Only 20
records are unblocked; 1,077 remain blocked because unresolved conversion and
layout risks were not waived. Unblocked records are not certified as correct.

The generated annotation PDF is the adapter output and the input to the real
Docling stage. It is not a source CAD plot or an independent ground truth.
Printed reference-PDF page numbers in `checks.json` are comparison evidence;
they do not replace generated-rendition page references in retrieval records.

## Evidence

- [Before/after comparison](measured/comparison.json)
- [Baseline execution](measured/before.json)
- [Final execution, selected facts and citation audit](measured/after.json)
- [Corrected fraction retrieval record](measured/corrected_fraction_record.json)
- [Numbered-note ordering evidence](measured/numbered_notes_evidence.json)
- [Acquisition failures excluded from testing](acquisition_failures.json)

The earlier [public engineering CAD evaluation](../cad/README.md) remains a
separate historical result. It must not be relabeled as MedTech evidence.
Blocked GE/Beacon listing/download requests and Philips HTML responses did not
count as CAD tests. Full manufacturer DWGs/PDFs and model artifacts are not
redistributed in this repository; the fetcher downloads originals and rejects
changed hashes. Public availability is not a redistribution license.

## Reproduce

Use the approved local converter and offline Docling model bundle described in
the [CAD setup](../../docs/CAD_TEXT_EXTRACTION.md), with the optional CAD and dev
dependencies installed. The measured runtime was Linux CPU, Python 3.12.16,
Docling 2.151.1, ezdxf 1.4.5, ReportLab 4.5.1 and the pinned LibreDWG build from
the setup guide. No hosted parsing service or remote LLM was used.

```bash
export PYTHONPATH=src:.
export PDF_LAB_DWG2DXF=/opt/libredwg/bin/dwg2dxf
export DOCLING_ARTIFACTS_PATH=/opt/models/docling
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
python -m benchmarks.medtech_cad.fetch
python -m benchmarks.medtech_cad.run --output results/medtech_cad/fresh
python -m pytest -q
ruff check src tests benchmarks/medtech_cad
```

Fresh runs require a new output directory. The benchmark rejects a native parser
fallback as a successful Docling result. To compare a separately reproduced
baseline from commit `686b423` with a new run:

```bash
git worktree add --detach /tmp/pdf-lab-before 686b423
PYTHONPATH=/tmp/pdf-lab-before/src:. python -m benchmarks.medtech_cad.baseline \
  --output results/medtech_cad/baseline_full
python -m benchmarks.medtech_cad.compare \
  --before results/medtech_cad/baseline_full \
  --after results/medtech_cad/fresh \
  --output results/medtech_cad/comparison.json
```

The baseline used the same source manifest, extraction options and preservation
checks before the fixes. Its exact run metrics are retained in `measured/before.json`.
The full software suite passed **241 tests**, with **125 skipped**. These software
checks are separate from the 19 fresh public-DWG runs and selected external facts.
