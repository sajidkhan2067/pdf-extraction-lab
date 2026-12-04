# Granite Docling V2 experiment

Optional backend on `experiment/granite-docling-v2`, based on citation branch
commit `2b32006a3a4bd890a20ab559a612677068b48990`. Default extraction remains the
standard Docling pipeline. See [the integration guide](../../docs/GRANITE_EXPERIMENT.md).
Measured results and failures are summarized in [REPORT.md](REPORT.md).

The cases use four original public PDFs already identified by URL and SHA-256
in the existing manifests. Only one selected physical page per file is converted
by each backend. No generated PDFs are used. Two original MedTech pages were
rendered and inspected to define the selected size pairs and form-label checks.
The Attention case checks the title and abstract on its original author-column
page; it is not a complete body-column-order evaluation.

```bash
export PDF_LAB_GRANITE_MODELS_PATH="$PWD/models/granite"
export DOCLING_ARTIFACTS_PATH="$PWD/models/docling"
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
python -m benchmarks.granite.run --model 500m --device cpu
python -m benchmarks.granite.replay
python -m benchmarks.granite.audit
```

`run.py` performs actual inference and records elapsed time, fallback status,
source identities, and selected native/projected checks. It does not call a
hosted inference API. `replay.py` applies final adapter/export changes to those
same native JSON documents, keeping fresh inference separate from projection.
The raw native predictions and derived application rows are scored separately.
Row scoring normalizes whitespace and case, not digits or units.

Downloads are separate preparation steps: use the existing research acquisition
script for research PDFs and the pinned MedTech manifest for those originals.
Prepare the standard layout/TableFormer assets through Docling's model downloader
with the unneeded enrichments disabled. The Granite preparation command is in
the integration guide. Reproduce inference in a fresh output directory to avoid
mistaking checkpoint reuse for new inference.

`measured/` contains execution facts and the final selected checks, not full
original PDFs or model weights. The frozen CheXNet fixture is an actual 500M
conversion, used for page-map, caption-overlay and citation-resolution regressions.
These development examples do not establish global accuracy, superiority to
Docling, unattended acceptance, retrieval quality or multi-page table fidelity.
The 2B/CUDA/AWS paths require a separate inference run on appropriate hardware.
