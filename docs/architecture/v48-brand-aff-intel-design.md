---
title: AD-Growth v4.8 Brand Guard 与竞对 Affiliate Intelligence 设计
doc_type: architecture
module: ad-growth
topic: v48-brand-aff-intel
status: review
created: 2026-12-15
updated: 2026-12-16
owner: self
source: human+ai
---

# AD-Growth v4.8 Brand Guard 与竞对 Affiliate Intelligence 设计

## 1. 目标与边界

v4.8.0-brand-aff-intel 在现有 v4.7.0-mcp-standard 生产底座上新增两个业务引擎：

1. Momcozy 站外品牌词违规投放抓捕、零信任多跳解包、联盟指纹归因与执法取证。
2. 竞对站外 Affiliate 四层布局洞察、战略异动识别、保毛利挖角佣金测算与合规 BD Brief。

交付边界包含实现、全量验证、合并主线，以及腾讯云生产滚动升级。

明确不做：

- 不自动向 Google/Bing、联盟后台、Amazon 或任何广告平台写操作。
- 不新增运行时第三方包；`httpcore` 本是 `httpx` 的既有传递依赖。v4.8 为实现 DNS pinning 将其显式声明为 `<2.0.0` 受约束直接依赖，并在安全审查中单独检查该耦合。
- 不新增第 9 个 `PROVIDER_KEY_SPECS` 供应商键。
- 不引入第二个 DuckDB writer，不引入分布式队列。
- 不把 AD-Agent 的 `ad.sagegogo.com/mcp/` 混入本服务。
- 生产 smoke test 不主动消耗 Litescrape/DataForSEO 费用。

## 2. 已确认的关键修正

附件是高质量工程任务书，但有 7 处必须按当前产品与生产约束修正：

1. `openWorldHint` 是静态布尔值。`uncloak_and_attribute_suspicious_ad_url` 因支持联网模式，必须标 `true`，不能写成 `false/true` 两态。
2. 当前项目的异步工具集合在 `mcp_catalog_meta.py::HEAVY_ASYNC_TOOLS`，不在 `mcp_jobs.py`。新扫描工具加入该集合，不改 `mcp_jobs.py`。
3. 现有 SERP provider helper 偏向 organic rows。Litescrape `/api/google/search` 在 `fast_mode=false` 时可返回 `ads` 组且支持国家级 `gl/hl`；另有 `/api/google/ads` 端点可作为补充。v4.8 必须新增 Litescrape paid-ads helper，优先用 search endpoint 的 `ads` 组，DataForSEO 则从 organic advanced SERP 中显式过滤 `type=paid`，不得把 organic rows 伪装成付费广告。
4. 现有 Data Hub cache TTL 默认 7 天，不能直接用于品牌词执法巡检。需要为 `execute_routed_collection()` 增加向后兼容参数 `force_refresh: bool = False` 与 `serp_result_type: str = "mixed"`；默认行为不变，Brand Guard 显式使用 `force_refresh=True, serp_result_type="paid"`，同时保留 Data Hub 成本、quota、ledger 与 waterfall。
5. 附件原佣金公式外层 `max(5.0, ...)` 可能在毛利不足时仍建议 5% 佣金。实现必须用 `margin_floor_passed` 阻止亏本硬拼佣金。
6. 当前 Kander 配置是 `main-develop`。task branch 先集成到 `develop`；推进 `main` 和生产发布必须经过用户确认。
7. 附件示例签名里 `uncloak_redirect_chain(... allow_network=True)` 不是生产安全默认。v4.8 的内部默认必须是 `allow_network=False`；HTTP、MCP 与 scan 只有显式传 `True` 才联网。

## 3. 架构

### 3.1 新增模块

| 文件 | 行数上限 | 职责 |
|---|---:|---|
| `ad_growth/brand_bidding_guard.py` | <=360 | 品牌词矩阵、白名单、联盟指纹、五级+复核态裁决、执法取证 |
| `ad_growth/redirect_uncloaker.py` | <=370 | 静态嵌套 URL 剥离、显式联网多跳解包、逐跳 SSRF 防护、DNS-pinning 与响应体上限 |
| `ad_growth/competitor_affiliate_intel.py` | <=360 | 竞对四层 aff 触点、布局画像、4 类信号、挖角测算与合规 BD Brief |
| `ad_growth/brand_aff_service.py` | <=430 | Brand Guard / Competitor Aff scan orchestration、成本归集、CSV 边界校验、snapshot 组装 |
| `ad_growth/paid_serp_normalize.py` | <=80 | Litescrape/DataForSEO paid placement 的统一 row schema 与 markdown 摘要 |
| `ad_growth/brand_aff_store.py` | <=220 | `brand_bidding_incidents` 与 `competitor_aff_snapshots` DuckDB snapshot CRUD |
| `ad_growth/brand_aff_router.py` | <=290 | `/api/v4/brand-guard/*` 与 `/api/v4/competitor-aff/*` |
| `ad_growth/brand_aff_mcp_tools.py` | <=210 | 注册 4 个新 MCP 工具，总工具数 55 |
| `static/brand_aff_intel.js` | <=340 | 双面板交互、hop chain、证据 drawer、挖角 Brief drawer |
| `data/sample_momcozy_brand_serp_ads.csv` | <=40 | Brand Guard deterministic sample |
| `data/sample_competitor_aff_footprints.csv` | <=45 | Competitor Aff deterministic sample |
| `tests/test_step22_v48_brand_aff_intel.py` | <=365 | v4.8 验收测试 |

