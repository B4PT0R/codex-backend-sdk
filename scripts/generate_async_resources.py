"""Generate native-async resource mirrors from the synchronous resource API.

The generated modules retain validation, payload construction and result shaping
from their synchronous counterparts. Network calls are rewritten to await the
async client transport. Stateful stream transports remain handwritten.
"""

from __future__ import annotations

import argparse
import ast
from pathlib import Path

import libcst as cst


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "codex_backend_sdk" / "resources"
TARGET = ROOT / "codex_backend_sdk" / "async_resources"
MODULES = (
    "chatgpt",
    "chatgpt_apps",
    "chatgpt_connectors",
    "chatgpt_plugin_bundles",
    "chatgpt_plugin_shares",
    "chatgpt_plugins",
    "chatgpt_writing_blocks",
    "codex",
    "codex_web_search",
    "files",
    "images",
    "models",
    "openai_oauth",
    "realtime",
    "remote_control",
    "worktree_snapshots",
)
SYNC_CLIENT_METHODS = {
    "_auth_headers",
    "_ensure_auth",
    "account_info",
    "is_closed",
}
BLOCKING_CALLS = {
    "archive_digest",
    "archive.exists",
    "archive.is_file",
    "archive.read_bytes",
    "archive.stat",
    "destination.write_bytes",
    "file_path.exists",
    "file_path.is_file",
    "file_path.stat",
    "path.parent.mkdir",
    "path.write_bytes",
    "photo.exists",
    "photo.is_file",
    "_extract_bundle",
    "_extract_curated_archive",
    "_pack_plugin_directory",
}
SYNC_RESOURCE_METHODS = {
    ("Live", "connect"),
    ("LiveSideband", "connect"),
}


def _method_inventory(source: str) -> tuple[dict[str, set[str]], set[str]]:
    tree = ast.parse(source)
    methods: dict[str, set[str]] = {}
    classes: set[str] = set()
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        converted = set()
        owns_client = False
        for member in node.body:
            if not isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            decorators = {
                ast.unparse(item).split(".")[-1]
                for item in member.decorator_list
            }
            if member.name == "__init__" and any(
                argument.arg == "client" for argument in member.args.args
            ):
                owns_client = True
            if member.name == "__init__" or decorators & {
                "property", "setter", "classmethod"
            }:
                continue
            if "staticmethod" in decorators and member.name != "_all_pages":
                continue
            converted.add(member.name)
        methods[node.name] = converted
        if owns_client:
            classes.add(node.name)
    converted_classes = {
        node.name
        for node in tree.body
        if isinstance(node, ast.ClassDef)
        and (methods.get(node.name) or node.name in classes)
    }
    changed = True
    while changed:
        changed = False
        for node in tree.body:
            if not isinstance(node, ast.ClassDef) or node.name in converted_classes:
                continue
            if any(
                isinstance(base, ast.Name) and base.id in converted_classes
                for base in node.bases
            ):
                converted_classes.add(node.name)
                changed = True
    return methods, converted_classes


def _dotted_name(node: cst.BaseExpression) -> str | None:
    if isinstance(node, cst.Name):
        return node.value
    if isinstance(node, cst.Attribute):
        left = _dotted_name(node.value)
        return f"{left}.{node.attr.value}" if left else None
    return None


