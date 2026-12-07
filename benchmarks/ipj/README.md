# Public IPJ checks

Two original UTF-16 projects are pinned to academic repository commits. They are
related robot-project variants, not independent MedTech examples. Original bytes
are downloaded unchanged and are not converted to PDF.

```bash
python -m benchmarks.fetch_pinned benchmarks/ipj/sources.json
python -m benchmarks.ipj.run --output results/ipj/new-run
python -m pytest tests/test_ipj.py -q
```

Each run compares node attributes, text and tails with original XPath targets,
checks citation locations/hashes, verifies the original inside the export and
requires metadata-only Q/A gates. No referenced model or library is loaded.
These use the same XML library; they are preservation checks rather than an
independent Inventor semantic or project-completeness benchmark.

Controlled tests separately cover encodings, Unicode, empty/repeated values,
mixed text, namespaces, ambiguous paths, unknown revisions, budgets, malformed
XML, DTD rejection, invalid options, stale outputs and changed artifacts.
[Handling policy](../../docs/INVENTOR_PROJECTS.md).