### 3.2 修改模块

需要修改的现有文件包括：

- `ad_growth/__init__.py`：版本升到 `4.8.0-brand-aff-intel`。
- `ad_growth/mcp_catalog_meta.py`：登记 4 个新工具、55-tool manifest、annotations、async handoff。
- `ad_growth/mcp_http_router.py`：动态角色规则。
- `mcp_server.py`：注册新工具模块，保持 <=200 行。
- `app.py`：挂载新 router、更新版本，保持 <965 行。
- `ad_growth/security.py`：新增写/外采端点 RBAC。
- `ad_growth/trigger_hub.py`：加入 `brand_guard` collector。
- `ad_growth/provider_clients.py`：新增 Litescrape paid-ads helper，保留并标准化 DataForSEO `type=paid` rows；共同 row schema 委托 `paid_serp_normalize.py`，避免 provider client 继续膨胀。
- `ad_growth/data_router.py`：为 `execute_routed_collection()` 增加两个向后兼容参数：`force_refresh: bool = False` 与 `serp_result_type: str = "mixed"`。默认行为不变；`force_refresh=True` 时跳过 cache read 但仍可按 policy 写入新 cache；`serp_result_type="paid"` 时只返回付费广告位。 为守住 v4.6 router 行预算，YouTube/Reddit VoC 适配器提取到 `ad_growth/data_router_voc.py`；公开入口仍由 `data_router.py` re-export，MCP/HTTP 调用契约不变。
- `ad_growth/skill_protocol.py`、`README.md`、`docs/SPEC.md`：同步版本和 55 工具口径。
- `static/index.html`、`static/v4.js`、`static/cmdk.js`：分段、script、Cmd+K。
- `docker-compose.yml`、`pyproject.toml`：发布版本与镜像 tag。
- 新增 `docs/adr/ADR-019-brand-bidding-guard-and-competitor-aff-intel.md`。

`provider_clients.py`、`data_router.py`、`static/v4.js` 是附件漏列但生产上必要的修改。它们不得扩大职责，只做最小接口修正。

## 4. Brand Guard 设计

### 4.1 流水线

```text
SERP CSV / live SERP rows
  -> 关键词、市场、广告文案、展示域名、目标 URL 标准化
  -> 静态嵌套跳转剥离
  -> 可选零信任联网多跳解包
  -> 全链路联盟指纹提取
  -> 违规裁决
  -> 持久化 incidents
  -> summary / evidence CSV / 执法文书
```

### 4.2 保护词矩阵与白名单

`MOMCOZY_KEYWORD_TIERS` 固定为：

- `TM_CORE`: `momcozy`, `mom cozy`, `momcozy official`, `momcozy breast pump`
- `TM_SKU`: `momcozy m5`, `momcozy m9`, `momcozy s12 pro`, `momcozy air 1`, `momcozy v1 pro`, `momcozy v2`, `momcozy nursing bra`, `momcozy jelly strip`
- `TM_PLUS_COUPON`: `momcozy coupon`, `momcozy promo code`, `momcozy discount code`, `momcozy sale`, `momcozy aeroflow`, `momcozy insurance`

`OFFICIAL_WHITELIST_DOMAINS` 固定为：

- `SELF_OFFICIAL`: `momcozy.com` 及子域名，例如 `uk/de/fr/ca.momcozy.com`
- `AUTHORIZED_PARTNER`: `aeroflowbreastpumps.com`, `babylist.com`, `target.com`, `walmart.com`, `boots.com`
- Amazon 官方旗舰路径，前提是无第三方套利 `tag=` 或联盟追踪参数

### 4.3 裁决优先级

1. 链路任意一跳检出联盟指纹：`P0_AFFILIATE_TM_HIJACK`。即使最终落点是 `momcozy.com`，也不得走官方白名单豁免。
2. 最终/最内层域名不在白名单，但包含或高度近似 `momcozy`：`P0_COPYCAT_PHISHING`。
3. 最终落点是竞对，且广告标题或描述直接出现 `Momcozy`：`P0_COMPETITOR_TM_INFRINGEMENT`。
4. 券站/Deal 站抢占 `momcozy coupon/promo code` 类词：`P1_COUPON_PARASITE_ARBITRAGE`。
5. 竞对买词但文案未使用 Momcozy 商标：`P2_COMPETITOR_CONQUEST_LEGAL`。
6. 无联盟指纹且命中官方/授权域名：`PASS_OFFICIAL_OR_AUTHORIZED`。
7. 非白名单、非竞对、非券站、非仿冒拼写的未知付费拦截域名：`P1_UNATTRIBUTED_BRAND_INTERCEPT_REVIEW`。

第 7 类是对附件的补强，避免未知域名被误判为官方或硬归入竞对。

### 4.4 域名与白名单