class AsyncResourceTransformer(cst.CSTTransformer):
    def __init__(
        self,
        methods: dict[str, set[str]],
        classes: set[str],
        global_classes: set[str],
    ) -> None:
        self.methods = methods
        self.classes = classes
        self.global_classes = global_classes
        self.class_stack: list[str] = []
        self.function_async_stack: list[bool] = []
        self.function_name_stack: list[str] = []

    def visit_ClassDef(self, node: cst.ClassDef) -> None:
        self.class_stack.append(node.name.value)

    def leave_ClassDef(
        self, original_node: cst.ClassDef, updated_node: cst.ClassDef,
    ) -> cst.ClassDef:
        self.class_stack.pop()
        if original_node.name.value not in self.classes:
            return updated_node
        return updated_node.with_changes(
            name=cst.Name("Async" + original_node.name.value)
        )

    def visit_FunctionDef(self, node: cst.FunctionDef) -> None:
        class_name = self.class_stack[-1] if self.class_stack else None
        converted = bool(
            class_name
            and node.name.value in self.methods.get(class_name, set())
            and (class_name, node.name.value) not in SYNC_RESOURCE_METHODS
            and not self.function_async_stack
        )
        self.function_async_stack.append(converted)
        self.function_name_stack.append(node.name.value)

    def leave_FunctionDef(
        self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef,
    ) -> cst.FunctionDef:
        converted = self.function_async_stack.pop()
        self.function_name_stack.pop()
        if not converted:
            return updated_node
        names = {
            "__enter__": "__aenter__",
            "__exit__": "__aexit__",
            "__iter__": "__aiter__",
            "__next__": "__anext__",
        }
        return updated_node.with_changes(
            name=cst.Name(names.get(original_node.name.value, original_node.name.value)),
            asynchronous=cst.Asynchronous(),
        )

    def visit_Lambda(self, node: cst.Lambda) -> None:
        self.function_async_stack.append(False)

    def leave_Lambda(self, original_node: cst.Lambda, updated_node: cst.Lambda):
        self.function_async_stack.pop()
        return updated_node

    def leave_Name(self, original_node: cst.Name, updated_node: cst.Name):
        if original_node.value == "CodexClient":
            return updated_node.with_changes(value="AsyncCodexClient")
        if original_node.value == "requests":
            return updated_node.with_changes(value="httpx")
        if original_node.value in self.global_classes:
            return updated_node.with_changes(value="Async" + original_node.value)
        if original_node.value == "Iterator":
            return updated_node.with_changes(value="AsyncIterator")
        return updated_node

    def leave_ImportFrom(self, original_node: cst.ImportFrom, updated_node: cst.ImportFrom):
        module = _dotted_name(original_node.module) if original_node.module else None
        if module == "_client" and original_node.relative:
            return updated_node.with_changes(module=cst.Name("_async_client"))
        return updated_node

    def leave_Import(self, original_node: cst.Import, updated_node: cst.Import):
        aliases = []
        for alias in updated_node.names:
            if isinstance(alias.name, cst.Name) and alias.name.value == "requests":
                alias = alias.with_changes(name=cst.Name("httpx"))
            aliases.append(alias)
        return updated_node.with_changes(names=aliases)

    def leave_Call(self, original_node: cst.Call, updated_node: cst.Call):
        if not self.function_async_stack or not self.function_async_stack[-1]:
            return updated_node
        dotted = _dotted_name(original_node.func)
        if not dotted:
            return updated_node
        should_await = False
        call = updated_node
        if dotted in BLOCKING_CALLS:
            call = cst.Call(
                func=cst.parse_expression("asyncio.to_thread"),
                args=(cst.Arg(updated_node.func), *updated_node.args),
            )
            should_await = True
        elif dotted.startswith("requests."):
            method = dotted.rsplit(".", 1)[-1]
            call = updated_node.with_changes(
                func=cst.parse_expression(
                    f"self._client._external_session.{method}"
                )
            )
            should_await = True
        elif dotted in {"response.iter_content", "response.iter_lines"}:
            method = "aiter_bytes" if dotted.endswith("iter_content") else "aiter_lines"
            call = updated_node.with_changes(
                func=cst.Attribute(cst.Name("response"), cst.Name(method)),
                args=(updated_node.args if method == "aiter_bytes" else ()),
            )
        elif dotted == "response.close":
            call = updated_node.with_changes(
                func=cst.Attribute(cst.Name("response"), cst.Name("aclose"))
            )
            should_await = True
        elif dotted in {
            "self._socket.send",
            "self._socket.recv",
            "self._socket.ping",
            "self._socket.close",
            "websocket_factory",
            "connection.close",
        }:
            should_await = True
        if dotted.startswith("self._client."):
            method = dotted.rsplit(".", 1)[-1]
            should_await = method not in SYNC_CLIENT_METHODS
        elif dotted.startswith("self.") and self.class_stack:
            method = dotted.rsplit(".", 1)[-1]
            should_await = should_await or method in self.methods.get(
                self.class_stack[-1], set()
            )
        elif dotted == "fetch" and self.function_name_stack[-1] == "_all_pages":
            should_await = True
        if should_await:
            return cst.Await(call)
        return call

    def leave_For(self, original_node: cst.For, updated_node: cst.For):
        if not self.function_async_stack or not self.function_async_stack[-1]:
            return updated_node
        iterator = _dotted_name(original_node.iter.func) if isinstance(original_node.iter, cst.Call) else None
        if iterator in {"response.iter_content", "response.iter_lines"}:
            return updated_node.with_changes(asynchronous=cst.Asynchronous())
        return updated_node


