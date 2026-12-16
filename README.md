# AD-Growth v5.0.0-category-blitz

## v5.0 发布边界

- 32 个纯竞品（16 吸奶器 / 8 内衣 / 8 周边）共用一份注册表，Momcozy 单独作为基准。
- 03 页的 640 条六维沙盘是 **$0 合成语料演练**，不是实时在投广告或落地页实测；没有依据的 CVR 漏损率不展示。只有点击按钮才启动，切页不自动采集。
- 新增 `run_category_blitz_teardown` 与 `generate_category_whitespace_counter_play`，当前共 **60 tools**；支持有界异步工单，反击草案必须经过库存检查和机器合规初筛，发布仍需人工审核。
- `live_tri_key` 全品类流尚未实现，明确拒绝而不伪造数据；已存在的 v4 Entry-C / 品牌保护 / 联盟扫描保留原有真实采集能力和预算控制。
- 周边产品没有独立的库存与事实底座时阻止生成脚本，不把吸奶器 M5/M9 的库存当成洗奶瓶机的库存。
- 导航与沙盘发布必须以浏览器尺寸矩阵、无自动扫描、筛选/取消/抽屉操作及截图验收为准。部署脚本是单容器重建，会有短暂中断，不宣称零停机滚动发布。


> Momcozy dual-brain growth and data-routing OS. Benchmark matrix: Momcozy vs Eufy, Elvie, Medela, and Spectra.

AD-Growth combines maternal ad intelligence, budget governance, causal evidence, compliance review, and cost-controlled data acquisition in one FastAPI/DuckDB application. v4.9 wires the paid Exa, Monid, and TikHub live engines into the existing Data Hub, Brand Guard, and Competitor Aff panels on top of the v4.8.1-craft foundation.

## 可重复浏览器回归

测试依赖与运行入口（本地服务必须使用隔离数据库及空供应商密钥）：

```bash
uv pip install --python .venv/bin/python '.[browser-test]'
```

```bash
.venv/bin/python scripts/verify_category_browser.py --url http://127.0.0.1:8125
```

脚本使用已安装 Chrome，检查三视口×双主题、导航边界/遮挡、无自动扫描、640条演练、分页/取消/抽屉。受保护环境通过进程环境注入 `ADG_BROWSER_USER` / `ADG_BROWSER_PASSWORD`；不要写进源码或命令行参数。
发布脚本必须提供完整的已验收 `ADG_RELEASE_SHA`；`--no-fetch` 仅用于已核对SHA的bundle分发，仍要求本机HEAD及origin/main等于该SHA。

## v4.9 Live Autopilot (Exa + Monid + TikHub)

1. **Nine-key encrypted vault**: `PROVIDER_KEY_SPECS` adds `EXA_API_KEY` (pinned to `api.exa.ai` / `mcp.exa.ai`) to the eight existing provider keys. Secrets remain `enc:v1:` at rest, admin sees only the last four characters, operator/guest see zero masking. Exa verification defaults to local format validation with zero external HTTP; an explicit admin paid probe runs only when the zero-lock is off, the paid-wallet toggle is on, and daily budget allows, then records the actual cost.
2. **Monid paid-wallet gate**: `data_hub_policy.allow_monid_paid_wallet` defaults to `false` and migrates onto existing DuckDB files. `max_cost_zero_lock=true` always wins. A disabled wallet returns `BLOCKED_MONID_PAID_WALLET_DISABLED`; enabling it permits Monid 0-Markup SERP and Exa/TikHub balance spend inside `per_run_cap_usd` and `daily_workspace_cap_usd`. Monid paid SERP requires explicit `MONID_SERP_PROVIDER`/`MONID_SERP_ENDPOINT` settings verified through `POST /v1/inspect`; the client accepts only `status == "COMPLETED"` with a 2xx `providerResponse.httpStatus` and non-empty `output`; non-2xx, non-completed, or null output charges `$0.00`, writes no cache, and returns a readable remediation message.
3. **Three live adapters**: `exa_client.py` calls `POST https://api.exa.ai/search` (auto sends `highlights` + `extras.links`, lite sends only highlights) and `/contents`, preferring the response `costDollars.total`. `monid_client.py` covers `/v1/inspect`, `/v1/run`, `/v1/runs/{runId}`, and `/v1/runs?limit=1`. `tikhub_client.py` uses `/api/v1/youtube/web/search_video` and `/api/v1/youtube/web_v2/get_video_info_v2` to extract description links and promo codes, plus public TikTok creator play/engagement samples (no unverified completion-rate claims).
4. **Brand Guard and Competitor Aff**: Brand Guard waterfall is configured direct paid SERP key, then Monid paid wallet when allowed, then labeled replay/uploaded CSV. Competitor Aff runs Exa semantic search and TikHub YouTube description harvesting in parallel when keys and budget allow, feeding the existing affiliate fingerprint and margin-safe poaching engines. All new sources use slot/provider/parameter-scoped SHA-256 cache keys, persist rows and source evidence, and charge `$0` on cache hits. Business snapshots follow the active workspace slot; vault, policy, and quota ledger stay on the global root DB.
5. **58 EMG-MCP tools**: `exa_discover_competitor_affiliates_and_gaps`, `monid_live_brand_bidding_serp_sweep`, and `tikhub_harvest_youtube_and_creator_signals` are registered with complete annotations, operator role, and async handoff, bringing the catalog to exactly 58 tools. Toolset counts: `core` 10, `meta_ops` 10, `creative_compliance` 9, `omnichannel` 9, `causal_defense` 7, `data_hub_admin` 13.

