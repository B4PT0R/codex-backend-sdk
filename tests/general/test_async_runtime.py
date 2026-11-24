from __future__ import annotations

import asyncio
import importlib
import inspect
import json
import subprocess
import sys
from pathlib import Path

import httpx
import pytest
from websockets.datastructures import Headers

from codex_backend_sdk import AsyncOpenAI, OpenAI, TokenStore
from pydantic import BaseModel
from codex_backend_sdk._async_streaming import AsyncResponseEventStream
from codex_backend_sdk._async_transport import request_with_retries
from codex_backend_sdk.async_resources.responses_websocket import (
    AsyncResponsesWebSocketConnection,
)


def credentials() -> TokenStore:
    return TokenStore(
        access_token="access-token",
        refresh_token="refresh-token",
        id_token_raw="id-token",
        account_id="account-1",
    )


def test_async_resource_methods_preserve_sync_parameter_contracts():
    modules = (
        "chatgpt",
        "chatgpt_apps",
        "chatgpt_connectors",
        "chatgpt_plugin_bundles",
        "chatgpt_plugin_shares",
        "chatgpt_plugins",
        "chatgpt_writing_blocks",
        "codex",
        "codex_web_search",
        "files",
        "images",
        "models",
        "openai_oauth",
        "realtime",
        "remote_control",
        "responses",
        "worktree_snapshots",
    )
    for module_name in modules:
        sync_module = importlib.import_module(
            f"codex_backend_sdk.resources.{module_name}"
        )
        async_module = importlib.import_module(
            f"codex_backend_sdk.async_resources.{module_name}"
        )
        for class_name, sync_class in inspect.getmembers(sync_module, inspect.isclass):
            async_class = getattr(async_module, f"Async{class_name}", None)
            if async_class is None:
                continue
            for method_name, sync_method in inspect.getmembers(
                sync_class, inspect.isfunction
            ):
                if method_name.startswith("_"):
                    continue
                async_method = getattr(async_class, method_name, None)
                assert async_method is not None, (
                    f"Async{class_name}.{method_name} is missing"
                )
                assert list(inspect.signature(async_method).parameters) == list(
                    inspect.signature(sync_method).parameters
                )


@pytest.mark.asyncio
async def test_async_client_exposes_the_complete_top_level_resource_surface():
    sync_client = OpenAI()
    async_client = AsyncOpenAI()
    try:
        resources = {
            "responses",
            "models",
            "realtime",
            "live",
            "embeddings",
            "audio",
            "images",
            "files",
            "codex",
            "chatgpt",
        }
        assert all(hasattr(sync_client, name) for name in resources)
        assert all(hasattr(async_client, name) for name in resources)
        assert inspect.iscoroutinefunction(async_client.responses.create)
        assert inspect.iscoroutinefunction(async_client.codex.usage)
        assert inspect.iscoroutinefunction(async_client.chatgpt.account.me)
        assert inspect.iscoroutinefunction(async_client.realtime.calls.create_v3)
        manager = async_client.live.sideband.connect(session_id="session-1")
        assert hasattr(manager, "__aenter__")
    finally:
        sync_client.close()
        await async_client.close()


@pytest.mark.asyncio
async def test_async_responses_streams_typed_events_over_native_httpx():
    requests: list[httpx.Request] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = (
            'data: {"type":"response.output_text.delta","delta":"hello"}\n\n'
            'data: {"type":"response.completed","response":'
            '{"id":"resp-1","model":"gpt-test"}}\n\n'
        )
        return httpx.Response(200, headers={"content-type": "text/event-stream"}, text=body)

    transport = httpx.MockTransport(handler)
    http_client = httpx.AsyncClient(transport=transport)
    client = AsyncOpenAI(store=credentials(), http_client=http_client)
    try:
        stream = await client.responses.create(input="hello", stream=True)
        events = [event async for event in stream]
        assert [event.type for event in events] == [
            "response.output_text.delta",
            "response.completed",
        ]
        assert events[0].delta == "hello"
        assert requests[0].headers["authorization"] == "Bearer access-token"
        assert requests[0].url.path.endswith("/backend-api/codex/responses")
    finally:
        await client.close()
        await http_client.aclose()


