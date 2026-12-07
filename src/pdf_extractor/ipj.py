"""Native Autodesk Inventor project metadata, without resolving referenced files."""

import hashlib
import json
import shutil

from lxml import etree

from .models import Block, Finding, Source

KIND = "inventor_project_metadata"
MAX_BYTES = 10 * 1024 * 1024
MAX_NODES = 20_000
MAX_DEPTH = 64
MAX_TEXT = 4_000_000


class ProjectError(ValueError):
    """An unsupported project must not be silently treated as document prose."""


def read(path):
    if path.suffix.lower() != ".ipj":
        raise ProjectError("IPJ_FORMAT_UNSUPPORTED: expected an Inventor project")
    if not 0 < path.stat().st_size <= MAX_BYTES:
        raise ProjectError("IPJ_INPUT_SIZE: project must be between 1 byte and 10 MiB")
    payload = path.read_bytes()
    if len(payload) > MAX_BYTES:
        raise ProjectError("IPJ_INPUT_SIZE: project exceeds the byte limit")
    try:
        root = etree.fromstring(
            payload,
            etree.XMLParser(
                resolve_entities=False,
                no_network=True,
                load_dtd=False,
                huge_tree=False,
                remove_blank_text=False,
                strip_cdata=False,
            ),
        )
    except etree.XMLSyntaxError as exc:
        raise ProjectError("IPJ_XML_INVALID: project XML is malformed or unsupported") from exc
    tree = root.getroottree()
    if tree.docinfo.doctype:
        raise ProjectError("IPJ_XML_DTD: project document types are not accepted")
    if etree.QName(root).localname != "InventorProject":
        raise ProjectError("IPJ_ROOT_INVALID: expected InventorProject")
    entries, paths, characters = [], [], 0
    for node in root.iter():
        if not isinstance(node.tag, str):
            continue  # Comments and processing instructions remain in the original bytes.
        if len(entries) >= MAX_NODES or len(list(node.iterancestors())) >= MAX_DEPTH:
            raise ProjectError("IPJ_STRUCTURE_LIMIT: too many XML nodes or excessive depth")
        characters += (
            len(node.text or "") + len(node.tail or "") + sum(len(v) for v in node.attrib.values())
        )
        if characters > MAX_TEXT:
            raise ProjectError("IPJ_TEXT_LIMIT: decoded project metadata exceeds the limit")
        xpath = tree.getpath(node)
        entries.append(
            {
                "xpath": xpath,
                "tag": node.tag,
                "attributes": dict(node.attrib),
                "namespaces": {k: v for k, v in node.nsmap.items() if k},
                "text": node.text,
                "tail": node.tail,
                "source_line": node.sourceline,
                "children": [tree.getpath(c) for c in node if isinstance(c.tag, str)],
            }
        )
        if etree.QName(node).localname == "ProjectPath":
            children = [c for c in node if isinstance(c.tag, str)]
            values = {
                name: [c.text for c in children if etree.QName(c).localname == name]
                for name in ("PathName", "Path")
            }
            paths.append(
                {
                    "xpath": xpath,
                    "path_type": node.get("pathtype"),
                    "name": values["PathName"][0] if len(values["PathName"]) == 1 else None,
                    "path": values["Path"][0] if len(values["Path"]) == 1 else None,
                    "ambiguous_fields": [name for name, found in values.items() if len(found) > 1],
                    "resolution_status": "not_resolved",
                    "exists": None,
                }
            )
    return {
        "schema_version": "inventor-project-1",
        "kind": KIND,
        "source_sha256": hashlib.sha256(payload).hexdigest(),
        "encoding": tree.docinfo.encoding,
        "schema_revision": root.get("schemarevid"),
        "namespaces": {k or "": v for k, v in root.nsmap.items()},
        "entries": entries,
        "project_paths": paths,
        "referenced_files_loaded": False,
        "referenced_file_completeness": "not_assessed",
        "notice": "Project configuration only. Paths and included projects are values, not instructions to open files, access networks or infer drawing/model contents.",
    }


