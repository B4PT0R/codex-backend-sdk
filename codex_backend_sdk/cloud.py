"""Cloud protocol adapters for caller-authenticated channels and sockets."""

from __future__ import annotations

import json
from functools import lru_cache

FORK = "/oaiproto.codex_app_server_backend.ThreadService/Fork"
SUBPROTOCOL = "codex-app-server"


@lru_cache(maxsize=1)
def _messages():
    from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

    file = descriptor_pb2.FileDescriptorProto(name="fork.proto", syntax="proto2")

    def message(name, *fields):
        msg = file.message_type.add(name=name)
        for number, key, kind in fields:
            field = msg.field.add(number=number, name=key, label=1)
            if isinstance(kind, str):
                field.type, field.type_name = 11, "." + kind
            else:
                field.type = kind

    # The single map entry is encoded as its key/value message.
    message("Flag", (1, "key", 9), (2, "value", 8))
    message("Features", (1, "flag", "Flag"))
    message("Config", (21, "features", "Features"))
    message(
        "ForkRequest",
        (1, "thread_id", 9),
        (2, "last_turn_id", 9),
        (6, "config", "Config"),
    )
    message(
        "Thread",
        (9, "ephemeral", 8),
        (11, "forked_from_id", 9),
        (14, "id", 9),
        (34, "listing_scope", 5),
    )
    message("ForkResponse", (2, "thread", "Thread"))
    types = descriptor_pool.DescriptorPool().Add(file).message_types_by_name
    return tuple(
        message_factory.GetMessageClass(types[name])
        for name in ("ForkRequest", "ForkResponse")
    )


def _fork(channel, thread_id, last_turn_id, options):
    if not thread_id.strip() or (last_turn_id is not None and not last_turn_id.strip()):
        raise ValueError("Expected non-empty thread and turn identifiers")
    request, response = _messages()
    body = request(thread_id=thread_id, last_turn_id=last_turn_id)
    flag = body.config.features.flag
    flag.key, flag.value = "deferred_executor", True
    rpc = channel.unary_unary(
        FORK,
        request_serializer=request.SerializeToString,
        response_deserializer=response.FromString,
    )
    return rpc(body, **options)


def _child(reply, parent):
    child = reply.thread
    if (
        not child.id.strip()
        or child.id == parent
        or child.forked_from_id != parent
        or child.ephemeral
        or (child.HasField("listing_scope") and child.listing_scope != 1)
    ):
        raise ValueError("Ambiguous fork acknowledgement; check state before retrying")
    return child.id


def fork_thread(channel, thread_id: str, last_turn_id=None, **options) -> str:
    return _child(_fork(channel, thread_id, last_turn_id, options), thread_id)


async def async_fork_thread(
    channel, thread_id: str, last_turn_id=None, **options
) -> str:
    return _child(await _fork(channel, thread_id, last_turn_id, options), thread_id)


def _initialize(socket, name, version):
    if socket.subprotocol != SUBPROTOCOL:
        raise ValueError("Cloud WebSocket subprotocol not negotiated")
    return json.dumps(
        {
            "id": "cloud-voice-initialize",
            "method": "initialize",
            "params": {
                "clientInfo": {"name": name, "version": version},
                "capabilities": {"experimentalApi": True},
            },
        }
    )


def _initialized(data):
    reply = json.loads(data)
    if (
        reply.get("id") != "cloud-voice-initialize"
        or "result" not in reply
        or "error" in reply
    ):
        raise ValueError("Cloud initialization failed")
    return '{"method":"initialized"}'


def initialize_realtime(socket, *, name: str, version: str) -> None:
    socket.send(_initialize(socket, name, version))
    socket.send(_initialized(socket.recv()))


async def async_initialize_realtime(socket, *, name: str, version: str) -> None:
    await socket.send(_initialize(socket, name, version))
    await socket.send(_initialized(await socket.recv()))


THREAD_METHODS = frozenset(
    """AddUserMessage ArchiveThread Attach Fork InterruptTurn
ListItems ListThreads ListTurns MoveThreadToSection Prewarm ReadThread Resume
SetThreadName UnarchiveThread UpdateConfig UploadFeedback""".split()
)


def thread_rpc(channel, method: str, payload: bytes, **options):
    """Raw protobuf in/out. Attach returns a stream; aio unary calls are awaitable."""
    if method not in THREAD_METHODS or not isinstance(payload, bytes):
        raise ValueError("Expected a known ThreadService method and protobuf bytes")
    factory = channel.unary_stream if method == "Attach" else channel.unary_unary
    return factory(FORK.rsplit("/", 1)[0] + "/" + method)(payload, **options)
