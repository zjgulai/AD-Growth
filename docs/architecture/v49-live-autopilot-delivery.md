---
title: AD-Growth v4.9.0-live-autopilot 交付说明
doc_type: architecture
module: ad-growth
topic: v49-live-autopilot
status: stable
created: 2026-12-17
updated: 2026-12-17
owner: self
source: human+ai
---

# AD-Growth v4.9.0-live-autopilot 交付说明

## 1. 交付基线

- 基线与任务范围：在 `1c656942a4c9c48b83eee072da44d62ccd884c0a`（v4.8.1-craft 基线加项目 Kander `main-only` 配置）上交付 v4.9.0-live-autopilot。
- 任务分支：`task/v490-live-autopilot`。
- 集成结果：已合并并推送至 `origin/main`，提交 `de81fe9293de81eb6afe4c757a77dbd20acdddbe`。
- 定位：把已充值的 Exa、Monid、TikHub 三键接入现有 Data Hub、Brand Guard 与 Competitor Aff 链路，形成受预算、账本、缓存和三槽隔离约束的实时数据引擎；不新增一级或二级导航标签。

## 2. 新增与修改文件

### 2.1 新增文件

| 文件 | 行数 | 职责 |
|---|---:|---|
| `ad_growth/exa_client.py` | 194 | Exa `POST /search` 与 `POST /contents` 纯净 HTTP 适配器，支持 auto/lite 载荷与 `costDollars.total` 回执 |
| `ad_growth/monid_client.py` | 172 | Monid `/v1/inspect`、`/v1/run`、`/v1/runs/{runId}`、`/v1/runs?limit=1` 适配器与双状态零误扣费守卫 |
| `ad_growth/tikhub_client.py` | 175 | TikHub YouTube 搜索/视频详情简介外链提取与 TikTok 达人公开指标核验 |
| `ad_growth/autopilot_mcp_tools.py` | 79 | 注册 3 个 v4.9 新 EMG-MCP 工具（55 → 58） |
| `ad_growth/live_autopilot_service.py` | 305 | Brand Guard / Competitor Aff 付费编排、预算预占、缓存与账本 |
| `ad_growth/tikhub_autopilot.py` | 69 | TikHub MCP 工具的预算门禁、缓存与账本包装层 |
| `ad_growth/exa_verify.py` | 54 | Exa 默认本地验活与显式付费探针门禁 |
| `tests/test_step24_v49_live_autopilot.py` | 329 | v4.9 验收测试：保险箱、Exa、Monid、TikHub、缓存、预算、槽位、MCP 与 UI 约束 |
| `docs/adr/ADR-020-tri-key-live-autopilot-exa-monid-tikhub.md` | 41 | 三键实时自动驾驶架构决策记录 |

### 2.2 核心修改文件

| 文件 | 行数 | 变更摘要 |
|---|---:|---|
| `ad_growth/credential_vault.py` | 313 | `PROVIDER_KEY_SPECS` 扩为 9 键，新增 `EXA_API_KEY` 钉死域名与本地/付费验活分流 |
| `ad_growth/data_hub_store.py` | 239 | 新增 `allow_monid_paid_wallet` 列与旧库兼容迁移；scoped cache key 与缓存 metadata；`spend_today_usd` 计入所有正费用状态 |
| `ad_growth/data_hub_router.py` | 155 | Policy API 透传钱包开关；可用 `allow_paid_probe` 显式触发 Exa 付费验活 |
| `ad_growth/data_router.py` | 375 | 新付费连接器钱包/零锁门禁、scoped cache、失败/取消账本与缓存来源保留 |
| `ad_growth/data_router_budget.py` | 63 | 正数预算预占约束与 `paid_wallet_allowed` 统一判定 |
| `ad_growth/data_catalog.py` | 205 | 新增 Exa/Monid/TikHub 相关连接器与 store-aware 就绪判定 |
| `ad_growth/brand_aff_service.py` | 503 | Brand Guard 直连 Key → Monid 付费 SERP → 回放/CSV 瀑布流；Competitor Aff Exa + TikHub 并行双引擎 |
| `ad_growth/mcp_catalog_meta.py` | 265 | 58 工具元数据、3 个新工具注解与 12 个 heavy async handoff |
| `ad_growth/skill_protocol.py` | 351 | 版本、工具分组与三键工作流同步至 4.9.0 |
| `ad_growth/config.py` / `ad_growth/provider_clients.py` | 63 / 372 | 新增 Exa/Monid 配置项与 Monid 客户端守卫 |
| `static/brand_aff_intel.js` / `static/data_hub.js` / `static/tools.js` | 340 / 322 / 296 | 引擎就绪灯、Monid 选项、9 键保险箱、钱包开关、取消进度与成本回执 |
| `static/ui_craft.js` / `static/index.html` / `static/tools.html` / `static/mcp_hub.js` | 329 / 902 / 175 / 211 | 新增枚举中文映射、版本指纹与 58 工具显示 |
| `mcp_server.py` / `app.py` / `pyproject.toml` / `docker-compose.yml` | 108 / 844 / 26 / 66 | 版本 `4.9.0-live-autopilot` 与工具注册 |
| `README.md` / `docs/SPEC.md` / `docs/MCP_STANDARD_v1.md` | 202 / 260 / 244 | 同步三键架构、9 键保险箱与 58 工具契约 |
| `.env.example` / `.env.prod.example` | — | 新增 `EXA_API_KEY`、`ALLOW_MONID_PAID_WALLET=false`、`MONID_SERP_PROVIDER`、`MONID_SERP_ENDPOINT` 占位 |

