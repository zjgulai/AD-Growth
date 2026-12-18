"""Momcozy 3 official Google Ads verified legal entities on root DuckDB (official_ad_payers):
bilingual legal-name suffix normalization, HK/US/CN registered-location cross-verification,
and automatic retirement of legacy virtual placeholder rows while preserving manual operator entries.
"""
from __future__ import annotations

import datetime as dt, json, os, re, sys, unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import duckdb

from ad_growth.category_registry import MOMCOZY_ANCHOR
from ad_growth.config import settings
from ad_growth.db_lock import DB_WRITE_LOCK

PAYER_TABLE = "official_ad_payers"
VALID_PLATFORMS = {"ALL", "GOOGLE_ADS", "BING_ADS"}
VALID_AUTH_TYPES = {"OFFICIAL_SELF", "AUTHORIZED_AGENCY", "AUTHORIZED_RETAIL"}
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_LEGACY_IDS = ("momcozy_official", "momcozy_inc", "hk_lute_tech", "hk_lute_tech_ltd", "sz_lute_innovation", "lute_innovation_short")
_ALL_DOMAINS = (
    "momcozy.com", "uk.momcozy.com", "es.momcozy.com", "de.momcozy.com", "fr.momcozy.com", "it.momcozy.com",
    "pl.momcozy.com", "au.momcozy.com", "ca.momcozy.com", "eu.momcozy.com", "sea.momcozy.com", "me.momcozy.com",
    *MOMCOZY_ANCHOR.get("eu_domains", ()),
)
LOCATION_ALIASES: dict[str, frozenset[str]] = {
    "HK": frozenset({"HK", "HKG", "HONG KONG", "HONGKONG", "HONG KONG SAR", "香港", "中国香港"}),
    "US": frozenset({"US", "USA", "UNITED STATES", "UNITED STATES OF AMERICA", "U.S.", "U.S.A.", "美国"}),
    "CN": frozenset({"CN", "CHN", "CHINA", "PRC", "MAINLAND CHINA", "中国", "中国大陆"}),
}


def _connect_root(store_or_db_path: Any = None) -> duckdb.DuckDBPyConnection:
    target = store_or_db_path
    if target is None:
        app_mod, mcp_mod = sys.modules.get("app"), sys.modules.get("mcp_server")
        target = (getattr(app_mod, "store", None) if app_mod else None) or (mcp_mod.__dict__.get("store") if mcp_mod else None) or os.getenv("DUCKDB_PATH", settings.duckdb_path)
    root_path = Path(str(getattr(target, "root_db_path", None) or getattr(target, "db_path", None) or target))
    root_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(root_path))


def normalize_payer_location(raw: str | None) -> str:
    cleaned = " ".join(unicodedata.normalize("NFKC", str(raw or "")).strip().upper().split())
    return next((k for k, vals in LOCATION_ALIASES.items() if cleaned in vals), cleaned) if cleaned else ""


def normalize_legal_entity_name(raw: str | None) -> str:
    text = unicodedata.normalize("NFKC", str(raw or "")).strip()
    if not text:
        return ""
    if _CJK_RE.search(text):
        return re.sub(r"[\s,，.。()（）·\-]+", "", text).upper()
    tokens = re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9]+", " ", text.upper()).strip())
    return re.sub(r"\b(?:COMPANY LIMITED|CO LIMITED|CO LTD|LIMITED|LTD)$", lambda m: "CO LTD" if ("CO" in m.group(0) or "COMPANY" in m.group(0)) else "LTD", tokens)


