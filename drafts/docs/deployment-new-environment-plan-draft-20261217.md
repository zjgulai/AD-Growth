---
title: 新服务器隔离部署与验收方案
doc_type: architecture
module: deployment
topic: luteos-new-environment
status: draft
created: 2026-12-17
updated: 2026-12-18
owner: self
source: ai
---

# 目标与当前阶段

将AD-Growth以独立Docker应用部署到新服务器`43.163.92.244`，从本地检查、代码适配与GitHub提交审查，推进到隔离发布、浏览器和真实链路验收；不干扰服务器已有产品，不丢失当前本机未提交内容。

用户已确认：正式域名know.luteos.com；新库、独立SESSION_SECRET、沿用已提供admin登录并重新录入Exa/TikHub/Monid/VOD；共享网关仅新增vhost并平滑reload；新环境实采新增总预算$0.10、单次≤$0.06。部署PR已合并为498b587，目标运行审查提交835bc7b（两者tree一致）。新站HTTPS、真实admin登录、60工具和30组浏览器验收已通过，89个原容器身份/启动状态保持不变；实采与LP证据仍独立核验。

SSH上传约60KB/s，用户进一步批准目标机独立2CPU/2GiB构建器重建。目标镜像固定基础摘要，52项Python依赖与已测本地镜像一致，源码摘要匹配；不宣称两端镜像字节相同。构建器现已停止。以下待批准措辞是最初方案的历史决策背景，现以本节批准范围和末节执行记录为准。

## 事实与纠正

- 新服务器SSH `ubuntu:22222`已用用户指定identity及已有known_hosts记录连接成功，非交互sudo与Docker权限正常。SSH密钥不复制到仓库、镜像或服务器。
- Linux x86_64，16 vCPU，约61GiB内存，约44GiB当时可用内存，磁盘空余约149GiB；Docker26.1.3、Compose2.27.1。
- 共89个容器、83个运行，采样无unhealthy。机器并非空白环境，应新增Compose项目而不是重装Docker或启动第二套占80/443的入口。
- 公共80/443由`ai_video_nginx`占用，所属项目`lighthouse`，入口配置宿主路径`/opt/ai-video/deploy/lighthouse/nginx.conf`，容器只读bind mount该文件。网络为`lighthouse_ai_video_net`，网关`172.20.0.1`。
- 现有产品包括视频服务、Momcozy审计及MCP、Shopify KB、FastGPT知识库、PR/内容代理、采集服务、BI等；`knowledge.luteos.com`已服务FastGPT，`ca.luteos.com`已服务审计/MCP，不得覆盖。
- 用户文字为`know.luteos.com`，链接目标却是`audits.luteos.com`；两域名均解析到新IP，且没有显式Nginx虚拟主机，需用户选定唯一正式域名。
- 两候选域名目前误落到default server，返回过期的旧域名证书；**不是全站证书过期**。已有`*.luteos.com`证书有效至2027-03-07，可在获准的新vhost复用，不重签、不替换其他站点证书。
- 新服务器`www.google.com`的A/AAAA均为公网，Google及Kindred HTTPS实际200/TLS正常；Monid/VOD无凭据请求为预期401，GitHub200。迁移有望解决旧出口的LP访问阻塞，但仍必须验证新应用容器和原始广告跳转，不凭地理位置直接判通过。
- 本机记忆中的旧版本/旧钱包/无法浏览器登录记录已过时；以当前main `e854d74a9081abba673d83e7b9f681f3ca9ec0f6`、服务器及本轮读回为准。保险箱依赖SESSION_SECRET这一机制仍有效。

# 推荐部署架构（待批准）

```text
选定域名 HTTPS
  → 现有 ai_video_nginx（仅追加独立vhost，校验后graceful reload）
  → 172.20.0.1:18100（部署前再次检查未占用）
  → 新 Compose 项目 ad-growth-know 的单实例应用
  → 独立 runtime_data / DuckDB / cache / reports
```

- 新项目根目录建议`/opt/ad-growth-know/`，`releases/<sha>/`存只读版本，`shared/`存server-only环境与数据，`current`只指向验收通过版本；备份置独立`/opt/ad-growth-know-backups/`。
- 新容器、镜像标签、Compose project、网络和持久目录均与其他产品唯一命名。镜像按Git SHA标记，避免`latest`或同版本标签覆盖回滚镜像。
- 应用仅接自己的bridge网络，发布端口绑定现有网关宿主地址而非0.0.0.0；不把应用接入全部产品共用网络。入口采用目标机既有“网关→bridge host端口”模式。
- 不创建第二个Caddy/Nginx占80/443，不安装/升级Docker daemon，不执行全局prune/down/restart，不重建`ai_video_nginx`。
- CPU/内存/PID/log轮转加服务级上限；首版建议2CPU/2GiB应用资源，保留单uvicorn worker满足DuckDB单写者要求。实际配置和Compose兼容性由本地及目标机config验证决定，不擅自改变其他容器限额。
- 入口仅新增选定域名80→443及443server块；SSE/MCP禁止缓冲、合理长超时，保留Host/X-Forwarded-*及会话鉴权。现有全局规则、其他server块和证书路径保持不变。
- 共享入口graceful reload仍属生产关键操作，需用户批准；先备份、验证`nginx -t`，失败不reload。无可用reload方案时不通过重建网关强行上线。

