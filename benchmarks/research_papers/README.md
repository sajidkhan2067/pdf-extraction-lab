# Research-paper regression evaluation

Six unchanged public research PDFs, 82 full physical pages. This is a deliberately
selected development set. The 37 source-reviewed assertions are neither complete
transcripts nor held-out accuracy measurements. See
[the validation report](../../docs/RESEARCH_PAPER_VALIDATION.md).

## Acquire and verify sources

```bash
.venv/bin/python -m benchmarks.research_papers.acquire
.venv/bin/python -m benchmarks.research_papers.acquire --verify-only
```

`sources.json` freezes the original URLs, SHA-256 digests and page counts.
Acquisition rejects changed files. Upstream URLs may disappear. No generated PDF
fixtures, credentials, model weights or original PDFs are committed.

## Run the application

Configure an approved Docling bundle first. The recorded environment is in
`environment.json`; the primary layout and table model bytes were identical in
both runs. An optional formula model is used only in the separate formula probe.

```bash
export DOCLING_ARTIFACTS_PATH="$PWD/models/docling"
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
export OMP_NUM_THREADS=4
export MKL_NUM_THREADS=4
.venv/bin/python -m benchmarks.research_papers.verify_models
.venv/bin/python -m benchmarks.research_papers.run --output results/research_papers/current
.venv/bin/python -m benchmarks.research_papers.evaluate \
  --improved results/research_papers/current --output results/research_papers/current_evaluation.json
```

This performs layout/table inference for all 82 pages. `--source bert` selects a
complete paper. Full results and source crops stay in the local results directory.
The normal UI still extracts all pages of any upload; manifest page counts never
control normal extraction. Already completed identical batch checkpoints can be
reused; use a new output directory to require fresh model inference.

The frozen baseline was produced from parent commit
`a9629422f97b4e69d67fb8dab2c0a35c54518daa` with the same `run.py` harness. To reproduce
it, use that version of `src/pdf_extractor` in a separate checkout and this harness.
Keep its output in `results/research_papers/baseline`. The current app will not
reproduce old mistakes simply by naming a folder `baseline`.

The evaluator reports missing runs as untested. It does not substitute the
committed summary for an absent extraction. To isolate assembly improvements
from perception, retained raw baseline Docling output can also be replayed:

```bash
.venv/bin/python -m benchmarks.research_papers.reassemble
.venv/bin/python -m benchmarks.research_papers.evaluate
```

This replay is explicitly distinct from fresh inference. `checks.json` records
assertions, selected physical pages and corrections to the initial gold entries.
Numeric checks preserve digits and trailing zeros. Native token overlap is an
omission diagnostic, never a ground-truth accuracy score.

## Optional equation probe

The `code_formula` model must be provisioned in the bundle before enabling this.

```bash
.venv/bin/python -m benchmarks.research_papers.formula_probe
```

This converts physical Attention page 4, CheXNet page 2 and TableFormer page 6
with actual local model inference. Candidates preserve original text, remain
unverified and are blocked for Q/A. A known TableFormer candidate omits the line
containing `512`; the omission hint should flag it. Passing the probe verifies
the candidate/gating workflow, not mathematical correctness.

## Evidence and software regressions

`measured/` contains compact execution records and assertion results from the
recorded runs. Selected derivative source/model fixtures are in
`tests/fixtures/research_papers`, with URLs, hashes and physical pages.

```bash
.venv/bin/pytest -q tests/test_research_papers.py
.venv/bin/ruff check src scripts tests benchmarks/research_papers
node --check src/pdf_extractor/static/app.js
```

The tests cover demonstrated errors and conservative rejection of unsafe repairs.
They do not establish all-page scientific, equation, reference or table fidelity.
