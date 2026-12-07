# Public Visio checks

Ten hash-pinned original files cover seven VSD and three VSDX examples, including
multi-page/background content. They come from LibreOffice/libvisio and public
Aspose.Diagram examples. Only the Aspose sample file is used, not its paid SDK or
service. These are format examples, not MedTech files or generated input PDFs.

```bash
python -m pip install -e '.[cad,visio,dev]'
python -m benchmarks.fetch_pinned benchmarks/visio/sources.json
python -m benchmarks.visio.run --output results/visio/new-run
python -m pytest tests/test_visio.py -q
```

Install LibreOffice Draw or set `PDF_LAB_SOFFICE`. Use a fresh output directory.
The fetcher rejects source hash changes. Native extraction runs on the actual
converted PDFs without learned model weights. Checks cover artifact identity,
ZIP retention, converted page counts, citation ranges/boxes and Q/A gates.
First-page renderings remain in each run folder for inspection.

`measured/execution.json` records the results. It does not compare every converted
value or shape to an independent Microsoft Visio rendering. Image/geometry-only
native-text-free cases are explicit. Controlled tests separately cover malformed
containers, unsafe/duplicate parts, missing converters, timeouts, private profiles,
stale exports, artifact changes, API uploads and selected converted-page identity.
[Handling policy](../../docs/VISIO_SUPPORT.md).
