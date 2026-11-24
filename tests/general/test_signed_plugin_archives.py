"""Apply the upstream Codex signing test vector to the SDK download boundary."""

import base64
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from codex_backend_sdk.resources.chatgpt_plugin_bundles import ChatGPTPluginBundles


@pytest.mark.parametrize("damage", [None, "digest", "signature"])
def test_remote_signed_bundle_is_verified_before_writing(monkeypatch, tmp_path, damage):
    fixture = json.loads(
        (Path(__file__).parent / "fixtures" / "plugin_archive_signing_v1.json").read_text()
    )
    archive = base64.b64decode(fixture["archive_base64"])
    signing = fixture["signing"]
    if damage == "digest":
        signing["sha256"] = "0" * 64
    elif damage == "signature":
        signing["signature"] = base64.b64encode(b"bad signature").decode()

    def get_keys(path, *, headers):
        assert path == "/ps/plugins/signing-keys"
        assert headers == {"OAI-Product-Sku": "codex"}
        return fixture["signing_keys_response"]

    bundles = ChatGPTPluginBundles(
        SimpleNamespace(_get_chatgpt=get_keys),
        SimpleNamespace(retrieve=lambda *args, **kwargs: {
            "release": {"bundle_download_url": "https://example.test/archive", "signing": signing}
        }),
    )
    monkeypatch.setattr(bundles, "_download_bytes", lambda *args, **kwargs: archive)
    output = tmp_path / "plugin.tar.gz"
    kwargs = {"response_format": "file", "output_path": output}
    if damage:
        with pytest.raises(RuntimeError, match=damage):
            bundles.download_plugin("demo", **kwargs)
        assert not output.exists()
    else:
        assert bundles.download_plugin("demo", **kwargs) == output
        assert output.read_bytes() == archive
