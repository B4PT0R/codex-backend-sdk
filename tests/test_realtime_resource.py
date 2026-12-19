import json

import pytest
import requests

from codex_backend_sdk import OpenAI, RealtimeCallResponse
from codex_backend_sdk.storage import TokenStore


class FakeResponse:
    content = b"answer-sdp"
    text = "answer-sdp"
    encoding = "utf-8"
    headers = {"Location": "/v1/realtime/calls/calls/rtc_test"}

    def json(self, **kwargs):
        return {"ok": True}

    def iter_content(self, chunk_size=1024):
        yield self.content

    def iter_lines(self):
        yield self.content

    def close(self):
        self.closed = True


class FakeWebSocket:
    def __init__(self, messages=()):
        self.messages = list(messages)
        self.sent = []
        self.closed = False

    def send(self, payload):
        self.sent.append(payload)

    def recv(self):
        return self.messages.pop(0)

    def close(self):
        self.closed = True


class FakeRealtimeClient(OpenAI):
    def __init__(self):
        super().__init__(model="gpt-test")
        self.raw_posts = []
        self._set_store(TokenStore(
            access_token="chatgpt-token",
            refresh_token="refresh-token",
            id_token_raw="id-token",
            account_id="account-id",
        ))

    def _post_raw(self, path, **kwargs):
        self.raw_posts.append((path, kwargs))
        return FakeResponse()


class ErrorRealtimeClient(FakeRealtimeClient):
    error_message = "Unknown parameter: phase"

    def _post_raw(self, path, **kwargs):
        response = requests.Response()
        response.status_code = 400
        response.url = "https://chatgpt.com/backend-api/codex/realtime/calls"
        response.headers["x-request-id"] = "request-123"
        response._content = json.dumps({"error": {"message": self.error_message}}).encode()
        request = requests.Request("POST", response.url).prepare()
        raise requests.HTTPError("400 Client Error", response=response, request=request)


@pytest.mark.parametrize("model", [
    "gpt-live-1-codex", "gpt-live-1-boulder-alpha", "gpt-live-1.1",
    "future-model-not-in-any-local-catalog",
])
def test_realtime_calls_create_v3_forwards_any_model_and_sets_alpha_header(model):
    client = FakeRealtimeClient()

    for _ in range(2):
        client.realtime.calls.create_v3(
            sdp="offer-sdp",
            session={"model": model, "instructions": "Be concise."},
        )

    path, kwargs = client.raw_posts[0]
    assert path == "/realtime/calls"
    assert kwargs["body"]["session"] == {
        "model": model,
        "instructions": "Be concise.",
    }
    assert kwargs["headers"]["openai-alpha"] == "quicksilver=v2"
    assert kwargs["headers"]["session-id"]
    assert kwargs["headers"]["thread-id"]
    assert kwargs["params"] == {"intent": "quicksilver", "architecture": "avas"}
    headers = kwargs["headers"]
    second_headers = client.raw_posts[1][1]["headers"]
    assert second_headers["session-id"] != headers["session-id"]
    assert second_headers["thread-id"] != headers["thread-id"]


def test_live_create_uses_official_shape_over_codex_call_transport():
    client = FakeRealtimeClient()

    response = client.live.create(
        session={
            "model": "gpt-live-1-codex",
            "delegation": {"type": "client"},
        },
        transport={"type": "webrtc", "sdp": "offer-sdp"},
    )

    assert response.session.id == "rtc_test"
    assert response.transport.type == "webrtc"
    assert response.transport.sdp == "answer-sdp"
    path, kwargs = client.raw_posts[0]
    assert path == "/realtime/calls"
    assert kwargs["body"] == {
        "sdp": "offer-sdp",
        "session": {
            "model": "gpt-live-1-codex",
            "delegation": {"type": "client"},
        },
    }


def test_live_create_rejects_non_webrtc_transport():
    client = FakeRealtimeClient()

    with pytest.raises(NotImplementedError, match="WebRTC"):
        client.live.create(
            session={"model": "gpt-live-1-codex"},
            transport={"type": "sip", "sdp": "offer-sdp"},
        )


@pytest.mark.parametrize("model, backend_message", [
    ("gpt-live-1-codex", "Unknown parameter: phase"),
    ("future-model-not-in-any-local-catalog", "Model not found"),
])
def test_realtime_calls_create_v3_exposes_backend_error_detail(model, backend_message):
    client = ErrorRealtimeClient()
    client.error_message = backend_message

    with pytest.raises(requests.HTTPError) as exc_info:
        client.realtime.calls.create_v3(
            sdp="offer-sdp",
            session={"model": model},
        )

    message = str(exc_info.value)
    assert backend_message in message
    assert "request_id=request-123" in message


def test_realtime_calls_create_v3_preserves_explicit_backend_ids():
    client = FakeRealtimeClient()

    client.realtime.calls.create_v3(
        sdp="offer-sdp",
        session={"model": "gpt-live-1-codex"},
        session_id="session-123",
        thread_id="thread-456",
    )

    headers = client.raw_posts[0][1]["headers"]
    assert headers["session-id"] == "session-123"
    assert headers["thread-id"] == "thread-456"


