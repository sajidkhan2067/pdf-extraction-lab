# PP-StructureV3 without Hugging Face downloads

This independent benchmark evaluates PaddleOCR's conventional structured document
pipeline. It is different from the application's optional PaddleOCR-VL 1.6
worker. It does not change the application's production parser or review gates.

The source manifest contains the same original eight PDFs and 16 physical pages
used in the earlier comparison, plus two pages from a Boston Scientific
two-column IFU. These are nine original public documents and 18 selected physical
pages. No generated PDF is an evaluation input. The 23 historical checks and six
new IFU checks are reported separately. They are selected regression checks, not
a random sample, full transcription, global accuracy rate or company approval.

## Installation and artifacts

Use Python 3.12 in a separate environment. Install
`benchmarks/paddle_structure/requirements.txt`, the application's development
dependencies for scoring, and its usual PDF runtime. The validated CPU runtime
uses PaddlePaddle 3.2.2, PaddleOCR 3.7.0 and PaddleX 3.7.2. Version 3.3.1 failed
locally with oneDNN enabled, and requested approximately 19 GB for an allocation
when oneDNN was disabled. The earlier vision environment remains separate.

```bash
python3.12 -m venv .bench/paddle-structure
.bench/paddle-structure/bin/pip install -r benchmarks/paddle_structure/requirements.txt
.venv/bin/python -m benchmarks.paddle_structure.download --models models/pp-structure
```

The downloader accesses only the official Paddle BOS archive host. Redirects to
other hosts and HTTP are rejected. Archive SHA-256 values are pinned in
`models.json`; changing upstream content fails for review. The generated bundle
also records every extracted file's digest. These hashes record this evaluated
release; they do not establish company approval or an independent signature.

Setting `PADDLE_PDX_MODEL_SOURCE=BOS` alone is insufficient for a strict host
policy: PaddleX 3.7.2's model manager prioritizes that provider but keeps other
providers as fallbacks. The benchmark downloads the approved URLs directly and
loads every enabled model through an explicit local directory instead.

## Run and score

Run the candidate suites sequentially on a small CPU host:

```bash
.bench/paddle-structure/bin/python -m benchmarks.paddle_structure.run \
  --models models/pp-structure --timeout 600
.venv/bin/python -m benchmarks.paddle_structure.evaluate
```

Each original document runs in a bounded child process. Source PDF digests and
model-file digests must match. Original page renderings use 200 DPI without
content edits. `execution.json` maps output folders back to one-based physical
source pages. Cache files are reused; models are not downloaded per document.
The worker suppresses model-host connectivity checks, sets Hugging Face offline
mode, and blocks/logs Python TCP/UDP connections. This is instrumented Python
isolation, not proof of a container firewall or a complete native-code network
audit. Production deployment must enforce egress policy outside Python.

Default table inference is scored without case-specific text repairs. A separate
`--table-mode cells` profile enables Paddle's table-cell-to-HTML options and
disables its end-to-end borderless-table structure path. Save its outputs under a
different directory to keep the profiles independent:

```bash
.bench/paddle-structure/bin/python -m benchmarks.paddle_structure.run \
  --models models/pp-structure --table-mode cells \
  --source darco --source advanta --source philips_config \
  --output results/paddle_structure_cells
.venv/bin/python -m benchmarks.paddle_structure.evaluate \
  --output results/paddle_structure_cells
```

The normalizer expands explicit spans and normalizes Unicode/whitespace. It does
not fill blank cells, rewrite numbers, infer missing rowspans, insert headers or
invent cross-page joins. A raw PP-StructureV3 run does not include the app's native
grid reconciliation, section assembler, table joiner or source-backed reviews.
Exporting concatenated Markdown does not establish that continued table rows
inherit the correct section and column headers.

Formula, chart, seal, dewarping and handwriting quality are outside this run.
The IFU supplement checks only selected column-order anchors and rows, not every
word or every reading-order relationship. The application's complete page-number,
heading hierarchy and retrieval-citation contracts require a production adapter
and end-to-end validation before this backend can replace Docling.

See [the measured comparison](../../docs/PADDLE_STRUCTURE_COMPARISON.md).

## Verify the existing visual worker with BOS assets

The separate visual worker remains on its tested Paddle 3.3.1 / Transformers
5.24.0 stack. Acquire its pinned data using the new setup command, configure that
environment as described in `docs/LOCAL_ENGINES.md`, then run:

```bash
.venv/bin/python scripts/prefetch_vision_models_bos.py --directory models
.venv/bin/python -m benchmarks.paddle_structure.verify_bos_vision \
  --python .venv-vision/bin/python --models models
```

This runs the production worker on original DARCO physical page 4 and Advanta
physical page 21, with Python network connections blocked and Hugging Face
offline settings. Fourteen relevant historical row assertions are checked. Model
output is not adopted automatically into an application extraction. The tested
BOS runtime files match the previous assets byte for byte; this preserves model
identity without establishing correctness for every possible source document.
