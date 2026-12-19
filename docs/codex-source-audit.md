# Codex source compatibility audits

## 2026-12-19 — Codex `39f38dcfab..8aedba0c4f`

Compared Rust snapshots, not the packaged Desktop client. Only the Responses
stream option was probed live here (Astra completed; `x-models-etag` and
`x-oai-request-id` observed). Acceptance does not prove a change in ordering.

- `codex-api/src/common.rs`: previously missed `sequential_cutoff` now supported.
  `responses_headers.rs` and `http-client/src/header_map.rs`: expose per-model
  refresh hints and preferred request ID on HTTP streams and WS handshakes.
- `backend-client/src/client.rs`: voice discovery is already available via
  `client.chatgpt.voice.voices(voice_mode="wingman", spoken_language="fr")`;
  account voice PATCH exists. Do not silently share reports via the regional
  `POST /wham/feedback/share` route (workspace routing and redirect restrictions).
- `codex-api/src/endpoint/realtime_call.rs`: pass `initial_items` in session;
  the SDK already forwards the session. Search MCP context is connector-specific.
  Upload header refactoring does not change the file payload. Keep image quality
  compatibility; removal from one Rust type does not establish backend rejection.
- Gateway `/v1/usage/me` and `/v1/organization-messages` require a separate
  provider origin and credentials. Cloud fork/realtime RPCs are not HTTP JSON routes.
- `ext/history-notes/src/backend.rs`: `alpha/{history,notes}/v2/<operation>`
  expects session and agent context, model-dependent truncation and encrypted
  arguments. `harness_v1` adds memento version and model slug headers. Not a
  general ChatGPT memory API; no reads or writes attempted.

### Additional SDK coverage (mocked transports, supersedes earlier exclusions)

Coverage follows backend contracts, independently of downstream application use.
Supply separate trusted, authenticated HTTPS clients without retries or body logging;
the SDK does not copy OAuth credentials between providers or follow redirects.

```python
from codex_backend_sdk import Gateway, RegionalBackend

usage = Gateway(gateway_http).usage()
regional = RegionalBackend(workspace_http)  # base URL ends in /backend-api
windows = regional.memento("history.list_windows", arguments, session_id=sid,
    current_agent_name=agent_name, truncation_policy=policy)
```

- `Gateway.organization_messages`, `RegionalBackend.share_feedback` (explicit
  submission only), `exchange_workspace_token` (checks workspace/user claims
  for consistency, not JWT signature verification; never persists the token).
  Async equivalents use `AsyncGateway` and `AsyncRegionalBackend`.
- `memento` covers history list_windows/list_items/read_item/search_contents and
  notes list_files_by_prefix/read_file/search_contents/append_to_file/write_file.
  Supply the required argument representation: the header does not encrypt data.
- `files.upload(..., codex_thread_id=...)` optionally associates a hosted thread.
  `engine_timing(event, response_id=...)` decodes one matching raw event, not
  duplicate detection or aggregation across an entire stream.
- `cloud.thread_rpc(channel, method, payload, timeout=...)` exposes all 16
  ThreadService routes found in cloud-client as raw protobuf bytes (Attach streams).
  Use `cloud.THREAD_METHODS` for names. Caller owns schemas, authenticated channel,
  deadline and retry policy. For the dedicated `fork_thread` / `async_fork_thread`
  adapter install the `cloud` extra. Check remote state before retrying mutations.
  `initialize_realtime` / `async_initialize_realtime` only perform the handshake
  on a negotiated codex-app-server socket expecting the reply as the next frame.
  No production ingress, permissions or full Cloud lifecycle validated.

## 2026-11-24 — Codex `0eb98b4617..39f38dcfab`

Reviewed the endpoint and wire-schema diff from the October audit to
`39f38dcfab4ef87f2c142bbda6add3b6f0d3b5f6` against SDK `0.6.0`. The
range contains 1,659 commits. The review focused on Responses and streaming,
Images, standalone Web Search, Realtime, files, plugin distribution, account
switching, and native cloud transport. Findings come from source inspection.
The new contracts have not been called against the backend, and the Desktop
ASAR inventory remains tied to its own earlier snapshot.

