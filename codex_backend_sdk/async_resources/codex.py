"""Generated native-async mirror; edit the synchronous resource and regenerate."""

from __future__ import annotations

import asyncio
import mimetypes
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .._models import (
    ConsumeRateLimitResetCreditResponse,
    MemorySummarizeResponse,
    RateLimitResetCredits,
)
from .._utils import _jsonable

if TYPE_CHECKING:
    from .._async_client import AsyncCodexClient


class AsyncCodexResources:
    """Codex-only endpoints that do not exist on the official OpenAI API."""

    def __init__(self, client: AsyncCodexClient) -> None:
        from .codex_web_search import AsyncCodexWebSearch
        from .remote_control import AsyncRemoteControl
        from .worktree_snapshots import AsyncCodexWorktreeSnapshots

        self._client = client
        self.accounts = AsyncCodexAccounts(client)
        self.web_search = AsyncCodexWebSearch(client)
        self.usage_details = AsyncCodexUsageDetails(client)
        self.profile = AsyncCodexProfile(client)
        self.memories = AsyncCodexMemories(client)
        self.tasks = AsyncCodexTasks(client)
        self.environments = AsyncCodexEnvironments(client)
        self.repositories = AsyncCodexRepositories(client)
        self.config = AsyncCodexConfig(client)
        self.workspace_messages = AsyncCodexWorkspaceMessages(client)
        self.worktree_snapshots = AsyncCodexWorktreeSnapshots(client)
        self.remote_control = AsyncRemoteControl(client)
        self.rate_limit_reset_credits = AsyncCodexRateLimitResetCredits(client)
        self.user_system_messages = AsyncCodexUserSystemMessages(client)

    async def usage(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/usage")


class AsyncCodexAccounts:
    """Codex account availability and entitlement data."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def check(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/accounts/check")


class AsyncCodexUsageDetails:
    """Desktop-observed Codex usage and credit history."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def daily_token_breakdown(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/usage/daily-token-usage-breakdown")

    async def credit_events(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/usage/credit-usage-events")

    async def threads(self, thread_ids: list[str]) -> dict[str, Any]:
        if not thread_ids or any(not value for value in thread_ids):
            raise ValueError("Expected `thread_ids` to contain non-empty identifiers.")
        return await self._client._post_wham(
            "/wham/usage/thread_usage/query", body={"thread_ids": thread_ids}
        )

    async def workspace_token_usage(
        self,
        *,
        start_date: str,
        end_date: str,
        breakdown_by: str | None = None,
        modes: list[str] | None = None,
    ) -> dict[str, Any]:
        """Return workspace token usage for an inclusive UTC date range."""
        params = self._date_range(start_date, end_date)
        params["group_by"] = "day"
        if breakdown_by is not None:
            params["breakdown_by"] = self._required(breakdown_by, "breakdown_by")
        if modes is not None:
            if not modes or any(not mode for mode in modes):
                raise ValueError("Expected `modes` to contain non-empty values.")
            params["modes"] = modes
        return await self._client._get_wham(
            "/wham/usage/daily-workspace-user-token-usage-breakdown",
            params=params,
        )

    async def workspace_credit_usage(
        self,
        *,
        start_date: str,
        end_date: str,
        breakdown: str,
    ) -> dict[str, Any]:
        """Return Enterprise workspace credit usage grouped by a backend dimension."""
        params = self._date_range(start_date, end_date)
        params["breakdown"] = self._required(breakdown, "breakdown")
        return await self._client._get_wham(
            "/wham/usage/daily-workspace-user-credit-usage",
            params=params,
        )

    async def workspace_usage_counts(
        self, *, start_date: str, end_date: str
    ) -> dict[str, Any]:
        return await self._workspace_analytics(
            "/wham/analytics/daily-workspace-usage-counts",
            start_date=start_date,
            end_date=end_date,
        )

    async def plugin_usage_metrics(
        self,
        *,
        start_date: str,
        end_date: str,
        limit: int = 10,
    ) -> dict[str, Any]:
        return await self._workspace_analytics(
            "/wham/analytics/daily-plugin-usage-metrics",
            start_date=start_date,
            end_date=end_date,
            top_plugin_limit=self._positive(limit, "limit"),
        )

    async def skill_usage_metrics(
        self,
        *,
        start_date: str,
        end_date: str,
        limit: int = 10,
    ) -> dict[str, Any]:
        return await self._workspace_analytics(
            "/wham/analytics/daily-skill-usage-metrics",
            start_date=start_date,
            end_date=end_date,
            top_skill_limit=self._positive(limit, "limit"),
        )

    async def task_usage(self, threads: list[dict[str, Any]]) -> dict[str, Any]:
        """Query usage for up to 100 disjoint task roots and their descendants."""
        payload = _jsonable(threads)
        if not isinstance(payload, list) or not payload or len(payload) > 100:
            raise ValueError("Expected `threads` to contain between 1 and 100 tasks.")
        ids: set[str] = set()
        for thread in payload:
            if not isinstance(thread, dict):
                raise TypeError("Expected every task usage entry to be a JSON object.")
            thread_id = thread.get("thread_id")
            descendants = thread.get("descendant_thread_ids", [])
            if (
                not isinstance(thread_id, str)
                or not thread_id
                or not isinstance(descendants, list)
                or any(not isinstance(value, str) or not value for value in descendants)
            ):
                raise ValueError(
                    "Task usage entries require non-empty thread identifiers."
                )
            for value in [thread_id, *descendants]:
                if value in ids:
                    raise ValueError("Task usage thread identifiers must be disjoint.")
                ids.add(value)
        if len(ids) > 1_000:
            raise ValueError("Expected at most 1,000 total task thread identifiers.")
        return await self._client._post_wham(
            "/wham/usage/thread_usage/query_v2", body={"threads": payload}
        )

    async def turn_estimates(self, threads: dict[str, list[str]]) -> dict[str, Any]:
        """Query per-turn estimates and settled response IDs."""
        if not threads:
            raise ValueError("Expected `threads` to contain at least one thread.")
        items = []
        for thread_id, turn_ids in threads.items():
            if not thread_id or not turn_ids or any(not value for value in turn_ids):
                raise ValueError("Expected non-empty thread and turn identifiers.")
            items.append({"thread_id": thread_id, "turn_ids": list(turn_ids)})
        return await self._client._post_wham(
            "/wham/usage/thread-estimates/query",
            body={"threads": items, "include_settled_response_ids": True},
        )

    async def _workspace_analytics(
        self,
        path: str,
        *,
        start_date: str,
        end_date: str,
        **extra: Any,
    ) -> dict[str, Any]:
        return await self._client._get_wham(
            path,
            params={
                **self._date_range(start_date, end_date),
                "group_by": "day",
                "workspace_user": True,
                **extra,
            },
        )

    @classmethod
    def _date_range(cls, start_date: str, end_date: str) -> dict[str, str]:
        return {
            "start_date": cls._required(start_date, "start_date"),
            "end_date": cls._required(end_date, "end_date"),
        }

    @staticmethod
    def _required(value: str, name: str) -> str:
        if not value:
            raise ValueError(f"Expected a non-empty value for `{name}`.")
        return value

    @staticmethod
    def _positive(value: int, name: str) -> int:
        if value < 1:
            raise ValueError(f"Expected `{name}` to be positive.")
        return value


class AsyncCodexProfile:
    """Authenticated Codex token-usage profile."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def retrieve(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/profiles/me")

    async def update(self, body: Any) -> dict[str, Any]:
        payload = _jsonable(body)
        if not isinstance(payload, dict):
            raise TypeError("Expected `body` to serialize to a JSON object.")
        return await self._client._patch_wham("/wham/profiles/me", body=payload)

    async def upload_photo(
        self,
        path: str | Path,
        *,
        content_type: str | None = None,
    ) -> str:
        photo = Path(path)
        if not await asyncio.to_thread(photo.exists):
            raise FileNotFoundError(f"path `{photo}` does not exist")
        if not await asyncio.to_thread(photo.is_file):
            raise ValueError(f"path `{photo}` is not a file")
        mime_type = content_type or mimetypes.guess_type(photo.name)[0]
        if mime_type is None or not mime_type.startswith("image/"):
            raise ValueError("Expected an image profile photo.")
        content = await asyncio.to_thread(photo.read_bytes)
        response = await self._client._post_chatgpt_raw(
            "/wham/profiles/me/photo",
            files={"file": (photo.name, content, mime_type)},
        )
        payload = response.json()
        pointer = payload.get("asset_pointer") if isinstance(payload, dict) else None
        if not isinstance(pointer, str) or not pointer:
            raise RuntimeError("Profile photo upload is missing `asset_pointer`.")
        return pointer

    async def set_photo(
        self,
        path: str | Path,
        *,
        content_type: str | None = None,
    ) -> dict[str, Any]:
        pointer = await self.upload_photo(path, content_type=content_type)
        return await self.update({"profile_asset_pointer": pointer})


class AsyncCodexRateLimitResetCredits:
    """Detailed Codex rate-limit reset credits for the authenticated account."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(self) -> RateLimitResetCredits:
        return RateLimitResetCredits.model_validate(
            await self._client._get_wham("/wham/rate-limit-reset-credits")
        )

    async def consume(
        self,
        *,
        redeem_request_id: str,
        credit_id: str | None = None,
    ) -> ConsumeRateLimitResetCreditResponse:
        if not redeem_request_id:
            raise ValueError(
                "Expected a non-empty value for `redeem_request_id` "
                f"but received {redeem_request_id!r}"
            )
        if credit_id == "":
            raise ValueError("Expected `credit_id` to be non-empty when provided")
        payload = {"redeem_request_id": redeem_request_id}
        if credit_id is not None:
            payload["credit_id"] = credit_id
        return ConsumeRateLimitResetCreditResponse.model_validate(
            await self._client._post_wham(
                "/wham/rate-limit-reset-credits/consume", body=payload
            )
        )

    async def history(self, *, cursor: str | None = None) -> dict[str, Any]:
        """Return the paginated 30-day history of banked reset events."""
        if cursor == "":
            raise ValueError("Expected `cursor` to be non-empty when provided.")
        return await self._client._get_wham(
            "/wham/rate-limit-reset-credits/history",
            params=None if cursor is None else {"cursor": cursor},
        )


class AsyncCodexMemories:
    """ChatGPT memory data for the authenticated account."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/memories")

    async def trace_summarize(
        self,
        *,
        model: str,
        traces: list[Any],
        reasoning: Any = None,
    ) -> MemorySummarizeResponse:
        if not model:
            raise ValueError(
                f"Expected a non-empty value for `model` but received {model!r}"
            )
        payload: dict[str, Any] = {"model": model, "traces": _jsonable(traces)}
        if reasoning is not None:
            payload["reasoning"] = _jsonable(reasoning)
        return MemorySummarizeResponse.model_validate(
            await self._client._post("/memories/trace_summarize", body=payload).json()
        )


class AsyncCodexConfig:
    """Codex WHAM account configuration resources."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def requirements(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/config/requirements")

    async def bundle(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/config/bundle")

    async def user_settings(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/settings/user")

    async def user_preferences_config(self) -> dict[str, Any]:
        """Return the managed schema/constraints for Codex cloud preferences."""
        return await self._client._get_wham("/wham/settings/configs/user-preferences")

    async def update_user_settings(self, body: Any) -> dict[str, Any]:
        """Explicitly replace or update Codex cloud user preferences."""
        payload = _jsonable(body)
        if not isinstance(payload, dict):
            raise TypeError("Expected `body` to serialize to a JSON object.")
        return await self._client._patch_wham("/wham/settings/user", body=payload)


class AsyncCodexTasks:
    """Codex cloud task data for the authenticated account."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client
        self.turns = AsyncCodexTaskTurns(client)

    async def list(
        self,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        task_filter: str | None = None,
        environment_id: str | None = None,
    ) -> dict[str, Any]:
        params = _clean_params(
            {
                "limit": limit,
                "cursor": cursor,
                "task_filter": task_filter,
                "environment_id": environment_id,
            }
        )
        return await self._client._get_wham("/wham/tasks/list", params=params or None)

    async def retrieve(self, task_id: str) -> dict[str, Any]:
        if not task_id:
            raise ValueError(
                f"Expected a non-empty value for `task_id` but received {task_id!r}"
            )
        return await self._client._get_wham(f"/wham/tasks/{task_id}")

    async def create(self, body: Any) -> dict[str, Any]:
        payload = _jsonable(body)
        if not isinstance(payload, dict):
            raise TypeError("Expected `body` to serialize to a JSON object.")
        return await self._client._post_wham("/wham/tasks", body=payload)

    async def archive(self, task_id: str) -> dict[str, Any]:
        return await self._post_action(task_id, "archive")

    async def cancel(self, task_id: str) -> dict[str, Any]:
        return await self._post_action(task_id, "cancel")

    async def recover(self, task_id: str) -> dict[str, Any]:
        return await self._post_action(task_id, "recover")

    async def mark_read(self, task_id: str) -> dict[str, Any]:
        return await self._post_action(task_id, "mark_read")

    async def _post_action(self, task_id: str, action: str) -> dict[str, Any]:
        if not task_id:
            raise ValueError(
                f"Expected a non-empty value for `task_id` but received {task_id!r}"
            )
        return await self._client._post_wham(f"/wham/tasks/{task_id}/{action}")


class AsyncCodexTaskTurns:
    """Turn data for Codex cloud tasks."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(self, task_id: str) -> dict[str, Any]:
        if not task_id:
            raise ValueError(
                f"Expected a non-empty value for `task_id` but received {task_id!r}"
            )
        return await self._client._get_wham(f"/wham/tasks/{task_id}/turns")

    async def sibling_turns(self, task_id: str, turn_id: str) -> dict[str, Any]:
        if not task_id:
            raise ValueError(
                f"Expected a non-empty value for `task_id` but received {task_id!r}"
            )
        if not turn_id:
            raise ValueError(
                f"Expected a non-empty value for `turn_id` but received {turn_id!r}"
            )
        return await self._client._get_wham(
            f"/wham/tasks/{task_id}/turns/{turn_id}/sibling_turns"
        )

    async def retrieve(self, task_id: str, turn_id: str) -> dict[str, Any]:
        task_id, turn_id = self._ids(task_id, turn_id)
        return await self._client._get_wham(f"/wham/tasks/{task_id}/turns/{turn_id}")

    async def logs(self, task_id: str, turn_id: str) -> dict[str, Any]:
        task_id, turn_id = self._ids(task_id, turn_id)
        return await self._client._get_wham(f"/wham/tasks/{task_id}/turns/{turn_id}/logs")

    async def pull_request(self, task_id: str, turn_id: str, body: Any) -> dict[str, Any]:
        task_id, turn_id = self._ids(task_id, turn_id)
        payload = _jsonable(body)
        if not isinstance(payload, dict):
            raise TypeError("Expected `body` to serialize to a JSON object.")
        return await self._client._post_wham(
            f"/wham/tasks/{task_id}/turns/{turn_id}/pr", body=payload
        )

    @staticmethod
    def _ids(task_id: str, turn_id: str) -> tuple[str, str]:
        if not task_id:
            raise ValueError(
                f"Expected a non-empty value for `task_id` but received {task_id!r}"
            )
        if not turn_id:
            raise ValueError(
                f"Expected a non-empty value for `turn_id` but received {turn_id!r}"
            )
        return task_id, turn_id


class AsyncCodexEnvironments:
    """Codex cloud environment data for the authenticated account."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/environments")

    async def search(
        self,
        query: str = "",
        *,
        cursor: str | None = None,
        limit: int = 20,
    ) -> dict[str, Any]:
        return await self._client._get_wham(
            "/wham/environments/search",
            params=_clean_params(
                {"query": query or None, "cursor": cursor, "limit": limit}
            ),
        )

    async def retrieve(self, environment_id: str) -> dict[str, Any]:
        self._require_id(environment_id)
        return await self._client._get_wham(
            f"/wham/environments/{environment_id}/with-creator-and-machine"
        )

    async def by_repo(self, provider: str, owner: str, repo: str) -> dict[str, Any]:
        for name, value in (("provider", provider), ("owner", owner), ("repo", repo)):
            if not value:
                raise ValueError(f"Expected a non-empty value for `{name}`.")
        return await self._client._get_wham(
            f"/wham/environments/by-repo/{provider}/{owner}/{repo}"
        )

    async def machines(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/machines")

    async def create(self, body: Any) -> dict[str, Any]:
        return await self._client._post_wham("/wham/environments", body=self._body(body))

    async def update(self, environment_id: str, body: Any) -> dict[str, Any]:
        self._require_id(environment_id)
        return await self._client._patch_wham(
            f"/wham/environments/{environment_id}", body=self._body(body)
        )

    async def delete(self, environment_id: str) -> None:
        self._require_id(environment_id)
        await self._client._delete_wham(f"/wham/environments/{environment_id}")

    async def reset_cache(self, environment_id: str) -> dict[str, Any]:
        self._require_id(environment_id)
        return await self._client._post_wham(
            f"/wham/environments/{environment_id}/reset-cache"
        )

    @staticmethod
    def _require_id(environment_id: str) -> None:
        if not environment_id:
            raise ValueError("Expected a non-empty value for `environment_id`.")

    @staticmethod
    def _body(body: Any) -> dict[str, Any]:
        payload = _jsonable(body)
        if not isinstance(payload, dict):
            raise TypeError("Expected `body` to serialize to a JSON object.")
        return payload


class AsyncCodexRepositories:
    """Desktop-observed GitHub repository and branch discovery."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def search(
        self,
        query: str,
        *,
        connector_id: str,
        limit: int = 20,
    ) -> dict[str, Any]:
        if not query or not connector_id:
            raise ValueError("`query` and `connector_id` must be non-empty.")
        return await self._client._get_wham(
            "/wham/github/repositories/search/all-installations",
            params={"query": query, "limit": limit, "connector_id": connector_id},
        )

    async def branches(
        self,
        repo_id: str,
        query: str,
        *,
        page_size: int = 20,
        cursor: str | None = None,
    ) -> dict[str, Any]:
        if not repo_id or not query:
            raise ValueError("`repo_id` and `query` must be non-empty.")
        normalized_id = (
            repo_id if repo_id.startswith("github-") else f"github-{repo_id}"
        )
        return await self._client._get_wham(
            f"/wham/github/branches/{normalized_id}/search",
            params=_clean_params(
                {
                    "query": query,
                    "page_size": page_size,
                    "cursor": cursor,
                }
            ),
        )


class AsyncCodexUserSystemMessages:
    """ChatGPT customization instructions for the authenticated account."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def retrieve(self) -> dict[str, Any]:
        return await self._client._get_chatgpt("/user_system_messages")


class AsyncCodexWorkspaceMessages:
    """Workspace-scoped messages supplied by the authenticated Codex backend."""

    def __init__(self, client: AsyncCodexClient) -> None:
        self._client = client

    async def list(self) -> dict[str, Any]:
        return await self._client._get_wham("/wham/workspace-messages")


def _clean_params(params: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in params.items() if value is not None}
