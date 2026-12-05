"""Native note order requires both explicit numbering and compatible geometry."""

import pytest

from pdf_extractor.cad.contracts import Annotation
from pdf_extractor.cad.ordering import numbered_notes


def notes():
    return [
        Annotation(
            id=f"note:{n}",
            layout="Model",
            entity_type="TEXT",
            handles=[f"{n:X}"],
            layer="Notes",
            raw_text=f"{n}. Original step",
            text=f"{n}. Original step",
            insert=[10, 20 - n * 2, 0],
            height=1,
            extrusion=[0, 0, 1],
        )
        for n in [1, 3, 2]
    ]


def test_native_numbering_and_planar_positions_repair_storage_order_only():
    values = notes()
    prior = [a.model_dump() for a in values]
    ordered = numbered_notes(values)
    assert [a.id for a in ordered] == ["note:1", "note:2", "note:3"]
    assert [a.id for a in values] == ["note:1", "note:3", "note:2"]
    for a, before in zip(values, prior, strict=True):
        assert a.model_dump(exclude={"order_derivation"}) == {
            k: v for k, v in before.items() if k != "order_derivation"
        }
        assert a.order_derivation["native_group_order"] == ["note:1", "note:3", "note:2"]
        assert a.order_derivation["verified"] is False


@pytest.mark.parametrize(
    "change",
    [
        {"rotation": 90},
        {"extrusion": [0, 0, -1]},
        {"visible": False},
        {"insert": [40, 14, 0]},
        {"insert": [10, 14, 10]},
        {"insert": [10, -100, 0]},
        {"height": 2},
        {"layer": "Other"},
        {"handles": ["BLOCK", "A"]},
        {"text": "2. Duplicate number"},
        {"text": "4. Missing number"},
        {"text": "3. Multiple\nlines"},
    ],
)
def test_ambiguous_groups_keep_source_storage_order(change):
    values = notes()
    for name, value in change.items():
        setattr(values[1], name, value)
    assert [a.id for a in numbered_notes(values)] == [a.id for a in values]
    assert all(not a.order_derivation for a in values)


def test_numbers_do_not_override_the_original_drawing_positions():
    values = notes()
    values[1].insert[1] = 17
    assert [a.id for a in numbered_notes(values)] == [a.id for a in values]


def test_short_or_already_ordered_groups_have_no_repair_claim():
    for values in [notes()[:2], sorted(notes(), key=lambda a: a.id)]:
        assert numbered_notes(values) == values
        assert all(not a.order_derivation for a in values)
