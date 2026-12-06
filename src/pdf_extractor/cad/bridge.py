"""Strict optional local reader, with text-census verification after DXF export."""

import hashlib
import json
import math
import os
import re
import subprocess
from pathlib import Path

from .contracts import CadError, Issue


def convert(source, folder):
    executable = Path(os.environ.get("PDF_LAB_CAD_BRIDGE", ""))
    if not executable.is_absolute() or not executable.is_file():
        raise CadError("CAD_BRIDGE_REQUIRED: configure an approved absolute PDF_LAB_CAD_BRIDGE")
    env = {
        **os.environ,
        "DOTNET_GCHeapHardLimit": "10000000",
        "DOTNET_EnableDiagnostics": "0",
        "DOTNET_CLI_TELEMETRY_OPTOUT": "1",
    }
    with (folder / "dwg_conversion.log").open("wb") as log:
        subprocess.run(
            [str(executable.resolve()), "convert", str(source), str(folder)],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
            timeout=120,
            cwd=folder,
            env=env,
        )
    executable = executable.resolve()
    evidence_path = folder / "reader_evidence.json"
    if not evidence_path.is_file() or evidence_path.stat().st_size > 64 * 1024**2:
        raise CadError("CAD_BRIDGE_EVIDENCE_REQUIRED: bounded reader evidence is missing")
    evidence = json.loads(evidence_path.read_text())
    if evidence.get("schema_version") != "cad-reader-2":
        raise CadError("CAD_BRIDGE_SCHEMA: reader evidence schema differs")
    for path, name in [(source, "source_sha256"), (folder / "converted.dxf", "dxf_sha256")]:
        if hashlib.sha256(path.read_bytes()).hexdigest() != evidence.get(name):
            raise CadError("CAD_BRIDGE_IDENTITY: reader artifact identity differs")
    assembly_hashes = {}
    for filename, key in [
        ("CadTextBridge.dll", "bridge_assembly_sha256"),
        ("ACadSharp.dll", "reader_assembly_sha256"),
    ]:
        path = executable.parent / filename
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != evidence.get(key):
            raise CadError("CAD_BRIDGE_IDENTITY: reader assembly identity differs")
        assembly_hashes[filename] = actual
    return folder / "converted.dxf", {
        "name": "ACadSharp native annotation bridge",
        "version": evidence["bridge_version"],
        "binary_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "reader_evidence": "cad/reader_evidence.json",
        "reader_evidence_sha256": hashlib.sha256(evidence_path.read_bytes()).hexdigest(),
        "log": "cad/dwg_conversion.log",
        "failsafe": False,
        "assembly_sha256": assembly_hashes,
        "runtime": evidence["runtime"],
    }


def audit(doc, evidence, manifest):
    checked, differences = 0, []
    for record in evidence["native_text"]:
        entity = doc.entitydb.get(record["handle"])
        if entity is not None and not entity.is_alive:
            entity = None
        text = None
        if entity is not None and entity.dxftype() in {"TEXT", "MTEXT", "ATTRIB", "ATTDEF"}:
            if entity.dxftype() == "MTEXT":
                text = entity.text
            elif entity.dxftype() in {"ATTRIB", "ATTDEF"} and entity.has_embedded_mtext_entity:
                text = entity.virtual_mtext_entity().text
            else:
                text = entity.dxf.text
        if (
            text != record["raw_text"]
            or entity is not None
            and entity.dxftype() != record["kind"]
            or entity is not None
            and record.get("owner_handle") is not None
            and entity.dxf.get("owner") != record["owner_handle"]
            or entity is not None
            and record.get("attribute_tag") is not None
            and entity.dxf.get("tag") != record["attribute_tag"]
        ):
            differences.append(record["handle"])
        checked += 1
    manifest.converter["native_text_census"] = {
        "checked": checked,
        "mismatched_handles": differences,
    }
    audit_context(doc, evidence, manifest)
    audit_notifications(evidence, manifest)
    if differences:
        manifest.issues.append(
            Issue(
                code="CAD_BRIDGE_TEXT_EXPORT_DISAGREEMENT",
                message="Native DWG strings and exported DXF differ. Inspect the retained reader handle/value inventory; text completeness is unresolved.",
                handles=differences[:1000],
            )
        )


def same_value(actual, expected):
    if isinstance(expected, list):
        try:
            values = list(actual)
        except TypeError:
            return False
        if len(values) < len(expected):
            return False
        return all(same_value(a, b) for a, b in zip(values[: len(expected)], expected, strict=True))
    if isinstance(expected, (float, int)) and not isinstance(expected, bool):
        return (
            isinstance(actual, (float, int))
            and math.isfinite(actual)
            and math.isclose(
                actual, expected, rel_tol=0, abs_tol=max(1e-9, math.ulp(float(expected)) * 4)
            )
        )
    return actual == expected


