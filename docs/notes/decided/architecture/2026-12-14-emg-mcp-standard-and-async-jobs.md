---
title: EMG-MCP Standard and Async Job Executor
doc_type: architecture
module: ad-growth
topic: mcp-standard
status: stable
created: 2026-12-14
updated: 2026-12-14
owner: self
source: human+ai
---

# EMG-MCP Standard and Async Job Executor

## Problem

AD-Growth exposed 48 local stdio-only FastMCP tools. That shape blocked Sage and desktop hosts from using the production service, created a second DuckDB writer risk, and gave long-running radar/data/multimodal jobs no safe way to survive a host-side 60-second tool timeout. The implementation also had to remain deterministic under FastAPI `TestClient`, whose per-request temporary event loops can close between adjacent calls.

## Decision

Implement v4.7 as an in-process Streamable HTTP `/mcp` gateway over the official `mcp==1.30.0` FastMCP registry. Keep the stdio surface as a lazy dual-mode composition root: local offline stdio or a zero-local-DuckDB remote proxy. The `mcp` registry is assembled only when local mode or an in-process HTTP gateway explicitly accesses it, so console-script remote mode never opens DuckDB. When embedded in FastAPI, composition accepts the application store/classifier/enricher/notifier, keeping one shared runtime dependency set per process. Keep inbound MCP role tokens in a dedicated encrypted `mcp_role_tokens` table, separate from the eight external provider credentials.

Expose exactly 51 tools in six job toolsets. Add `list_available_mcp_toolsets`, read-only `get_mcp_job_status`, and operator-only `cancel_mcp_job`. Seven heavy tools use bounded synchronous execution with a 45-second default budget. Timeout returns `ACCEPTED_ASYNC_RUNNING` while the job continues.

Own asynchronous execution in `McpJobRegistry` through a dedicated background event-loop thread. Do not bind shielded jobs to the request event loop. Synchronous tool callables are offloaded so they cannot starve that loop. The registry enforces four concurrent heavy jobs, a 200-record ring, 60-minute terminal TTL, and owner-role isolation.

## Alternatives considered

1. **Official FastMCP HTTP mount only**: rejected because role-aware tool filtering, encrypted MCP-token administration, manifest metadata, and bounded async handoff need gateway-level control.
2. **Per-request `asyncio.create_task`**: rejected because test and production event-loop lifecycles differ; cancellation would depend on client behavior rather than an explicit job contract.
3. **A durable queue or second worker process**: rejected for v4.7 because embedded DuckDB is single-writer and the operational target is one container. The in-process registry is a bounded contract, not a distributed queue.
4. **Mixing MCP tokens into the provider credential vault**: rejected because inbound operational credentials and outbound provider keys have different rotation, RBAC, and blast-radius boundaries.

## Consequences

Remote hosts receive a stable canonical URL and can reduce context exposure by job role. Fast tasks keep their original synchronous responses. Slow tasks do not lose purchased provider work when the HTTP response times out. Cancellation is immediate at the job-contract level, but Python cannot kill a synchronous worker thread already inside a blocking call; operators must treat cancellation as preventing further waiting and lifecycle tracking rather than guaranteed thread termination. A future durable queue can replace the registry without changing the public envelope.
