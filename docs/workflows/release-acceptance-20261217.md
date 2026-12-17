---
title: Category Blitz 生产发布验收与复盘记录
doc_type: workflow
module: release
topic: category-blitz-acceptance
status: stable
created: 2026-12-17
updated: 2026-12-17
owner: self
source: ai
---

# 本轮真实执行记录

> 本文先保留 v5.0.0 历史验收，末节记录后续 v5.0.1 实时采集发布；前文“实时尚未实现”不代表当前状态。当前结论：代码已上线、来源实采部分通过，Monid上游失败、Gemini凭据缺失，不能签署全链路通过。

## 已纠正的历史误报

前次“已上线 v5、全量测试通过、浏览器验收通过”的声明不能成立：生产实际为 `7680840` / `4.9.0-live-autopilot` / 58 tools；最新 `a7f4535` 在服务器拉取失败，且本地首次重跑为 **299 passed / 10 failed**。之前只登录到首页的截图不能证明03沙盘可用。

## 本轮修复

- 删除旧瓷砖初始化、进入03自动扫描、CSV导入后旧流调用，修复挂载点删除导致的 JS 空引用。
- 主导航独立五列；手机3+2全部可见；二级23项不折叠，账号菜单与抽屉正确分层及键盘焦点处理。
- 接通32品牌、640条合成语料 SSE、六维交叉筛选、160格热图、每页50条、取消/错误/切槽隔离、服务端反击草案。
- 32竞品唯一注册表，补齐缺失首项；严格域名/路径边界，不猜测TLD或用字符串包含判定官网。
- 实际注册60个MCP工具；统一健康接口、包、协议、网页、镜像版本；后台工单验证。
- 移除前端伪造LP实测、CVR比例、库存通过和合规通过；示例0美元且不调用真实Key。
- 更新旧断言但保留检查目的：静态脚本数量变为“每个脚本被页面引用”的集合验证，旧API仍保持存在，合规禁止复制测试改为真实DOM方法模拟。
- 测试空环境变量阻止dotenv重新载入本机密钥。

## 已有证据

- 工作区全量 `.venv/bin/python -m pytest -q`：361 passed / 55.68s；提交 `68ec425` 干净副本363 passed / 56.01s，最终提交门禁另行记录。
- 13个JS逐文件 `node --check`、Python compileall、发布脚本 `bash -n`：通过。
- Playwright 本地 1280×800、1440×900、390×844 × light/dark，共30页面组合：5主导航及23二级入口的可见性/水平边界/中心点命中通过；整页无横溢。桌面5主导航同y。
- 640条/32品牌、6facet、160格、每页50行、下一页、品牌+认知交叉、断层筛选、取消、切槽清空、DE/FR选择、抽屉服务端响应、Escape/Tab：实际操作通过。
- 首次加载及导航不会请求category-blitz stream；错误注入（本地浏览器route）确认EOF未完成、JSON解析失败不会假成功。
- 本地页面 `pageerror` 与 error console 检查0；8次同步筛选处理1.3–3.0ms，不包含浏览器paint时间，不能宣称端到端16ms保证。
- Impeccable rendered首轮0主级问题、1条 advisory（版本小字4.48:1）；已改用较深文字token，重扫结果 `[]`。该结果只覆盖扫描到的页面，不等同全站所有状态。
- 生产只读核验：三Key已在Web Vault，无值/后4位回显；TikHub/Monid记录VERIFIED_OK，Exa仅FORMAT_VALID_UNVERIFIED。策略单次$0.50/日$5，钱包已开；本轮未验证供应商真实请求，也未更改密钥/政策。

## 不能声称完成的部分

- v5 `live_tri_key`全品类实采、Gemini微批/embedding、真实LP首屏/CVR漏损率未实现；明确拒绝，不能凭640演练升级证据等级。
- 四站点查询词库存在，但抽屉脚本文案目前为英文示例，不是德/法本土文案验收。
- 周边品类没有真实SKU事实/库存锚定，返回阻断，无伪造脚本。
- 库存仅核对runtime_config，不代表实时ERP库存；latest是有界进程缓存，重启丢失。
- 没有做整站全部业务SOP的真实生产写入验收，没有新增24小时采集任务。

## 生产发布与最终验收

