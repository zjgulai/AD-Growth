"""
Unified Runtime Parameter, Caliber Definition & Formula Registry (Single Source of Truth).
- Persists live overrides in DuckDB (`runtime_config` table) so changes apply immediately across
  economics.py, decision_engine.py, meta_csv_parser.py, classifier.py, and category_streamer.py
  without restarting the server.
- Ships rich metadata (Chinese label, unit, caliber description, math formula, AD-Agent provenance)
  so the Web Configuration Page renders the exact active defaults & full business semantics.
"""
import copy
import json
import math
import threading
from pathlib import Path
from typing import Any
import duckdb
from ad_growth.config import settings

# Rich Schema Metadata for all scalar runtime parameters grouped into 5 sections
# (Section 6 is the editable 6-SKU Maternal Economics Matrix)
PARAMETER_SCHEMA: list[dict[str, Any]] = [
    # ------------------------------------------------------------------
    # Group 1: CEO Cockpit & C1-C23 Dual-Caliber Financial Constants
    # ------------------------------------------------------------------
    {
        "key": "usd_to_rmb_fx",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "美元兑人民币结算汇率 (FX)",
        "unit": "RMB/USD",
        "type": "float",
        "default": 7.20,
        "min": 5.0,
        "max": 10.0,
        "step": 0.05,
        "source": "CONFLICTS.md (C2/C18)",
        "caliber": "用于将 Meta 平台执行口径（USD 纯媒体费）与 Momcozy CEO 驾驶舱全口径（RMB 含 GTM 费）进行跨币种对账，同时作为中文 CNY 导出表归一化 USD 的基准汇率。",
        "formula": "Spend_RMB = Spend_USD × usd_to_rmb_fx ; Spend_USD = Spend_CNY / usd_to_rmb_fx",
    },
    {
        "key": "gtm_overhead_ratio",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "CEO 全口径 GTM 推广附加费率",
        "unit": "比例(0-1)",
        "type": "float",
        "default": 0.12,
        "min": 0.0,
        "max": 0.60,
        "step": 0.01,
        "source": "momcozy-internal-metrics / C18",
        "caliber": "区分外部纯广告费 CPA 与 CEO 全口径 CAC：全口径分子需在纯媒体花费之上叠加达人寄样、素材制作与代理分摊等 GTM 费用。",
        "formula": "Full_CAC_RMB = (Media_Spend_USD × (1 + gtm_overhead_ratio) × FX) / New_Customers",
    },
    {
        "key": "ceo_roas_green_min",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "CEO 驾驶舱 ROAS 绿灯基准线",
        "unit": "x",
        "type": "float",
        "default": 4.0,
        "min": 1.0,
        "max": 15.0,
        "step": 0.1,
        "source": "momcozy-internal-metrics",
        "caliber": "全域及主力渠道健康绿灯门槛。铁律：多广告汇总 ROAS 必须先加总分子销售额、再加总分母花费绝对值后相除，严禁对单条 ROAS 求算术平均。",
        "formula": "Aggregate_ROAS = SUM(sales_amount) / SUM(ABS(total_ad_cost)) >= ceo_roas_green_min",
    },
    {
        "key": "ceo_roas_yellow_min",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "CEO 驾驶舱 ROAS 黄灯警戒线",
        "unit": "x",
        "type": "float",
        "default": 3.0,
        "min": 0.5,
        "max": 10.0,
        "step": 0.1,
        "source": "momcozy-internal-metrics",
        "caliber": "介于黄灯线与绿灯线之间为黄色观察区；严格低于该值触发 CEO 驾驶舱红灯预警。",
        "formula": "ROAS < ceo_roas_yellow_min -> RED_CRITICAL",
    },
    {
        "key": "ceo_cac_ceiling_rmb",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "CEO 全口径新客 CAC 天花板",
        "unit": "RMB",
        "type": "float",
        "default": 150.0,
        "min": 30.0,
        "max": 600.0,
        "step": 5.0,
        "source": "momcozy-internal-metrics / C2",
        "caliber": "公司级新客获取成本上限（含广告费 + GTM 推广费），同时作为孕早中期引流蓄水款（如 Jelly Strip 哺乳文胸）的最高获客锚点。",
        "formula": "CAC_RMB = (Ad_Spend + GTM_Spend) / New_Customers <= ceo_cac_ceiling_rmb",
    },
    {
        "key": "ceo_ltv_min_rmb",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "180 天用户生命周期价值 LTV 基准",
        "unit": "RMB",
        "type": "float",
        "default": 600.0,
        "min": 100.0,
        "max": 3000.0,
        "step": 20.0,
        "source": "momcozy-internal-metrics",
        "caliber": "衡量孕妈从首单（哺乳文胸/孕妇枕）到产后复购（吸奶器/温奶器/储奶袋）的 180 天全周期贡献价值。",
        "formula": "SKU_180d_LTV_RMB >= ceo_ltv_min_rmb",
    },
    {
        "key": "ceo_ltv_cac_min_ratio",
        "group": "ceo_caliber",
        "group_title": "一、CEO 经营红线与双口径财务参数 (C1–C23)",
        "label": "健康 LTV / CAC 最低倍数",
        "unit": "x",
        "type": "float",
        "default": 3.0,
        "min": 1.0,
        "max": 10.0,
        "step": 0.1,
        "source": "momcozy-internal-metrics",
        "caliber": "校验获客投入产出的长期健康度；仅当 LTV 达标且 LTV/CAC ≥ 此倍数时允许引流款执行低首单 ROAS 策略。",
        "formula": "LTV_to_CAC = Expected_180d_LTV_RMB / Full_CAC_RMB >= ceo_ltv_cac_min_ratio",
    },
    # ------------------------------------------------------------------
    # Group 2: Channel OGSM Redlines (Shopify / TikTok Shop / Amazon)
    # ------------------------------------------------------------------
    {
        "key": "shopify_target_roas",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "Shopify DTC 目标考核 ROAS",
        "unit": "x",
        "type": "float",
        "default": 4.0,
        "min": 1.0,
        "max": 12.0,
        "step": 0.1,
        "source": "momcozy-internal-metrics",
        "caliber": "独立站 Meta 付费流量主力款的目标 ROAS，用于反推非引流 SKU 的目标获客成本锚点 TCPL。",
        "formula": "TCPL_USD = Effective_AOV_USD / shopify_target_roas",
    },
    {
        "key": "shopify_stop_loss_roas_2d",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "Shopify 单广告执行止血 ROAS 线",
        "unit": "x",
        "type": "float",
        "default": 0.70,
        "min": 0.1,
        "max": 3.0,
        "step": 0.05,
        "source": "CONFLICTS.md C1 (外部执行止血口径)",
        "caliber": "与内部 4.0 考核口径隔离：用于单条广告满 7 天且花费超过 1.5x TCPL 后的极端止血关停触发线。",
        "formula": "IF days >= 7 AND spend >= 1.5*TCPL AND ROAS < shopify_stop_loss_roas_2d -> P0_2D_ROAS_STOPLOSS",
    },
    {
        "key": "shopify_min_margin_pct",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "Shopify 渠道最低净毛利红线",
        "unit": "%",
        "type": "float",
        "default": 40.0,
        "min": 10.0,
        "max": 80.0,
        "step": 1.0,
        "source": "paid-media-strategy",
        "caliber": "独立站扣除折扣后允许的最低产品毛利率；低于此线自动拦截折扣破价方案，改推医保 0 元领或组合包。",
        "formula": "Effective_Margin% = Base_Margin% - Discount% >= shopify_min_margin_pct",
    },
    {
        "key": "tiktok_target_roas",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "TikTok Shop 整改目标 ROAS",
        "unit": "x",
        "type": "float",
        "default": 8.0,
        "min": 2.0,
        "max": 15.0,
        "step": 0.2,
        "source": "momcozy-internal-metrics (TT问题渠道OGSM)",
        "caliber": "针对 TikTok 现状（ROAS 6.2 / 毛利 16.7%）设定的 OGSM 盈利整改目标，严格约束 TikTok 渠道 TCPL。",
        "formula": "TCPL_TT_USD = Effective_AOV_USD / tiktok_target_roas",
    },
    {
        "key": "tiktok_stop_loss_roas_2d",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "TikTok 单广告止血 ROAS 线",
        "unit": "x",
        "type": "float",
        "default": 1.20,
        "min": 0.2,
        "max": 5.0,
        "step": 0.1,
        "source": "TikTok OGSM Turnaround",
        "caliber": "TikTok 高佣金低毛利结构下的强制执行止血底线。",
        "formula": "IF channel=='tiktok_shop' AND spend >= 1.5*TCPL AND ROAS < tiktok_stop_loss_roas_2d -> Pause",
    },
    {
        "key": "tiktok_min_margin_pct",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "TikTok Shop 净毛利硬红线",
        "unit": "%",
        "type": "float",
        "default": 20.0,
        "min": 5.0,
        "max": 60.0,
        "step": 0.5,
        "source": "momcozy-internal-metrics (16.7% -> >=20%)",
        "caliber": "扣除达人佣金与活动折扣后的净毛利红线。M5 当前 TikTok 净毛利 16.7% 触碰此锁，系统强制封禁破价折扣。",
        "formula": "TT_Net_Margin% - Discount% < tiktok_min_margin_pct -> MARGIN_REDLINE_LOCK",
    },
    {
        "key": "amazon_stop_loss_roas_2d",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "Amazon 单广告止血 ROAS 线",
        "unit": "x",
        "type": "float",
        "default": 1.0,
        "min": 0.2,
        "max": 5.0,
        "step": 0.1,
        "source": "momcozy-internal-metrics",
        "caliber": "Amazon 站内外引流失控时的单广告执行止血底线，与 ACOS 考核口径分离。",
        "formula": "IF channel=='amazon_halo' AND spend >= stoploss_spend_tcpl_mult*TCPL AND ROAS < amazon_stop_loss_roas_2d -> Pause",
    },
    {
        "key": "amazon_min_margin_pct",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "Amazon 渠道最低毛利红线",
        "unit": "%",
        "type": "float",
        "default": 35.0,
        "min": 10.0,
        "max": 75.0,
        "step": 1.0,
        "source": "paid-media-strategy",
        "caliber": "Amazon 扣除平台佣金、促销与物流分摊后的最低毛利率；低于此线禁止继续破价引流。",
        "formula": "Amazon_Effective_Margin% >= amazon_min_margin_pct",
    },
    {
        "key": "amazon_target_roas",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "Amazon 站内外考核 ROAS (对应 ACOS<=25%)",
        "unit": "x",
        "type": "float",
        "default": 4.0,
        "min": 1.5,
        "max": 10.0,
        "step": 0.1,
        "source": "momcozy-internal-metrics",
        "caliber": "Amazon 目标 ACOS ≤ 25% 对应的等价 ROAS 基准线（1 / 0.25 = 4.0）。",
        "formula": "ACOS = 1 / ROAS <= 25%  <=>  ROAS >= amazon_target_roas",
    },
    {
        "key": "min_inventory_safe_pct",
        "group": "channel_ogsm",
        "group_title": "二、三大渠道 OGSM 目标与毛利/库存风控锁",
        "label": "SKU 全域安全库存率红线 (防断货锁)",
        "unit": "%",
        "type": "float",
        "default": 90.0,
        "min": 50.0,
        "max": 99.0,
        "step": 1.0,
        "source": "momcozy-internal-metrics (90%-95%)",
        "caliber": "低于该库存覆盖率（如 S12 Pro 当前 87.5%）时立即冻结该 SKU 站外扩量与 Testing 新槽位，保护 Amazon 主力 Listing BSR 不断货。",
        "formula": "IF SKU_Inventory% < min_inventory_safe_pct -> INVENTORY_FREEZE_LOCK (Open_Slots = 0)",
    },
    # ------------------------------------------------------------------
    # Group 3: Meta TCPL 80/20 Quantified Decision Engine
    # ------------------------------------------------------------------
    {
        "key": "scaling_budget_ratio",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Scaling 放量池预算占比",
        "unit": "比例(0-1)",
        "type": "float",
        "default": 0.80,
        "min": 0.50,
        "max": 0.95,
        "step": 0.05,
        "source": "meta-quantified-decision-engine",
        "caliber": "80/20 双 Campaign 结构：80% 预算锁定在已毕业常青赢家的 Scaling 池，剩余 20% 专供 Testing 测新池，防止测新拖垮大盘。",
        "formula": "Scaling_Daily = Total_Daily × scaling_budget_ratio ; Testing_Daily = Total_Daily × (1 - scaling_budget_ratio)",
    },
    {
        "key": "tcpl_slot_window_days",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Testing 槽位评估窗口天数",
        "unit": "天",
        "type": "int",
        "default": 14,
        "min": 7,
        "max": 30,
        "step": 1,
        "source": "meta-quantified-decision-engine",
        "caliber": "控制 Testing 池最大并发广告数，确保每条新素材在窗口期内至少获得 2× TCPL 的公平测试预算，避免预算碎片化。",
        "formula": "Max_Testing_Slots = max(1, floor((Testing_Daily × tcpl_slot_window_days) / (2 × TCPL)))",
    },
    {
        "key": "day7_fair_share_factor",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Stage-1 Day 7 Fair Share 最低消耗系数",
        "unit": "系数",
        "type": "float",
        "default": 0.50,
        "min": 0.20,
        "max": 1.0,
        "step": 0.05,
        "source": "meta-quantified-decision-engine",
        "caliber": "新素材跑满 7 天若连平均应得预算的 50% 都抢不到，说明 Meta 竞价算法已抛弃该钩子，直接淘汰腾槽位。",
        "formula": "Day7_Fair_Share = (Testing_Daily / Max_Testing_Slots) × 7 × day7_fair_share_factor",
    },
    {
        "key": "graduation_min_days",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Stage-2 毕业晋升最低运行天数",
        "unit": "天",
        "type": "int",
        "default": 14,
        "min": 7,
        "max": 30,
        "step": 1,
        "source": "meta-quantified-decision-engine",
        "caliber": "Testing 池素材必须稳定跨过完整周期，排除短期周末/大促脉冲偶然性，方可晋升至 80% Scaling 池。",
        "formula": "Graduate IF days >= graduation_min_days AND qual_conv >= min_conv AND CPA <= TCPL",
    },
    {
        "key": "graduation_min_qual_conv",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Stage-2 毕业最低合格转化数",
        "unit": "单",
        "type": "int",
        "default": 5,
        "min": 3,
        "max": 50,
        "step": 1,
        "source": "meta-quantified-decision-engine",
        "caliber": "14 天滚动窗口内至少达成 5 个有效合格订单（剔除退货/无效单），且合格率达到 60% 以上。",
        "formula": "Qualified_Conversions >= graduation_min_qual_conv AND (Qual / Total) >= 60%",
    },
    {
        "key": "graduation_min_qual_rate_pct",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Stage-2 毕业最低合格转化率",
        "unit": "%",
        "type": "float",
        "default": 60.0,
        "min": 40.0,
        "max": 95.0,
        "step": 5.0,
        "source": "meta-quantified-decision-engine",
        "caliber": "毕业放量不只看转化数量，还要求合格订单占全部转化达到该比例，剔除退货、无效与低质量订单。",
        "formula": "Qualified_Conversions / Total_Conversions × 100% >= graduation_min_qual_rate_pct",
    },
    {
        "key": "safe_5d_scale_step_pct",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "Scaling 池每 5 天安全加预算步长上限",
        "unit": "%",
        "type": "float",
        "default": 20.0,
        "min": 5.0,
        "max": 29.0,
        "step": 1.0,
        "source": "meta-quantified-decision-engine",
        "caliber": "防重置学习期铁律：Scaling 池每次放量涨幅严格控制在 +20% 以内，间隔至少 5 天（达到 +30% 将强行重置 Meta 学习期）。",
        "formula": "Safe_Next_Budget = Scaling_Daily × (1 + safe_5d_scale_step_pct / 100)",
    },
    {
        "key": "stoploss_spend_tcpl_mult",
        "group": "tcpl_80_20",
        "group_title": "三、Meta 量化决策引擎：TCPL 锚点与 80/20 赛马规则",
        "label": "触发 2D 止血关停的最小消耗倍数",
        "unit": "× TCPL",
        "type": "float",
        "default": 1.5,
        "min": 1.0,
        "max": 5.0,
        "step": 0.1,
        "source": "meta-quantified-decision-engine",
        "caliber": "样本保护线：单广告花费未达 1.5× TCPL 前不触发激进 ROAS 止血关停，防止误杀高客单价吸奶器延迟归因转化。",
        "formula": "Spend_USD >= stoploss_spend_tcpl_mult × TCPL_USD",
    },
    # ------------------------------------------------------------------
    # Group 4: G0-G8 Funnel Thresholds & 8 Write-Safety Gates
    # ------------------------------------------------------------------
    {
        "key": "l0_report_delay_halt_hours",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G0 报表延迟 P0-HALT 熔断线",
        "unit": "小时",
        "type": "float",
        "default": 6.0,
        "min": 2.0,
        "max": 24.0,
        "step": 0.5,
        "source": "meta-diagnosis-metrics / rules.json (p0-halt)",
        "caliber": "L0 数据新鲜度闸门：<=3h 正常，3-6h 观察，>6h 触发全局 P0-HALT 冻结一切写操作。",
        "formula": "IF report_delay_hours > l0_report_delay_halt_hours -> P0_HALT_FROZEN",
    },
    {
        "key": "l0_purchase_eq_halt_min",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G1 Purchase 事件质量 EQ 熔断底线",
        "unit": "分(0-10)",
        "type": "float",
        "default": 4.0,
        "min": 1.0,
        "max": 9.0,
        "step": 0.5,
        "source": "meta-diagnosis-metrics / eq-primary",
        "caliber": "CAPI/Pixel 购买事件匹配质量分（健康 ≥8.0），低于 4.0 说明追踪严重损坏，立即触发 P0-HALT 禁止任何调价关停。",
        "formula": "IF purchase_eq < l0_purchase_eq_halt_min -> P0_HALT_FROZEN",
    },
    {
        "key": "l0_order_discrepancy_halt_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G2 三方订单差异率熔断红线",
        "unit": "%",
        "type": "float",
        "default": 30.0,
        "min": 10.0,
        "max": 60.0,
        "step": 1.0,
        "source": "meta-diagnosis-metrics",
        "caliber": "Meta 归因订单与 Shopify/ERP 真实订单的差异率（<=20% 正常，>30% 判 P0 追踪故障）。",
        "formula": "|Meta_Orders - ERP_Orders| / ERP_Orders > l0_order_discrepancy_halt_pct -> P0_HALT",
    },
    {
        "key": "l0_dedup_error_halt_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G2 CAPI/Pixel 去重错误率熔断线",
        "unit": "%",
        "type": "float",
        "default": 30.0,
        "min": 5.0,
        "max": 80.0,
        "step": 1.0,
        "source": "meta-diagnosis-metrics",
        "caliber": "CAPI 与 Pixel 重复上报导致事件去重错误率超过该值时，归因结果不可信并触发 P0-HALT。",
        "formula": "IF dedup_error_pct > l0_dedup_error_halt_pct -> P0_HALT",
    },
    {
        "key": "l0_attribution_maturity_min_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "归因成熟度最低可写门槛",
        "unit": "%",
        "type": "float",
        "default": 80.0,
        "min": 50.0,
        "max": 99.0,
        "step": 1.0,
        "source": "rules.json (attribution maturity)",
        "caliber": "归因成熟度低于该值时只允许观察，不允许执行广告账户写操作，避免在数据未稳定时误杀或误放量。",
        "formula": "IF attribution_maturity_pct < l0_attribution_maturity_min_pct -> Gate_AttributionMaturityLock",
    },
    {
        "key": "learning_min_conversions",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "Gate 3 学习期最小样本锁 (转化数)",
        "unit": "单",
        "type": "int",
        "default": 50,
        "min": 10,
        "max": 100,
        "step": 5,
        "source": "rules.json (no-judge-learning)",
        "caliber": "学习期内转化低于 50 单且未满 7 天时，样本闸自动锁定为 L1 仅观察，禁止凭短期波动关停或改预算。",
        "formula": "IF conversions < learning_min_conversions AND days < 7 -> LOCKED_LEARNING_GUARD",
    },
    {
        "key": "cooldown_min_hours",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "Gate 4 单变量变更冷却期下限",
        "unit": "小时",
        "type": "int",
        "default": 24,
        "min": 12,
        "max": 72,
        "step": 6,
        "source": "rules.json (one-variable & cooldown)",
        "caliber": "一次只动一个主变量；距上次重要编辑不足 24h（推荐 24-72h）强制锁死冷却闸，禁止连续操作干扰归因。",
        "formula": "IF hours_since_last_change < cooldown_min_hours -> Gate4_CooldownLock",
    },
    {
        "key": "g5_hook_3s_min_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G5 视频前 3 秒播放率 (Hook Rate) 基准",
        "unit": "%",
        "type": "float",
        "default": 25.0,
        "min": 10.0,
        "max": 60.0,
        "step": 1.0,
        "source": "meta-diagnosis-metrics (L3 Creative)",
        "caliber": "衡量母婴短视频前 3 秒视觉停顿能力（3秒播放次数 ÷ 展示次数）。低于此值且点击率低时触发「只换前3秒视觉钩子」处方。",
        "formula": "Hook_3s_Rate = (SUM(3s_Video_Plays) / SUM(Impressions)) × 100% >= g5_hook_3s_min_pct",
    },
    {
        "key": "g5_link_ctr_min_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G5 销售目标链接点击率 (Link CTR) 基准",
        "unit": "%",
        "type": "float",
        "default": 0.80,
        "min": 0.30,
        "max": 3.0,
        "step": 0.05,
        "source": "meta-diagnosis-metrics / CONFLICTS C3",
        "caliber": "采用严格链接点击率主口径（区别于包含点赞评论的 3%-7% 全点击率），低于 0.80% 结合 3s 播放率定位素材痛点吸引力不足。",
        "formula": "Link_CTR = (SUM(Link_Clicks) / SUM(Impressions)) × 100% >= g5_link_ctr_min_pct",
    },
    {
        "key": "g5_fatigue_frequency_max",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G5 受众频次疲劳警戒线 (Frequency)",
        "unit": "次",
        "type": "float",
        "default": 5.0,
        "min": 2.0,
        "max": 12.0,
        "step": 0.5,
        "source": "meta-diagnosis-metrics",
        "caliber": "单人展示频次超过 5.0 且当前 CTR 相对历史峰值发生衰减时判定素材疲劳（严禁编辑原在跑广告，须并行新建迭代素材）。",
        "formula": "Frequency = Impressions / Reach > g5_fatigue_frequency_max",
    },
    {
        "key": "g5_fatigue_ctr_decay_ratio",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G5 素材疲劳 CTR 衰减比阈值",
        "unit": "比值",
        "type": "float",
        "default": 0.70,
        "min": 0.30,
        "max": 0.95,
        "step": 0.05,
        "source": "meta-diagnosis-metrics",
        "caliber": "当前链接点击率除以该广告历史（或按天细分）峰值点击率；跌破 0.70（衰减超 30%）结合高频次触发平行迭代工单。",
        "formula": "CTR_Decay_Ratio = Current_Link_CTR / Peak_Link_CTR < g5_fatigue_ctr_decay_ratio",
    },
    {
        "key": "g6_lcp_max_sec",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G6 移动端首屏 LCP 最大容忍时长",
        "unit": "秒",
        "type": "float",
        "default": 3.0,
        "min": 1.5,
        "max": 8.0,
        "step": 0.1,
        "source": "meta-diagnosis-metrics (L4 Page Speed)",
        "caliber": "母婴移动端落地页首屏最大内容渲染超过该时长时，即使点击率健康也优先判为技术承接漏损。",
        "formula": "IF LCP_sec > g6_lcp_max_sec -> P1_L4_LPV_DROP",
    },
    {
        "key": "g6_lpv_rate_min_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G6 落地页到达率 (LPV / Link Click) 底线",
        "unit": "%",
        "type": "float",
        "default": 70.0,
        "min": 40.0,
        "max": 95.0,
        "step": 1.0,
        "source": "meta-diagnosis-metrics (L4 Landing Page)",
        "caliber": "点击率达标但 LPV 到达率低于 70%（或 LCP > 3s）时，问题在首屏加载/跳转慢，开出技术压缩工单且严禁误关好素材。",
        "formula": "LPV_Rate = (SUM(Landing_Page_Views) / SUM(Link_Clicks)) × 100% >= g6_lpv_rate_min_pct",
    },
    {
        "key": "g6_atc_rate_min_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G6 加购率 (ATC / LPV) 意向底线",
        "unit": "%",
        "type": "float",
        "default": 3.0,
        "min": 1.0,
        "max": 15.0,
        "step": 0.5,
        "source": "meta-diagnosis-metrics",
        "caliber": "ATC 达到该底线说明用户已具备明确购买意向；只有在此前提下 IC/ATC 断裂才判定为结账/医保路径漏损。",
        "formula": "ATC_Rate = SUM(Adds_To_Cart)/SUM(Landing_Page_Views) × 100% >= g6_atc_rate_min_pct",
    },
    {
        "key": "g6_ic_to_atc_min_pct",
        "group": "g0_g8_gates",
        "group_title": "四、G0–G8 五层漏斗诊断阈值与 8 道安全闸",
        "label": "G6 加购到发起结账转化率 (IC / ATC) 底线",
        "unit": "%",
        "type": "float",
        "default": 60.0,
        "min": 25.0,
        "max": 90.0,
        "step": 1.0,
        "source": "meta-diagnosis-metrics (母婴医保结账关键闸)",
        "caliber": "北美吸奶器头号转化漏斗：加购率 >= 3% 但 IC/ATC 低于 60%，通常因为商详页缺少 Aeroflow 医保自测或 FSA/HSA 徽章导致孕妈弃单。",
        "formula": "IC_to_ATC = (SUM(Checkouts_Initiated) / SUM(Adds_To_Cart)) × 100% >= g6_ic_to_atc_min_pct",
    },
    # ------------------------------------------------------------------
    # Group 5: Right-Brain Category Intelligence & Streaming Parameters
    # ------------------------------------------------------------------
    {
        "key": "evergreen_winner_min_days",
        "group": "right_brain_intel",
        "group_title": "五、右脑全品类情报流与常青赢家加权参数",
        "label": "常青赢家素材最低存活天数",
        "unit": "天",
        "type": "int",
        "default": 45,
        "min": 14,
        "max": 120,
        "step": 5,
        "source": "ADR-004 (Longevity-Weighted Signal)",
        "caliber": "用于从全品类广告中剥离短命测试废片，标记流金色常青赢家卡片，并以非线性权重主导品牌心智指纹与空白机会排名。",
        "formula": "Signal_Weight = ln(days_active + 1) × sqrt(variant_count) ; Winner IF days_active >= evergreen_winner_min_days",
    },
    {
        "key": "dedup_shingle_threshold",
        "group": "right_brain_intel",
        "group_title": "五、右脑全品类情报流与常青赢家加权参数",
        "label": "A/B 重复素材变体聚类去重阈值",
        "unit": "相似度(0-1)",
        "type": "float",
        "default": 0.88,
        "min": 0.60,
        "max": 0.99,
        "step": 0.02,
        "source": "ADR-001 (Token Cost Optimization)",
        "caliber": "同品牌下仅微调尺寸或按钮颜色的重复广告在相似度高于该阈值时自动合并，节省 35%+ Token 费用并将变体数折算进 Signal Weight。",
        "formula": "Jaccard_3gram(Ad_A, Ad_B) >= dedup_shingle_threshold -> Fold variant_count",
    },
    {
        "key": "stream_pace_ms",
        "group": "right_brain_intel",
        "group_title": "五、右脑全品类情报流与常青赢家加权参数",
        "label": "左侧实时流矩阵渲染节拍间隔",
        "unit": "毫秒(ms)",
        "type": "int",
        "default": 18,
        "min": 0,
        "max": 80,
        "step": 2,
        "source": "Steal-the-Whole-Category SSE Streamer",
        "caliber": "控制 144 条全品类广告 SSE 实时点亮 18×8 像素矩阵的视觉动画节奏（设为 0 为无节流极速模式）。",
        "formula": "SSE_Frame_Interval = stream_pace_ms (ms)",
    },
]