- 使用 registrable domain 级别的精确/子域名匹配。
- `uk.momcozy.com` 属于官方子域。
- `notmomcozy.com`、`momcozyvip.shop` 不得因包含字符串而被误判白名单。
- Amazon 只有在指向 Momcozy 官方 storefront/官方商品路径且没有第三方 `tag=` 或联盟追踪参数时，才按授权路径处理。
- 一旦出现 `tag=`、`irclickid`、`awinaffid`、`utm_medium=affiliate` 等指纹，优先进入联盟劫持裁决。

### 4.5 多跳解包

`uncloak_redirect_chain(url, *, max_hops=8, allow_network=False)` 分两层。`max_hops` 允许 `1..8`，超出范围返回输入错误。

静态层始终执行：

- 递归解析 query 中的 `url`, `u`, `ued`, `p`, `dest`, `redirect`, `dl`；同名多值参数全部纳入证据扫描，避免首个 benign 参数掩盖后续恶意跳转。
- 支持多轮 URL decode。
- 最多递归 6 层，拒绝循环；分支展开硬上限 64 个候选 URL，防止本地 CPU 放大。
- 初始 URL 与后续网络发现的跳转 URL 均受 16KB 输入上限约束。
- `allow_network=False` 时绝不发 socket。

联网层仅在 `allow_network=True`：

- 最多 8 跳。
- 每跳先调用 `validate_public_http_url()`，随后重新解析并校验本跳实际使用的全部 A/AAAA 结果。
- 自定义短生命周期 `httpcore` transport 将 TCP connect 固定到刚刚通过校验的公网 IP，消除校验与连接之间的 DNS rebinding TOCTOU；TLS SNI/hostname verification 与 HTTP Host 仍保留原始域名，不降级为 IP 校验。
- trailing-dot hostname 在 suffix blocking 与 pinning 前统一 canonicalize。
- 使用 `httpx.AsyncClient(follow_redirects=False, timeout=5.0)`，发送 `Accept-Encoding: identity`；压缩正文不解码，按 `UNSUPPORTED_CONTENT_ENCODING` fail-closed。
- 每跳后清空 transient cookie jar，防止跨跳会话 cookie 被跟踪方用于 cloaking；不携带本系统 Cookie 或 API Key。
- 优先流式 `GET`，最多读取 16KB。
- 不执行 JavaScript，不携带本系统 Cookie 或 API Key。
- 处理 `301/302/303/307/308 Location`。
- 对 `200 text/html` 仅解析静态 `<meta refresh>`。
- 相对跳转用 `urljoin` 归一化。
- 每跳记录 `url/status/location/content_type/guard_result/block_reason`。
- 网络发现的 redirect target 也会先做静态嵌套剥离，再纳入全链路指纹扫描。

输出契约：

```json
{
  "input_url": "...",
  "final_url": "...",
  "final_domain": "...",
  "hop_count": 3,
  "hops": [],
  "static_unwrapped_urls": [],
  "network_used": true,
  "blocked_reason": "",
  "final_url_basis": "static_innermost_unverified | network_partial_blocked | network_observed_terminal",
  "terminal_observed": false,
  "fingerprint": {},
  "verdict": "P0_AFFILIATE_TM_HIJACK"
}
```

### 4.6 联盟指纹

按独立网络/平台识别，至少覆盖以下确定性规则；规则按更具体优先于 Generic 的顺序求值：

| network | 确定性识别与 publisher 提取 |
|---|---|
| Impact | 域名 `*.pxf.io`, `*.ojrq.net`, `*.evyy.net`, `*.sjv.io`，或参数 `irclickid` / `irgwc`；路径 `/c/<pub_id>/<ad_id>/<camp_id>` 提取 `<pub_id>` |
| ShareASale | `shareasale.com/r.cfm` 的 `u=<pub_id>` |
| Awin | `awin1.com/cread.php` 的 `awinaffid=<pub_id>` |
| CJ Affiliate | `anrdoezrs.net`, `dpbolvw.net`, `tkqlhce.com`, `jdoqocy.com` 路径段或 `cjevent` |
| Rakuten | `click.linksynergy.com` 的 `id=<pub_id>` |
| PartnerBoost | `partnerboost.com` 的 `uid` / `aff_id` / `pb_aff_id` |
| Linkbux | `linkbux.com` 的 `uid` / `aff_id` |
| BrandReward | `brandreward.com` 的 `uid` / `aff_id` |
| Refersion | 参数 `rfsn=<pub_id>` |
| Everflow | 参数 `ef_tid` / `aff_id` |
| Levanta | `levanta.io` 路径或追踪参数 |
| Archer Affiliates | `archeraffiliates.com` 路径或追踪参数 |
| Amazon Associates | Amazon 落地链接 `tag=<store_id>-20/-21/-22`，提取 associate tag |
| Skimlinks | `go.redirectingat.com` 的 `id=<pub_id>` |
| Sovrn | `redirect.viglink.com` |
| Generic UTM Affiliate | `utm_medium=affiliate` 或 `utm_source=aff_*`；用 `utm_campaign` / `utm_content` 作为 publisher 线索 |

统一输出：

```json
{
  "is_affiliate": true,
  "network": "Impact",
  "publisher_id": "482910",
  "sub_id": "",
  "associate_tag": "",
  "promo_code": "",
  "matched_hop_index": 1,
  "matched_param": "irclickid"
}
```

无法提取 publisher 时保留 `network` 和 `matched_param`，不得伪造 ID。

### 4.7 佣金漏损估算

