"""Native asyncio HTTP transport helpers."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import httpx

from ._transport import _MAX_ERROR_DETAIL_CHARS, parse_retry_after


class AsyncPathByteStream(httpx.AsyncByteStream):
    """Read a local file without blocking the event loop or buffering it all."""

    def __init__(self, path: str | Path, *, chunk_size: int = 64 * 1024) -> None:
        self._path = Path(path)
        self._chunk_size = chunk_size

    async def __aiter__(self):
        handle = await asyncio.to_thread(self._path.open, "rb")
        try:
            while chunk := await asyncio.to_thread(handle.read, self._chunk_size):
                yield chunk
        finally:
            await asyncio.to_thread(handle.close)


async def raise_for_status_with_detail(response: httpx.Response) -> None:
    """Raise an HTTPStatusError while retaining a bounded backend body."""
    try:
        response.raise_for_status()
    except httpx.HTTPStatusError as error:
        if not response.is_closed and not response.is_stream_consumed:
            await response.aread()
        detail = response.text.strip()
        if not detail:
            raise
        if len(detail) > _MAX_ERROR_DETAIL_CHARS:
            detail = detail[:_MAX_ERROR_DETAIL_CHARS] + "..."
        raise httpx.HTTPStatusError(
            f"{error}. Backend response: {detail}",
            request=error.request,
            response=response,
        ) from error


async def request_with_retries(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    max_retries: int,
    retry_base_delay: float,
    stream: bool = False,
    **kwargs: Any,
) -> httpx.Response:
    """Issue one cancellable HTTP request with async retry backoff."""
    last_error: httpx.TransportError | None = None
    for attempt in range(max_retries + 1):
        response: httpx.Response | None = None
        try:
            request = client.build_request(method, url, **kwargs)
            response = await client.send(request, stream=stream)
            retry = attempt < max_retries and (
                response.status_code == 429 or response.status_code >= 500
            )
            if retry:
                await response.aclose()
                await _sleep_before_retry(
                    response, attempt, retry_base_delay=retry_base_delay
                )
                continue
            await raise_for_status_with_detail(response)
            return response
        except asyncio.CancelledError:
            if response is not None:
                await response.aclose()
            raise
        except httpx.HTTPStatusError:
            if response is not None:
                await response.aclose()
            raise
        except httpx.TransportError as exc:
            last_error = exc
            if response is not None:
                await response.aclose()
            if attempt >= max_retries:
                raise
            await _sleep_before_retry(
                None, attempt, retry_base_delay=retry_base_delay
            )
    if last_error is not None:
        raise last_error
    raise RuntimeError("Request retry loop exhausted")


async def _sleep_before_retry(
    response: httpx.Response | None,
    attempt: int,
    *,
    retry_base_delay: float,
) -> None:
    retry_after = response.headers.get("Retry-After") if response is not None else None
    delay = parse_retry_after(retry_after)
    if delay is None:
        delay = retry_base_delay * (2 ** attempt)
    await asyncio.sleep(delay)
