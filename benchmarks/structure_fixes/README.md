# Form scope and RAG passage update, 0.6.0a2

This update repairs derived form headings and RAG passage construction. The
parsing models are unchanged and standard Docling remains the default. The old
model-comparison results in `benchmarks/granite/` remain historical evidence.

## Measured changes

The before replay imports the code at commit `86e02d0`. The after replay uses
this update. Both read identical original files and native parser documents;
their native IDs, page maps and artifact digests must match before publication.

| Public original and check | Before | After |
| --- | --- | --- |
| Thorecon IFU, both pages, prose passages | 35 | 22 |
| Same IFU, prose passages under 200 body characters | 8 | 2 |
| Same IFU, median prose body characters | 404 | 708.5 |
| Same IFU, standalone heading passages | 1 | 0 |
| Two selected contraindication items at a forced 700-character embedding limit | Both lost the qualifying lead-in | Both keep the lead-in in every matching passage |
| PMCF evaluation report, physical page 5 | Form labels absent from the section tree; Granite duplicates prose labels | Both form section headings projected; 13 Granite duplicates retained inactive |
| Separate PMCF plan, physical pages 5-6, standard Docling | Section A remains a table cell | Section A projected; existing prose representation of Section B preserved |

Sources and exact SHA-256 values are in [sources.json](sources.json), with the
original four-PDF sources retained in their existing manifests. The two additional
PDFs were downloaded from their original publisher sites and visually inspected.
No generated PDFs were used. These are development regression examples, including
related template families, rather than an independent enterprise acceptance set.

The [comparison](measured/comparison.json) separates metrics from the full
[before](measured/before.json) and [after](measured/after.json) evidence. "Tiny"
means a prose body shorter than 200 characters, excluding metadata prefixes and
table-row records. A real short section can remain short. Fewer passages is not
by itself evidence of better retrieval or answer accuracy.

## Implemented behavior

- `passage_flows.py` treats ordinary paragraph/list containers as soft boundaries.
  Section changes, sidebars/unknown containers, processing modes and missing-page
  gaps remain boundaries. The native group paths survive in passage segments.
- A detected colon lead-in or explicit native parent list item is repeated with
  its exact source references when its list crosses a passage boundary. A qualifier
  that cannot fit is retained and the oversized record is blocked. Its negation
  is not discarded to satisfy a length limit. Other implicit list relationships
  still require broader validation.
- Headings that only introduce child sections or tables remain in context instead
  of creating separate embeddings. Normal heading-only documents still retain a
  fallback record. This policy applies to `retrieval.jsonl`; `chunks.jsonl` is the
  legacy diagnostic/compatibility stream.
- `forms.py` requires an explicit section label, emphasized native typography,
  matching literal field labels and an unambiguous location. It inserts derived
  heading references before the existing table. It supports the checked one/two
  column form layouts and abstains on unsupported evidence. It neither fills
  missing values nor changes the model's cells or grid dimensions.
- Duplicate form prose is suppressed only when its literal and native source
  position agree. Raw/native evidence is retained. Form rows carry
  `form_value_status`; `not_established` means a value was not transcribed, and
  does not certify the visible source is blank.
- `risks.py` scopes element diagnoses to their targets and propagates heading
  uncertainty to dependent section content. Page/document failures remain broad
  gates. A table error no longer blocks unrelated prose solely because it shares
  the page. This changes release scope, not extraction correctness.
- Unverified figure text is excluded from the default RAG export and enumerated
  in its manifest. An explicit audit export can include it, still blocked.
  Empty grid rows produce blocked metadata rather than answerable value records.

## What remains unresolved

On the original PMCF evaluation page, Granite still has conflicting table-grid
relationships. **18 of 19** final records are blocked, including the empty-grid
metadata record. The independent header passage remains available. Both derived
headings are present, but the form is not declared correct for automatic Q/A.
Standard Docling retains one blocked empty-grid metadata record on that page.

The new PMCF plan page 6 is represented as prose by both tested backends; the
update preserves that representation. Its footnote markers and blank fields are
not a gold test of filled-form value extraction. Spanning form instructions can
still be represented within model table cells. No general form or table rewrite
is claimed. Non-cover selected-page runs can retain filename title fallbacks;
use approved source metadata when supplying an explicit document-title override.

The original seven selected scientific/device table rows still pass in native
output and application projection for both engines. Source page and native
artifact checks pass. Citation audits of the retained runs report no contract
failures; they validate references/ranges against extracted evidence, not every
character against an independent full transcription.

## Fresh inference and software checks

Fresh standard-Docling inference covered both pages of the three-column Thorecon
IFU and pages 5-6 of the separate 12-page PMCF plan. Fresh Granite 500M CPU inference
covered PMCF plan page 6. All three jobs completed without fallback. The observed
Granite application wall time was 89.681 seconds for that page; the worker peak
RSS was approximately 3.7 GiB. This is not a production memory floor or GPU latency
estimate. See [fresh_execution.json](measured/fresh_execution.json).

**216 software tests passed, 129 skipped, zero failures.** The skips require
unavailable original corpus files or evaluation outputs. Ruff, JavaScript syntax
and whitespace checks passed. See [software_checks.json](measured/software_checks.json).
The frozen regression fixtures are actual public parser outputs, supplemented by
model-object negative controls. No 2B/CUDA inference or AWS deployment was run.
There is no measured whole-corpus accuracy, production-template coverage or
RAG-answer accuracy claim.

## Reproduce

Prepare the existing standard and Granite model artifacts as described in
[the Granite guide](../../docs/GRANITE_EXPERIMENT.md), then run from the repo root:

```bash
python -m benchmarks.structure_fixes.acquire
export PDF_LAB_GRANITE_MODELS_PATH="$PWD/models/granite"
export DOCLING_ARTIFACTS_PATH="$PWD/models/docling"
python -m benchmarks.structure_fixes.run --stage infer \
  --output results/granite_validation/structure_fresh

git worktree add --detach ../granite_before_fixes 86e02d0
PYTHONPATH="../granite_before_fixes/src" python -m benchmarks.structure_fixes.run \
  --stage project --input results/granite_validation/structure_fresh \
  --output results/granite_validation/structure_before
python -m benchmarks.structure_fixes.run --stage project \
  --input results/granite_validation/structure_fresh \
  --output results/granite_validation/structure_after
```

Fresh inference requires a new output directory. Projection never regenerates
model predictions. To reproduce the previous four-source checks, run the existing
Granite comparison first, replay into `results/granite_validation/structure_fixes`,
and run its citation audit. Run pytest with the JUnit path
`results/granite_validation/structure_software_checks.xml`, then
`python -m benchmarks.structure_fixes.publish`. The publisher checks unchanged
native identities and page maps before writing measured records.

For OpenSearch, regenerate and re-embed the updated `retrieval.jsonl` and replace
records by retrieval generation. See [the handoff](../../docs/OPENSEARCH_HANDOFF.md).
