"""Native async ChatGPT OAuth flows."""

from __future__ import annotations

import asyncio
import time
import urllib.parse
import webbrowser
from typing import Any, Awaitable, Callable

import httpx

from .oauth import (
    CALLBACK_PORT,
    CLIENT_ID,
    ISSUER,
    REDIRECT_URI,
    DeviceCode,
    _auth_issuer,
    _build_authorize_url,
    _required_payload_text,
    _required_text,
)
from .pkce import generate_pkce, generate_state
from .storage import TokenStore, save_tokens


async def _post(url: str, **kwargs: Any) -> httpx.Response:
    async with httpx.AsyncClient() as client:
        response = await client.post(url, **kwargs)
    response.raise_for_status()
    return response


async def obtain_api_key(id_token: str) -> str:
    response = await _post(
        f"{ISSUER}/oauth/token",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
            "client_id": CLIENT_ID,
            "requested_token": "openai-api-key",
            "subject_token": id_token,
            "subject_token_type": "urn:ietf:params:oauth:token-type:id_token",
        },
        timeout=30,
    )
    return response.json()["access_token"]


async def refresh_access_token(refresh_token: str) -> dict[str, Any]:
    response = await _post(
        f"{ISSUER}/oauth/token",
        headers={"Content-Type": "application/json"},
        json={
            "client_id": CLIENT_ID,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=30,
    )
    return response.json()


async def revoke_oauth_token(
    token: str,
    *,
    token_type_hint: str = "refresh_token",
    issuer: str = ISSUER,
    client_id: str = CLIENT_ID,
) -> None:
    value = _required_text(token, "token")
    if token_type_hint not in {"access_token", "refresh_token"}:
        raise ValueError("Expected `token_type_hint` to be `access_token` or `refresh_token`.")
    payload = {"token": value, "token_type_hint": token_type_hint}
    if token_type_hint == "refresh_token":
        payload["client_id"] = _required_text(client_id, "client_id")
    await _post(
        f"{_auth_issuer(issuer)}/oauth/revoke",
        headers={"Content-Type": "application/json"},
        json=payload,
        timeout=10,
    )


async def request_device_code(
    *, issuer: str = ISSUER, client_id: str = CLIENT_ID,
) -> DeviceCode:
    base = _auth_issuer(issuer)
    client = _required_text(client_id, "client_id")
    response = await _post(
        f"{base}/api/accounts/deviceauth/usercode",
        json={"client_id": client},
        timeout=30,
    )
    payload = response.json()
    if not isinstance(payload, dict):
        raise RuntimeError("Device authorization returned a non-object response.")
    device_auth_id = _required_payload_text(payload, "device_auth_id")
    user_code = payload.get("user_code", payload.get("usercode"))
    if not isinstance(user_code, str) or not user_code:
        raise RuntimeError("Device authorization response is missing `user_code`.")
    try:
        interval = float(payload.get("interval", 0))
    except (TypeError, ValueError) as exc:
        raise RuntimeError("Device authorization returned an invalid polling interval.") from exc
    if interval < 0:
        raise RuntimeError("Device authorization returned a negative polling interval.")
    return DeviceCode(
        verification_url=f"{base}/codex/device",
        user_code=user_code,
        device_auth_id=device_auth_id,
        interval=interval,
        issuer=base,
        client_id=client,
    )


async def complete_device_code_login(
    device_code: DeviceCode,
    *,
    timeout: float = 15 * 60,
    persist: bool = True,
    allowed_workspace_ids: list[str] | tuple[str, ...] | None = None,
    _sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    _monotonic: Callable[[], float] = time.monotonic,
) -> TokenStore:
    if not isinstance(device_code, DeviceCode):
        raise TypeError("Expected `device_code` to be a DeviceCode.")
    if timeout <= 0:
        raise ValueError("Expected `timeout` to be positive.")
    started = _monotonic()
    async with httpx.AsyncClient() as client:
        while True:
            response = await client.post(
                f"{device_code.issuer}/api/accounts/deviceauth/token",
                json={
                    "device_auth_id": device_code.device_auth_id,
                    "user_code": device_code.user_code,
                },
                timeout=30,
            )
            if response.is_success:
                authorization = response.json()
                break
            if response.status_code not in {403, 404}:
                response.raise_for_status()
            elapsed = _monotonic() - started
            if elapsed >= timeout:
                raise TimeoutError(
                    f"Device authorization timed out after {timeout:g} seconds."
                )
            await _sleep(max(0.1, min(device_code.interval, timeout - elapsed)))

        if not isinstance(authorization, dict):
            raise RuntimeError("Device authorization poll returned a non-object response.")
        token_response = await client.post(
            f"{device_code.issuer}/oauth/token",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": "authorization_code",
                "code": _required_payload_text(authorization, "authorization_code"),
                "redirect_uri": f"{device_code.issuer}/deviceauth/callback",
                "client_id": device_code.client_id,
                "code_verifier": _required_payload_text(authorization, "code_verifier"),
            },
            timeout=30,
        )
        token_response.raise_for_status()
        tokens = token_response.json()
    _required_payload_text(authorization, "code_challenge")
    if not isinstance(tokens, dict):
        raise RuntimeError("Device token exchange returned a non-object response.")
    id_token = _required_payload_text(tokens, "id_token")
    try:
        openai_api_key = await obtain_api_key(id_token)
    except httpx.HTTPStatusError:
        openai_api_key = None
    store = TokenStore.from_exchange(
        access_token=_required_payload_text(tokens, "access_token"),
        refresh_token=_required_payload_text(tokens, "refresh_token"),
        id_token=id_token,
        openai_api_key=openai_api_key,
    )
    if allowed_workspace_ids is not None:
        allowed = {_required_text(item, "allowed_workspace_id") for item in allowed_workspace_ids}
        if store.account_id not in allowed:
            raise PermissionError(
                "Device authorization selected a workspace outside `allowed_workspace_ids`."
            )
    if persist:
        await asyncio.to_thread(save_tokens, store)
    return store


