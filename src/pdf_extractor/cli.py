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
    server = commands.add_parser("serve")
    server.add_argument("--host", default="127.0.0.1")
    server.add_argument("--port", default=8000, type=int)
    server.add_argument("--data-dir", type=Path, default=Path("data"))
    server.add_argument("--strictPort", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.command == "extract":
        options = Options(
            engine=args.engine,
            pages=[int(x) for x in args.pages.split(",")] if args.pages else None,
        )
        result = extract(
            args.document,
            args.output,
            options,
            lambda message, done, total: print(message, flush=True),
        )
        print(result.summary)
    else:
        import uvicorn

        from .web import create_app

        uvicorn.run(create_app(args.data_dir), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
