"""Four-language query compiler and registered regional landing-page authorization."""
from __future__ import annotations

from typing import Any
from urllib.parse import unquote, urlsplit

from ad_growth.category_registry import COMPETITOR_REGISTRY

LOCALES = {
    "US": {
        "PUMP_CORE": ("wearable breast pump hands free", "insurance covered breast pump", "hospital grade portable breast pump"),
        "INTIMATE_BRA": ("hands free pumping and nursing bra", "seamless jelly strip wireless maternity nursing bra"),
        "FEEDING_GEAR": ("countertop baby bottle washer sterilizer dryer", "portable wireless breast milk bottle warmer travel", "breastmilk chiller cooler travel"),
        "BABY_MONITOR": ("split screen video baby monitor no wifi subscription", "dual mode 5 inch baby monitor camera long battery"),
        "CUSTOM_CATEGORY": ("ergonomic maternal baby gear", "portable family care routine"),
    },
    "UK": {
        "PUMP_CORE": ("hands free wearable breast pump UK", "quiet discreet electric breast pump midwife"),
        "INTIMATE_BRA": ("hands free pumping bra seamless nursing bra UK", "maternity sleep nursing bra"),
        "FEEDING_GEAR": ("portable baby bottle warmer travel UK", "baby bottle washer steam steriliser dryer"),
        "BABY_MONITOR": ("video baby monitor split screen UK no subscription", "dual mode baby camera monitor"),
        "CUSTOM_CATEGORY": ("maternal baby care essentials UK", "portable nursery gear"),
    },
    "DE": {
        "PUMP_CORE": ("tragbare Milchpumpe kabellos Test", "elektrische Milchpumpe freihändig leise Erfahrungen"),
        "INTIMATE_BRA": ("Still-BH ohne Bügel nahtlos", "Pump-BH freihändig Abpumpen Still-BH Test"),
        "FEEDING_GEAR": ("Flaschenwärmer unterwegs kabellos Akku", "Babyflaschen Spülmaschine Sterilisator Trockner Test"),
        "BABY_MONITOR": ("Babyphone mit Kamera Splitscreen ohne Abo", "Video Babyphone 5 Zoll Monitor Reichweite"),
        "CUSTOM_CATEGORY": ("Babyausstattung Alltag Test", "Mutter Kind Zubehör"),
    },
    "FR": {
        "PUMP_CORE": ("tire-lait portable mains libres sans fil avis", "tire-lait électrique silencieux comparatif"),
        "INTIMATE_BRA": ("soutien-gorge allaitement et tire-lait mains libres", "soutien-gorge maternité sans couture"),
        "FEEDING_GEAR": ("chauffe-biberon nomade sans fil portable", "lave-biberon automatique stérilisateur sèche-biberon"),
        "BABY_MONITOR": ("babyphone vidéo écran partagé sans abonnement", "caméra bébé double mode autonomie"),
        "CUSTOM_CATEGORY": ("équipement puériculture quotidien", "accessoire maternité"),
    },
}
_REGION_PATHS = {
    "US": ("us", "en-us"), "UK": ("uk", "en-gb", "en-uk"),
    "DE": ("de", "de-de", "eu-de"), "FR": ("fr", "fr-fr", "eu-fr"), "EU": ("eu",),
}


def build_tri_key_battleground_queries(battleground: str = "ALL", locale: str = "US") -> dict[str, Any]:
    if locale not in LOCALES:
        raise ValueError("unsupported locale")
    if battleground != "ALL" and battleground not in LOCALES[locale]:
        raise ValueError("unsupported battleground")
    return {
        "locale": locale, "battleground": battleground,
        "queries": {key: terms for key, terms in LOCALES[locale].items() if battleground in {"ALL", key}},
        "metadata": {"source": "tri-key-compiler", "version": "5.0.0", "execution_enabled": False},
    }


def _url_parts(value: str) -> tuple[str, str]:
    if not value or len(value) > 2048 or any(ord(ch) <= 32 or ch == "\\" for ch in value):
        raise ValueError("invalid URL")
    parsed = urlsplit(value if "://" in value else "https://" + value)
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or "@" in parsed.netloc:
        raise ValueError("invalid URL authority")
    if parsed.port not in {None, 443 if parsed.scheme == "https" else 80}:
        raise ValueError("unsupported port")
    host, path = parsed.hostname.lower(), unquote(parsed.path or "/")
    if (host.endswith(".") or "%" in host or ":" in host
            or any(ord(ch) <= 32 or ch in {"\\", "%"} for ch in path)):
        raise ValueError("ambiguous URL")
    if any(part in {".", ".."} for part in path.split("/")) or "//" in path:
        raise ValueError("ambiguous path")
    return host, path.rstrip("/") or "/"


def _matches(host: str, path: str, cluster: str) -> bool:
    allowed_host, allowed_path = _url_parts(cluster)
    return (host == allowed_host or host.endswith("." + allowed_host)) and (
        allowed_path == "/" or path == allowed_path or path.startswith(allowed_path + "/")
    )


def _region(host: str, path: str) -> str | None:
    first = path.split("/")[1].lower()
    for region, prefixes in _REGION_PATHS.items():
        if first in prefixes:
            return region
    host = host.removeprefix("www.")
    for region, suffix in (("UK", ".co.uk"), ("DE", ".de"), ("FR", ".fr"), ("US", ".us"), ("EU", ".eu")):
        if host.endswith(suffix) or host.startswith(region.lower() + "."):
            return region
    if host.startswith("usa."):
        return "US"
    return None


def regional_clusters(brand_id: str | dict[str, Any], locale: str) -> tuple[str, ...]:
    entry = brand_id if isinstance(brand_id, dict) else COMPETITOR_REGISTRY.get(brand_id)
    if not entry or locale not in LOCALES:
        return ()
    market = "NA" if locale == "US" else "EU"
    raw_markets = entry["markets"]
    markets = raw_markets if isinstance(raw_markets, (tuple, list, set)) else str(raw_markets).split("+")
    if market not in markets:
        return ()
    clusters = (entry["primary_domain"],) if locale == "US" else tuple(entry.get("eu_domains") or ())
    return tuple(c for c in clusters if _region(*_url_parts(c)) in {None, locale, "EU" if market == "EU" else "US"})


def is_authorized_brand_landing_domain(domain: str, brand_id: str | dict[str, Any], locale: str) -> bool:
    """Allowlist authorization only; callers still need SSRF validation before any fetch."""
    try:
        host, path = _url_parts(domain)
        regions = {_region(host, "/"), _region("", path)} - {None}
        allowed_regions = {locale, "EU"} if locale in {"UK", "DE", "FR"} else {locale}
        if not regions <= allowed_regions:
            return False
        return any(_matches(host, path, cluster) for cluster in regional_clusters(brand_id, locale))
    except (ValueError, TypeError, AttributeError):
        return False


def build_search_query(brand_name: str, anchor: str) -> str:
    return f"{brand_name.lower()} {anchor.lower()}"
