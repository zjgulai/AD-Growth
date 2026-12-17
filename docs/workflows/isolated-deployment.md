---
title: 独立新环境部署与回滚流程
doc_type: workflow
module: deployment
topic: isolated-compose-release
status: stable
created: 2026-12-18
updated: 2026-12-18
owner: self
source: ai
---

# 适用范围

`deploy/docker-compose.isolated.yml`是独立Compose文件，不与根目录旧Compose叠加。使用唯一`ad-growth-*`项目、私有绑定地址、独立持久数据、固定镜像版本；不启动Caddy、不占80/443、不操作别的应用。

## 本地发布门禁

- 从干净Git提交构建`linux/amd64`镜像（目标机x86_64），`ADG_RELEASE_SHA`构建参数为完整SHA；镜像revision label必须相同。
- 用该镜像启动独立本地测试实例，只有fixture管理员与SESSION_SECRET，无真实Key/数据库；验证空库启动没有外部模型、enricher或通知调用。
- 完整pytest通过`tests/conftest.py`隔离；测试域名配置、首装、更新冷备、失败回滚、鉴权和发现地址一致性。
- 构建上下文排除`.env*`、私钥、数据库、`data/md_cache/`、工作树和一次性证据。镜像内抽检不得包含这些资产。
- 只有门禁通过的commit/image可push发布；镜像传输使用`docker save`包及SHA256，服务端load后再次核对image ID、架构和revision，不在繁忙生产主机重跑不受限构建。
- 传输慢需改变构建地点时，先获得用户批准；独立具名构建器明确CPU/内存上限，不改变默认builder，固定基础镜像摘要，核对源码hash和依赖版本。目标镜像有独立image ID，重新执行目标侧测试/鉴权/首启/浏览器验收，不用本地测试替代。构建完停止该专用构建器，不全局prune。
- 生产镜像有意不带Node/Git、`.github`和大部分文档；仓库级全量测试在一次性测试容器补齐这些工具和只读tracked资产，不往运行实例安装。部分既有mock测试仍做真实DNS公网校验，`--network none`不能代表正确测试环境。无论网络模式，测试必须由conftest清空Key并使用临时库，不挂生产数据或.env。

## 服务端首次安装

1. 检查名称、端口、路径未被占用；记录其他容器ID/启动时间/健康和站点HTTP基线。
2. 在独立部署目录中保存冻结源码。环境文件mode600、父目录700；数据目录仅为本项目创建并由UID10001拥有。备份目录独立且私有。
3. 新建独立SESSION_SECRET（服务器生成64位十六进制随机值，拒绝仓库示例或重复字符）和无占位密码的admin注册表；设置`AUTH_ENABLED=true`、`COOKIE_SECURE=true`、`ALLOW_LOCAL_MEDIA_PATH=false`、明确`APP_PUBLIC_ORIGIN=https://<部署域名>`。不要从请求Host推导trusted origin。
4. 首启不写供应商Key；自动样例初始化只走本地规则。环境中禁自动通知与跨仓库发现，日志/缓存写入本项目volume。
5. 加载经过本地验收的不可变镜像。调用`rollout_isolated.py`：

```bash
python3 deploy/rollout_isolated.py --sha <40位SHA> --image <不可变镜像引用> --project ad-growth-know --public-origin https://know.luteos.com --env-file /opt/ad-growth-know/shared/env.prod --data-dir /opt/ad-growth-know/shared/runtime_data --backup-dir /opt/ad-growth-know-backups --bind-ip 172.20.0.1 --port 18100
```

地址示例仅适用于已核验该bridge网关的主机。公网禁止直接发布8000/18100；应用网络不与其他业务数据库共网。Uvicorn始终一个worker，数据不可被两个写实例共享。

首装要求数据目录为空，脚本不伪造旧容器、旧数据库或旧镜像。启动前保存绑定项目、镜像ID、数据目录、端口和origin的私有initializing记录；失败只停止本项目新服务并保留数据，下次仅允许身份完全匹配的候选恢复。成功后applied状态优先，不能利用旧initializing记录接管另一实例。不执行全局down/prune。

## 共享HTTPS入口

`deploy/nginx.know.conf`为批准域名的专属server块。按目标现有网络校验上游地址，使用已有有效通配符证书；不用过期default证书，不覆盖其他server。

- 修改共享入口前备份原文件与hash，检查无人并发修改；只追加独立server块。
- bind-mounted单文件配置更新需保持原inode，否则运行容器可能仍看到旧文件；写入前校验并备份，写后对比宿主与容器可见内容。
- `nginx -t`通过才执行`nginx -s reload`；只平滑reload，不重建/重启共享容器。
- reload后检查实际域名TLS/SNI、HTTP→HTTPS、登录、API与MCP/SSE。验证其他容器未重建，旧站状态不劣化。
- 新入口覆盖客户端传入X-Forwarded-For，不信任任意伪造链；Host固定为本站。SSE禁缓冲、合理超时、禁止上游自动重试付费POST。

## 密钥与数据迁移

Web Vault和MCP token加密依赖SESSION_SECRET，不依赖机器硬件ID。新环境独立SESSION_SECRET时，旧密文不能直接使用；通过新站admin API重新录入明确获准的供应商Key，不把旧密钥表、会话或本机DuckDB复制过去。

只有用户批准的数据表才迁移，新库默认不搬历史sandbox、缓存或费用账单。代理地址、模型与单价是非秘密配置，Key只进保险箱。模型列举成功仅是就绪证明；真实分类须有新模型调用、token使用和预算回执。

## 更新、备份与回退

`rollout_isolated.py`只接管指定Compose项目的唯一ad-growth服务，并验证其数据挂载。更新先停止本项目旧实例，冷备所有workspace数据库/WAL，然后重建。

- 脚本要求`--public-origin`与环境文件使用同一严格HTTPS校验后完全一致；启动后在容器内构造短期验证会话，读取真实MCP manifest核对地址，不输出session token。
- 启动使用inspect后的immutable image ID而非可漂移标签，并在健康检查后核对容器Image；找不到本地镜像即失败，不自动拉取替代镜像。
- 成功发布把完整渲染Compose作为私有applied state保存。更新失败使用上一版完整定义与旧容器有效环境独立启动，不叠加候选env/Compose，避免新增配置残留。快照写入时转义`$`，不把凭据误作Compose变量；备份及状态权限600。运行期回滚不覆盖数据库，不承诺逆转schema迁移。
- 涉及Compose网络/挂载/绑定端口调整时，应另存上一版Compose与参数，单独验证回滚；不能只凭旧镜像回滚宣称恢复所有基础设施配置。
- 数据恢复前停止该项目服务，在独立目录验证备份和schema，获准后再替换对应数据。其他项目的数据库或备份绝不触碰。
- 网关回退仅撤销本次新增server块，`nginx -t`后reload；保留新数据目录和回执。不关闭旧生产站，除非用户另行要求。

## 验收分层

必须分别记录：源码/镜像SHA、健康与鉴权、MCP/Skill新域名、生产30组合界面、无缓存五路采集、真实Gemini、视频来源入分类、原广告跳转→LP正文、未知标签比例、费用报告与估算。

有限max_ads请求按实际返回的source_type轮转选样，避免前两路网页占满上限而将已付费采集的视频/广告全部裁掉；没有返回的来源不补造。选择策略版本加入聚合缓存键，不复用旧截断结果。

`complete`不等于LP成功，域名位置改变不等于网络与正文抓取已证明；不得放宽SSRF、猜测最终URL、用展示域名或已有缓存补齐实采。付费范围和总预算必须单独授权，失败不自动重试。
