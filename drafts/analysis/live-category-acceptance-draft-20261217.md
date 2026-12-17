---
title: v5.0.1 三键实时采集验收记录
doc_type: analysis
module: release
topic: live-category-gemini
status: draft
created: 2026-12-17
updated: 2026-12-17
owner: self
source: ai
---

# 验收范围

按钮触发，不新增定时任务。Exa官网/第三方网页、Monid paid SERP、TikHub创意中心广告/YouTube公开视频分别标明来源；不以普通视频、网页、查询品牌代表真实广告主或在投天数。

## 外部事实

- 生产三把供应商Key存在，未回显值；生产`PROXY_API_KEY`缺失，代理仍默认OpenAI地址。Gemini真实调用不可据此声称通过。
- Monid旧`/google/serp`免费inspect404，新`/google/ads`authenticated inspect通过：queryParams含q/location必填、PER_CALL USD0.00015。
- TikHub计价接口返回Creative Center0.001、YouTube search_v2 0.002、详情0.001；接口采用通用“将计费”提示，不把报价探针保证为免费。
- Monid Gemini discovery只返回图像/视频模型，未发现可替代缺失凭据的Gemini文本分类入口。

## 本地验证

- 最终审查提交全量515 pytest通过（临时库与供应商/模型隔离），包括完整HTTP→Provider→Gemini联测、心跳和超时结算。
- 36项Node UI运行测试覆盖显式POST、chunk解析、来源/ID/费用、partial、失败/取消/切槽，无付费自动重试。
- Chrome原六态30页面导航及demo回归PASS；新增live控制在390无横溢；无授权角色或钱包关闭在调用前拒绝。
- 本地fixture截图仅是隔离交互证据，不算生产供应商/Gemini验收。

## 已转入正式验收记录

[正式验收报告](../../docs/workflows/release-acceptance-20261217.md)末节为当前权威记录。PR已合并、生产版本5.0.1；sandbox获得25条真实来源，累计含估算台账$0.02230。Exa/TikHub单品牌实采通过，Monid两次上游503，Gemini缺凭据。此草稿不再记录新的验收状态。
