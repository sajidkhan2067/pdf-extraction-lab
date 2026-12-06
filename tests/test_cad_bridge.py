"""Native reader evidence and notification scope are checked independently."""

import pytest

from pdf_extractor.cad.bridge import audit
from pdf_extractor.cad.contracts import Manifest

ezdxf = pytest.importorskip("ezdxf")


def case():
    doc = ezdxf.new()
    text = doc.modelspace().add_text("0.05 mL")
    evidence = {
        "native_text": [
            {
                "handle": text.dxf.handle,
                "raw_text": "0.05 mL",
                "kind": "TEXT",
                "owner_handle": text.dxf.owner,
                "attribute_tag": None,
            }
        ],
        "unknown_graphical_entities": [],
        "notifications": [],
    }
    manifest = Manifest(source_sha256="a" * 64, source_format="dwg")
    return doc, text, evidence, manifest


def test_native_text_handle_and_owner_are_preserved():
    doc, _, evidence, manifest = case()
    audit(doc, evidence, manifest)
    assert manifest.converter["native_text_census"] == {"checked": 1, "mismatched_handles": []}
    assert not manifest.issues


@pytest.mark.parametrize("change", ["value", "missing", "owner", "kind"])
def test_export_disagreements_remain_blocking(change):
    doc, text, evidence, manifest = case()
    if change == "value":
        text.dxf.text = "0.04 mL"
    elif change == "missing":
        doc.modelspace().delete_entity(text)
    elif change == "owner":
        evidence["native_text"][0]["owner_handle"] = "different"
    else:
        evidence["native_text"][0]["kind"] = "MTEXT"
    audit(doc, evidence, manifest)
    assert any(
        i.code == "CAD_BRIDGE_TEXT_EXPORT_DISAGREEMENT" and i.severity == "error"
        for i in manifest.issues
    )


@pytest.mark.parametrize(
    "message,phase,kind,exception,truncated,blocked",
    [
        (
            "Object not implemented : ACadSharp.Objects.VisualStyle",
            "write",
            "NotImplemented",
            None,
            False,
            False,
        ),
        (
            "Encrypted SAB data is not supported in DXF version AC1024.",
            "write",
            "Warning",
            None,
            False,
            False,
        ),
        (
            "Object not implemented : ACadSharp.Objects.DimensionAssociation",
            "write",
            "NotImplemented",
            None,
            False,
            False,
        ),
        (
            "Encrypted SAB data is not supported in DXF version AC1024.",
            "read",
            "Warning",
            None,
            False,
            True,
        ),
        (
            "Object not implemented : ACadSharp.Objects.VisualStyle",
            "write",
            "NotImplemented",
            "Exception",
            False,
            True,
        ),
        (
            "Object not implemented : ACadSharp.Objects.VisualStyle",
            "write",
            "NotImplemented",
            None,
            True,
            True,
        ),
        ("Unknown source annotation", "read", "Warning", None, False, True),
        ("Entity in SortEntitiesTable 3415 not found 0", "read", "Warning", None, False, False),
        ("Entity in SortEntitiesTable 3415 not found 17", "read", "Warning", None, False, True),
        (
            "Object not implemented : ACadSharp.Objects.DimensionAssociation",
            "read",
            "NotImplemented",
            None,
            False,
            True,
        ),
    ],
)
def test_only_exact_drawing_scope_notifications_are_nonblocking(
    message, phase, kind, exception, truncated, blocked
):
    doc, _, evidence, manifest = case()
    evidence["notifications"] = [
        {
            "phase": phase,
            "type": kind,
            "message": message,
            "exception": exception,
            "message_truncated": truncated,
        }
    ]
    audit(doc, evidence, manifest)
    assert any(i.severity == "error" for i in manifest.issues) == blocked


def test_unknown_graphical_entities_cannot_disappear_silently():
    doc, _, evidence, manifest = case()
    evidence["unknown_graphical_entities"] = ["ABC"]
    audit(doc, evidence, manifest)
    assert any(i.code == "CAD_BRIDGE_UNKNOWN_GRAPHICAL_ENTITIES" for i in manifest.issues)


def test_unused_table_style_extension_is_not_exempted_when_native_tables_exist():
    doc, _, evidence, manifest = case()
    evidence["entity_counts"] = {"ACAD_TABLE": 1}
    evidence["notifications"] = [
        {
            "phase": "read",
            "type": "Warning",
            "message": "Unlisted object with DXF name CELLSTYLEMAP has been read as an UnknownNonGraphicalObject",
        }
    ]
    audit(doc, evidence, manifest)
    assert any(i.code == "CAD_DWG_CONVERSION_DIAGNOSTICS" for i in manifest.issues)


@pytest.mark.parametrize("changed", [False, True])
def test_exported_native_position_and_visibility_are_compared_to_reader_snapshot(changed):
    doc, text, evidence, manifest = case()
    evidence["native_context"] = [
        {
            "handle": text.dxf.handle,
            "attributes": {
                "insert": [0, 0, 0],
                "layer": "0",
                "height": text.dxf.height,
                "invisible": 0,
            },
            "frozen_layers": None,
        }
    ]
    evidence["native_layers"] = [{"name": "0", "is_on": True, "is_frozen": False, "plot": True}]
    evidence["native_layouts"] = [
        {"name": "Model", "block_handle": doc.modelspace().dxf.block_record_handle}
    ]
    if changed:
        text.dxf.insert = (1, 0, 0)
    audit(doc, evidence, manifest)
    assert bool(manifest.converter["native_context_census"]["mismatch_count"]) == changed
    assert (
        any(i.code == "CAD_BRIDGE_CONTEXT_EXPORT_DISAGREEMENT" for i in manifest.issues) == changed
    )


def test_a_lost_viewport_frozen_layer_is_a_blocking_export_change():
    doc, _, evidence, manifest = case()
    doc.layers.new("Private")
    vp = doc.layouts.get("Layout1").add_viewport(
        center=(0, 0), size=(10, 10), view_center_point=(0, 0), view_height=10
    )
    evidence["native_context"] = [
        {"handle": vp.dxf.handle, "attributes": {}, "frozen_layers": ["Private"]}
    ]
    audit(doc, evidence, manifest)
    assert {"handle": vp.dxf.handle, "field": "frozen_layers"} in manifest.converter[
        "native_context_census"
    ]["mismatches"]