历史测试中的版本号、工具计数、供应商键数量断言已同步更新；接口与语义保持向后兼容的旧测试不做无关修改。

## 3. 三键链路验收摘要

### 3.1 Exa

- `EXA_API_KEY` 成为第 9 个保险箱密钥，钉死 `api.exa.ai` / `mcp.exa.ai`；DuckDB 中为 `enc:v1:` 密文，Admin 仅见末 4 位，Operator/Guest 零掩码。
- 默认验活仅做本地格式校验（`FORMAT_VALID_UNVERIFIED`，0 HTTP、0 费用）；仅当显式 `allow_paid_probe=true`、`max_cost_zero_lock=false`、`allow_monid_paid_wallet=true` 且预算允许时，才向固定 `https://api.exa.ai/search` 发 lite 探针并写成本回执。
- `auto` 模式发送 `contents.highlights=true` 与 `contents.extras.links=25`；`lite` 模式只发送 highlights；优先读取 `costDollars.total` 作为估算回执。
- `extras.links` 与 highlights 进入 Competitor Aff 联盟指纹提取、渠道分类与保毛利挖角链路。

### 3.2 Monid

- `data_hub_policy.allow_monid_paid_wallet` 默认 `false`，支持旧库无损迁移与一键回退；`max_cost_zero_lock` 具有硬优先权。
- 钱包关闭时确定性返回 `BLOCKED_MONID_PAID_WALLET_DISABLED`；开启且关闭零锁后受 `per_run_cap_usd` 与 `daily_workspace_cap_usd` 约束；关闭后立即恢复拦截。
- 客户端执行双状态守卫：必须 `status == "COMPLETED"`、`providerResponse.httpStatus` 为 2xx（若存在）且 `output` 非空；非 2xx、非 COMPLETED 或空输出记账 `$0.00`、不写缓存并返回可读中文错误。
- 费用读取 `cost.value` 或 `billing.actualCost`（微美元换算）；Brand Guard `eu_main` 槽位实测抓到 `P0_AFFILIATE_TM_HIJACK` 并只写入 `eu_main`，不污染 `na_main`。
- Monid 付费 SERP 的 `MONID_SERP_PROVIDER` / `MONID_SERP_ENDPOINT` 未在官方文档中硬编码，必须显式配置并用 `/v1/inspect` 核验；缺配置返回 `BLOCKED_MONID_SERP_UNCONFIGURED`。

### 3.3 TikHub

- 使用已验证端点 `/api/v1/youtube/web/search_video` 与 `/api/v1/youtube/web_v2/get_video_info_v2` 提取视频简介中的外链与 `CODE/PROMO/OFF` 折扣码并送入联盟指纹提取。
- TikTok 达人核验使用公开接口拉取近期作品样本，输出中位播放量与互动率；不输出无依据的完播率或达人真伪结论。
- MCP 包装层具备钱包/零锁门禁、`max_cost_usd=0.03` 默认上限、每日预算预占、缓存与成功/失败/取消账本。

### 3.4 预算、缓存、三槽与 MCP

- 三个付费来源均受 `max_cost_zero_lock` 与 `allow_monid_paid_wallet` 约束，不落入 `free_zero` 或零估价绕过路径。
- 新付费连接器缓存 key 包含 scenario、query、market、workspace slot、connector 与关键请求参数；缓存持久化 rows 与 provider/source 证据，重复请求命中缓存时 `$0.00` 且不增加外部 HTTP。
- 成功、失败、取消、超时及限流均写审计账本；`spend_today_usd` 计入所有 `cost_usd>0` 状态。
- 业务快照跟随活跃槽位（`na_main` / `eu_main` / `sandbox`）；9 键保险箱、全局策略与配额账本固定读写 root DB。
- EMG-MCP 工具精确为 58 个；新增 3 个工具均带 4 项布尔 `ToolAnnotations`、角色与 `supports_async_handoff=true`，输出零密钥泄露。

### 3.5 界面

- 无新增一级或二级导航；主站仍为 5 个 `.nav-link`。
- `05 → 数据源路由与密钥保险箱` 与 `/tools` 展示 9 张密钥卡（含 Exa）；新增 Monid 付费钱包开关；品牌词与竞对 Aff 面板展示三引擎就绪灯、Monid provider 选项、可取消进度与 `cost_receipt` 美元回执。
- 新增枚举均进入 `ui_craft.js` 中文映射；静态资源指纹为 `?v=4.9.0`。

