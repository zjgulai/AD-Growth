"""Authoritative competitor metadata; regional entries are allowlists, not live evidence."""
from typing import TypedDict


class CompetitorConfig(TypedDict):
    rank: int
    brand_id: str
    brand_name: str
    battleground: str
    primary_domain: str
    eu_domains: tuple[str, ...]
    markets: str
    threat_tier: str
    momcozy_counter_line: str
    stock_anchor_sku: str
    display_product_line: str
    search_anchor: str
    negative_terms: tuple[str, ...]

# Momcozy anchors
MOMCOZY_ANCHOR = {
    "brand_name": "Momcozy",
    "primary_domain": "momcozy.com",
    "eu_domains": ("uk.momcozy.com", "de.momcozy.com", "fr.momcozy.com", "eu.momcozy.com"),
}

# 32 Competitors Registry
COMPETITOR_REGISTRY: dict[str, CompetitorConfig] = {
    "eufy": {
        "rank": 1, "brand_id": "eufy", "brand_name": "Eufy Baby", "battleground": "PUMP_CORE",
        "primary_domain": "eufy.com", "eu_domains": ("eufy.com/uk", "eufy.com/eu-de"),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "M9",
        "stock_anchor_sku": "M9", "search_anchor": "eufy wearable breast pump",
        "negative_terms": ("security camera", "robot vacuum", "doorbell")
    },
    "elvie": {
        "rank": 2, "brand_id": "elvie", "brand_name": "Elvie", "battleground": "PUMP_CORE",
        "primary_domain": "elvie.com", "eu_domains": ("elvie.com",),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "AIR_1",
        "stock_anchor_sku": "AIR_1", "search_anchor": "elvie stride breast pump",
        "negative_terms": ("trainer", "pelvic")
    },
    "medela": {
        "rank": 3, "brand_id": "medela", "brand_name": "Medela", "battleground": "PUMP_CORE",
        "primary_domain": "medela.com", "eu_domains": ("medela.de", "medela.co.uk", "medela.fr"),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "M9",
        "stock_anchor_sku": "M9", "search_anchor": "medela hands free breast pump",
        "negative_terms": ()
    },
    "willow": {
        "rank": 4, "brand_id": "willow", "brand_name": "Willow", "battleground": "PUMP_CORE",
        "primary_domain": "onewillow.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "M9",
        "stock_anchor_sku": "M9", "search_anchor": "willow 360 go wearable breast pump",
        "negative_terms": ()
    },
    "spectra": {
        "rank": 5, "brand_id": "spectra", "brand_name": "Spectra Baby", "battleground": "PUMP_CORE",
        "primary_domain": "spectrababyusa.com", "eu_domains": ("spectrababy.co.uk",),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "V2",
        "stock_anchor_sku": "V2", "search_anchor": "spectra s1 s2 synergy breast pump",
        "negative_terms": ()
    },
    "babybuddha": {
        "rank": 6, "brand_id": "babybuddha", "brand_name": "BabyBuddha", "battleground": "PUMP_CORE",
        "primary_domain": "babybuddhaproducts.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P0", "momcozy_counter_line": "V2",
        "stock_anchor_sku": "V2", "search_anchor": "babybuddha 2.0 breast pump",
        "negative_terms": ()
    },
    "lansinoh": {
        "rank": 7, "brand_id": "lansinoh", "brand_name": "Lansinoh", "battleground": "PUMP_CORE",
        "primary_domain": "lansinoh.com", "eu_domains": ("lansinoh.de", "lansinoh.co.uk", "lansinoh.fr"),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "lansinoh discreetduo breast pump",
        "negative_terms": ()
    },
    "mommed": {
        "rank": 8, "brand_id": "mommed", "brand_name": "MomMed", "battleground": "PUMP_CORE",
        "primary_domain": "mommed.com", "eu_domains": ("mommed.com",),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "S12_PRO",
        "stock_anchor_sku": "S12_PRO", "search_anchor": "mommed s21 s10 wearable breast pump",
        "negative_terms": ("ovulation", "pregnancy strip")
    },
    "motif": {
        "rank": 9, "brand_id": "motif", "brand_name": "Motif Medical", "battleground": "PUMP_CORE",
        "primary_domain": "motifmedical.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "motif luna aura breast pump",
        "negative_terms": ()
    },
    "zomee": {
        "rank": 10, "brand_id": "zomee", "brand_name": "Zomee", "battleground": "PUMP_CORE",
        "primary_domain": "zomee.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "S12_PRO",
        "stock_anchor_sku": "S12_PRO", "search_anchor": "zomee z2 fit breast pump",
        "negative_terms": ()
    },
    "pumpables": {
        "rank": 11, "brand_id": "pumpables", "brand_name": "Pumpables", "battleground": "PUMP_CORE",
        "primary_domain": "pumpables.co", "eu_domains": ("pumpables.co",),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "V2",
        "stock_anchor_sku": "V2", "search_anchor": "pumpables genie advanced breast pump",
        "negative_terms": ()
    },
    "legendairy": {
        "rank": 12, "brand_id": "legendairy", "brand_name": "Legendairy Milk", "battleground": "PUMP_CORE",
        "primary_domain": "legendairymilk.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "legendairy milk imani breast pump",
        "negative_terms": ()
    },
    "perifit": {
        "rank": 13, "brand_id": "perifit", "brand_name": "Perifit", "battleground": "PUMP_CORE",
        "primary_domain": "perifit.co", "eu_domains": ("eu.perifit.co", "uk.perifit.co"),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "AIR_1",
        "stock_anchor_sku": "AIR_1", "search_anchor": "perifit flow wearable breast pump",
        "negative_terms": ("kegel", "pelvic floor")
    },
    "lolalykke": {
        "rank": 14, "brand_id": "lolalykke", "brand_name": "Lola&Lykke", "battleground": "PUMP_CORE",
        "primary_domain": "lolalykke.com", "eu_domains": ("lolalykke.com",),
        "markets": "EU", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "lola lykke smart electric breast pump",
        "negative_terms": ()
    },
    "fraupow": {
        "rank": 15, "brand_id": "fraupow", "brand_name": "Fraupow", "battleground": "PUMP_CORE",
        "primary_domain": "fraupow.com", "eu_domains": ("fraupow.com",),
        "markets": "EU", "threat_tier": "P2", "momcozy_counter_line": "S12_PRO",
        "stock_anchor_sku": "S12_PRO", "search_anchor": "fraupow wearable breast pump",
        "negative_terms": ()
    },
    "ardo": {
        "rank": 16, "brand_id": "ardo", "brand_name": "Ardo Medical", "battleground": "PUMP_CORE",
        "primary_domain": "ardomedical.com", "eu_domains": ("ardomedical.de", "ardomedical.co.uk"),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "V2",
        "stock_anchor_sku": "V2", "search_anchor": "ardo melia alyssa breast pump",
        "negative_terms": ()
    },
    "kindred": {
        "rank": 17, "brand_id": "kindred", "brand_name": "Kindred Bravely", "battleground": "INTIMATE_BRA",
        "primary_domain": "kindredbravely.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P0", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "kindred bravely sublime hands free pumping nursing bra",
        "negative_terms": ()
    },
    "bodily": {
        "rank": 18, "brand_id": "bodily", "brand_name": "Bodily", "battleground": "INTIMATE_BRA",
        "primary_domain": "itsbodily.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P0", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "bodily everything do anything nursing pumping bra",
        "negative_terms": ()
    },
    "cake": {
        "rank": 19, "brand_id": "cake", "brand_name": "Cake Maternity", "battleground": "INTIMATE_BRA",
        "primary_domain": "cakematernity.com", "eu_domains": ("uk.cakematernity.com", "eu.cakematernity.com"),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "cake maternity croissant pumping nursing bra",
        "negative_terms": ()
    },
    "knix": {
        "rank": 20, "brand_id": "knix", "brand_name": "Knix", "battleground": "INTIMATE_BRA",
        "primary_domain": "knix.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "knix leakproof nursing bra",
        "negative_terms": ("swim", "teen", "activewear")
    },
    "larken": {
        "rank": 21, "brand_id": "larken", "brand_name": "Larken", "battleground": "INTIMATE_BRA",
        "primary_domain": "shoplarken.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "larken x hands free pumping nursing bra",
        "negative_terms": ()
    },
    "davin": {
        "rank": 22, "brand_id": "davin", "brand_name": "Davin & Adley", "battleground": "INTIMATE_BRA",
        "primary_domain": "davinandadley.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P2", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "davin and adley amelia pumping cami bra",
        "negative_terms": ()
    },
    "simple": {
        "rank": 23, "brand_id": "simple", "brand_name": "Simple Wishes", "battleground": "INTIMATE_BRA",
        "primary_domain": "simplewishes.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P2", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "simple wishes hands free pumping bra bustier",
        "negative_terms": ()
    },
    "seraphine": {
        "rank": 24, "brand_id": "seraphine", "brand_name": "Seraphine", "battleground": "INTIMATE_BRA",
        "primary_domain": "seraphine.com", "eu_domains": ("seraphine.com/en-gb", "seraphine.com/de-de", "seraphine.com/fr-fr"),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "JELLY_BRA",
        "stock_anchor_sku": "JELLY_BRA", "search_anchor": "seraphine bamboo nursing bra maternity",
        "negative_terms": ("wedding dress", "evening gown")
    },
    "brezza": {
        "rank": 25, "brand_id": "brezza", "brand_name": "Baby Brezza", "battleground": "FEEDING_GEAR",
        "primary_domain": "babybrezza.com", "eu_domains": ("babybrezza.eu", "babybrezza.co.uk", "babybrezza.de", "babybrezza.fr"),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "M9",
        "stock_anchor_sku": "M9", "search_anchor": "baby brezza bottle washer pro sterilizer",
        "negative_terms": ("food maker",)
    },
    "papablic": {
        "rank": 26, "brand_id": "papablic", "brand_name": "Papablic", "battleground": "FEEDING_GEAR",
        "primary_domain": "papablic.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P0", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "papablic bottle washer portable milk warmer chiller",
        "negative_terms": ()
    },
    "grownsy": {
        "rank": 27, "brand_id": "grownsy", "brand_name": "Grownsy", "battleground": "FEEDING_GEAR",
        "primary_domain": "grownsy.com", "eu_domains": ("grownsy.com",),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "grownsy easeclean bottle washer portable milk warmer",
        "negative_terms": ()
    },
    "ceres": {
        "rank": 28, "brand_id": "ceres", "brand_name": "Ceres Chill", "battleground": "FEEDING_GEAR",
        "primary_domain": "cereschill.com", "eu_domains": (),
        "markets": "NA", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "ceres chill breastmilk chiller warmer",
        "negative_terms": ()
    },
    "philips": {
        "rank": 29, "brand_id": "philips", "brand_name": "Philips", "battleground": "FEEDING_GEAR",
        "primary_domain": "philips.com", "eu_domains": ("philips.co.uk", "philips.de", "philips.fr"),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "M9",
        "stock_anchor_sku": "M9", "search_anchor": "philips avent bottle warmer sterilizer",
        "negative_terms": ("shaver", "sonicare", "toothbrush", "airfryer", "television", "hue")
    },
    "tommee": {
        "rank": 30, "brand_id": "tommee", "brand_name": "Tommee Tippee", "battleground": "FEEDING_GEAR",
        "primary_domain": "tommeetippee.com", "eu_domains": ("tommeetippee.com",),
        "markets": "NA+EU", "threat_tier": "P0", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "tommee tippee letsgo portable bottle warmer sterilizer",
        "negative_terms": ("nappy bin", "twist and click")
    },
    "drbrowns": {
        "rank": 31, "brand_id": "drbrowns", "brand_name": "Dr. Brown's", "battleground": "FEEDING_GEAR",
        "primary_domain": "drbrownsbaby.com", "eu_domains": ("drbrowns.co.uk",),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "dr browns clean steam bottle sterilizer dryer warmer",
        "negative_terms": ()
    },
    "babymoov": {
        "rank": 32, "brand_id": "babymoov", "brand_name": "Babymoov", "battleground": "FEEDING_GEAR",
        "primary_domain": "babymoov.com", "eu_domains": ("babymoov.fr", "babymoov.de", "babymoov.co.uk"),
        "markets": "NA+EU", "threat_tier": "P1", "momcozy_counter_line": "M5",
        "stock_anchor_sku": "M5", "search_anchor": "babymoov moov feed portable bottle warmer sterilizer",
        "negative_terms": ()
    }
}