# 数据、凭据与双环境策略（待批准）

**推荐新环境独立初始化，旧站保持运行直至新站验收通过。**

- 新环境生成独立强SESSION_SECRET，不复制本机DuckDB，也不把旧密文配新SECRET。准确机制是“密文与SESSION_SECRET绑定”，没有硬件ID绑定；复制同一SECRET技术上可解密，但会共享会话与加密边界，不作为本次推荐迁移方式。MCP token也需独立生成。
- 默认不搬运旧sandbox/cache/历史测试账单与旧登录session。保持业务导入为显式操作；新环境示例数据必须继续标示示例。
- 如需旧业务数据，先确定白名单范围和切换窗口，导出/导入业务表，剔除密钥与会话相关表，检查schema和workspace；禁止整库复制之后悄悄换SESSION_SECRET。
- 如用户授权复用本会话已提供的Exa/TikHub/Monid/VOD Key，将值只写入新环境加密Web Vault；新环境.env只存必要server secret和非敏感代理/模型配置，不进Git、不打进镜像、不在报告回显。
- 管理员登录策略需用户明确批准：可沿用本会话已提供的admin登录凭据，但新站使用独立SESSION_SECRET/会话；或新建独立管理员。不会关闭鉴权来做上线烟测。
- Gemini配置复用已核实VOD地址、`gemini-3.1-flash-lite`及参考单价0.25/1.50 USD每百万token；这仍是估算，不冒充账户发票。Monid维持用户已批准的SerpApi路径与$0.015报价保护。
- 未确认真实验收预算前，付费钱包保留关闭；只读/models探针与离线演练分开。建议此次新环境实采验收预算总$0.10、每次≤$0.06，失败不自动付费重试，不随意追加。

# 部署前必须处理的工作

## P0：本地与首次部署适配

- 不复用旧“已有容器升级”脚本直接做首装；旧流程依赖固定容器、已有.env/runtime_data及旧镜像。新增或最小改造出能处理首次安装、更新和回滚的显式路径。
- 固定容器名/镜像名/端口/域名配置按环境解耦；原中国服务器的Compose默认行为不因适配改变。
- 本地Docker只读检查可用：Client/Server29.8.2，Server为linux/arm64；新服务器x86_64，必须构建并测试linux/amd64交付镜像。Compose本地5.5.1、目标2.27.1，两端均需验证实际配置兼容。
- 动态对外域名配置贯穿MCP discovery、SKILL示例、网页链接及Origin/CSRF相关校验，不让新站继续把用户引回旧域名。已确认`mcp_catalog_meta.py`及`mcp_http_router.py`写死旧站地址，须用经校验的显式部署origin统一派生，不能信任任意请求Host。
- `.dockerignore`缺少`data/md_cache/`目录排除，当前其中有JSON缓存可能被COPY进镜像；补排除并从冻结Git源码构建，不删除原始本地缓存。
- 首启空库会自动跑seed pipeline，若提前给LLM Key会调用真实模型；部署首次必须无Key启动、禁自动通知/跨仓库发现，确认样例初始化后再录入四把供应商Key，重启验证不再自动外呼。若需从代码根治空库自动付费，则仅对这条启动路径做显式无外呼限制和回归，不改正常按钮任务。
- 数据目录首次创建仅设置本项目UID10001权限；不能对共享/opt或其他应用目录递归chown。
- 本地Docker验证与目标x86_64镜像验证；如果本机为ARM，应构建linux/amd64或在隔离构建器验证，不能把ARM镜像直接发布到目标机。
- 检查Docker context/engine，不触碰本机其他Docker应用；构建/验收使用专属项目名、端口和临时库，无真实Key。
- `.dockerignore`、Git暂存白名单与镜像检查必须排除.env、私钥、真实数据库、临时证据、工作树及本机绝对路径配置。
- 所有测试通过conftest临时库隔离，禁止读取本机保险箱。

## P0：未完成的业务验收必须单独补证据

