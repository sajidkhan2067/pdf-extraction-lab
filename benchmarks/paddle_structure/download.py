"""Acquire official BOS models directly, without model-hub fallback providers."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tarfile
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

MANIFEST = Path(__file__).with_name("models.json")
BOS_HOST = "paddle-model-ecology.bj.bcebos.com"
BOS_ROOT = f"https://{BOS_HOST}/paddlex/official_inference_model/paddle3.0.0"


class BosOnlyRedirect(urllib.request.HTTPRedirectHandler):
    """Reject redirects to other hosts, including model-hub mirrors."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urllib.parse.urlsplit(newurl)
        if target.scheme != "https" or target.hostname != BOS_HOST:
            raise ValueError(f"Unapproved artifact redirect host: {target.hostname}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def acquire(directory: Path, name: str, expected_sha256: str) -> dict:
    directory.mkdir(parents=True, exist_ok=True)
    record_path = directory / f"{name}.provenance.json"
    if record_path.exists():
        record = json.loads(record_path.read_text())
        if record["archive_sha256"] != expected_sha256:
            raise ValueError(f"Cached release digest mismatch: {name}")
        if all(digest(directory / item["path"]) == item["sha256"] for item in record["files"]):
            print(name, "verified cached BOS assets", flush=True)
            return record
        raise ValueError(f"Cached artifact digest mismatch: {name}")
    archive_path = directory / f"{name}.tar"
    url = f"{BOS_ROOT}/{name}_infer.tar"
    opener = urllib.request.build_opener(BosOnlyRedirect())
    print(name, "downloading from BOS", flush=True)
    with opener.open(url, timeout=60) as response, archive_path.open("wb") as output:
        if urllib.parse.urlsplit(response.url).hostname != BOS_HOST:
            raise ValueError("Unexpected final model host")
        shutil.copyfileobj(response, output, length=1024 * 1024)
    archive_sha256 = digest(archive_path)
    if archive_sha256 != expected_sha256:
        raise ValueError(f"Official archive changed; review the new release before use: {name}")
    with tarfile.open(archive_path) as archive:
        archive.extractall(directory / name, filter="data")
    # Official archives normally contain their files directly, but retain any
    # nested release directory and record the actual inference root explicitly.
    candidates = list((directory / name).rglob("inference.yml"))
    if len(candidates) != 1:
        raise ValueError(f"Expected one inference model root for {name}: {candidates}")
    model_root = candidates[0].parent
    record = {
        "name": name,
        "url": url,
        "downloaded_at": datetime.now(UTC).isoformat(),
        "archive_sha256": archive_sha256,
        "directory": str(model_root.relative_to(directory)),
        "files": [
            {"path": str(p.relative_to(directory)), "sha256": digest(p), "bytes": p.stat().st_size}
            for p in sorted(model_root.rglob("*"))
            if p.is_file()
        ],
    }
    record_path.write_text(json.dumps(record, indent=2) + "\n")
    archive_path.unlink()
    print(name, "ready", flush=True)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3, choices=range(1, 5))
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    names = sorted(set(manifest["models"].values()))
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        records = list(
            pool.map(
                lambda name: acquire(args.models.resolve(), name, manifest["archive_sha256"][name]),
                names,
            )
        )
    (args.models / "bundle.json").write_text(
        json.dumps({**manifest, "artifacts": records}, indent=2)
    )


if __name__ == "__main__":
    main()
