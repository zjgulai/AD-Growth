"""Shared zero-provider example teardown and stock-gated counter-play service."""
from __future__ import annotations

import asyncio
import copy
import logging
import math
import time
from collections import OrderedDict
from threading import Lock
from typing import Any, AsyncGenerator, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ad_growth.category_corpus import (
    DATA_SOURCE_MODE, EXAMPLE_BENEFITS, competitor_brands, generate_mock_ad_data,
    get_brand, validate_regional_lp_url,
)
from ad_growth.compliance_gate import audit_creative_compliance
from ad_growth.content_factory import SKU_TRUST_FACTS
from ad_growth.economics import evaluate_sku_economics_gate
from ad_growth.multi_cut_topology import build_one_shoot_three_cuts_pack
from ad_growth.runtime_config import runtime_config
from ad_growth.workspace_slots import current_slot

Awareness = Literal["UNAWARE", "PROBLEM_AWARE", "SOLUTION_AWARE", "PRODUCT_AWARE", "MOST_AWARE"]
AWARENESS_STAGES = ("UNAWARE", "PROBLEM_AWARE", "SOLUTION_AWARE", "PRODUCT_AWARE", "MOST_AWARE")
logger = logging.getLogger(__name__)


class BlitzRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["turbo_corpus"] = "turbo_corpus"
    brand_count: int = Field(32, ge=1, le=32, strict=True)
    ads_per_brand: int = Field(20, ge=1, le=100, strict=True)
    max_ads: int = Field(640, ge=1, le=640, strict=True)
    zone: Literal["all", "breast_pump", "nursing_bra", "nursing_appliance", "baby_monitor", "custom_category"] = "all"
    category_id: str = Field("ALL", min_length=1, max_length=64)
    locale: Literal["US", "UK", "DE", "FR"] | None = None
    market: Literal["NA", "EU"] | None = None

    @model_validator(mode="after")
    def resolve_region(self) -> BlitzRequest:
        raw_cat = self.category_id.strip()
        self.category_id = "ALL" if not raw_cat or raw_cat.upper() == "ALL" else raw_cat.lower()
        if self.category_id != "ALL":
            competitor_brands(self.category_id)
        self.locale = self.locale or ("UK" if self.market == "EU" else "US")
        inferred = "NA" if self.locale == "US" else "EU"
        if self.market and self.market != inferred:
            raise ValueError("locale and market conflict")
        self.market = inferred
        return self


class CounterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    brand: str = Field(min_length=1, max_length=120)
    market: Literal["NA", "EU"] = "NA"
    awareness_stage: Awareness = "PROBLEM_AWARE"

    @model_validator(mode="after")
    def known_brand(self) -> CounterRequest:
        get_brand(self.brand)
        return self


def cost_receipt() -> dict[str, int]:
    return {"data_api_cost_usd": 0, "llm_cost_usd": 0, "total_cost_usd": 0}


class CategoryBlitzEngine:
    """Deterministic synthetic tags; no LLM, scraping or provider dispatch."""

    def __init__(self) -> None:
        self._latest: OrderedDict[tuple[str, ...], dict[str, Any]] = OrderedDict()
        self._cache_lock = Lock()

    def remember(self, options: BlitzRequest, result: dict[str, Any]) -> None:
        key = (result["workspace_slot"], options.mode, options.locale, options.zone, options.category_id)
        with self._cache_lock:
            self._latest[key] = copy.deepcopy(result)
            self._latest.move_to_end(key)
            while len(self._latest) > 48:
                self._latest.popitem(last=False)

    def latest(self, options: BlitzRequest) -> dict[str, Any] | None:
        with self._cache_lock:
            return copy.deepcopy(self._latest.get((current_slot(), options.mode, options.locale, options.zone, options.category_id)))

    async def classify_batch(self, ads: list[dict[str, Any]], market: str = "NA", category_id: str = "ALL") -> AsyncGenerator[dict[str, Any], None]:
        for ad in ads:
            # Cooperative scheduling is for cancellation, not simulated progress or latency.
            await asyncio.sleep(0)
            entry = get_brand(ad["brand"], category_id=category_id)
            index = int(ad["ad_id"].rsplit("-", 1)[-1])
            seed = entry["rank"] + index
            benefit = EXAMPLE_BENEFITS[entry["zone"]][seed % 4]
            mismatch = seed % 3
            locale = ad.get("locale") or ("US" if market == "NA" else "UK")
            yield {
                **ad, "is_evergreen": ad["days_active"] >= 45,
                "awareness_stage": AWARENESS_STAGES[seed % 5],
                "hook_type": f"示例：{benefit}",
                "creative_format": ("示例：使用步骤竖屏", "示例：产品细节静态卡", "示例：场景口播")[seed % 3],
                "offer_type": "示例：透明含税价格" if market == "EU" else "示例：价格与退换条款说明",
                "cta_type": ("示例：查看尺码与适配", "示例：查看产品详情", "示例：查看使用指南")[seed % 3],
                "lp_mismatch": {
                    "has_mismatch": bool(mismatch),
                    "mismatch_type": ("示例：对齐", "示例：主卖点缺位", "示例：条款入口缺位")[mismatch],
                    "ad_promise_summary": f"示例广告承诺：{benefit}",
                    "lp_delivered_summary": "示例首屏：" + ("对应信息完整" if not mismatch else "缺少对应信息，待真实页面核对"),
                    "est_cvr_leak_pct": None,
                },
                "region_valid": validate_regional_lp_url(entry, ad["lp_url"], market, locale, category_id=category_id),
                "data_source_mode": DATA_SOURCE_MODE, "cost_usd": 0,
            }


