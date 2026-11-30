# Native structure and citation validation

See [the version 0.5 report](../../docs/CITATION_EXTRACTION_V050.md). This harness
checks construction/provenance and selected source facts, not global accuracy.

```bash
.venv/bin/python -m benchmarks.research_papers.acquire
export DOCLING_ARTIFACTS_PATH="$PWD/models/docling"
export HF_HUB_OFFLINE=1
export HF_HUB_DISABLE_TELEMETRY=1
.venv/bin/python -m benchmarks.research_papers.verify_models
# Use a new directory for fresh model inference.
.venv/bin/python -m benchmarks.research_papers.run --output results/research_papers/native_final
.venv/bin/python -m benchmarks.research_papers.reassemble \
  --baseline results/research_papers/native_final \
  --output results/research_papers/citation_final
.venv/bin/python -m benchmarks.native_citations.audit \
  --runs results/research_papers/citation_final
.venv/bin/python -m benchmarks.research_papers.evaluate \
  --improved results/research_papers/citation_final \
  --output benchmarks/native_citations/measured/selected_paper_checks.json
.venv/bin/pytest -q
```

The six originals, hashes and page counts are frozen in the research-paper
manifest. Replay is explicitly separate from fresh inference; it applies final
projection/export changes to the same retained native predictions. Native
documents are copied into the replay directory and packaged with its ZIP.

`audit.py` re-exports records with the current exporter, validates archived native
identities, resolves original native pointers, checks exact prose range mappings,
and rejects an invented answer citation ID. It also exercises Docling's native
hierarchical chunker and compares eight selected raw native table rows with
the source-reviewed expected strings. The same predictions are used; this is
not an independent all-feature standalone-Docling benchmark.

The default evaluator can report the original 0.4.2 run as untested when that
local run is absent. Its published historical results remain separate. It does
not fabricate a new historical baseline from a committed summary.

`measured/` contains actual execution, construction and selected-fact results.
Original PDFs, model weights and complete raw jobs remain outside Git. The
two native Word fixtures were created by actual Docling conversions of original
public DOCX files identified by URL/hash in `results/office_sources.json`.
Frozen Word outputs test adapters and archive integrity; they are not fresh OCR
accuracy measurements or generated PDF tests.
