import base64
import io
import json
import shutil
import subprocess
import wave

import pytest

from codex_backend_sdk import VideoReader


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    if not all(shutil.which(x) for x in ("ffmpeg", "ffprobe")):
        pytest.skip("optional FFmpeg tools unavailable")
    root = tmp_path_factory.mktemp("private")
    sources = {key: root / f"{key}.mp4" for key in ("clip", "silent")}
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=red:s=160x120:d=4",
                    "-f", "lavfi", "-i", "sine=duration=4", "-c:v", "mpeg4", str(sources["clip"]),
                    "-an", "-c:v", "mpeg4", str(sources["silent"])], check=True, timeout=15)
    return VideoReader(sources)


ARGS = dict(video_id="clip", start_seconds=1, end_seconds=2.5, modalities=["frames", "audio"], fps=2)


def respond(reader, **kwargs):
    return reader.respond(dict(type="function_call", name="video_read", call_id="call_1",
                               arguments=json.dumps({**ARGS, **kwargs})))


def test_read_interval(reader):
    assert "private" not in json.dumps(reader.tool)
    result = respond(reader, crop=[10, 10, 100, 80], max_side=64)
    assert result["call_id"] == "call_1"
    parts = result["output"]
    assert [p["text"] for p in parts[::2]] == ["Frame at 1.0 s:", "Frame at 1.5 s:",
                                              "Frame at 2.0 s:", "Audio starting at 1.0 s:"]
    assert all(p["image_url"].startswith("data:image/jpeg;base64,") for p in parts[1:6:2])
    with wave.open(io.BytesIO(base64.b64decode(parts[-1]["audio_url"].split(",")[1]))) as wav:
        assert wav.getnframes() / wav.getframerate() == pytest.approx(1.5, abs=0.01)


def test_modalities(reader):
    assert reader.read(**{**ARGS, "modalities": ["audio"]})[-1]["type"] == "input_audio"
    assert respond(reader, modalities=["frames"])["output"][-1]["type"] == "input_image"
    assert "No audio" in respond(reader, video_id="silent", modalities=["audio"])["output"][0]["text"]


@pytest.mark.parametrize("override", [dict(video_id="/etc/passwd"), dict(path="another.mp4"),
                                      dict(start_seconds=3), dict(end_seconds=5), dict(fps=float("nan")),
                                      dict(crop=[100, 0, 100, 80]), dict(fps=12, end_seconds=4)])
def test_invalid_calls_never_decode(reader, monkeypatch, override):
    monkeypatch.setattr("codex_backend_sdk.video._run", lambda *a: pytest.fail("unexpected decode"))
    assert isinstance(respond(reader, **override)["output"], str)
