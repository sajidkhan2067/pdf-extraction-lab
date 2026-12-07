# CAD branch

`feature/cad-extraction` version `0.5.1a4` adds
[Visio conversion](VISIO_SUPPORT.md) and [IPJ project metadata](INVENTOR_PROJECTS.md).
It retains the validated `0.5.1a3` DWG/DXF pipeline from
`a7072c60dfcac9e37566627c022d8307c1b9e40f`: native DWG/DXF text, the optional
ACadSharp bridge and LibreDWG route, viewport mapping, complete explicit grids,
original values and generated-PDF citations. Its converter dependencies and
native-source validation remain isolated here.

The branch has no ZIP batch ingestion, archive member job orchestration or
standalone workbook/scan-image adapters. A ZIP batch upload is rejected. Normal
PDF extraction, baseline Word handling and portable extraction ZIP exports
remain shared core functionality. For current DOC/DOCX/XLSX and archive work use
[`feature/zip-ingestion`](https://github.com/sajidkhan2067/pdf-extraction-lab/tree/feature/zip-ingestion).

The original combined `refactor/docling-citations-v050` branch remains at
`214c44aadaf45aabfe9057f2d19fbec44db8d68a`. No existing branch is overwritten.
Existing measured CAD reports describe their original runs, not a new full
corpus execution. Reader setup is in [the CAD guide](CAD_READER_GRID_UPDATE.md).

Configure the approved reader and offline Docling model bundle before processing
real DWGs. Generated PDF pages remain annotation-rendition pages rather than
original drawing-sheet numbers. Unresolved grid, view and conversion risks
remain blocked. The split does not certify arbitrary drawings as correct.

Historical split verification: 279 tests passed and 134 skipped. Ruff, format checks,
JavaScript syntax and Git whitespace checks passed. The skipped checks require
the older PDF corpus or evaluated corpus artifacts, which are absent in this
environment; they are not counted as passes. Public DXF fixtures and native
CAD conversion/citation regressions ran, but no full MedTech DWG corpus or learned
PDF-model inference was repeated. At that split the runtime Python/JavaScript was
unchanged from `a7072c60dfcac9e37566627c022d8307c1b9e40f`. The subsequent `0.5.1a4`
update changes shared intake, export and citation handling for Visio/IPJ while
leaving native DWG/DXF converter modules unchanged. Fresh format-specific
evidence is linked from the two guides above.
