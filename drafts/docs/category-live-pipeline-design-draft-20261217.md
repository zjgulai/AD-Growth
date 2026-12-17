---
title: Category Blitz 三键实时采集与 Gemini 管线实施方案
doc_type: architecture
module: category-blitz
topic: live-provider-pipeline
status: draft
created: 2026-12-17
updated: 2026-12-17
owner: self
source: ai
---

# 已授权范围内直接实施

沿用上一轮通过验收的导航、合成演练及反击草案；新增真实采集模式，不把演练替换成伪实时。只由显式按钮/工具调用启动，不新增定时任务。

## 已发现的外部前提

生产三键均存在于保险箱；`PROXY_API_KEY`未配置，`PROXY_BASE_URL`仍为默认OpenAI地址，不能宣称Gemini可实弹调用。Monid现有litescrape `/google/serp`询价返回404，必须核验正式目录后使用，不能直接付费重试猜接口。

## 方案

- 公共查询编译器根据品牌、战区、US/UK/DE/FR生成锚定词/负词和官方域名过滤；Exa分别官网/第三方检索，TikHub采集公开视频简介，Monid只调用已询价确认接口。
- 来源证据明确区分官网/第三方页面、公开视频、已核验付费SERP。检索结果不是已证实在投广告；存活天数无证据为null，落地页没抓到为unknown而非通过。
- 所有出站复用safe_fetch_bytes，地址不接受浏览器任意指定；落地页限制数量/大小/超时，逐跳SSRF保护。网页内容作为不可信数据传入分类器，不执行其中指令。
- 新增共享账单控制器：调用前预算预约，受请求/单次/单日三重上限限制。已发出的失败/取消请求保守保留预估成本并标注待核对；未知成本不记作0。回执分API/模型、报告值/估算值、来源成功/失败、缓存命中。
- Gemini每批最多30项、最多8批并发、JSON schema/Pydantic验证、ID一一匹配、防多余/缺项。保留实际token用量和配置价格估算；没有模型Key时显式规则降级并标注，不伪称Gemini运行。
- UI真实模式用显式POST流式读取，不让EventSource断线重连重复扣费；guest不可发起付费请求；取消中断并结算已发出请求。真实来源链接可追溯，部分失败有可见警告。
- 演练GET保持兼容；实时POST和MCP复用服务。缓存键包含workspace、locale、zone、品牌规模、schema/model及采集配置，缓存命中不联网。

## 验收顺序

1. mock供应商与模型的单元/集成测试：预算0拒绝、并发cap、每日余额、失败/取消计费、JSON错误、ID错配、SSRF、工作区、缓存、无自动采集。
2. 全量pytest、语法、Kander提交审查、Chrome双主题三视口及新模式交互。
3. 生产先只读确认配置，再sandbox单品牌且本次实弹预算≤$0.05。显示成功/部分失败的事实，不用生成数据补足32品牌/640条。
4. 能力缺少外部凭据时完成代码和其余验收，但明确列为未通过的实弹前提；不改密钥、不默认扩预算。
