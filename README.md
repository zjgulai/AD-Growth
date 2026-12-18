# AD-Growth v6.0.0

## v6.0.0 GA 正式版：驾驶舱与高管周报三大主轴合龙、宿主机分层定时巡检与独立网关隔离升级套件

- **`01 今日决策` 与 A4 高管周报三大主轴合龙**（`ad_growth/v6_cockpit_bridge.py`）：按 `(workspace_slot, category_id)` 实时聚合 ① 九国品牌词五态工单与香港/美国/深圳 3 家路特官方法人排己止血摘要、② 竞对去重真新片 `>50%` 激增 / 单页 `20+` 变体与双源新品摘要、③ 搜索词池搜投错位 / 老机换购池与自有素材漏讲卖点摘要，零裸露英文枚举并支持一键直达对应子舱。
- **宿主机受控分层定时巡检 CLI**（`patrol_v6.py`）：Web 进程保持零后台自动采集循环（首启 `0` 外呼），由宿主机 Crontab 按 `T0_US_NIGHT / T1_CORE / T2_EXT / ALL` 执行受 `$220` 月度硬熔断锁、单日锁与 `$0` Zero-Lock 保护的分层巡检，自动清理过期原始缓存并遵循 `0 / 1 / 2` 退出码契约。
- **动态公开域名与 `know.luteos.com` 独立网关隔离升级套件**（`deploy/rollout_know_luteos_v60.sh` & `docs/V6_RELEASE_RUNBOOK.md`）：锁定 **68 EMG-MCP tools**（含 **15 heavy async tools**）与 **15 外部脚本**；`/tools` 与登录页动态优先取服务端 `APP_PUBLIC_ORIGIN`（如 `https://know.luteos.com/mcp`，严禁与独立知识库 `https://ad.sagegogo.com/mcp/` 混用）；升级脚本强制校验完整 40 位 `ADG_RELEASE_SHA`、独立 `ad-growth-know` Compose 项目、多槽 DuckDB 冷备与 `sandbox` `$0` 契约自检。

## v6.0.0-rc1 三大官方 Google 实名付费法人、BM04 词池格局与 12 组策略交付舱

- 根库 `official_ad_payers` 幂等种子化香港路特科技（`Hong Kong Lute Technology Co., Limited` · `HK`）、美国路特创新科技（`ROOT INNOVATION TECHNOLOGY CO.,LTD` · `US`）、深圳路特创新科技（`Shenzhen Root Innovation Technology Co., Ltd.` · `CN`）3 家官方 Google Ads 实名认证法人主体，自动退役旧虚拟占位并支持中英公司后缀归一化与注册地双锚点交叉核验。
- 新增 `BM04` 级搜索词池格局引擎（零摩擦解码 Google Keyword Planner 原生 `UTF-16LE + Tab` / `UTF-8-BOM` 词表与搜索词 CSV、12 个月季节双波峰、Google 月搜 vs Meta 在投错位表、老机塌方换购池）与 `2.1.3` 归一化 LP 去重 5 漏斗打标、自有素材卖点缺口审计、12 组 Google Ads Editor 词单导出（含 P0 合规禁词与跨款导流精准否定墙）及 AD-Agent `staging` 草案推送（Stitch `08.3`），总工具数升至 **68 tools**。

## v6.0.0-beta1 Momcozy 七大联盟生产真值校准、竞对双口径变化率与双源新品雷达

- 全量校准 `Webgains`（UK/ES/EU/IT/PL `wgu` 逆向提取）、`Fosho`（US/SEA/ME `oid` 查表）、`Recomsale`（`rs_ref`）、`Awin`（DE/FR/UK `awin_<id>` 与 US `sscid=75884_` + `sv_campaign_id` 回退）、`Impact`（US/CA/AU 区域项目号与横幅盗用区分）、`CJ`、`Rakuten` 生产链接真值，支持跨区域项目号同流量主传递累犯串案与英文拒付函打印。
- 新增 `2.1.1` 竞对广告上线量双口径差集引擎（`Ad ID` 实例差集 vs 去重真新片指纹差集、去追踪参数归一化 LP 7 日变体集中度、三大异动预警）与 `2.1.2` 独立站（Shopify `/products.json` + `/sitemap.xml` + 可选 Exa，全链路 SSRF 防护与 `negative_terms` 过滤）× 新落地页双源新品发布雷达（Stitch `08.2`），总工具数升至 **66 tools**。

## v6.0.0-alpha2 九国七平台品牌词执法工单闭环与 $220 月度硬熔断

