"""Generated native-async mirror; edit the synchronous resource and regenerate."""

from __future__ import annotations

import time
from typing import Any, TYPE_CHECKING

from .._codex_version import codex_client_version
from .._models import Model, SyncPage
from .._utils import _UNSET, CodexBackendUnsupportedParameterError, _is_given

if TYPE_CHECKING:
    from .._async_client import AsyncCodexClient

_CACHE_TTL = 300

class AsyncModels:
    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client
        self._cache: SyncPage | None = None
        self._cache_fetched_at = 0.0

    async def list(
        self,
        *,
        force_refresh: bool = False,
        extra_headers: Any = None,
        extra_query: Any = None,
        extra_body: Any = None,
        timeout: Any = _UNSET,
    ) -> SyncPage:
        if extra_body:
            raise CodexBackendUnsupportedParameterError(
                "The Codex model catalog does not support a GET request body."
            )
        has_request_options = bool(extra_headers or extra_query) or _is_given(timeout)
        if not force_refresh and not has_request_options and self._cache is not None:
            if time.time() - self._cache_fetched_at <= _CACHE_TTL:
                return self._cache

        params = dict(extra_query or {})
        if "client_version" not in params:
            params["client_version"] = codex_client_version()
        response = await self._client._get_raw(
            "/models", params=params, headers=extra_headers, timeout=timeout
        )
        data = response.json()
        models = [_model_from_backend(item) for item in data.get("models", [])]
        models.sort(key=lambda model: getattr(model, "priority", 0))
        page = SyncPage(data=models, etag=response.headers.get("ETag"))
        if not has_request_options:
            self._cache = page
            self._cache_fetched_at = time.time()
        return page

    async def retrieve(
        self,
        model: str,
        *,
        extra_headers: Any = None,
        extra_query: Any = None,
        extra_body: Any = None,
        timeout: Any = _UNSET,
    ) -> Model:
        if not model:
            raise ValueError(f"Expected a non-empty value for `model` but received {model!r}")
        for candidate in await self.list(
            extra_headers=extra_headers,
            extra_query=extra_query,
            extra_body=extra_body,
            timeout=timeout,
        ):
            if candidate.id == model:
                return candidate
        raise LookupError(f"Model not found: {model}")


def _model_from_backend(raw: dict[str, Any]) -> Model:
    return Model(
        id=raw.get("slug", ""),
        created=0,
        owned_by="openai",
        display_name=raw.get("display_name", raw.get("slug", "")),
        description=raw.get("description", ""),
        context_window=raw.get("context_window"),
        supported_in_api=raw.get("supported_in_api", False),
        priority=raw.get("priority", 0),
        supports_reasoning_summaries=raw.get("supports_reasoning_summaries", False),
        support_verbosity=raw.get("support_verbosity", False),
        default_verbosity=raw.get("default_verbosity"),
        default_reasoning_level=raw.get("default_reasoning_level"),
        supported_reasoning_levels=raw.get("supported_reasoning_levels", []),
        auto_compact_token_limit=raw.get("auto_compact_token_limit"),
        prefer_websockets=raw.get("prefer_websockets", False),
        input_modalities=raw.get("input_modalities", []),
        available_in_plans=raw.get("available_in_plans", []),
        base_instructions=raw.get("base_instructions", ""),
        raw=raw,
    )