def audit_context(doc, evidence, manifest):
    differences = []
    for record in evidence.get("native_context", []):
        entity = doc.entitydb.get(record["handle"])
        if entity is None or not entity.is_alive:
            differences.append({"handle": record["handle"], "field": "entity_missing"})
            continue
        for field, expected in record["attributes"].items():
            attribute = entity.DXFATTRIBS.get(field)
            actual = entity.dxf.get(field, attribute.default) if attribute else None
            if field in {"rotation", "view_twist_angle"} and actual is not None:
                actual, expected = actual % 360, expected % 360
                if abs(actual - expected) > 359.99999999:
                    continue
            if not same_value(actual, expected):
                differences.append({"handle": record["handle"], "field": field})
        if record.get("frozen_layers") is not None and sorted(
            n.casefold() for n in entity.frozen_layers
        ) != sorted(n.casefold() for n in record["frozen_layers"]):
            differences.append({"handle": record["handle"], "field": "frozen_layers"})
    for layer in evidence.get("native_layers", []):
        found = doc.layers.get(layer["name"]) if layer["name"] in doc.layers else None
        if found is None or (
            not found.is_off(),
            found.is_frozen(),
            bool(found.dxf.get("plot", 1)),
        ) != (layer["is_on"], layer["is_frozen"], layer["plot"]):
            differences.append({"layer": layer["name"], "field": "visibility"})
    for layout in evidence.get("native_layouts", []):
        found = doc.layouts.get(layout["name"]) if layout["name"] in doc.layouts else None
        if found is None or found.dxf.block_record_handle != layout["block_handle"]:
            differences.append({"layout": layout["name"], "field": "ownership"})
    manifest.converter["native_context_census"] = {
        "entities_checked": len(evidence.get("native_context", [])),
        "layers_checked": len(evidence.get("native_layers", [])),
        "layouts_checked": len(evidence.get("native_layouts", [])),
        "mismatches": differences[:1000],
        "mismatch_count": len(differences),
    }
    if differences:
        manifest.issues.append(
            Issue(
                code="CAD_BRIDGE_CONTEXT_EXPORT_DISAGREEMENT",
                message="Native geometry, placement, ownership or visibility differs after DXF export. Context-dependent extraction remains blocked; inspect the retained context census.",
            )
        )


def audit_notifications(evidence, manifest):
    unknown = evidence["unknown_graphical_entities"]
    if unknown:
        manifest.issues.append(
            Issue(
                code="CAD_BRIDGE_UNKNOWN_GRAPHICAL_ENTITIES",
                message="The native reader encountered unsupported graphical entities; their possible text is not established.",
                handles=unknown[:1000],
            )
        )
    unresolved, geometry = [], []
    for note in evidence["notifications"]:
        message = note["message"]
        # Exact, version-pinned scope. New or changed messages remain blocking.
        excluded = (
            not note.get("exception")
            and not note.get("message_truncated")
            and (
                note["phase"] == "write"
                and note["type"] == "NotImplemented"
                and message
                in {
                    "Object not implemented : ACadSharp.Objects.VisualStyle",
                    "Object not implemented : ACadSharp.Objects.DimensionAssociation",
                }
                or note["phase"] == "write"
                and note["type"] == "Warning"
                and re.fullmatch(
                    r"Encrypted SAB data is not supported in DXF version AC10\d\d\.", message
                )
                or note["phase"] == "read"
                and note["type"] == "Warning"
                and re.fullmatch(r"Entity in SortEntitiesTable [1-9][0-9]* not found 0", message)
                or not evidence.get("entity_counts", {}).get("ACAD_TABLE", 0)
                and note["type"] == "Warning"
                and (
                    note["phase"] == "read"
                    and message
                    == "Unlisted object with DXF name CELLSTYLEMAP has been read as an UnknownNonGraphicalObject"
                    or note["phase"] == "write"
                    and re.fullmatch(
                        r"Entry not found ACAD_ROUNDTRIP_2008_TABLESTYLE_CELLSTYLEMAP\|[0-9A-Fa-f]+ for dictionary \|[0-9A-Fa-f]+",
                        message,
                    )
                )
            )
        )
        (geometry if excluded else unresolved).append(note)
    manifest.converter["notification_counts"] = {
        "outside_native_annotation_scope": len(geometry),
        "unresolved": len(unresolved),
    }
    if geometry:
        manifest.issues.append(
            Issue(
                code="CAD_BRIDGE_DRAWING_FEATURES_OMITTED",
                severity="warning",
                message="Visual styles, encrypted solid geometry, dimension-association metadata or unused table-style extension maps are outside this native annotation snapshot. Source text census results and every reader notification are retained. This does not establish a complete editable drawing export.",
            )
        )
    if unresolved:
        manifest.issues.append(
            Issue(
                code="CAD_DWG_CONVERSION_DIAGNOSTICS",
                message="The bridge reported unresolved reader/export notifications. Inspect cad/reader_evidence.json; affected extraction remains blocked.",
            )
        )
