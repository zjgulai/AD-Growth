from __future__ import annotations
from typing import Any

# Regional Configuration Constants
EU_TLDS = (".de", ".fr", ".co.uk", ".eu")
EU_PATH_PREFIXES = ("/uk", "/eu-de", "/eu", "/de", "/fr")

def build_search_query(brand_name: str, anchor: str) -> str:
    return f"{brand_name.lower()} {anchor.lower()}"
