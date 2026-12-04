"""Offline Granite contracts; public-source inference lives in benchmarks/granite."""

import json
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest

from pdf_extractor import (
    chunking,
    exports,
    granite,
    granite_worker,
    native,
    retrieval,
    service,
    tables,
    workers,
)
from pdf_extractor.models import Block, Options, Page, Result, Source, Table
from pdf_extractor.parsing import adapt


@pytest.fixture
def assets(tmp_path, monkeypatch):
    monkeypatch.setenv("PDF_LAB_GRANITE_MODELS_PATH", str(tmp_path))
    folder = granite.model_directory("500m")
    folder.mkdir()
    for name in ["config.json", "tokenizer.json", "tokenizer_config.json", "processor_config.json"]:
        (folder / name).write_text(
            json.dumps(
                {
                    "model_type": "granite_docling",
                    "text_config": {"hidden_size": 1024},
                }
            )
        )
    # Model-identity negative controls, never a fabricated PDF or inference fixture.
    (folder / "model.safetensors").write_bytes(b"test-identity-only")
    return folder


def test_granite_is_explicit_and_standard_remains_default():
    assert Options().engine == "docling"
    assert Options().batch_pages == 8 and Options().batch_timeout_seconds == 600
    assert Options(engine="granite").granite_model == "500m"
    assert Options(engine="granite").batch_pages == 1
    assert Options(engine="granite").batch_timeout_seconds == 1200
    explicit = Options(engine="granite", batch_pages=4, batch_timeout_seconds=300)
    assert explicit.batch_pages == 4 and explicit.batch_timeout_seconds == 300
    with pytest.raises(ValueError):
        Options(engine="granite", granite_model="arbitrary-remote-model")


def test_missing_assets_fail_without_downloading(tmp_path, monkeypatch):
    monkeypatch.setenv("PDF_LAB_GRANITE_MODELS_PATH", str(tmp_path))
    with pytest.raises(ValueError, match="GRANITE_MODEL_NOT_PREPARED"):
        granite.GraniteParser(Options(engine="granite"))


def test_non_granite_checkpoint_is_rejected(assets):
    (assets / "config.json").write_text('{"model_type":"other"}')
    with pytest.raises(ValueError, match="GRANITE_MODEL_MISMATCH"):
        granite.configuration(Options())


def test_mislabeled_variant_and_missing_weight_shards_are_rejected(assets):
    (assets / "config.json").write_text(
        json.dumps(
            {
                "model_type": "granite_docling",
                "text_config": {"hidden_size": 2048},
            }
        )
    )
    with pytest.raises(ValueError, match="GRANITE_MODEL_MISMATCH"):
        granite.configuration(Options())
    (assets / "config.json").write_text(
        json.dumps(
            {
                "model_type": "granite_docling",
                "text_config": {"hidden_size": 1024},
            }
        )
    )
    (assets / "model.safetensors.index.json").write_text(
        '{"weight_map":{"weight":"missing.safetensors"}}'
    )
    with pytest.raises(ValueError, match="GRANITE_MODEL_INCOMPLETE"):
        granite.configuration(Options())


def test_cache_identity_changes_with_weights_and_processor(assets):
    first = granite.configuration(Options())
    (assets / "model.safetensors").write_bytes(b"different-test-identity")
    second = granite.configuration(Options())
    assert first["model_sha256"] != second["model_sha256"]
    (assets / "processor_config.json").write_text('{"changed":true}')
    assert second["model_sha256"] != granite.configuration(Options())["model_sha256"]


def test_generation_configuration_participates_in_cache_identity(assets):
    a = granite.configuration(Options(granite_max_new_tokens=512))
    b = granite.configuration(Options(granite_max_new_tokens=1024, granite_fine_route=False))
    assert a != b and a["model_sha256"] == b["model_sha256"]


def test_native_doclang_spec_preserves_coordinates_without_remote_services(assets):
    settings = granite.configuration(Options(granite_max_new_tokens=512))
    converter = granite.make_converter(settings)
    from docling.datamodel.base_models import InputFormat

    pipeline = converter.format_to_options[InputFormat.PDF].pipeline_options
    assert pipeline.enable_remote_services is False
    assert pipeline.artifacts_path == assets.parent
    assert pipeline.vlm_options.model_spec.prompt == "<doclang>"
    assert pipeline.vlm_options.model_spec.response_format.value == "doclang"
    assert pipeline.vlm_options.force_backend_text is False
    assert pipeline.vlm_options.engine_options.trust_remote_code is False
    assert pipeline.vlm_options.engine_options.load_in_8bit is False


