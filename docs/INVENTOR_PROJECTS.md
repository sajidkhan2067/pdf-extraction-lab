# Autodesk Inventor IPJ metadata

The CAD branch accepts direct `.ipj` uploads as native project metadata. IPJ is
XML configuration. This reader does not require Autodesk Inventor, LibreOffice,
OCR, learned model weights or a hosted API.

It accepts an `InventorProject` root and preserves node order, repeated nodes,
attributes, text, tails and empty elements, with resolvable XPath references.
Original UTF-8/UTF-16 bytes are retained. Namespaces, custom sections and declared
`schemarevid` remain metadata without claiming full Inventor semantic validation.

The `ProjectPath` inventory retains declared path type, name and value. Relative,
drive, UNC, URL and included-project settings are values: they are not resolved,
opened, fetched or executed. Existence is `null`; reference completeness is
`not_assessed`. Duplicate path fields remain in the node inventory and are
explicitly ambiguous in the convenient path view.

An IPJ workspace does not contain the drawing/model content it points to. This
update does not add IPT, IAM, IDW, Vault access or an assembly dependency resolver.
Process supported drawings or approved exports for their visible text.

## Output and citation contract

The portable export contains the unchanged `ipj/original.ipj`, complete node and
path inventory in `ipj/project.json`, artifact hashes/encoding/schema revision in
`ipj/manifest.json` and `ipj_manifest.json`, and standard canonical/retrieval
exports. Original and projection hashes are checked again before re-export.

`source_derivation.kind=inventor_project_metadata` and
`page_reference_kind=native_inventor_project` identify this source. A reference
such as `ipj:/InventorProject/ProjectPaths/ProjectPath[2]/Path` identifies an XML
node. No PDF, physical page, drawing box or invented page number is created.
The citation quote is a readable XML-metadata projection, not original byte offsets.

Blocks use `processing_mode=project_metadata` and the
`INVENTOR_PROJECT_METADATA_ONLY` risk. They remain blocked as automatic
document-body Q/A evidence. Store their configuration as project metadata rather
than certified drawing passages. The path inventory does not establish whether
the original ZIP contains every required design file.

## Limits and evidence

Limits are 10 MiB, 20,000 XML nodes, 64 levels and four million decoded
text/attribute characters. Wrong roots, malformed XML and DTDs are rejected.
Entity resolution, DTD loading and network access are disabled. Page, CAD-layout
and visual-extraction selections are rejected for this native metadata route.
Failed retries invalidate earlier successful outputs.

Two [public UTF-16 projects](../benchmarks/ipj/sources.json), both schema revision
14, were tested: 120 XML nodes and 120 native citation locations checked against
the originals; four declared project paths retained without resolution. They are
related academic robot-project variants, not independent MedTech templates.
[Execution evidence](../benchmarks/ipj/measured/execution.json) records the checks.
These are preservation/reference checks, not full schema, project-completeness
or drawing-extraction accuracy measures.

Controlled regressions separately cover UTF-8/UTF-16, Unicode, empty/repeated
values, namespaces, mixed text, unknown revisions, ambiguous path fields,
budgets, entity rejection, changed artifacts, invalid options and API uploads.

```bash
pdf-lab extract project.ipj --output extracted-project
python -m benchmarks.fetch_pinned benchmarks/ipj/sources.json
python -m benchmarks.ipj.run --output results/ipj/new-run
```

ZIP batch ingestion stays on its separate branch. Upload already-unzipped IPJ
and drawing files directly on this branch. This update does not merge ZIP intake.
See [benchmark instructions](../benchmarks/ipj/README.md).

Autodesk references: [About projects](https://help.autodesk.com/cloudhelp/2026/ENU/Inventor-Help/files/GUID-FB5EA98D-E486-4DF2-AF16-C19A8A09AB69.htm)
and [IPJ purpose](https://www.autodesk.com/support/technical/article/caas/sfdcarticles/sfdcarticles/What-is-the-purpose-of-the-Inventor-project-IPJ-files.html).