## v4.8 Brand Guard + Competitor Aff intelligence

1. **Brand Guard**: scans one market per request across US/CA/GB/DE/FR, preserves paid SERP evidence only, statically unwraps nested ad URLs, optionally performs SSRF-guarded network uncloaking, attributes 12+ affiliate networks, separates affiliate hijack/copycat/TM infringement/coupon parasite/legal conquest/review states, and exports UTF-8-BOM enforcement evidence.
2. **Competitor Aff intelligence**: classifies editorial authority, niche creator, paid-search comparison arbitrage, and deal/coupon velocity touchpoints; detects Amazon A10/Levanta blitz, high-commission lock-in, editorial authority gaps, and deal-site inventory dumps.
3. **Margin-safe poaching**: EU plans strip 19% VAT before refund deduction, enforce the 20% net contribution floor, reroute S12_PRO to M5 when inventory is below 90%, and refuse commission escalation when raw capacity is below the 5% floor.
4. **Cost and source discipline**: `max_cost_usd=0.0` remains safe by default; live SERP requires explicit positive budget; CSV, deterministic replay, and built-in sample modes are explicitly labeled rather than disguised as live evidence.
5. **MCP delta (v4.8 baseline)**: the v4.7 51-tool catalog grew to 55 tools; v4.9 carries 58. The two scan tools use async handoff, network uncloak dynamically escalates to operator, and margin-safe poaching brief generation remains guest-readable because it is pure decision support.

## v4.7 EMG-MCP standard

1. **Canonical production URL**: `https://aigc.sagegogo.com/mcp` (`product_slug: ad_growth`, display name `AD-Growth 双脑增长与数据枢纽`).
2. **Hard domain separation**: `aigc.sagegogo.com/mcp` is the 投放诊断/雷达/合规/数据路由引擎; `https://ad.sagegogo.com/mcp/` is the separate AD-Agent advertising knowledge-base retrieval service. Do not mix or overwrite either endpoint.
3. **Tool catalog growth**: v4.7 exposed 51 annotated tools; v4.8 added four Brand Guard / Competitor Aff tools and v4.9 adds three live-autopilot tools, bringing the v4.9 catalog to 58; v5.0 adds two synthetic-category/counter-draft tools for 60. Every tool carries `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`.
4. **Six job toolsets**: clients can reduce context exposure with `?toolsets=` or `X-MCP-Toolsets`; the three core meta/job tools remain visible in every explicit bundle.
5. **Three-role RBAC**: `guest`, `operator`, and `admin` tokens are independent operational credentials. They are never mixed into the eight external provider keys in the Web Credential Vault.
6. **Dual transport**: production uses in-process Streamable HTTP `/mcp`; workstations can use a zero-local-DuckDB stdio thin proxy or the local offline stdio server.
7. **Async heavy-job handoff**: v4.7 used bounded synchronous execution for seven heavy tools; v4.8 adds the two intelligence scans for a current total of nine. The default wait budget is 45 seconds; timeout returns `ACCEPTED_ASYNC_RUNNING` plus a `job_id` while the shielded task continues in the background.
8. **Resources and prompts**: six zero-secret `adgrowth://` resources and four SOP prompts are exposed through both HTTP MCP and the local FastMCP composition root.

## Current v5.0 toolsets

| Toolset | Count | Primary user | Scope |
|---|---:|---|---|
| `core` | 10 | every host | toolset discovery, async jobs, runtime read models, L0 reconciliation status |
| `meta_ops` | 10 | Meta buyer | Meta CSV import, G0-G8, TCPL, budget constitution, action ledger |
| `creative_compliance` | 11 | creative/compliance | competitor creative analysis, synthetic category sandbox, inventory-checked counter drafts, LP mismatch, content packs |
| `omnichannel` | 9 | Amazon/creator operator | Amazon PPC, creator detox, SKU health, profit/inventory gates |
| `causal_defense` | 7 | growth director | geo-DiD, Hill marginal ROAS, T4/fraud defense, executive snapshot |
| `data_hub_admin` | 13 | data/admin | Entry-C radar, data router, VoC ingest, runtime mutation, notification, AD-Agent bridge |
| **Total** | **60** |  |  |

