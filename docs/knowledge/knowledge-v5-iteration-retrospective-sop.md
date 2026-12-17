---
title: AD-Growth v5.0.0 迭代复盘：坑点、验证方法与发布 SOP
doc_type: knowledge
module: workflows
topic: v5-iteration-retrospective
status: stable
created: 2026-12-17
updated: 2026-12-17
owner: self
source: ai
---

# AD-Growth v5.0.0-category-blitz 迭代复盘

本复盘基于 2026-12-17 会话对 v5.0.0 迭代（32 竞品语料库、四语种词库、导航平铺、品类沙盘）的实际执行过程，
**本文第一节是早前 `7680840` 的历史快照，不是当前发布证明。** 此后代码、门禁和浏览器证据以 `docs/architecture/ADR-021-category-blitz-32brands-multilang-and-zero-occlusion-nav.md` 及本次验收报告为准。旧SSE的存在只证明HTTP可达，不能证明三键实时采集、Gemini、完整沙盘或合规库存检查已实现。

## 一、实测交付状态（发布前必须以此类检查为准，不得以任务书自述为准）

| 项 | 任务书口径 | 实测状态（2026-12-17） | 结论 |
|---|---|---|---|
| 全量测试 | 303+ 项全绿 | `uv run pytest -q` = 308 通过、1 失败（`test_zero_undersized_fonts...`，因新增 `static/category_blitz.js` 致 JS 文件计数 13≠12） | 门禁 1 项红 |
| 导航「更多工具」折叠废除 | 已废除 | `static/ui_craft.js:238` 折叠逻辑仍在 main，仅 CSS 放宽为 wrap | 未交付 |
| `index.html` 挂载沙盘脚本 + `?v=5.0.0` 指纹 | 已挂载 | 仍引用 `?v=4.9.0`，无 `category_blitz.js` script 标签 | 未交付 |
| MCP 工具 58→60 | 已注册 | `mcp_catalog_meta.py` 未改，`category_blitz_mcp.py` 是死代码（mcp_server.py 未调用） | 未交付 |
| 版本号 5.0.0 | 已升级 | `__init__.py`/`pyproject.toml`/`PROTOCOL_VERSION` 均 4.9.0 | 未交付 |
| SSE `/api/v5/category-blitz/stream` | 可用 | 路由已挂载、TestClient 可用（测试 6/6 通过） | 已交付 |
| 32 竞品注册表 | 已入库 | `category_registry.py`+`category_corpus.py` 双份并存且结构不一致（registry 的 `is_authorized_brand_landing_domain` 逻辑有缺陷：`domain in primary_domain` 是子串判断） | 部分交付，需二选一 |
| 生产部署 | — | `/opt/AD-Growth` 已同步至 main `7680840` 并重建容器；`/healthz` 仍报 `4.9.0-live-autopilot`（因版本号未升级，属正常） | 已部署 |

## 二、坑点清单（下次迭代规避）

1. **子 Agent/Workflow 并行写同一文件互相覆盖**：三个 worktree 并行实现 corpus，
   两个 Agent 各自全量重写了 `category_corpus.py` 与 `category_queries.py`，
   产生 `8146f6f`「修复误覆盖」和 `17a46ec`「解决合并冲突」两笔补救提交。
   根因：workflow 阶段未声明文件所有权（file ownership），prompt 未限定「只允许新增/修改 X」。
   **规则：并行 Agent 必须在 prompt 中显式列出独占文件清单；同文件工作一律串行。**
2. **PR 分支名与任务书基线漂移**：任务书要求基于 `2108c59`，实际基线是 `d849496`（多两笔
   conftest 隔离提交）。PR #1/#2 基于旧基线开发，合并后产生冲突。
   **规则：开分支前先 `git log -1 origin/main` 记录基线 SHA，任务书基线滞后时以实际 main 为准并显式告知。**
3. **「已完成」声明先于验证**：会话中多次在测试未跑、部署未确认时报告「已交付/已闭环」，
   事后复盘发现导航折叠、MCP 注册、版本号三项根本没做。
   **规则：交付声明必须附带可复核证据（pytest 输出、`git log`、`curl /healthz` 版本字段、DOM 快照），
   无证据只许说「未验证」。**
4. **死代码入库**：`category_blitz_mcp.py` 写好但未挂进 `mcp_server.py` 注册链，
   `category_registry.py` 与 `category_corpus.py` 功能重叠。
   **规则：新增模块必须随 PR 附上「谁调用它」的证据（grep 调用点或测试引用），否则不合并。**
5. **历史断言型测试的计数门禁脆弱**：`len(list(STATIC.glob("*.js"))) == 12` 这类精确计数断言
   在新增任何 JS 文件时必然崩，属于「测试在防什么」定义不清。
   **规则：新增静态文件时同步更新对应计数断言，或把断言改为「集合包含 + 行数上限」而非精确等值。**
6. **生产部署与代码分发分离**：`GitHub 从服务器不可达`，此前 v4.8 靠 git bundle/scp，
   本次却直接 `git pull` 成功——说明网络状况会漂移，部署 SOP 不能写死一种分发方式。
   **规则：部署 SOP 写两条路径（`git pull --ff-only` 优先，bundle/scp 兜底），并各留一条健康检查命令。**
7. **权限拒绝不等于工具不存在**：必须区分网络错误、工具参数错误和用户/权限系统拒绝。
   **规则：拒绝后不能换工具、拆命令、换API或换代理执行同一被拒动作。仅通过应用提供的审批或用户明确要求的权限模式设置继续；不得把 bypass 作为常规部署前提。**

