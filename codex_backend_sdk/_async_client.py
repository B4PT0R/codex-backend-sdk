"""Native asyncio transport client and public async entrypoint."""

from __future__ import annotations

import asyncio
import urllib.parse
from typing import Any, Mapping, Optional

import httpx

from ._async_transport import request_with_retries
from ._client import (
    BASE_URL,
    CHATGPT_BASE_URL,
    OPENAI_BASE_URL,
    ORIGINATOR,
    WHAM_BASE_URL,
)
from ._utils import _UNSET, _is_given
from .storage import TokenStore, clear_tokens, load_tokens, save_tokens, token_needs_refresh


class AsyncCodexClient:
    """Async counterpart to :class:`CodexClient` with native async I/O."""

    def __init__(
        self,
        *,
        store: Optional[TokenStore] = None,
        model: str = "gpt-5.5",
        instructions: Optional[str] = None,
        timeout: float = 120,
        max_retries: int = 2,
        retry_base_delay: float = 0.25,
        default_headers: Optional[Mapping[str, str]] = None,
        default_query: Optional[Mapping[str, object]] = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        from .async_resources.chatgpt import AsyncChatGPTResources
        from .async_resources.codex import AsyncCodexResources
        from .async_resources.files import AsyncFiles
        from .async_resources.images import AsyncImages
        from .async_resources.models import AsyncModels
        from .async_resources.openai_oauth import AsyncAudio, AsyncEmbeddings
        from .async_resources.realtime import AsyncLive, AsyncRealtime
        from .async_resources.responses import AsyncResponses

        self._store = store
        self._auth_revision = 0
        self._timeout = timeout
        self._max_retries = max_retries
        self._retry_base_delay = retry_base_delay
        self._owns_client = http_client is None
        headers = dict(default_headers or {})
        if store is not None:
            headers.update(self._auth_headers())
        self._session = http_client or httpx.AsyncClient(
            headers=headers,
            params=dict(default_query or {}),
            timeout=timeout,
        )
        if http_client is not None:
            self._session.headers.update(headers)
            self._session.params = self._session.params.merge(default_query or {})
        self._external_session = httpx.AsyncClient(timeout=timeout)
        self._closed = False
        self._defaults = {"model": model, "instructions": instructions}
        self.responses = AsyncResponses(self)
        self.models = AsyncModels(self)
        self.realtime = AsyncRealtime(self)
        self.live = AsyncLive(self)
        self.embeddings = AsyncEmbeddings(self)
        self.audio = AsyncAudio(self)
        self.images = AsyncImages(self)
        self.files = AsyncFiles(self)
        self.codex = AsyncCodexResources(self)
        self.chatgpt = AsyncChatGPTResources(self)

    async def close(self) -> None:
        if not self._closed and self._owns_client:
            await self._session.aclose()
        if not self._closed:
            await self._external_session.aclose()
        self._closed = True

    def is_closed(self) -> bool:
        return self._closed

    async def __aenter__(self) -> "AsyncCodexClient":
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    def copy(
        self,
        *,
        timeout: Any = _UNSET,
        max_retries: Any = _UNSET,
        default_headers: Optional[Mapping[str, str]] = None,
        set_default_headers: Optional[Mapping[str, str]] = None,
        default_query: Optional[Mapping[str, object]] = None,
        set_default_query: Optional[Mapping[str, object]] = None,
        **unsupported: Any,
    ) -> "AsyncCodexClient":
        given_unsupported = {
            key: value
            for key, value in unsupported.items()
            if value is not None and _is_given(value)
        }
        if given_unsupported:
            raise NotImplementedError(
                "Codex OAuth cannot override these OpenAI client options: "
                + ", ".join(sorted(given_unsupported))
            )
        headers = dict(self._session.headers)
        headers.update(default_headers or {})
        if set_default_headers is not None:
            headers = dict(set_default_headers)
        query = dict(self._session.params)
        query.update(default_query or {})
        if set_default_query is not None:
            query = dict(set_default_query)
        return type(self)(
            store=self._store,
            model=self._defaults["model"],
            instructions=self._defaults["instructions"],
            timeout=self._timeout if not _is_given(timeout) else timeout,
            max_retries=self._max_retries if not _is_given(max_retries) else max_retries,
            retry_base_delay=self._retry_base_delay,
            default_headers=headers,
            default_query=query,
        )

    with_options = copy

    async def authenticate(
        self,
        *,
        interactive: bool = True,
        force: bool = False,
    ) -> "AsyncCodexClient":
        from .async_oauth import obtain_api_key, refresh_access_token, run_oauth_flow

        async def refresh(store: TokenStore) -> Optional[TokenStore]:
            try:
                data = await refresh_access_token(store.refresh_token)
                id_token = data.get("id_token", store.id_token_raw)
                api_key = store.openai_api_key
                if not api_key and data.get("id_token"):
                    try:
                        api_key = await obtain_api_key(id_token)
                    except Exception:
                        pass
                refreshed = TokenStore.from_exchange(
                    access_token=data.get("access_token", store.access_token),
                    refresh_token=data.get("refresh_token", store.refresh_token),
                    id_token=id_token,
                    openai_api_key=api_key,
                )
                await asyncio.to_thread(save_tokens, refreshed)
                return refreshed
            except Exception:
                return None

        if force and not interactive:
            raise ValueError("Forced authentication requires interactive=True.")
        store = None if force else await asyncio.to_thread(load_tokens)
        if store is not None:
            if (token_needs_refresh(store) or not store.openai_api_key) and store.refresh_token:
                store = await refresh(store) or store
            if not token_needs_refresh(store) or await self._probe_auth(store):
                self._set_store(store)
                return self
        if not interactive:
            raise RuntimeError("No usable stored Codex credentials; interactive login required.")
        self._set_store(await run_oauth_flow())
        return self

    async def authenticate_device_code(
        self,
        *,
        on_code: Any = None,
        persist: bool = True,
        timeout: float = 15 * 60,
        allowed_workspace_ids: list[str] | tuple[str, ...] | None = None,
    ) -> "AsyncCodexClient":
        from .async_oauth import complete_device_code_login, request_device_code

        device_code = await request_device_code()
        if on_code is None:
            print(
                "Open this URL and enter the one-time code (only continue if you "
                "started this login):\n"
                f"  {device_code.verification_url}\n  {device_code.user_code}"
            )
        else:
            result = on_code(device_code)
            if hasattr(result, "__await__"):
                await result
        store = await complete_device_code_login(
            device_code,
            timeout=timeout,
            persist=persist,
            allowed_workspace_ids=allowed_workspace_ids,
        )
        self._set_store(store)
        return self

    @property
    def authenticated(self) -> bool:
        return bool(self._store and self._store.account_id)

    def account_info(self) -> dict[str, Any]:
        store = self._store
        return {
            "authenticated": bool(store and store.account_id),
            "account_id": store.account_id if store else None,
            "email": store.email if store else None,
            "plan_type": store.plan_type if store else None,
        }

    async def logout(self) -> bool:
        cleared = await asyncio.to_thread(clear_tokens)
        self._store = None
        self._auth_revision += 1
        self._session.headers.pop("Authorization", None)
        self._session.headers.pop("ChatGPT-Account-ID", None)
        return cleared

    async def revoke(self) -> bool:
        from .async_oauth import revoke_oauth_token

        self._ensure_auth()
        assert self._store is not None
        if self._store.refresh_token:
            await revoke_oauth_token(
                self._store.refresh_token, token_type_hint="refresh_token"
            )
        elif self._store.access_token:
            await revoke_oauth_token(
                self._store.access_token, token_type_hint="access_token"
            )
        else:
            raise RuntimeError("Current OAuth credentials contain no revocable token.")
        return await self.logout()

    def _set_store(self, store: TokenStore) -> None:
        self._auth_revision += 1
        self._store = store
        self._session.headers.update(self._auth_headers())

    def _ensure_auth(self) -> None:
        if self._store is None or not self._store.account_id:
            raise RuntimeError("Not authenticated. Call authenticate() first.")

    def _auth_headers(self) -> dict[str, str]:
        if self._store is None:
            return {}
        headers = {
            "Authorization": f"Bearer {self._store.access_token}",
            "originator": ORIGINATOR,
            "OpenAI-Beta": "responses=experimental",
        }
        if self._store.account_id:
            headers["ChatGPT-Account-ID"] = self._store.account_id
        return headers

    async def _probe_auth(self, store: TokenStore) -> bool:
        try:
            response = await self._session.get(
                f"{WHAM_BASE_URL}/wham/usage",
                headers={
                    "Authorization": f"Bearer {store.access_token}",
                    "originator": ORIGINATOR,
                    **({"ChatGPT-Account-ID": store.account_id} if store.account_id else {}),
                },
                timeout=15,
            )
            return response.is_success
        except httpx.HTTPError:
            return False

    async def _get(self, path: str, *, params=None) -> dict[str, Any]:
        return (await self._get_raw(path, params=params)).json()

    async def _get_raw(self, path: str, *, params=None, headers=None, timeout: Any = _UNSET):
        self._ensure_auth()
        return await self._request_with_retries(
            "GET", f"{BASE_URL}{path}", params=params, headers=headers,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _post(
        self, path: str, *, body: dict[str, Any], stream: bool = False,
        headers=None, params=None, timeout: Any = _UNSET,
    ) -> httpx.Response:
        self._ensure_auth()
        return await self._request_with_retries(
            "POST", f"{BASE_URL}{path}", json=body,
            headers={**({"Accept": "text/event-stream"} if stream else {}), **(headers or {})} or None,
            params=params, stream=stream,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _post_raw(
        self, path: str, *, body=None, content=None, files=None, data=None,
        headers=None, params=None, timeout: Any = _UNSET,
    ) -> httpx.Response:
        self._ensure_auth()
        return await self._request_with_retries(
            "POST", f"{BASE_URL}{path}",
            json=body if files is None and data is None and content is None else None,
            content=content, data=data, files=files, headers=headers, params=params,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _patch(self, path: str, *, body: dict[str, Any]) -> dict[str, Any]:
        return (await self._request_with_retries(
            "PATCH", f"{BASE_URL}{path}", json=body, timeout=self._timeout,
        )).json()

    async def _delete(self, path: str) -> None:
        await self._request_with_retries("DELETE", f"{BASE_URL}{path}", timeout=self._timeout)

    def _openai_headers(self, extra=None) -> dict[str, str]:
        self._ensure_auth()
        assert self._store is not None
        return {"Authorization": f"Bearer {self._store.access_token}", **(extra or {})}

    async def _post_openai(self, path: str, *, body=None, headers=None, params=None, timeout: Any = _UNSET):
        return (await self._request_with_retries(
            "POST", f"{OPENAI_BASE_URL}{path}", json=body,
            headers=self._openai_headers(headers), params=params,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )).json()

    async def _post_openai_raw(
        self, path: str, *, body=None, files=None, data=None, headers=None,
        params=None, timeout: Any = _UNSET, stream: bool = False,
    ) -> httpx.Response:
        return await self._request_with_retries(
            "POST", f"{OPENAI_BASE_URL}{path}",
            json=body if files is None and data is None else None,
            data=data, files=files, headers=self._openai_headers(headers), params=params,
            stream=stream, timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _get_wham(self, path: str, *, params=None):
        return (await self._request_with_retries(
            "GET", f"{WHAM_BASE_URL}{path}", params=params, timeout=30,
        )).json()

    async def _post_wham(
        self, path: str, *, body: dict[str, Any], headers=None,
        use_oauth_headers: bool = True, timeout: Any = _UNSET,
    ):
        return (await self._request_with_retries(
            "POST", f"{WHAM_BASE_URL}{path}", json=body, headers=headers,
            timeout=self._timeout if not _is_given(timeout) else timeout,
            _use_session=use_oauth_headers,
        )).json()

    async def _patch_wham(self, path: str, *, body: dict[str, Any], timeout: Any = _UNSET):
        return (await self._request_with_retries(
            "PATCH", f"{WHAM_BASE_URL}{path}", json=body,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )).json()

    async def _delete_wham(self, path: str, *, params=None, timeout: Any = _UNSET) -> None:
        await self._request_with_retries(
            "DELETE", f"{WHAM_BASE_URL}{path}", params=params,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _get_chatgpt(self, path: str, *, params=None, headers=None):
        return (await self._request_with_retries(
            "GET", f"{CHATGPT_BASE_URL}{path}", params=params, headers=headers, timeout=30,
        )).json()

    async def _patch_chatgpt(self, path: str, *, body=None, params=None):
        return (await self._request_chatgpt("PATCH", path, body=body, params=params)).json()

    async def _delete_chatgpt(self, path: str, *, params=None) -> None:
        await self._request_chatgpt("DELETE", path, params=params)

    async def _request_chatgpt(
        self, method: str, path: str, *, body=None, params=None, headers=None,
        stream: bool = False, timeout: Any = _UNSET,
    ) -> httpx.Response:
        self._ensure_auth()
        return await self._request_with_retries(
            method, f"{CHATGPT_BASE_URL}{path}", json=body, params=params,
            headers=headers, stream=stream,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _post_chatgpt(self, path: str, *, body: dict[str, Any], timeout: Any = _UNSET):
        return (await self._post_chatgpt_raw(path, body=body, timeout=timeout)).json()

    async def _post_chatgpt_raw(
        self, path: str, *, body=None, files=None, data=None, headers=None,
        params=None, timeout: Any = _UNSET,
    ) -> httpx.Response:
        self._ensure_auth()
        return await self._request_with_retries(
            "POST", f"{CHATGPT_BASE_URL}{path}",
            json=body if files is None and data is None else None,
            files=files, data=data, headers=headers, params=params,
            timeout=self._timeout if not _is_given(timeout) else timeout,
        )

    async def _download_chatgpt_link(self, url: str) -> httpx.Response:
        candidate = url.strip()
        if candidate.startswith("/backend-api/"):
            candidate = f"https://chatgpt.com{candidate}"
        elif candidate.startswith("/__codex-api/"):
            candidate = f"https://chatgpt.com/backend-api/{candidate[len('/__codex-api/') :]}"
        parsed = urllib.parse.urlparse(candidate)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("ChatGPT returned an invalid download URL.")
        return await self._request_with_retries(
            "GET", candidate, timeout=self._timeout,
            _use_session=(parsed.hostname == "chatgpt.com" and parsed.path.startswith("/backend-api/")),
        )

    async def _request_with_retries(self, method: str, url: str, **kwargs: Any) -> httpx.Response:
        use_session = kwargs.pop("_use_session", True)
        client = self._session
        if not use_session:
            return await request_with_retries(
                self._external_session, method, url,
                max_retries=self._max_retries,
                retry_base_delay=self._retry_base_delay,
                **kwargs,
            )
        return await request_with_retries(
            client, method, url,
            max_retries=self._max_retries,
            retry_base_delay=self._retry_base_delay,
            **kwargs,
        )


AsyncOpenAI = AsyncCodexClient