- 支持 `US` (T0 夜间/周末加巡)、`UK/DE/FR/CA` (T1)、`AU/PL/IT/ES` (T2 本土 `gl/hl`) **9 国三层巡检**与 `Impact/Awin/CJ/Rakuten/Webgains/Fosho/Recomsale` **7 大在用联盟 + Sub-ID 防误封母号 + 盗用展示横幅链洗白竞价识别**。
- 第一阶 Google 实名付费方零点击排己初筛（防误点自家广告省 85% 代理费）+ 第二阶按国路由住宅代理无头 Chrome 并行追踪双截图留证，按槽隔离建设五态 Case 工单台与一键英文官方拒付清退证据包。
- `data_hub_policy` 新增 `monthly_workspace_cap_usd = 220.0` 月度累计硬预算熔断（超上限确定性返回 `BLOCKED_MONTHLY_BUDGET_CAP`），新增 `triage_brand_bidding_cases_9markets`（接入 `mcp_jobs` 异步工单保护）与 `manage_brand_violation_case_and_dossier`，总工具数升至 **64 tools**。

## v6.0.0-alpha1 多品类战略底座与反 AI Slop 战术工作台

- 落仓 `.stitch/DESIGN.md` 官方设计系统真值，全站统一 `4px` 只读徽章 / `8px` 交互控件 / `12px` 业务面板与水平账本指标条，清零大写英文眉标、标题句号与内部枚举泄露。
- 根库 `category_projects` 预置 `pump_core`、`intimate_bra`、`feeding_gear`、`baby_monitor_bm04` 四大战略档案（含 `BM04` 6+3 双阵营、`1080P` 参数避短锁、`BM08` 跨款导流规则与 `prevent SIDS` P0 否决词）及 `official_ad_payers` 官方搜索广告认证付费主体白名单。
- 挂载 `/api/v6/categories`、`/api/v6/official-payers` 与 `/api/v6/brand-cases/*`（`guest` 只读，`operator/admin` 可写），总工具数升至 **64 tools**。

## v5.0.1 实时采集边界

- `turbo_corpus`仍是$0合成语料；`live_tri_key`仅通过按钮POST或operator级MCP显式启动，无24小时自动任务、无断线付费重试。
- Exa官网/第三方检索、Monid询价后paid SERP、TikHub Creative Center及YouTube来源独立回执；网页/公开视频不算已证实在投广告，未知在投天数不推造。
- Gemini通过保险箱`PROXY_API_KEY`及HTTPS `PROXY_BASE_URL`调用OpenAI兼容JSON接口，每批≤30、并发≤8。无Key/无效输出时保留来源、六维显示未核实，不假称Gemini完成。
- 费用受请求/单次/单日预约控制；API报告值和token×配置单价估算分开。未知失败/取消成本保守留账，供应商超报价会记录并停止后续调用；本地预算不是供应商退款或绝对扣费上限保证。
- 只对至多3个已返回广告落地页抓取有界文本，所有跳转经SSRF防护；不是浏览器首屏截图或完整LP审计。没有证据的转化漏损率为空。
- 周边SKU事实、ERP库存和人工终审边界保持不变；v6.0.0 正式版锁定 68 tools（含 15 个异步工单重型工具）。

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

1. **Canonical production URL**: Dynamically controlled by `APP_PUBLIC_ORIGIN` (e.g. `https://know.luteos.com/mcp` on the isolated `ad-growth-know` gateway, or `https://aigc.sagegogo.com/mcp`; `product_slug: ad_growth`, display name `AD-Growth 双脑增长与数据枢纽`).
2. **Hard domain separation**: `<APP_PUBLIC_ORIGIN>/mcp` is the 投放诊断/雷达/合规/数据路由引擎; `https://ad.sagegogo.com/mcp/` is the separate AD-Agent advertising knowledge-base retrieval service. Do not mix or overwrite either endpoint.
3. **Tool catalog growth**: v4.7 exposed 51 annotated tools; v4.8 added four Brand Guard / Competitor Aff tools and v4.9 adds three live-autopilot tools (58); v5.0 adds two category-blitz tools (60); v6.0.0-alpha1 adds two multi-category strategic profile & payer whitelist tools (62); v6.0.0-alpha2 adds two 9-market Brand Guard case & dossier tools (64); v6.0.0-beta1 adds two Creative Velocity & Product Launch Radar tools (66); v6.0.0-rc1 & **v6.0.0 GA** lock two Category Search Pool Dislocation & 12-Group Strategy Delivery tools for **68 tools**. Every tool carries `readOnlyHint`, `destructiveHint`, `idempotentHint`, and `openWorldHint`.
4. **Six job toolsets**: clients can reduce context exposure with `?toolsets=` or `X-MCP-Toolsets`; the three core meta/job tools remain visible in every explicit bundle.
5. **Three-role RBAC**: `guest`, `operator`, and `admin` tokens are independent operational credentials. They are never mixed into the eight external provider keys in the Web Credential Vault.
6. **Dual transport**: production uses in-process Streamable HTTP `/mcp`; workstations can use a zero-local-DuckDB stdio thin proxy or the local offline stdio server.
7. **Async heavy-job handoff**: v4.7 used bounded synchronous execution for seven heavy tools; v4.8 adds the two intelligence scans for a current total of nine. The default wait budget is 45 seconds; timeout returns `ACCEPTED_ASYNC_RUNNING` plus a `job_id` while the shielded task continues in the background.
8. **Resources and prompts**: six zero-secret `adgrowth://` resources and four SOP prompts are exposed through both HTTP MCP and the local FastMCP composition root.

