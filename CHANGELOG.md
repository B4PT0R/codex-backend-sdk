# Changelog

All notable changes to this project will be documented in this file.

## [0.7.0] - 2026-12-19

- Add regional history, notes, feedback sharing, workspace token exchange, thread-linked uploads, gateway usage and organization messages, and inference timing.
- Expose 16 Cloud ThreadService methods as raw protobuf RPCs, a dedicated fork adapter (`cloud` extra), and WebSocket initialization. These contracts were tested with simulated transports.
- Support Codex summary delivery and expose request IDs and model refresh hints on streams.
- Add opt-in `VideoReader` for local, on-demand FFmpeg extraction via a standard function tool.
- Add inline audio and timestamped image sampling helpers for Astra; document Live H.264 negotiation.
- Match openai-python 3.74.1 signatures for Responses storage routing and image edit moderation; reject unsupported overrides explicitly.

## [0.6.2] - 2026-12-01

- Match the public `responses.compact` signature for `safety_identifier`; reject non-null values explicitly before Codex transport in both clients.
- Declare dependency minimums without unnecessary upper bounds.

## [0.6.1] - 2026-11-24

- Audit synchronous and asynchronous signatures against `openai-python` 3.59.0.
  Responses create and parse accept the new `background_options` keyword and
  explicitly reject non-null values on the Codex backend.
- Support Codex prompt-cache TTL and preserve terminal status, partial output
  and usage for incomplete Responses. WebSocket connections honor the
  advertised outbound request size limit.
- Support animated GIF generation and editing with optional frame controls.
- Expose plugin discovery filters and verify signed plugin archives before
  returning them, writing them to disk or extracting them.

## [0.6.0] - 2026-11-14

### Added
- First-class `AsyncOpenAI` / `AsyncCodexClient` resource tree with native
  async HTTP, SSE, OAuth, Responses WebSocket, Realtime, Live, Remote Control,
  file streaming, retry, cancellation, and cleanup behavior.
- Deterministic generation and drift checking for async resource mirrors.

### Changed
- Track the current `openai-python` response and image method signatures while
  continuing to reject backend-unsupported options explicitly.

### Fixed
- Accept repeated WebSocket handshake headers such as multiple `Set-Cookie`
  fields without failing connection setup.

## [0.5.9] - 2026-10-24

### Added
- OAuth transcription-only primary Realtime WebSocket with JSON events,
  context-managed cleanup, bounded socket timeout, and no automatic audio replay.
  Verified with synthetic PCM16LE mono 24 kHz speech, no developer API key.

### Documentation
- Distinguish verified Realtime transcription from the legacy batch route's
  current HTTP 403 responses; OAuth success does not establish quota coverage.

## [0.5.8] - 2026-10-22

### Added
- Responses WebSocket `interrupt()` with active-response tracking,
  acknowledgement validation, and draining before socket reuse.
- Source compatibility audit against Codex `0eb98b4617`, with native cloud
  gRPC Resume/Attach explicitly inventoried as unsupported.

### Fixed
- Preserve message IDs, status, phase, encrypted content, and backend metadata
  when replaying Responses history; retire abandoned WebSocket streams.
- Serialize numeric custom reasoning effort strings as unsigned 64-bit JSON
  integers and preserve reasoning context on attribute-based controls.
- Send and validate installed-plugin pagination limits with scoped requests.

## [0.5.7] - 2026-10-22

### Fixed
- Discover the latest stable Codex CLI version over credential-free HTTPS for
  model catalogs instead of sending a stale fixed version that can hide models.
  Share a 24-hour process cache, retain a verified fallback on registry failure,
  and allow an explicit `extra_query` version without registry access.
- Keep catalogs fetched with custom request options out of the default cache.

## [0.5.6] - 2026-10-22

### Fixed
- Preserve an absent or null `input_tokens_details.cached_tokens` as `None`
  instead of inventing a zero. Explicit API-reported zero remains zero, so
  consumers can exclude unmeasurable calls from cache statistics without
  confusing them with measured cache misses. The SDK computes no cache rate
  or moving average.

## [0.5.5] - 2026-10-22

### Added
- Added `client.responses.turn()` for ephemeral sticky routing within one logical
  HTTP Responses turn, isolated across concurrent turns and invalidated when
  authentication or cache affinity changes.

### Changed
- Forward Realtime model identifiers unchanged instead of maintaining a local
  allowlist. Newly available Codex models, including `gpt-live-1.1`, no longer
  require an SDK update; the backend determines availability and authorization.

### Fixed
- Supply the HTTP `session-id` cache-affinity header from `prompt_cache_key`
  unless an explicit request or client header already sets it.
