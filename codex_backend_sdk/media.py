"""Explicit, transport-independent media inputs. No capture, downloads or decoding."""
from __future__ import annotations

import base64
import math
from typing import Any, Iterable, Optional

from ._utils import image_url


def audio_url(url: str, *, sample_rate: Optional[int] = None) -> dict[str, Any]:
    """Build inline Responses audio; raw PCM is mono signed 16-bit little-endian."""
    header, _, data = url.partition(",")
    if not header.startswith("data:audio/") or not header.endswith(";base64") or not data:
        raise ValueError("Expected a base64 audio data URL, not a remote URL")
    if len(url) > 50 * 1024**2 or not url.isascii():
        raise ValueError("Audio data URL must be ASCII and at most 50 MiB")
    part: dict[str, Any] = {"type": "input_audio", "audio_url": url}
    if header.split(";")[0].lower() == "data:audio/pcm":
        if not isinstance(sample_rate, int) or not 8000 <= sample_rate <= 48000:
            raise ValueError("PCM requires an integer sample_rate from 8000 to 48000 Hz")
        part["format"] = {"type": "audio/pcm", "sample_rate": sample_rate}
    elif sample_rate is not None:
        raise ValueError("Only raw PCM takes sample_rate")
    return part


def audio_b64(data: str, media_type: str = "audio/wav", *, sample_rate: Optional[int] = None) -> dict[str, Any]:
    return audio_url(f"data:{media_type};base64,{data}", sample_rate=sample_rate)


def audio_bytes(data: bytes, media_type: str = "audio/wav", *, sample_rate: Optional[int] = None) -> dict[str, Any]:
    return audio_b64(base64.b64encode(data).decode("ascii"), media_type, sample_rate=sample_rate)


def sampled_video(frames: Iterable[tuple[float, str]], *, audio: Optional[dict[str, Any]] = None) -> list[dict[str, Any]]:
    """Expand (seconds, image URL) samples and optional audio starting at t=0."""
    parts: list[dict[str, Any]] = []
    last = -1.0
    for seconds, url in frames:
        if not math.isfinite(seconds) or seconds < 0 or seconds <= last:
            raise ValueError("Frame timestamps must be finite, nonnegative and strictly increasing")
        parts.extend([{"type": "input_text", "text": f"Frame at {seconds} s:"}, image_url(url)])
        last = seconds
    if not parts:
        raise ValueError("At least one video frame is required")
    if audio is not None:
        if audio.get("type") != "input_audio":
            raise ValueError("Expected an input_audio part")
        parts.extend([{"type": "input_text", "text": "Audio starting at 0 s:"}, audio])
    return parts
