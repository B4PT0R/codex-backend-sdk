"""Provider-scoped contracts. Callers own each authenticated httpx transport."""

from __future__ import annotations

import json
import math
from typing import Any, Mapping

import httpx

_OPERATIONS = {
    "history": {"list_windows", "list_items", "read_item", "search_contents"},
    "notes": {
        "list_files_by_prefix",
        "read_file",
        "search_contents",
        "append_to_file",
        "write_file",
    },
}


def _memento(
    operation,
    arguments,
    *,
    session_id,
    current_agent_name,
    truncation_policy,
    harness_model=None,
    code_mode_only=False,
):
    namespace, _, action = operation.partition(".")
    if action not in _OPERATIONS.get(namespace, ()):
        raise ValueError("Unknown history or notes operation")
    if not session_id or not current_agent_name:
        raise ValueError("Missing session or agent")
    body = {
        **arguments,
        "context": {"session_id": session_id, "current_agent_name": current_agent_name},
    }
    headers = {
        "x-openai-tool-output-truncation-policy": json.dumps(
            truncation_policy, separators=(",", ":")
        )
    }
    if not code_mode_only and action in {
        "search_contents",
        "append_to_file",
        "write_file",
    }:
        headers["x-openai-encrypted-tool-arguments"] = "true"
    if harness_model:
        headers.update(
            {
                "x-codex-memento-version": "harness_v1",
                "x-codex-model-slug": harness_model,
            }
        )
    return f"codex/alpha/{namespace}/v2/{action}", dict(
        json=body, headers=headers, timeout=35
    )


def _feedback(*, report_id, session_id, thread_id, turn_ids):
    if not all((report_id, session_id, thread_id)) or not isinstance(turn_ids, list):
        raise ValueError("Expected report, session, thread and a list of turns")
    return dict(
        report_id=report_id,
        session_id=session_id,
        thread_id=thread_id,
        turn_ids=turn_ids,
    )


def _check(client, suffix):
    url = client.base_url
    if (
        url.scheme != "https"
        or not url.host
        or url.userinfo
        or url.query
        or url.fragment
        or not url.path.rstrip("/").endswith(suffix)
    ):
        raise ValueError(
            f"Expected a dedicated HTTPS client rooted at {suffix or 'the gateway'}"
        )
    return client


def _workspace_request(workspace_id, user_id):
    if not workspace_id.strip() or not user_id.strip():
        raise ValueError("Expected workspace and user identifiers")
    return dict(json={"workspace_id": workspace_id}, follow_redirects=False, timeout=30)


def _workspace_token(response, workspace_id, user_id):
    from .storage import _extract_openai_claims

    response.raise_for_status()
    try:
        token = response.json()["access_token"]
        claims = _extract_openai_claims(token)
        if (
            claims.get("chatgpt_account_id") == workspace_id
            and claims.get("chatgpt_user_id") == user_id
        ):
            return token
    except (ValueError, KeyError, TypeError, AttributeError):
        pass
    raise ValueError("Invalid workspace token or unexpected workspace/user")


class RegionalBackend:
    """Use a workspace-authenticated client rooted at /backend-api, without retries."""

    def __init__(self, client: httpx.Client):
        self._http = _check(client, "/backend-api")

    def exchange_workspace_token(self, *, workspace_id: str, user_id: str) -> str:
        """Return a sensitive token without replacing stored credentials."""
        response = self._http.post(
            "accounts/switch-workspace-token",
            **_workspace_request(workspace_id, user_id),
        )
        return _workspace_token(response, workspace_id, user_id)

    def memento(
        self, operation: str, arguments: Mapping[str, Any], **context: Any
    ) -> Any:
        path, options = _memento(operation, arguments, **context)
        return (
            self._http.post(path, follow_redirects=False, **options)
            .raise_for_status()
            .json()
        )

    def share_feedback(
        self, *, report_id: str, session_id: str, thread_id: str, turn_ids: list[str]
    ) -> None:
        body = _feedback(
            report_id=report_id,
            session_id=session_id,
            thread_id=thread_id,
            turn_ids=turn_ids,
        )
        self._http.post(
            "wham/feedback/share", json=body, follow_redirects=False
        ).raise_for_status()


