---
title: Category Blitz 发布边界与验证契约
doc_type: architecture
module: category-blitz
topic: registry-and-queries
status: stable
created: 2026-12-17
updated: 2026-12-17
owner: self
source: ai
---

# 数据源不能由 UI 文案替代

v5.0.0 修复了旧瓷砖与新沙盘接线；v5.0.1 增加显式POST实时采集与可配置的Gemini微批分类。**实时源包括广告、网页和公开视频，不是全量在投广告库；Gemini实弹可用性必须以部署环境凭据与调用结果为准。**

## 数据与接口

- `category_registry.py` 是 32 纯竞品唯一字典，16 吸奶器、8 内衣、8 周边；Momcozy 独立基准。
- `category_corpus.py` 从注册表派生示例；所有行带 `synthetic_corpus`，费用为 0。示例 LP 文本、存活天数不构成真实在投证据。
- `category_queries.py` 编译四站点查询计划、显式域名及路径边界检查；编译查询不等于执行采集，域名匹配不代替 SSRF 公网验证。
- `stream` 使用 `init → batch → complete`，失败发 error、取消不伪造 complete。每批至多32条、最大640条；前端只按服务器终态计数。
- `latest` 是有界进程缓存，按 workspace/mode/locale/zone 隔离；重启会丢失，不宣称持久化台账。
- 两个 MCP 工具调用相同服务，不返回占位字符串。整站60工具，拆解工具复用已有45秒异步工单保护。

## 反击草案的边界

- 读取运行配置库存并执行至少90%库存闸，不把默认配置声称为 ERP 实时库存。
- 复用三时长制作单与合规审计；UI 展示真实返回状态而非硬编码 PASS。
- 周边类产品未有真实 SKU 库存和事实底座时明确阻断；不能拿 M5/M9 泵库存证明温奶器有货。
- 所有输出均为草案，不能自动发布、不能更改广告账户、不能替代人工终审。

## 前端与发布验收

- 无页面加载/切页自动扫描；只有点击开始按钮才请求流；切换 workspace 清理旧请求与结果。
- 主导航在1280/1440保持五项同排；390允许3+2，全部可见。二级23项不折叠，保持原按钮身份。
- 验收记录可见性、水平边界、中心点遮挡、账号浮层、六维筛选、分页、取消、抽屉与控制台；截图不能代替交互断言。
- 全量测试与发布提交绑定；本地/远程main/服务器HEAD、健康版本、加载脚本必须逐一对账。
- 单实例 DuckDB 部署先构建镜像，再停实例冷备数据库与 WAL，重建容器并验证；失败回滚镜像。此过程有短暂中断，不是零停机滚动发布。
- 无法从服务器访问 GitHub 时，用校验过的 Git bundle + SSH 分发同一提交，不复制本机数据库、`.env` 或密钥。

## v5.0.1 实时管线

- `POST /api/v5/category-blitz/live` 和operator级MCP共用 `category_live.py`；演练GET不变。
- 同一品牌的Exa官网、Exa第三方、Monid paid SERP、TikHub Creative Center及YouTube并发采集。品牌逐个调度，预算不足停止，不填充示例凑数。
- Monid使用已授权的SerpApi `/google/ads`（PER_CALL报价上限$0.015），每次先免费inspect确认报价和q/location，再发送input.queryParams及maxCost。替换上游不删除原查询负词、不增加付费自动重试、不放宽请求/单次/日预算；旧v4独立面板不在本次切换范围。
- 结果可为内联JSON或`output.data.download_link`；仅接受HTTPS `sfs.monid.ai`，复用公网IP固定传输、禁重定向、有界3MB/15秒、不转发网关凭据，httpx INFO日志对签名文件地址脱敏。必须同时通过网关COMPLETED、上游2xx及搜索Success，广告字段只读`ads`；合法零广告表示empty，不把organic/shopping条目伪装成已投放广告。Monid源缓存和聚合分类缓存均带新契约标识，其他来源缓存不失效。
- TikHub使用核验过的端点与报价估算（Creative Center $0.001、YouTube检索$0.002、单条详情$0.001）。报价不是实际账单，无报告费用时保守标注estimate。
- `LiveBudget`跨并发调用预约请求/单次/日预算，失败和取消保留未知成本，实际超报价熔断后续请求，记账失败不释放保护预约。
- `category_gemini.py`基于已配置HTTPS代理和保险箱Key，每批≤30并发≤8，JSON及ID精确校验，保留token用量和估算来源，不付费重试。无Key或响应失效显示未知，绝不随机补标签。
- LP正文最多3页，逐跳SSRF校验、有界超时/体积；仅对有直接原文引证的主张做比较。不代表可视首屏或整个页面。
- 源缓存按workspace/provider/locale/品牌/query schema，完整分类缓存还包含模型/预算与请求参数。重复点击使用缓存并标注原采集时间。

## 仍需独立验收的能力

配置有效Gemini凭据后才能验收真实模型调用；embedding、多媒体视频逐帧理解、全量在投覆盖、真实转化漏损评估均不由此版本证明。查询词和品牌标签表示监测目标，不自动证明广告主归属或长期在投天数。
