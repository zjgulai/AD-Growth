"""Competitor affiliate landscape classification, signal detection and Momcozy poaching economics."""
from __future__ import annotations

import csv, io, math, re
from datetime import datetime, timezone
from typing import Any

from ad_growth.redirect_uncloaker import is_amazon_retail_host, registrable_domain, scan_affiliate_fingerprint_chain, static_unwrap_url
from ad_growth.compliance_gate import BLOCKED_VETO, audit_creative_compliance
from ad_growth.runtime_config import runtime_config

EDITORIAL_DOMAINS = {"babylist.com", "forbes.com", "nytimes.com", "wirecutter.com", "parents.com", "healthline.com", "babygearlab.com"}
DEAL_DOMAINS = {"slickdeals.net", "retailmenot.com", "couponbirds.com", "simplycodes.com", "wethrift.com", "joinhoney.com", "honey.com"}
CHANNEL_TYPES = {"EDITORIAL_AUTHORITY", "NICHE_CREATOR_IBCLC", "PAID_SEARCH_COMPARISON_ARB", "DEAL_COUPON_VELOCITY", "UNKNOWN_REVIEW"}
HIGH_VALUE_THRESHOLDS = {"EDITORIAL_AUTHORITY": 50000.0, "NICHE_CREATOR_IBCLC": 20000.0, "PAID_SEARCH_COMPARISON_ARB": 10000.0, "DEAL_COUPON_VELOCITY": 10000.0}
COMPETITORS = ("Eufy", "Elvie", "Medela", "Spectra", "Willow", "BabyBuddha")
MAX_CSV_ROWS = 5000


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _float(value: Any, default: float = 0.0) -> float:
    try:
        number = float(value or default)
    except (TypeError, ValueError):
        return default
    return number if math.isfinite(number) else default


def _int(value: Any, default: int = 0) -> int:
    try:
        number = float(value or default)
        return int(number) if math.isfinite(number) else default
    except (TypeError, ValueError, OverflowError):
        return default


