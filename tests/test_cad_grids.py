"""Explicit CAD grids must not invent missing cells or erase native value text."""

import pytest

from pdf_extractor.cad import grids
from pdf_extractor.cad.contracts import Annotation, Manifest


def data():
    manifest = Manifest(source_sha256="a" * 64, source_format="dxf")
    for x in [0, 4, 8, 12]:
        manifest.grid_rules.append(
            {"layout": "Model", "start": [x, 0], "end": [x, 6], "handles": [f"V{x}"]}
        )
    for y in [0, 2, 4, 6]:
        manifest.grid_rules.append(
            {"layout": "Model", "start": [0, y], "end": [12, y], "handles": [f"H{y}"]}
        )
    manifest.annotations.append(
        Annotation(
            id="header",
            layout="Model",
            entity_type="MTEXT",
            handles=["A"],
            layer="0",
            raw_text="Model #    Size    A",
            text="Model #    Size    A",
            insert=[1, 5, 0],
            height=0.3,
            extrusion=[0, 0, 1],
        )
    )
    for row, values in enumerate(
        [["MODEL-1", "1/2\n[13]", "2-1/16\n[52]"], ["MODEL-2", "3/4\n[19]", "2-15/16\n[75]"]]
    ):
        for col, value in enumerate(values):
            manifest.annotations.append(
                Annotation(
                    id=f"r{row}c{col}",
                    layout="Model",
                    entity_type="MTEXT",
                    handles=[f"{row}{col}"],
                    layer="0",
                    raw_text=value,
                    text=value,
                    insert=[2 + 4 * col, 3 - 2 * row, 0],
                    height=0.3,
                    extrusion=[0, 0, 1],
                )
            )
    return manifest


def test_grid_recovers_rows_columns_and_header_spans_without_rewriting_values():
    manifest = data()
    manifest.annotations[1:] = list(reversed(manifest.annotations[1:]))
    originals = {a.id: a.text for a in manifest.annotations}
    grids.recover(manifest)
    assert len(manifest.grids) == 1
    grid = manifest.grids[0]
    assert (grid["num_rows"], grid["num_cols"]) == (3, 3)
    assert [c["raw_text"] for c in grid["cells"][:3]] == ["Model #", "Size", "A"]
    assert grid["cells"][4]["raw_text"] == "1/2\n[13]"
    for cell in grid["cells"]:
        a, b = cell["text_span"]
        assert cell["raw_text"] == originals[cell["annotation_id"]][a:b]


@pytest.mark.parametrize(
    "failure",
    [
        "missing_cell",
        "duplicate_cell",
        "numeric_header",
        "unseparated_header",
        "rotated_cell",
        "hidden_cell",
    ],
)
def test_ambiguous_grid_relationships_are_withheld(failure):
    manifest = data()
    if failure == "missing_cell":
        manifest.annotations.pop()
    elif failure == "duplicate_cell":
        manifest.annotations.append(manifest.annotations[-1].model_copy(update={"id": "duplicate"}))
    elif failure == "numeric_header":
        manifest.annotations[0].text = "10    20    30"
    elif failure == "unseparated_header":
        manifest.annotations[0].text = "Model # Size A"
    elif failure == "rotated_cell":
        manifest.annotations[-1].rotation = 90
    else:
        manifest.annotations[-1].visible = False
    grids.recover(manifest)
    assert not manifest.grids
    assert any(i.code == "CAD_NATIVE_GRID_AMBIGUOUS" for i in manifest.issues)


def test_text_without_complete_explicit_rules_is_not_assumed_to_be_a_table():
    manifest = data()
    manifest.grid_rules = []
    grids.recover(manifest)
    assert not manifest.grids
