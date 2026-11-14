"""Generated native-async mirror; edit the synchronous resource and regenerate."""

from __future__ import annotations

import asyncio
from io import BytesIO
import json
from pathlib import Path
from typing import Any, AsyncIterator, Literal, TYPE_CHECKING
from urllib.parse import quote

import httpx

from .._models import ChatGPTSpeech
from .._utils import _jsonable
from .chatgpt_apps import AsyncChatGPTApps
from .chatgpt_connectors import AsyncChatGPTConnectors
from .chatgpt_plugins import AsyncChatGPTPlugins
from .chatgpt_writing_blocks import AsyncChatGPTWritingBlocks

if TYPE_CHECKING:
    from .._async_client import AsyncCodexClient


def _required(value: str, name: str) -> str:
    if not value:
        raise ValueError(f"Expected a non-empty value for `{name}` but received {value!r}")
    return value


def _object(value: Any, name: str = "body") -> dict[str, Any]:
    result = _jsonable(value)
    if not isinstance(result, dict):
        raise TypeError(f"Expected `{name}` to serialize to a JSON object.")
    return result


def _params(values: dict[str, Any]) -> dict[str, Any] | None:
    result = {key: value for key, value in values.items() if value is not None}
    return result or None


def _path(value: str, name: str) -> str:
    return quote(_required(value, name), safe="")


class AsyncChatGPTResources:
    """Desktop-observed ChatGPT APIs kept separate from Codex APIs."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self.account = AsyncChatGPTAccount(client)
        self.apps = AsyncChatGPTApps(client)
        self.conversations = AsyncChatGPTConversations(client)
        self.connectors = AsyncChatGPTConnectors(client)
        self.files = AsyncChatGPTFiles(client)
        self.gizmos = AsyncChatGPTGizmos(client)
        self.models = AsyncChatGPTModels(client)
        self.pins = AsyncChatGPTPins(client)
        self.plugins = AsyncChatGPTPlugins(client)
        self.projects = AsyncChatGPTProjects(client)
        self.search = AsyncChatGPTSearch(client)
        self.shares = AsyncChatGPTShares(client)
        self.voice = AsyncChatGPTVoice(client)
        self.writing_blocks = AsyncChatGPTWritingBlocks(client)
        self.sentinel = AsyncChatGPTSentinel(client)


class AsyncChatGPTAccount:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def me(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/me")

    async def settings(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/settings/user")

    async def system_hints(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/system_hints")

    async def memories(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/memories")

    async def user_system_messages(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/user_system_messages")

    async def set_user_setting(self, feature: str, value: Any) -> None:
        await self._client._request_chatgpt(
            "PATCH",
            "/settings/account_user_setting",
            params={"feature": _required(feature, "feature"), "value": value},
        )

    async def set_voice(self, voice_name: str) -> None:
        await self.set_user_setting("voice_name", _required(voice_name, "voice_name"))

    async def set_ultra_effort_enabled(self, enabled: bool) -> None:
        await self.set_user_setting("model_picker_persists_ultra_effort", enabled)

    async def opt_out_of_trusted_contact_prompts(self) -> None:
        await self.set_user_setting("trusted_contacts_opted_out_at", True)


class AsyncChatGPTModels:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/models")

    async def slugs(self) -> dict[str, Any] | None:
        try:
            return await self._client._get_chatgpt("/models/slugs")
        except httpx.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                return None
            raise

    async def config(self, slug: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/models/config", params={"slug": _required(slug, "slug")}
        )

    async def third_party(self) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/tpp/models/", params={"iim": False, "include_icons": False}
        )

    async def system_hints(
        self,
        *,
        mode: str | None = None,
        exclude_logo: bool | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/system_hints",
            params=_params({"mode": mode, "exclude_logo": exclude_logo}),
        )

    async def custom_agent_system_hint(
        self,
        agent_id: str,
        *,
        system_hint: str | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/hermes/agent/{_path(agent_id, 'agent_id')}/system-hint",
            params=_params({"system_hint": system_hint}),
        )


class AsyncChatGPTVoice:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def voices(
        self,
        *,
        spoken_language: str | None = None,
        voice_mode: str | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/settings/voices",
            params=_params({
                "spoken_language": spoken_language,
                "voice_mode": voice_mode,
            }),
        )

    async def dictation_connect_info(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            "/codex/dictation-stream-connect-info", body=_object(body)
        )

    async def synthesize_pronunciation(
        self,
        *,
        text: str,
        pronunciation_language: str,
        speed: float = 1,
        response_format: Literal["speech", "data_uri", "bytes_io", "file"] = "speech",
        output_path: str | Path | None = None,
    ) -> ChatGPTSpeech | str | BytesIO | Path:
        """Synthesize read-aloud audio without writing to disk by default."""
        _required(text, "text")
        _required(pronunciation_language, "pronunciation_language")
        if response_format not in {"speech", "data_uri", "bytes_io", "file"}:
            raise ValueError(f"Unsupported `response_format`: {response_format!r}")
        if response_format == "file" and output_path is None:
            raise ValueError("`output_path` is required when `response_format='file'`.")
        if response_format != "file" and output_path is not None:
            raise ValueError("`output_path` is only valid when `response_format='file'`.")

        speech = ChatGPTSpeech.model_validate(
            await self._client._request_chatgpt(
                "POST",
                "/pronunciation/synthesize",
                params={"format": "mp3"},
                body={
                    "pronunciation_language": pronunciation_language,
                    "speed": speed,
                    "text": text,
                },
            ).json()
        )
        if response_format == "data_uri":
            return speech.data_uri
        if response_format == "bytes_io":
            return speech.to_bytes_io()
        if response_format == "file":
            return speech.write_to_file(output_path)
        return speech


class AsyncChatGPTSentinel:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def prepare(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            "/sentinel/chat-requirements/prepare", body=_object(body)
        )

    async def heartbeat(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt("/sentinel/heartbeat", body=_object(body))


class AsyncChatGPTSearch:
    """Cross-product search kept separate from conversation-title search."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def global_search(
        self,
        query: str,
        *,
        cursor: str | None = None,
        limit: int = 20,
        sources: list[str] | tuple[str, ...] = ("conversation",),
    ) -> dict[str, Any]:
        _required(query, "query")
        if limit < 1:
            raise ValueError("Expected `limit` to be positive.")
        if not sources or not all(isinstance(source, str) and source for source in sources):
            raise ValueError("Expected at least one non-empty search source.")
        return await self._client._get_chatgpt(
            "/global/search",
            params={
                "query": query,
                "limit": limit,
                "sources": list(sources),
                **({} if cursor is None else {"cursor": cursor}),
            },
        )


