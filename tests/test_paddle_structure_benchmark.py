"""Check that the alternative-source benchmark fails closed on model changes."""

import json
import socket
import urllib.request

import pytest

from benchmarks.paddle_structure.download import BosOnlyRedirect, digest
from benchmarks.paddle_structure.run import install_network_guard, local_model_options


@pytest.mark.parametrize(
    "url", ["https://huggingface.co/model", "http://paddle-model-ecology.bj.bcebos.com/model"]
)
def test_bos_downloader_rejects_other_hosts_and_insecure_redirects(url):
    request = urllib.request.Request("https://paddle-model-ecology.bj.bcebos.com/model")
    with pytest.raises(ValueError, match="Unapproved artifact redirect"):
        BosOnlyRedirect().redirect_request(request, None, 302, "Found", {}, url)


def test_local_model_changes_are_rejected(tmp_path):
    model = tmp_path / "model"
    model.mkdir()
    weights = model / "inference.pdiparams"
    weights.write_bytes(b"model-version-one")
    bundle = {
        "models": {"layout_detection_model_dir": "layout"},
        "artifacts": [
            {
                "name": "layout",
                "directory": "model",
                "files": [{"path": "model/inference.pdiparams", "sha256": digest(weights)}],
            }
        ],
    }
    (tmp_path / "bundle.json").write_text(json.dumps(bundle))
    options, _ = local_model_options(tmp_path)
    assert options == {"layout_detection_model_dir": str(model)}
    weights.write_bytes(b"model-version-two")
    with pytest.raises(ValueError, match="Model file changed"):
        local_model_options(tmp_path)


def test_network_guard_blocks_and_records_tcp_before_connection(monkeypatch):
    # Register restoration before the helper replaces the global socket methods.
    for method in ["connect", "connect_ex", "sendto"]:
        monkeypatch.setattr(socket.socket, method, getattr(socket.socket, method))
    attempts = []
    install_network_guard(attempts)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as client:
        with pytest.raises(OSError, match="network access disabled"):
            client.connect(("127.0.0.1", 9))
    assert attempts == [{"operation": "connect", "address": "('127.0.0.1', 9)"}]
