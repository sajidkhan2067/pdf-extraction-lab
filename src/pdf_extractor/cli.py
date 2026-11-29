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
    extraction.add_argument("--engine", choices=["docling", "native"], default="docling")
    extraction.add_argument("--office-engine", choices=["anydoc", "docling"], default="anydoc")
    extraction.add_argument("--vision-fallback", action="store_true")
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
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", default=8000, type=int)
    server.add_argument("--data-dir", type=Path, default=Path("data"))
    server.add_argument("--strictPort", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command == "extract":
        options = Options(
            engine=args.engine,
            office_engine=args.office_engine,
            vision_fallback=args.vision_fallback,
            vision_max_pages=args.vision_max_pages,
            vision_timeout_seconds=args.vision_timeout,
            pages=[int(x) for x in args.pages.split(",")] if args.pages else None,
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
    else:
        import uvicorn

        from .web import create_app

        uvicorn.run(create_app(args.data_dir), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