engine = CategoryBlitzEngine()


async def stream_blitz(options: BlitzRequest) -> AsyncGenerator[dict[str, Any], None]:
    brands = competitor_brands(options.category_id)
    selected = [b for b in brands if options.zone in {"all", b["zone"]}][:options.brand_count]
    total = min(options.max_ads, len(selected) * options.ads_per_brand)
    started, slot = time.perf_counter(), current_slot()
    common = {"mode": options.mode, "locale": options.locale, "market": options.market,
              "zone": options.zone, "category_id": options.category_id, "workspace_slot": slot,
              "data_source_mode": DATA_SOURCE_MODE}
    processed: list[dict[str, Any]] = []
    batch: list[dict[str, Any]] = []
    yield {"type": "init", "total_ads": total, "cost_receipt": cost_receipt(), **common}
    try:
        remaining = total
        for brand in selected:
            if not remaining:
                break
            count = min(remaining, options.ads_per_brand)
            ads = generate_mock_ad_data(brand, count, options.market, options.locale, category_id=options.category_id)
            async for item in engine.classify_batch(ads, options.market, category_id=options.category_id):
                processed.append(item)
                batch.append(item)
                if len(batch) == 32:
                    yield {"type": "batch", "batch_items": batch, "processed_ads": len(processed), "total_ads": total, **common}
                    batch = []
            remaining -= count
        if batch:
            yield {"type": "batch", "batch_items": batch, "processed_ads": len(processed), "total_ads": total, **common}
        if len(processed) != total:
            raise RuntimeError("incomplete classification")
        elapsed = time.perf_counter() - started
        complete = {
            "type": "complete", "processed_ads": len(processed), "total_ads": total,
            "covered_brands": len({item["brand"] for item in processed}), "elapsed_sec": elapsed,
            "ads_per_sec": len(processed) / elapsed if elapsed else 0,
            "cost_receipt": cost_receipt(), **common,
        }
        engine.remember(options, {**complete, "items": processed})
        yield complete
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        logger.error("category blitz failed: %s", type(exc).__name__)
        yield {"type": "error", "error": "示例处理失败；未保存本次结果", "processed_ads": len(processed),
               "total_ads": total, "cost_receipt": cost_receipt(), **common}


async def run_blitz(options: BlitzRequest) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    terminal: dict[str, Any] = {}
    async for frame in stream_blitz(options):
        if frame["type"] == "batch":
            rows.extend(frame["batch_items"])
        terminal = frame
    return {**terminal, "status": "error" if terminal["type"] == "error" else "complete", "items": rows}