ZONE_BY_BATTLEGROUND = {
    "PUMP_CORE": "breast_pump", "INTIMATE_BRA": "nursing_bra",
    "FEEDING_GEAR": "nursing_appliance", "BABY_MONITOR": "baby_monitor",
    "CUSTOM_CATEGORY": "custom_category",
}
ZONE_ANCHORS = {
    "breast_pump": "breast pump", "nursing_bra": "nursing bra",
    "nursing_appliance": "bottle warmer", "baby_monitor": "baby monitor",
    "custom_category": "maternal baby",
}
ZONE_LABELS = {
    "breast_pump": "吸奶器主战场", "nursing_bra": "哺乳与吸奶内衣",
    "nursing_appliance": "温奶·洗消·保冷周边", "baby_monitor": "婴儿监视器",
    "custom_category": "自定义拓展品类",
}

# A commercial display line is not a stocked SKU. Keep the legacy stock anchor auditable.
for _entry in COMPETITOR_REGISTRY.values():
    _entry["display_product_line"] = (
        "温奶·洗消·保冷周边（待核实 SKU）" if _entry["battleground"] == "FEEDING_GEAR"
        else _entry["momcozy_counter_line"]
    )
del _entry


def resolve_competitor_registry(category_id: str | None = None, store: object = None) -> dict[str, dict]:
    if not category_id or str(category_id).strip().upper() == "ALL":
        return dict(COMPETITOR_REGISTRY)
    from ad_growth.category_projects import category_blitz_brands

    return {item["brand_id"]: item for item in category_blitz_brands(str(category_id), store=store)}