## 4. 验证与门禁

| 门禁 | 结果 |
|---|---|
| `pytest -q` | **302 passed**（含 `test_step24_v49_live_autopilot.py` 13 项） |
| `compileall ad_growth app.py mcp_server.py daily_patrol.py` | PASS |
| 全部 `static/*.js` `node --check` | PASS |
| `docker compose --env-file .env.prod.example config` | PASS |
| `kander check delivery --base 1c65694 --json` | `status=pass`，`added_over_limit=[]`，`crossed_limit=[]` |
| `impeccable detect static --json` | **0 warnings** |
| secret pattern scan | 0 发现 |
| `scripts/measure_craft_baseline.py` | `nav_links=5`、0 小字号、0 粗 `border-left`、API 200 |
| 浏览器矩阵（Playwright） | **104/104 状态通过**：桌面 1440×900 / 移动 390×844 × Light/Dark；覆盖 5 个一级视图全部二级分段（含溢出项）、`05` 9 键保险箱、品牌词/竞对 Aff 交互探针与 `/tools`；`overflowX=false`、console/page error=0、可见裸露枚举=0 |

## 5. 偏差、边界与未执行项

- **`brand_aff_service.py` 行数**：503 行，高于任务书原写的 `<360`。按用户确认的“保留基线语义、新逻辑放独立模块”决策执行，未强拆历史逻辑；新增编排均在独立新模块中。
- **真实外呼边界**：测试全程使用 mock/本地响应，未调用真实 Exa、Monid、TikHub 付费接口，也未读取或打印真实密钥。
- **生产部署**：未在代码会话内 SSH 或重建腾讯云容器；上线命令与三键配置流程见下节。
- **独立审查**：曾启动的独立审查子代理未在合理时间内产出结论，已停止并清理其 worktree；本次以全量测试、静态门禁、Kander delivery 与动态浏览器矩阵作为交付证据。
- **Exa 付费探针入口**：页面“一键验活”保持本地校验；需要付费探针时须由 Admin 在满足钱包/预算门禁后显式调用 `POST /api/v4/credentials/EXA_API_KEY/verify?allow_paid_probe=true`。

## 6. 腾讯云滚动更新与三键填入

### 6.1 `.env.prod` 补充项

Monid 付费 SERP 需要显式配置经 `/v1/inspect` 核验的 provider/endpoint：

```bash
MONID_SERP_PROVIDER=<inspect 核验过的 provider>
MONID_SERP_ENDPOINT=<inspect 核验过的 endpoint>
# 可选: MONID_SERP_INPUT_JSON={"query":"momcozy"}
ALLOW_MONID_PAID_WALLET=false
```

未配置时 Brand Guard 会返回 `BLOCKED_MONID_SERP_UNCONFIGURED`，不会发起付费调用。

### 6.2 滚动重建

```bash
cd /path/to/AD-Growth
git fetch origin main
git pull --ff-only origin main
docker compose --env-file .env.prod up -d --build ad-growth
docker compose --env-file .env.prod ps
curl -fsS http://127.0.0.1:8100/healthz
```

预期 `/healthz` 返回 `"version": "4.9.0-live-autopilot"`；原有 `na_main` 生产数据留在原槽位。

### 6.3 网页端激活步骤

1. Admin 登录 `https://aigc.sagegogo.com`，进入 `05 参数口径 → 数据源路由与密钥保险箱` 或 `/tools`。
2. 将 `MONID_API_KEY`、`TIKHUB_API_KEY`、`EXA_API_KEY` 粘贴入卡，依次点击「加密保存」→「一键验活」。
   - Exa 默认显示「格式有效·未联网验证」属于预期（0 HTTP / 0 费用）。
   - 如需 Exa 付费探针：先完成第 3 步并关闭零锁，再显式调用 `POST /api/v4/credentials/EXA_API_KEY/verify?allow_paid_probe=true`。
3. 在熔断策略条关闭「纯白嫖锁」，打开「允许调用 Monid 充值余额 (0-Markup 付费池)」，保持单次上限 `$0.50`、单日上限 `$5.00`，点击「保存策略」。
4. 切到 `NA 北美` 或 `EU 欧洲` 槽位，进入 `品牌词违规竞价抓捕` 或 `站外竞对 Aff 布局与挖角雷达`，填写正数 `max_cost_usd` 后扫描；核对三盏引擎灯、分阶段进度、`cost_receipt` 与 `provider_mode`。

## 7. 相关文档

- 技术规范：[docs/SPEC.md](../SPEC.md)
- EMG-MCP 标准：[docs/MCP_STANDARD_v1.md](../MCP_STANDARD_v1.md)
- 架构决策：[ADR-020](../adr/ADR-020-tri-key-live-autopilot-exa-monid-tikhub.md)
- 项目说明：[README.md](../../README.md)