佣金漏损是透明 heuristic，不是财务审计真值：

```text
est_monthly_commission_bleed_usd =
  keyword_tier_prior_clicks
  × market_factor
  × position_factor
  × assumed_cvr_pct
  × effective_aov_usd
  × assumed_commission_pct
```

默认：

- `keyword_tier_prior_clicks`: `TM_CORE=1200`, `TM_SKU=450`, `TM_PLUS_COUPON=800`，这是 US 基准月点击 prior，不是财务实测量
- `assumed_cvr_pct = 3.5%`
- `assumed_commission_pct = 12%`
- SKU 词命中时使用对应 SKU AOV；纯品牌词使用 M9/M5/S12_PRO/AIR_1/V2 平均 AOV
- `US=1.0, CA=0.35, GB=0.50, DE=0.45, FR=0.40`
- `pos1=1.0, pos2=0.55, pos3=0.30, other=0.15`

输出必须带 `estimation_mode="heuristic_prior_not_financial_actual"` 和 `estimation_inputs`。

## 5. Competitor Affiliate Intelligence 设计

### 5.1 流水线

```text
CSV / replay / Monid YouTube+Reddit / SERP rows
  -> 触点标准化
  -> outbound URL 指纹复用
  -> 四层渠道分类
  -> 竞对维度聚合
  -> 4 类战略异动信号
  -> Poaching Watchlist
  -> SKU 迎战与库存改派
  -> 毛利安全佣金测算
  -> 合规 BD Brief
  -> 持久化 snapshot
```

### 5.2 四层渠道

分类优先级：

1. CSV 显式 `channel_type`。
2. 域名/平台强规则。
3. 文本语义弱规则。
4. 无法确认时进入保守 review，不得乱归入权威媒体。

四层：

- `EDITORIAL_AUTHORITY`：权威媒体/榜单，例如 `babylist.com`, `forbes.com`, `nytimes.com`, `wirecutter.com`, `parents.com`, `healthline.com`, `babygearlab.com`
- `NICHE_CREATOR_IBCLC`：`youtube.com`, `youtu.be`, 明确创作者主页，或文本含 `IBCLC` / `lactation consultant`
- `PAID_SEARCH_COMPARISON_ARB`：付费对比/测评套利站，例如域名含 `top5`, `top-5`, `best-*review`, `compare`, `versus`, `buyers-guide`
- `DEAL_COUPON_VELOCITY`：`slickdeals.net`, `retailmenot.com`, `couponbirds.com`, `simplycodes.com`, `wethrift.com`, `honey`

显式 `channel_type` 优先；强域名规则其次；弱文本语义再次；仍无法确认时使用 `UNKNOWN_REVIEW`。`UNKNOWN_REVIEW` 不进入高价值靶点，也不得计入权威媒体占比。

### 5.3 战略异动信号

- `AMAZON_OFFSITE_A10_BLITZ`：竞对 >=40% 联盟链指向 Amazon attribution/listing。
- `HIGH_COMMISSION_CREATOR_LOCK`：佣金 >=15% 或专属折扣 >=20%。
- `EDITORIAL_AUTHORITY_GAP`：流量 >=50,000 的权威榜单收录竞对 Top 3，但 Momcozy 未收录或落后超过 2 位。
- `DEAL_SITE_INVENTORY_DUMP`：Deal/券站出现 >=25% OFF。

### 5.4 挖角目标

高价值靶点默认阈值：

- `EDITORIAL_AUTHORITY`: `monthly_traffic_or_views >= 50,000`
- `NICHE_CREATOR_IBCLC`: `>= 20,000`
- `PAID_SEARCH_COMPARISON_ARB`: `>= 10,000`
- `DEAL_COUPON_VELOCITY`: `>= 10,000`

进入 Watchlist 的业务条件：

```text
not momcozy_present
or momcozy_rank > rank_position_in_article
```

迎战 SKU：

- Eufy -> `M9`，备选 `M5`
- Elvie / Willow -> `AIR_1`，备选 `M5`
- Spectra / Medela -> `V2`，备选 `M9`
- 性价比平替 -> `S12_PRO`，库存 <90% 时自动改派 `M5`

### 5.5 毛利安全佣金

EU 先剥 19% VAT。这里的 `base_gross_margin_pct` 按“含税收入口径下的毛利率”处理；如果未来 runtime SKU 改为净税率口径，必须先改公式与测试，不得静默复用。佣金口径按每个触点的行级 `market` 决定：`NA/US/CA -> NA`，`EU/DE/GB/FR -> EU`；聚合 scan market 只控制采集 fan-out，不得覆盖行级市场。行级 market 为空或不在上述集合时拒绝输入，不得默认猜成另一市场：

```text
vat_stripped_gm_pct =
  (1 - 1.19 × (1 - base_gross_margin_pct / 100)) × 100
```

再扣退货率：

```text
effective_gm_pct = vat_stripped_gm_pct - refund_rate_pct
```

默认 `refund_rate_pct=6.5`，与现有 TCPL 默认口径一致。

佣金容量：

```text
raw_capacity =
  effective_gm_pct
  - 20.0
  - planned_fan_discount_pct × 0.6

margin_floor_passed = raw_capacity >= 5.0
```

规则：

