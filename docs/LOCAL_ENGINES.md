# Local extraction engines in version 0.4.2

The PDF application now uses PDFium for native glyph evidence, rendering, source
crops and highlights, with pypdf for PDF objects and page copying. Docling remains
the primary PDF layout/table parser. Anydoc is the default local DOC/DOCX parser.
An optional PaddleOCR-VL worker produces visual alternatives for uncertain pages.
No hosted parser or paid LLM API is called by these paths.

## Engine responsibilities

| Component | Purpose | Important boundary |
| --- | --- | --- |
| PDFium through pypdfium2 | Source text/font evidence, displayed geometry, rendering, source crops | Native PDF text can be incorrect or invisible |
| pypdf | Decryption, original page objects, subsets, forms, annotations, outlines, XFA packets | Recovery warnings are retained; not every repair is detected |
| Docling 2.151.1 | PDF layout, heading hierarchy, tables and spans | Table structure and heading roles remain fallible |
| Tesseract CLI | Docling OCR, independent rendered comparisons, scan page-number bands | Shared OCR errors can survive both paths |
| Anydoc 0.2.5 | Native DOC/DOCX AST, spans, lists, inline styles, notes and embedded assets | Physical Word pagination is not invented |
| PaddleOCR-VL 1.6 | Optional local page alternatives for uncertain PDF regions | Model text and values require source review; only region-level cell boxes are available |

Anydoc is used through `to_document`, locally. Its PDF-to-Markdown path is not the
PDF engine for this application. Anydoc hosted OCR is never enabled.

## Optional visual worker

The base installation works without PaddleOCR. Install the optional worker in a
separate Python 3.12 environment on Linux x86_64. The tested CPU configuration
uses BF16 and four threads; CPU support and performance vary by host.

```bash
python3 -m venv --system-site-packages .venv-vision
.venv-vision/bin/pip install -r requirements/vision-cpu.txt
.venv/bin/python scripts/prefetch_vision_models_bos.py --directory models
export PDF_LAB_VISION_PYTHON="$PWD/.venv-vision/bin/python"
export PDF_LAB_LAYOUT_MODEL="$PWD/models/PP-DocLayoutV3"
export PDF_LAB_VISION_MODEL="$PWD/models/PaddleOCR-VL-1.6"
./run.sh
```

The worker needs CPU PyTorch as well. If the separate environment cannot see the
base installation's PyTorch, install the same CPU versions there first:

```bash
.venv-vision/bin/pip install torch==2.9.1+cpu torchvision==0.24.1+cpu --index-url https://download.pytorch.org/whl/cpu
```

The recommended setup script downloads official Paddle BOS archives directly,
using archive and individual-file SHA-256 values in `config/vision_models_bos.json`.
It does not import a model-hub client, and redirects outside that official host
are rejected. Only listed model-data files and the bundled license are copied;
archive Python implementations and model-hub cache metadata are excluded. Run
`scripts/prefetch_vision_models_bos.py --directory models --verify-only` to check
the files offline. A changed upstream archive or local model fails for review.
The legacy `prefetch_vision_models.py` remains an explicit Hugging Face download
alternative, with revisions pinned in `config/vision_models.json`.

The 15 runtime data files in the evaluated BOS packages matched the previously
tested model assets byte for byte. Acquisition host does not establish company
approval; the model identity and licenses still require the company's review.
Docling's separate layout/table models must also be supplied as an approved
bundle. This change does not make an unconfigured primary Docling path offline.

Models are downloaded during setup, then reused. Inference uses explicit local
model directories and offline Hugging Face settings. It does not download a new
model for each page or each container invocation. Persist the directories or bake
them into the container image. The optional models require roughly 2 GB on disk,
in addition to runtime libraries and the Docling cache.

Enable **Create local vision alternatives for uncertain pages** in the UI, or:

```bash
pdf-lab extract input.pdf --output extracted --vision-fallback --vision-max-pages 2
```

Fallback is off by default because it is more expensive and does not establish
correctness. Triggers include missing table captions, grid disagreements,
flattened option subrows, parser failures and weak OCR. It does not run on every
page. The default budget is two uncertain pages, with a 600-second process limit
per page and an 8,192-token generation budget per region. Options can change these
limits. Dense tables can exceed them. Unattempted, unavailable, malformed and
timed-out alternatives produce explicit findings.

Each page runs in its own child process. A timeout terminates that process group.
Startup suppresses runtime telemetry. The tested path uses Paddle for layout and
Transformers BF16 for local recognition; the native Paddle recognition path had
memory failures in the earlier comparison and is not the configured default.
Workers retain logs, raw JSON and their source PNG in the local job directory.

