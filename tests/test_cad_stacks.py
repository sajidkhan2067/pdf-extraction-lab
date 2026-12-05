"""Fraction boundaries and unresolved tolerances found in real medical CAD."""

import pytest

from pdf_extractor.cad.text import serialize_stacks

pytest.importorskip("ezdxf")


@pytest.mark.parametrize(
    "raw,expected",
    [
        (r"\A1;3{\H1.000000x;\S9/32;}\P [83]", "3 9/32\n [83]"),
        (r"\A1;1{\H1.000000x;\S13/16;}\P [46]", "1 13/16\n [46]"),
        (r"\A1;19{\H1.000000x;\S1/2;}\P [495]", "19 1/2\n [495]"),
        (r"\A1;{\H0.9x;\S3/8;} - 1{\H0.9x;\S3/16;}\P [9.5-30]", "3/8 - 1 3/16\n [9.5-30]"),
        (r"\S7#8;", "7/8"),
        (r"\S1/2;32", "1/2 32"),
        (r"\S1/2;\S3/4;", "1/2 3/4"),
        (r'\S3/4;" O.D.', '3/4" O.D.'),
    ],
)
def test_supported_fractions_preserve_digits_and_insert_token_boundaries(raw, expected):
    from ezdxf.tools.text import plain_mtext

    text, evidence, unresolved = serialize_stacks(raw, plain_mtext(raw))
    assert text == expected
    assert evidence["parser_plain_text"] == plain_mtext(raw)
    assert not unresolved
    for stack in evidence["stacks"]:
        a, b = stack["text_span"]
        assert text[a:b] == stack["numerator"] + "/" + stack["denominator"]


@pytest.mark.parametrize(
    "raw",
    [
        r"Tolerance \S+0.05^-0.04;",
        r"\S1^ 2;",
        r"\S1/0;",
        r"\S3/2;",
        r"\S-1/2;",
        r"\SA/B;",
        r"\S.05/.04;",
        r"\S1/;",
        r"\S1/99999999999999999;",
    ],
)
def test_unsupported_stacks_are_retained_and_not_certified_as_fractions(raw):
    from ezdxf.tools.text import plain_mtext

    _, evidence, unresolved = serialize_stacks(raw, plain_mtext(raw))
    assert unresolved
    assert evidence["stacks"][0]["serialization"] == "uninterpreted_stack"


def test_plain_text_and_literal_backslashes_are_not_rewritten():
    value = r"C:\Sources\Values 39/32 0.05 mL"
    raw = r"C:\\Sources\\Values 39/32 0.05 mL"
    assert serialize_stacks(raw, value) == (value, {}, False)


def test_inventory_and_retrieval_retain_stack_evidence_and_raw_codes():
    import ezdxf

    from pdf_extractor import cad, retrieval
    from pdf_extractor.cad import inventory, projection, rendition
    from pdf_extractor.cad.contracts import Manifest
    from pdf_extractor.models import Page, Result

    doc = ezdxf.new()
    raw = r"\A1;3{\H1.000000x;\S9/32;}\P [83]"
    doc.modelspace().add_mtext(raw)
    data = Manifest(source_sha256="a" * 64, source_format="dxf")
    inventory.collect(doc, data)
    annotation = data.annotations[0]
    assert annotation.raw_text == raw
    assert annotation.text == "3 9/32\n [83]"
    assert annotation.text_derivation["parser_plain_text"] == "39/32\n [83]"
    assert not any(i.code == "CAD_STACKED_TEXT_UNINTERPRETED" for i in data.issues)
    annotation.pieces = [
        {
            "page": 1,
            "bbox": [40, 80, 200, 120],
            "text_span": [0, len(annotation.text)],
            "role_hint": "text",
        }
    ]
    data.layouts[0].update(pages=[1], display_label="Layout: Model")
    data.pdf_sha256 = "b" * 64
    result = Result(
        document_id="d",
        filename="drawing.dwg",
        title="Drawing",
        options={},
        sha256="a" * 64,
        source_derivation=cad.lineage(data),
        pages=[
            Page(
                page=1,
                width=595,
                height=842,
                status="processed",
                native_lines=[{"bbox": [40, 80, 200, 120], "text": annotation.text}],
            )
        ],
    )
    projection.apply(result, data)
    records = [r for r in retrieval.build(result) if r["payload"].get("cad_annotations")]
    assert len(records) == 1
    record = records[0]
    assert not record["blocked_for_qa"]
    evidence = record["payload"]["cad_annotations"][0]["text_derivation"]
    assert evidence == annotation.text_derivation
    assert record["citations"][0]["document_sha256"] == "a" * 64
    assert record["citations"][0]["rendition_sha256"] == "b" * 64
    assert rendition.role(annotation) == "text"