- 只有 `margin_floor_passed=true` 时，才允许输出 `max_safe_commission_pct >= 5.0`。
- 不足 5% 时强制 `POACH_BY_HIGHER_AOV_AND_CONVERSION`。
- 只有 `max_safe_commission_pct >= comp_comm_pct + 2.0` 时，才是 `POACH_FEASIBLE_OUTBID`。
- 毛利不足时不得建议硬拼佣金，只能建议 AOV、组合包、转化率、寄样和阶梯激励。

BD Brief 必须经过 `audit_creative_compliance()` 四道 P0 初筛；不得包含竞对商标贬损、医疗承诺或缺失披露。任一 P0 gate 触发 `BLOCKED_VETO` 时，poach plan 必须返回 `status=BLOCKED_COMPLIANCE_VETO` 与 `compliance_block_reason`，并将 `bd_brief_en/bd_brief_zh` 置为空字符串；前端 Watchlist 必须显示合规阻断，drawer 只显示阻断原因且禁止复制，不能展示或复制被 veto 的建联文案。

## 6. API、MCP 与持久化

### 6.1 FastAPI

Brand Guard：

- `GET /api/v4/brand-guard/summary`：全角色可读。
- `POST /api/v4/brand-guard/scan`：operator/admin；参数为 `market`, `keywords`, `max_cost_usd=0.0`, `provider="auto"`, `allow_network=false`。
- `POST /api/v4/brand-guard/uncloak`：operator/admin。
- `POST /api/v4/brand-guard/upload-csv`：operator/admin，`.csv` + 10MB。
- `POST /api/v4/brand-guard/reset`：operator/admin。
- `GET /api/v4/brand-guard/sample-csv`：全角色可读。
- `GET /api/v4/brand-guard/export-evidence-csv`：全角色可读，UTF-8-BOM；除裁决、指纹、最终落点和执法文书外，还保留原始 `ad_url`、`display_url`、命中参数与 JSON hop chain，避免执法证据丢失输入链接。

Competitor Aff：

- `GET /api/v4/competitor-aff/summary`：全角色可读。
- `POST /api/v4/competitor-aff/scan`：operator/admin；参数为 `market`, `max_cost_usd=0.0`, `include_monid_zero_cost=true`, `include_serp=true`。
- `POST /api/v4/competitor-aff/upload-csv`：operator/admin，`.csv` + 10MB。
- `POST /api/v4/competitor-aff/reset`：operator/admin。
- `GET /api/v4/competitor-aff/sample-csv`：全角色可读。
- `POST /api/v4/competitor-aff/poach-brief`：全角色无状态生成。

`scan/upload/reset/uncloak` 加入 `OPERATOR_OR_ADMIN_ENDPOINTS` 与重资源滑窗限流。HTTP `uncloak` 即使只做静态剥离也保持 operator/admin；MCP 静态模式允许 guest，是因为 `allow_network=false` 时不发任何外网请求且该能力被附件明确要求为 guest 可用。这不是权限绕过，server 侧仍按动态角色校验。

Brand Guard summary 顶层契约固定包含：

```text
status, data_source_mode, source_filename, market, incidents, kpis,
scan_errors, paid_coverage, cost_receipt, waterfall_trace, generated_at
```

Competitor Aff summary 顶层契约固定包含：

```text
status, data_source_mode, source_filename, market, touchpoints, competitors,
signals, watchlist, scan_errors, cost_receipt, waterfall_trace, generated_at
```

`summary` 与 `scan` 使用同一形状；空态也必须返回这些键，前端不得依赖隐式缺字段。

### 6.2 MCP

总工具数从 51 升至 55。

| tool | toolset | 基础角色 | annotations | async |
|---|---|---|---|---|
| `scan_offsite_brand_bidding_violations` | `causal_defense` | operator | readOnly=false, destructive=false, idempotent=true, openWorld=true | yes |
| `uncloak_and_attribute_suspicious_ad_url` | `causal_defense` | guest | readOnly=true, destructive=false, idempotent=true, openWorld=true | no |
| `analyze_competitor_affiliate_landscape` | `omnichannel` | operator | readOnly=false, destructive=false, idempotent=true, openWorld=true | yes |
| `plan_momcozy_affiliate_poaching_counter_offer` | `omnichannel` | guest | readOnly=true, destructive=false, idempotent=true, openWorld=false | no |

动态角色：

- `uncloak(... allow_network=True)` 提升为 operator。
- `analyze_competitor_affiliate_landscape()` 只有在 `csv_text` 为空、`refresh=false` 且 `max_cost_usd` 是可解析的有限数值并严格等于 `0.0` 时，才作为纯 summary 调用降为 guest。`csv_text` 非空、`refresh=true`、正数或负数成本、NaN/Infinity、 malformed cost 字符串或任何非有限成本输入全部 fail-closed 为 operator。正数成本语义上等同于请求 fresh scan，即使调用者没有显式传 `refresh=true`。

MCP 参数契约固定为简单标量，适配远程 Sage 调用：