## Review and adoption

The Alternatives tab shows the candidate grid and page text. Primary extraction
continues to supply retrieval until a reviewer selects the alternative. Selection
replaces the **whole page**, so inspect its prose, headings and figures too.

1. Compare the alternative with the original displayed PDF page.
2. Set the leading header-row count for each table. HTML without header tags
   starts with unknown header roles. A selection cannot cut a merged cell.
3. Select **Use this page alternative** or **Keep primary page**.
4. Inspect rebuilt sections, continuation links, findings and retrieval records.

CLI selection is also supported. A header map is a JSON object from candidate
table IDs to leading header-row counts:

```bash
pdf-lab review-visual extracted visual:p4 accepted --header-rows headers.json --note "Checked against original source"
pdf-lab review-visual extracted visual:p4 rejected
```

Selection is reversible. Original parser input and primary output stay in
`raw/primary_input.json` and `raw/primary_document.json`; decisions are appended
to `visual_review.jsonl`. Findings are rebuilt. Earlier finding reviews are
archived rather than assigned to different newly numbered findings.
`alternatives.json`, the original evidence and decision history are included in
the portable export. Raw source pages are not bundled as the original PDF.

Table cell sources from Paddle identify the table region, not an invented
per-cell rectangle. Original model HTML is retained. Math-like model markup can
remain in units and footnote strings. Explicit header selection does not certify
values or heading depth. Native/visual numeric disagreements block affected Q/A
chunks. The same values in the wrong columns can still escape that check.

Standalone status text such as REVOKED and DRAFT survives page replacement and
appears in chunk context. The app flags its meaning for review. Presence alone
does not establish legal status or approval. No watermark is removed from the
source, and a vision model's omission does not erase retained native status text.

## Office handling

Anydoc removes the default LibreOffice requirement for legacy DOC. Native Word
references use AST paths or package-part/XPath references with `page=null` and
`coordinate_space="native_document"`. A Word file has no stable PDF physical-page
identity until a particular rendering is produced. Do not manufacture page
citations from paragraph numbers.

The adapter retains the original AST, explicit merged cells, notes, lists,
inline styles, assets, headers, footers and comments. Bold numbered Part/Section
paragraphs can supply inferred headings, with findings. Unplaced assets retain
native provenance without being assigned to the final body section. Detected
tracked changes, text boxes and embedded complex content trigger review. Nested
table grids stay in the raw AST and parent cell text; their full semantic structure
is not reconstructed. Field calculation, floating layout and arbitrary legacy
Word features remain unverified.

`office_engine="docling"` remains available as an explicit alternative. Its
legacy DOC path still requires LibreOffice; the base Docker image does not install
that optional converter.

## Containers and AWS

The base Dockerfile uses the same local application. An optional model-baked
image recipe is provided:

```bash
docker build -t pdf-extraction-lab:0.4.2 .
docker build -f Dockerfile.vision -t pdf-extraction-lab:0.4.2-vision .
docker run --rm -p 127.0.0.1:8000:8000 -v "$PWD/data:/data" pdf-extraction-lab:0.4.2-vision
```

These Docker recipes were not built here. Local Python, real inference, HTTP API
and DOM event checks were exercised separately. A visual Chromium check was
unavailable because its binary was absent and the browser download returned HTTP 403. The vision image is large and its
CPU runs can be slow. For AWS, route long extraction jobs to queued Fargate or
Batch containers; a serverless request handler can enqueue the job and return its
ID. A Lambda container is suitable only when its image, memory, temporary storage
and execution limits fit the measured workload. AWS deployment is not included
in this update. The local UI remains a single-user application.

## Licensing and references

PyMuPDF was removed from the application dependencies and production imports.
Earlier benchmark reports retain their original stack descriptions. Do not
install all comparison environments into your production image.

- [pypdfium2 licensing](https://github.com/pypdfium2-team/pypdfium2/blob/main/LICENSE):
  BSD/Apache and bundled dependency notices apply, including PDFium notices.
- [Anydoc](https://github.com/firecrawl/anydoc): MIT; local Office AST used here.
- [Docling](https://github.com/docling-project/docling): MIT code; model assets have
  their own terms. Retain the notices for the exact assets you ship.
- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR) and
  [PaddleOCR-VL 1.6](https://huggingface.co/PaddlePaddle/PaddleOCR-VL-1.6): Apache 2.0.
- [PP-DocLayoutV3](https://huggingface.co/PaddlePaddle/PP-DocLayoutV3): official layout weights.

This is a dependency-selection record, not a certification of every transitive
binary. Ship required notices and review your exact dependency/model inventory.
