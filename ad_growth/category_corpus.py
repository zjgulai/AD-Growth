"""32 pure maternal competitor registry with regional domain and Exa/Monid/TikHub calibration."""
from __future__ import annotations

from typing import Any
from urllib.parse import urlparse

ZONE_ANCHORS = {
    "breast_pump": "breast pump",
    "nursing_bra": "nursing bra",
    "nursing_appliance": "bottle warmer",
}
ZONE_LABELS = {
    "breast_pump": "吸奶器主战场",
    "nursing_bra": "哺乳与吸奶内衣",
    "nursing_appliance": "温奶·洗消·保冷周边",
}
# #00 own-brand anchor is deliberately not counted among the 32 pure competitors.
MOMCOZY_ANCHOR = {
    "id": "00", "name": "Momcozy", "zone": "own_anchor",
    "domain": "momcozy.com",
    "domains": ("momcozy.com", "uk.momcozy.com", "de.momcozy.com"),
}
EU_TLDS = (".de", ".fr", ".co.uk", ".eu")
EU_PATH_PREFIXES = ("/uk", "/eu-de", "/eu", "/de", "/fr")


def _b(bid: str, name: str, zone: str, priority: str, markets: tuple[str, ...], domain: str,
       eu_domains: tuple[str, ...] = (), alias: str = "", anchor: str = "") -> dict[str, Any]:
    return {
        "id": bid, "name": name, "zone": zone, "priority": priority,
        "markets": markets, "domain": domain, "eu_domains": eu_domains,
        "search_alias": alias or name.lower(), "anchor": anchor or ZONE_ANCHORS[zone],
    }