def test_realtime_sideband_connects_with_oauth_and_json_transport(monkeypatch):
    client = FakeRealtimeClient()
    socket = FakeWebSocket([json.dumps({"type": "delegation.created"})])
    captured = {}

    def create_connection(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return socket

    monkeypatch.setattr(
        "codex_backend_sdk.resources.realtime.websocket.create_connection",
        create_connection,
    )

    connection = client.realtime.sideband.connect(
        call_id="rtc_test",
        session_id="session-123",
        timeout=15,
    )
    connection.send({"type": "delegation.context.append", "content": []})

    assert captured["url"] == "wss://api.openai.com/v1/live/rtc_test"
    assert captured["timeout"] == 15
    assert captured["header"] == {
        "Authorization": "Bearer chatgpt-token",
        "ChatGPT-Account-ID": "account-id",
        "openai-alpha": "quicksilver=v2",
        "originator": "codex_cli_rs",
        "x-session-id": "session-123",
    }
    assert connection.recv() == {"type": "delegation.created"}
    assert json.loads(socket.sent[0]) == {
        "type": "delegation.context.append",
        "content": [],
    }
    connection.close()
    assert socket.closed is True


def test_live_sideband_uses_official_context_manager_idiom(monkeypatch):
    client = FakeRealtimeClient()
    socket = FakeWebSocket([json.dumps({"type": "session.started", "session": {}})])
    captured = {}

    def create_connection(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return socket

    monkeypatch.setattr(
        "codex_backend_sdk.resources.realtime.websocket.create_connection",
        create_connection,
    )

    manager = client.live.sideband.connect(
        session_id="rtc_test",
        graceful_close=True,
        extra_query={"trace": "yes"},
        websocket_connection_options={"timeout": 15},
    )
    manager.send({"type": "session.context.append", "content": []})
    with manager as connection:
        event = connection.recv()
        assert event.type == "session.started"
        assert event.session == {}

    assert captured["url"] == "wss://api.openai.com/v1/live/rtc_test?trace=yes"
    assert captured["timeout"] == 15
    assert json.loads(socket.sent[0]) == {
        "type": "session.context.append",
        "content": [],
    }
    assert json.loads(socket.sent[1]) == {"type": "session.close"}
    assert socket.closed is True


def test_realtime_sideband_requires_oauth_store():
    client = FakeRealtimeClient()
    client._store = None

    try:
        client.realtime.sideband.connect(call_id="rtc_test")
    except RuntimeError as exc:
        assert "ChatGPT OAuth" in str(exc)
    else:
        raise AssertionError("Expected unauthenticated sideband to fail")


def test_realtime_calls_create_v3_rejects_non_object_session():
    client = FakeRealtimeClient()

    try:
        client.realtime.calls.create_v3(sdp="offer-sdp", session=["invalid"])
    except TypeError as exc:
        assert str(exc) == "Expected `session` to serialize to a JSON object."
    else:
        raise AssertionError("Expected non-object session to fail")


def test_realtime_call_response_requires_valid_location():
    response = FakeResponse()
    response.headers = {"Location": "/v1/realtime/calls/not-a-call"}

    try:
        RealtimeCallResponse(response).call_id
    except RuntimeError as exc:
        assert "does not contain a valid call id" in str(exc)
    else:
        raise AssertionError("Expected invalid Location to fail")


def test_primary_transcription_socket_uses_oauth_and_closes_on_failure(monkeypatch):
    client = FakeRealtimeClient()
    socket = FakeWebSocket([json.dumps({"type": "session.created"})])
    captured = {}
    def connect(url, **kwargs):
        captured.update(url=url, **kwargs)
        return socket
    monkeypatch.setattr("codex_backend_sdk.resources.realtime.websocket.create_connection", connect)
    with pytest.raises(ValueError, match="consumer"):
        with client.realtime.connect(intent="transcription", timeout=12) as connection:
            assert connection.recv() == {"type": "session.created"}
            connection.send({"type": "input_audio_buffer.commit"})
            raise ValueError("consumer")
    assert captured["url"] == "wss://api.openai.com/v1/realtime?intent=transcription"
    assert captured["header"]["Authorization"] == "Bearer chatgpt-token"
    assert captured["header"]["ChatGPT-Account-ID"] == "account-id"
    assert captured["header"]["x-session-id"]
    assert captured["timeout"] == 12
    assert captured["redirect_limit"] == 0
    assert json.loads(socket.sent[0]) == {"type": "input_audio_buffer.commit"}
    assert socket.closed


def test_primary_socket_rejects_other_intents_and_missing_oauth():
    client = FakeRealtimeClient()
    with pytest.raises(NotImplementedError):
        with client.realtime.connect(intent="realtime"):
            pass
    client._store = None
    with pytest.raises(RuntimeError, match="ChatGPT OAuth"):
        with client.realtime.connect(intent="transcription"):
            pass


def test_live_forwards_initial_av_offer_intact():
    client = FakeRealtimeClient()
    sdp = ("v=0\r\nm=audio 9 UDP/TLS/RTP/SAVPF 111\r\n"
           "m=video 9 UDP/TLS/RTP/SAVPF 108\r\na=rtpmap:108 H264/90000\r\na=sendonly\r\n")
    session = {"model": "gpt-live-1.2"}
    client.live.create(session=session, transport={"type": "webrtc", "sdp": sdp})
    assert client.raw_posts[0][1]["body"] == {"session": session, "sdp": sdp}
