from __future__ import annotations
from typing import Any

# 32 Global Maternal Competitors categorized by war zone
# Source: "22：穿戴式与医院级吸奶器（#01–#16）.md"
COMPETITORS = {
    "breast_pump": {
        "na": ["Elvie", "Willow", "Spectra", "BabyBuddha", "Motif", "Zomee", "Pumpables", "Legendairy Milk"],
        "eu": ["Elvie", "Medela", "Lansinoh", "Perifit", "Lola&Lykke", "Fraupow", "Ardo Medical"]
    },
    "nursing_bra": {
        "na": ["Kindred Bravely", "Bodily", "Cake Maternity", "Knix", "Larken", "Davin & Adley", "Simple Wishes"],
        "eu": ["Seraphine", "Cake Maternity"]
    },
    "nursing_appliance": {
        "na": ["Baby Brezza", "Papablic", "Grownsy", "Ceres Chill", "Philips Avent", "Dr. Browns"],
        "eu": ["Baby Brezza", "Grownsy", "Philips Avent", "Tommee Tippee", "Babymoov"]
    }
}

BRAND_DOMAINS = {
    "Momcozy": {"na": "momcozy.com", "eu": "uk.momcozy.com"},
    "Eufy": {"na": "eufy.com", "eu": "eufy.com/uk"},
    "Elvie": {"na": "elvie.com", "eu": "elvie.com"},
    # ... mapping for 32 brands
}

def generate_mock_ad_data(brand: str, market: str = "NA", count: int = 20) -> list[dict[str, Any]]:
    """Generates mock ad data with regional context."""
    domain = BRAND_DOMAINS.get(brand, {}).get(market.lower(), f"{brand.lower()}.com")
    return [
        {
            "ad_id": f"{brand[:3].upper()}-{market}-{i:03d}",
            "brand": brand,
            "market": market,
            "lp_url": f"https://{domain}/pump",
            "is_evergreen": (i % 5 == 0)
        }
        for i in range(count)
    ]