class Gateway:
    """Dedicated gateway credentials, independent of the ChatGPT OAuth client."""

    def __init__(self, client: httpx.Client):
        self._http = _check(client, "")

    def usage(self) -> dict[str, Any]:
        return (
            self._http.get("v1/usage/me", follow_redirects=False)
            .raise_for_status()
            .json()
        )

    def organization_messages(self) -> dict[str, Any]:
        return (
            self._http.get(
                "v1/organization-messages",
                headers={"Cache-Control": "no-store"},
                follow_redirects=False,
            )
            .raise_for_status()
            .json()
        )


class AsyncRegionalBackend:
    """Use a workspace-authenticated client rooted at /backend-api, without retries."""

    def __init__(self, client: httpx.AsyncClient):
        self._http = _check(client, "/backend-api")

    async def exchange_workspace_token(self, *, workspace_id: str, user_id: str) -> str:
        """Return a sensitive token without replacing stored credentials."""
        response = await self._http.post(
            "accounts/switch-workspace-token",
            **_workspace_request(workspace_id, user_id),
        )
        return _workspace_token(response, workspace_id, user_id)

    async def memento(
        self, operation: str, arguments: Mapping[str, Any], **context: Any
    ) -> Any:
        path, options = _memento(operation, arguments, **context)
        return (
            (await self._http.post(path, follow_redirects=False, **options))
            .raise_for_status()
            .json()
        )

    async def share_feedback(
        self, *, report_id: str, session_id: str, thread_id: str, turn_ids: list[str]
    ) -> None:
        body = _feedback(
            report_id=report_id,
            session_id=session_id,
            thread_id=thread_id,
            turn_ids=turn_ids,
        )
        (
            await self._http.post(
                "wham/feedback/share", json=body, follow_redirects=False
            )
        ).raise_for_status()


class AsyncGateway:
    """Dedicated gateway credentials, independent of the ChatGPT OAuth client."""

    def __init__(self, client: httpx.AsyncClient):
        self._http = _check(client, "")

    async def usage(self) -> dict[str, Any]:
        return (
            (await self._http.get("v1/usage/me", follow_redirects=False))
            .raise_for_status()
            .json()
        )

    async def organization_messages(self) -> dict[str, Any]:
        return (
            (
                await self._http.get(
                    "v1/organization-messages",
                    headers={"Cache-Control": "no-store"},
                    follow_redirects=False,
                )
            )
            .raise_for_status()
            .json()
        )


def engine_timing(event: Mapping[str, Any], *, response_id: str) -> dict[str, Any]:
    """Decode one matching event, not an aggregate across turns or shadow calls."""
    metrics = event.get("timing_metrics")
    if (
        not response_id
        or not isinstance(metrics, dict)
        or metrics.get("response_id") != response_id
    ):
        return {}

    def duration(value):
        return (
            type(value) in (int, float)
            and 0 <= value < 2**64 * 1000
            and math.isfinite(value)
        )

    result = {}
    path = metrics.get("critical_path")
    if (
        isinstance(path, dict)
        and path.get("scope") == "response"
        and type(path.get("num_engine_calls")) is int
        and path["num_engine_calls"] == 1
    ):
        total, sampling = (
            path.get("engine_iapi_total_ms"),
            path.get("sampling_and_stream_total_ms"),
        )
        if duration(total) and duration(sampling) and sampling <= total:
            result.update(ttft_ms=total - sampling, generation_ms=sampling)
    pre = metrics.get("pre_visible_inference")
    if (
        isinstance(pre, dict)
        and pre.get("version") == 1
        and pre.get("boundary") in ("first_output_text_or_refusal", "response_end")
    ):
        count = pre.get("num_engine_calls", pre.get("numEngineCalls"))
        first = pre.get("engine_service_ttft_ms", pre.get("engineServiceTtftMs"))
        sampling = pre.get(
            "engine_service_sampling_ms", pre.get("engineServiceSamplingMs")
        )
        if (
            type(count) is int
            and 0 <= count < 2**32
            and (
                pre.get("complete") is False
                or (
                    pre.get("complete") is True
                    and count
                    and duration(first)
                    and duration(sampling)
                )
            )
        ):
            result["pre_visible_inference"] = pre
    return result