def test_two_b_configuration_does_not_receive_500m_processor_route(assets):
    directory = granite.model_directory("2b")
    directory.mkdir()
    for source in assets.iterdir():
        (directory / source.name).write_bytes(source.read_bytes())
    (directory / "config.json").write_text(
        json.dumps(
            {
                "model_type": "granite_docling",
                "text_config": {"hidden_size": 2048},
            }
        )
    )
    settings = granite.configuration(Options(granite_model="2b"))
    assert settings["repo_id"] == granite.MODELS["2b"] and settings["fine_route"] is False
    converter = granite.make_converter(settings)
    from docling.datamodel.base_models import InputFormat

    spec = converter.format_to_options[InputFormat.PDF].pipeline_options.vlm_options.model_spec
    assert "extra_processor_kwargs" not in spec.extra_generation_config


def test_explicit_cuda_request_does_not_silently_use_cpu(assets, monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    settings = granite.configuration(Options(granite_device="cuda"))
    with pytest.raises(RuntimeError, match="GRANITE_CUDA_UNAVAILABLE"):
        granite.make_converter(settings)


def test_child_worker_is_bounded_offline_and_uses_existing_native_adapter(assets, monkeypatch):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures/native_structure/clinical_evaluation.json").read_text()
    )["docling"]
    calls = []

    def run(command, log, timeout, env):
        calls.append((command, timeout, env))
        Path(command[-2]).write_text(json.dumps(fixture))

    monkeypatch.setattr(workers, "run", run)
    parser = granite.GraniteParser(Options(engine="granite", batch_timeout_seconds=123))
    blocks, _ = parser.parse(Path("original.pdf"), [], assets / "native.json")
    assert blocks
    assert calls[0][1] == 123
    assert calls[0][2]["HF_HUB_OFFLINE"] == "1"
    assert calls[0][2]["TRANSFORMERS_OFFLINE"] == "1"


@pytest.mark.parametrize(
    "text,status",
    [
        ("<doclang>truncated", "success"),
        ("<doclang></doclang>", "partial_success"),
    ],
)
def test_partial_generation_is_never_reported_as_success(tmp_path, monkeypatch, text, status):
    response = SimpleNamespace(model_dump=lambda **_: {"text": text})
    result = SimpleNamespace(
        pages=[SimpleNamespace(page_no=1, predictions=SimpleNamespace(vlm_response=response))],
        status=SimpleNamespace(value=status),
        errors=[],
        document=SimpleNamespace(export_to_dict=lambda: {}),
    )
    monkeypatch.setattr(
        granite_worker, "make_converter", lambda _: SimpleNamespace(convert=lambda *a, **k: result)
    )
    with pytest.raises(RuntimeError, match="INCOMPLETE"):
        granite_worker.convert(Path("original.pdf"), tmp_path / "raw.json", {})
    assert (tmp_path / "raw.granite-predictions.json").is_file()


def test_empty_page_prediction_is_not_a_success(tmp_path, monkeypatch):
    result = SimpleNamespace(
        pages=[],
        status=SimpleNamespace(value="success"),
        errors=[],
        document=SimpleNamespace(export_to_dict=lambda: {}),
    )
    monkeypatch.setattr(
        granite_worker, "make_converter", lambda _: SimpleNamespace(convert=lambda *a, **k: result)
    )
    with pytest.raises(RuntimeError, match="GRANITE_DOCLANG_INCOMPLETE"):
        granite_worker.convert(Path("original.pdf"), tmp_path / "raw.json", {})


def test_missing_batch_page_is_not_a_success(tmp_path, monkeypatch):
    response = SimpleNamespace(model_dump=lambda **_: {"text": "<doclang></doclang>"})
    result = SimpleNamespace(
        pages=[SimpleNamespace(page_no=1, predictions=SimpleNamespace(vlm_response=response))],
        status=SimpleNamespace(value="success"),
        errors=[],
        document=SimpleNamespace(export_to_dict=lambda: {}),
    )
    monkeypatch.setattr(
        granite_worker, "make_converter", lambda _: SimpleNamespace(convert=lambda *a, **k: result)
    )
    with pytest.raises(RuntimeError, match="missing or repeated batch page"):
        granite_worker.convert(Path("original.pdf"), tmp_path / "raw.json", {"expected_pages": 2})