```python
scan_offsite_brand_bidding_violations(
    market="US",
    keywords="",              # comma/newline separated; empty uses MOMCOZY_KEYWORD_TIERS
    max_cost_usd=0.0,
    provider="auto",          # auto | litescrape | dataforseo | replay
    allow_network=False,
    csv_text="",
)

uncloak_and_attribute_suspicious_ad_url(
    url="",
    allow_network=False,
    max_hops=8,
    csv_text="",              # optional batch table with url or ad_url column
)

analyze_competitor_affiliate_landscape(
    market="NA",
    max_cost_usd=0.0,
    csv_text="",
    refresh=False,
    include_monid_zero_cost=True,
    include_serp=True,
)

plan_momcozy_affiliate_poaching_counter_offer(
    competitor="Eufy",
    publisher_name="",
    publisher_domain_or_channel="",
    channel_type="EDITORIAL_AUTHORITY",
    market="NA",
    monthly_traffic_or_views=0,
    comp_comm_pct=0.0,
    discount_pct=0.0,
    promo_code="",
    rank_position_in_article=0,
    momcozy_present=False,
    momcozy_rank=0,           # 0 means absent/unknown
    planned_fan_discount_pct=10.0,
)
```

4 个新工具都支持 `csv_text`。`uncloak` 的 `csv_text` 用于批量 URL 解包；`plan_momcozy_affiliate_poaching_counter_offer` 的 `csv_text` 只用于批量目标评估，不持久化。所有 `csv_text` 遵循 10MB inline CSV 全局上限，单工具可以更严格。`uncloak` 批量静态模式最多 100 行，联网模式最多 20 行。poach planner 的攻击者可控文本字段有字符级上限（competitor 120、publisher_name 240、publisher_domain_or_channel 253、promo_code 80、channel_type 80、market 16）；其批量输入最多 100 行/256KB，累计 planner 输出预算为 1MB，防止低权限 MCP 调用把输入放大成数十 MB 响应。`/mcp` transport 另有 12MB request-body、16 条 JSON-RPC batch、4MB serialized-response、每认证 principal 120 RPC/min、资源密集工具 12 calls/min 的可用性护栏。

### 6.3 DuckDB

```sql
CREATE TABLE IF NOT EXISTS brand_bidding_incidents (
  snap_id INTEGER PRIMARY KEY,
  source_filename VARCHAR,
  uploaded_at VARCHAR,
  result_json VARCHAR
);

CREATE TABLE IF NOT EXISTS competitor_aff_snapshots (
  snap_id INTEGER PRIMARY KEY,
  source_filename VARCHAR,
  uploaded_at VARCHAR,
  result_json VARCHAR
);
```

- 每张表只保留最新 snapshot，`snap_id=1`。
- 写操作全部包 `DB_WRITE_LOCK`。
- reset 只删除对应表，不影响其他模块。

### 6.4 Data Hub、来源优先级与成本

`max_cost_usd=0.0` 是安全默认。

Brand Guard 使用 `execute_routed_collection(..., scenario="serp_seo_geo", force_refresh=True, serp_result_type="paid")`。Competitor Aff 使用 `scenario="social_video_voc"` 采集零成本 YouTube/Reddit，使用 `scenario="serp_seo_geo"` 采集 SERP 触点；Competitor Aff 的 SERP 触点不是 Brand Guard 执法证据，因此保留 mixed/organic 语义，不要求全是 paid rows。

市场映射必须精确，不再使用 NA/EU 粗映射：

| market | Litescrape `gl/hl` | DataForSEO `location_code/language_code` |
|---|---|---|
| US | `us/en` | `2840/en` |
| CA | `ca/en` | `2124/en` |
| GB | `uk/en` | `2826/en` |
| DE | `de/de` | `2276/de` |
| FR | `fr/fr` | `2250/fr` |

Brand Guard scan 一次只扫一个市场。Competitor Aff 的 `NA` SERP fan-out 为 `US+CA`，`EU` SERP fan-out 为 `DE+GB+FR`。

所有 provider 的 paid SERP row 在 provider/client 边界统一为：

```json
{
  "serp_item_type": "paid",
  "position": 1,
  "title": "...",
  "description": "...",
  "display_url": "...",
  "ad_url": "...",
  "advertiser_domain": "..."
}
```

`ad_url` 优先取 tracking link / target link；`display_url` 只用于展示域名对照，不能替代跳转链取证。

Competitor Aff 的确定性查询矩阵固定为每个竞对 3 条：

```text
{competitor} breast pump review
{competitor} breast pump discount code
best wearable breast pump {competitor}
```

Monid YouTube/Reddit 只使用前两条，避免无控制地消耗共享免费池。付费 SERP 在执行前先汇总全部 query × market 的估算成本；若总估算成本超过 `max_cost_usd`，必须在任何付费调用前阻断，不允许先烧一部分再失败。

来源优先级固定：

1. `upload-csv` 或 MCP `csv_text`：只使用用户证据，不外采。
2. Brand Guard `scan`：`max_cost_usd > 0` 才允许 Litescrape/DataForSEO live SERP，并强制 `force_refresh=True`；`max_cost_usd=0` 或无可用 Key 时使用 deterministic replay。
3. Competitor Aff `scan`：先尝试既有零成本 Monid YouTube/Reddit 采集；`max_cost_usd > 0` 时才追加 Litescrape/DataForSEO SERP；零成本采集与付费采集都无可用行时使用 deterministic replay。
4. `summary`：只读取快照；无快照时展示 deterministic sample，不隐式外采。

成本规则：

