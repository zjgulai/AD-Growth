---
title: AD-Growth v3.8 Gallery Design System
doc_type: architecture
module: frontend
topic: gallery-design-system
status: stable
created: 2026-12-11
updated: 2026-12-12
owner: self
source: human+ai
---

# AD-Growth v3.8 Gallery Design System

## 1. 设计定位

v3.8 将 AD-Growth 从暗黑霓虹战情室改造为 `Apple Hardware Gallery × Lapis Pigment` 的母婴增长决策画廊。界面服务晨间经营判断，而不是展示技术指标本身。

信息动线固定为：

1. `01 今日决策`：4 个高管 KPI、80/20 预算比例尺、当天 3 个最重要决策。
2. `02 诊断与对账`：Meta CSV、Shopify/Amazon 订单 CSV、L0 G2 熔断状态、G0-G8 五段式工单。
3. `03 品类情报`：144 格实时矩阵、痛点占比、品牌指纹、空白机会、落地页断层红榜。
4. `04 货盘与排期`：渠道、SKU、预算、毛利库存闸、80/20 槽位和 6 大 SKU 风险表。
5. `05 参数口径`：场景预设、43 项参数规格卡、6 大 SKU 内联编辑和保存坞。

## 2. 色彩宪法

### Light Gallery（默认）

- 画布：`#F5F5F7`
- 卡片：`#FFFFFF`
- 次级表面：`#F9F9FB`
- 主文字：`#1D1D1F`
- 次文字：`#515154`
- 弱文字：`#86868B`
- 唯一主行动色：`#0066CC`
- 主行动 hover：`#0055B3`

### Lapis Pigment

- Lapis 50：`#F1F4F9`
- Lapis 100：`#E2E8F5`
- Lapis 200：`#C8D4EC`
- Lapis 400：`#8A9FD3`
- Lapis 600：`#586B9F`
- Lapis 700：`#485987`

Lapis 只用于焦点环、分段控制器选中态和扫描中状态。它不取代行动蓝。

### Matte Dark

深色模式使用哑光矿物底色：`#111214` 画布、`#1A1B1E` 卡片、`#2997FF` 行动蓝、`#8A9FD3` 焦点环。禁止霓虹发光。

### 语义色

- 成功文字：`#0F6A43`，背景：`#EAF6F0`
- 警告文字：`#9A5504`，背景：`#FEF4E6`
- 错误文字：`#C42B1C`，背景：`#FDECEB`

语义色只用于状态胶囊、关键数字和止损动作，不作为大面积背景。

## 3. 硬性禁令

- 禁止彩色渐变：`linear-gradient` 与 `radial-gradient` 均为非法。
- 禁止厚重投影和霓虹 glow。
- 禁止把未测量漏斗指标渲染成 0% 失败；缺失或 0 必须显示 `未测`。
- 禁止移动端隐藏 02-05 导航；窄屏使用横向滚动分段导航。
- 禁止把 webhook 预览按钮变成真实发送；前端必须显式传 `dry_run=true`。
- 禁止硬编码常青赢家 45 天；图例必须读取 `evergreen_winner_min_days`。

## 4. 可访问性

- 所有可交互元素使用 2px Lapis focus ring，offset 2px。
- 分段控件选中态使用 Lapis 浅底和深字，而非单纯颜色变化。
- 文本与状态色保持高对比，暗色模式同步调整语义色。
- 瓷感矩阵同时通过颜色和 tooltip/tape 文本传达状态，不依赖颜色单通道。

## 5. 工程边界

前端继续保持拆分式资产，禁止回到内联大段脚本或样式：

- `static/index.html`：结构骨架。
- `static/warroom.css`：设计 token、组件和响应式规则。
- `static/warroom.js`：核心状态、API、SSE 和五工作区渲染逻辑。
- `static/v4.js`：T6、Meta preflight、预算宪法、TCPL 与 Action-Log 面板逻辑。
- `static/cmdk.js`：Cmd+K 全局命令面板逻辑。

v4.1 新增组件必须沿用同一宪法：KPI 趋势微标只使用细边框语义胶囊；回滚警示使用错误语义色但不大面积铺红；T6 数据源徽章明确区分实测、衍生与示例；Cmd+K 使用居中哑光面板、2px Lapis 焦环、键盘方向键导航，禁止渐变、霓虹和厚重投影。

所有动态 HTML 使用 `escapeHtml`。所有插入 inline handler 字符串参数的动态值使用 `jsStr`。该设计系统只改变信息架构与视觉表达，不授权自动广告账户写入。


v4.2 新增组件必须沿用同一宪法：内容工厂与合规审计器只允许收纳在 `03 品类情报` 的二级 Lapis 分段器内；否决状态使用细边框语义色和左侧 4px 边界，不大面积铺红；所有 textarea、select 与 checkbox 胶囊保持哑光白/暗色表面、2px Lapis 焦环与零渐变；机器初筛结果必须明确标注“仅供参考，需人工最终确认”。