def _draft_cuts(sku: str, options: CounterRequest, entry: dict[str, Any]) -> list[dict[str, Any]]:
    pack = build_one_shoot_three_cuts_pack(sku_code=sku, market=options.market, competitor=entry["name"])
    facts = SKU_TRUST_FACTS[sku]
    bra = entry["zone"] == "nursing_bra"
    hooks = ("Explore wire-free nursing support.", "Check your size and fit.", "Review fabric and care details.") if bra else (
        "Explore a wearable pumping routine.", "Check fit before choosing.", "Review product details and care.")
    trust = "; ".join(facts["eu_compliance"]) if options.market == "EU" else facts["device_class_na"]
    for index, cut in enumerate(pack["cuts"]):
        cut["hook_en"] = "示例：" + hooks[index]
        cut["voiceover_en"] = f"示例：{facts['short_name']}. Review fit, care, and return terms before choosing."
        cut["cta_en"] = "示例：Review product details."
        for scene in cut["timeline"]:
            scene["visual"] = "示例：" + ("Show fabric, sizing and nursing clasps; no medical claims." if bra else
                                              "Show product fit and care steps; no comparative performance claims.")
        cut["example_label"] = "示例脚本；非竞品事实或效果证据，需人工复核产品声明"
        cut["awareness_stage"] = options.awareness_stage
        cut["hook_word_count"] = len(hooks[index].split())
        cut["benefit_point_count"] = 1
        text = "\n".join((cut["hook_en"], cut["voiceover_en"], cut["cta_en"], "示例事实库声明（待复核）：" + trust))
        cut["compliance_audit"] = audit_creative_compliance(
            text, market=options.market, sku_code=sku, asset_type="paid_ad_script",
            visual_notes="; ".join(scene["visual"] for scene in cut["timeline"]),
        )
    return pack["cuts"]


def generate_counter_play(options: CounterRequest) -> dict[str, Any]:
    entry = get_brand(options.brand)
    requested = entry["stock_anchor_sku"]
    result: dict[str, Any] = {
        "status": "blocked", "brand": entry["name"], "market": options.market,
        "requested_sku": requested, "selected_sku": None, "inventory_rate_pct": None,
        "rerouted": False, "inventory_verified": False, "inventory_source": "runtime_config",
        "live_inventory_verified": False, "inventory_note": "仅核对运行时配置，未连接仓储系统",
        "display_product_line": entry["display_product_line"], "cuts": [],
        "lp_checklist": ["示例核对项：首屏与脚本主张一致", "核对当地价格、库存与退换条款", "人工复核产品事实与合规审计后再发布"],
        "compliance_verdict": {"verdict": "NOT_RUN", "cut_audits": {}},
        "human_review_required": True, "auto_write_allowed": False,
        "data_source_mode": DATA_SOURCE_MODE, "economics_audit": {},
    }
    if entry["zone"] == "nursing_appliance":
        return {**result, "block_reason": "MISSING_CATEGORY_SKU_FACTS", "business_label": "器具类缺真实 SKU 与库存事实，需人工映射"}
    skus = runtime_config.get_skus()
    expected_category = "nursing bra" if entry["zone"] == "nursing_bra" else "breast pump"
    if requested not in skus or expected_category not in SKU_TRUST_FACTS.get(requested, {}).get("category", ""):
        return {**result, "block_reason": "UNKNOWN_OR_MISMATCHED_SKU", "business_label": "SKU 无可核对的同品类事实"}
    candidates = [requested] + [key for key in ("M9", "M5", "AIR_1", "V2", "S12_PRO") if key != requested]
    selected = None
    for sku in candidates:
        if sku not in skus or expected_category not in SKU_TRUST_FACTS.get(sku, {}).get("category", ""):
            continue
        gate = evaluate_sku_economics_gate(sku)
        stock = float(gate["sku"]["inventory_rate_pct"])
        result["economics_audit"][sku] = gate
        if gate["sku"]["sku_code"] == sku and math.isfinite(stock) and stock >= 90 and gate["gate_passed"]:
            selected = sku
            break
    if selected is None:
        return {**result, "block_reason": "NO_SAFE_INVENTORY", "business_label": "同品类 SKU 库存或利润门禁未通过"}
    cuts = _draft_cuts(selected, options, entry)
    audits = {cut["cut_id"]: cut["compliance_audit"] for cut in cuts}
    verdicts = {audit["verdict"] for audit in audits.values()}
    severity = ("BLOCKED_VETO", "HUMAN_FINAL_REVIEW_REQUIRED", "REVISE_REQUIRED", "PASS_PRELIMINARY_SCREEN")
    verdict = next(value for value in severity if value in verdicts)
    blocked = verdict == "BLOCKED_VETO"
    return {
        **result, "status": "blocked" if blocked else "manual_review",
        "selected_sku": selected, "inventory_rate_pct": result["economics_audit"][selected]["sku"]["inventory_rate_pct"],
        "inventory_verified": True, "rerouted": selected != requested,
        "display_product_line": SKU_TRUST_FACTS[selected]["display_name"],
        "cuts": [] if blocked else cuts, "compliance_verdict": {"verdict": verdict, "cut_audits": audits},
        "business_label": "合规门禁阻断" if blocked else "示例脚本已生成，等待人工审核",
    }