# Source: 22：穿戴式与医院级吸奶器（#01–#16） / 32 core competitors (retired Bravado excluded).
COMPETITOR_BRANDS: list[dict[str, Any]] = [
    _b("01", "Eufy Baby", "breast_pump", "P0", ("NA", "EU"), "eufy.com", ("eufy.com", "eufy.com/uk", "eufy.com/eu-de"), alias="eufy"),
    _b("02", "Elvie", "breast_pump", "P0", ("NA", "EU"), "elvie.com", ("elvie.com",)),
    _b("03", "Medela", "breast_pump", "P0", ("NA", "EU"), "medela.com", ("medela.com", "medela.de", "medela.co.uk", "medela.fr")),
    _b("04", "Willow", "breast_pump", "P1", ("NA",), "onewillow.com"),
    _b("05", "Spectra Baby", "breast_pump", "P0", ("NA", "EU"), "spectrababyusa.com", ("spectrababyusa.com", "spectrababy.co.uk")),
    _b("06", "BabyBuddha", "breast_pump", "P0", ("NA",), "babybuddhaproducts.com"),
    _b("07", "Lansinoh", "breast_pump", "P1", ("NA", "EU"), "lansinoh.com", ("lansinoh.com", "lansinoh.de", "lansinoh.co.uk")),
    _b("08", "MomMed", "breast_pump", "P0", ("NA", "EU"), "mommed.com", ("mommed.com",)),
    _b("09", "Motif Medical", "breast_pump", "P1", ("NA",), "motifmedical.com"),
    _b("10", "Zomee", "breast_pump", "P1", ("NA",), "zomee.com"),
    _b("11", "Pumpables", "breast_pump", "P1", ("NA", "EU"), "pumpables.co", ("pumpables.co",)),
    _b("12", "Legendairy Milk", "breast_pump", "P1", ("NA",), "legendairymilk.com"),
    _b("13", "Perifit", "breast_pump", "P0", ("EU", "NA"), "perifit.co", ("perifit.co", "eu.perifit.co", "uk.perifit.co")),
    _b("14", "Lola&Lykke", "breast_pump", "P1", ("EU",), "lolalykke.com", ("lolalykke.com",)),
    _b("15", "Fraupow", "breast_pump", "P2", ("EU",), "fraupow.com", ("fraupow.com",)),
    _b("16", "Ardo Medical", "breast_pump", "P1", ("EU", "NA"), "ardomedical.com", ("ardomedical.com", "ardomedical.de", "ardomedical.co.uk")),
    _b("17", "Kindred Bravely", "nursing_bra", "P0", ("NA",), "kindredbravely.com"),
    _b("18", "Bodily", "nursing_bra", "P0", ("NA",), "itsbodily.com"),
    _b("19", "Cake Maternity", "nursing_bra", "P1", ("NA", "EU"), "cakematernity.com", ("cakematernity.com", "uk.cakematernity.com", "eu.cakematernity.com")),
    _b("20", "Knix", "nursing_bra", "P1", ("NA",), "knix.com"),
    _b("21", "Larken", "nursing_bra", "P1", ("NA",), "shoplarken.com"),
    _b("22", "Davin & Adley", "nursing_bra", "P2", ("NA",), "davinandadley.com"),
    _b("23", "Simple Wishes", "nursing_bra", "P2", ("NA",), "simplewishes.com"),
    _b("24", "Seraphine", "nursing_bra", "P1", ("EU", "NA"), "seraphine.com", ("seraphine.com",)),
    _b("25", "Baby Brezza", "nursing_appliance", "P0", ("NA", "EU"), "babybrezza.com", ("babybrezza.com", "babybrezza.eu", "babybrezza.co.uk", "babybrezza.de"), anchor="bottle washer"),
    _b("26", "Papablic", "nursing_appliance", "P0", ("NA",), "papablic.com", anchor="bottle washer"),
    _b("27", "Grownsy", "nursing_appliance", "P0", ("NA", "EU"), "grownsy.com", ("grownsy.com",), anchor="bottle washer"),
    _b("28", "Ceres Chill", "nursing_appliance", "P1", ("NA",), "cereschill.com", anchor="breast milk cooler"),
    _b("29", "Philips Avent", "nursing_appliance", "P0", ("NA", "EU"), "philips.com", ("philips.com", "usa.philips.com", "philips.co.uk", "philips.de"), alias="philips avent", anchor="bottle warmer"),
    _b("30", "Tommee Tippee", "nursing_appliance", "P0", ("EU", "NA"), "tommeetippee.com", ("tommeetippee.com",), anchor="bottle warmer"),
    _b("31", "Dr. Brown's", "nursing_appliance", "P1", ("NA", "EU"), "drbrownsbaby.com", ("drbrownsbaby.com", "drbrowns.co.uk"), alias="dr browns", anchor="bottle sterilizer"),
    _b("32", "Babymoov", "nursing_appliance", "P1", ("EU", "NA"), "babymoov.com", ("babymoov.com", "babymoov.fr", "babymoov.de", "babymoov.co.uk", "babymoov.us"), anchor="bottle warmer"),
]
BRANDS: list[str] = [b["name"] for b in COMPETITOR_BRANDS]


def get_brand(brand: str | dict[str, Any]) -> dict[str, Any]:
    if isinstance(brand, dict):
        return brand
    key = str(brand or "").strip().lower().lstrip("#")
    for entry in COMPETITOR_BRANDS:
        if key in {entry["id"], entry["name"].lower(), entry["search_alias"].lower(), entry["domain"].lower()}:
            return entry
    raise ValueError(f"unknown competitor brand: {brand}")


def build_search_query(brand: str | dict[str, Any], market: str = "NA") -> str:
    """Rule 1: never search bare brand names for cross-category brands; always append an anchor."""
    _ = market
    entry = get_brand(brand)
    return f"{entry['search_alias']} {entry['anchor']}".lower()


def live_search_terms(market: str = "NA") -> list[str]:
    m = market.upper()
    return [build_search_query(b, m) for b in COMPETITOR_BRANDS if m in b["markets"]]


