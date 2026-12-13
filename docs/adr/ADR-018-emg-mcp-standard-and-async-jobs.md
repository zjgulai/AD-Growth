---
title: ADR-018 EMG-MCP Standard and Async Jobs
doc_type: architecture
module: ad-growth
topic: mcp-standard
status: stable
created: 2026-12-14
updated: 2026-12-14
owner: self
source: human+ai
---

# ADR-018: EMG-MCP Standard, In-Process Gateway, and Registry-Owned Async Jobs

- Status: Accepted
- Decision: productize the 48-tool local FastMCP surface as exactly 51 tools behind canonical production URL `https://aigc.sagegogo.com/mcp`, using an in-process FastAPI Streamable HTTP gateway, six job toolsets, three-role encrypted token RBAC, resources/prompts, a zero-local-DuckDB stdio remote proxy, and bounded async handoff owned by a dedicated registry event loop.
- Consequences: Sage, LobsterAI, Cursor, and Claude Code can mount role-scoped subsets without opening the production DuckDB file locally. Long-running heavy jobs survive the 45-second synchronous response window and remain queryable through a read-only polling tool. The registry is deliberately in-memory and single-process; horizontal scaling would require a future durable queue and a separate DuckDB write-consistency design.

## Context

v4.6 ended with 48 FastMCP tools available only through local stdio. That forced desktop hosts to share the server filesystem or run a second local process with direct DuckDB access. It also conflicted with ADR-008's single-writer embedded DuckDB model. Sage has an external-tool timeout budget of roughly 60 seconds, while Entry-C radar, budgeted collection, multimodal enrichment, VoC ingestion, and executive export can exceed that window after provider fees have already been committed.

The production canonical URL is `https://aigc.sagegogo.com/mcp`. It is intentionally distinct from `https://ad.sagegogo.com/mcp/`, which belongs to the AD-Agent knowledge-base retrieval preset. Inbound `MCP_ADMIN_TOKEN`, `MCP_OPERATOR_TOKEN`, and `MCP_GUEST_TOKEN` are operational credentials and must not enter the eight-entry external provider `PROVIDER_KEY_SPECS` contract.

## Decision details

1. **Official SDK plus thin gateway**: keep official `mcp==1.30.0` and `FastMCP` as the tool registry. Do not introduce the unrelated third-party `fastmcp` package. `ad_growth/mcp_http_router.py` implements the JSON-RPC methods needed by hosts and preserves control over RBAC, toolsets, context headers, errors, and async handoff.
2. **Exact catalog contract**: the registry contains 51 tools: the existing 48 plus `list_available_mcp_toolsets`, `get_mcp_job_status`, and `cancel_mcp_job`. Every tool has complete annotations. Six concrete resources and four SOP prompts describe runtime state without exposing secrets.
3. **Role/toolset containment**: explicit toolset selection returns the selected union plus the three always-visible core meta/job tools. Guests may call read-only tools, operators may execute bounded writes and collections, and admins control global configuration, notification, preset, and AD-Agent mutation surfaces.
4. **Token separation**: MCP role tokens use a dedicated encrypted `mcp_role_tokens` table with `web_vault > env > empty` resolution. Admin APIs return at most a masked preview; operator and guest receive 403. Query-string tokens are always rejected.
5. **Async handoff**: the seven heavy tools run with a default 45-second budget. `X-MCP-Prefer-Async` forces immediate acceptance and `X-MCP-Wait-Budget-Sec` is clamped to `[0, 50]`. Timeout returns `ACCEPTED_ASYNC_RUNNING` as a non-error tool result while the shielded job continues.
6. **Registry-owned loop**: `McpJobRegistry` owns a daemon event-loop thread so jobs do not depend on the lifecycle of a request loop. This is required for deterministic behavior in both production Uvicorn and `TestClient` usage patterns. The registry caps running jobs at four, retains at most 200 records, expires terminal jobs after 60 minutes, and isolates output by owner role.
7. **Transport matrix**: remote clients use `POST /mcp`; stdio-only desktop hosts use `ad-growth-mcp-proxy --remote https://aigc.sagegogo.com/mcp`; offline development can still use local stdio with `MCP_TOOLSETS` filtering. `mcp_server.py` lazily assembles the heavy local registry only when local mode or the in-process gateway accesses it, so console-script remote mode never opens DuckDB. When embedded in FastAPI, composition accepts the application store/classifier/enricher/notifier, keeping one shared runtime dependency set per process.
8. **Patrol/report/docs closure**: `daily_patrol.py` accepts `entry_c_radar` and purges expired markdown cache. The executive report includes strategic conflicts, the rollback ledger, and geo-DiD attribution-inflation evidence. `docs/MCP_STANDARD_v1.md` is the protocol authority.

## Non-goals

- No distributed queue, cross-process job recovery, or multi-worker MCP execution in v4.7.
- No automatic ad-account writes or publishing authority. MCP remains decision support.
- No plaintext or masked secret material in tools, resources, prompts, manifests, or logs.
- No reuse of the AD-Agent knowledge-base endpoint.

## Validation contract

`tests/test_step21_v47_mcp_standard.py` covers the exact 51-tool catalog, annotations, resources, prompts, initialize/ping/toolset filtering, three-role RBAC, encrypted token rotation, zero-DuckDB proxy forwarding, patrol cache purge, report sections, env/README consistency, line/style budgets, inline `csv_text`, bounded async completion, cancellation, role isolation, and queue capacity. Release evidence must also include full pytest, compileall, all ten frontend `node --check` runs, Docker Compose config, Kander delivery check, Impeccable comparison, secret scan, and the desktop/mobile browser matrix.
