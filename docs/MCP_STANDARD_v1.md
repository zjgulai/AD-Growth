---
title: AD-Growth EMG-MCP v1.0 Standard
doc_type: api
module: ad-growth
topic: mcp-standard
status: stable
created: 2026-12-14
updated: 2026-12-15
owner: self
source: human+ai
---

# AD-Growth EMG-MCP v1.0 Standard

## 1. Identity and domain separation

Canonical production MCP URL: `https://aigc.sagegogo.com/mcp`.

Product identity:

```json
{
  "product_slug": "ad_growth",
  "display_name": "AD-Growth 双脑增长与数据枢纽",
  "server_name": "Momcozy-AD-Growth",
  "version": "4.9.0-live-autopilot",
  "mcp_protocol_version": "2025-03-26"
}
```

Hard separation rule: `aigc.sagegogo.com/mcp` is the 投放诊断/雷达/合规/数据路由引擎. `https://ad.sagegogo.com/mcp/` is the separate AD-Agent advertising knowledge-base retrieval preset. Clients, manifests, documentation, and host templates must not mix or overwrite those services.

## 2. Transport matrix

| Transport | Endpoint or command | Use case | DuckDB behavior |
|---|---|---|---|
| Streamable HTTP | `POST/GET/DELETE /mcp` | production remote hosts | shares the FastAPI process store and `DB_WRITE_LOCK` |
| stdio remote thin proxy | `python mcp_server.py --remote https://aigc.sagegogo.com/mcp` | desktop MCP hosts that require stdio | never imports or opens local DuckDB |
| local offline stdio | `python mcp_server.py --toolsets core,meta_ops` | offline development | opens the configured local DuckDB store |

The proxy accepts newline-delimited JSON-RPC on stdin, forwards each frame to remote `/mcp`, writes only JSON-RPC responses to stdout, and writes diagnostics only to stderr. It attaches `Authorization: Bearer ${AD_GROWTH_MCP_TOKEN}` and optional `X-MCP-Toolsets`.

## 3. Streamable HTTP contract

`POST /mcp` accepts a single JSON-RPC 2.0 object or a batch array of at most 16 messages. The transport is fail-closed at a 12MB request-body cap and a 4MB serialized-response cap. Authenticated principals are limited to 120 JSON-RPC messages per minute; resource-intensive tools are additionally limited to 12 calls per minute per principal and tool. Exceeding these guards returns explicit `ERR_MCP_BODY_TOO_LARGE`, `ERR_MCP_BATCH_TOO_LARGE`, `ERR_MCP_RESPONSE_TOO_LARGE`, or `ERR_MCP_RATE_LIMITED` errors rather than silent truncation.

Implemented methods:

- `initialize`
- `ping`
- `tools/list`
- `tools/call`
- `resources/list`
- `resources/read`
- `prompts/list`
- `prompts/get`

Notifications without `id` return HTTP 202. `initialize` returns capabilities for tools, resources, and prompts and emits `Mcp-Session-Id`. `GET /mcp` returns an SSE keepalive stream when the client sends `Accept: text/event-stream`; ordinary GET requests return a compact discovery document. `DELETE /mcp` closes the logical session.

Toolset selection can be supplied by `?toolsets=core,meta_ops` or `X-MCP-Toolsets: core,meta_ops`. When omitted, all 58 tools subject to role visibility are returned. When present, the response is the selected union plus the always-visible core tools.

## 4. Tool count and toolsets

The registry contains exactly 58 tools: the v4.7 51-tool catalog plus four Brand Guard / Competitor Aff intelligence tools and three v4.9 live autopilot tools.

| Toolset | Count | Purpose |
|---|---:|---|
| `core` | 10 | discovery, async jobs, runtime read models, L0 reconciliation status |
| `meta_ops` | 10 | Meta operating loop |
| `creative_compliance` | 9 | creative intelligence and compliance |
| `omnichannel` | 9 | Amazon, creators, SKU health, Exa/TikHub live autopilot |
| `causal_defense` | 7 | causal incrementality, executive snapshot, Monid live SERP |
| `data_hub_admin` | 13 | data router, radar, admin writes, AD-Agent bridge |
| **Total** | **58** |  |

Always-visible tools in explicit bundles:

- `list_available_mcp_toolsets`
- `get_mcp_job_status`
- `cancel_mcp_job`

Every tool must expose the four boolean annotations `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`. Heavy tools also carry `_meta.supportsAsyncHandoff=true` in the FastMCP registry.

