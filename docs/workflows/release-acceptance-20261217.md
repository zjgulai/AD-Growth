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
