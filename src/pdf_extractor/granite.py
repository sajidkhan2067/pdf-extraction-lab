"""Opt-in, offline Granite Docling V2 backend using Docling's VLM pipeline.

The standard parser and retrieval policy remain unchanged. Inference runs in a
bounded child process; model downloads are an explicit preparation step.
"""

import hashlib
import importlib.metadata
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

from . import workers

MODELS = {
    "500m": "ibm-granite/granite-docling-v2-500m",
    "2b": "ibm-granite/granite-docling-v2-2b",
}
ADAPTER_VERSION = "granite-v2-1"


def link_captions(blocks, tables):
    """Infer only unique adjacent caption links; retain native references unchanged."""
    from .layout import bounds
    from .roles import CAPTION

    def nearby(table, block):
        if not table.bbox or not any(s.page == table.page for s in block.sources):
            return False
        a, b = table.bbox, bounds(block)
        width = min(a[2] - a[0], b[2] - b[0])
        overlap = max(0, min(a[2], b[2]) - max(a[0], b[0]))
        return (
            width > 0
            and overlap / width >= 0.4
            and (-3 <= a[1] - b[3] <= 65 or -3 <= b[1] - a[3] <= 65)
        )

    index = {b.id: b for b in blocks}
    captions = [
        b
        for b in blocks
        if (m := CAPTION.match(b.raw_text.strip()))
        and m[1].casefold() == "table"
        and len(b.raw_text) <= 800
    ]
    for table in tables:
        block = index.get(table.id)
        if not block or block.attributes.get("caption_refs"):
            continue
        candidates = [c for c in captions if nearby(table, c)]
        if len(candidates) != 1:
            continue
        caption = candidates[0]
        if sum(nearby(other, caption) for other in tables) != 1:
            continue
        block.attributes["caption_refs"] = [caption.id]
        block.attributes["caption_link_evidence"] = {
            "method": "unique_adjacent_table_caption",
            "verified": False,
            "caption_element_id": caption.id,
        }


def model_directory(model):
    root = Path(os.environ.get("PDF_LAB_GRANITE_MODELS_PATH", "models/granite")).expanduser()
    return root / MODELS[model].replace("/", "--")


def capability():
    return {
        "processing": "local",
        "experimental": True,
        "runtime_checked": False,
        "models": {
            name: (model_directory(name) / "config.json").is_file()
            and bool(list(model_directory(name).glob("*.safetensors")))
            for name in MODELS
        },
    }


@lru_cache(maxsize=4)
def _inventory(stats):
    result = {}
    for name, path, _, _ in stats:
        with Path(path).open("rb") as stream:
            result[name] = hashlib.file_digest(stream, "sha256").hexdigest()
    return result


def configuration(options):
    """Identify exact local weights/configuration before consulting checkpoints."""
    directory = model_directory(options.granite_model).resolve()
    required = ["config.json", "tokenizer.json", "tokenizer_config.json", "processor_config.json"]
    if any(not (directory / name).is_file() for name in required) or not list(
        directory.glob("*.safetensors")
    ):
        raise ValueError(
            "GRANITE_MODEL_NOT_PREPARED: set PDF_LAB_GRANITE_MODELS_PATH to the "
            "prepared model root. Extraction never downloads weights."
        )
    config = json.loads((directory / "config.json").read_text())
    if config.get("model_type") != "granite_docling":
        raise ValueError("GRANITE_MODEL_MISMATCH: expected native Granite Docling V2 weights")
    hidden_size = {"500m": 1024, "2b": 2048}[options.granite_model]
    if config.get("text_config", {}).get("hidden_size") != hidden_size:
        raise ValueError("GRANITE_MODEL_MISMATCH: checkpoint shape does not match selected variant")
    index = directory / "model.safetensors.index.json"
    if index.is_file():
        for name in set(json.loads(index.read_text()).get("weight_map", {}).values()):
            if Path(name).name != name or not (directory / name).is_file():
                raise ValueError("GRANITE_MODEL_INCOMPLETE: missing or invalid local weight shard")
    files = sorted(
        p
        for p in directory.iterdir()
        if p.is_file() and p.suffix in {".json", ".safetensors", ".jinja", ".txt", ".model"}
    )
    stats = tuple((p.name, str(p), p.stat().st_size, p.stat().st_mtime_ns) for p in files)
    inventory = _inventory(stats)
    identity = hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()
    return {
        "adapter_version": ADAPTER_VERSION,
        "repo_id": MODELS[options.granite_model],
        "artifacts_path": str(directory.parent),
        "model_sha256": identity,
        "file_sha256": inventory,
        "device": options.granite_device,
        "fine_route": options.granite_model == "500m" and options.granite_fine_route,
        "max_new_tokens": options.granite_max_new_tokens,
        "threads": options.threads,
        "timeout": options.batch_timeout_seconds,
        "versions": {
            name: importlib.metadata.version(name)
            for name in ["docling", "docling-core", "torch", "transformers"]
        },
    }


