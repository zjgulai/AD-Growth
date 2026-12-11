"""
AD-Growth v4.0 Core Engine 2 (Meta Naming Convention + Pre-Launch UTM Gate + TCPL Automated Rules Compiler):
- Enforces strict 3-layer '_' delimited naming (internal hyphens '-') with [TEST]/[SCALE]/[HOLD] tags & NA/EU codes.
- Locks Meta Dynamic UTM string BEFORE publishing (Meta snapshots dynamic UTMs at publish time; edits won't fix old data).
- Compiles live calibrated TCPL (NA USD or EU EUR) into 6 production-ready Meta Automated Rules (Testing 3 + Scaling 3).
"""
import datetime as dt
import re
from typing import Any
from urllib.parse import urlparse
from ad_growth.budget_constitution import MARKET_PROFILES, calibrate_tcpl_three_step

VALID_TAGS = {"[TEST]", "[SCALE]", "[HOLD]"}
SAFE_TOKEN_RE = re.compile(r"^[A-Za-z0-9\[\]-]+$")


def _slug_token(raw: str, fallback: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9-]+", "-", (raw or "").strip()).strip("-")
    return cleaned.upper() if cleaned else fallback


def build_and_validate_meta_preflight(
    *,
    market: str = "NA",
    country_code: str = "US",
    pool: str = "TEST",  # TEST | SCALE | HOLD
    objective: str = "CONV",
    sku_code: str = "M9",
    audience: str = "Broad-Moms-25-40",
    optimization: str = "PUR",
    bid_strategy: str = "LC",
    pain_angle: str = "DoubleFit-Comfort",
    creative_format: str = "UGC-Demo",
    creator_code: str = "InHouse01",
    version: str = "V1",
    landing_page_url: str = "https://momcozy.com/products/mobile-flow-m9",
) -> dict[str, Any]:
    market_key = str(market or "").upper()
    if market_key not in MARKET_PROFILES:
        raise ValueError("market must be NA or EU")
    parsed_lp = urlparse(landing_page_url)
    if parsed_lp.scheme not in {"http", "https"} or not parsed_lp.netloc:
        raise ValueError("landing_page_url must be a valid http/https URL")
    mkt_code = "EU" if market_key == "EU" else "NA"
    cc = _slug_token(country_code, "DE" if mkt_code == "EU" else "US")
    pool_up = pool.upper()
    tag = f"[{pool_up}]" if f"[{pool_up}]" in VALID_TAGS else "[TEST]"
    yyyymm = dt.date.today().strftime("%Y%m")

    sku_t = _slug_token(sku_code, "M5")
    obj_t = _slug_token(objective, "CONV")
    aud_t = _slug_token(audience, "BROAD")
    opt_t = _slug_token(optimization, "PUR")
    bid_t = _slug_token(bid_strategy, "LC")
    pain_t = _slug_token(pain_angle, "CORE-PAIN")
    fmt_t = _slug_token(creative_format, "VIDEO")
    cr_t = _slug_token(creator_code, "STUDIO")
    ver_t = _slug_token(version, "V1")

    # Strict 3-Layer Naming: '_' separates fields, '-' connects words within a field, leading tag prevents misfire
    campaign_name = f"{tag}_{mkt_code}-{cc}_META_{obj_t}_{sku_t}_{yyyymm}"
    adset_name = f"{tag}_{mkt_code}-{cc}_{aud_t}_{opt_t}_{bid_t}"
    ad_name = f"{tag}_{sku_t}_{pain_t}_{fmt_t}_{cr_t}_{ver_t}"

    # Pre-launch validation checklist
    checks: list[dict[str, Any]] = []
    for layer, val in (("Campaign", campaign_name), ("AdSet", adset_name), ("Ad", ad_name)):
        parts = val.split("_")
        has_spaces = " " in val
        has_tag = any(val.startswith(t) for t in VALID_TAGS)
        tokens_clean = all(bool(SAFE_TOKEN_RE.match(p)) for p in parts)
        checks.append(
            {
                "layer": layer,
                "name": val,
                "field_count": len(parts),
                "passed": (not has_spaces) and has_tag and tokens_clean and len(parts) >= 5,
                "issues": [
                    x
                    for x in [
                        "包含空格，破坏下划线字段切分" if has_spaces else "",
                        "缺少前置规则标签 [TEST]/[SCALE]/[HOLD]" if not has_tag else "",
                        "含非法符号（字段内仅允许连字符 -）" if not tokens_clean else "",
                    ]
                    if x
                ],
            }
        )

    dynamic_utm_params = (
        f"utm_source=meta"
        f"&utm_medium=paid_social"
        f"&utm_campaign={{{{campaign.name}}}}"
        f"&utm_term={{{{adset.name}}}}"
        f"&utm_content={{{{ad.name}}}}"
        f"&mc_mkt={mkt_code.lower()}_{cc.lower()}"
        f"&mc_sku={sku_t.lower()}"
    )
    sep = "&" if "?" in landing_page_url else "?"
    full_preview_url = f"{landing_page_url}{sep}{dynamic_utm_params}"

    return {
        "market": MARKET_PROFILES[mkt_code],
        "rule_tag": tag,
        "all_checks_passed": all(c["passed"] for c in checks),
        "names": {
            "campaign_name": campaign_name,
            "adset_name": adset_name,
            "ad_name": ad_name,
        },
        "validation_checks": checks,
        "meta_dynamic_utm_params": dynamic_utm_params,
        "full_landing_url_preview": full_preview_url,
        "generation_mode": "generated_compliant_names_not_existing_account_audit",
        "critical_launch_warning": (
            "⚠️ 发布前硬门禁：Meta 动态 UTM（{{campaign.name}} 等）在广告首次发布瞬间打快照锁定，"
            "上线后再改名不会更新已生成的归因参数！必须先确认三层命名全绿且贴入 URL Parameters 后再点击 Publish。"
            "若为大促品牌/PR 保护广告，请将池标签改为 [HOLD] 防止自动化止损规则误杀。"
        ),
    }


