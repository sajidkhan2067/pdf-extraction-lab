"""Pinned acquisition must fail closed and never install bundled Python code."""

import hashlib
import io
import tarfile

import pytest

from pdf_extractor.model_assets import install, verify


def package():
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w") as archive:
        for name, content in [
            ("release/config.json", b"{}"),
            ("release/remote.py", b"raise Exception()"),
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    body = output.getvalue()
    entry = {
        "directory": "model",
        "url": "https://paddle-model-ecology.bj.bcebos.com/model.tar",
        "archive_sha256": hashlib.sha256(body).hexdigest(),
        "archive_bytes": len(body),
        "files": {
            "config.json": {
                "member": "release/config.json",
                "sha256": hashlib.sha256(b"{}").hexdigest(),
                "bytes": 2,
            }
        },
    }
    return body, entry


class LocalResponse(io.BytesIO):
    url = "https://paddle-model-ecology.bj.bcebos.com/model.tar"


class LocalOpener:
    def __init__(self, body):
        self.body = body

    def open(self, url, timeout):
        return LocalResponse(self.body)


def test_only_pinned_data_files_are_installed_and_verified_without_network(tmp_path):
    body, entry = package()
    install(entry, tmp_path, opener=LocalOpener(body))
    assert (tmp_path / "model/config.json").read_bytes() == b"{}"
    assert not (tmp_path / "model/remote.py").exists()
    assert verify(entry, tmp_path / "model")["verified_files"] == 1
    # A verified cache must not consult the network opener.
    install(entry, tmp_path, opener=object())


def test_changed_archive_never_publishes_a_partial_model_directory(tmp_path):
    body, entry = package()
    entry["archive_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="archive digest mismatch"):
        install(entry, tmp_path, opener=LocalOpener(body))
    assert not (tmp_path / "model").exists()
    assert not list(tmp_path.glob("model-assets-*"))


def test_changed_cached_data_is_rejected_without_silent_download(tmp_path):
    body, entry = package()
    install(entry, tmp_path, opener=LocalOpener(body))
    (tmp_path / "model/config.json").write_bytes(b"[]")
    with pytest.raises(ValueError, match="file digest mismatch"):
        install(entry, tmp_path, opener=object())


def test_manifest_cannot_enable_python_model_implementation(tmp_path):
    body, entry = package()
    entry["files"]["remote.py"] = {
        "member": "release/remote.py",
        "bytes": len(b"raise Exception()"),
        "sha256": hashlib.sha256(b"raise Exception()").hexdigest(),
    }
    with pytest.raises(ValueError, match="unsupported model data"):
        install(entry, tmp_path, opener=LocalOpener(body))
    assert not (tmp_path / "model").exists()


@pytest.mark.parametrize(
    "url",
    ["https://huggingface.co/model.tar", "http://paddle-model-ecology.bj.bcebos.com/model.tar"],
)
def test_other_hosts_and_insecure_urls_fail_before_network(tmp_path, url):
    _, entry = package()
    entry["url"] = url
    with pytest.raises(ValueError, match="Unapproved model artifact URL"):
        install(entry, tmp_path, opener=object())
