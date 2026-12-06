"""Viewport transformations, exclusions and ambiguity must preserve native text."""

import pytest

from pdf_extractor.cad import viewports
from pdf_extractor.cad.contracts import Annotation, CadError, Issue, Manifest

ezdxf = pytest.importorskip("ezdxf")


def drawing():
    doc = ezdxf.new()
    vp = doc.layouts.get("Layout1").add_viewport(
        center=(50, 50),
        size=(20, 20),
        view_center_point=(10, 10),
        view_height=10,
        dxfattribs={"id": 2},
    )
    data = Manifest(
        source_sha256="a" * 64,
        source_format="dxf",
        layouts=[{"name": "Layout1", "pages": []}, {"name": "Model", "pages": []}],
        annotations=[
            Annotation(
                id="native:a",
                layout="Model",
                entity_type="TEXT",
                handles=["ABC"],
                layer="0",
                raw_text="Value 0.05",
                text="Value 0.05",
                insert=[10, 10, 0],
                bounds=[9, 9, 11, 11],
                height=0.1,
                extrusion=[0, 0, 1],
            )
        ],
    )
    return doc, vp, data


def test_viewport_scale_and_translation_preserve_native_identity():
    doc, vp, data = drawing()
    original = data.annotations[0].model_dump()
    viewports.expand(doc, data)
    assert data.annotations[0].model_dump() == original
    clone = data.annotations[1]
    assert clone.raw_text == clone.text == "Value 0.05"
    assert clone.layout == "Layout1"
    assert clone.viewport["paper_bounds"] == pytest.approx([48, 48, 52, 52])
    assert clone.viewport["source_annotation_id"] == "native:a"
    assert clone.handles == [f"viewport:{vp.dxf.handle}", "ABC"]
    assert data.viewports[0]["status"] == "mapped"
    assert not any(i.severity == "error" for i in data.issues)


@pytest.mark.parametrize("field,value", [("status", 0), ("status", -1), ("flags", 131072)])
def test_off_viewports_are_not_treated_as_visible_or_blocking(field, value):
    doc, vp, data = drawing()
    setattr(vp.dxf, field, value)
    viewports.expand(doc, data)
    assert data.viewports[0]["status"] == "off"
    assert len(data.annotations) == 1 and not data.issues


@pytest.mark.parametrize("flags", [1, 2, 4, 65536])
def test_unsupported_clipping_and_perspective_remain_blocking(flags):
    doc, vp, data = drawing()
    vp.dxf.flags = flags
    viewports.expand(doc, data)
    assert len(data.annotations) == 1
    assert data.viewports[0]["status"] == "unsupported"
    assert data.issues[0].code == "CAD_VIEWPORT_NOT_EXPANDED"
    assert data.issues[0].severity == "error"


def test_frozen_layer_text_is_not_copied_into_a_sheet():
    doc, vp, data = drawing()
    doc.layers.new("Notes")
    data.annotations[0].layer = "Notes"
    vp.frozen_layers = ["Notes"]
    viewports.expand(doc, data)
    assert len(data.annotations) == 1 and not data.viewports[0]["members"]


@pytest.mark.parametrize("bounds", [[], [0, 0, 100, 100]])
def test_unknown_or_partially_clipped_text_is_withheld_from_sheet(bounds):
    doc, _, data = drawing()
    data.annotations[0].bounds = bounds
    viewports.expand(doc, data)
    assert len(data.annotations) == 1
    assert data.viewports[0]["status"] == "partial"
    assert any(i.code == "CAD_VIEWPORT_PARTIAL_TEXT" and i.severity == "error" for i in data.issues)


def test_overlapping_viewports_do_not_establish_composite_visibility():
    doc, _, data = drawing()
    doc.layouts.get("Layout1").add_viewport(
        center=(50, 50),
        size=(20, 20),
        view_center_point=(10, 10),
        view_height=10,
        dxfattribs={"id": 3},
    )
    viewports.expand(doc, data)
    assert any(i.code == "CAD_VIEWPORT_OVERLAP_UNRESOLVED" for i in data.issues)


def test_unknown_model_content_remains_a_risk_for_dependent_sheet_views():
    doc, _, data = drawing()
    data.issues.append(
        Issue(code="CAD_EXTERNAL_OR_MISSING_BLOCK", message="Missing", layout="Model")
    )
    viewports.expand(doc, data)
    assert any(
        i.code == "CAD_EXTERNAL_OR_MISSING_BLOCK" and i.layout == "Layout1" for i in data.issues
    )


def test_viewport_instance_budget_is_enforced(monkeypatch):
    doc, _, data = drawing()
    monkeypatch.setattr(viewports, "MAX_ANNOTATIONS", 1)
    with pytest.raises(CadError, match="CAD_TEXT_LIMIT"):
        viewports.expand(doc, data)