- 0 成本时不会扣 Litescrape/DataForSEO。
- live SERP 需要 operator 显式设置正数 `max_cost_usd`。
- 每个 keyword × market 先估算成本；超过调用上限、单次上限或单日工作区上限即阻断。
- 上游实际扣费超过调用 cap 时按 Data Hub 规则入账并返回 `BLOCKED_MAX_COST_CAP`，不改写为 $0。
- Brand Guard scan 默认只做静态解包；`allow_network=true` 时才对可疑链做零信任联网解包。

输出统一带 `cost_receipt`、`waterfall_trace`、`cache_hit`、`paid_coverage`。`paid_coverage` 结构固定为：

```json
{
  "requested_serp_items": 0,
  "returned_serp_items": 0,
  "paid_items": 0,
  "coverage_ratio": 0.0,
  "is_complete_paid_serp_coverage": false
}
```

`is_complete_paid_serp_coverage=false` 时，结果不得被命名为完整付费 SERP 巡检。

## 7. Trigger Hub

`trigger_hub.py` 增加 `brand_guard` collector：

- `P0_AFFILIATE_TM_HIJACK` -> `TIER2_SAFETY_TRACKING_DEFENSE`
- `P0_COPYCAT_PHISHING` -> `TIER1_COMPLIANCE`
- `P0_COMPETITOR_TM_INFRINGEMENT` -> `TIER1_COMPLIANCE`

只折叠摘要，不复制完整跳转链。`SCANNED_ENGINES` 增加 `brand_guard`。

## 8. 前端设计

两个面板属于 Operate 模式，目标是证据密度、状态清晰和移动端稳定。

### 8.1 Brand Guard 面板

在 `02 诊断与对账` 新增 `品牌词违规竞价抓捕 (TM+)` 分段，容器为 `#sub-02-brandguard`。

层级：

1. 4 张 KPI 瓷卡：P0 内鬼联盟劫持、预估月佣金漏损、P0 商标侵权/钓鱼、P2 合规竞品截流。
2. 扫描与取证工具条：市场、关键词、maxCost、provider、上传、样本、reset、导出。
3. 单 URL 解包器：默认静态剥离；联网模式必须显式勾选。
4. `.table-scroll` 违规证据表。
5. 右侧证据 drawer：hop chain、指纹参数、执法文书、一键复制。

guest 下隐藏扫描、上传和 reset 控件；server 仍 fail-closed。

### 8.2 Competitor Aff 面板

在 `04 货盘与排期` 新增 `站外竞对 Aff 布局与挖角雷达` 分段，容器为 `#sub-04-competitor-aff`。

层级：

1. 竞对布局卡片：网络组合、DTC vs Amazon 占比、佣金带、四层渠道分布、异动信号。
2. 信号解释条：每个信号可查看阈值和证据数量。
3. `.table-scroll` Poaching Watchlist。
4. 右侧挖角 drawer：财务账本、库存账本、策略结果、双语 BD 建联信、合规闸摘要；合规未 veto 时才允许一键复制。

### 8.3 降级态

必须明确显示：

- `sample_builtin`
- `uploaded_csv`
- `deterministic_replay`
- `live_provider`

若 live SERP 未返回 paid placement，页面必须提示：

```text
本次上游未返回付费广告位覆盖；以下结果不得视为完整付费 SERP 巡检。
```

### 8.4 视觉约束

- 顶栏严格 5 个 `.nav-link`。
- `static/cmdk.js` 仍是最后一个 script。
- `brand_aff_intel.js` 插在 `data_hub.js` 后、`cmdk.js` 前。
- 新增 UI 不使用 gradient。
- 新增 UI 不使用 `border-left` accent pattern。
- 新增 UI 字号不低于 12px。
- 390px 移动端卡片单列，表格只在 `.table-scroll` 内横滚，页面不横向溢出。
- 动态文本继续用 `escapeHtml()`；URL 不进未转义 HTML 属性拼接。

## 9. 错误处理

输入错误：

- 非 `.csv` -> 400
- CSV >10MB -> 413
- 缺少关键列 -> 400，返回缺失列名
- keywords 超过 30 -> 400
- Brand Guard scan 的 `market` 只接受单市场 `US|CA|GB|DE|FR`，默认 `US`；不在 v4.8 做 `ALL` fan-out，避免单请求放大付费 API 成本与同步 HTTP 超时
- Competitor Aff scan 的 `market` 只接受 `NA|EU`，默认 `NA`；`poach-brief` 也只接受 `NA|EU`
- market 不符合对应上下文 -> 400
- 单份 CSV 最多解析 5000 行；超过后返回 400，不截断后假装完整

Brand Guard CSV 最小列：

```text
keyword, market, position, ad_url, display_url, title, description
```

Competitor Aff CSV 最小列：

```text
competitor, market, publisher_name, publisher_domain_or_channel, outbound_aff_url
```

Brand Guard CSV 全量可选列：

```text
keyword, market, position, title, description, display_url, ad_url, serp_item_type, captured_at
```

Competitor Aff CSV 全量可选列：

```text
competitor, market, publisher_name, publisher_domain_or_channel, channel_type,
content_url, outbound_aff_url, detected_network, destination_type, promo_code,
discount_pct, est_commission_pct, cookie_days, rank_position_in_article,
momcozy_present, momcozy_rank, monthly_traffic_or_views
```