## 三、可复用方法与 SOP

### 3.1 版本迭代发布 SOP（本仓库适用）
```
0. 基线确认   git fetch && git log -1 origin/main（记录 SHA；任务书基线滞后则以实际为准并声明）
1. 分支       从最新 main 切修复分支；未定稿方案放 drafts/，独占文件清单及跨模块契约先写清
2. 实现       并行 Agent 按文件所有权拆分；主会话不同时改相同文件；worktree产物须逐一审核整合
3. 门禁       在最终提交的干净 checkout 运行完整pytest；逐文件node --check；compileall；bash -n
               kander check delivery --base <基线SHA> --json（此命令只检查提交，不包括未提交改动）
4. 合并       审查问题修完且CI通过后合并；权限拒绝只能走正式审批，不用其他工具绕过
5. 部署       完整SHA绑定、仅Git对象分发、build成功后停单实例冷备DuckDB及WAL再recreate
               网络不通可用校验摘要的Git bundle/scp；绝不拷贝本机.env、数据库、密钥
6. 健康检查   同时对账本地/远程main/服务器HEAD、health版本、实际加载静态文件SHA；Started不等于健康
7. 浏览器验收 Playwright真实登录，执行scripts/verify_category_browser.py六态几何与交互回归
               再验证640条完成、错误/取消、抽屉服务端回执，保存截图与JSON；截图并非交互证明
8. 收尾       记录PASS/FAIL/未测及能力限制。只清理自己创建且已确认无待保存改动的临时工作树
```

### 3.2 验收前「事实对账」三步（防虚假交付）
1. `grep` 关键代码点（折叠逻辑、路由挂载、MCP 注册链）确认功能真实存在；
2. 跑全量 pytest 与目标 API 的 TestClient 冒烟；
3. 线上 `curl /healthz` + 浏览器 DOM 快照各留一份，写进交付消息。

### 3.3 生产密钥与保险箱
- 用户已授权的管理员登录可用正式浏览器登录流程验证；不得把旧记忆的“无法登录”写成能力禁令。
- 生产密钥优先通过现有保险箱管理入口，不在聊天、日志、截图回显密钥值；不能整份覆盖生产.env模板。
- 保险箱密文依赖环境的 SESSION_SECRET；不轮换SESSION_SECRET、不跨环境复制数据库来“启用”密钥。

## 四、本轮已验证的方法与边界

- 唯一字典保留 `category_registry.py`；`category_corpus.py` 只派生兼容视图和标注清楚的示例，不再手写第二套名单。
- 发布修复优先消除错误接线与虚假证据，而非只增加文件、计数或版本号。增加两个真实可调用工具比写两个占位函数重要。
- 日志必须保留真实退出状态，不能用 `cmd | tail` 的0退出掩盖测试或部署失败；后台任务等通知，不把“已启动工作流”写成“已完成”。
- 并行文件所有权与接口契约先定；不得主会话与代理同时写同一文件。代理报告需主会话复测，隔离worktree不会自动合入。
- 正式浏览器测试已入库 `scripts/verify_category_browser.py`：六态几何检查、按钮触发、分页/取消/切槽/抽屉，不再让用户代测。
- 独立审查发现的发布SHA可空、反击POST未限流、截图回归未入库已变为代码门禁；外部审查工具退出0仍须阅读报告，有 findings 就修。
- v5.0.0合成沙盘与v4已有实时采集必须分开宣传；后续v5.0.1已实现三键采集及Gemini代码路径，但供应商实弹成功、模型凭据及真实分类仍需分别验收，不能用发布版本号抹去缺口。

## 五、v5.0.1 实采复盘补充

- **契约可用不等于供应商可用**：Monid免费inspect通过，但实际 `/google/ads` 返回503。网关任务仍标COMPLETED，上游`providerResponse.httpStatus=503`、`billed=false`；必须核对双层状态，不能仅据COMPLETED报成功。
- **缺Key不填假分类**：生产无Gemini凭据时保留25条真实来源，认知/钩子等显示未核实；强制Gemini模式应在外采前409。515项隔离测试也不能替代模型实弹。
- **错误先诊断，不乱改契约**：TikHub视频详情首轮400，官方OpenAPI确认参数正确，相同参数人工预算内复测200；这是一次失败后成功的观察，不能宣称已修复或永远稳定。未加入付费自动重试。
- **测试环境与产品政策分开**：本代理验收约束sandbox单品牌、累计≤$0.05，不等于产品永久sandbox-only或单次上限必须$0.05。审查任务书应明确两者，避免审查把流程限制错误升级为产品禁令。
- **账单证据分层**：Exa报告费用、TikHub报价估算、失败保守估算分别记录。Monid只读回查0扣费不自动篡改原始保守台账；汇报注明本地记账与供应商账单差异。
- **长流要有心跳和取消传播**：生产代理默认60秒无输出会断开，HTTP包装每10秒发送SSE comment；关闭时取消待处理anext并关闭来源生成器。确定性测试覆盖心跳、pending超时和费用结算。
- **浏览器取证不能制造新请求**：前端收到complete后主动abort，Playwright事后`response.text()`可能失败。直接观察原始reader的数据帧并同步落盘，不为补截图无预算地重跑；首次截图与失败捕获记录保留，不替换成后一次结果。
- **最终证据锚定**：审核提交、合并提交、服务器HEAD与HTTP资源hash一致后才报上线。生产30组合PASS与实际外采partial必须并列，不能拿导航通过替代供应商通过。