def test_failed_replacement_invalidates_old_success_checkpoint(tmp_path, monkeypatch):
    source = Path(__file__).resolve().parents[1] / "corpus/research_public/chexnet.pdf"
    if not source.is_file():
        pytest.skip("Fetch the original public CheXNet PDF first")
    fixture = json.loads(
        (Path(__file__).parent / "fixtures/granite/chexnet_page3.json").read_text()
    )
    calls = []
    monkeypatch.setattr(
        granite, "configuration", lambda options: {"test_token_cap": options.granite_max_new_tokens}
    )

    def parse(self, path, pages, output, force=False):
        calls.append(self.options.granite_max_new_tokens)
        data = fixture["docling"]
        output.write_text(json.dumps(data))
        if self.options.granite_max_new_tokens == 256:
            raise RuntimeError("Interrupted after writing incomplete raw output")
        return adapt(data, pages)

    monkeypatch.setattr(granite.GraniteParser, "parse", parse)
    output = tmp_path / "extracted"

    def run(tokens):
        return service.extract(
            source,
            output,
            Options(
                engine="granite",
                pages=[3],
                verify_scans=False,
                page_number_ocr=False,
                granite_max_new_tokens=tokens,
            ),
        )

    assert run(512).pages[2].engine == "granite"
    assert run(256).pages[2].engine == "native_fallback"
    assert not (output / "raw/batch_0000.meta.json").exists()
    assert run(512).pages[2].engine == "granite"
    assert calls == [512, 256, 512]


def test_verbatim_predictions_are_packaged_with_native_document(tmp_path):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures/native_structure/clinical_evaluation.json").read_text()
    )
    raw = tmp_path / "raw"
    raw.mkdir()
    path = raw / "batch_0000.json"
    path.write_text(json.dumps(fixture["docling"]))
    predictions = raw / "batch_0000.granite-predictions.json"
    predictions.write_text('[{"prediction":{"text":"unchanged evidence"}}]')
    blocks, tables = adapt(fixture["docling"], [])
    result = Result(
        document_id="original",
        filename="original.docx",
        title="Original",
        sha256=fixture["source"]["sha256"],
        options={},
        blocks=blocks,
        table_fragments=tables,
    )
    native.retain(result, path, [], tmp_path)
    exports.write(result, tmp_path)
    with ZipFile(tmp_path / "extraction.zip") as archive:
        assert archive.read("raw/batch_0000.granite-predictions.json") == predictions.read_bytes()


def test_actual_granite_output_maps_original_page_without_inventing_cell_boxes(tmp_path):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures/granite/chexnet_page3.json").read_text()
    )
    data = fixture["docling"]
    blocks, fragments = adapt(data, [3])
    fragment = fragments[0]
    assert fragment.geometry_method == "granite_doclang_table_region_only"
    value = next(c for c in fragment.cells if c.raw_text == "0.7680")
    assert value.sources[0].page == 3
    assert value.sources[0].bbox == fragment.bbox
    page = data["pages"]["1"]["size"]
    result = Result(
        document_id="original",
        filename="chexnet.pdf",
        title="CheXNet",
        sha256=fixture["source"]["sha256"],
        options={},
        blocks=blocks,
        table_fragments=fragments,
        pages=[Page(page=3, width=page["width"], height=page["height"], status="processed")],
    )
    path = tmp_path / "native.json"
    path.write_text(json.dumps(data))
    native.retain(result, path, [3], tmp_path)
    result.tables, _ = tables.assemble(fragments, blocks, result.pages)
    result.chunks = chunking.build(result, 3000)
    records = retrieval.build(result)
    refs = [c for r in records for c in r["citations"] if c["element_id"] == value.id]
    assert refs and all(c["resolution"] == "table_region" for c in refs)
    assert all(c["source_quote"] == "0.7680" and c["physical_page"] == 3 for c in refs)
    table_block = next(b for b in blocks if b.id == fragment.id)
    assert table_block.attributes["caption_link_evidence"]["verified"] is False
    assert fragment.caption.startswith("Table 2.")
    assert not data["tables"][0]["captions"]  # Native evidence remains unchanged.


@pytest.mark.parametrize("second_table", [False, True])
def test_caption_overlay_refuses_nonoverlap_and_ambiguous_neighbors(second_table):
    box = (50, 40, 250, 150)
    table = Table(id="table", page=1, bbox=box, num_rows=1, num_cols=1)
    parent = Block(id="table", kind="table", raw_text="", sources=[Source(page=1, bbox=box)])
    caption = Block(
        id="caption",
        kind="caption",
        raw_text="Table 1. Results",
        sources=[
            Source(
                page=1,
                bbox=(50, 160, 250, 180) if second_table else (350, 160, 550, 180),
            )
        ],
    )
    fragments = [table]
    if second_table:
        fragments.append(table.model_copy(update={"id": "another"}))
    granite.link_captions([parent, caption], fragments)
    assert "caption_refs" not in parent.attributes
