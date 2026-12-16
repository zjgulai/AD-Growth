from __future__ import annotations

from typing import Any

# 32 Global Momcozy and Maternal competitor brands
BRANDS = [
    "Momcozy", "Eufy", "Elvie", "Willow", "Medela", "Spectra", "BabyBuddha",
    "Lansinoh", "Motif", "Haakaa", "Frida Mom", "Kindred Bravely",
    "Willow Go", "Freemie", "Zomee", "Spectra S1", "Spectra S2", "Medela Freestyle",
    "Medela PumpInStyle", "Elvie Stride", "Elvie Pump", "Eufy S1", "Mommed",
    "Bellababy", "Youha", "Philips Avent", "Tommee Tippee", "Dr. Browns",
    "Ameda", "Unimom", "Spectra S9", "BabyBella"
]

def generate_mock_ad_data(brand: str, count: int = 20) -> list[dict[str, Any]]:
    """Generates mock ad data for category blitz stress testing."""
    return [
        {
            "ad_id": f"{brand[:3].upper()}-{i:03d}",
            "brand": brand,
            "days_active": 10 + (i * 5) % 100,
            "headline": f"Experience the {brand} difference #{i}",
            "body": "Soft silicone, hospital-strength suction.",
            "cta": "Shop Now",
            "lp_url": f"https://{brand.lower()}.com/pump",
            "is_evergreen": (i % 5 == 0)
        }
        for i in range(count)
    ]