- LP：在新容器里确认正常DNS及TLS后，用真实Monid结果的原始跳转链、逐跳公网校验、下载限额和超时取得正文；不以展示域名、猜测URL或关闭SSRF替代。
- `status=complete`当前不保证LP成功；验收报告独立记录采集成功、模型运行成功、LP成功、六维非UNKNOWN覆盖，不能只看绿色UI。
- 视频：上轮29条来源仅前24条分类，YouTube虽采集成功但未进入模型；本轮需给保留后段来源的数量预算或最小采样策略，证明视频来源正文进入分类，不宣称视频逐帧理解。
- 未知标签：10条创意中心广告曾正文为空、认知UNKNOWN；不强行补标签。核验真实返回字段与必要的详情接口，再决定是否属于必须补齐的输入适配；如需另付费或扩大功能范围，在执行前确认。
- Google `/goto`可能含短期签名/会话，旧链接过期是独立可能性；原链接失败后只能由一次获准新检索取得新链接，不能把换址成功冒充旧链路已恢复。

# 分阶段执行计划

| 阶段 | 工作 | 通过条件 | 变更边界 |
|---|---|---|---|
| A 已开始 | SSH、资源/容器/网关/DNS/TLS只读盘点 | 证据与冲突清单明确 | 不改远程 |
| B 待关键决策 | 域名、入口reload、数据/密钥/管理员、费用 | 用户逐项批准 | 暂不写生产 |
| C 本地适配 | 独立分支/worktree改部署参数、首装脚本、域名配置及必要回归 | 目标架构容器启动、鉴权和隔离通过 | 不纳入旧脏worktree/草稿 |
| D Git门禁 | 精确暂存、秘密检查、全量pytest、Docker烟测、独立PMQA/Security | 提交SHA绑定证据，CI通过 | 提交push到zjgulai/AD-Growth，创建PR |
| E 独立预发布 | 只创建ad-growth新项目/目录/端口，录入获准配置 | 私网health、auth、持久化和MCP通过 | 不占80/443、不改他站 |
| F 域名接入 | 备份网关，在显式新server块接入有效证书和上游 | nginx -t成功、reload成功、旧站控制组保持 | 不重建网关 |
| G 生产验收 | 浏览器30组合、MCP60、限额冷采、Gemini、LP、视频来源 | 分层PASS/partial/blocked如实记录 | 不提额、不用缓存充实采 |
| H 收尾 | 比对SHA/资源hash/配置保护、出具报告和回滚说明 | 新站可交付、旧服务无变化 | 未经批准不关闭旧AD-Growth |

阶段C需要先落实本地审查结果再冻结文件清单；无必要不做生产代码大重构。

# 共存保护与回滚

- 上线前记录原83个运行容器的ID/启动时间/健康与关键站点HTTP状态；上线后核对无意外重建、退出或新增unhealthy。控制组至少`knowledge.luteos.com`、`ca.luteos.com`、`main.luteos.com`、`video.luteos.com`。
- 网关文件备份与checksum保留，新旧server块做diff审查；单独追加新vhost，不格式化整个历史配置。
- 初次上线回滚：移除或停用本次新vhost并graceful reload，仅停止新项目服务，保留其数据和证据。既有容器/卷/网络不动。
- 更新回滚：固定旧镜像SHA＋已备份Compose/环境配置；DuckDB冷备，涉及数据格式时先验证兼容。只对新项目操作，不整库覆盖其他应用。
- 如Shared gateway必须recreate、占用端口出现漂移、域名已有新路由、证书不匹配或冷采超授权预算，停止对应变更并回到用户决策。

# 当前证据

- [新服务器架构与网络盘点](../../tmp/outputs/new-environment-20261217/server-inventory.json)
- [上轮冷采与LP阻塞](../../tmp/outputs/cold-chain-20261217/round-2/acceptance-report.md)
- [旧出口DNS/目标连通性诊断](../../tmp/outputs/dns-repair-20261217/diagnosis-report.md)

## 2026-12-18 执行记录

- 审查提交835bc7b：本地691项测试通过；四项PMQA及一项Security发现修复复审关闭；PR合并498b587，tree相同。
- 首装项目ad-growth-know；新目录和新数据库、server-only密钥，未迁移旧站业务数据。四把已授权供应商Key已写新站加密Vault，不在.env/Git/镜像中。
- 共享网关仅追加know站点，备份后nginx -t与graceful reload成功；旧89容器ID/启动时间/镜像均未改变，四个共存站点HTTPS200/TLS通过，旧AD-Growth仍健康。
- 目标镜像的首次裸镜像pytest为638通过、53失败：运行镜像未包含Node/Git/文档/CI文件，且--network none阻断测试的DNS校验。补齐一次性测试容器环境后重跑，不改生产镜像或测试断言；最终结果见验收报告。
- 浏览器首轮冷采在登录页因本机代理连接重置中断，尚未付费。直连执行后US实际五路完成，其中Monid为有效空结果；Gemini一次分类10条，含2条视频来源，记账$0.036853。无广告LP，故LP验收不通过，未伪造成功。
- HTTPS直连正常；80端口本机网关返回301，但公网连80对新站和既有knowledge控制组均超时。未擅自改变共享防火墙或安全组。
- 实际回执集中保存在[新环境证据目录](../../tmp/outputs/new-environment-20261217/)。本方案不替代验收结论。
