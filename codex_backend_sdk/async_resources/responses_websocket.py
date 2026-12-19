"""Native async Responses WebSocket transport."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Mapping
import json
from typing import Any

from .._response_headers import ResponseHeaders

from ..resources.responses_websocket import (
    RESPONSES_WEBSOCKET_URL,
    ResponsesWebSocketError,
    _TERMINAL_EVENTS,
    _event_error,
    _check_message_size,
    _max_message_bytes,
)


class AsyncResponsesWebSocketConnection(ResponseHeaders):
    """One sequential, reusable async Responses WebSocket connection."""

    def __init__(self, socket: Any, *, url: str) -> None:
        self._socket = socket
        self.url = url
        self._request_lock = asyncio.Lock()
        self._state_lock = asyncio.Lock()
        self._response_id: str | None = None
        self._interrupt_requested = False
        self._interrupt_pending = False
        self.closed = False
        headers = _handshake_headers(socket)
        self.reasoning_included = "x-reasoning-included" in headers
        self._read_headers(headers)
        self.server_model = headers.get("openai-model")
        self.turn_state = headers.get("x-codex-turn-state")
        self.max_message_bytes = _max_message_bytes(headers)

    async def events(self, request: Mapping[str, Any]) -> AsyncIterator[dict[str, Any]]:
        if self.closed:
            raise RuntimeError("Responses WebSocket connection is closed.")
        if not isinstance(request, Mapping):
            raise TypeError("Expected `request` to be a mapping.")
        payload = dict(request)
        if payload.setdefault("type", "response.create") != "response.create":
            raise ValueError("Responses WebSocket currently supports `response.create` only.")
        try:
            encoded = json.dumps(payload, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise TypeError("Responses WebSocket request is not JSON serializable.") from exc
        _check_message_size(encoded, self.max_message_bytes)
        if self._request_lock.locked():
            raise RuntimeError("Responses WebSocket connection already has an active response.")
        await self._request_lock.acquire()
        finished = False
        try:
            async with self._state_lock:
                self._response_id = None
                self._interrupt_requested = False
                self._interrupt_pending = False
                await self._socket.send(encoded)
            terminal = False
            while True:
                raw = await self._socket.recv()
                if raw in {None, "", b""}:
                    raise RuntimeError(
                        "Responses WebSocket closed before a terminal response event."
                    )
                if isinstance(raw, bytes):
                    raise RuntimeError("Responses WebSocket returned unexpected binary data.")
                try:
                    event = json.loads(raw)
                except (TypeError, json.JSONDecodeError) as exc:
                    raise RuntimeError("Responses WebSocket returned invalid JSON.") from exc
                if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                    raise RuntimeError("Responses WebSocket returned an invalid event envelope.")
                if event["type"] == "error":
                    raise _event_error(event)
                async with self._state_lock:
                    if event["type"] == "response.created":
                        response = event.get("response")
                        response_id = response.get("id") if isinstance(response, dict) else None
                        if isinstance(response_id, str) and response_id:
                            self._response_id = response_id
                    elif event["type"] in {
                        "response.interrupt.accepted", "response.interrupt.failed"
                    }:
                        if (
                            not self._interrupt_pending
                            or event.get("response_id") != self._response_id
                        ):
                            raise RuntimeError(
                                "Unexpected response interruption acknowledgement."
                            )
                        if event["type"] == "response.interrupt.failed":
                            raise RuntimeError("Response interruption was rejected.")
                        self._interrupt_pending = False
                    if event["type"] in _TERMINAL_EVENTS:
                        terminal = True
                        self._interrupt_requested = True
                    done = terminal and not self._interrupt_pending
                    if done:
                        self._response_id = None
                        finished = True
                yield event
                if done:
                    return
        except BaseException:
            if not self.closed:
                await self.close()
            raise
        finally:
            async with self._state_lock:
                self._response_id = None
                if not finished and not self.closed:
                    await self.close()
            self._request_lock.release()

    def create(self, request: Mapping[str, Any]) -> AsyncIterator[dict[str, Any]]:
        return self.events(request)

    async def interrupt(self) -> None:
        async with self._state_lock:
            if self.closed:
                raise RuntimeError("Responses WebSocket connection is closed.")
            if self._response_id is None or self._interrupt_requested:
                raise RuntimeError("No active response is available to interrupt.")
            self._interrupt_requested = True
            self._interrupt_pending = True
            try:
                await self._socket.send(json.dumps({
                    "type": "response.interrupt",
                    "response_id": self._response_id,
                    "mode": "discard_partial_items",
                }, separators=(",", ":")))
            except BaseException:
                await self.close()
                raise

    async def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        await self._socket.close()

    async def __aenter__(self) -> "AsyncResponsesWebSocketConnection":
        return self

    async def __aexit__(self, *args: Any) -> None:
        await self.close()


class AsyncResponsesWebSocket:
    def __init__(self, client) -> None:
        self._client = client

    async def connect(
        self,
        *,
        extra_headers: Mapping[str, str] | None = None,
        timeout: float | None = None,
        websocket_factory: Any = None,
    ) -> AsyncResponsesWebSocketConnection:
        self._client._ensure_auth()
        headers = self._client._auth_headers()
        if extra_headers is not None:
            for name, value in extra_headers.items():
                if not isinstance(name, str) or not name.strip():
                    raise ValueError("Expected WebSocket header names to be non-empty strings.")
                if not isinstance(value, str) or not value:
                    raise ValueError("Expected WebSocket header values to be non-empty strings.")
                headers[name] = value
        if websocket_factory is None:
            from websockets.asyncio.client import connect

            websocket_factory = connect
        socket = await websocket_factory(
            RESPONSES_WEBSOCKET_URL,
            additional_headers=headers,
            open_timeout=self._client._timeout if timeout is None else timeout,
        )
        return AsyncResponsesWebSocketConnection(socket, url=RESPONSES_WEBSOCKET_URL)


def _handshake_headers(socket: Any) -> dict[str, str]:
    response = getattr(socket, "response", None)
    headers = getattr(response, "headers", None)
    if headers is None:
        return {}
    raw_items = getattr(headers, "raw_items", None)
    items = raw_items() if raw_items is not None else headers.items()
    return {str(name).lower(): str(value) for name, value in items}


__all__ = [
    "AsyncResponsesWebSocket",
    "AsyncResponsesWebSocketConnection",
    "ResponsesWebSocketError",
]