| Priority | Source change | SDK disposition |
| --- | --- | --- |
| High | Responses SSE now handles `response.incomplete` explicitly, including interrupted and filtered responses (`7656a23b8d`, `sse/responses.rs`). | Sync and async HTTP preserve the terminal status, reason, ID, usage and partial output. Structured parsing leaves partial JSON unparsed. Compaction reports the failure reason, and WebSocket already ends iteration on this event. |
| High | Remote plugin archives can carry signatures, with keys fetched from `GET /ps/plugins/signing-keys` (`e173e7b9b2`, `9340f3c232`). | Signed plugin bundles are checked with SHA-256 and RSA PKCS#1 before return, persistence or extraction. The SDK fetches signing keys per verification with the current authenticated session. Legacy unsigned bundles retain their existing behavior. |
| High | Responses HTTP and WebSocket accept `prompt_cache_options: {"ttl": "30m"}` or `{"ttl": "12h"}` (`41cbd5b9b2`). Core forwards it to remote compaction too. | Forwarded and validated in sync and async create, parse and compact. Additional Platform cache controls stay explicitly unsupported. Raw WebSocket payloads already accept the field. |
| Medium | Images generation and editing accept `output_format: "gif"`, optional sibling fields `frame_count` (2–16) and `frame_duration_ms` (20–2000), and can return per-image `generation_id` and `image_metadata` (`f9e7b19df8`, `0bfb8467da`). | GIF and bounded frame controls are forwarded in sync and async. Availability depends on backend rollout. The response model already preserves these additive fields. |
| Medium | Plugin recommendations can send `includeInstalled=false` and installed-plugin discovery can send `includeDisplayAssets=false` (`a46c5be77e`, `de06fd0be4`). | Both optional keywords are exposed. `installed_all()` preserves the display setting across pages. |
| Medium | Responses WebSocket advertises a request size bound in `x-codex-websocket-max-message-bytes` (`ed7ca22bb6`). | Exposed as `max_message_bytes`, enforced before sending in sync and async. Callers own transport selection. |
| Later | Hosted file uploads gained an optional `codex_thread_id` alongside other hosted metadata (`da279f6fd4`). | The generic file-upload path still uses its existing contract. Add hosted context only as an explicit option when exposing that workflow. |
| Later | Experimental `POST /accounts/switch-workspace-token` exchanges a ChatGPT access token for one scoped to another workspace (`d257beb16a`). | Keep this separate from passing an account ID in a header. Any future wrapper needs user/workspace claim validation and an explicit credential lifecycle. |
| Later | Native cloud gRPC now includes thread listing/history, activation, submission/interruption and metadata mutations alongside Resume/Attach. | This warrants a separate transport design. Current SDK cloud helpers are HTTP JSON. Source inspection alone does not establish an available production gRPC origin. |

The existing search wrapper already forwards `literature_search_query` through
its raw `commands` mapping (`aa854dabf5`), so it needs at most a documented
example. Multipart `POST /transcribe` in the Rust backend client uses the
route already exposed by the SDK. Realtime caller-owned channels and
`existingCall` are app-server/Core integration changes. Statsig bootstrap is
an internal feature-bootstrap route. Request-country and optionally injected
Apps tool results depend on trusted harness state and transport handling, so
they are outside the ordinary SDK parameter additions.

The signed archive contract test uses the upstream
`codex-rs/plugin-archive-verification/testdata/plugin_archive_signing_v1.json`
vector from the audited commit, including tampered digest and signature cases.

## 2026-10-22 — Codex `7498521d..0eb98b4617`

Compared `openai/codex` from the previously audited
`7498521d288b9b3b96ffba4eedf089d8d6e06a84` to
`0eb98b46176fd41fc285e5e2f82218bf0ccd70f5` (`origin/main`). The local checkout
was updated by fast-forward and has no local changes. This is a source-contract
audit; the packaged Desktop ASAR was not rescanned and no live backend requests
were used to validate the new contracts.

## Scope and method

Reviewed changed production contracts in `codex-rs/codex-api`, `backend-client`,
`core-plugins` remote catalog/search/sharing, `chatgpt` connectors,
`app-server-transport` Remote Control, `login`, cloud tasks, and `cloud-client`.
Searched changed Rust production sources across `codex-rs` for added backend
route literals and checked request builders, response types, and protocol item
changes. Local app-server JSON-RPC methods, CLI flags, and harness policy are
outside this HTTP backend SDK's scope.

## Findings and disposition