- Route reset-credit requests through the authenticated WHAM API.
- Preserve backend remote-compaction errors and close the response stream.
- Align the exported package version with the distribution metadata.

## [0.5.4] - 2026-09-24

### Fixed
- Preserve a bounded backend response body in raised HTTP errors so callers can
  diagnose rejected requests without reconstructing the transport call.

## [0.5.3] - 2026-09-18

### Added
- Added the OpenAI-shaped `client.live.create(...)` and
  `client.live.sideband.connect(...)` surfaces over the existing Codex OAuth
  Realtime v3 transport, including the public response shape and lazy
  sideband context-manager idiom.
- Added current Codex workspace usage, task-usage, turn-estimate, plugin/skill
  analytics, and reset-credit history resources discovered by the refreshed
  source scan.
- Added the current Desktop plugin home feed and explicit plugin/skill
  enable-disable mutations.

### Changed
- Updated the compatibility baseline to `openai-python` 3.16.1 while retaining
  the additive low-level `client.realtime` API.
- Reconciled the endpoint inventory with the refreshed Codex and official
  Desktop checkouts, and tightened validation of plugin catalog responses and
  pagination state.

## [0.5.1] - 2026-08-14

### Fixed
- Preserve ordered nonopaque remote-compaction output items instead of rejecting
  any response containing more than the required opaque compaction anchor.

## [0.5.0] - 2026-08-13

### Added
- Added an OAuth-authenticated Realtime v3 sideband connection for client-managed delegation and control events.

### Changed
- Made Realtime explicitly v3-only: `create_v3()` now owns the complete Codex call contract, while the separately billed API-key Voice v2 helpers were removed.
- Migrated `client.responses.compact(...)` from the retired `/responses/compact`
  route to explicit remote compaction v2 over `/responses`, preserving the
  public SDK surface.

### Fixed
- Added the required `session-id` and `thread-id` headers to Realtime v3 call creation, generating fresh UUIDs unless callers provide stable correlation IDs.
- Preserved backend-reported prompt-cache write tokens in Responses usage.
- Added the remote-compaction-v2 trigger, beta feature, request metadata, SSE
  collection, output validation, and token-usage handling required by the
  current Codex OAuth backend.

## [0.4.0] - 2026-08-10

### Added
- Added a dedicated `client.chatgpt` product namespace covering Desktop
  conversations, projects, files, search, pins, shares, GPTs, account/session,
  models, voice, Sentinel, writing blocks, Apps, connectors, and external
  actions while keeping private schemas raw where appropriate.
- Added Codex cloud resources for detailed usage, tasks/turns/logs, environments,
  machines, repositories/branches, profiles, managed preferences, workspace
  messages, and worktree-snapshot uploads.
- Added the complete independent-server and account-authorized discovery sides
  of Remote Control, including enrollment, pairing, client management, and the
  cursor-aware protocol-v3 WebSocket transport.
- Added hosted Apps MCP, remote plugin catalogs, installation and workspace
  sharing contracts, skill detail, and bounded safe materialization of signed
  plugin, skill, and curated archives.
- Added the Codex Responses WebSocket transport and structured alpha Web Search
  commands, both verified live with reusable/continuation behavior.
- Added browser-callback and device-code Codex OAuth login, explicit remote
  token revocation, connector-scope-preserving refresh, and optional workspace
  selection guards.
- Added guarded Realtime v3 support for the confirmed `gpt-live-1-codex` and
  `gpt-live-1-boulder-alpha` snapshots, plus typed subscription-backed ChatGPT
  pronunciation synthesis with in-memory and persisted output forms.
- Added optional image-edit masks from URLs, base64 data URLs, or uploaded file
  IDs, verified against the authenticated Codex backend.
- Added automated signature drift checks against `openai-python` 2.53.0 and an
  audited compatibility matrix for every common exposed resource.

### Changed
- Grouped surfaces by backend ownership: OpenAI-shaped Codex APIs remain on the
  top-level client, Codex-specific capabilities live under `client.codex`, and
  official-Desktop product APIs live under `client.chatgpt`.
- Preserved the original connector scopes during OAuth refresh instead of
  accidentally narrowing the grant.
- Aligned image editing with `openai-python` by exposing the singular `image`
  parameter while translating it to the Codex backend's `images` array.
- Forwarded official Responses and Models request options that were previously
  accepted but ignored, normalized official image file inputs, and made
  unsupported Files, image-format, streaming, and transcription controls fail
  explicitly instead of degrading silently.

### Documentation
- Reworked the README as a progressive usage guide from Responses and context
  compaction through Codex cloud and ChatGPT product integrations, with an
  explicit map of `client`, `client.codex`, and `client.chatgpt` ownership.
