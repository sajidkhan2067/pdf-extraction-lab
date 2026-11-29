# Local open-source candidate comparison

This benchmark is separate from the application's production dependencies. It
compares original public MedTech PDFs listed in [cases.json](cases.json), with
source URLs, SHA-256 hashes and one-based physical page windows. No PDF fixtures
are generated. Paddle receives unedited renderings of those original pages.

The 23 checks in [checks.json](checks.json) are selected source assertions on
known failures and positive controls. This is a purposive regression set, not a
held-out test set, complete gold transcription, confidence calibration or overall
accuracy estimate. Several checks belong to the same table and are correlated.

## Installation

Use Python 3.12 and separate environments. Install CPU PyTorch before installing
each candidate if running without a GPU. The recorded experiment used
`torch==2.9.1+cpu` and shared its existing installation across isolated candidate
overlays to fit this workspace. A clean installation should use separate fully
isolated environments and pin its own complete dependency lock.

```bash
python3.12 -m venv .bench/mineru
.bench/mineru/bin/pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
.bench/mineru/bin/pip install -r benchmarks/open_source/requirements-mineru.txt

python3.12 -m venv .bench/marker
.bench/marker/bin/pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
.bench/marker/bin/pip install -r benchmarks/open_source/requirements-marker.txt

python3.12 -m venv .bench/paddle
.bench/paddle/bin/pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu
.bench/paddle/bin/pip install -r benchmarks/open_source/requirements-paddle.txt
```

Marker's balanced and full-page VLM paths also require a local `llama-server`
binary on CPU. Install an official llama.cpp build and set `LLAMA_CPP_BINARY`.
The recorded run used build b12840, commit 115deee8e, Linux x64, from
<https://github.com/ggml-org/llama.cpp/releases/tag/b12840>.
The downloaded CPU archive had SHA-256
`01dae5a7f929cb0db54297d1cdb3aecce0bb52137c3d1cc9cbd085c95d264144`.

First acquire the original PDFs using the URLs in the manifest and place them at
the specified relative paths. The runner refuses a changed source hash. Existing
corpus acquisition and validation scripts are described in the root README.
Install the application's development extras for Beautiful Soup and pytest.

## Run

Run from the repository root. Execute candidate suites sequentially on a small
machine, especially when using VLMs. Cached models are reused. Do not include
first-time downloads when building a separate latency benchmark.

```bash
export ORT_DISABLE_TELEMETRY=1
export MINERU_TELEMETRY_DISABLED=1
export HF_HUB_DISABLE_XET=1

.venv/bin/python -m benchmarks.open_source.run mineru \
  --executable .bench/mineru/bin/mineru-kit --tier basic

.venv/bin/python -m benchmarks.open_source.run mineru \
  --executable .bench/mineru/bin/mineru-kit --tier standard \
  --output results/open_source_comparison/mineru_standard

.venv/bin/python -m benchmarks.open_source.run marker \
  --executable .bench/marker/bin/marker_single --mode fast

export LLAMA_CPP_BINARY=/absolute/path/to/llama-server
export LLAMA_CPP_NGL=0
export LLAMA_CPP_EXTRA_ARGS='--threads 4 --threads-batch 4'
export SURYA_INFERENCE_BACKEND=llamacpp
export SURYA_INFERENCE_PARALLEL=1

.venv/bin/python -m benchmarks.open_source.run marker \
  --executable .bench/marker/bin/marker_single --mode balanced \
  --output results/open_source_comparison/marker_balanced

.venv/bin/python -m benchmarks.open_source.run marker \
  --executable .bench/marker/bin/marker_single --mode vllm \
  --output results/open_source_comparison/marker_vlm

.bench/paddle/bin/python -m benchmarks.open_source.run paddle \
  --paddle-engine transformers --timeout 900

.venv/bin/python -m benchmarks.open_source.score
.venv/bin/python -m benchmarks.open_source.coverage
.venv/bin/python -m benchmarks.open_source.retention
.venv/bin/python -m benchmarks.open_source.export_evidence
```

The Marker mode name `vllm` selects full-page VLM extraction. In the CPU run the
actual inference backend is local llama.cpp, not the GPU vLLM engine. Marker's
optional secondary `--use_llm` feature remains off. No hosted parsing API is used.

Paddle's native CPU model-loading attempt was terminated before extraction in
this environment. The alternative keeps PP-DocLayoutV3 and the official Paddle
document pipeline, but selects its supported Transformers recognition engine,
BF16, batch size 1 and four CPU threads. It retains the official page restructure
helper and the pipeline's 4,096-token region generation budget. Very large HTML
tables may require larger output budgets or source-guided tiling, which this
configuration does not test. This is not a custom full-page prompt masquerading
as the full pipeline.
Each new document runs in a separate bounded process so a native crash can be
recorded without discarding the other documents. `--paddle-dtype float32` is an
explicit alternative configuration, not an automatic silent retry.

## Evidence and scoring

The ignored `results/open_source_comparison` directory retains raw outputs,
rendered source pages, execution logs, per-page provenance and normalized grids.
The checked-in `results` subdirectory here contains compact selected evidence
and execution summaries, not model weights or copies of the source PDFs.

Numerical checks require exact emitted row/column associations. NFKC, collapsed
whitespace and bracket-adjacent whitespace are normalized; decimal precision,
identifiers, signs and missing-value markers are retained. Explicit rowspans and
colspans are expanded. Blank parent cells are not filled by guessing. Finding the
right numbers in surrounding prose does not pass a table check.

Cross-page joins require an explicit backend continuation/group link, not just
similar column counts. Paddle's restructure helper only receives consecutive
source-page windows. Original per-page output remains unchanged. The comparison
does not invent cell boxes where the backend export provides table boxes only.

Our baseline is the retained application v0.3.0 output on the same original
physical pages. Its document context may include surrounding pages from the prior
run. It is not a fresh isolated parser run and has no comparable latency result.
This setup is useful for finding replacements and regressions; it is not a
controlled hardware speed comparison.

Run the integrity tests with:

```bash
.venv/bin/python -m pytest -q tests/test_open_source_comparison.py
```

## License scope

PaddleOCR code and the PaddleOCR-VL-1.6 model card declare Apache 2.0. MinerU's
current license adds attribution and commercial thresholds to Apache 2.0.
Marker's code is Apache 2.0, while its model weights have additional commercial
restrictions. These are not interchangeable definitions of unrestricted open
source. See the comparison report for the primary license links.