def compile_tcpl_meta_automated_rules(
    *,
    sku_code: str = "M5",
    market: str = "NA",
    tcpl_override: float | None = None,
    under_attribution_rate_pct: float = 35.0,
    refund_rate_pct: float = 6.5,
) -> dict[str, Any]:
    """
    Compiles 6 production Meta Automated Rules (Testing 3 + Scaling 3) anchored on calibrated TCPL,
    explicitly excluding [HOLD] campaigns and using platform-display CPA when under-attribution > 0.
    """
    mkt = MARKET_PROFILES.get(market.upper(), MARKET_PROFILES["NA"])
    sym = mkt["symbol"]
    cal = calibrate_tcpl_three_step(
        sku_code=sku_code,
        market=mkt["market"],
        refund_rate_pct=refund_rate_pct,
        under_attribution_rate_pct=under_attribution_rate_pct,
    )
    anchor_tcpl = round(float(tcpl_override), 2) if tcpl_override and tcpl_override > 0 else cal["steps"]["step2_platform_display_cpa_ceiling"]
    real_tcpl = cal["steps"]["step1_real_tcpl"]

    rules = [
        # Testing Pool (20%, [TEST])
        {
            "rule_id": "TEST_01_ZERO_CONV_KILL",
            "pool": "Testing (20%)",
            "name_filter": "Ad Name contains '[TEST]' AND does NOT contain '[HOLD]'",
            "schedule": "Continuous (每 30 分钟扫描)",
            "conditions": f"Lifetime Spend > {sym}{round(anchor_tcpl * 2.0, 2)} (2.0× TCPL) AND Purchases = 0",
            "action": "PAUSE_AD (自动关停零转化素材)",
            "risk_level": "L3_SAFE_AUTO",
        },
        {
            "rule_id": "TEST_02_HIGH_CPA_CULL",
            "pool": "Testing (20%)",
            "name_filter": "Ad Name contains '[TEST]' AND does NOT contain '[HOLD]'",
            "schedule": "Daily 01:00 (账户当地时间)",
            "conditions": (
                f"14d Spend > {sym}{round(anchor_tcpl * 3.0, 2)} (3.0× TCPL) "
                f"AND 14d CPA > {sym}{round(anchor_tcpl * 1.4, 2)} (1.4× TCPL) "
                f"AND 3d CPA > {sym}{round(anchor_tcpl * 1.3, 2)} (1.3× TCPL)"
            ),
            "action": "PAUSE_AD (淘汰高成本测新素材)",
            "risk_level": "L3_SAFE_AUTO",
        },
        {
            "rule_id": "TEST_03_WINNER_NOTIFY",
            "pool": "Testing (20%)",
            "name_filter": "Ad Name contains '[TEST]' AND does NOT contain '[HOLD]'",
            "schedule": "Daily 09:00",
            "conditions": f"7d Purchases >= 3 AND 7d CPA <= {sym}{anchor_tcpl} (1.0× TCPL)",
            "action": "SEND_NOTIFICATION_ONLY (仅发毕业潜力通知，严禁自动在原帖改预算)",
            "risk_level": "L1_NOTIFY_ONLY",
        },
        # Scaling Pool (80%, [SCALE])
        {
            "rule_id": "SCALE_01_LOSS_TRIM_20",
            "pool": "Scaling (80%)",
            "name_filter": "Campaign/AdSet contains '[SCALE]' AND does NOT contain '[HOLD]'",
            "schedule": "Daily 01:00 (严格每日仅触发一次)",
            "conditions": (
                f"3d Spend > {sym}{round(anchor_tcpl * 6.0, 2)} (6.0× TCPL) "
                f"AND 3d CPA > {sym}{round(anchor_tcpl * 1.15, 2)} (1.15× TCPL) "
                f"AND Yesterday CPA > {sym}{round(anchor_tcpl * 1.20, 2)} (1.20× TCPL)"
            ),
            "action": "DECREASE_DAILY_BUDGET_20_PCT (稳态降预算 -20%)",
            "risk_level": "L2_GUARDED_AUTO",
        },
        {
            "rule_id": "SCALE_02_DAILY_BREAKER",
            "pool": "Scaling (80%)",
            "name_filter": "Ad Set contains '[SCALE]' AND does NOT contain '[HOLD]'",
            "schedule": "Continuous (每 30 分钟熔断巡检)",
            "conditions": f"Today Spend > {sym}{round(anchor_tcpl * 2.5, 2)} (2.5× TCPL) AND Today Purchases = 0",
            "action": "PAUSE_ADSET + ALERT (单日零单熔断，4h 核查 L0 追踪)",
            "risk_level": "L2_CIRCUIT_BREAKER",
        },
        {
            "rule_id": "SCALE_03_STEP_UP_20",
            "pool": "Scaling (80%)",
            "name_filter": "Campaign/AdSet contains '[SCALE]' AND does NOT contain '[HOLD]'",
            "schedule": "Daily 01:30 (限 5 天冷却期，严禁 >= +30% 重置学习)",
            "conditions": (
                f"3d Purchases >= 5 "
                f"AND 3d CPA <= {sym}{round(anchor_tcpl * 0.85, 2)} (0.85× TCPL) "
                f"AND Yesterday CPA <= {sym}{round(anchor_tcpl * 0.90, 2)} (0.90× TCPL)"
            ),
            "action": "INCREASE_DAILY_BUDGET_20_PCT (安全阶梯放量 +20%)",
            "risk_level": "L2_GUARDED_AUTO",
        },
    ]

    return {
        "market": mkt,
        "sku_code": sku_code.upper(),
        "real_tcpl": real_tcpl,
        "platform_display_tcpl_anchor": anchor_tcpl,
        "under_attribution_rate_pct": under_attribution_rate_pct,
        "rules_count": len(rules),
        "rules": rules,
    }
