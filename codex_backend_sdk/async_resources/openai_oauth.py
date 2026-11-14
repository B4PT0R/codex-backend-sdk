"""Generated native-async mirror; edit the synchronous resource and regenerate."""

from __future__ import annotations

from typing import Any, Optional, TYPE_CHECKING

from .._models import CreateEmbeddingResponse, Transcription
from .._utils import (
    _UNSET,
    CodexBackendUnsupportedParameterError,
    _add_given,
    _coerce_file,
    _form_value,
    _is_given,
    _jsonable,
)

if TYPE_CHECKING:
    from .._async_client import AsyncCodexClient


class AsyncEmbeddings:
    """Embeddings resource backed by the Codex OAuth access token."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def create(
        self,
        *,
        input: Any,
        model: str,
        dimensions: Any = _UNSET,
        encoding_format: Any = _UNSET,
        user: Any = _UNSET,
        extra_headers: Optional[dict[str, str]] = None,
        extra_query: Optional[dict[str, Any]] = None,
        extra_body: Any = None,
        timeout: Any = _UNSET,
    ) -> CreateEmbeddingResponse:
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")

        payload = {"input": input, "model": model}
        _add_given(payload, "dimensions", dimensions)
        _add_given(payload, "encoding_format", encoding_format)
        _add_given(payload, "user", user)
        if extra_body:
            payload.update(_jsonable(extra_body))

        data = await self._client._post_openai(
            "/embeddings",
            body=payload,
            headers=extra_headers,
            params=extra_query,
            timeout=timeout,
        )
        return CreateEmbeddingResponse.model_validate(data)


class AsyncAudio:
    """Audio resources matching the official OpenAI SDK surface where available."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client
        self.transcriptions = AsyncAudioTranscriptions(client)


class AsyncAudioTranscriptions:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def create(
        self,
        *,
        file: Any,
        model: str,
        chunking_strategy: Any = _UNSET,
        include: Any = _UNSET,
        keywords: Any = _UNSET,
        known_speaker_names: Any = _UNSET,
        known_speaker_references: Any = _UNSET,
        language: Any = _UNSET,
        languages: Any = _UNSET,
        prompt: Any = _UNSET,
        response_format: Any = _UNSET,
        stream: Any = _UNSET,
        temperature: Any = _UNSET,
        timestamp_granularities: Any = _UNSET,
        extra_headers: Optional[dict[str, str]] = None,
        extra_query: Optional[dict[str, Any]] = None,
        extra_body: Any = None,
        timeout: Any = _UNSET,
    ) -> str | Transcription:
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")

        if _is_given(response_format) and response_format not in {None, "json", "text"}:
            raise CodexBackendUnsupportedParameterError(
                "The ChatGPT transcription backend supports only `json` and `text` response formats."
            )

        unsupported = {
            "chunking_strategy": chunking_strategy,
            "include": include,
            "keywords": keywords,
            "known_speaker_names": known_speaker_names,
            "known_speaker_references": known_speaker_references,
            "stream": stream,
            "languages": languages,
            "timestamp_granularities": timestamp_granularities,
        }
        given_unsupported = [
            name for name, value in unsupported.items()
            if _is_given(value) and value not in {None, False}
        ]
        if given_unsupported:
            raise CodexBackendUnsupportedParameterError(
                "The ChatGPT transcription backend does not support: "
                + ", ".join(sorted(given_unsupported))
            )

        data = {"model": model}
        _add_given(data, "language", language)
        _add_given(data, "prompt", prompt)
        _add_given(data, "response_format", response_format)
        _add_given(data, "temperature", temperature)
        if extra_body:
            data.update(_jsonable(extra_body))

        response = await self._client._post_chatgpt_raw(
            "/transcribe",
            files={"file": _coerce_audio_file(file)},
            data={key: _form_value(value) for key, value in data.items()},
            headers=extra_headers,
            params=extra_query,
            timeout=timeout,
        )
        transcription = Transcription.model_validate(response.json())
        if _is_given(response_format) and response_format == "text":
            return transcription.text
        return transcription


def _coerce_audio_file(file: Any) -> Any:
    coerced = _coerce_file(file)
    if isinstance(coerced, tuple):
        return coerced
    if not hasattr(coerced, "read"):
        return coerced

    position = coerced.tell() if hasattr(coerced, "tell") else None
    header = coerced.read(12)
    if position is not None and hasattr(coerced, "seek"):
        coerced.seek(position)

    detected = _audio_type(header)
    if detected is None:
        return coerced
    extension, mime_type = detected
    name = getattr(coerced, "name", "audio") or "audio"
    stem = str(name).rsplit("/", 1)[-1].rsplit(".", 1)[0] or "audio"
    return (f"{stem}.{extension}", coerced, mime_type)


def _audio_type(header: bytes) -> tuple[str, str] | None:
    if header.startswith(b"RIFF") and header[8:12] == b"WAVE":
        return "wav", "audio/wav"
    if header.startswith(b"ID3") or header[:2] in {b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"}:
        return "mp3", "audio/mpeg"
    if header.startswith(b"OggS"):
        return "ogg", "audio/ogg"
    if header.startswith(b"fLaC"):
        return "flac", "audio/flac"
    if header[4:8] == b"ftyp":
        return "m4a", "audio/mp4"
    return None