Use `list_available_mcp_toolsets` for the machine-readable exact mapping. Explicit bundles always keep `list_available_mcp_toolsets`, `get_mcp_job_status`, and `cancel_mcp_job` visible.

## Async job contract

Heavy tools (12): `run_entry_c_micro_cent_radar`, `execute_budget_guarded_data_collection`, `ingest_free_youtube_reddit_voc_to_counter_pack`, `ingest_and_analyze_ads`, `enrich_video_or_image_ad`, `export_weekly_executive_snapshot`, `mine_competitor_negative_reviews_to_counter_pack`, `scan_offsite_brand_bidding_violations`, `analyze_competitor_affiliate_landscape`, `exa_discover_competitor_affiliates_and_gaps`, `monid_live_brand_bidding_serp_sweep`, and `tikhub_harvest_youtube_and_creator_signals`.

1. Default wait budget: `45.0` seconds.
2. `X-MCP-Prefer-Async: true` forces immediate async acceptance.
3. `X-MCP-Wait-Budget-Sec` is clamped to `[0.0, 50.0]`.
4. Timeout returns `isError=false` with `status=ACCEPTED_ASYNC_RUNNING`, `job_id`, and polling instructions.
5. Poll with `get_mcp_job_status(job_id, wait_up_to_sec=15.0)`. This tool is `readOnlyHint=true` so hosts can silently long-poll.
6. Cancel with `cancel_mcp_job(job_id)` as `operator` or higher. Cancellation is idempotent.
7. At most four heavy jobs may run concurrently. Excess calls return `ERR_MCP_JOB_QUEUE_FULL`.
8. Job output is owner-role isolated. Lower roles cannot read higher-role results.

## Client configuration

### Remote Streamable HTTP

```json
{
  "mcpServers": {
    "ad-growth": {
      "url": "https://aigc.sagegogo.com/mcp",
      "headers": {
        "Authorization": "Bearer ${AD_GROWTH_MCP_TOKEN}",
        "X-MCP-Toolsets": "core,meta_ops",
        "X-Sage-Actor": "${SAGE_ACTOR}",
        "X-Sage-Workspace": "${SAGE_WORKSPACE}"
      }
    }
  }
}
```

### stdio remote thin proxy

The proxy does not import or open the local DuckDB database. It forwards newline-delimited JSON-RPC to the canonical remote URL.

```json
{
  "mcpServers": {
    "ad-growth": {
      "type": "stdio",
      "command": "python",
      "args": ["/absolute/path/to/AD-Growth/mcp_server.py", "--remote", "https://aigc.sagegogo.com/mcp", "--toolsets", "core,meta_ops"],
      "env": { "AD_GROWTH_MCP_TOKEN": "${AD_GROWTH_MCP_TOKEN}" }
    }
  }
}
```

### Local offline stdio

```json
{
  "mcpServers": {
    "ad-growth": {
      "type": "stdio",
      "command": "python",
      "args": ["/absolute/path/to/AD-Growth/mcp_server.py", "--toolsets", "core,meta_ops"]
    }
  }
}
```

The `/tools` page includes the EMG-MCP host/config generator, live handshake self-test, and admin-only encrypted MCP token rotation.

## Security contract

1. `AUTH_ENABLED=true` protects `/mcp`, `/api/v4/mcp-manifest`, `/api/v4/mcp-tokens`, and `/.well-known/mcp.json`.
2. Accepted credentials are the signed browser session cookie, `Authorization: Bearer <token>`, or `X-MCP-Token`.
3. `?token=` and `?access_token=` are always rejected with 401.
4. MCP role tokens are stored only as `enc:v1` ciphertext in `mcp_role_tokens`; GET returns at most a masked preview to admin.
5. Tools, resources, prompts, manifests, logs, and errors must not contain plaintext or masked provider/MCP secrets.
6. MCP access is decision support only. It does not authorize autonomous ad-account writes or publishing.

## v4.6 data-hub foundation retained in v4.9

1. The encrypted Web Credential Vault encrypts nine external provider keys at rest and resolves runtime priority `web_vault > env > empty`.
2. The executable data router performs `$0` discover/inspect before any paid run, enforces max-cost, shared-pool, per-run, and daily circuit breakers, and uses cache-first zero-cost replay.
3. `/tools` remains the standalone connector navigator with cost comparison, EU fanout estimation, Inspect drawer, credential controls, and the new MCP configurator.
4. Entry-C radar scans cheap metadata first and deep-dives only evergreen winners. YouTube/Reddit VoC ingestion can use the Monid SFT zero-cost shared pool when configured.

