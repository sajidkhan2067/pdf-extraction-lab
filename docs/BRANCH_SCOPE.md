# ZIP and Office branch

`feature/zip-ingestion` contains the normal PDF pipeline, scan wrappers, XLSX/XLSM
native cell extraction, DOC/DOCX adapters and ZIP batch ingestion. The runtime,
CLI, API, UI and dependencies do not import or expose the drawing converter.
Drawing members inside a ZIP are listed as unsupported and are never executed.

The separate [`feature/cad-extraction`](https://github.com/sajidkhan2067/pdf-extraction-lab/tree/feature/cad-extraction)
branch retains the validated native drawing readers, viewport mapping, explicit
grids, source values, citation contracts and their tests. It does not accept ZIP
batch uploads. Its portable result ZIP export and native Word package reader are
ordinary shared document features, separate from ZIP batch ingestion.

The original combined `refactor/docling-citations-v050` branch is preserved at
`214c44aadaf45aabfe9057f2d19fbec44db8d68a`. Existing `main` and Granite branches
are also preserved. This branch is published as a feature commit on the common
pre-drawing Docling citation base `2b32006a3a4bd890a20ab559a612677068b48990`.

Historical benchmark files keep their recorded software versions and scope.
New split-branch checks must be recorded separately. Neither branch naming nor
successful tests establish universal extraction accuracy. Continue using the
source hashes, retained evidence and `blocked_for_qa` gates.