- [修复PR](https://github.com/zjgulai/AD-Growth/pull/3) 已合并；CI 1 passing、0 failing、1 skipped。
- 审查提交 `d0daafe00d2bd7189a4cba836b6228c1688ed081`：干净副本 **364 passed / 51.72s**；Kander delivery PASS、added_over_limit/crossed_limit均空；PMQA三项发现修复并复审关闭，Security无发现。
- 生产发布提交 `2c5886a1448ff9e697d03cb59f3717acb0b575b5` 与审查提交 tree完全一致。服务器GitHub拉取失败，改用Git bundle/scp；SHA256校验后ff-only更新，无本机密钥、.env、DuckDB传输。
- 生产数据库/WAL和.env冷备至服务器 `/opt/ad-growth-backups/release-2c5886a1448f-20261217T044930`；旧镜像已留回滚标签。新容器 running/healthy；公开及回环health均为 `5.0.0-category-blitz`，auth_enabled=true。
- **Google Chrome实际登录成功**；Playwright正式脚本生产跑完30组合，PASS、page errors=[]。5主导航、23子导航在3视口×双主题均通过可见边界及中心点检查；检查前不横向滚动按钮。
- 生产03页实际点击：640条/32品牌、6facet、160格、50行分页；断层筛选匹配427；抽屉读取服务端运行库存与合规回执。旧瓷砖节点0、更多工具触发器0。
- 生产MCP manifest及skill协议60工具；通过已登录浏览器实际调用新增拆解工具，sandbox返回32条、synthetic_corpus、$0。
- 生产10个既有模块只读summary均200，workspace=sandbox；预算策略保留$0.50/次、$5/日；未修改供应商密钥或SESSION_SECRET。
- 对比服务器7份核心源码静态文件SHA256与审查源码完全一致，排除“只改本地/缓存未生效”。

### 截图与回执

- [桌面沙盘](../../tmp/screenshots/release-20261217/production-sandbox-light.png)
- [32×5认知阶段热图](../../tmp/screenshots/release-20261217/production-heatmap-32x5.png)
- [承诺对照列表](../../tmp/screenshots/release-20261217/production-reconciliation.png)
- [服务端反击抽屉](../../tmp/screenshots/release-20261217/production-counter-drawer.png)
- [手机布局](../../tmp/screenshots/release-20261217/production-mobile-light.png)
- [生产30组合完整JSON](../../tmp/outputs/release-20261217/production-browser/report.json)
- [最终pytest日志](../../tmp/outputs/release-20261217/final-commit-pytest.log)

截图为本地临时证据；未记录登录密码或供应商密钥值。截图不提交Git，交付外部前保留证据目录副本。

## 修复后复盘

1. 根因不是缓存：旧JS启动函数仍操作被删除的tile-grid，主导航CSS局部改法与折叠逻辑并存。必须检查启动/切页/上传三个调用者，不能只新增未挂载文件。
2. mock响应加上UI“实测”字样不构成真实能力。没有Provider调用的账单必须是0；没有库存/合规函数调用不能显示通过。
3. 子代理独占后端7文件、前端6文件，主会话只接线/测试/部署；此次无同文件并发覆盖。
4. 全量基线299/10失败→361通过→增加审查回归后364通过；不能报“6个用例”是全量，也不能用管道末端退出码掩盖失败。
5. 审查复盘又发现：发布SHA可空、反击POST未限流、导航测试逐按钮scrollIntoView会掩盖横向隐藏。三项均修复，并用真实失败路径验证，不只改断言数字。
6. 审查工具自身因可选MCP/plugin遗留子进程失败；不能把进程退出0当review通过。隔离临时review配置、保留read-only沙盒后重跑成功；没有修改全局工具权限。
7. 发布必须比对同一树、同一SHA、health版本和加载资源摘要，Started只代表进程启动；冷备+回滚镜像先准备。
8. 本报告仅批准已明确标注的演练沙盘发布，不是原任务书全功能验收：实时全品类/Gemini/真实LP/多语种脚本仍欠缺；真实外采、全业务上传写入SOP及全Git历史secret扫描未执行。

## 后续 v5.0.1：代码上线，实时链路部分通过

### 发布与隔离证据（L2 / L3）

- [实时管线PR](https://github.com/zjgulai/AD-Growth/pull/4) 已合并；合并前CI 1 passing、0 failing、1 skipped。
- 审查提交 `f3cc847970ca58f8990ba8a86168286a14c2500b`，合并及生产提交 `68562b7bff7421925d29ef2acd6d9f6b63f97257`，树完全一致。
- 干净提交副本 **515 passed / 68.53s**；Kander delivery PASS；PMQA及Security增量复审未留阻断发现。新增回归覆盖预算预约/取消记账、JSON与ID校验、缺Key、缓存隔离、完整HTTP→供应商→Gemini隔离路径、Monid pending截止、SSE心跳与关闭传播。
- 生产冷备：`/opt/ad-growth-backups/release-68562b7bff74-20261217T144733`；未改密钥、SESSION_SECRET或生产预算。
- 公开health为 `5.0.1-live-collection`、auth_enabled=true，MCP manifest为60工具。服务器四个关键模块hash与本地一致；实际HTTP加载的 `category_blitz.js` SHA256为 `127ad2aec513ecb5ab1a3e44fb52afde2ba45aa152c815b2bcdfbc57657b0c47`，同本地/服务器。
- Google Chrome实际登录生产：1280/1440/390 × light/dark × 5页面 **30组合PASS，page errors=[]**；640条/32品牌演练、筛选/分页/抽屉/取消/切槽通过。
- 实时模式切换、站点选择、切槽及切页未触发live POST；只有显式按钮付费。强制Gemini模式在缺Key时409，未增加费用。

### 授权实采证据（L4，不是全链路通过）

两次按钮均为sandbox、单品牌、US；首次请求上限$0.05，第二次只给$0.005并复用已有来源缓存。另一次视频详情诊断显式上限$0.001。累计应用台账 **$0.02230**，未超本轮$0.05验收上限；这是含估算的记账值，不是所有供应商最终发票。

| 来源 | 生产观察 | 验收结论 |
|---|---|---|
| Exa官网 | 首次5页、HTTP200；复查缓存命中 | 通过本次单品牌样本 |
| Exa第三方 | 首次5页、HTTP200；复查缓存命中 | 通过本次单品牌样本 |
| TikHub创意中心 | 10条、HTTP200；复查缓存命中 | 来源采集通过，不代表当前在投已核实 |
| TikHub YouTube | 5条视频；详情首轮400，相同官方参数诊断及第二次管线调用200 | 复测通过，首轮失败保留 |
| Monid /google/ads | 两次上游503；只读回查均service_unavailable、billed=false、cost.value=0 | 未通过，供应商故障，停止重复付费尝试 |
| Gemini | PROXY_API_KEY未配置，base URL仍默认OpenAI，model_calls=0 | 阻塞，不能验收真实模型 |

前端真实显示 **25条、1品牌、部分完成**：5官网+5第三方+10创意中心+5公开视频；全部认知阶段未知、未知在投天数不填，未以640条示例补齐，未编造LP/CVR证据。

费用拆分：首次$0.01815（Exa报告$0.014，其余估算$0.00415），详情诊断估算$0.001，第二次$0.00315，合计$0.02230。其中两次Monid失败保守记账合计$0.00030，但供应商回查实际0；原台账不篡改。TikHub估算及失败成本仍不等于最终账单，早期报价探针费用未独立核清。

第一次Playwright在前端收到complete并abort后读取`response.text()`失败；其截图、UI文字与费用台账证据保留，不能声称捕获了原始终帧。第二次在原reader上观察数据帧，不修改供应商数据，已完整保存25行、终帧、费用回执及前后台账。

### 剩余阻塞与未验证范围

- 需在生产保险箱配置有效`PROXY_API_KEY`，配置对应HTTPS `PROXY_BASE_URL`及真实模型单价，然后预算内完成一次Gemini真调用。三个采集Key不能替代模型Key；不读取其他项目凭据。
- Monid上游恢复后才可验收paid SERP；未绕过网关、换供应商或扩预算以凑通过。
- 本次未覆盖32品牌×四站点真实采集、embedding、多媒体逐帧理解、LP可视首屏、真实转化率或全业务生产写入。25条查询结果的品牌标签只是监测目标，不等于广告主核实。
- 发布差异37文件及敏感文件名模式检查未检出密钥；6个初始命中均核实为公开工具标识符。未执行全Git历史秘密扫描，不宣称历史零泄漏认证。pytest继续使用临时库隔离，不读取本机真实保险箱。

### 本次截图与机器回执

- [首次真实采集截图](../../tmp/screenshots/live-release-20261217/production-live-result.png)
- [复查结果与缓存命中](../../tmp/screenshots/live-release-20261217/production-live-recheck.png)
- [原始来源列表](../../tmp/screenshots/live-release-20261217/production-sources-recheck.png)
- [完整实采终帧及台账](../../tmp/outputs/live-release-20261217/production-live-recheck.json)
- [生产30组合报告](../../tmp/outputs/live-release-20261217/production-browser/report.json)
- [最终515项测试日志](../../tmp/outputs/live-release-20261217/final-commit-tests.log)
- [发布门禁汇总](../../tmp/outputs/live-release-20261217/release-checks.json)

**签署结论：v5.0.1已部署，界面回归通过、Exa/TikHub单品牌实采通过；Monid与Gemini未获全链路通过。**