async def run_oauth_flow(
    *,
    workspace_id: str | None = None,
    scopes: str | None = None,
    open_browser: bool = True,
    timeout: float = 5 * 60,
) -> TokenStore:
    """Run the loopback PKCE flow without blocking the caller's event loop."""
    pkce = generate_pkce()
    state = generate_state()
    code_future = asyncio.get_running_loop().create_future()

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            line = await reader.readline()
            parts = line.decode("ascii", "replace").split()
            target = parts[1] if len(parts) >= 2 else "/"
            while await reader.readline() not in {b"\r\n", b"\n", b""}:
                pass
            parsed = urllib.parse.urlparse(target)
            params = dict(urllib.parse.parse_qsl(parsed.query))
            status = "200 OK"
            body = b"Login successful. You can close this tab."
            headers: list[tuple[str, str]] = [("Content-Type", "text/plain; charset=utf-8")]
            if parsed.path == "/auth/callback":
                if params.get("state") != state:
                    status, body = "400 Bad Request", b"State mismatch"
                    if not code_future.done():
                        code_future.set_exception(RuntimeError("OAuth state mismatch"))
                elif params.get("error"):
                    status, body = "400 Bad Request", params.get(
                        "error_description", params["error"]
                    ).encode()
                    if not code_future.done():
                        code_future.set_exception(RuntimeError(body.decode()))
                elif not params.get("code"):
                    status, body = "400 Bad Request", b"Missing authorization code"
                    if not code_future.done():
                        code_future.set_exception(RuntimeError(body.decode()))
                else:
                    status, body = "302 Found", b""
                    headers.append(("Location", f"http://localhost:{CALLBACK_PORT}/success"))
                    if not code_future.done():
                        code_future.set_result(params["code"])
            elif parsed.path == "/success":
                pass
            else:
                status, body = "404 Not Found", b"Not found"
            headers.append(("Content-Length", str(len(body))))
            writer.write(
                f"HTTP/1.1 {status}\r\n".encode()
                + b"".join(f"{k}: {v}\r\n".encode() for k, v in headers)
                + b"Connection: close\r\n\r\n"
                + body
            )
            await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    server = await asyncio.start_server(handle, "127.0.0.1", CALLBACK_PORT)
    try:
        url = _build_authorize_url(pkce, state, workspace_id, scopes)
        if open_browser:
            await asyncio.to_thread(webbrowser.open, url)
        else:
            print(url)
        code = await asyncio.wait_for(code_future, timeout)
        response = await _post(
            f"{ISSUER}/oauth/token",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": REDIRECT_URI,
                "client_id": CLIENT_ID,
                "code_verifier": pkce.code_verifier,
            },
            timeout=30,
        )
        tokens = response.json()
        id_token = _required_payload_text(tokens, "id_token")
        try:
            api_key = await obtain_api_key(id_token)
        except httpx.HTTPStatusError:
            api_key = None
        store = TokenStore.from_exchange(
            access_token=_required_payload_text(tokens, "access_token"),
            refresh_token=_required_payload_text(tokens, "refresh_token"),
            id_token=id_token,
            openai_api_key=api_key,
        )
        await asyncio.to_thread(save_tokens, store)
        return store
    finally:
        server.close()
        await server.wait_closed()
