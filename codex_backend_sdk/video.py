"""Opt-in video reads for Responses backends without native video_read."""
from __future__ import annotations

import base64
import json
import math
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from .media import audio_bytes, sampled_video


class _Read(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    video_id: str
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(gt=0)
    modalities: list[Literal["frames", "audio"]] = Field(min_length=1, max_length=2)
    fps: float = Field(default=1, ge=0.1, le=12)
    max_side: int = Field(default=768, ge=64, le=1280)
    crop: Optional[list[int]] = Field(default=None, min_length=4, max_length=4,
                                      description="Source pixels [x, y, width, height]")


def _run(*args: str) -> bytes:
    return subprocess.run(args, check=True, timeout=30, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout


class VideoReader:
    """One trusted local MP4/MOV/WebM/MKV per opaque ID. Requires FFmpeg."""

    def __init__(self, sources: Mapping[str, str | Path]):
        if not sources:
            raise ValueError("Register at least one video")
        self._paths = {key: Path(path).resolve(strict=True) for key, path in sources.items()}
        self._metadata = {}
        for key, path in self._paths.items():
            if not path.is_file():
                raise ValueError("Expected a local video file")
            info = json.loads(_run("ffprobe", "-v", "error", "-show_entries",
                                   "format=duration:stream=codec_type,width,height", "-of", "json",
                                   *self._input(key)))
            streams = info["streams"]
            video = next((s for s in streams if s["codec_type"] == "video"), None)
            duration = float(info.get("format", {}).get("duration", 0))
            if not video or not 0 < duration < math.inf:
                raise ValueError("Expected video with known duration")
            self._metadata[key] = dict(width=video["width"], height=video["height"],
                                       duration_seconds=duration,
                                       has_audio=any(s["codec_type"] == "audio" for s in streams))

    def _input(self, key: str) -> list[str]:
        return ["-protocol_whitelist", "file", "-format_whitelist", "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm",
                "-i", str(self._paths[key])]

    @property
    def tool(self) -> dict[str, Any]:
        schema = _Read.model_json_schema()
        schema["properties"]["video_id"]["enum"] = list(self._paths)
        return {"type": "function", "name": "video_read", "strict": False, "parameters": schema,
                "description": "Read up to 30 seconds and 32 frames per call, end exclusive. "
                               "Available clips: " + json.dumps(self._metadata)}

    def read(self, **kwargs: Any) -> list[dict[str, Any]]:
        req = _Read(**kwargs)
        meta = self._metadata.get(req.video_id)
        if meta is None:
            raise ValueError("Unknown video ID")
        start = req.start_seconds
        duration = req.end_seconds - start
        if not 0 < duration <= 30 or req.end_seconds > meta["duration_seconds"]:
            raise ValueError("Choose a positive interval within the clip, at most 30 seconds")
        count = math.ceil(duration * req.fps)
        frames = "frames" in req.modalities
        audio = "audio" in req.modalities
        if frames and count > 32:
            raise ValueError("Reduce fps or time range to at most 32 frames")
        filters = [f"fps={req.fps}:start_time=0:round=up"]
        if req.crop:
            x, y, w, h = req.crop
            if min(x, y) < 0 or min(w, h) < 2 or x+w > meta["width"] or y+h > meta["height"]:
                raise ValueError("Crop outside source dimensions")
            filters.append(f"crop={w}:{h}:{x}:{y}:exact=1")
        side = req.max_side
        filters.append(f"scale='min(iw,{side})':'min(ih,{side})':force_original_aspect_ratio=decrease")
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.6f}", "-t", f"{duration:.6f}",
                   *self._input(req.video_id)]
            if frames:
                cmd.extend(["-map", "0:v:0", "-vf", ",".join(filters), "-frames:v", str(count),
                            "-q:v", "4", str(root / "%03d.jpg")])
            wav = root / "clip.wav"
            if audio and meta["has_audio"]:
                cmd.extend(["-map", "0:a:0", "-ac", "1", "-ar", "24000", "-af", "aresample=async=1:first_pts=0", str(wav)])
            if frames or (audio and meta["has_audio"]):
                _run(*cmd)
            parts = []
            if frames:
                images = sorted(root.glob("*.jpg"))
                if sum(p.stat().st_size for p in images) > 16 * 1024**2:
                    raise ValueError("Reduce frame count or resolution")
                parts = sampled_video((start + i / req.fps, "data:image/jpeg;base64," +
                                       base64.b64encode(p.read_bytes()).decode("ascii"))
                                      for i, p in enumerate(images))
            if audio:
                if wav.exists() and wav.stat().st_size > 80:
                    parts.extend([{"type": "input_text", "text": f"Audio starting at {start} s:"},
                                  audio_bytes(wav.read_bytes())])
                else:
                    parts.append({"type": "input_text", "text": "No audio in this interval."})
            return parts

    def respond(self, call: Mapping[str, Any]) -> dict[str, Any]:
        """Handle one custom function call. The caller owns the conversation loop."""
        if call.get("type") != "function_call" or call.get("name") != "video_read" or not call.get("call_id"):
            raise ValueError("Expected a video_read function call")
        try:
            output = self.read(**json.loads(call["arguments"]))
        except (ValidationError, TypeError, KeyError, json.JSONDecodeError):
            output = "Invalid video_read arguments; check the tool schema."
        except (OSError, subprocess.SubprocessError):
            output = "Video decoding failed."
        except ValueError as exc:
            output = str(exc)
        return {"type": "function_call_output", "call_id": call["call_id"], "output": output}