布尔字段只接受 `true/false/1/0/yes/no` 的可判定形式；无法判定时置空并进入 `normalization_warnings`，不得猜成 `false`。

网络错误：

- 单跳 DNS/SSRF 非法：停止该链并记录 `blocked_reason`；受限目标包括私网、metadata、CGNAT/shared address space 与 IPv4-mapped 形式的受限 IPv4 地址。
- 单跳超时/5xx/非 HTML：终止该链，保留已取证 hops，不伪造 final URL。
- 最多 8 跳；超过后标记 `MAX_HOPS_EXCEEDED`。
- 不做指数重试。
- `allow_network=false` 时绝不发请求。

扫描错误：

- 单 keyword 失败进入 `scan_errors`，不拖垮整批。
- 全部失败返回 `FAILED` 或 `BLOCKED_*`，不写空快照。
- 部分成功返回 `PARTIAL_SUCCESS`。
- deterministic replay 显式标记，不伪装 live。
- 前端必须显式渲染 `status` 与 `scan_errors`；`blocked_before_provider_call` 使用独立来源标签。`FAILED` 或 `BLOCKED_*` 响应中的 replay/sample/空结果不得渲染成证据、竞对卡片、信号或挖角决策，完成 toast 也只能用于 `OK/PARTIAL_SUCCESS`。

MCP 错误：

- RBAC 返回结构化 `ERR_MCP_FORBIDDEN_ROLE`。
- 输入/SSRF 错误返回结构化 JSON，不泄露 traceback。
- 不输出 provider key、session token 或 MCP token。

## 10. 测试与验收

新增 `tests/test_step22_v48_brand_aff_intel.py`，必须包含：

1. `test_redirect_uncloaker_extracts_12_affiliate_networks_and_catches_direct_link_hijack`
2. `test_brand_guard_whitelist_exempts_clean_momcozy_and_aeroflow_ads`
3. `test_brand_guard_distinguishes_trademark_infringement_copycat_and_legal_conquest`
4. `test_uncloaker_enforces_per_hop_ssrf_guard_blocking_private_and_tencent_metadata`
5. `test_competitor_aff_four_tier_classification_and_amazon_levanta_blitz_signal`
6. `test_poaching_calculator_enforces_margin_floor_eu_vat_and_90pct_inventory_reroute`
7. `test_csv_text_inline_bridge_works_for_remote_sage_mcp_calls`
8. `test_mcp_55_tools_annotations_and_async_handoff_for_new_scanners`
9. `test_rbac_three_roles_and_10mb_csv_guard_on_v48_routes`
10. `test_kander_line_budget_impeccable_zero_new_warnings_and_5_step_nav`

原则：

- 不访问真实外网。
- SSRF 测试用 fake transport / monkeypatch。
- paid SERP provider 测试用 fake payload。
- MCP async handoff 用 `X-MCP-Wait-Budget-Sec: 0.05`。
- UTF-8-BOM 直接断言首字节。
- `PROVIDER_KEY_SPECS` 必须仍为 8 项。
- 现有 hardcoded 51 的测试、README、`tools` 页面 fallback 和 manifest 断言同步为 55。

静态验收：

```bash
python -m pytest -q
python -m compileall ad_growth app.py mcp_server.py daily_patrol.py
node --check static/*.js
docker compose --env-file .env.prod.example config > /dev/null
```

浏览器验收为 12 个组合：`1440×900`、`768×1024`、`390×844` × light/dark × Brand Guard/Competitor Aff 两个面板。每个组合检查 drawer、横向分段滚动、表格容器滚动、`overflowX=false`、`console errors=0` 与 `page errors=0`。

## 11. 发布与回滚

实现分支：`task/v48-brand-aff-intel`。

按当前 Kander `main-develop`：

1. task branch -> `develop`
2. 全量验收后，经用户确认 `develop` -> `main`
3. 生产从 `main` 的 release commit 构建

发布前：

- 确认 `/opt/AD-Growth` 工作区干净。
- 备份 DuckDB 到 `/opt/ad-growth-backups/`。
- 保留现有 nginx 配置。
- 镜像 tag 更新为 `momcozy-ad-growth:4.8.0-brand-aff-intel`。
- `pyproject.toml` version 更新为 `4.8.0`。

生产命令：

```bash
cd /opt/AD-Growth
git fetch origin
git checkout main
git pull --ff-only origin main
docker compose --env-file .env.prod up -d --build ad-growth
```

发布后验收：

- `/healthz` 返回 `4.8.0-brand-aff-intel`
- 未认证 `/mcp` 仍 401
- admin 登录成功
- `/api/v4/mcp-manifest` exactly 55
- Bearer initialize 成功
- 新 4 个工具按角色出现/隐藏正确
- 两个 summary endpoint 全角色可读
- scan/upload/reset 在 guest 下 403
- `/tools` 无 console error
- 新面板 12 组合矩阵无横向溢出

回滚：

- v4.8 只新增 DuckDB 表，不破坏 v4.7 读取。
- 必要时切回 v4.7 commit/image `momcozy-ad-growth:4.7.0-mcp-standard` 并重建容器。
- DuckDB 备份只作为极端损坏场景恢复点，不作为默认回滚动作。
