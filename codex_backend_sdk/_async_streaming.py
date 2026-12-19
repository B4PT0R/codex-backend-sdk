"""Native async SSE parsing and stream ownership."""

from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from typing import Any, Optional

import httpx

from ._response_headers import ResponseHeaders
from ._models import ResponseStreamEvent
from ._streaming import loads_sse_data


class AsyncResponseEventStream(ResponseHeaders, AsyncIterator[ResponseStreamEvent]):
    """Closeable async Responses event stream."""

    def __init__(
        self,
        response: httpx.Response,
        *,
        on_event: Optional[Callable[[ResponseStreamEvent], Any]] = None,
    ) -> None:
        self.response = response
        self._read_headers(getattr(response, "headers", {}))
        self._on_event = on_event
        self._events = _iter_response_events(response)

    def __aiter__(self) -> "AsyncResponseEventStream":
        return self

    async def __anext__(self) -> ResponseStreamEvent:
        try:
            event = await self._events.__anext__()
        except BaseException:
            await self.aclose()
            raise
        if self._on_event is not None:
            result = self._on_event(event)
            if hasattr(result, "__await__"):
                await result
        return event

    async def aclose(self) -> None:
        await self.response.aclose()

    async def __aenter__(self) -> "AsyncResponseEventStream":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.aclose()


async def _iter_response_events(
    response: httpx.Response,
) -> AsyncIterator[ResponseStreamEvent]:
    event_name: str | None = None
    data_lines: list[str] = []
    async for line in response.aiter_lines():
        if line == "":
            if data_lines:
                payload = loads_sse_data(data_lines)
                if payload is not None:
                    payload.setdefault("type", event_name or "message")
                    yield ResponseStreamEvent.model_validate(payload)
            event_name = None
            data_lines = []
            continue
        if line.startswith("event:"):
            event_name = line[len("event:"):].strip()
        elif line.startswith("data:"):
            data_lines.append(line[len("data:"):].strip())
