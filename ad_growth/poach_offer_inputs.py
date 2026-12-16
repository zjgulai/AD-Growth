"""Input normalization and SKU routing for the Momcozy affiliate poaching planner."""
from __future__ import annotations

from typing import Any

MAX_POACH_TEXT_FIELD_CHARS = {"competitor": 120, "publisher_name": 240, "publisher_domain_or_channel": 253, "promo_code": 80, "channel_type": 80, "market": 16}


def _limited_text(name: str, value: Any) -> str:
    text = str(value or "")
    limit = MAX_POACH_TEXT_FIELD_CHARS[name]
    if len(text) > limit:
        raise ValueError(f"{name} exceeds the {limit}-character zero-trust field cap")
    return text


def validated_poach_text_fields(competitor: Any, publisher_name: Any, publisher_domain_or_channel: Any, promo_code: Any, market: Any, channel_type: Any) -> tuple[str, str, str, str, str, str]:
    normalized_channel = _limited_text("channel_type", channel_type).strip().upper().replace("-", "_").replace(" ", "_")
    return (
        _limited_text("competitor", competitor), _limited_text("publisher_name", publisher_name),
        _limited_text("publisher_domain_or_channel", publisher_domain_or_channel), _limited_text("promo_code", promo_code),
        _limited_text("market", market), normalized_channel,
    )


def sku_route(competitor: str) -> tuple[str, str, str]:
    text = (competitor or "").strip().lower()
    if "eufy" in text:
        return "M9", "M5", "Eufy wearable comparison"
    if "elvie" in text or "willow" in text:
        return "AIR_1", "M5", "premium discreet wearable comparison"
    if "spectra" in text or "medela" in text:
        return "V2", "M9", "clinical strength comparison"
    return "S12_PRO", "M5", "value alternative comparison"