@pytest.mark.asyncio
async def test_async_structured_response_preserves_incomplete_output_and_cache_ttl():
    class Result(BaseModel):
        answer: str

    def handler(request):
        assert json.loads(request.content)["prompt_cache_options"] == {"ttl": "30m"}
        terminal = {
            "type": "response.incomplete",
            "response": {
                "id": "resp-incomplete",
                "incomplete_details": {"reason": "max_output_tokens"},
                "output": [{"type": "message", "content": [
                    {"type": "output_text", "text": '{"answer":'}
                ]}],
                "usage": {"input_tokens": 3, "output_tokens": 2, "total_tokens": 5},
            },
        }
        return httpx.Response(200, text=f"data: {json.dumps(terminal)}\n\n")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        async with AsyncOpenAI(store=credentials(), http_client=http_client) as sdk:
            response = await sdk.responses.parse(
                input="hello", text_format=Result, prompt_cache_options={"ttl": "30m"}
            )
    assert response.status == "incomplete"
    assert response.output_parsed is None
    assert response.output_text == '{"answer":'
    assert response.usage.total_tokens == 5


@pytest.mark.asyncio
async def test_async_retry_uses_non_blocking_backoff_and_reuses_request_payload():
    attempts = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, text="try again")
        assert json.loads(request.content) == {"answer": 42}
        return httpx.Response(200, json={"ok": True})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        response = await request_with_retries(
            client,
            "POST",
            "https://example.test/resource",
            max_retries=1,
            retry_base_delay=0,
            json={"answer": 42},
        )
    assert response.json() == {"ok": True}
    assert attempts == 2


class BlockingStream(httpx.AsyncByteStream):
    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.closed = False

    async def __aiter__(self):
        self.started.set()
        await asyncio.Event().wait()
        yield b"unreachable"

    async def aclose(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_cancelling_sse_iteration_closes_the_response_transport():
    body = BlockingStream()
    request = httpx.Request("POST", "https://example.test/responses")
    response = httpx.Response(200, request=request, stream=body)
    events = AsyncResponseEventStream(response)

    task = asyncio.create_task(events.__anext__())
    await body.started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert body.closed
    assert response.is_closed


class FakeWebSocket:
    def __init__(self, incoming: list[dict[str, object]]) -> None:
        self.incoming = [json.dumps(event) for event in incoming]
        self.sent: list[dict[str, object]] = []
        self.closed = False

    async def send(self, payload: str) -> None:
        self.sent.append(json.loads(payload))

    async def recv(self) -> str:
        return self.incoming.pop(0)

    async def close(self) -> None:
        self.closed = True


@pytest.mark.asyncio
async def test_async_responses_websocket_is_reusable_and_closes_deterministically():
    socket = FakeWebSocket([
        {"type": "response.completed", "response": {"id": "r1"}},
        {"type": "response.completed", "response": {"id": "r2"}},
    ])
    connection = AsyncResponsesWebSocketConnection(socket, url="wss://example.test")

    first = [event async for event in connection.create({"input": "one"})]
    second = [event async for event in connection.create({"input": "two"})]
    assert first[0]["response"]["id"] == "r1"
    assert second[0]["response"]["id"] == "r2"
    assert [payload["type"] for payload in socket.sent] == [
        "response.create",
        "response.create",
    ]
    await connection.close()
    assert socket.closed


def test_async_websocket_accepts_repeated_handshake_headers():
    socket = FakeWebSocket([])
    socket.response = type("Handshake", (), {
        "headers": Headers([
            ("Set-Cookie", "first=1"),
            ("Set-Cookie", "second=2"),
            ("OpenAI-Model", "gpt-test"),
        ])
    })()
    connection = AsyncResponsesWebSocketConnection(socket, url="wss://example.test")
    assert connection.server_model == "gpt-test"


def test_generated_async_resources_are_current():
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "scripts/generate_async_resources.py", "--check"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