DEFAULT_SCALAR_VALUES: dict[str, Any] = {item["key"]: item["default"] for item in PARAMETER_SCHEMA}

DEFAULT_SKU_PROFILES: dict[str, dict[str, Any]] = {
    "M9": {
        "sku_code": "M9",
        "display_name": "Momcozy M9 Mobile Flow App Flagship",
        "tactical_role": "flagship_profit",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 269.99,
        "base_gross_margin_pct": 56.0,
        "tiktok_net_margin_pct": 24.5,
        "inventory_rate_pct": 94.2,
        "expected_180d_ltv_rmb": 1450.0,
        "amazon_halo_multiplier": 1.30,
        "insurance_eligible": True,
    },
    "M5": {
        "sku_code": "M5",
        "display_name": "Momcozy M5 All-in-One DoubleFit",
        "tactical_role": "volume_defender",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 199.99,
        "base_gross_margin_pct": 49.0,
        "tiktok_net_margin_pct": 16.7,
        "inventory_rate_pct": 92.5,
        "expected_180d_ltv_rmb": 1180.0,
        "amazon_halo_multiplier": 1.35,
        "insurance_eligible": True,
    },
    "S12_PRO": {
        "sku_code": "S12_PRO",
        "display_name": "Momcozy S12 Pro Dual-Cup Workhorse",
        "tactical_role": "volume_defender",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 139.99,
        "base_gross_margin_pct": 44.0,
        "tiktok_net_margin_pct": 18.2,
        "inventory_rate_pct": 87.5,
        "expected_180d_ltv_rmb": 890.0,
        "amazon_halo_multiplier": 1.25,
        "insurance_eligible": True,
    },
    "AIR_1": {
        "sku_code": "AIR_1",
        "display_name": "Momcozy Air 1 Ultra-Slim Discreet Pump",
        "tactical_role": "discreet_challenger",
        "maternal_lifecycle": "return_to_work_12w_plus",
        "aov_usd": 249.99,
        "base_gross_margin_pct": 55.0,
        "tiktok_net_margin_pct": 23.0,
        "inventory_rate_pct": 95.0,
        "expected_180d_ltv_rmb": 1360.0,
        "amazon_halo_multiplier": 1.28,
        "insurance_eligible": True,
    },
    "V2": {
        "sku_code": "V2",
        "display_name": "Momcozy V2 Hospital-Grade Pocket Portable",
        "tactical_role": "clinical_specialist",
        "maternal_lifecycle": "postpartum_0_12w",
        "aov_usd": 179.99,
        "base_gross_margin_pct": 51.0,
        "tiktok_net_margin_pct": 21.5,
        "inventory_rate_pct": 93.0,
        "expected_180d_ltv_rmb": 1120.0,
        "amazon_halo_multiplier": 1.22,
        "insurance_eligible": True,
    },
    "JELLY_BRA": {
        "sku_code": "JELLY_BRA",
        "display_name": "Momcozy Jelly Strip Seamless Nursing Bra (2-Pack)",
        "tactical_role": "trimester_ltv_entry",
        "maternal_lifecycle": "pregnancy_28_38w",
        "aov_usd": 54.99,
        "base_gross_margin_pct": 63.0,
        "tiktok_net_margin_pct": 26.0,
        "inventory_rate_pct": 96.4,
        "expected_180d_ltv_rmb": 720.0,
        "amazon_halo_multiplier": 1.18,
        "insurance_eligible": False,
    },
}