def builtin_official_payer_seeds() -> list[dict[str, Any]]:
    doms = list(dict.fromkeys(_ALL_DOMAINS))
    return [
        {"payer_id": "payer_hk_lute", "payer_name": "香港路特科技有限公司", "payer_name_en": "Hong Kong Lute Technology Co., Limited", "registered_location": "HK", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": doms, "notes": "Momcozy 香港官方 Google Ads 实名认证法人主体 (HK)", "is_builtin": True},
        {"payer_id": "payer_us_root", "payer_name": "美国路特创新科技有限公司", "payer_name_en": "ROOT INNOVATION TECHNOLOGY CO.,LTD", "registered_location": "US", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": doms, "notes": "Momcozy 美国官方 Google Ads 实名认证法人主体 (US)", "is_builtin": True},
        {"payer_id": "payer_cn_sz_root", "payer_name": "深圳市路特创新科技有限公司", "payer_name_en": "Shenzhen Root Innovation Technology Co., Ltd.", "registered_location": "CN", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": doms, "notes": "Momcozy 深圳官方 Google Ads 实名认证法人主体 (CN)", "is_builtin": True},
    ]


def ensure_official_payers_table(store: Any = None) -> None:
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    with DB_WRITE_LOCK, _connect_root(store) as con:
        con.execute(f"CREATE TABLE IF NOT EXISTS {PAYER_TABLE} (payer_id VARCHAR PRIMARY KEY, payer_name VARCHAR NOT NULL, platform VARCHAR DEFAULT 'ALL', authorization_type VARCHAR NOT NULL, allowed_domains_json VARCHAR NOT NULL, notes VARCHAR, updated_at TIMESTAMP)")
        cols = {str(r[1]).lower() for r in con.execute(f"PRAGMA table_info('{PAYER_TABLE}')").fetchall()}
        for col_def, col_name in (("payer_name_en VARCHAR DEFAULT ''", "payer_name_en"), ("registered_location VARCHAR DEFAULT ''", "registered_location"), ("is_builtin BOOLEAN DEFAULT FALSE", "is_builtin")):
            if col_name not in cols:
                con.execute(f"ALTER TABLE {PAYER_TABLE} ADD COLUMN {col_def}")
        con.execute(f"DELETE FROM {PAYER_TABLE} WHERE payer_id IN ({','.join(['?'] * len(_LEGACY_IDS))}) OR (COALESCE(is_builtin, FALSE) = TRUE AND payer_name = 'Momcozy Official')", list(_LEGACY_IDS))
        for p in builtin_official_payer_seeds():
            con.execute(f"INSERT OR REPLACE INTO {PAYER_TABLE} (payer_id, payer_name, payer_name_en, registered_location, platform, authorization_type, allowed_domains_json, notes, is_builtin, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [p["payer_id"], p["payer_name"], p["payer_name_en"], p["registered_location"], p["platform"], p["authorization_type"], json.dumps(p["allowed_domains"], ensure_ascii=False), p["notes"], True, now])


def list_official_payers(store: Any = None) -> list[dict[str, Any]]:
    ensure_official_payers_table(store)
    with _connect_root(store) as con:
        rows = con.execute(f"SELECT payer_id, payer_name, COALESCE(payer_name_en, ''), COALESCE(registered_location, ''), platform, authorization_type, allowed_domains_json, COALESCE(notes, ''), COALESCE(is_builtin, FALSE), updated_at FROM {PAYER_TABLE} ORDER BY payer_id").fetchall()
    return [{"payer_id": r[0], "payer_name": r[1], "payer_name_en": r[2], "registered_location": r[3], "platform": r[4], "authorization_type": r[5], "allowed_domains": json.loads(r[6] or "[]"), "notes": r[7], "is_builtin": bool(r[8]), "updated_at": r[9].isoformat() if hasattr(r[9], "isoformat") else str(r[9] or "")} for r in rows]


def upsert_official_payer(payload: dict[str, Any], store: Any = None) -> dict[str, Any]:
    ensure_official_payers_table(store)
    payer_name, payer_name_en = str(payload.get("payer_name") or "").strip(), str(payload.get("payer_name_en") or "").strip()
    if not payer_name or len(payer_name) > 160:
        raise ValueError("payer_name is required")
    raw_id = str(payload.get("payer_id") or re.sub(r"[^a-z0-9]+", "_", (payer_name_en or payer_name).lower()).strip("_") or "payer")
    if not _SLUG_RE.match(raw_id):
        raise ValueError("invalid payer_id")
    platform, auth_type = str(payload.get("platform") or "ALL").upper(), str(payload.get("authorization_type") or "OFFICIAL_SELF").upper()
    if platform not in VALID_PLATFORMS or auth_type not in VALID_AUTH_TYPES:
        raise ValueError("invalid platform or authorization_type")
    domains = [str(d).strip().lower() for d in (payload.get("allowed_domains") or ["momcozy.com"]) if str(d).strip()]
    if not domains:
        raise ValueError("allowed_domains must not be empty")
    now = dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)
    with DB_WRITE_LOCK, _connect_root(store) as con:
        con.execute(f"INSERT OR REPLACE INTO {PAYER_TABLE} (payer_id, payer_name, payer_name_en, registered_location, platform, authorization_type, allowed_domains_json, notes, is_builtin, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", [raw_id, payer_name, payer_name_en, normalize_payer_location(str(payload.get("registered_location") or "")), platform, auth_type, json.dumps(domains, ensure_ascii=False), str(payload.get("notes") or "").strip(), False, now])
    return next(p for p in list_official_payers(store) if p["payer_id"] == raw_id)


def delete_official_payer(payer_id: str, store: Any = None) -> bool:
    ensure_official_payers_table(store)
    pid = str(payer_id or "").strip().lower()
    with DB_WRITE_LOCK, _connect_root(store) as con:
        if not con.execute(f"SELECT 1 FROM {PAYER_TABLE} WHERE payer_id=?", [pid]).fetchone():
            return False
        con.execute(f"DELETE FROM {PAYER_TABLE} WHERE payer_id=?", [pid])
    return True


def is_verified_official_payer(payer_name: str, *, domain: str | None = None, payer_country: str | None = None, platform: str = "ALL", store: Any = None) -> bool:
    norm_candidate = normalize_legal_entity_name(payer_name)
    if not norm_candidate:
        return False
    req_platform, req_loc = str(platform or "ALL").upper(), normalize_payer_location(payer_country)
    host = (urlsplit(domain if "://" in domain else f"https://{domain}").hostname or "").lower().removeprefix("www.") if domain else ""
    if domain and not host:
        return False
    for payer in list_official_payers(store):
        if norm_candidate not in {n for n in (normalize_legal_entity_name(payer.get("payer_name")), normalize_legal_entity_name(payer.get("payer_name_en"))) if n}:
            continue
        if payer["platform"] != "ALL" and req_platform != "ALL" and payer["platform"] != req_platform:
            continue
        expected_loc = normalize_payer_location(payer.get("registered_location"))
        if req_loc and expected_loc and req_loc != expected_loc:
            continue
        if host and not any(host == d or host.endswith("." + d) for d in [str(x).lower().removeprefix("www.") for x in payer["allowed_domains"]]):
            continue
        return True
    return False
