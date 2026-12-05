# Optional local Granite Docling V2 backend

This branch adds an experimental PDF engine to the v0.5.0 citation implementation.
The standard Docling engine remains the default. The `0.6.0a2` update adds
source-supported form headings, scoped risk gates and revised RAG passage packing.
See [the measured changes](../benchmarks/structure_fixes/README.md).
The `0.6.0a3` update resolves the remaining source-supported PMCF grid conflicts.
It excludes unpainted/background edges, checks visible borders, and requires
complete ordered row agreement before replacing geometry. Original model cells,
native JSON and original page maps remain available. See [the measured public
PDF checks and remaining failures](../benchmarks/pmcf_grid/README.md).
Application/export version is `0.6.0a3`;
canonical schema remains `2.3` and retrieval schema remains `retrieval-1.1`.

## Implemented behavior

- `engine=granite` selects either the 500M or 2B family. CPU and CUDA are explicit.
- Native Transformers runs inside Docling's VLM pipeline. An explicit model spec
  uses `<doclang>`, greedy generation and the DocLang response mapper. The pinned
  Docling release has no V2 preset; the older 258M preset is never substituted.
- Docling maps the model's coordinate grid to PDF points and produces the native
  `DoclingDocument`. The existing adapter retains native pointers and maps batch
  page numbers back to original physical pages, including selected-page runs.
- Inference reads prepared local model files. Remote services, external plugins
  and remote model code are disabled. The worker sets the Hugging Face/Transformers
  offline flags. The preparation command is the explicit network operation.
- Weight, tokenizer, processor and configuration hashes participate in checkpoint
  identity. Changing weights or generation settings cannot silently reuse an old
  Granite checkpoint. Missing assets fail before extraction begins.
- A separate worker process bounds each batch's wall time. Empty, unsuccessful
  or unterminated DocLang inference cannot be reported as successful conversion.
  Existing orchestration may retain an explicitly flagged native fallback; that
  is not a successful Granite result and the benchmark rejects it.
  Batch page coverage is checked, and a failed replacement invalidates the old
  success marker before writing new parser output.
- Verbatim VLM responses, generation information, runtime information and native
  documents remain in the extraction ZIP. Derived corrections stay separate.
- Missing cell boxes use a declared table-region citation, not an invented exact
  cell box. If existing source-grid checks establish finer geometry, that derived
  evidence remains separately identified.
- A bare caption adjacent to exactly one table can receive a derived caption link
  with `verified=false`. Ambiguous/nonoverlapping neighbors are not attached.
  Native caption references and original DocLang are not rewritten. Caption text
  gets its own citation evidence in table-row exports.

This is a PDF engine. DOC/DOCX keep the existing Office paths. Selecting Granite
for a Word upload gives an explicit error; render a versioned PDF if page citations
are needed. The new backend does not certify inferred scope or medical meaning.

## Prepare the runtime and model

Use Python 3.11-3.13. The optional runtime extra pins the versions used in this
experiment. Install a PyTorch build suited to your CPU/CUDA environment; the local
experiment used CPU PyTorch. GPU installation/driver compatibility is not tested.

```bash
python -m pip install -e '.[dev,granite]'
python scripts/prefetch_granite.py \
  --model 500m \
  --revision 54ee27705cf09546fe711a6641a30fc65db52bf9 \
  --output-root models/granite
```

The preparation script requires a full commit SHA, records repository/revision
provenance, and fetches only model/processor artifacts. That provenance is not a
company approval or a cryptographic signature. Use your approved acquisition and
artifact-mirroring process inside a restricted company environment. Hashes detect
changed files; they do not establish trust in a checkpoint's publisher.

Directory layout is:

- `models/granite/ibm-granite--granite-docling-v2-500m/`
- `models/granite/ibm-granite--granite-docling-v2-2b/`

To prepare 2B, use `--model 2b` and an independently selected, pinned 2B revision.
No 2B weights are downloaded implicitly by extraction. All weight shards named
by a safetensors index must be present. The selected variant's architecture shape
is checked to avoid treating 500M weights as a 2B checkpoint.

```bash
export PDF_LAB_GRANITE_MODELS_PATH="$PWD/models/granite"
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
pdf-lab extract original.pdf --engine granite \
  --granite-model 500m --granite-device cpu \
  --pages 3 --batch-timeout 1200 --output extracted-granite
```

For GPU testing, select `--granite-model 2b --granite-device cuda` after preparing
that checkpoint and compatible CUDA runtime. CUDA selection fails when no CUDA
device is visible. The server does not silently choose another model/device.

500M uses the fine visual route by default for dense documents. Pass
`--granite-coarse-route` for a separately measured speed/quality comparison. 2B
has no alternate route and does not receive that processor argument. The branch
does not implement the 500M adaptive router. The default generation allowance is
16,384 new tokens; `--granite-max-new-tokens` changes it. A lower cap can truncate
a page, which is an extraction failure rather than an acceptable shortened result.
Granite defaults to one page per batch and a 1,200-second timeout; explicit
`--batch-pages` and `--batch-timeout` values override them. Standard Docling keeps
its existing eight-page/600-second defaults. A CPU worker initializes its model
for each batch, so these defaults favor bounded retries over throughput.

`pdf-lab serve` exposes the experimental parser, model and device in the existing
upload UI. Model locations are server-side environment settings, not user-upload
paths or URLs. `/api/health` distinguishes prepared assets from checked inference;
the presence of files alone is not a runtime-health guarantee.

## Validation and interpretation

See [the reproducible benchmark](../benchmarks/granite/README.md) and its measured
records, including the [comparison report](../benchmarks/granite/REPORT.md).
Actual local inference is distinct from projection replay. The original model
comparison covered four selected public pages and selected rows/anchors. The
subsequent structure update adds the separately recorded public form/IFU runs.
This is not a complete extraction/answer accuracy evaluation or a held-out set.
Cell values are checked separately in native output and final app projection so
an application repair cannot be presented as raw-model accuracy.

The runtime record reports Linux peak process RSS, not GPU VRAM or a production
minimum. CPU timings are measurements of this container/configuration, not GPU
throughput projections. No H100/2B/CUDA or AWS inference is claimed as tested.
Software-test skips caused by unavailable original corpus files are reported;
historical 299-test results must not be substituted for this run's actual counts.

For AWS, this implementation supplies the local engine and extraction contract.
It does not provision Lambda Managed Instances, SageMaker, IAM or a GPU endpoint.
A GPU container must still be built, tested and configured for the chosen service.
Keep model files in approved S3/internal artifacts, use bounded page jobs with
retries, and preserve immutable source versions. Do not infer a production memory
floor or latency guarantee from model weight size or this CPU experiment.

## Sources

- [500M model card](https://huggingface.co/ibm-granite/granite-docling-v2-500m)
- [2B model card](https://huggingface.co/ibm-granite/granite-docling-v2-2b)
- [Docling VLM pipeline](https://github.com/docling-project/docling/blob/main/docling/pipeline/vlm_pipeline.py)
- [Docling model catalog](https://docling-project.github.io/docling/usage/model_catalog/)