class AsyncChatGPTConversations:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(
        self,
        *,
        offset: int | None = None,
        limit: int | None = None,
        order: str | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/conversations",
            params=_params({"offset": offset, "limit": limit, "order": order}),
        )

    async def search(self, query: str, **filters: Any) -> dict[str, Any]:
        _required(query, "query")
        return await self._client._get_chatgpt(
            "/conversations/search", params={"query": query, **filters}
        )

    async def batch(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt("/conversations/batch", body=_object(body))

    async def websocket_url(self) -> str:
        payload = await self._client._get_chatgpt("/celsius/ws/user")
        url = payload.get("websocket_url")
        if not isinstance(url, str) or not url:
            raise RuntimeError("Conversation WebSocket response is missing its URL.")
        return url

    async def subagent_thread_turns(
        self,
        conversation_id: str,
        thread_id: str,
        *,
        limit: int = 1,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("Expected `limit` to be positive.")
        return await self._client._get_chatgpt(
            "/flora/subagent/thread/turns",
            params={
                "conversationId": _required(conversation_id, "conversation_id"),
                "threadId": _required(thread_id, "thread_id"),
                "limit": limit,
            },
        )

    async def retrieve(self, conversation_id: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/conversation/{_required(conversation_id, 'conversation_id')}"
        )

    async def update(self, conversation_id: str, body: Any) -> dict[str, Any]:
        return await self._client._patch_chatgpt(
            f"/conversation/{_required(conversation_id, 'conversation_id')}",
            body=_object(body),
        )

    async def delete(self, conversation_id: str) -> None:
        await self._client._delete_chatgpt(
            f"/conversation/id/{_required(conversation_id, 'conversation_id')}"
        )

    async def rename(self, conversation_id: str, title: str) -> dict[str, Any]:
        _required(title, "title")
        return await self._client._post_chatgpt(
            f"/conversation/id/{_required(conversation_id, 'conversation_id')}/rename",
            body={"title": title},
        )

    async def branch(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt("/conversation/new_branch", body=_object(body))

    async def prepare(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt("/f/conversation/prepare", body=_object(body))

    async def create_stream(self, body: Any) -> httpx.Response:
        return await self._client._request_chatgpt(
            "POST",
            "/f/conversation",
            body=_object(body),
            headers={"Accept": "text/event-stream"},
            stream=True,
        )

    async def resume_stream(self, body: Any) -> httpx.Response:
        return await self._client._request_chatgpt(
            "POST",
            "/f/conversation/resume",
            body=_object(body),
            headers={"Accept": "text/event-stream"},
            stream=True,
        )

    async def sidebar_stream(
        self,
        body: Any,
        *,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Start the Desktop sidebar SSE transport with caller-provided integrity headers."""
        return await self._client._request_chatgpt(
            "POST",
            "/sidebar/conversation",
            body=_object(body),
            headers={"Accept": "text/event-stream", **(headers or {})},
            stream=True,
        )

    async def files(self, conversation_id: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/conversations/{_required(conversation_id, 'conversation_id')}/files"
        )

    async def rate(self, conversation_id: str, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            f"/conversation/{_path(conversation_id, 'conversation_id')}/rating",
            body=_object(body),
        )

    async def persist_dil_view_state(
        self,
        conversation_id: str,
        message_id: str,
        body: Any,
    ) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            f"/conversation/{_path(conversation_id, 'conversation_id')}/message/"
            f"{_path(message_id, 'message_id')}/dil/view_state",
            body=_object(body),
        )

    async def refresh_widget(
        self,
        conversation_id: str,
        message_id: str,
        *,
        ref_index: int,
    ) -> dict[str, Any]:
        if ref_index < 0:
            raise ValueError("Expected `ref_index` to be non-negative.")
        return await self._client._post_chatgpt(
            f"/conversation/{_path(conversation_id, 'conversation_id')}/message/"
            f"{_path(message_id, 'message_id')}/genui/refresh_widget",
            body={"ref_index": ref_index},
        )


class AsyncChatGPTPins:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(
        self,
        *,
        item_type: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/pins", params=_params({"item_type": item_type, "limit": limit})
        )

    async def set(self, item_type: str, item_id: str, *, pinned: bool) -> dict[str, Any] | None:
        item_type = _required(item_type, "item_type")
        item_id = _required(item_id, "item_id")
        path = f"/pins/{item_type}/{item_id}"
        if pinned:
            return await self._client._post_chatgpt(path, body={})
        await self._client._delete_chatgpt(path)
        return None


class AsyncChatGPTGizmos:
    """Generic custom-GPT metadata; projects are a specialized gizmo subtype."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def retrieve(self, gizmo_id_or_short_url: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/gizmos/{_path(gizmo_id_or_short_url, 'gizmo_id_or_short_url')}"
        )


class AsyncChatGPTProjects:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(
        self,
        *,
        conversations_per_project: int = 0,
        cursor: str | None = None,
        limit: int = 20,
        owned_only: bool = True,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("Expected `limit` to be positive.")
        return await self._client._get_chatgpt(
            "/gizmos/snorlax/sidebar",
            params={
                "conversations_per_gizmo": conversations_per_project,
                "cursor": cursor,
                "limit": limit,
                "owned_only": owned_only,
            },
        )

    async def list_all(
        self,
        *,
        conversations_per_project: int = 0,
        owned_only: bool = True,
    ) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        cursor: str | None = None
        seen_cursors: set[str] = set()
        while True:
            page = await self.list(
                conversations_per_project=conversations_per_project,
                cursor=cursor,
                owned_only=owned_only,
            )
            page_items = page.get("items")
            if not isinstance(page_items, list) or not all(
                isinstance(item, dict) for item in page_items
            ):
                raise RuntimeError("Projects response contains an invalid item list.")
            items.extend(page_items)
            next_cursor = page.get("cursor")
            if next_cursor is None:
                return items
            if not isinstance(next_cursor, str) or not next_cursor:
                raise RuntimeError("Projects response contains an invalid cursor.")
            if next_cursor in seen_cursors:
                raise RuntimeError("Projects response returned a repeated cursor.")
            seen_cursors.add(next_cursor)
            cursor = next_cursor

    async def retrieve(self, project_id_or_short_url: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/gizmos/{_path(project_id_or_short_url, 'project_id_or_short_url')}"
        )

    async def create(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt("/projects", body=_object(body))

    async def update(self, project_id: str, body: Any) -> dict[str, Any]:
        return await self._client._patch_chatgpt(
            f"/projects/{_path(project_id, 'project_id')}", body=_object(body)
        )

    async def delete(self, project_id: str) -> None:
        await self._client._delete_chatgpt(f"/gizmos/{_path(project_id, 'project_id')}")

    async def conversations(
        self,
        project_id: str,
        *,
        cursor: str | None = None,
        limit: int = 5,
        owned_only: bool = True,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("Expected `limit` to be positive.")
        return await self._client._get_chatgpt(
            f"/gizmos/{_path(project_id, 'project_id')}/conversations",
            params={"cursor": cursor, "limit": limit, "owned_only": owned_only},
        )

    async def connector_scopes(
        self,
        project_id: str,
        *,
        cursor: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("Expected `limit` to be positive.")
        return await self._client._get_chatgpt(
            f"/projects/{_path(project_id, 'project_id')}/connector_scopes",
            params={"cursor": cursor, "limit": limit},
        )

    async def saves(
        self,
        project_id: str,
        *,
        cursor: str | None = None,
        limit: int = 100,
    ) -> dict[str, Any]:
        if limit < 1:
            raise ValueError("Expected `limit` to be positive.")
        return await self._client._get_chatgpt(
            f"/projects/{_path(project_id, 'project_id')}/saves",
            params={"cursor": cursor, "limit": limit},
        )

    async def attach_files(self, project_id: str, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            f"/projects/{_path(project_id, 'project_id')}/files",
            body=_object(body),
        )

    async def delete_file(self, project_id: str, file_id: str) -> None:
        await self._client._delete_chatgpt(
            f"/projects/{_path(project_id, 'project_id')}/files/"
            f"{_path(file_id, 'file_id')}"
        )


class AsyncChatGPTShares:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def create(self, body: Any, *, use_v2: bool = True) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            "/share/v2/create" if use_v2 else "/share/create", body=_object(body)
        )

    async def update(self, shared_conversation_id: str, body: Any) -> dict[str, Any]:
        return await self._client._patch_chatgpt(
            f"/share/{_required(shared_conversation_id, 'shared_conversation_id')}",
            body=_object(body),
        )


class AsyncChatGPTFiles:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def create(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt("/files", body=_object(body))

    async def finalize(self, file_id: str, body: Any | None = None) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            f"/files/{_required(file_id, 'file_id')}/uploaded",
            body={} if body is None else _object(body),
        )

    async def download_link(
        self,
        file_id: str,
        *,
        conversation_id: str | None = None,
        gizmo_id: str | None = None,
        post_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/files/download/{_required(file_id, 'file_id')}",
            params=_params({
                "conversation_id": conversation_id,
                "gizmo_id": gizmo_id,
                "post_id": post_id,
            }),
        )

    async def download(
        self,
        file_id: str,
        *,
        conversation_id: str | None = None,
        gizmo_id: str | None = None,
        post_id: str | None = None,
        response_format: Literal["bytes", "bytes_io", "file", "response"] = "bytes",
        output_path: str | Path | None = None,
    ) -> bytes | BytesIO | Path | Any:
        link = await self.download_link(
            file_id,
            conversation_id=conversation_id,
            gizmo_id=gizmo_id,
            post_id=post_id,
        )
        return await self._download_payload(
            link, response_format=response_format, output_path=output_path
        )

    async def conversation_files(
        self,
        conversation_id: str,
        *,
        cursor: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/conversations/{_required(conversation_id, 'conversation_id')}/files",
            params=_params({"cursor": cursor, "limit": limit}),
        )

    async def attachment_info(
        self,
        conversation_id: str,
        file_id: str,
        *,
        gizmo_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/conversation/{_required(conversation_id, 'conversation_id')}/attachment/"
            f"{_required(file_id, 'file_id')}",
            params=_params({"gizmo_id": gizmo_id}),
        )

    async def attachment_download_link(
        self,
        conversation_id: str,
        file_id: str,
        *,
        gizmo_id: str | None = None,
    ) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/conversation/{_required(conversation_id, 'conversation_id')}/attachment/"
            f"{_required(file_id, 'file_id')}/download",
            params=_params({"gizmo_id": gizmo_id}),
        )

    async def download_attachment(
        self,
        conversation_id: str,
        file_id: str,
        *,
        gizmo_id: str | None = None,
        response_format: Literal["bytes", "bytes_io", "file", "response"] = "bytes",
        output_path: str | Path | None = None,
    ) -> bytes | BytesIO | Path | Any:
        link = await self.attachment_download_link(
            conversation_id, file_id, gizmo_id=gizmo_id
        )
        return await self._download_payload(
            link, response_format=response_format, output_path=output_path
        )

    async def process_upload_events(self, body: Any) -> AsyncIterator[dict[str, Any]]:
        """Yield the NDJSON events emitted while ChatGPT processes an upload."""
        response = await self._client._request_chatgpt(
            "POST",
            "/files/process_upload_stream",
            body=_object(body),
            headers={"Accept": "application/x-ndjson"},
            stream=True,
        )
        try:
            async for line in response.aiter_lines():
                if not line:
                    continue
                event = json.loads(line)
                if not isinstance(event, dict):
                    raise RuntimeError("File processing returned a non-object NDJSON event.")
                yield event
        finally:
            await response.aclose()

    async def list_library_files(self, body: Any | None = None) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            "/files/library", body={} if body is None else _object(body)
        )

    async def list_library_nodes(self, **filters: Any) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/files/library/nodes", params=filters or None
        )

    async def create_library_directory(self, body: Any) -> dict[str, Any]:
        return await self._client._post_chatgpt(
            "/files/library/directories", body=_object(body)
        )

    async def library_directory_path(self, directory_id: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            "/files/library/directories/path",
            params={"directory_id": _required(directory_id, "directory_id")},
        )

    async def update_library_file(self, library_file_id: str, body: Any) -> dict[str, Any]:
        return await self._client._patch_chatgpt(
            f"/files/library/files/{_required(library_file_id, 'library_file_id')}",
            body=_object(body),
        )

    async def delete_library_file(
        self,
        library_file_id: str,
        *,
        file_id: str | None = None,
        file_name: str | None = None,
        soft_delete: bool | None = None,
    ) -> None:
        await self._client._delete_chatgpt(
            f"/files/library/files/{_required(library_file_id, 'library_file_id')}",
            params=_params({
                "file_id": file_id,
                "file_name": file_name,
                "soft_delete": soft_delete,
            }),
        )

    async def library_file_thumbnail(self, library_file_id: str) -> dict[str, Any]:
        return await self._client._get_chatgpt(
            f"/files/library/files/{_required(library_file_id, 'library_file_id')}/thumbnail"
        )

    async def _download_payload(
        self,
        payload: Any,
        *,
        response_format: Literal["bytes", "bytes_io", "file", "response"],
        output_path: str | Path | None,
    ) -> bytes | BytesIO | Path | Any:
        if response_format not in {"bytes", "bytes_io", "file", "response"}:
            raise ValueError(f"Unsupported `response_format`: {response_format!r}")
        if response_format == "file" and output_path is None:
            raise ValueError("`output_path` is required when `response_format='file'`.")
        if response_format != "file" and output_path is not None:
            raise ValueError("`output_path` is only valid when `response_format='file'`.")
        if not isinstance(payload, dict):
            raise RuntimeError("ChatGPT file download response is not an object.")
        url = payload.get("download_url")
        if not isinstance(url, str) or not url.strip():
            raise RuntimeError("ChatGPT file download response is missing `download_url`.")
        response = await self._client._download_chatgpt_link(url)
        if response_format == "response":
            return response
        content = response.content
        if response_format == "bytes_io":
            return BytesIO(content)
        if response_format == "file":
            destination = Path(output_path)
            await asyncio.to_thread(destination.write_bytes, content)
            return destination
        return content
