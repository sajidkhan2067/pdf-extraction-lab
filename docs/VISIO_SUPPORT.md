# Visio on the CAD branch

`feature/cad-extraction`, version `0.5.1a4`, accepts VSD and VSDX through an
optional local LibreOffice Draw converter. It is separate from the native
DWG/DXF annotation adapter. Nothing is added to the ZIP branch.

## Processing and setup

The adapter checks the container, retains original bytes and their SHA-256,
converts through `Visio Document` / `draw_pdf_Export`, validates the produced PDF,
then runs the existing PDF extraction path. Conversion uses a disposable private
profile with macro execution disabled. Exports retain the original Visio file,
converted PDF, converter version/hashes and `visio_manifest.json`.

Install an approved LibreOffice Draw release, its Visio import filter and fonts.
On Debian-family systems the relevant packages include `libreoffice-draw` and
`fonts-dejavu-core`. Install the optional Python container reader:

```bash
python -m pip install -e '.[cad,visio,dev]'
export PDF_LAB_SOFFICE=/usr/bin/soffice
pdf-lab extract diagram.vsd --output extracted-visio
pdf-lab extract diagram.vsdx --engine native --pages 2 --output inspected-page-2
```

`PDF_LAB_SOFFICE` must be an absolute executable path. If unset, the app searches
PATH for `soffice` or `libreoffice`. Health reports executable and binary-reader
availability; executable presence does not certify an installed import filter.
The standard Dockerfile does not install LibreOffice Draw. Add these packages
and fonts to the chosen runtime image before enabling this route.

Native PDF extraction needs no learned model weights. Structured extraction
still needs the approved Docling model bundle. This adapter uses no hosted LLM
or paid parsing API. The subprocess is not an OS security sandbox: use normal
enterprise container isolation and restricted egress. XML parser network flags
do not disable LibreOffice's network access.

| Boundary | Limit or behavior |
| --- | --- |
| Input | VSD/VSDX only; 100 MiB |
| VSDX package | 2000 entries, 100-MiB part, 512-MiB expanded total; unsafe/duplicate parts rejected |
| Output | Readable PDF, at most 256 MiB and 1000 converted pages |
| Conversion | 180-second default; `--visio-timeout` / `visio_timeout_seconds`, 10 to 1200 seconds |
| POSIX worker | 4-GiB address-space and 256-MiB per-file caps; process group stopped on timeout |
| Retry | Private profile per run; old successful exports/PDFs invalidated before conversion |
| Unsupported | Macro-enabled VSDX content types, other extensions, encryption and malformed containers fail explicitly |

## Citation meaning and Q/A gate

`source_derivation.kind=visio_pdf_conversion` and
`page_reference_kind=converted_visio_pdf` identify this route. Citations include
original and converted hashes and display **Converted Visio PDF page 2**, for
example. Original Visio page IDs and shape IDs remain null. CAD layout/entity
fields are not reused for Visio. Page selection retains full converted-PDF
indices; selecting page 2 does not rename it page 1. Printed numbers are not
used to infer original Visio identities.

Every Visio result receives `VISIO_CONVERSION_UNVERIFIED`. Chunks and retrieval
records remain blocked for automatic Q/A. Import can lose or alter labels,
fields, fonts, hidden/background content, embedded objects and image text.
Titles, hierarchy, connectors, decision branches and table meaning are not
certified. This is an extraction/inspection route, not a qualified unattended
Visio Q/A parser. A successful PDF conversion does not certify its content.

The preview retains drawing graphics. Extracted labels do not reconstruct their
meaning. No text is fabricated for image-only or geometry-only pages. OCR can
provide candidates where appropriate while retaining the conversion gate.

## Public evidence

[Source pins](../benchmarks/visio/sources.json) identify ten original public
files: seven VSD and three VSDX. Nine are LibreOffice/libvisio regression files;
one is an Aspose.Diagram example. No Aspose library/service is used. These are
format examples, not MedTech documents, and no generated PDF is an input.

The run converted all ten files to twelve PDF pages. Eight examples produced
native text records; the bitmap and geometry examples produced none. All emitted
records are blocked for Q/A. [Execution evidence](../benchmarks/visio/measured/execution.json)
records converter versions, counts, source/derived identity and citation checks.

The multi-page example exposes a real boundary case: its XML declares two
foreground pages and a background page; this converter emits three PDF pages,
including an empty page. XML page order is not a verified PDF-page mapping.
Original page/shape IDs must not be assigned from PDF indices.

The available converter was LibreOfficeDev 26.8 alpha. Production needs an
approved pinned build and repeated checks. This run does not qualify another
converter version, full conversion fidelity, all Visio versions, native graph
recovery or every background/hidden-page combination. See
[benchmark instructions](../benchmarks/visio/README.md).

Primary references: [filters](https://help.libreoffice.org/latest/en-US/text/shared/guide/convertfilters.html),
[conversion and profiles](https://help.libreoffice.org/latest/en-US/text/shared/guide/start_parameters.html)
and [libvisio](https://github.com/LibreOffice/libvisio).