## 5. Authentication and RBAC

When `AUTH_ENABLED=true`, `/mcp`, `/api/v4/mcp-manifest`, `/api/v4/mcp-tokens`, and `/.well-known/mcp.json` require one of:

1. `Authorization: Bearer <MCP_ADMIN_TOKEN|MCP_OPERATOR_TOKEN|MCP_GUEST_TOKEN>`
2. `X-MCP-Token: <token>`
3. a valid signed `ad_growth_session` cookie

`?token=` and `?access_token=` are rejected with HTTP 401 before authentication. Token comparison uses `hmac.compare_digest`. If no valid credential exists, the endpoint fails closed with 401.

Roles are ordered `guest < operator < admin`. A role may call tools requiring its own role or a lower role. Forbidden calls return an MCP tool result with `isError=true` and a JSON payload containing `status=ERR_MCP_FORBIDDEN_ROLE`; they do not become HTTP 500 responses.

`reconcile_third_party_orders_csv` is dynamically elevated from guest-readable status queries to operator when `csv_path`, `csv_text`, or `reset=true` is supplied.

v4.8 adds two dynamic rules. `uncloak_and_attribute_suspicious_ad_url` is guest-only in static zero-network mode and becomes operator when `allow_network=true`. `analyze_competitor_affiliate_landscape` is guest only for a pure stored-summary call with empty `csv_text`, `refresh=false`, and a finite numeric `max_cost_usd` exactly equal to `0.0`; positive or negative cost, malformed/non-finite cost, CSV input, or refresh all fail closed to operator.

## 6. MCP token vault

Operational MCP tokens are independent from the nine external provider keys. They are stored in the dedicated DuckDB table `mcp_role_tokens` with the same `enc:v1:<nonce>:<ciphertext>:<hmac>` envelope as the provider credential vault. Runtime priority is `web_vault > env > empty`.

`/api/v4/mcp-tokens` is admin-only. Admin may save or rotate role tokens and can see at most a masked preview. Operator and guest receive 403 and never receive plaintext or mask material.

## 7. Resources

Six zero-secret resources are exposed:

1. `adgrowth://config/active`
2. `adgrowth://skus/trust-facts`
3. `adgrowth://hub/triggers`
4. `adgrowth://action-logs/rollbacks`
5. `adgrowth://catalog/connectors`
6. `adgrowth://standard/emg-mcp-v1`

All resources return JSON text and must not include plaintext or masked credential material.

## 8. Prompts

Four SOP prompts are exposed:

1. `morning-patrol(market, daily_budget_usd)`
2. `competitor-raid(competitor, market)`
3. `voc-counter(topic, market)`
4. `causal-arbitration(market)`

Prompt responses use standard MCP `messages` with user-role text content.

## 9. Bounded sync-to-async heavy-job handoff

Nine heavy tools support async handoff:

- `run_entry_c_micro_cent_radar`
- `execute_budget_guarded_data_collection`
- `ingest_free_youtube_reddit_voc_to_counter_pack`
- `ingest_and_analyze_ads`
- `enrich_video_or_image_ad`
- `export_weekly_executive_snapshot`
- `mine_competitor_negative_reviews_to_counter_pack`
- `scan_offsite_brand_bidding_violations`
- `analyze_competitor_affiliate_landscape`

Wait budget resolution:

1. Default: `45.0` seconds.
2. `X-MCP-Prefer-Async: true`: `0.0` seconds.
3. `X-MCP-Wait-Budget-Sec`: parsed float clamped to `[0.0, 50.0]` seconds.

The gateway executes the job with `asyncio.wait_for(asyncio.shield(job), timeout=wait_budget)`. Completion inside the budget returns the original synchronous tool output unchanged. Timeout returns `isError=false` with this envelope:

```json
{
  "status": "ACCEPTED_ASYNC_RUNNING",
  "job_id": "job_...",
  "tool_name": "...",
  "waited_sec": 45.0,
  "poll_tool": "get_mcp_job_status",
  "recommended_wait_up_to_sec": 15.0,
  "message": "任务超过单次同步等待窗口仍在后台安全执行，请调用 get_mcp_job_status 获取最终结果。"
}
```

The shielded job continues in a registry-owned background event loop. This design survives per-request event-loop shutdown in tests and preserves production behavior under single-loop Uvicorn.

## 10. Job status, cancellation, and capacity