## Current v6.0.0 GA toolsets

| Toolset | Count | Primary user | Scope |
|---|---:|---|---|
| `core` | 11 | every host | toolset discovery, async jobs, runtime read models, multi-category strategic profiles, L0 reconciliation status |
| `meta_ops` | 10 | Meta buyer | Meta CSV import, G0-G8, TCPL, budget constitution, action ledger |
| `creative_compliance` | 15 | creative/compliance | category search pool dislocation & 12-group strategy delivery, competitor creative velocity & dual-source launch radar, synthetic category sandbox, inventory-checked counter drafts, LP mismatch, content packs |
| `omnichannel` | 9 | Amazon/creator operator | Amazon PPC, creator detox, SKU health, profit/inventory gates |
| `causal_defense` | 9 | growth director | 9-market Brand Guard 5-state cases & clawback dossiers, geo-DiD, Hill marginal ROAS, T4/fraud defense, executive snapshot |
| `data_hub_admin` | 14 | data/admin | Entry-C radar, data router, VoC ingest, category/payer whitelist mutation, runtime mutation, notification, AD-Agent bridge |
| **Total** | **68** |  |  |

Use `list_available_mcp_toolsets` for the machine-readable exact mapping. Explicit bundles always keep `list_available_mcp_toolsets`, `get_mcp_job_status`, and `cancel_mcp_job` visible.

## Async job contract

Heavy tools (15): `analyze_competitor_affiliate_landscape`, `enrich_video_or_image_ad`, `exa_discover_competitor_affiliates_and_gaps`, `execute_budget_guarded_data_collection`, `export_weekly_executive_snapshot`, `ingest_and_analyze_ads`, `ingest_free_youtube_reddit_voc_to_counter_pack`, `mine_competitor_negative_reviews_to_counter_pack`, `monid_live_brand_bidding_serp_sweep`, `run_category_blitz_teardown`, `run_entry_c_micro_cent_radar`, `scan_competitor_product_launches`, `scan_offsite_brand_bidding_violations`, `tikhub_harvest_youtube_and_creator_signals`, and `triage_brand_bidding_cases_9markets`.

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
ad_growth/mcp_catalog_meta.py       62-tool metadata, toolsets, resources, prompts, host templates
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

## Isolated deployment behind an existing gateway

Use [the isolated deployment runbook](docs/workflows/isolated-deployment.md) for a **new** host or a second instance. It uses a unique Compose project, an immutable linux/amd64 image, a private bind address and a separate runtime directory. The legacy rollout below requires an existing container/database and is not a first-install script.

`APP_PUBLIC_ORIGIN` is the explicitly configured HTTPS origin used by MCP/Skill discovery; it does not trust the request Host. Keep `SESSION_SECRET` independent, initialize without provider keys, then re-enter approved keys into the new encrypted vault. Do not copy a developer database or overwrite another product's gateway configuration.

## Tencent Cloud Docker production quickstart

```bash
cp .env.prod.example .env.prod
openssl rand -hex 32   # paste into SESSION_SECRET; generate separate MCP role tokens
mkdir -p runtime_data && chown -R 10001:10001 runtime_data
docker compose --env-file .env.prod up -d --build ad-growth
curl -s http://127.0.0.1:8100/healthz
```

The default production topology is host-nginx mode: Docker publishes `127.0.0.1:8100` only, and host nginx terminates TLS for `aigc.sagegogo.com`. `/mcp` must disable proxy buffering and use a long read timeout. The app always runs one Uvicorn worker because embedded DuckDB is single-writer.

Production acceptance checklist: `/healthz` reports `6.0.0-alpha1`; unauthenticated API and MCP calls return 401; `POST /mcp` `initialize` succeeds with a valid role Bearer token; `/api/v4/mcp-manifest` reports exactly 62 tools; `/tools` loads the connector gallery and MCP configurator without console errors; daily DuckDB backups remain scheduled.
