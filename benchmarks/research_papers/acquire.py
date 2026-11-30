"""Acquire exact public PDFs in the research-paper manifest, never substitutes."""

import argparse
import hashlib
import json
import urllib.request

from pypdf import PdfReader

from .run import ROOT, SOURCES

MAX_BYTES = 50 * 1024 * 1024


def verify(path, source):
    if not path.is_file():
        raise ValueError("source PDF is missing")
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != source["sha256"]:
        raise ValueError("source digest differs from the frozen manifest")
    if len(PdfReader(path).pages) != source["pages"]:
        raise ValueError("physical page count differs from the frozen manifest")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", action="append", help="Manifest key; repeat to select")
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    failures = []
    for source in json.loads(SOURCES.read_text()):
        if args.source and source["key"] not in args.source:
            continue
        path = ROOT / source["path"]
        temporary = path.with_suffix(".download")
        try:
            if not path.exists() and not args.verify_only:
                path.parent.mkdir(parents=True, exist_ok=True)
                request = urllib.request.Request(
                    source["url"], headers={"User-Agent": "PDF-Extraction-Lab/research-validation"}
                )
                with urllib.request.urlopen(request, timeout=60) as response:
                    with temporary.open("wb") as destination:
                        total = 0
                        while chunk := response.read(1024 * 1024):
                            total += len(chunk)
                            if total > MAX_BYTES:
                                raise ValueError("download exceeds source size limit")
                            destination.write(chunk)
                verify(temporary, source)
                temporary.replace(path)
            verify(path, source)
            print(source["key"], source["pages"], "pages, digest verified", flush=True)
        except Exception as error:
            failures.append(source["key"])
            print(source["key"], type(error).__name__, str(error), flush=True)
        finally:
            temporary.unlink(missing_ok=True)
    if failures:
        raise SystemExit("Missing or changed public sources: " + ", ".join(failures))


if __name__ == "__main__":
    main()
