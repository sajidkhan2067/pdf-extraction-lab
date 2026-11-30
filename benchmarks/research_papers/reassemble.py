"""Compare assembly changes using identical retained Docling model outputs."""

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

from .run import ROOT, SOURCES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=ROOT / "results/research_papers/baseline")
    parser.add_argument("--output", type=Path, default=ROOT / "results/research_papers/improved")
    args = parser.parse_args()
    records = []
    for source in json.loads(SOURCES.read_text()):
        previous = args.baseline / source["key"]
        if not (previous / "raw/primary_input.json").exists():
            continue
        result = Result.model_validate_json((previous / "raw/primary_input.json").read_text())
        if any(p.engine != "docling" for p in result.pages):
            raise ValueError("Assembly comparison requires successful structured source output")
        started = time.perf_counter()
        extras = [b for b in result.blocks if not b.attributes.get("parser_ref")]
        result.blocks, result.table_fragments = [], []
        result.native_documents = []
        output = args.output / source["key"]
        (output / "raw").mkdir(parents=True, exist_ok=True)
        for path in sorted((previous / "raw").glob("batch_[0-9][0-9][0-9][0-9].json")):
            meta = json.loads(path.with_suffix(".meta.json").read_text())
            blocks, tables = adapt(json.loads(path.read_text()), meta["pages"])
            result.blocks.extend(blocks)
            result.table_fragments.extend(tables)
            retained = output / "raw" / path.name
            if retained.resolve() != path.resolve():
                shutil.copyfile(path, retained)
            native.retain(result, retained, meta["pages"], output)
        result.blocks.extend(extras)
        working = previous / "source.pdf"
        assemble(result, working, Options.model_validate(result.options), True)
        _figures(result, working, output)
        exports.write(result, output)
        records.append(
            {
                "source": source["key"],
                "source_sha256": source["sha256"],
                "pages": len(result.pages),
                "method": "Identical raw model output, new adapter and assembly",
                "wall_seconds": round(time.perf_counter() - started, 3),
            }
        )
        print(source["key"], "assembled", result.title, flush=True)
    (args.output / "execution.json").write_text(json.dumps(records, indent=2) + "\n")


if __name__ == "__main__":
    main()