- Added a dedicated API reference covering the complete public resource tree,
  supported parameters, return shapes, validation, and transport behavior.
- Reconciled all production networking modules in the current Codex checkout
  and every concrete HTTP call site in the extracted official Desktop bundle.
- Added an endpoint coverage matrix with live, contract, and explicit exclusion
  status; no useful route remains unclassified in the audited snapshot.
- Documented why commercial/admin, attestation, reporting, telemetry, personal
  access token, and Desktop device-key enrollment surfaces remain excluded.

### Tests
- Expanded behavioral and request-contract coverage to 221 tests and recorded
  read-only live probes separately from stateful or user-interactive contracts.

## [0.3.10] - 2026-07-17

### Added
- Added typed Codex rate-limit reset credit listing and explicit idempotent consumption through `client.codex.rate_limit_reset_credits`.
- Added ChatGPT-authenticated image generation and editing through `client.images.generate(...)` and `client.images.edit(...)`, returning typed base64 image data from the Codex backend.

### Documentation
- Documented that image generation uses the ChatGPT Codex backend rather than the separately billed Platform image endpoint, and that consuming reset credits mutates account quota state.
- Documented the verified Codex JSON image-edit contract using ordinary URLs or base64 data URLs.

### Tests
- Added behavioral coverage for credit payloads, redemption validation, image request construction, defaults, URL normalization, and typed responses; verified read-only credit listing plus real image generation and editing against the authenticated backend.

## [0.3.9] - 2026-07-17

### Fixed
- Detect anonymous audio buffers by their file signature before ChatGPT transcription uploads, correcting filenames and MIME types when callers provide misleading generic names such as `audio.mp3` for WAV data.
- Restored reliable `AIClient.audio_to_text(bytes)` integration with `/backend-api/transcribe` without requiring callers to understand multipart backend constraints.

### Tests
- Added regression coverage for WAV buffers carrying an incorrect `.mp3` name and verified the complete Codex Agent transcription path against the real ChatGPT backend.

## [0.3.8] - 2026-07-17

### Changed
- Routed `client.audio.transcriptions.create(...)` through the ChatGPT-native `/backend-api/transcribe` endpoint instead of the billable Platform `/v1/audio/transcriptions` endpoint.
- Preserved the OpenAI-shaped `json` and `text` response behavior used by Codex Agent while rejecting unsupported streaming, timestamp, speaker, chunking, SRT, and VTT options explicitly.
- Added a reusable raw ChatGPT multipart request helper to the client transport.

### Documentation
- Clarified that embeddings still use the OpenAI Platform endpoint and its developer-account quota, while batch transcription now uses the authenticated ChatGPT backend.

### Tests
- Added coverage for ChatGPT transcription routing, account authentication headers, text responses, and unsupported parameters.

## [0.3.7] - 2026-07-17

### Added
- Added typed Realtime call results through `RealtimeCallResponse.answer_sdp` and `RealtimeCallResponse.call_id`.
- Added Codex AVAS session payload support, including automatic removal of the server-generated session `id` and the required `quicksilver` query parameters.

### Documentation
- Documented that the ChatGPT-authenticated Codex WebRTC route is experimental and rollout-dependent, while the public Realtime WebSocket route still requires a developer API key.

### Tests
- Added coverage for SDP response parsing, call ID validation, AVAS payload construction, and invalid session payloads.

## [0.3.6] - 2026-07-11

### Added
- Added Voice v2 WebSocket headers through `client.realtime.websocket_headers(...)`, using the API key stored by OAuth when available or `OPENAI_API_KEY` as a fallback.
- Added `authenticate(force=True)` for explicit interactive reauthentication.

### Changed
- ChatGPT OAuth now attempts the same optional ID-token-to-API-key exchange as Codex CLI and persists the result in the official `OPENAI_API_KEY` auth field.
- Removed the legacy `request_api_key` authentication option; API-key acquisition is now an internal OAuth concern and never prevents regular Codex login.

### Tests
- Added coverage for forced authentication and Realtime credential selection/error behavior.

## [0.3.5] - 2026-05-18

### Fixed
- Preserved `usage` on `client.responses.compact(...)` results so `CompactedResponse` exposes backend token accounting.

### Tests
- Added coverage to verify compact responses retain `input_tokens`, `output_tokens`, and `total_tokens`.

## [0.3.4] - 2026-05-15

### Added
- Added `authenticate(interactive=False)` to allow non-interactive credential checks without triggering the browser OAuth flow.
- Added `client.authenticated` for simple auth-state introspection.
- Added `client.account_info()` to expose safe non-secret account metadata (`authenticated`, `account_id`, `email`, `plan_type`).

### Documentation
- Documented the non-interactive authentication helpers in `README.md`.