def generate(module_name: str, global_classes: set[str]) -> str:
    source = (SOURCE / f"{module_name}.py").read_text()
    methods, classes = _method_inventory(source)
    module = cst.parse_module(source).visit(
        AsyncResourceTransformer(methods, classes, global_classes)
    )
    header = (
        '"""Generated native-async mirror; edit the synchronous resource and regenerate."""\n\n'
    )
    body = module.code
    if body.startswith('"""'):
        end = body.find('"""', 3) + 3
        body = body[end:].lstrip("\n")
    generated = header + body
    if "asyncio." in generated and "import asyncio\n" not in generated:
        generated = generated.replace(
            "from __future__ import annotations\n",
            "from __future__ import annotations\n\nimport asyncio",
        )
    if module_name == "remote_control":
        generated = generated.replace(
            "from pydantic import Field\n",
            "from pydantic import Field\n"
            "from websockets.asyncio.client import connect as websocket_connect\n",
        ).replace(
            '''        if websocket_factory is None:\n            try:\n                import websocket\n            except ImportError as exc:  # pragma: no cover - installation error\n                raise RuntimeError(\n                    "Remote Control WebSocket support requires `websocket-client`."\n                ) from exc\n            websocket_factory = websocket.create_connection\n''',
            "        if websocket_factory is None:\n"
            "            websocket_factory = websocket_connect\n",
        ).replace(
            '''            header=[f"{key}: {value}" for key, value in headers.items()],\n            timeout=timeout,\n''',
            "            additional_headers=headers,\n"
            "            open_timeout=timeout,\n",
        )
    elif module_name == "realtime":
        generated = generated.replace(
            "from contextlib import contextmanager\nimport threading\n",
            "import asyncio\nfrom contextlib import asynccontextmanager\n",
        ).replace(
            "import websocket\n",
            "from websockets.asyncio.client import connect as websocket_connect\n",
        ).replace("@contextmanager", "@asynccontextmanager")
        generated = generated.replace(
            "self._send_lock = threading.Lock()",
            "self._send_lock = asyncio.Lock()",
        ).replace("with self._send_lock:", "async with self._send_lock:")
        generated = generated.replace(
            "socket = websocket.create_connection(",
            "socket = await websocket_connect(",
        ).replace("header=headers,", "additional_headers=headers,")
        generated = generated.replace(
            "timeout=self._client._timeout if timeout is None else timeout,\n"
            "            redirect_limit=0,",
            "open_timeout=self._client._timeout if timeout is None else timeout,",
        ).replace(
            "timeout=self._client._timeout if timeout is None else timeout,",
            "open_timeout=self._client._timeout if timeout is None else timeout,",
        )
        generated = generated.replace(
            'options.setdefault("timeout", self._client._timeout)',
            'options.setdefault("open_timeout", self._client._timeout)',
        ).replace(
            "with AsyncRealtimeConnection(socket) as connection:",
            "async with AsyncRealtimeConnection(socket) as connection:",
        ).replace(
            "LiveEvent.model_validate(super().recv())",
            "LiveEvent.model_validate(await super().recv())",
        ).replace(
            "self._connection = self._sideband._connect(",
            "self._connection = await self._sideband._connect(",
        ).replace(
            "            self._connection.close()",
            "            await self._connection.close()",
        ).replace("enter = __enter__", "enter = __aenter__")
        generated = generated.replace("open_open_timeout=", "open_timeout=")
        generated = generated.replace(
            '"RealtimeConnection"', '"AsyncRealtimeConnection"'
        ).replace('"LiveSideband"', '"AsyncLiveSideband"')
    elif module_name in {"files", "worktree_snapshots"}:
        generated = generated.replace(
            "import mimetypes\nimport time\n" if module_name == "files" else "import mimetypes\n",
            (
                "import mimetypes\nimport time\n"
                if module_name == "files"
                else "import mimetypes\n"
            ),
        )
        generated = generated.replace(
            "from .._models import UploadedFile\n",
            "from .._async_transport import AsyncPathByteStream\n"
            "from .._models import UploadedFile\n",
        ).replace(
            "from .._models import WorktreeSnapshotUpload\n",
            "from .._async_transport import AsyncPathByteStream\n"
            "from .._models import WorktreeSnapshotUpload\n",
        )
        if module_name == "worktree_snapshots":
            generated = generated.replace(
                "import httpx\n",
                "import httpx\n\nfrom .._async_transport import AsyncPathByteStream\n",
            )
        generated = generated.replace(
            '''        with file_path.open("rb") as handle:\n            upload_response = await self._client._external_session.put(\n                upload_url,\n                data=handle,\n                headers={\n                    "x-ms-blob-type": "BlockBlob",\n                    "Content-Length": str(size),\n                },\n                timeout=await self._request_timeout(timeout),\n            )\n''',
            '''        upload_response = await self._client._external_session.put(\n            upload_url,\n            content=AsyncPathByteStream(file_path),\n            headers={\n                "x-ms-blob-type": "BlockBlob",\n                "Content-Length": str(size),\n            },\n            timeout=await self._request_timeout(timeout),\n        )\n''',
        ).replace(
            '''        with archive.open("rb") as handle:\n            response = await self._client._external_session.put(\n                upload["upload_url"],\n                data=handle,\n                headers={\n                    "Content-Length": str(size),\n                    "Content-Type": content_type,\n                },\n                timeout=self._client._timeout if not _is_given(timeout) else timeout,\n            )\n''',
            '''        response = await self._client._external_session.put(\n            upload["upload_url"],\n            content=AsyncPathByteStream(archive),\n            headers={\n                "Content-Length": str(size),\n                "Content-Type": content_type,\n            },\n            timeout=self._client._timeout if not _is_given(timeout) else timeout,\n        )\n''',
        )
        if module_name == "files":
            generated = generated.replace(
                "                time.sleep(finalize_retry_delay)",
                "                await asyncio.sleep(finalize_retry_delay)",
            )
    if module_name == "codex":
        generated = generated.replace(
            '''        with photo.open("rb") as handle:\n            response = await self._client._post_chatgpt_raw(\n                "/wham/profiles/me/photo",\n                files={"file": (photo.name, handle, mime_type)},\n            )\n''',
            '''        content = await asyncio.to_thread(photo.read_bytes)\n        response = await self._client._post_chatgpt_raw(\n            "/wham/profiles/me/photo",\n            files={"file": (photo.name, content, mime_type)},\n        )\n''',
        )
    elif module_name == "chatgpt_connectors":
        generated = generated.replace(
            '''        with file_path.open("rb") as handle:\n            response = await self._client._post_chatgpt_raw(\n                "/wham/apps/google_drive/upload",\n                data={"arguments": json.dumps({"title": resolved_title})},\n                files={"file": (file_path.name, handle, mime_type)},\n            )\n''',
            '''        content = await asyncio.to_thread(file_path.read_bytes)\n        response = await self._client._post_chatgpt_raw(\n            "/wham/apps/google_drive/upload",\n            data={"arguments": json.dumps({"title": resolved_title})},\n            files={"file": (file_path.name, content, mime_type)},\n        )\n''',
        )
    if "httpx." not in generated:
        generated = generated.replace("\nimport httpx\n", "\n")
    if module_name == "remote_control":
        generated = generated.replace(
            '"RemoteControlConnection"', '"AsyncRemoteControlConnection"'
        )
        generated = generated.replace(
            "        self._socket = socket\n",
            "        self._socket = socket\n        self._closed = False\n",
        ).replace(
            '        return bool(getattr(self._socket, "connected", True))',
            "        return not self._closed",
        ).replace(
            "    async def close(self) -> None:\n        await self._socket.close()",
            "    async def close(self) -> None:\n"
            "        if not self._closed:\n"
            "            self._closed = True\n"
            "            await self._socket.close()",
        )
    return generated


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    stale = []
    global_classes: set[str] = set()
    for name in MODULES:
        _, classes = _method_inventory((SOURCE / f"{name}.py").read_text())
        global_classes.update(classes)
    for name in MODULES:
        path = TARGET / f"{name}.py"
        generated = generate(name, global_classes)
        if args.check:
            if not path.exists() or path.read_text() != generated:
                stale.append(str(path.relative_to(ROOT)))
        else:
            path.write_text(generated)
    if stale:
        parser.error("stale generated resources: " + ", ".join(stale))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