def parse(path, output, options):
    for name in (
        "document.json",
        "document.md",
        "issues.json",
        "chunks.jsonl",
        "retrieval.jsonl",
        "retrieval_manifest.json",
        "citations.jsonl",
        "native_manifest.json",
        "source.pdf",
        "extraction.zip",
        "ipj_manifest.json",
        "visio_manifest.json",
        "cad_manifest.json",
    ):
        (output / name).unlink(missing_ok=True)
    folder = output / "ipj"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("manifest.json", "project.json"):
        (folder / name).unlink(missing_ok=True)
    if options.pages or options.cad_layouts or options.vision_fallback:
        raise ProjectError(
            "IPJ_NO_PAGINATION: project XML has no PDF pages, CAD layouts or visual route"
        )
    data = read(path)
    original = folder / "original.ipj"
    if original.resolve() != path.resolve():
        shutil.copyfile(path, original)
    if hashlib.sha256(original.read_bytes()).hexdigest() != data["source_sha256"]:
        raise ProjectError("IPJ_ARTIFACT_IDENTITY: project changed during extraction")
    project = folder / "project.json"
    project.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    manifest = {
        "schema_version": data["schema_version"],
        "kind": KIND,
        "source_sha256": data["source_sha256"],
        "project_sha256": hashlib.sha256(project.read_bytes()).hexdigest(),
        "xml_nodes": len(data["entries"]),
        "project_paths": len(data["project_paths"]),
        "encoding": data["encoding"],
        "schema_revision": data["schema_revision"],
        "referenced_files_loaded": False,
        "referenced_file_completeness": "not_assessed",
    }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    blocks = []
    for index, entry in enumerate(data["entries"]):
        lines = ["XML node: " + entry["xpath"]]
        if entry["attributes"]:
            lines.append("Attributes: " + json.dumps(entry["attributes"], ensure_ascii=False))
        if entry["text"] is not None and entry["text"].strip():
            lines.append("Value: " + entry["text"])
        if entry["tail"] is not None and entry["tail"].strip():
            lines.append("Following text: " + entry["tail"])
        blocks.append(
            Block(
                id=f"native:ipj:{index}",
                kind="text",
                raw_text="\n".join(lines),
                sources=[
                    Source(native_ref="ipj:" + entry["xpath"], coordinate_space="native_document")
                ],
                attributes={
                    "parser": "native_ipj_xml",
                    "processing_mode": "project_metadata",
                    "xml_entry": entry,
                    "text_derivation": "native_xml_metadata_projection",
                },
            )
        )
    findings = [
        Finding(
            code="INVENTOR_PROJECT_METADATA_ONLY",
            severity="info",
            message="Inventor project settings are retained as metadata. Referenced models, drawings, libraries and included projects were not opened or checked. These records are not document-body evidence for automatic Q/A.",
        )
    ]
    lineage = {
        "kind": KIND,
        "schema_version": data["schema_version"],
        "source_format": "ipj",
        "source_sha256": data["source_sha256"],
        "manifest": "ipj/manifest.json",
        "page_reference_kind": "native_inventor_project",
        "referenced_files_loaded": False,
        "referenced_file_completeness": "not_assessed",
    }
    return blocks, findings, lineage


def verify(result, output):
    manifest = json.loads((output / "ipj/manifest.json").read_text())
    if manifest["kind"] != KIND or manifest["source_sha256"] != result.sha256:
        raise ProjectError("IPJ_ARTIFACT_IDENTITY: manifest does not belong to this extraction")
    for name, expected in (
        ("original.ipj", manifest["source_sha256"]),
        ("project.json", manifest["project_sha256"]),
    ):
        path = output / "ipj" / name
        if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ProjectError("IPJ_ARTIFACT_IDENTITY: project artifact changed")
