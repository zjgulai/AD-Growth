"""4-language tri-key compiler for competitor intelligence."""
from __future__ import annotations

from typing import Any
from ad_growth.category_registry import COMPETITOR_REGISTRY, MOMCOZY_ANCHOR

# Regional Configuration Constants
EU_TLDS = (".de", ".fr", ".co.uk", ".eu")
EU_PATH_PREFIXES = ("/uk", "/eu-de", "/eu", "/de", "/fr")

# 四语种词库字典
LOCALES = {
    "US": {
        "PUMP_CORE": ("wearable breast pump hands free", "insurance covered breast pump", "hospital grade portable breast pump"),
        "INTIMATE_BRA": ("hands free pumping and nursing bra", "seamless jelly strip wireless maternity nursing bra"),
        "FEEDING_GEAR": ("countertop baby bottle washer sterilizer dryer", "portable wireless breast milk bottle warmer travel", "breastmilk chiller cooler travel"),
    },
    "UK": {
        "PUMP_CORE": ("hands free wearable breast pump UK", "quiet discreet electric breast pump midwife"),
        "INTIMATE_BRA": ("hands free pumping bra seamless nursing bra UK", "maternity sleep nursing bra"),
        "FEEDING_GEAR": ("portable baby bottle warmer travel UK", "baby bottle washer UV steam steriliser dryer"),
    },
    "DE": {
        "PUMP_CORE": ("tragbare Milchpumpe kabellos Test", "elektrische Milchpumpe freihändig leise Erfahrungen"),
        "INTIMATE_BRA": ("Still-BH ohne Bügel nahtlos", "Pump-BH freihändig Abpumpen Still-BH Test"),
        "FEEDING_GEAR": ("Flaschenwärmer unterwegs kabellos Akku", "Babyflaschen Spülmaschine Sterilisator Trockner Test"),
    },
    "FR": {
        "PUMP_CORE": ("tire-lait portable mains libres sans fil avis", "tire-lait électrique silencieux comparatif"),
        "INTIMATE_BRA": ("soutien-gorge allaitement et tire-lait mains libres", "soutien-gorge maternité sans couture"),
        "FEEDING_GEAR": ("chauffe-biberon nomade sans fil portable", "lave-biberon automatique stérilisateur sèche-biberon"),
    },
}

def build_tri_key_battleground_queries(battleground: str = "ALL", locale: str = "US") -> dict[str, Any]:
    """Compiles 4-language search queries based on battleground and locale."""
    if locale not in LOCALES:
        raise ValueError(f"Unsupported locale: {locale}")

    target_zones = []
    if battleground == "ALL":
        target_zones = list(LOCALES[locale].keys())
    elif battleground in ["PUMP_CORE", "INTIMATE_BRA", "FEEDING_GEAR"]:
        target_zones = [battleground]
    else:
        raise ValueError(f"Unsupported battleground: {battleground}")

    queries = {}
    for zone in target_zones:
        queries[zone] = LOCALES[locale][zone]

    return {
        "locale": locale,
        "battleground": battleground,
        "queries": queries,
        "metadata": {
            "source": "tri-key-compiler",
            "version": "5.0.0"
        }
    }

def is_authorized_brand_landing_domain(domain: str, brand_id: str, locale: str) -> bool:
    """校验欧区域名防假断层"""
    competitor = COMPETITOR_REGISTRY.get(brand_id)
    if not competitor:
        return False

    # Check against primary and EU domains
    if domain in competitor["primary_domain"]:
        return True
    return any(eu_domain in domain for eu_domain in competitor["eu_domains"])

def build_search_query(brand_name: str, anchor: str) -> str:
    return f"{brand_name.lower()} {anchor.lower()}"
