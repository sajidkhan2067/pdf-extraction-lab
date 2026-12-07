# Public multi-format validation

This cohort has 18 original public files and a separately pinned TIFF transcript.
It includes MedTech/healthcare forms, risk workbooks, manufacturer identifier
reports, a real scan, public archives and an explicitly unsupported legacy XLS.
Files are pinned by SHA-256 in `sources.json`; publisher updates are not silently
accepted. Corpus binaries and model weights are not committed.

```bash
export PYTHONPATH=src:.
export DOCLING_ARTIFACTS_PATH=/approved/offline/docling/models
export HF_HUB_OFFLINE=1
export TRANSFORMERS_OFFLINE=1
python -m benchmarks.formats.fetch
python -m benchmarks.formats.run --output results/formats/fresh
python -m benchmarks.formats.report --runs results/formats/fresh --output results/formats/summary
python -m pytest -q
```

Fresh inference requires a new output directory. Inspect per-document statuses,
blocks and citation failures; a completed extraction can contain blocked content.
The manufacturer ZIP evaluation explicitly parses four pages out of 620, not
the entire archive. XML/schema ZIP entries are inventoried as unsupported. The
native workbook adapter does not calculate formulas or infer business tables.
The initial binary DOC title omission remains a blocked capability boundary.

`checks.json` has 12 selected facts visually transcribed from original PDF pages.
The TIFF transcript is publisher ground truth for one image. A second workbook
decoder and matching product/GTIN pairs across publisher files are preservation
and consistency checks, not comprehensive accuracy measurements. Controlled
unit-test inputs exercise negative conditions separately and are not counted as
public evaluation documents.

See [the measured summary](measured/summary.json), [per-file execution](measured/execution.json)
and [implementation, corner cases and limits](../../docs/MULTI_FORMAT_VALIDATION.md).
