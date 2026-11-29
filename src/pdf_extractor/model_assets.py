"""Install pinned model data from official Paddle archives without hub clients."""

from __future__ import annotations

import hashlib
import json
import tarfile
import tempfile
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath

BOS_HOST = "paddle-model-ecology.bj.bcebos.com"
DATA_SUFFIXES = {".json", ".yml", ".yaml", ".safetensors", ".model", ".jinja", ".pdiparams"}


def check_url(url: str) -> None:
    target = urllib.parse.urlsplit(url)
    if target.scheme != "https" or target.hostname != BOS_HOST:
        raise ValueError(f"Unapproved model artifact URL: {target.hostname}")


class BosOnlyRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify(entry: dict, directory: Path) -> dict:
    """Verify every required runtime file; this function never uses the network."""
    if not entry["files"]:
        raise ValueError("A model manifest must list its required files")
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError("A model root must be a regular directory")
    for name, item in entry["files"].items():
        if PurePosixPath(name).name != name or name in {".", ".."} or "\\" in name or ":" in name:
            raise ValueError("Model files must have plain filenames")
        if name != "LICENSE" and PurePosixPath(name).suffix not in DATA_SUFFIXES:
            raise ValueError("Executable or unsupported model data file")
        path = directory / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Missing regular model file: {name}")
        if path.stat().st_size != item["bytes"] or sha256(path) != item["sha256"]:
            raise ValueError(f"Model file digest mismatch: {name}")
    return {"directory": str(directory.resolve()), "verified_files": len(entry["files"])}


def install(entry: dict, parent: Path, *, opener=None) -> dict:
    """Install atomically, copying only individually pinned non-executable files."""
    check_url(entry["url"])
    name = entry["directory"]
    if PurePosixPath(name).name != name or name in {".", ".."} or "\\" in name or ":" in name:
        raise ValueError("A model directory must be a plain name")
    parent.mkdir(parents=True, exist_ok=True)
    destination = parent / name
    if destination.exists():
        return verify(entry, destination)
    client = opener or urllib.request.build_opener(BosOnlyRedirect())
    with tempfile.TemporaryDirectory(prefix="model-assets-", dir=parent) as temporary:
        temporary = Path(temporary)
        archive = temporary / "model.tar"
        total = 0
        with client.open(entry["url"], timeout=60) as response, archive.open("wb") as stream:
            check_url(response.url)
            while chunk := response.read(1024 * 1024):
                total += len(chunk)
                if total > entry["archive_bytes"]:
                    raise ValueError("Model archive exceeds the pinned byte count")
                stream.write(chunk)
        if total != entry["archive_bytes"] or sha256(archive) != entry["archive_sha256"]:
            raise ValueError("Model archive digest mismatch")
        staged = temporary / "assets"
        staged.mkdir()
        with tarfile.open(archive) as package:
            for filename, item in entry["files"].items():
                if (
                    PurePosixPath(filename).name != filename
                    or filename in {".", ".."}
                    or "\\" in filename
                    or ":" in filename
                ):
                    raise ValueError("Model files must have plain filenames")
                if filename != "LICENSE" and PurePosixPath(filename).suffix not in DATA_SUFFIXES:
                    raise ValueError("Executable or unsupported model data file")
                member = package.getmember(item["member"])
                if not member.isfile() or member.size != item["bytes"]:
                    raise ValueError(f"Unexpected model archive member: {filename}")
                source = package.extractfile(member)
                if source is None:
                    raise ValueError(f"Unreadable model archive member: {filename}")
                with source, (staged / filename).open("wb") as output:
                    while chunk := source.read(1024 * 1024):
                        output.write(chunk)
        verify(entry, staged)
        (staged / "pdf_lab_revision.json").write_text(json.dumps(entry, indent=2) + "\n")
        staged.rename(destination)
    return verify(entry, destination)
