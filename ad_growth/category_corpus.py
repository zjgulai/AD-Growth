"""Derived compatibility views and explicitly synthetic category examples."""
from __future__ import annotations

from typing import Any

from ad_growth.category_queries import LOCALES, is_authorized_brand_landing_domain, regional_clusters
from ad_growth.category_registry import (
    COMPETITOR_REGISTRY, MOMCOZY_ANCHOR as OWN_ANCHOR, ZONE_ANCHORS,
    ZONE_BY_BATTLEGROUND, ZONE_LABELS,
)

DATA_SOURCE_MODE = "synthetic_corpus"
MOMCOZY_ANCHOR = {
    **OWN_ANCHOR, "id": "00", "name": OWN_ANCHOR["brand_name"], "zone": "own_anchor",
    "domain": OWN_ANCHOR["primary_domain"],
    "domains": (OWN_ANCHOR["primary_domain"], *OWN_ANCHOR["eu_domains"]),
}


def _view(entry: dict[str, Any]) -> dict[str, Any]:
    zone = ZONE_BY_BATTLEGROUND[entry["battleground"]]
    anchor = ZONE_ANCHORS[zone]
    if zone == "nursing_appliance":
        anchor = next((phrase for phrase in ("bottle washer", "breastmilk chiller", "bottle sterilizer")
                       if phrase in entry["search_anchor"]), anchor)
    return {
        **entry, "id": f"{entry['rank']:02d}", "name": entry["brand_name"], "zone": zone,
        "priority": entry["threat_tier"], "domain": entry["primary_domain"],
        "markets": tuple(entry["markets"].split("+")), "anchor": anchor,
        "search_alias": entry["brand_name"].lower(),
    }


def competitor_brands() -> list[dict[str, Any]]:
    return [_view(entry) for entry in sorted(COMPETITOR_REGISTRY.values(), key=lambda entry: entry["rank"])]


# Existing imports remain supported; metadata itself is authored only in category_registry.
COMPETITOR_BRANDS = competitor_brands()
BRANDS = [entry["name"] for entry in COMPETITOR_BRANDS]


def get_brand(brand: str | dict[str, Any]) -> dict[str, Any]:
    raw = (brand.get("brand_id") or brand.get("id") or brand.get("name")) if isinstance(brand, dict) else brand
    if not isinstance(raw, str) or not raw.strip() or len(raw) > 120:
        raise ValueError("unknown competitor brand")
    key = raw.strip().lower().lstrip("#")
    for entry in competitor_brands():
        if key in {entry["id"], entry["brand_id"], entry["name"].lower(), entry["domain"].lower()}:
            return entry
    raise ValueError("unknown competitor brand")


def build_search_query(brand: str | dict[str, Any], market: str = "NA") -> str:
    if market not in {"NA", "EU"}:
        raise ValueError("unsupported market")
    entry = get_brand(brand)
    query = entry["search_anchor"].lower()
    return query if entry["anchor"] in query else f"{query} {entry['anchor']}"


def live_search_terms(market: str = "NA") -> list[str]:
    if market not in {"NA", "EU"}:
        raise ValueError("unsupported market")
    return [build_search_query(entry, market) for entry in competitor_brands() if market in entry["markets"]]


def validate_regional_lp_url(brand: str | dict[str, Any], url: str, market: str = "NA", locale: str | None = None) -> bool:
    if market not in {"NA", "EU"}:
        raise ValueError("unsupported market")
    try:
        entry = get_brand(brand)
    except ValueError:
        return False
    locales = (locale,) if locale else (("US",) if market == "NA" else ("UK", "DE", "FR"))
    return any((loc == "US") == (market == "NA") and is_authorized_brand_landing_domain(url, entry["brand_id"], loc) for loc in locales)


def exa_include_domains() -> list[str]:
    return sorted(entry["primary_domain"] for entry in COMPETITOR_REGISTRY.values())


def exa_exclude_domains() -> list[str]:
    return sorted(set(exa_include_domains()) | {OWN_ANCHOR["primary_domain"]})


def exa_domain_filter(mode: str = "brand_sites") -> dict[str, list[str]]:
    if mode in {"brand_sites", "forward", "landing_page", "competitor_owned"}:
        return {"includeDomains": exa_include_domains()}
    if mode in {"third_party", "reverse", "affiliate", "editorial"}:
        return {"excludeDomains": exa_exclude_domains()}
    raise ValueError("unsupported Exa domain filter mode")


EXAMPLE_BENEFITS = {
    "breast_pump": ("穿戴贴合", "清洗步骤说明", "办公便携场景", "噪声参数核对"),
    "nursing_bra": ("无钢圈支撑", "尺码适配说明", "亲肤面料", "哺乳开合演示"),
    "nursing_appliance": ("清洗流程说明", "温控使用步骤", "外出保冷场景", "奶瓶兼容性核对"),
}


def generate_mock_ad_data(brand: str | dict[str, Any], count: int = 20, market: str = "NA", locale: str | None = None) -> list[dict[str, Any]]:
    if type(count) is not int or not 1 <= count <= 640:
        raise ValueError("count must be between 1 and 640")
    locale = locale or ("US" if market == "NA" else "UK")
    if market not in {"NA", "EU"} or locale not in LOCALES or (locale == "US") != (market == "NA"):
        raise ValueError("locale and market conflict")
    entry = get_brand(brand)
    clusters = regional_clusters(entry["brand_id"], locale)
    # A missing localized site stays visible as invalid; no guessed hostname or fetched page.
    host = (clusters or (entry["domain"],))[0]
    terms = LOCALES[locale][entry["battleground"]]
    benefits = EXAMPLE_BENEFITS[entry["zone"]]
    return [{
        "ad_id": f"{entry['id']}-{locale}-{i:03d}", "brand": entry["name"],
        "zone": entry["zone"], "priority": entry["priority"], "market": market, "locale": locale,
        "days_active": 10 + (i * 5) % 100, "is_evergreen": 10 + (i * 5) % 100 >= 45,
        "headline": f"示例：{entry['name']} · {terms[i % len(terms)]}",
        "body": f"示例：{benefits[i % len(benefits)]}；需真实素材验证",
        "cta": "示例：查看产品说明", "lp_url": f"https://{host}",
        "data_source_mode": DATA_SOURCE_MODE,
    } for i in range(count)]