def _finite_nonnegative(name: str, value: Any, *, maximum: float | None = None) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite number >= 0")
    try:
        number = float(value or 0.0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite number >= 0") from exc
    if not math.isfinite(number) or number < 0.0 or (maximum is not None and number > maximum):
        raise ValueError(f"{name} must be a finite number between 0 and {maximum:g}" if maximum is not None else f"{name} must be a finite number >= 0")
    return number


def _finite_nonnegative_int(name: str, value: Any) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{name} must be a finite integer >= 0")
    try:
        number = float(value or 0.0)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be a finite integer >= 0") from exc
    if not math.isfinite(number) or number < 0.0 or not number.is_integer():
        raise ValueError(f"{name} must be a finite integer >= 0")
    return int(number)


def parse_optional_bool(value: Any) -> bool | None:
    text = str(value or "").strip().lower()
    if text in {"1", "true", "yes"}:
        return True
    if text in {"0", "false", "no"}:
        return False
    return None


def classify_affiliate_channel(row: dict[str, Any]) -> str:
    """Classify one affiliate touchpoint conservatively, with explicit CSV type taking precedence."""
    explicit = str(row.get("channel_type") or "").strip().upper().replace("-", "_").replace(" ", "_")
    if explicit in CHANNEL_TYPES:
        return explicit
    domain = registrable_domain(str(row.get("publisher_domain_or_channel") or row.get("publisher_domain") or row.get("domain") or ""))
    text = (str(row.get("publisher_name") or "") + " " + str(row.get("notes") or "")).lower()
    if domain in EDITORIAL_DOMAINS or domain == "wirecutter.com" or domain.endswith(".wirecutter.com"):
        return "EDITORIAL_AUTHORITY"
    if domain in {"youtube.com", "youtu.be"} or "ibclc" in text or "lactation consultant" in text:
        return "NICHE_CREATOR_IBCLC"
    if domain in DEAL_DOMAINS or "honey" in domain:
        return "DEAL_COUPON_VELOCITY"
    joined = domain.replace("_", "-")
    if any(token in joined for token in ("top5", "top-5", "best-", "review", "compare", "versus", "buyers-guide")):
        return "PAID_SEARCH_COMPARISON_ARB"
    return "UNKNOWN_REVIEW"


def normalize_touchpoint(row: dict[str, Any]) -> dict[str, Any]:
    outbound = str(row.get("outbound_aff_url") or row.get("affiliate_url") or row.get("url") or "")
    fp = scan_affiliate_fingerprint_chain([outbound] + static_unwrap_url(outbound))
    raw_competitor = str(row.get("competitor") or "").strip()
    canonical_competitor = next((name for name in COMPETITORS if name.lower() == raw_competitor.lower()), raw_competitor or "UNKNOWN")
    row_market = str(row.get("market") or "").strip().upper()
    if row_market not in {"NA", "US", "CA", "EU", "DE", "GB", "FR"}:
        raise ValueError("touchpoint market must be one of NA, US, CA, EU, DE, GB or FR")
    return {
        "competitor": canonical_competitor, "market": row_market,
        "publisher_name": str(row.get("publisher_name") or "").strip(),
        "publisher_domain_or_channel": str(row.get("publisher_domain_or_channel") or "").strip(),
        "channel_type": classify_affiliate_channel(row), "outbound_aff_url": outbound,
        "content_url": str(row.get("content_url") or ""), "monthly_traffic_or_views": _float(row.get("monthly_traffic_or_views")),
        "comp_comm_pct": _float(row.get("comp_comm_pct") if str(row.get("comp_comm_pct") or "").strip() else row.get("est_commission_pct")),
        "discount_pct": _float(row.get("discount_pct")), "promo_code": str(row.get("promo_code") or ""),
        "detected_network": str(row.get("detected_network") or ""), "destination_type": str(row.get("destination_type") or ""),
        "cookie_days": _int(row.get("cookie_days")), "rank_position_in_article": _int(row.get("rank_position_in_article")),
        "momcozy_present": parse_optional_bool(row.get("momcozy_present")), "momcozy_rank": _int(row.get("momcozy_rank")), "fingerprint": fp,
    }


def _verified_momcozy_gap(row: dict[str, Any], *, margin: int = 0) -> bool:
    present = row.get("momcozy_present")
    rank = int(row.get("rank_position_in_article") or 0)
    momcozy_rank = int(row.get("momcozy_rank") or 0)
    if present is False:
        return True
    if present is not True or momcozy_rank <= 0 or rank <= 0:
        return False
    return momcozy_rank > rank + margin


def _is_amazon_attribution(row: dict[str, Any]) -> bool:
    network = row["fingerprint"].get("network")
    outbound = row.get("outbound_aff_url") or ""
    chain = [outbound] + static_unwrap_url(outbound)
    return network in {"Amazon Associates", "Levanta"} or any(is_amazon_retail_host(url) for url in chain)


def _signal(signal_type: str, competitor: str, evidence: dict[str, Any]) -> dict[str, Any]:
    return {"signal_type": signal_type, "competitor": competitor, "evidence": evidence}


def detect_strategic_signals(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    signals: list[dict[str, Any]] = []
    by_comp: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_comp.setdefault(row["competitor"], []).append(row)
    for competitor, items in sorted(by_comp.items()):
        aff = [r for r in items if r["fingerprint"].get("is_affiliate")]
        amazon = [r for r in aff if _is_amazon_attribution(r)]
        if aff and len(amazon) / len(aff) >= 0.40:
            signals.append(_signal("AMAZON_OFFSITE_A10_BLITZ", competitor, {"amazon_attributed": len(amazon), "affiliate_total": len(aff), "networks": sorted({r["fingerprint"].get("network", "") for r in amazon})}))
        locked = [r for r in items if r["comp_comm_pct"] >= 15.0 or r["discount_pct"] >= 20.0]
        if locked:
            signals.append(_signal("HIGH_COMMISSION_CREATOR_LOCK", competitor, {"count": len(locked), "max_commission_pct": max(r["comp_comm_pct"] for r in locked), "max_discount_pct": max(r["discount_pct"] for r in locked)}))
        gaps = [r for r in items if r["channel_type"] == "EDITORIAL_AUTHORITY" and r["monthly_traffic_or_views"] >= 50000.0 and 0 < r["rank_position_in_article"] <= 3 and _verified_momcozy_gap(r, margin=2)]
        if gaps:
            signals.append(_signal("EDITORIAL_AUTHORITY_GAP", competitor, {"count": len(gaps), "publishers": sorted({r["publisher_name"] or r["publisher_domain_or_channel"] for r in gaps})}))
        dumps = [r for r in items if r["channel_type"] == "DEAL_COUPON_VELOCITY" and r["discount_pct"] >= 25.0]
        if dumps:
            signals.append(_signal("DEAL_SITE_INVENTORY_DUMP", competitor, {"count": len(dumps), "max_discount_pct": max(r["discount_pct"] for r in dumps)}))
    return signals


def _poach_market(row_market: Any, fallback: str) -> str:
    text = str(row_market or fallback or "NA").strip().upper()
    if text not in {"NA", "US", "CA", "EU", "DE", "GB", "FR"}:
        raise ValueError("touchpoint market must be one of NA, US, CA, EU, DE, GB or FR")
    return "NA" if text in {"NA", "US", "CA"} else "EU"


def build_poaching_watchlist(rows: list[dict[str, Any]], *, market: str = "NA") -> list[dict[str, Any]]:
    """Select high-value Momcozy-gap affiliate targets and attach margin-safe counter-offer summaries."""
    aggregate_market = (market or "NA").upper()
    if aggregate_market not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    watchlist: list[dict[str, Any]] = []
    for row in rows:
        channel = row["channel_type"]
        threshold = HIGH_VALUE_THRESHOLDS.get(channel)
        if threshold is None or row["monthly_traffic_or_views"] < threshold:
            continue
        rank = row["rank_position_in_article"]
        if not _verified_momcozy_gap(row):
            continue
        plan = plan_momcozy_affiliate_poaching_counter_offer(
            competitor=row["competitor"], publisher_name=row["publisher_name"],
            publisher_domain_or_channel=row["publisher_domain_or_channel"], channel_type=channel,
            market=_poach_market(row.get("market"), aggregate_market), monthly_traffic_or_views=row["monthly_traffic_or_views"],
            comp_comm_pct=row["comp_comm_pct"], discount_pct=row["discount_pct"], promo_code=row["promo_code"],
            rank_position_in_article=rank, momcozy_present=row["momcozy_present"], momcozy_rank=row["momcozy_rank"],
        )
        watchlist.append({
            "publisher_name": row["publisher_name"], "publisher_domain_or_channel": row["publisher_domain_or_channel"],
            "channel_type": channel, "competitor": row["competitor"], "monthly_traffic_or_views": row["monthly_traffic_or_views"],
            "rank_position_in_article": rank, "momcozy_present": row["momcozy_present"], "momcozy_rank": row["momcozy_rank"],
            "selected_sku": plan["selected_sku"], "max_safe_commission_pct": plan["finance"]["max_safe_commission_pct"],
            "strategy": plan["strategy"], "poach_plan": plan,
        })
    return sorted(watchlist, key=lambda item: item["monthly_traffic_or_views"], reverse=True)


def analyze_competitor_touchpoints(input_rows: list[dict[str, Any]], *, market: str = "NA", data_source_mode: str = "uploaded_csv", source_filename: str = "") -> dict[str, Any]:
    rows = [normalize_touchpoint(row) for row in input_rows]
    competitors: dict[str, dict[str, Any]] = {}
    for row in rows:
        comp = competitors.setdefault(row["competitor"], {"competitor": row["competitor"], "touchpoints": 0, "channel_distribution": {}, "networks": {}, "affiliate_links_total": 0, "amazon_attributed_affiliate_links": 0, "amazon_attribution_share_pct": 0.0, "max_commission_pct": 0.0, "max_discount_pct": 0.0})
        comp["touchpoints"] += 1
        comp["channel_distribution"][row["channel_type"]] = comp["channel_distribution"].get(row["channel_type"], 0) + 1
        network = row["fingerprint"].get("network") or "unattributed"
        comp["networks"][network] = comp["networks"].get(network, 0) + 1
        if row["fingerprint"].get("is_affiliate"):
            comp["affiliate_links_total"] += 1
            if _is_amazon_attribution(row):
                comp["amazon_attributed_affiliate_links"] += 1
        comp["max_commission_pct"] = max(comp["max_commission_pct"], row["comp_comm_pct"])
        comp["max_discount_pct"] = max(comp["max_discount_pct"], row["discount_pct"])
    for comp in competitors.values():
        total = comp["affiliate_links_total"]
        comp["amazon_attribution_share_pct"] = round(comp["amazon_attributed_affiliate_links"] / total * 100.0, 2) if total else 0.0
    signals = detect_strategic_signals(rows)
    return {
        "status": "OK", "data_source_mode": data_source_mode, "source_filename": source_filename,
        "market": market.upper(), "touchpoints": rows, "competitors": competitors, "signals": signals,
        "watchlist": build_poaching_watchlist(rows, market=market), "scan_errors": [], "cost_receipt": {"estimated_cost_usd": 0.0, "actual_cost_usd": 0.0, "calls": 0},
        "waterfall_trace": [], "cache_hit": False, "normalization_warnings": [], "generated_at": _now_iso(),
    }


def parse_competitor_aff_csv(csv_text: str) -> tuple[list[dict[str, Any]], list[str]]:
    warnings: list[str] = []
    reader = csv.DictReader(io.StringIO(csv_text or ""))
    rows: list[dict[str, Any]] = []
    for index, row in enumerate(reader, start=1):
        if index > MAX_CSV_ROWS:
            warnings.append(f"row_limit_truncated_at_{MAX_CSV_ROWS}")
            break
        clean = {str(k or "").strip(): str(v or "").strip() for k, v in row.items() if k is not None}
        raw_bool = str(clean.get("momcozy_present") or "").strip().lower()
        if raw_bool and raw_bool not in {"true", "false", "1", "0", "yes", "no"}:
            warnings.append(f"row_{index}_momcozy_present_invalid_boolean_blanked")
            clean["momcozy_present"] = ""
        for numeric_field in ("monthly_traffic_or_views", "comp_comm_pct", "est_commission_pct", "discount_pct", "cookie_days", "rank_position_in_article", "momcozy_rank"):
            raw_numeric = str(clean.get(numeric_field) or "").strip()
            if not raw_numeric:
                continue
            try:
                numeric_value = float(raw_numeric)
            except ValueError:
                numeric_value = math.nan
            if not math.isfinite(numeric_value) or numeric_value < 0.0:
                warnings.append(f"row_{index}_{numeric_field}_numeric_invalid_blanked")
                clean[numeric_field] = ""
        rows.append(clean)
    return rows, warnings


def _sku_route(competitor: str) -> tuple[str, str, str]:
    text = (competitor or "").strip().lower()
    if "eufy" in text:
        return "M9", "M5", "Eufy wearable comparison"
    if "elvie" in text or "willow" in text:
        return "AIR_1", "M5", "premium discreet wearable comparison"
    if "spectra" in text or "medela" in text:
        return "V2", "M9", "clinical strength comparison"
    return "S12_PRO", "M5", "value alternative comparison"


def _compliance_market(market: str) -> str:
    return "NA" if (market or "NA").upper() in {"NA", "US", "CA"} else "EU"


def plan_momcozy_affiliate_poaching_counter_offer(
    competitor: str = "Eufy",
    publisher_name: str = "",
    publisher_domain_or_channel: str = "",
    channel_type: str = "EDITORIAL_AUTHORITY",
    market: str = "NA",
    monthly_traffic_or_views: float = 0,
    comp_comm_pct: float = 0.0,
    discount_pct: float = 0.0,
    promo_code: str = "",
    rank_position_in_article: int = 0,
    momcozy_present: bool | None = False,
    momcozy_rank: int = 0,
    planned_fan_discount_pct: float = 10.0,
) -> dict[str, Any]:
    """Build a closed-world, margin-floored counter-offer plan for one affiliate poaching target."""
    channel_type = str(channel_type or "").strip().upper().replace("-", "_").replace(" ", "_")
    if channel_type not in CHANNEL_TYPES:
        raise ValueError("channel_type must be one of EDITORIAL_AUTHORITY, NICHE_CREATOR_IBCLC, PAID_SEARCH_COMPARISON_ARB, DEAL_COUPON_VELOCITY or UNKNOWN_REVIEW")
    monthly_traffic_or_views = _finite_nonnegative("monthly_traffic_or_views", monthly_traffic_or_views)
    comp_comm_pct = _finite_nonnegative("comp_comm_pct", comp_comm_pct, maximum=100.0)
    discount_pct = _finite_nonnegative("discount_pct", discount_pct, maximum=100.0)
    planned_fan_discount_pct = _finite_nonnegative("planned_fan_discount_pct", planned_fan_discount_pct, maximum=100.0)
    rank_position_in_article = _finite_nonnegative_int("rank_position_in_article", rank_position_in_article)
    momcozy_rank = _finite_nonnegative_int("momcozy_rank", momcozy_rank)
    primary, fallback, route_reason = _sku_route(competitor)
    skus = runtime_config.get_skus()
    primary_sku = skus.get(primary, skus["M9"])
    fallback_sku = skus.get(fallback, skus["M5"])
    primary_inventory = float(primary_sku.get("inventory_rate_pct", 0.0))
    rerouted = primary_inventory < 90.0
    selected = fallback_sku if rerouted else primary_sku
    inventory = {
        "primary_inventory_rate_pct": primary_inventory, "selected_inventory_rate_pct": float(selected.get("inventory_rate_pct", 0.0)),
        "inventory_rerouted": rerouted, "reroute_reason": f"{primary} inventory_rate_pct {primary_inventory:.1f}% < 90%; rerouted to {fallback}" if rerouted else "",
    }

    base_gm = float(selected.get("base_gross_margin_pct", 0.0))
    market_upper = (market or "NA").upper()
    if market_upper not in {"NA", "EU"}:
        raise ValueError("market must be NA or EU")
    eu_vat = market_upper == "EU"
    vat_stripped_exact = (1.0 - 1.19 * (1.0 - base_gm / 100.0)) * 100.0 if eu_vat else base_gm
    vat_stripped = round(vat_stripped_exact, 2)
    refund_rate = 6.5
    effective_exact = vat_stripped_exact - refund_rate
    effective = round(effective_exact, 2)
    fan_discount = max(0.0, float(planned_fan_discount_pct or 0.0))
    raw_capacity_exact = effective_exact - 20.0 - fan_discount * 0.6
    raw_capacity = round(raw_capacity_exact, 2)
    margin_floor = raw_capacity_exact >= 5.0 - 1e-9
    max_safe = round(raw_capacity_exact, 2) if margin_floor else 0.0
    outbid = margin_floor and raw_capacity_exact >= float(comp_comm_pct or 0.0) + 2.0 - 1e-9
    strategy = "POACH_FEASIBLE_OUTBID" if outbid else "POACH_BY_HIGHER_AOV_AND_CONVERSION"
    finance = {
        "base_gross_margin_pct": base_gm, "eu_vat_stripping_applied": eu_vat, "vat_stripped_gm_pct": vat_stripped,
        "refund_rate_pct": refund_rate, "effective_gm_pct": effective, "required_net_contribution_pct": 20.0,
        "planned_fan_discount_pct": fan_discount, "raw_capacity_pct": raw_capacity,
        "margin_floor_passed": margin_floor, "max_safe_commission_pct": max_safe, "comp_comm_pct": float(comp_comm_pct or 0.0),
    }

    comp_market = _compliance_market(market)
    disclosure = "#ad #MomcozyPartner" if comp_market == "NA" else "#ad · localized ad disclosure required"
    commission_line = (f"Commission headroom is {max_safe:.2f}%, so Momcozy can offer a compliant above-market rate." if outbid else
        "Do not compete on commission alone; lead with higher-AOV bundles, conversion support, seeding and tiered incentives.")
    bd_brief_en = (
        f"{disclosure}\n"
        f"Publisher target: {publisher_name or publisher_domain_or_channel or 'priority affiliate publisher'}.\n"
        f"Momcozy {selected['sku_code']} counter-offer: {commission_line}\n"
        "Use verified comfort, portability and practical product facts only; no medical promises, no competitor disparagement, no unsupported performance claims."
    )
    bd_brief_zh = (
        f"披露要求：{disclosure}\n"
        f"目标触点：{publisher_name or publisher_domain_or_channel or '优先联盟触点'}；迎战 SKU：{selected['sku_code']}。\n"
        f"佣金策略：{'可安全高出竞对佣金。' if outbid else '不以佣金率对攻，优先用高客单组合包、转化素材、寄样与阶梯激励挖角。'}\n"
        "只使用 TrustBrief 已核验事实；禁止医疗承诺、竞对贬损和未经证实参数。"
    )
    compliance = audit_creative_compliance(
        bd_brief_en + "\n" + bd_brief_zh,
        market=comp_market, sku_code=selected["sku_code"], asset_type="creator_outreach_brief",
        is_creator_ugc=True, infant_on_camera=False,
    )
    compliance_blocked = compliance["verdict"] == BLOCKED_VETO
    block_reason = ""
    if compliance_blocked:
        bd_brief_en = bd_brief_zh = ""
        block_reason = "P0 compliance veto in " + ", ".join(compliance.get("blocking_gates") or []) + "; BD brief removed and copying disabled"
    return {
        "status": "BLOCKED_COMPLIANCE_VETO" if compliance_blocked else "OK", "competitor": competitor, "publisher_name": publisher_name,
        "publisher_domain_or_channel": publisher_domain_or_channel, "channel_type": channel_type, "market": market_upper,
        "monthly_traffic_or_views": float(monthly_traffic_or_views or 0.0), "route_reason": route_reason, "primary_sku": primary,
        "fallback_sku": fallback, "selected_sku": selected["sku_code"], "inventory": inventory, "finance": finance,
        "strategy": strategy, "bd_brief_en": bd_brief_en, "bd_brief_zh": bd_brief_zh,
        "compliance_gate": compliance, "compliance_block_reason": block_reason, "generated_at": _now_iso(),
    }
