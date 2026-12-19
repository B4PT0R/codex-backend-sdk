"""Shared Codex response metadata for SSE and WebSocket handshakes."""

from __future__ import annotations

from typing import Mapping


class ResponseHeaders:
    def _read_headers(self, headers: Mapping[str, str]) -> None:
        values = {k.lower(): v for k, v in headers.items() if v}
        self.models_etag = values.get("x-models-etag")
        self.model_etag = None if self.models_etag else values.get("x-model-etag")
        self.request_id = (values.get("x-request-id") or values.get("x-oai-request-id")
                           or values.get("x-openai-request-id") or values.get("x-ms-request-id"))
