import pytest

from codex_backend_sdk import (
    CodexBackendUnsupportedParameterError, OpenAI, audio_b64, audio_bytes, audio_url, sampled_video,
)


def test_encoded_audio():
    url = "data:audio/wav;base64,YQ=="
    assert audio_bytes(b"a") == audio_b64("YQ==") == audio_url(url) == {"type": "input_audio", "audio_url": url}
    with pytest.raises(ValueError):
        audio_url("https://example.com/song.wav")
    with pytest.raises(ValueError):
        audio_bytes(b"a", sample_rate=16000)


def test_pcm():
    part = audio_bytes(b"\0\0", "audio/pcm", sample_rate=24000)
    assert part["format"] == {"type": "audio/pcm", "sample_rate": 24000}
    for rate in (None, 7999, 48001, 16000.5):
        with pytest.raises(ValueError):
            audio_b64("AAA=", "audio/pcm", sample_rate=rate)


@pytest.mark.parametrize("times", [[], [-1], [float("nan")], [1, 0], [1, 1]])
def test_bad_frames(times):
    with pytest.raises(ValueError):
        sampled_video((t, "frame") for t in times)


def test_unsupported_options_fail_before_transport():
    client = OpenAI()
    for method in (client.responses.create, client.responses.parse):
        with pytest.raises(CodexBackendUnsupportedParameterError, match="storage_routing"):
            method(input="test", storage_routing={"type": "test"})
    with pytest.raises(CodexBackendUnsupportedParameterError, match="moderation"):
        client.images.edit(image="test", prompt="test", moderation="low")
