import json
from unittest.mock import Mock, AsyncMock
import httpx
import pytest
from codex_backend_sdk import (
    Gateway,
    RegionalBackend,
    AsyncGateway,
    AsyncRegionalBackend,
    engine_timing,
    cloud,
)

CTX = dict(
    session_id="s", current_agent_name="/root", truncation_policy={"bytes": 1024}
)
REPORT = dict(report_id="r", session_id="s", thread_id="t", turn_ids=["1"])
BASE = "https://regional.invalid/backend-api"


@pytest.mark.parametrize(
    "operation",
    "history.list_windows history.list_items history.read_item history.search_contents notes.list_files_by_prefix notes.read_file notes.search_contents notes.append_to_file notes.write_file".split(),
)
def test_memento(operation):
    def handle(req):
        name, action = operation.split(".")
        assert req.url.path == f"/backend-api/codex/alpha/{name}/v2/{action}"
        assert json.loads(req.content)["context"]["session_id"] == "s"
        assert req.headers["x-codex-model-slug"] == "model"
        assert req.headers["x-openai-tool-output-truncation-policy"] == '{"bytes":1024}'
        assert ("x-openai-encrypted-tool-arguments" in req.headers) == (
            action in ("search_contents", "append_to_file", "write_file")
        )
        return httpx.Response(200, json={"encrypted_output": "opaque"})

    with httpx.Client(base_url=BASE, transport=httpx.MockTransport(handle)) as client:
        api = RegionalBackend(client)
        assert api.memento(
            operation, {"context": {}}, harness_model="model", **CTX
        ) == {"encrypted_output": "opaque"}
        with pytest.raises(ValueError):
            api.memento("notes../bad", {}, **CTX)


def test_no_redirect():
    def handle(req):
        assert (
            req.url.path == "/backend-api/wham/feedback/share"
            and json.loads(req.content) == REPORT
        )
        return httpx.Response(307, headers={"location": "https://elsewhere.invalid"})

    with httpx.Client(
        base_url=BASE, follow_redirects=True, transport=httpx.MockTransport(handle)
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            RegionalBackend(client).share_feedback(**REPORT)


@pytest.mark.asyncio
async def test_http():
    def handle(req):
        if "organization" in req.url.path:
            assert req.headers["cache-control"] == "no-store"
        assert "x-openai-encrypted-tool-arguments" not in req.headers
        return httpx.Response(200, json={"path": req.url.path})

    opts = dict(
        base_url="https://gateway.invalid", transport=httpx.MockTransport(handle)
    )
    with httpx.Client(**opts) as client:
        assert Gateway(client).usage()["path"] == "/v1/usage/me"
        assert (
            Gateway(client).organization_messages()["path"]
            == "/v1/organization-messages"
        )
    async with httpx.AsyncClient(**opts) as client:
        assert (await AsyncGateway(client).usage())["path"] == "/v1/usage/me"
        assert (await AsyncGateway(client).organization_messages())[
            "path"
        ] == "/v1/organization-messages"
    async with httpx.AsyncClient(
        base_url=BASE, transport=httpx.MockTransport(handle)
    ) as client:
        api = AsyncRegionalBackend(client)
        await api.share_feedback(**REPORT)
        assert (await api.memento("notes.write_file", {}, code_mode_only=True, **CTX))[
            "path"
        ].endswith("/write_file")


def test_timing():
    path = dict(
        scope="response",
        num_engine_calls=1,
        engine_iapi_total_ms=50,
        sampling_and_stream_total_ms=35,
    )
    event = {"timing_metrics": dict(response_id="a", critical_path=path)}
    assert engine_timing(event, response_id="a") == dict(ttft_ms=15, generation_ms=35)
    assert not engine_timing(event, response_id="b")
    path["num_engine_calls"] = 2
    assert not engine_timing(event, response_id="a")


@pytest.mark.asyncio
async def test_fork():
    pytest.importorskip("google.protobuf")
    channel = Mock()

    def rpc(path, request_serializer, response_deserializer):
        assert path.endswith("ThreadService/Fork")

        def call(body):
            assert (
                request_serializer(body).startswith(
                    b"\x0a\x05other" if body.thread_id == "other" else b"\x0a\x01p"
                )
                and body.config.features.flag.value
            )
            return response_deserializer(b"\x12\x06\x5a\x01p\x72\x01c")

        return call

    channel.unary_unary = rpc
    assert cloud.fork_thread(channel, "p") == "c"
    channel.unary_unary = lambda *a, **kw: AsyncMock(side_effect=rpc(*a, **kw))
    assert await cloud.async_fork_thread(channel, "p", "turn") == "c"
    with pytest.raises(ValueError):
        await cloud.async_fork_thread(channel, "other")


@pytest.mark.asyncio
async def test_cloud_socket():
    for factory in (Mock, AsyncMock):
        socket = factory(subprotocol=cloud.SUBPROTOCOL)
        socket.recv.return_value = '{"id":"cloud-voice-initialize","result":{}}'
        if factory is Mock:
            cloud.initialize_realtime(socket, name="test", version="1")
        else:
            await cloud.async_initialize_realtime(socket, name="test", version="1")
        assert json.loads(socket.send.call_args.args[0]) == {"method": "initialized"}


@pytest.mark.asyncio
async def test_workspace():
    import base64

    payload = {
        "https://api.openai.com/auth": {
            "chatgpt_user_id": "u",
            "chatgpt_account_id": "w",
        }
    }
    token = (
        "fake."
        + base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()
        + ".test"
    )

    def respond(request):
        assert request.url.path == "/backend-api/accounts/switch-workspace-token"
        assert json.loads(request.content) == {"workspace_id": "w"}
        return httpx.Response(200, json={"access_token": token})

    opts = dict(base_url=BASE, transport=httpx.MockTransport(respond))
    with httpx.Client(**opts) as client:
        assert (
            RegionalBackend(client).exchange_workspace_token(
                workspace_id="w", user_id="u"
            )
            == token
        )
    async with httpx.AsyncClient(**opts) as client:
        with pytest.raises(ValueError):
            await AsyncRegionalBackend(client).exchange_workspace_token(
                workspace_id="w", user_id="other"
            )


def test_raw_rpc():
    channel = Mock()
    for method in cloud.THREAD_METHODS:
        cloud.thread_rpc(channel, method, b"wire", timeout=1)
        factory = channel.unary_stream if method == "Attach" else channel.unary_unary
        factory.assert_called_with(
            "/oaiproto.codex_app_server_backend.ThreadService/" + method
        )
        factory.return_value.assert_called_with(b"wire", timeout=1)
    with pytest.raises(ValueError):
        cloud.thread_rpc(channel, "unknown", b"")


def test_thread_upload(tmp_path):
    from codex_backend_sdk.resources.files import Files

    client = Mock()
    client._post_chatgpt.side_effect = RuntimeError("stop before PUT")
    path = tmp_path / "test.txt"
    path.write_text("test")
    with pytest.raises(RuntimeError, match="stop before PUT"):
        Files(client).upload(path, codex_thread_id="t")
    assert client._post_chatgpt.call_args.kwargs["body"]["codex_thread_id"] == "t"