`get_mcp_job_status(job_id, wait_up_to_sec=15.0)` is guest-readable and `readOnlyHint=true`. `wait_up_to_sec` is clamped to `[0.0, 20.0]`. It returns `COMPLETED` with the full result when the job finishes inside the wait window, otherwise the current `RUNNING` state.

`cancel_mcp_job(job_id)` requires operator and is idempotent. It marks running jobs `CANCELLED`.

Capacity and retention:

- at most 4 heavy jobs in `RUNNING`
- excess admission returns `ERR_MCP_JOB_QUEUE_FULL`
- at most 200 records in the memory ring
- terminal jobs expire after 60 minutes
- lower roles cannot read or cancel jobs owned by higher roles

## 11. Context headers

`X-Sage-Actor` and `X-Sage-Workspace` are optional host context headers. The gateway stores them in job metadata as `sage_context` so asynchronous output can be attributed without embedding secrets.

## 12. Sage × LobsterAI × desktop-host collaboration

Sage uses the canonical Streamable HTTP endpoint as a remote capability, not as the AD-Agent knowledge base. Sage clients should send `Authorization`, `X-MCP-Toolsets`, `X-Sage-Actor`, and `X-Sage-Workspace`. The latter two are job-attribution context only and must not carry credentials.

LobsterAI may use the same Streamable HTTP endpoint when it supports remote MCP. stdio-only desktop hosts use `ad-growth-mcp-proxy --remote https://aigc.sagegogo.com/mcp --toolsets <preset>`. Cursor and Claude Code can use either the remote URL or the stdio proxy according to their host capabilities.

Host configuration rules:

1. Do not auto-create or overwrite an AD-Agent knowledge-base entry.
2. Do not use `https://ad.sagegogo.com/mcp/` for AD-Growth tools.
3. Keep tokens in the host secret store or environment. Never commit rendered token values.
4. Mount the narrowest job preset first; use all six toolsets only for admin operations.
5. Treat `ACCEPTED_ASYNC_RUNNING` as a successful handoff and poll with `get_mcp_job_status`.

## 13. Public discovery

`GET /api/v4/mcp-manifest` and `GET /.well-known/mcp.json` return the same public manifest. The manifest includes:

- product identity and canonical URL
- domain separation note
- exact tool/resource/prompt counts
- six toolset definitions
- async-job contract
- supported authentication schemes
- Sage, LobsterAI, Cursor, and Claude Code host templates
- `zero_secret_echo=true`

## 14. CSV input compatibility

Core CSV-ingestion tools accept optional `csv_text`. When non-empty, it takes precedence over local `csv_path`, is capped by the same 10MB limit, and is marked `data_source_mode=mcp_csv_text`. This allows remote cloud MCP clients to submit CSV content without requiring access to a workstation filesystem path.

## 15. Eight-dimension acceptance scorecard

A deployment is EMG-MCP v1.0 compliant only when all eight dimensions pass:

| Dimension | Pass criterion |
|---|---|
| 1. Identity and domain isolation | canonical URL, product slug, display name, and AD-Agent separation are consistent everywhere |
| 2. Transport interoperability | remote HTTP, zero-DuckDB stdio proxy, and local offline stdio all complete `initialize` and `tools/list` |
| 3. Catalog exactness | exactly 58 tools, six toolsets, complete input schemas, annotations, resources, and prompts |
| 4. Least privilege | guest/operator/admin visibility and dynamic CSV mutation elevation match the RBAC matrix |
| 5. Secret custody | encrypted token vault, query-token rejection, no plaintext or masked secret in any MCP surface |
| 6. Async resilience | bounded sync handoff, owner-role isolation, cancellation, TTL, and four-job capacity all pass contract tests |
| 7. Self-description | manifest, well-known document, resources, prompts, SKILL.md, and host templates expose the same version and counts |
| 8. Operational evidence | full pytest, compileall, frontend syntax, Compose config, delivery line limits, visual matrix, and secret scan are green |

A release that fails any dimension is not a partial EMG-MCP v1.0 deployment; it remains behind the v4.6 local-stdio compatibility surface until the failing dimension is corrected.

## 16. Operational verification

Minimum contract checks:

```bash
python -m pytest -q
python -m compileall -q ad_growth app.py mcp_server.py daily_patrol.py
for f in $(git ls-files 'static/*.js'); do node --check "$f" >/dev/null; done
docker compose --env-file .env.prod.example config >/dev/null
kander check delivery --base 1bccaf3 --json
```

Browser acceptance must verify `/tools` on desktop and mobile in Light and Dark mode with zero horizontal overflow and zero console errors.