def make_converter(settings):
    """Use an explicit model spec; pinned Docling has no built-in V2 preset."""
    from packaging.version import Version

    if Version(importlib.metadata.version("transformers")) < Version("5.23.0"):
        raise RuntimeError("GRANITE_RUNTIME_TOO_OLD: install the granite extra")
    import torch
    from docling.datamodel.accelerator_options import AcceleratorDevice, AcceleratorOptions
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import VlmConvertOptions, VlmPipelineOptions
    from docling.datamodel.pipeline_options_vlm_model import ResponseFormat
    from docling.datamodel.stage_model_specs import EngineModelConfig, VlmModelSpec
    from docling.datamodel.vlm_engine_options import TransformersVlmEngineOptions
    from docling.document_converter import DocumentConverter, PdfFormatOption
    from docling.models.inference_engines.vlm.base import VlmEngineType
    from docling.pipeline.vlm_pipeline import VlmPipeline

    if settings["device"] == "cuda" and not torch.cuda.is_available():
        raise RuntimeError("GRANITE_CUDA_UNAVAILABLE: CUDA was requested, but no GPU is visible")
    device = AcceleratorDevice(settings["device"])
    torch.set_num_threads(settings["threads"])
    extra = {"skip_special_tokens": False, "do_sample": False}
    if settings["repo_id"] == MODELS["500m"]:
        extra["extra_processor_kwargs"] = {"fine_route": settings["fine_route"]}
    spec = VlmModelSpec(
        name="Granite Docling V2 (local experimental)",
        default_repo_id=settings["repo_id"],
        prompt="<doclang>",
        response_format=ResponseFormat.DOCLANG,
        stop_strings=["</doclang>"],
        temperature=0.0,
        max_new_tokens=settings["max_new_tokens"],
        extra_generation_config=extra,
        engine_overrides={
            VlmEngineType.TRANSFORMERS: EngineModelConfig(
                extra_config={"transformers_model_type": "automodel-imagetexttotext"}
            )
        },
    )
    engine = TransformersVlmEngineOptions(
        device=device,
        load_in_8bit=False,
        trust_remote_code=False,
        torch_dtype="float32" if device == AcceleratorDevice.CPU else "bfloat16",
        compile_model=False,
    )
    pipeline = VlmPipelineOptions(
        artifacts_path=Path(settings["artifacts_path"]),
        enable_remote_services=False,
        allow_external_plugins=False,
        accelerator_options=AcceleratorOptions(device=device, num_threads=settings["threads"]),
        document_timeout=settings["timeout"],
        vlm_options=VlmConvertOptions(model_spec=spec, engine_options=engine, batch_size=1),
    )
    return DocumentConverter(
        format_options={
            InputFormat.PDF: PdfFormatOption(
                pipeline_cls=VlmPipeline,
                pipeline_options=pipeline,
            )
        }
    )


class GraniteParser:
    def __init__(self, options):
        self.options = options
        self.settings = configuration(options)

    def parse(self, path, pages, output, force=False):
        from .parsing import adapt

        settings_path = output.with_suffix(".granite-config.json")
        settings_path.write_text(
            json.dumps({**self.settings, "expected_pages": len(pages)}, indent=2)
        )
        env = workers.module_environment()
        env.update({"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
        workers.run(
            [
                sys.executable,
                "-m",
                "pdf_extractor.granite_worker",
                str(path),
                str(output),
                str(settings_path),
            ],
            output.with_suffix(".granite.log"),
            self.options.batch_timeout_seconds,
            env,
        )
        data = json.loads(output.read_text())
        return adapt(data, pages)
