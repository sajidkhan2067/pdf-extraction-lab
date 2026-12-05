"""Command-line entry points for local extraction and the upload interface."""

import argparse
from pathlib import Path

from .models import Options
from .service import extract


def main():
    parser = argparse.ArgumentParser(prog="pdf-lab")
    commands = parser.add_subparsers(dest="command", required=True)
    extraction = commands.add_parser("extract")
    extraction.add_argument("document", type=Path)
    extraction.add_argument("--output", type=Path, default=Path("extracted"))
    extraction.add_argument("--pages")
    extraction.add_argument("--engine", choices=["docling", "granite", "native"], default="docling")
    extraction.add_argument("--granite-model", choices=["500m", "2b"], default="500m")
    extraction.add_argument("--granite-device", choices=["cpu", "cuda"], default="cpu")
    extraction.add_argument("--granite-coarse-route", action="store_true")
    extraction.add_argument("--granite-max-new-tokens", type=int, default=16384)
    extraction.add_argument("--batch-pages", type=int)
    extraction.add_argument("--batch-timeout", type=float)
    extraction.add_argument("--office-engine", choices=["anydoc", "docling"], default="anydoc")
    extraction.add_argument("--vision-fallback", action="store_true")
    extraction.add_argument(
        "--formula-enrichment",
        action="store_true",
        help="Create source-linked, unverified LaTeX formula candidates",
    )
    extraction.add_argument("--vision-max-pages", type=int, default=2)
    extraction.add_argument("--vision-timeout", type=float, default=600)
    review = commands.add_parser("review-visual")
    review.add_argument("output", type=Path)
    review.add_argument("candidate_id")
    review.add_argument("status", choices=["accepted", "rejected", "pending"])
    review.add_argument("--note", default="")
    review.add_argument(
        "--header-rows", type=Path, help="JSON object mapping table IDs to header-row counts"
    )
    retrieval = commands.add_parser("export-retrieval")
    retrieval.add_argument("document_json", type=Path)
    retrieval.add_argument("--output", type=Path, default=Path("retrieval_export"))
    retrieval.add_argument("--source-uri")
    retrieval.add_argument("--source-version-id")
    retrieval.add_argument("--document-title")
    retrieval.add_argument("--max-chars", type=int, default=3000)
    retrieval.add_argument("--metadata-only", action="store_true")
    retrieval.add_argument("--include-unverified-figure-text", action="store_true")
    index_mapping = commands.add_parser("aoss-mapping")
    index_mapping.add_argument("--dimension", type=int, required=True)
    index_mapping.add_argument("--profile", choices=["classic", "nextgen"], required=True)
    index_mapping.add_argument(
        "--space-type", choices=["cosinesimil", "l2", "innerproduct"], default="cosinesimil"
    )
    index_mapping.add_argument("--output", type=Path, default=Path("aoss_mapping.json"))
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", default=8000, type=int)
    server.add_argument("--data-dir", type=Path, default=Path("data"))
    server.add_argument("--strictPort", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command == "extract":
        batch_options = {}
        if args.batch_pages is not None:
            batch_options["batch_pages"] = args.batch_pages
        if args.batch_timeout is not None:
            batch_options["batch_timeout_seconds"] = args.batch_timeout
        options = Options(
            engine=args.engine,
            granite_model=args.granite_model,
            granite_device=args.granite_device,
            granite_fine_route=not args.granite_coarse_route,
            granite_max_new_tokens=args.granite_max_new_tokens,
            office_engine=args.office_engine,
            vision_fallback=args.vision_fallback,
            formula_enrichment=args.formula_enrichment,
            vision_max_pages=args.vision_max_pages,
            vision_timeout_seconds=args.vision_timeout,
            pages=[int(x) for x in args.pages.split(",")] if args.pages else None,
            **batch_options,
        )
        result = extract(
            args.document,
            args.output,
            options,
            lambda message, done, total: print(message, flush=True),
        )
        print(result.summary)
    elif args.command == "review-visual":
        import json

        from .visual_review import decide

        rows = json.loads(args.header_rows.read_text()) if args.header_rows else None
        result = decide(args.output, args.candidate_id, args.status, args.note, rows)
        print(result.summary)
    elif args.command == "export-retrieval":
        import json

        from .citations import registry
        from .exports import atomic
        from .models import Result
        from .retrieval import Config, build, manifest

        result = Result.model_validate_json(args.document_json.read_text())
        config = Config(
            max_chars=args.max_chars,
            document_title=args.document_title,
            source_uri=args.source_uri,
            source_version_id=args.source_version_id,
            metadata_only=args.metadata_only,
            include_unverified_figure_text=args.include_unverified_figure_text,
        )
        records = build(result, config)
        args.output.mkdir(parents=True, exist_ok=True)
        atomic(
            args.output / "retrieval.jsonl",
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records),
        )
        metadata = manifest(result, records)
        atomic(
            args.output / "citations.jsonl",
            "\n".join(json.dumps(c, ensure_ascii=False) for c in registry(records)),
        )
        atomic(args.output / "retrieval_manifest.json", json.dumps(metadata, indent=2))
        print(metadata)
    elif args.command == "aoss-mapping":
        import json

        from .aoss import mapping
        from .exports import atomic

        args.output.parent.mkdir(parents=True, exist_ok=True)
        atomic(
            args.output,
            json.dumps(mapping(args.dimension, args.profile, args.space_type), indent=2),
        )
        print(args.output)
    else:
        import uvicorn

        from .web import create_app

        uvicorn.run(create_app(args.data_dir), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
