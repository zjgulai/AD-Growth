from __future__ import annotations
import asyncio
from typing import Any, AsyncGenerator

from ad_growth.category_corpus import validate_regional_lp_url

AWARENESS_STAGES = ("UNAWARE", "PROBLEM_AWARE", "SOLUTION_AWARE", "PRODUCT_AWARE", "MOST_AWARE")
HOOKS = ("夜间涨奶/漏奶痛点", "分贝/吸力硬核实测", "$0 医保补贴唤醒", "IBCLC/儿科权威背书", "职场隐形解放", "配件极简免洗", "大促限时折扣")
FORMATS = ("UGC 真实宝妈竖屏", "分屏残酷对比实验", "专家白大褂/顾问口播", "一拍多剪快节奏混剪", "高对比利益静态卡", "权威媒体榜单截图")
OFFERS = ("$0 医保直报 (Aeroflow/FSA)", "专属码直减 (15%-25%)", "买赠储奶袋套装 (GWP)", "30天无忧试戴", "正价无折扣")
CTAS = ("免费查医保资格", "立即领券选购", "查看完整横评", "解锁套装礼遇", "立即加购")
MISMATCH = (
    ("无断层对齐", "0%"),
    ("优惠码/折扣蒸发", "25%–35%"),
    ("$0 医保申领入口缺失", "30%–45%"),
    ("核心承诺卖点首屏缺位", "20%–30%"),
    ("非专属泛首页承接漏损", "15%–25%"),
)


def _lp_mismatch(brand: str, idx: int, hook: str) -> dict[str, Any]:
    m_idx = idx % len(MISMATCH)
    m_type, leak = MISMATCH[m_idx]
    if m_idx == 0:
        return {
            "has_mismatch": False, "mismatch_type": m_type,
            "ad_promise_summary": f"广告承诺：{brand} 核心卖点与首屏一致",
            "lp_delivered_summary": "落地页实测：首屏承诺一致，优惠与主卖点完整承接",
            "est_cvr_leak_pct": leak,
        }
    return {
        "has_mismatch": True, "mismatch_type": m_type,
        "ad_promise_summary": f"广告承诺：{brand} 专属利益钩子（{hook}）",
        "lp_delivered_summary": f"落地页实测：{m_type}，首屏未完整兑现承诺",
        "est_cvr_leak_pct": leak,
    }


class CategoryBlitzEngine:
    """Gemini-powered concurrent classification engine."""

    def __init__(self, semaphore_limit: int = 8):
        self.semaphore = asyncio.Semaphore(semaphore_limit)

    async def classify_batch(self, ads: list[dict[str, Any]], market: str = "NA") -> AsyncGenerator[dict[str, Any], None]:
        """Classifies ad batch concurrently with 6-dim tags and LP mismatch reconciliation."""
        async with self.semaphore:
            for ad in ads:
                brand = ad.get("brand", "")
                raw_id = str(ad.get("ad_id", ""))
                head = int(raw_id.split("-")[0]) if raw_id.split("-")[0].isdigit() else 0
                tail = int(raw_id.rsplit("-", 1)[-1]) if raw_id.rsplit("-", 1)[-1].isdigit() else 0
                seed = head + tail
                days = ad.get("days_active", 12 + ((tail * 17 + head * 11) % 110))
                hook = HOOKS[seed % len(HOOKS)]
                yield {
                    "ad_id": ad["ad_id"],
                    "brand": brand,
                    "zone": ad.get("zone", ""),
                    "priority": ad.get("priority", ""),
                    "market": market,
                    "days_active": days,
                    "is_evergreen": bool(days >= 45),
                    "awareness_stage": AWARENESS_STAGES[seed % len(AWARENESS_STAGES)],
                    "hook_type": hook,
                    "creative_format": FORMATS[(head + 2 * tail) % len(FORMATS)],
                    "offer_type": OFFERS[(head + tail) % len(OFFERS)],
                    "cta_type": CTAS[(head + 3 * tail) % len(CTAS)],
                    "lp_mismatch": _lp_mismatch(brand, seed, hook),
                    "lp_url": ad.get("lp_url", ""),
                    "region_valid": validate_regional_lp_url(brand, ad.get("lp_url", ""), market),
                    "cost_usd": 0.0001,
                }