def _normalize_url(url: str) -> tuple[str, str]:
    parsed = urlparse(url if "://" in url else f"https://{url}")
    host = (parsed.hostname or "").lower().strip(".")
    path = (parsed.path or "/").lower().rstrip("/") or "/"
    return host, path


def _cluster_matches(host: str, path: str, cluster: str) -> bool:
    c = cluster.lower().strip().rstrip("/")
    if "/" in c:
        c_host, c_path = c.split("/", 1)
        if host != c_host and not host.endswith("." + c_host):
            return False
        prefix = "/" + c_path
        return path == prefix or path.startswith(prefix + "/")
    return host == c or host.endswith("." + c)


def _is_eu_local_cluster(host: str, primary_domain: str) -> bool:
    base = primary_domain.lower().split(".")[0]
    candidates = {f"{base}{tld}" for tld in EU_TLDS} | {f"eu.{primary_domain.lower()}", f"uk.{primary_domain.lower()}"}
    return any(host == c or host.endswith("." + c) for c in candidates)


def validate_regional_lp_url(brand: str | dict[str, Any], url: str, market: str = "NA") -> bool:
    """Rule 2: validate landing-page domain/path against the workspace's regional whitelist."""
    m = market.upper()
    if m not in {"NA", "EU"}:
        raise ValueError(f"unsupported market: {market}")
    try:
        entry = get_brand(brand)
    except ValueError:
        return False
    if not url or m not in entry["markets"]:
        return False
    host, path = _normalize_url(url)
    if m == "NA":
        if path.startswith(EU_PATH_PREFIXES) or host.endswith(EU_TLDS):
            return False
        return _cluster_matches(host, path, entry["domain"])
    clusters = entry["eu_domains"] or (entry["domain"],)
    return any(_cluster_matches(host, path, c) for c in clusters) or _is_eu_local_cluster(host, entry["domain"])


def exa_include_domains() -> list[str]:
    """Rule 3 forward mode: only the 32 competitor-owned domains."""
    return sorted({b["domain"] for b in COMPETITOR_BRANDS})


def exa_exclude_domains() -> list[str]:
    """Rule 3 reverse mode: drop all brand-owned sites plus Momcozy to keep third-party editorial."""
    return sorted(set(exa_include_domains()) | {MOMCOZY_ANCHOR["domain"]})


def exa_domain_filter(mode: str = "brand_sites") -> dict[str, list[str]]:
    normalized = str(mode or "").strip().lower()
    if normalized in {"brand_sites", "forward", "landing_page", "competitor_owned"}:
        return {"includeDomains": exa_include_domains()}
    if normalized in {"third_party", "reverse", "affiliate", "editorial"}:
        return {"excludeDomains": exa_exclude_domains()}
    raise ValueError(f"unsupported Exa domain filter mode: {mode}")


def _preferred_lp_host(entry: dict[str, Any], market: str) -> str:
    if market != "EU" or not entry["eu_domains"]:
        return entry["domain"]
    for domain in entry["eu_domains"]:
        if "/" in domain or domain.startswith(("eu.", "uk.")) or domain.endswith(EU_TLDS):
            return domain
    return entry["eu_domains"][0]


def generate_mock_ad_data(brand: str | dict[str, Any], count: int = 20, market: str = "NA") -> list[dict[str, Any]]:
    """Generates mock ad data with category, priority and regional landing-page domains."""
    entry = get_brand(brand)
    m = market.upper()
    lp_host = _preferred_lp_host(entry, m)
    return [
        {
            "ad_id": f"{entry['id']}-{m}-{i:03d}",
            "brand": entry["name"],
            "zone": entry["zone"],
            "priority": entry["priority"],
            "market": m,
            "days_active": 10 + (i * 5) % 100,
            "headline": f"Experience the {entry['name']} {entry['anchor']} #{i}",
            "body": "Soft silicone, hospital-strength suction.",
            "cta": "Shop Now",
            "lp_url": f"https://{lp_host}/pump",
            "is_evergreen": (i % 5 == 0),
        }
        for i in range(count)
    ]
