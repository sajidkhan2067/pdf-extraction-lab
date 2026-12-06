"""Native CAD value preservation and honest failure modes, using public originals."""

import copy
import hashlib
import json
import subprocess
import time
from pathlib import Path

import pytest

from pdf_extractor import cad, citations, layout, retrieval
from pdf_extractor.cad import inventory, projection, rendition
from pdf_extractor.cad.contracts import Annotation, CadError, Manifest
from pdf_extractor.cad.worker import identify
from pdf_extractor.models import Block, Options, Page, Result, Source
from pdf_extractor.service import extract
from pdf_extractor.web import create_app

ezdxf = pytest.importorskip("ezdxf")
pytest.importorskip("reportlab")

FIXTURES = Path(__file__).parent / "fixtures/cad"
ARRAY = FIXTURES / "ezdxf_multi_insert_with_attribs.dxf"


def manifest():
    return Manifest(source_sha256="a" * 64, source_format="dxf")


def test_public_fixtures_are_unchanged_publisher_originals():
    for source in json.loads((FIXTURES / "sources.json").read_text()):
        path = Path(__file__).parents[1] / source["fixture_path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]


@pytest.mark.parametrize(
    "content,code",
    [
        (b"", "CAD_INPUT_SIZE"),
        (b"PK\x03\x04", "CAD_FORMAT_UNRECOGNIZED"),
        (b"%PDF-1.7", "CAD_FORMAT_UNRECOGNIZED"),
        (b"Microsoft Developer Studio Workspace File, Format Version 6.00", "DSW_IS_WORKSPACE"),
    ],
)
def test_extension_does_not_turn_non_cad_data_into_a_drawing(tmp_path, content, code):
    path = tmp_path / "drawing.dsw"
    path.write_bytes(content)
    with pytest.raises(CadError, match=code):
        identify(path)


def test_actual_cad_with_mistyped_extension_is_detected_from_bytes(tmp_path):
    path = tmp_path / "drawing.dsw"
    path.write_bytes(ARRAY.read_bytes())
    assert identify(path) == "dxf"


def test_multi_insert_preserves_each_instance_and_native_attribute_values():
    data = manifest()
    inventory.collect(ezdxf.readfile(ARRAY), data)
    visible = [a for a in data.annotations if a.visible]
    assert len(visible) == 75
    assert len({tuple(a.handles) for a in visible}) == 75
    assert sum(a.text == "Flag" for a in visible) == 25
    assert sum(a.text == "x = 0.000" for a in visible) == 25
    assert sum(a.text == "y = 0.000" for a in visible) == 25


def test_nested_dimensions_keep_native_cached_annotation_text():
    data = manifest()
    inventory.collect(ezdxf.readfile(FIXTURES / "ezdxf_dimension_in_nested_blocks.dxf"), data)
    assert len(data.annotations) == 20
    assert any(len(a.handles) >= 5 for a in data.annotations)
    assert not data.issues


@pytest.mark.parametrize("selected", [[], ["missing"], ["Model", "Model"]])
def test_invalid_or_duplicate_layout_selection_is_not_silently_ignored(selected):
    with pytest.raises(CadError, match="CAD_LAYOUT_SELECTION"):
        inventory.collect(ezdxf.readfile(ARRAY), manifest(), selected)


def test_hidden_layer_annotations_are_not_released_as_visible_content():
    doc = ezdxf.readfile(ARRAY)
    for layer in doc.layers:
        layer.off()
    data = manifest()
    with pytest.raises(CadError, match="CAD_NO_NATIVE_TEXT"):
        inventory.collect(doc, data)
    assert data.annotations and all(not a.visible for a in data.annotations)


def test_attribute_visibility_flag_is_applied_to_every_array_instance():
    doc = ezdxf.readfile(ARRAY)
    insert = next(iter(doc.modelspace().query("INSERT")))
    insert.attribs[0].dxf.flags |= 1
    data = manifest()
    inventory.collect(doc, data)
    assert sum(not a.visible for a in data.annotations) == 25


def test_literal_backslashes_in_text_are_not_mistaken_for_stacked_fractions():
    doc = ezdxf.readfile(ARRAY)
    doc.modelspace().add_text(r"C:\Sources\Values")
    doc.modelspace().add_mtext(r"C:\\Sources\\Values")
    data = manifest()
    inventory.collect(doc, data)
    assert not any(i.code == "CAD_STACKED_TEXT_UNINTERPRETED" for i in data.issues)


def test_cyclic_blocks_fail_before_unbounded_recursion():
    doc = ezdxf.readfile(ARRAY)
    block = doc.blocks.new("CYCLE")
    block.add_blockref("CYCLE", (0, 0))
    doc.modelspace().add_blockref("CYCLE", (0, 0))
    with pytest.raises(CadError, match="CAD_BLOCK_RECURSION"):
        inventory.collect(doc, manifest())


@pytest.mark.parametrize("budget", ["MAX_ENTITIES", "MAX_ANNOTATIONS", "MAX_CHARACTERS"])
def test_limits_reject_instead_of_silently_truncating_content(monkeypatch, budget):
    monkeypatch.setattr(inventory, budget, 1)
    with pytest.raises(CadError, match="CAD_(ENTITY|TEXT)_LIMIT"):
        inventory.collect(ezdxf.readfile(ARRAY), manifest())


def test_paper_viewports_are_explicitly_unresolved():
    data = manifest()
    inventory.collect(ezdxf.readfile(FIXTURES / "ezdxf_text_in_viewports.dxf"), data)
    assert any(i.code == "CAD_VIEWPORT_NOT_EXPANDED" for i in data.issues)


def projected(native_line="Dose 0.05 mL"):
    data = manifest()
    data.pdf_sha256 = "b" * 64
    data.layouts = [{"name": "Model", "pages": [1], "display_label": "Layout: Model"}]
    data.annotations = [
        Annotation(
            id="cad:a",
            layout="Model",
            entity_type="TEXT",
            handles=["ABC"],
            layer="Notes",
            raw_text="Dose 0.05 mL",
            text="Dose 0.05 mL",
            pieces=[
                {"page": 1, "bbox": [40, 100, 200, 120], "text_span": [0, 12], "role_hint": "text"}
            ],
        )
    ]
    result = Result(
        document_id="d",
        filename="original.dwg",
        title="Original CAD",
        sha256="a" * 64,
        options={},
        source_derivation=cad.lineage(data),
    )
    result.pages = [
        Page(
            page=1,
            width=595,
            height=842,
            status="processed",
            engine="docling",
            native_lines=[
                {"text": native_line, "bbox": [40, 100, 200, 120], "size": 10, "bold": False}
            ],
        )
    ]
    result.blocks = [
        Block(
            id="parser",
            kind="text",
            raw_text="Dose 0.04 mL",
            sources=[Source(page=1, bbox=(40, 100, 200, 120))],
        )
    ]
    projection.apply(result, data)
    return result


def test_native_values_override_no_parser_strings_and_retain_wrong_predictions_inactive():
    result = projected()
    assert next(b for b in result.blocks if b.id == "parser").raw_text == "Dose 0.04 mL"
    assert not next(b for b in result.blocks if b.id == "parser").active
    block = next(b for b in result.blocks if b.id == "cad:a:part:0")
    assert block.raw_text == "Dose 0.05 mL"
    assert block.attributes["cad_entity_handles"] == ["ABC"]
    assert not any(f.code == "CAD_RENDITION_TEXT_DISAGREEMENT" for f in result.findings)


@pytest.mark.parametrize(
    "changed", ["Dose 0.04 mL", "Dose -0.05 mL", "Dose 0.05 ML", "Dose 005 mL"]
)
def test_damaged_rendition_value_is_blocked_while_native_cad_value_is_retained(changed):
    result = projected(changed)
    assert any(f.code == "CAD_RENDITION_TEXT_DISAGREEMENT" for f in result.findings)
    layout.restore_native(result.blocks, [], result.pages)
    assert next(b for b in result.blocks if b.id == "cad:a:part:0").raw_text == "Dose 0.05 mL"
    records = [r for r in retrieval.build(result) if r["payload"].get("cad_annotations")]
    assert records and all(r["blocked_for_qa"] for r in records)


def test_citations_bind_original_cad_and_generated_pdf_as_distinct_artifacts():
    records = retrieval.build(projected())
    citation = next(c for r in records for c in r["citations"] if c["native_ref"] == "cad:a")
    assert citation["document_sha256"] == "a" * 64
    assert citation["rendition_sha256"] == "b" * 64
    assert citation["page_reference_kind"] == "generated_cad_text_rendition"
    assert citation["cad_layout"] == "Model" and citation["cad_entity_handles"] == ["ABC"]
    assert citation["physical_page"] == 1 and citation["printed_label"] is None
    changed = copy.deepcopy(citation)
    changed["rendition_sha256"] = "c" * 64
    record = next(r for r in records if citation in r["citations"])
    with pytest.raises(ValueError, match="metadata changed"):
        citations.validate_reference(record, changed)


def test_missing_font_is_an_explicit_conversion_failure(monkeypatch, tmp_path):
    monkeypatch.setenv("PDF_LAB_CAD_FONT", str(tmp_path / "missing.ttf"))
    with pytest.raises(CadError, match="CAD_FONT_REQUIRED"):
        rendition.font_path()


def test_failed_retry_invalidates_previous_successful_exports(tmp_path):
    output = tmp_path / "out"
    output.mkdir()
    for name in [
        "document.json",
        "retrieval.jsonl",
        "source.pdf",
        "extraction.zip",
        "cad_manifest.json",
    ]:
        (output / name).write_text("stale")
    bad = tmp_path / "workspace.dsw"
    bad.write_text("Microsoft Developer Studio Workspace File, Format Version 6.00")
    with pytest.raises(CadError, match="DSW_IS_WORKSPACE"):
        cad.prepare(bad, output, Options())
    assert not (output / "document.json").exists()
    assert not (output / "source.pdf").exists()
    assert not (output / "extraction.zip").exists()


def test_missing_dependency_does_not_leave_old_exports_active(tmp_path, monkeypatch):
    output = tmp_path / "out"
    output.mkdir()
    (output / "document.json").write_text("stale")
    monkeypatch.setattr(cad, "capability", lambda: {"dxf_available": False})
    with pytest.raises(CadError, match="CAD_DEPENDENCIES_REQUIRED"):
        cad.prepare(ARRAY, output, Options())
    assert not (output / "document.json").exists()


def test_public_cad_conversion_retains_values_across_generated_pages(tmp_path):
    result = extract(ARRAY, tmp_path / "out", Options(engine="native", verify_scans=False))
    assert len(result.pages) == 3
    data = Manifest.model_validate_json((tmp_path / "out/cad/manifest.json").read_text())
    assert len(data.annotations) == 75
    active = {b.id: b for b in result.blocks if b.active}
    for a in data.annotations:
        for i, piece in enumerate(a.pieces):
            start, end = piece["text_span"]
            assert active[f"{a.id}:part:{i}"].raw_text == a.text[start:end]
    assert len(result.sections) >= 1
    assert not any(f.code == "CAD_RENDITION_TEXT_DISAGREEMENT" for f in result.findings)
    assert (tmp_path / "out/extraction.zip").is_file()


def test_cad_attribute_context_and_separate_native_objects_reach_retrieval():
    result = projected()
    block = next(b for b in result.blocks if b.id == "cad:a:part:0")
    block.attributes["cad_attribute_tag"] = "DOSAGE"
    other = block.model_copy(deep=True)
    other.id = "cad:other"
    other.attributes["cad_annotation_id"] = "cad:other"
    other.attributes["cad_attribute_tag"] = "SERIAL"
    result.blocks.append(other)
    records = [r for r in retrieval.build(result) if r["payload"].get("cad_annotations")]
    assert len(records) == 2
    assert "CAD attribute: DOSAGE" in records[0]["embedding_text"]
    assert "CAD attribute: SERIAL" in records[1]["embedding_text"]
    assert all(
        len({x["annotation_id"] for x in r["payload"]["cad_annotations"]}) == 1 for r in records
    )


def test_conversion_timeout_kills_the_worker_group(monkeypatch, tmp_path):
    class Hanging:
        pid = 999999
        calls = 0

        def wait(self, timeout=None):
            self.calls += 1
            if timeout is not None:
                raise subprocess.TimeoutExpired("cad", timeout)
            return -9

    killed = []
    monkeypatch.setattr(cad.subprocess, "Popen", lambda *args, **kwargs: Hanging())
    monkeypatch.setattr(cad.os, "killpg", lambda pid, sig: killed.append(pid))
    with pytest.raises(CadError, match="CAD_CONVERSION_TIMEOUT"):
        cad.prepare(ARRAY, tmp_path, Options(cad_timeout_seconds=10))
    assert killed == [999999]


def test_unresolved_fields_and_external_references_are_reported_without_loading():
    doc = ezdxf.readfile(ARRAY)
    doc.modelspace().add_text("%<dynamic value>%")
    doc.modelspace().add_mtext(r"Tolerance \S+0.05^-0.04;")
    external = doc.blocks.new("EXTERNAL")
    external.block.dxf.flags = 4
    external.block.dxf.xref_path = "https://example.invalid/private.dwg"
    doc.modelspace().add_blockref("EXTERNAL", (0, 0))
    data = manifest()
    inventory.collect(doc, data)
    assert {
        "CAD_FIELD_NOT_EVALUATED",
        "CAD_EXTERNAL_OR_MISSING_BLOCK",
        "CAD_STACKED_TEXT_UNINTERPRETED",
    } <= {i.code for i in data.issues}


def test_real_dxf_upload_preview_and_pdf_download(tmp_path):
    from fastapi.testclient import TestClient

    with TestClient(create_app(tmp_path)) as client:
        response = client.post(
            "/api/jobs",
            files={"file": ("Actual_Drawing.dxf", ARRAY.read_bytes())},
            data={"options": json.dumps({"engine": "native", "verify_scans": False})},
        )
        assert response.status_code == 202
        identifier = response.json()["id"]
        for _ in range(150):
            job = client.get(f"/api/jobs/{identifier}").json()
            if job["status"] in {"complete", "failed"}:
                break
            time.sleep(0.05)
        assert job["status"] == "complete", job
        result = client.get(f"/api/jobs/{identifier}/result").json()
        assert result["source_derivation"]["kind"] == "cad_annotation_text_rendition"
        pdf = client.get(f"/api/jobs/{identifier}/download/source.pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
        assert (
            hashlib.sha256(pdf.content).hexdigest()
            == result["source_derivation"]["rendition_sha256"]
        )
        assert client.get(f"/api/jobs/{identifier}/download/cad_manifest.json").status_code == 200
        assert (
            client.get(f"/api/jobs/{identifier}/page/1.png").headers["content-type"] == "image/png"
        )
        assert (
            client.post("/api/jobs", files={"file": ("drawing.slddrw", b"unsupported")}).status_code
            == 400
        )
