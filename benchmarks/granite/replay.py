"""Apply final adapter/citation fixes to identical retained model predictions."""

import argparse
import json
import shutil
import time
from pathlib import Path

from pdf_extractor import exports, native
from pdf_extractor.derivation import assemble
from pdf_extractor.models import Options, Result
from pdf_extractor.parsing import adapt
from pdf_extractor.service import _figures

from .run import CASES, ROOT, evaluate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=Path, default=ROOT / "results/granite_validation/comparison")
    parser.add_argument("--output", type=Path, default=ROOT / "results/granite_validation/final")
    args = parser.parse_args()
    if args.runs.resolve() == args.output.resolve():
        parser.error("Replay must use a separate output directory")
    execution = json.loads((args.runs / "execution.json").read_text())
    cases = {c["id"]: c for c in json.loads(CASES.read_text())}
    report = {
        "scope": "Final projection of identical retained model outputs; no new inference",
        "accuracy_claim": False,
        "runs": [],
    }
    for previous in execution["runs"]:
        if previous["status"] != "completed":
            raise ValueError("Cannot replay a failed/fallback run")
        folder = args.runs / previous["case"] / previous["engine"]
        output = args.output / previous["case"] / previous["engine"]
        shutil.copytree(folder, output, dirs_exist_ok=True)
        result = Result.model_validate_json((folder / "raw/primary_input.json").read_text())
        extras = [b for b in result.blocks if not b.attributes.get("parser_ref")]
        result.blocks, result.table_fragments, result.native_documents = [], [], []
        started = time.perf_counter()
        for path in sorted((output / "raw").glob("batch_[0-9][0-9][0-9][0-9].json")):
            page_map = json.loads(path.with_suffix(".meta.json").read_text())["pages"]
            blocks, tables = adapt(json.loads(path.read_text()), page_map)
            result.blocks.extend(blocks)
            result.table_fragments.extend(tables)
            native.retain(result, path, page_map, output)
        result.blocks.extend(extras)
        assemble(result, output / "source.pdf", Options.model_validate(result.options), True)
        _figures(result, output / "source.pdf", output)
        exports.write(result, output)
        record = {
            "case": previous["case"],
            "engine": previous["engine"],
            "source_sha256": result.sha256,
            "stage": "projection_replay",
            "inference_wall_seconds": previous["wall_seconds"],
            **evaluate(result, output, cases[previous["case"]]),
            "projection_wall_seconds": round(time.perf_counter() - started, 3),
        }
        report["runs"].append(record)
        print(record["case"], record["engine"], "projected", flush=True)
    (args.output / "projection.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
