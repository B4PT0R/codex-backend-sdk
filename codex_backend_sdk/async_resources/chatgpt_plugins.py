"""Generated native-async mirror; edit the synchronous resource and regenerate."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal
from urllib.parse import quote

if TYPE_CHECKING:
    from .._async_client import AsyncCodexClient


class AsyncChatGPTPlugins:
    def __init__(self, client: AsyncCodexClient) -> None:
        from .chatgpt_plugin_bundles import AsyncChatGPTPluginBundles
        from .chatgpt_plugin_shares import AsyncChatGPTPluginShares

        self._client = client
        self.installation = AsyncChatGPTPluginInstallation(client)
        self.shares = AsyncChatGPTPluginShares(client)
        self.bundles = AsyncChatGPTPluginBundles(client, self)

    async def featured(self, *, platform: Literal["codex", "chat"] = "codex") -> list[str]:
        payload = await self._client._get_chatgpt(
            "/plugins/featured", params={"platform": platform}
        )
        if not isinstance(payload, list) or not all(
            isinstance(item, str) for item in payload
        ):
            raise RuntimeError("Featured plugins returned an invalid plugin-id list.")
        return payload

    async def curated_export(self) -> dict[str, Any]:
        payload = await self._client._get_chatgpt("/plugins/export/curated")
        if (
            not isinstance(payload.get("download_url"), str)
            or not payload["download_url"]
        ):
            raise RuntimeError("Curated plugin export is missing its download URL.")
        return payload

    async def list(
        self,
        *,
        scope: Literal["GLOBAL", "USER", "WORKSPACE"] = "GLOBAL",
        limit: int = 200,
        page_token: str | None = None,
        collection: str | None = None,
    ) -> dict[str, Any]:
        return await self._page(
            "/ps/plugins/list",
            params={
                "scope": _scope(scope),
                "limit": _positive(limit, "limit"),
                **(
                    {}
                    if collection is None
                    else {"collection": _required(collection, "collection")}
                ),
                **(
                    {}
                    if page_token is None
                    else {"pageToken": _required(page_token, "page_token")}
                ),
            },
        )

    async def list_all(
        self,
        *,
        scope: Literal["GLOBAL", "USER", "WORKSPACE"] = "GLOBAL",
        collection: str | None = None,
    ) -> list[dict[str, Any]]:
        return await self._all_pages(
            lambda token: self.list(
                scope=scope, page_token=token, collection=collection
            )
        )

    async def search(
        self,
        query: str,
        *,
        scope: Literal["GLOBAL", "USER", "WORKSPACE"] | None = None,
        limit: int = 16,
        page_token: str | None = None,
    ) -> dict[str, Any]:
        return await self._page(
            "/ps/plugins/search",
            params={
                "q": _required(query, "query"),
                "limit": _positive(limit, "limit"),
                **({} if scope is None else {"scope": _scope(scope)}),
                **(
                    {}
                    if page_token is None
                    else {"pageToken": _required(page_token, "page_token")}
                ),
            },
        )

    async def installed(
        self,
        *,
        scope: Literal["GLOBAL", "USER", "WORKSPACE"] | None = None,
        limit: int = 200,
        page_token: str | None = None,
        include_download_urls: bool = False,
        include_display_assets: bool | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"limit": _positive(limit, "limit")}
        if scope is not None:
            params["scope"] = _scope(scope)
        if page_token is not None:
            params["pageToken"] = _required(page_token, "page_token")
        if include_download_urls:
            params["includeDownloadUrls"] = True
        if include_display_assets is not None:
            params["includeDisplayAssets"] = "true" if include_display_assets else "false"
        return await self._page("/ps/plugins/installed", params=params)

    async def installed_all(
        self,
        *,
        scope: Literal["GLOBAL", "USER", "WORKSPACE"] | None = None,
        include_download_urls: bool = False,
        include_display_assets: bool | None = None,
    ) -> list[dict[str, Any]]:
        return await self._all_pages(
            lambda token: self.installed(
                scope=scope,
                page_token=token,
                include_download_urls=include_download_urls,
                include_display_assets=include_display_assets,
            )
        )

    async def workspace_shared(
        self,
        *,
        limit: int = 200,
        page_token: str | None = None,
    ) -> dict[str, Any]:
        return await self._page(
            "/ps/plugins/workspace/shared",
            params={
                "limit": _positive(limit, "limit"),
                **(
                    {}
                    if page_token is None
                    else {"pageToken": _required(page_token, "page_token")}
                ),
            },
        )

    async def home(self) -> dict[str, Any]:
        """Return the curated plugin home sections used by current Desktop."""
        payload = await self._client._get_chatgpt("/ps/plugins/home", headers=_headers())
        if not isinstance(payload.get("sections"), list):
            raise TypeError("Plugin home response contains invalid sections.")
        return payload

    async def suggested(
        self,
        *,
        scope: Literal["GLOBAL", "USER", "WORKSPACE"] = "GLOBAL",
        include_installed: bool | None = None,
    ) -> dict[str, Any]:
        params = {"scope": _scope(scope)}
        if include_installed is not None:
            params["includeInstalled"] = "true" if include_installed else "false"
        payload = await self._client._get_chatgpt(
            "/ps/plugins/suggested/codex",
            params=params,
            headers=_headers(),
        )
        if not isinstance(payload.get("plugins"), list):
            raise RuntimeError(
                "Suggested plugins response contains an invalid plugin list."
            )
        return payload

    async def retrieve(
        self,
        plugin_id: str,
        *,
        include_download_urls: bool = False,
    ) -> dict[str, Any]:
        payload = await self._client._get_chatgpt(
            f"/ps/plugins/{_path(plugin_id, 'plugin_id')}",
            params=({"includeDownloadUrls": True} if include_download_urls else None),
            headers=_headers(),
        )
        if not isinstance(payload.get("id"), str):
            raise RuntimeError("Plugin detail response is missing its identifier.")
        return payload

    async def skill(self, plugin_id: str, skill_name: str) -> dict[str, Any]:
        expected_id = _required(plugin_id, "plugin_id")
        expected_name = _required(skill_name, "skill_name")
        payload = await self._client._get_chatgpt(
            (
                f"/ps/plugins/{_path(expected_id, 'plugin_id')}/skills/"
                f"{_path(expected_name, 'skill_name')}"
            ),
            headers=_headers(),
        )
        if payload.get("plugin_id") != expected_id:
            raise RuntimeError(
                "Plugin skill response returned an unexpected plugin ID."
            )
        if payload.get("name") != expected_name:
            raise RuntimeError(
                "Plugin skill response returned an unexpected skill name."
            )
        contents = payload.get("skill_md_contents")
        if contents is not None and not isinstance(contents, str):
            raise RuntimeError(
                "Plugin skill response returned invalid Markdown contents."
            )
        return payload

    async def _page(self, path: str, *, params: dict[str, Any]) -> dict[str, Any]:
        payload = await self._client._get_chatgpt(path, params=params, headers=_headers())
        _validate_page(payload)
        return payload

    @staticmethod
    async def _all_pages(fetch: Any) -> list[dict[str, Any]]:
        plugins: list[dict[str, Any]] = []
        token: str | None = None
        seen: set[str] = set()
        while True:
            page = await fetch(token)
            plugins.extend(page["plugins"])
            token_value = page["pagination"].get("next_page_token")
            if token_value is None:
                return plugins
            if not isinstance(token_value, str) or not token_value:
                raise RuntimeError(
                    "Plugin catalog returned an invalid next page token."
                )
            if token_value in seen:
                raise RuntimeError(
                    "Plugin catalog returned a repeated next page token."
                )
            seen.add(token_value)
            token = token_value


class AsyncChatGPTPluginInstallation:
    """Explicit remote-plugin installation mutations."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def install(
        self,
        plugin_id: str,
        *,
        include_apps_needing_auth: bool = True,
    ) -> dict[str, Any]:
        return await self._mutate(
            plugin_id,
            "install",
            expected_enabled=True,
            params={"includeAppsNeedingAuth": include_apps_needing_auth},
        )

    async def uninstall(self, plugin_id: str) -> dict[str, Any]:
        return await self._mutate(plugin_id, "uninstall", expected_enabled=False)

    async def enable(self, plugin_id: str) -> dict[str, Any]:
        return await self._set_enabled(plugin_id, "enable")

    async def disable(self, plugin_id: str) -> dict[str, Any]:
        return await self._set_enabled(plugin_id, "disable")

    async def enable_skill(self, plugin_id: str, skill_name: str) -> dict[str, Any]:
        return await self._set_skill_enabled(plugin_id, skill_name, "enable")

    async def disable_skill(self, plugin_id: str, skill_name: str) -> dict[str, Any]:
        return await self._set_skill_enabled(plugin_id, skill_name, "disable")

    async def _set_enabled(self, plugin_id: str, action: str) -> dict[str, Any]:
        expected_id = _required(plugin_id, "plugin_id")
        payload = await self._client._request_chatgpt(
            "POST",
            f"/ps/plugins/{_path(expected_id, 'plugin_id')}/{action}",
            headers=_headers(),
        ).json()
        if not isinstance(payload, dict):
            raise TypeError("Plugin state mutation returned an invalid response.")
        return payload

    async def _set_skill_enabled(
        self, plugin_id: str, skill_name: str, action: str
    ) -> dict[str, Any]:
        expected_id = _required(plugin_id, "plugin_id")
        expected_name = _required(skill_name, "skill_name")
        payload = await self._client._request_chatgpt(
            "POST",
            (
                f"/ps/plugins/{_path(expected_id, 'plugin_id')}/skills/"
                f"{_path(expected_name, 'skill_name')}/{action}"
            ),
            headers=_headers(),
        ).json()
        if not isinstance(payload, dict):
            raise TypeError("Plugin skill mutation returned an invalid response.")
        return payload

    async def _mutate(
        self,
        plugin_id: str,
        action: str,
        *,
        expected_enabled: bool,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        expected_id = _required(plugin_id, "plugin_id")
        payload = await self._client._request_chatgpt(
            "POST",
            f"/ps/plugins/{_path(expected_id, 'plugin_id')}/{action}",
            params=params,
            headers=_headers(),
        ).json()
        if not isinstance(payload, dict) or payload.get("id") != expected_id:
            raise RuntimeError("Plugin mutation returned an unexpected identifier.")
        if payload.get("enabled") is not expected_enabled:
            raise RuntimeError("Plugin mutation returned an unexpected enabled state.")
        return payload


def _headers() -> dict[str, str]:
    return {"OAI-Product-Sku": "codex"}


def _required(value: str, name: str) -> str:
    if not value:
        raise ValueError(
            f"Expected a non-empty value for `{name}` but received {value!r}"
        )
    return value


def _positive(value: int, name: str) -> int:
    if value < 1:
        raise ValueError(f"Expected `{name}` to be positive.")
    return value


def _scope(value: str) -> str:
    if value not in {"GLOBAL", "USER", "WORKSPACE"}:
        raise ValueError(f"Unsupported plugin scope: {value!r}")
    return value


def _path(value: str, name: str) -> str:
    return quote(_required(value, name), safe="")


def _validate_page(payload: dict[str, Any]) -> None:
    plugins = payload.get("plugins")
    pagination = payload.get("pagination")
    if not isinstance(plugins, list) or not all(
        isinstance(item, dict) for item in plugins
    ):
        raise RuntimeError("Plugin catalog response contains an invalid plugin list.")
    if not isinstance(pagination, dict):
        raise RuntimeError("Plugin catalog response contains invalid pagination.")