class RuntimeConfigManager:
    """Thread-safe runtime configuration store backed by one DuckDB singleton row."""

    _SKU_NUMERIC_BOUNDS: dict[str, tuple[float, float]] = {
        "aov_usd": (1.0, 2000.0),
        "base_gross_margin_pct": (0.0, 95.0),
        "tiktok_net_margin_pct": (0.0, 95.0),
        "inventory_rate_pct": (0.0, 100.0),
        "expected_180d_ltv_rmb": (1.0, 20000.0),
        "amazon_halo_multiplier": (0.50, 3.0),
    }

    def __init__(self, db_path: str | None = None) -> None:
        self.db_path = db_path or settings.duckdb_path
        self._lock = threading.RLock()
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_table()
        self._params: dict[str, Any] = copy.deepcopy(DEFAULT_SCALAR_VALUES)
        self._skus: dict[str, dict[str, Any]] = copy.deepcopy(DEFAULT_SKU_PROFILES)
        self.reload()

    def _init_table(self) -> None:
        with duckdb.connect(self.db_path) as con:
            con.execute(
                """
                CREATE TABLE IF NOT EXISTS runtime_config (
                    config_id INTEGER PRIMARY KEY,
                    params_json VARCHAR,
                    skus_json VARCHAR
                );
                """
            )

    @staticmethod
    def _finite_float(value: Any, field: str) -> float:
        try:
            result = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field} 必须是有限数值") from exc
        if not math.isfinite(result):
            raise ValueError(f"{field} 不允许为 NaN 或 Infinity")
        return result

    def _validated_scalar_patch(self, params_patch: dict[str, Any] | None) -> dict[str, Any]:
        if not params_patch:
            return {}
        schema_by_key = {item["key"]: item for item in PARAMETER_SCHEMA}
        unknown = sorted(k for k in params_patch if k not in schema_by_key)
        if unknown:
            raise ValueError(f"未知运行时参数: {', '.join(unknown)}")
        validated: dict[str, Any] = {}
        for key, raw in params_patch.items():
            meta = schema_by_key[key]
            value = self._finite_float(raw, key)
            if value < float(meta["min"]) or value > float(meta["max"]):
                raise ValueError(f"{key} 超出允许范围 [{meta['min']}, {meta['max']}]: {value}")
            validated[key] = int(round(value)) if meta["type"] == "int" else round(value, 6)
        return validated

    def _validated_sku_patch(self, skus_patch: list[dict[str, Any]] | None) -> dict[str, dict[str, Any]]:
        if not skus_patch:
            return {}
        validated: dict[str, dict[str, Any]] = {}
        unknown_codes: list[str] = []
        for row in skus_patch:
            code = str(row.get("sku_code", "")).upper()
            if code not in self._skus:
                unknown_codes.append(code or "<empty>")
                continue
            patch: dict[str, Any] = {}
            for field, (min_v, max_v) in self._SKU_NUMERIC_BOUNDS.items():
                if field in row and row[field] is not None:
                    value = self._finite_float(row[field], f"{code}.{field}")
                    if value < min_v or value > max_v:
                        raise ValueError(f"{code}.{field} 超出允许范围 [{min_v}, {max_v}]: {value}")
                    patch[field] = round(value, 2)
            if "insurance_eligible" in row:
                patch["insurance_eligible"] = bool(row["insurance_eligible"])
            validated[code] = patch
        if unknown_codes:
            raise ValueError(f"未知 SKU 编码: {', '.join(sorted(set(unknown_codes)))}")
        return validated

    def _db_mtime_ns(self) -> int:
        mtimes = []
        for candidate in (Path(self.db_path), Path(f"{self.db_path}.wal")):
            if candidate.exists():
                mtimes.append(candidate.stat().st_mtime_ns)
        return max(mtimes, default=0)

    def _sync_if_db_changed(self) -> None:
        with self._lock:
            mtime = self._db_mtime_ns()
            if getattr(self, "_last_mtime_ns", None) != mtime:
                self.reload()

    def reload(self) -> None:
        with self._lock:
            params = copy.deepcopy(DEFAULT_SCALAR_VALUES)
            skus = copy.deepcopy(DEFAULT_SKU_PROFILES)
            with duckdb.connect(self.db_path) as con:
                row = con.execute("SELECT params_json, skus_json FROM runtime_config WHERE config_id = 1").fetchone()
            if row:
                if row[0]:
                    loaded_params = json.loads(row[0])
                    for key, value in loaded_params.items():
                        if key in params and isinstance(value, (int, float)) and math.isfinite(float(value)):
                            params[key] = value
                if row[1]:
                    loaded_skus = json.loads(row[1])
                    for sku_code, sku_data in loaded_skus.items():
                        if sku_code in skus and isinstance(sku_data, dict):
                            merged = {**skus[sku_code], **sku_data}
                            if all(
                                math.isfinite(float(merged[field]))
                                for field in self._SKU_NUMERIC_BOUNDS
                            ):
                                skus[sku_code] = merged
            self._params = params
            self._skus = skus
            self._last_mtime_ns = self._db_mtime_ns()

    def _persist_values(self, params: dict[str, Any], skus: dict[str, dict[str, Any]]) -> None:
        payload_params = json.dumps(params, ensure_ascii=False, allow_nan=False)
        payload_skus = json.dumps(skus, ensure_ascii=False, allow_nan=False)
        with duckdb.connect(self.db_path) as con:
            con.execute("INSERT OR REPLACE INTO runtime_config VALUES (1, ?, ?)", [payload_params, payload_skus])

    def get_params(self) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            return dict(self._params)

    def get_skus(self) -> dict[str, dict[str, Any]]:
        self._sync_if_db_changed()
        with self._lock:
            return copy.deepcopy(self._skus)

    def get_full_payload(self) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            enriched_schema = []
            for item in PARAMETER_SCHEMA:
                key = item["key"]
                current = self._params[key]
                enriched_schema.append({**item, "value": current, "is_modified": current != item["default"]})
            return {
                "params": dict(self._params),
                "defaults": copy.deepcopy(DEFAULT_SCALAR_VALUES),
                "schema": enriched_schema,
                "skus": list(copy.deepcopy(self._skus).values()),
                "sku_defaults": list(DEFAULT_SKU_PROFILES.values()),
            }

    def update(self, params_patch: dict[str, Any] | None = None, skus_patch: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            scalar_patch = self._validated_scalar_patch(params_patch)
            sku_patch = self._validated_sku_patch(skus_patch)
            next_params = {**self._params, **scalar_patch}
            next_skus = copy.deepcopy(self._skus)
            for code, patch in sku_patch.items():
                next_skus[code].update(patch)
            self._persist_values(next_params, next_skus)
            self._params = next_params
            self._skus = next_skus
            self._last_mtime_ns = self._db_mtime_ns()
        return self.get_full_payload()

    def reset_defaults(self) -> dict[str, Any]:
        self._sync_if_db_changed()
        with self._lock:
            params = copy.deepcopy(DEFAULT_SCALAR_VALUES)
            skus = copy.deepcopy(DEFAULT_SKU_PROFILES)
            self._persist_values(params, skus)
            self._params = params
            self._skus = skus
            self._last_mtime_ns = self._db_mtime_ns()
        return self.get_full_payload()

runtime_config = RuntimeConfigManager()


def get_param(key: str) -> Any:
    return runtime_config.get_params()[key]