## Daily patrol and executive report

Run one unattended patrol without sending webhook traffic:

```bash
python daily_patrol.py \
  --source entry_c_radar \
  --source-target eufy.com \
  --meta-csv data/sample_meta_ads_manager_en.csv \
  --orders-csv data/sample_shopify_orders_healthy.csv \
  --dry-run
```

`--source` accepts `seed_csv`, `csv_file`, `apify_live`, or `entry_c_radar`. Every patrol purges expired Markdown cache entries according to the data-hub TTL and records `expired_md_cache_purged` in the summary. Exit codes remain `0` success, `1` fatal validation/execution error, and `2` completed patrol with active L0 P0-HALT when `--fail-on-p0-halt` is set.

The executive HTML/PDF snapshot now includes a strategic-conflict, rollback-ledger, and geo-DiD causal snapshot section in addition to the dual-caliber KPI, SKU gate, action-ticket, category intelligence, and formula appendix sections.

## Quickstart

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
# equivalent dependency-only path for Docker/CI: pip install -r requirements.txt
cp .env.example .env
pytest
python app.py
```

Open <http://127.0.0.1:8000>. The project works without an LLM key through deterministic replay and deterministic maternal-domain engines. Add `PROXY_BASE_URL` and `PROXY_API_KEY` for live inference.

## Repository map

```text
ad_growth/mcp_catalog_meta.py       60-tool metadata, toolsets, resources, prompts, host templates
ad_growth/exa_client.py             Exa search/contents client with costDollars receipting
ad_growth/monid_client.py           Monid inspect/run/poll client with dual-status zero-charge guard
ad_growth/tikhub_client.py          TikHub YouTube description and creator metrics client
ad_growth/live_autopilot_service.py live budgeted orchestration for Brand Guard and Competitor Aff
ad_growth/autopilot_mcp_tools.py    three v4.9 live autopilot MCP registrations
ad_growth/mcp_http_router.py        in-process Streamable HTTP JSON-RPC/SSE gateway
ad_growth/mcp_auth.py               three-role encrypted MCP token vault and request authentication
ad_growth/mcp_jobs.py               bounded async handoff registry with role isolation
ad_growth/mcp_proxy.py              zero-local-DuckDB stdio remote thin proxy
ad_growth/data_router_voc.py       social-video VoC adapter extracted from the executable data router
ad_growth/mcp_core_ops_tools.py     core + meta_ops tool registration
ad_growth/mcp_intel_admin_tools.py  intelligence/compliance/admin tool registration
ad_growth/brand_bidding_guard.py    Brand Guard verdicts, fingerprints, whitelist and evidence logic
ad_growth/redirect_uncloaker.py     static/network redirect uncloaking with per-hop SSRF guard
ad_growth/competitor_affiliate_intel.py  competitor affiliate classification, signals and poaching math
ad_growth/brand_aff_service.py      shared scan/sample/persist assembly for both intelligence engines
ad_growth/brand_aff_router.py       HTTP boundary for Brand Guard and Competitor Aff routes
ad_growth/brand_aff_mcp_tools.py    four v4.8 MCP tool registrations
mcp_server.py                       <=200-line dual-mode FastMCP composition root
static/tools.html + tools.js         connector navigator
static/mcp_hub.js                    EMG-MCP host/config generator
daily_patrol.py                     unattended patrol CLI
docs/MCP_STANDARD_v1.md             formal EMG-MCP v1.0 protocol specification
```

## Tencent Cloud Docker production quickstart

```bash
cp .env.prod.example .env.prod
openssl rand -hex 32   # paste into SESSION_SECRET; generate separate MCP role tokens
mkdir -p runtime_data && chown -R 10001:10001 runtime_data
docker compose --env-file .env.prod up -d --build ad-growth
curl -s http://127.0.0.1:8100/healthz
```

The default production topology is host-nginx mode: Docker publishes `127.0.0.1:8100` only, and host nginx terminates TLS for `aigc.sagegogo.com`. `/mcp` must disable proxy buffering and use a long read timeout. The app always runs one Uvicorn worker because embedded DuckDB is single-writer.

Production acceptance checklist: `/healthz` reports `5.0.0-category-blitz`; unauthenticated API and MCP calls return 401; `POST /mcp` `initialize` succeeds with a valid role Bearer token; `/api/v4/mcp-manifest` reports exactly 60 tools; `/tools` loads the connector gallery and MCP configurator without console errors; daily DuckDB backups remain scheduled.