| Upstream change | SDK disposition and verification |
| --- | --- |
| WebSocket `response.interrupt` with `response_id` and `mode: discard_partial_items` | Added `connection.interrupt()`. Tracks the active response, checks the acknowledgement ID, rejects failed/unsolicited acknowledgements, and drains both acknowledgement and terminal event before reuse. Closing an unfinished iterator retires the socket. Tests cover cross-thread interruption and completion arriving before acknowledgement. |
| Numeric custom reasoning effort serialized as an unsigned 64-bit JSON number | HTTP Responses and compaction convert parseable numeric effort strings into integers, matching Codex. Existing numbers, named/custom string efforts, and additive dictionary options remain supported. Attribute-based controls retain `context`. Exported `ReasoningEffort` accepts strings and integers. |
| Messages gain `encrypted_content` and `status`; `phase` gains `partial_answer`; output text gains `annotations`/`logprobs` | Message normalization now retains known replay fields, including `id`, `phase`, and metadata. Content parts and non-message items remain raw. A round-trip test protects opaque fields, empty arrays, `additional_tools`, and `configuration_update`. Local `kind`/`call_id` keys on ordinary messages remain filtered. |
| Installed-plugin pagination always sends `limit`, including scoped requests | Fixed `.plugins.installed(scope=..., limit=...)`; validates and transmits the limit alongside the scope and cursor. Aggregation already rejects repeated cursors. |
| Image edit references allow both `image_url` and `file_id` | Already supported; mixed references are contract-tested. HTTP failures retain the underlying response and headers, including nested ImageGen request IDs. |
| Thread usage and groups gain `native_usage_usd_micros`; plugin release gains `onboarding_skill_name`; new plan names | Existing raw dictionaries preserve additive fields. Contract test distinguishes absent/null/zero/native amounts without estimating them. |
| Base instructions move from the top-level field into developer input messages (`c9253c4977`) | Developer messages are supported, and their explicit IDs/metadata now survive normalization. The OpenAI-shaped `instructions=` argument keeps its existing top-level encoding for compatibility; removing it from Codex's own request struct does not establish backend rejection. No claim of live equivalence or retirement of the old field is made. |
| Responses serializes `model`, `stream`, `service_tier` before large input (`ed0cc1a4ab`) | Values already supported; ordering is an upstream gateway optimization, not a newly required parameter. |
| Provider-specific model catalog URLs and plugin product SKU become configurable | Provider/gateway configuration is outside the SDK's fixed ChatGPT backend routing. Catalog query overrides and plugin `codex` product headers remain supported. |
| Realtime transcript handling, shared HTTP/network policy, proxy fallback, file PUT retries, OAuth storage/provenance changes | Existing endpoint paths and request schemas remain compatible. These client implementation/policy changes do not add required backend parameters. Realtime events and WebSocket envelopes remain raw. |
| Native cloud ThreadService `Resume` and live `Attach` | **Inventory, unsupported.** Separate HTTP/2 gRPC/protobuf transport, not an HTTP JSON endpoint or app-server JSON-RPC. Upstream requires a caller-supplied trusted origin and explicitly does not establish production ingress. Do not guess a URL or send these payloads through the SDK's JSON transport. |

Relevant source locations at the audited commit:

- `codex-rs/codex-api/src/common.rs`
- `codex-rs/codex-api/src/endpoint/responses_websocket.rs`
- `codex-rs/core/src/client.rs` and `core/src/context/base_instructions.rs`
- `codex-rs/protocol/src/models.rs`
- `codex-rs/core-plugins/src/remote.rs`
- `codex-rs/backend-client/src/client/thread_usage.rs`
- `codex-rs/cloud-client/README.md`, `src/lib.rs`, and `src/wire.rs`

No new HTTP route in the reviewed backend families requires a new SDK resource.
The native gRPC surface is explicitly tracked above. Earlier Desktop-only
coverage and exclusions remain as recorded in `desktop-endpoint-inventory.md`.

## Validation

Durable behavioral contracts added by this audit live in
`tests/general/test_codex_source_contracts.py`. Existing local contract tests
are also run; tests using the authenticated `client` fixture are excluded from
the local-only run. No transient diagnostic tests are retained in
`tests/agentic/`, and no backend mutation or inference is performed by these tests.

Result: **310 passed, 12 live tests deselected**. Ruff's correctness rules
(`E4`, `E7`, `E9`, `F`, Python 3.9 target) and `git diff --check` also pass for
the changed Python files. The broader Ruff style rules report existing issues
in these modules and are not a clean project baseline.
