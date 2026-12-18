"""Multi-category strategic profiles (incl. BM04) and official search-ad payer whitelist on root DuckDB."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import duckdb

from ad_growth.category_registry import COMPETITOR_REGISTRY, MOMCOZY_ANCHOR
from ad_growth.config import settings
from ad_growth.db_lock import DB_WRITE_LOCK

CATEGORY_TABLE = "category_projects"
PAYER_TABLE = "official_ad_payers"
VALID_PLATFORMS = {"ALL", "GOOGLE_ADS", "BING_ADS"}
VALID_AUTH_TYPES = {"OFFICIAL_SELF", "AUTHORIZED_AGENCY", "AUTHORIZED_RETAIL"}
_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{1,62}$")
_NORM_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)


def _resolve_store(store: Any = None) -> Any:
    if store is not None:
        return store
    app_mod = sys.modules.get("app")
    if app_mod is not None and getattr(app_mod, "store", None) is not None:
        return app_mod.store
    mcp_mod = sys.modules.get("mcp_server")
    if mcp_mod is not None and "store" in getattr(mcp_mod, "__dict__", {}):
        return mcp_mod.__dict__["store"]
    return os.getenv("DUCKDB_PATH", settings.duckdb_path)


def _connect_root(store_or_db_path: Any = None) -> duckdb.DuckDBPyConnection:
    target = _resolve_store(store_or_db_path)
    root_path = getattr(target, "root_db_path", None) or getattr(target, "db_path", None) or target
    path = Path(str(root_path))
    path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))


def _norm_text(value: str) -> str:
    return _NORM_RE.sub(" ", str(value or "").lower()).strip()


def _rival_item(brand_name: str, primary_domain: str, *, eu_domains: tuple[str, ...] | list[str] = (), site_type: str = "shopify", flagship_models: str = "", price_band: str = "$59-$199", search_anchor: str = "", negative_terms: tuple[str, ...] | list[str] = (), meta_page_id: str = "", google_advertiser_id: str = "", brand_id: str = "", markets: str = "", stock_anchor_sku: str = "M5") -> dict[str, Any]:
    eu_list = [str(x).strip() for x in eu_domains if str(x).strip()]
    slug = brand_id or re.sub(r"[^a-z0-9]+", "_", brand_name.lower()).strip("_")
    return {"brand_id": slug, "brand_name": brand_name.strip(), "primary_domain": primary_domain.strip().lower(), "eu_domains": eu_list, "meta_page_id": meta_page_id.strip(), "google_advertiser_id": google_advertiser_id.strip(), "site_type": "sitemap" if site_type == "sitemap" else "shopify", "flagship_models": flagship_models.strip() or search_anchor.strip(), "price_band": price_band.strip(), "search_anchor": (search_anchor or brand_name).strip(), "negative_terms": [str(x).strip() for x in negative_terms if str(x).strip()], "markets": markets or ("NA+EU" if eu_list else "NA"), "stock_anchor_sku": stock_anchor_sku}


def _seed_from_registry(battleground: str, direct_tiers: set[str], price_band: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    direct, reference = [], []
    for item in sorted((e for e in COMPETITOR_REGISTRY.values() if e["battleground"] == battleground), key=lambda x: x["rank"]):
        st = "sitemap" if item["brand_id"] in {"medela", "philips", "spectra", "ardo", "drbrowns"} else "shopify"
        rival = _rival_item(item["brand_name"], item["primary_domain"], eu_domains=item["eu_domains"], site_type=st, flagship_models=item["search_anchor"], price_band=price_band, search_anchor=item["search_anchor"], negative_terms=item["negative_terms"], brand_id=item["brand_id"], markets=item["markets"], stock_anchor_sku=item["stock_anchor_sku"])
        (direct if item["threat_tier"] in direct_tiers else reference).append(rival)
    return direct, reference


def _builtin_category_seeds() -> list[dict[str, Any]]:
    pump_direct, pump_ref = _seed_from_registry("PUMP_CORE", {"P0"}, "$99-$299")
    bra_direct, bra_ref = _seed_from_registry("INTIMATE_BRA", {"P0", "P1"}, "$39-$89")
    gear_direct, gear_ref = _seed_from_registry("FEEDING_GEAR", {"P0"}, "$49-$299")
    return [
        {
            "category_id": "pump_core", "display_name": "穿戴吸奶器", "is_builtin": True,
            "own_flagship_skus": [
                {"sku_code": "M9", "model_name": "Momcozy Mobile Flow M9", "price_band": "$199-$269", "stock_anchor_sku": "M9"},
                {"sku_code": "M5", "model_name": "Momcozy Mobile Style M5", "price_band": "$159-$199", "stock_anchor_sku": "M5"},
                {"sku_code": "AIR_1", "model_name": "Momcozy Air 1 Ultra-Slim", "price_band": "$229-$269", "stock_anchor_sku": "AIR_1"},
            ],
            "direct_rivals": pump_direct, "reference_rivals": pump_ref,
            "strategy_redlines": {
                "core_advantages": ["穿戴隐形免手扶", "舒适吸乳节奏", "少零件快洗设计", "北美 Aeroflow 医保资格自查支持"],
                "avoid_weakness_locks": ["欧盟市场严禁出现美国 FSA/HSA/Aeroflow 医保文案", "未经事实库核对严禁杜撰 mmHg/dB 数值"],
                "cross_sku_routing_rules": [{"trigger_terms": ["nursing bra", "hands free bra", "哺乳内衣"], "target_sku": "JELLY_BRA", "rule_note": "纯内衣穿戴诉求导流至果冻条哺乳内衣 JELLY_BRA"}],
                "p0_veto_terms": ["cure mastitis", "prevent mastitis", "FDA approved", "治疗乳腺炎", "预防乳腺炎"],
                "keyword_entry_notes": "主力抢占 wearable breast pump 场景词，排除竞品安防与盆底肌无关流量。",
            },
        },
        {
            "category_id": "intimate_bra", "display_name": "哺乳与吸奶内衣", "is_builtin": True,
            "own_flagship_skus": [{"sku_code": "JELLY_BRA", "model_name": "Momcozy Jelly Strip Seamless Nursing Bra", "price_band": "$29-$49", "stock_anchor_sku": "JELLY_BRA"}],
            "direct_rivals": bra_direct, "reference_rivals": bra_ref,
            "strategy_redlines": {
                "core_advantages": ["果冻条软支撑无钢圈", "单手哺乳搭扣", "高弹亲肤久穿不勒", "多尺码孕哺通穿"],
                "avoid_weakness_locks": ["严禁混用吸奶器负压吸力 mmHg 与美国医保 0 元购承诺", "避免暴露式胸部特写镜头"],
                "cross_sku_routing_rules": [{"trigger_terms": ["electric pump", "suction", "电动吸奶"], "target_sku": "M5", "rule_note": "电动吸乳硬件诉求导流至 M5/M9 吸奶器产线"}],
                "p0_veto_terms": ["$0 insurance covered pump", "cure clogged ducts", "FDA approved", "根治堵奶"],
                "keyword_entry_notes": "聚焦 seamless nursing bra / hands free pumping bra，排除婚纱礼服与运动泳装杂词。",
            },
        },
        {
            "category_id": "feeding_gear", "display_name": "洗消与温奶周边", "is_builtin": True,
            "own_flagship_skus": [
                {"sku_code": "KLEANPAL_PRO", "model_name": "Momcozy KleanPal Pro Bottle Washer", "price_band": "$259-$299", "stock_anchor_sku": "M9"},
                {"sku_code": "PORTABLE_WARMER", "model_name": "Momcozy Portable Milk Warmer", "price_band": "$69-$89", "stock_anchor_sku": "M5"},
            ],
            "direct_rivals": gear_direct, "reference_rivals": gear_ref,
            "strategy_redlines": {
                "core_advantages": ["台式全自动洗消烘一体", "无线便携外出恒温温奶", "多品牌宽口奶瓶兼容", "夜间省时减负"],
                "avoid_weakness_locks": ["投放前必须人工核实器具类独立库存与各国插头电压规格", "严禁承诺医疗级无菌治疗功效"],
                "cross_sku_routing_rules": [{"trigger_terms": ["wearable pump", "穿戴吸奶"], "target_sku": "M9", "rule_note": "吸乳前端诉求导流至穿戴吸奶器主力线"}],
                "p0_veto_terms": ["medical sterilization cure", "prevent infant infection", "医疗灭菌治病"],
                "keyword_entry_notes": "锁定 bottle washer sterilizer dryer / portable milk warmer，严格否定剃须刀与空气炸锅词。",
            },
        },
        {
            "category_id": "baby_monitor_bm04", "display_name": "BM04 婴儿监视器", "is_builtin": True,
            "own_flagship_skus": [
                {"sku_code": "BM04", "model_name": "Momcozy BM04 5-Inch 1080P Dual-Mode Baby Monitor", "price_band": "$119-$169", "stock_anchor_sku": "BM04"},
                {"sku_code": "BM08", "model_name": "Momcozy BM08 Vital & Breathing Smart Monitor", "price_band": "$199-$269", "stock_anchor_sku": "BM08"},
            ],
            "direct_rivals": [
                _rival_item("VTech", "vtechphones.com", site_type="sitemap", flagship_models="VM819 / RM5766HD / RM7768HD", price_band="$59-$179", search_anchor="vtech baby monitor", negative_terms=("cordless phone", "toy"), stock_anchor_sku="BM04"),
                _rival_item("HelloBaby", "hellobabymonitor.com", site_type="shopify", flagship_models="HB6550 / HB65 / HB40", price_band="$59-$109", search_anchor="hellobaby video baby monitor", stock_anchor_sku="BM04"),
                _rival_item("Infant Optics", "infantoptics.com", site_type="sitemap", flagship_models="DXR-8 / DXR-8 Pro", price_band="$165-$199", search_anchor="infant optics dxr-8 pro", stock_anchor_sku="BM04"),
                _rival_item("eufy Baby", "eufy.com", eu_domains=("eufy.com/uk", "eufy.com/eu-de"), site_type="shopify", flagship_models="SpaceView Pro / E20 / E21 / S340", price_band="$149-$249", search_anchor="eufy baby monitor e20 e21 spaceview", negative_terms=("robovac", "vacuum", "doorbell", "floodlight", "smart lock", "breast pump"), stock_anchor_sku="BM04"),
                _rival_item("VAVA", "vava.com", site_type="sitemap", flagship_models="VA-IH006 720P/1080P Split", price_band="$119-$159", search_anchor="vava baby monitor", negative_terms=("dash cam", "projector"), stock_anchor_sku="BM04"),
                _rival_item("Motorola Nursery", "motorolanursery.com", site_type="sitemap", flagship_models="VM75 / PIP1610", price_band="$69-$169", search_anchor="motorola video baby monitor", negative_terms=("razr", "smartphone", "router"), stock_anchor_sku="BM04"),
            ],
            "reference_rivals": [
                _rival_item("Nanit", "nanit.com", site_type="shopify", flagship_models="Nanit Pro Camera", price_band="$249-$399 订阅制", search_anchor="nanit pro baby monitor", stock_anchor_sku="BM04"),
                _rival_item("Owlet", "owletcare.com", site_type="shopify", flagship_models="Dream Sock / Dream Duo", price_band="$299-$399 穿戴血氧", search_anchor="owlet dream duo monitor", stock_anchor_sku="BM08"),
                _rival_item("CuboAi", "getcubo.com", site_type="shopify", flagship_models="CuboAi Plus Smart Monitor", price_band="$199-$299 AI遮脸提醒", search_anchor="cuboai smart baby monitor", stock_anchor_sku="BM04"),
            ],
            "strategy_redlines": {
                "core_advantages": [
                    "智能安全区域检测 (Safe Zone Alert)", "智能哭声检测提醒", "最多 20 人家庭共享查看",
                    "支持 4 摄像头分屏扩展 (多孩家庭)", "VOX 省电模式 20 小时超长续航", "WiFi App + 5寸本地屏双模切换 · 零强制订阅月费",
                ],
                "avoid_weakness_locks": [
                    "禁止主打分辨率画质参数（BM04 为 1080P，避开与 eufy 2K/4K 正面硬拼画质）",
                    "禁止对纯型号词 bm04 单独分配高额冷启动搜索预算（自然搜索资产尚未建立，保留 momcozy camera 高增速入口词）",
                ],
                "cross_sku_routing_rules": [{
                    "trigger_terms": ["breathing", "oxygen", "heart rate", "sock", "owlet", "呼吸监测", "血氧"],
                    "target_sku": "BM08",
                    "rule_note": "生命体征/呼吸监测诉求定向导流至 BM08，严禁在 BM04 素材中暗示呼吸监护功能",
                }],
                "p0_veto_terms": [
                    "prevent SIDS", "prevents SIDS", "sudden infant death", "预防婴儿猝死",
                    "防SIDS", "medical grade monitor", "医疗级监护", "HSA eligible", "FSA eligible",
                ],
                "keyword_entry_notes": "重点拓展 momcozy camera / split screen baby monitor no subscription，严控纯型号词 bm04 冷启动预算。",
            },
        },
    ]


def _builtin_payer_seeds() -> list[dict[str, Any]]:
    domains = [MOMCOZY_ANCHOR["primary_domain"], *MOMCOZY_ANCHOR["eu_domains"]]
    return [
        {"payer_id": "momcozy_official", "payer_name": "Momcozy Official", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": domains, "notes": "Momcozy 全球官方搜索广告主账户"},
        {"payer_id": "momcozy_inc", "payer_name": "Momcozy Inc.", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": domains, "notes": "北美官方认证付费主体"},
        {"payer_id": "hk_lute_tech", "payer_name": "Hong Kong Lute Technology", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": domains, "notes": "香港路特集团官方广告认证主体"},
        {"payer_id": "hk_lute_tech_ltd", "payer_name": "Hong Kong Lute Technology Co., Limited", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": domains, "notes": "Google Ads 实名认证主体"},
        {"payer_id": "sz_lute_innovation", "payer_name": "深圳市路特创新科技有限公司", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": domains, "notes": "路特创新国内母公司认证主体"},
        {"payer_id": "lute_innovation_short", "payer_name": "路特创新", "platform": "ALL", "authorization_type": "OFFICIAL_SELF", "allowed_domains": domains, "notes": "路特创新简称别名"},
    ]


def ensure_category_projects_tables(store: Any = None) -> None:
    now = _now()
    with DB_WRITE_LOCK, _connect_root(store) as con:
        con.execute(f"CREATE TABLE IF NOT EXISTS {CATEGORY_TABLE} (category_id VARCHAR PRIMARY KEY, display_name VARCHAR NOT NULL, own_flagship_skus_json VARCHAR NOT NULL, direct_rivals_json VARCHAR NOT NULL, reference_rivals_json VARCHAR NOT NULL, strategy_redlines_json VARCHAR NOT NULL, is_builtin BOOLEAN DEFAULT FALSE, updated_at TIMESTAMP)")
        con.execute(f"CREATE TABLE IF NOT EXISTS {PAYER_TABLE} (payer_id VARCHAR PRIMARY KEY, payer_name VARCHAR NOT NULL, platform VARCHAR DEFAULT 'ALL', authorization_type VARCHAR NOT NULL, allowed_domains_json VARCHAR NOT NULL, notes VARCHAR, updated_at TIMESTAMP)")
        for item in _builtin_category_seeds():
            con.execute(f"INSERT OR IGNORE INTO {CATEGORY_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [item["category_id"], item["display_name"], json.dumps(item["own_flagship_skus"], ensure_ascii=False), json.dumps(item["direct_rivals"], ensure_ascii=False), json.dumps(item["reference_rivals"], ensure_ascii=False), json.dumps(item["strategy_redlines"], ensure_ascii=False), bool(item["is_builtin"]), now])
        for payer in _builtin_payer_seeds():
            con.execute(f"INSERT OR IGNORE INTO {PAYER_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?)", [payer["payer_id"], payer["payer_name"], payer["platform"], payer["authorization_type"], json.dumps(payer["allowed_domains"], ensure_ascii=False), payer["notes"], now])


def _decode_category_row(row: tuple[Any, ...]) -> dict[str, Any]:
    direct, reference = json.loads(row[3] or "[]"), json.loads(row[4] or "[]")
    return {"category_id": row[0], "display_name": row[1], "own_flagship_skus": json.loads(row[2] or "[]"), "direct_rivals": direct, "reference_rivals": reference, "total_rivals": len(direct) + len(reference), "strategy_redlines": json.loads(row[5] or "{}"), "is_builtin": bool(row[6]), "updated_at": row[7].isoformat() if hasattr(row[7], "isoformat") else str(row[7] or "")}


def list_category_projects(store: Any = None) -> list[dict[str, Any]]:
    ensure_category_projects_tables(store)
    order = {"pump_core": 0, "intimate_bra": 1, "feeding_gear": 2, "baby_monitor_bm04": 3}
    with _connect_root(store) as con:
        rows = con.execute(f"SELECT category_id, display_name, own_flagship_skus_json, direct_rivals_json, reference_rivals_json, strategy_redlines_json, is_builtin, updated_at FROM {CATEGORY_TABLE}").fetchall()
    return sorted([_decode_category_row(r) for r in rows], key=lambda x: (order.get(x["category_id"], 99), x["category_id"]))


def get_category_project(category_id: str, store: Any = None) -> dict[str, Any] | None:
    cid = str(category_id or "").strip().lower()
    if not cid or cid == "all":
        return None
    ensure_category_projects_tables(store)
    with _connect_root(store) as con:
        row = con.execute(f"SELECT category_id, display_name, own_flagship_skus_json, direct_rivals_json, reference_rivals_json, strategy_redlines_json, is_builtin, updated_at FROM {CATEGORY_TABLE} WHERE category_id=?", [cid]).fetchone()
    return _decode_category_row(row) if row else None


def upsert_category_project(payload: dict[str, Any], store: Any = None) -> dict[str, Any]:
    cid = str(payload.get("category_id") or "").strip().lower()
    if not _SLUG_RE.match(cid) or cid == "all":
        raise ValueError("invalid category_id slug")
    display_name = str(payload.get("display_name") or "").strip()
    if not display_name or len(display_name) > 80:
        raise ValueError("display_name is required")
    existing = get_category_project(cid, store)
    skus = payload.get("own_flagship_skus") if payload.get("own_flagship_skus") is not None else (existing["own_flagship_skus"] if existing else [])
    direct_raw = payload.get("direct_rivals") if payload.get("direct_rivals") is not None else (existing["direct_rivals"] if existing else [])
    ref_raw = payload.get("reference_rivals") if payload.get("reference_rivals") is not None else (existing["reference_rivals"] if existing else [])
    direct = [_rival_item(r["brand_name"], r["primary_domain"], **{k: v for k, v in r.items() if k not in {"brand_name", "primary_domain"}}) for r in direct_raw]
    reference = [_rival_item(r["brand_name"], r["primary_domain"], **{k: v for k, v in r.items() if k not in {"brand_name", "primary_domain"}}) for r in ref_raw]
    base_redlines = existing["strategy_redlines"] if existing else {"core_advantages": [], "avoid_weakness_locks": [], "cross_sku_routing_rules": [], "p0_veto_terms": [], "keyword_entry_notes": ""}
    redlines = {**base_redlines, **(payload.get("strategy_redlines") or {})}
    is_builtin = bool(existing["is_builtin"]) if existing else False
    with DB_WRITE_LOCK, _connect_root(store) as con:
        con.execute(f"INSERT OR REPLACE INTO {CATEGORY_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?, ?)", [cid, display_name, json.dumps(skus, ensure_ascii=False), json.dumps(direct, ensure_ascii=False), json.dumps(reference, ensure_ascii=False), json.dumps(redlines, ensure_ascii=False), is_builtin, _now()])
    return get_category_project(cid, store) or {}


def list_official_payers(store: Any = None) -> list[dict[str, Any]]:
    ensure_category_projects_tables(store)
    with _connect_root(store) as con:
        rows = con.execute(f"SELECT payer_id, payer_name, platform, authorization_type, allowed_domains_json, notes, updated_at FROM {PAYER_TABLE} ORDER BY payer_id").fetchall()
    return [{"payer_id": r[0], "payer_name": r[1], "platform": r[2], "authorization_type": r[3], "allowed_domains": json.loads(r[4] or "[]"), "notes": r[5] or "", "updated_at": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6] or "")} for r in rows]


def upsert_official_payer(payload: dict[str, Any], store: Any = None) -> dict[str, Any]:
    ensure_category_projects_tables(store)
    payer_name = str(payload.get("payer_name") or "").strip()
    if not payer_name or len(payer_name) > 160:
        raise ValueError("payer_name is required")
    raw_id = str(payload.get("payer_id") or re.sub(r"[^a-z0-9]+", "_", payer_name.lower()).strip("_") or "payer")
    if not _SLUG_RE.match(raw_id):
        raise ValueError("invalid payer_id")
    platform = str(payload.get("platform") or "ALL").upper()
    auth_type = str(payload.get("authorization_type") or "OFFICIAL_SELF").upper()
    if platform not in VALID_PLATFORMS or auth_type not in VALID_AUTH_TYPES:
        raise ValueError("invalid platform or authorization_type")
    domains = [str(d).strip().lower() for d in (payload.get("allowed_domains") or ["momcozy.com"]) if str(d).strip()]
    if not domains:
        raise ValueError("allowed_domains must not be empty")
    notes = str(payload.get("notes") or "").strip()
    with DB_WRITE_LOCK, _connect_root(store) as con:
        con.execute(f"INSERT OR REPLACE INTO {PAYER_TABLE} VALUES (?, ?, ?, ?, ?, ?, ?)", [raw_id, payer_name, platform, auth_type, json.dumps(domains, ensure_ascii=False), notes, _now()])
    return next(p for p in list_official_payers(store) if p["payer_id"] == raw_id)


def delete_official_payer(payer_id: str, store: Any = None) -> bool:
    ensure_category_projects_tables(store)
    pid = str(payer_id or "").strip().lower()
    with DB_WRITE_LOCK, _connect_root(store) as con:
        if not con.execute(f"SELECT 1 FROM {PAYER_TABLE} WHERE payer_id=?", [pid]).fetchone():
            return False
        con.execute(f"DELETE FROM {PAYER_TABLE} WHERE payer_id=?", [pid])
    return True


def is_verified_official_payer(payer_name: str, *, domain: str | None = None, platform: str = "ALL", store: Any = None) -> bool:
    norm_candidate = _norm_text(payer_name)
    if not norm_candidate:
        return False
    req_platform = str(platform or "ALL").upper()
    host = ""
    if domain:
        parsed = urlsplit(domain if "://" in domain else f"https://{domain}")
        host = (parsed.hostname or "").lower().removeprefix("www.")
        if not host:
            return False
    for payer in list_official_payers(store):
        if _norm_text(payer["payer_name"]) != norm_candidate:
            continue
        if payer["platform"] != "ALL" and req_platform != "ALL" and payer["platform"] != req_platform:
            continue
        if host:
            allowed = [str(d).lower().removeprefix("www.") for d in payer["allowed_domains"]]
            if not any(host == dom or host.endswith("." + dom) for dom in allowed):
                continue
        return True
    return False


def evaluate_category_redlines(text: str, *, category_id: str | None = None, store: Any = None) -> dict[str, Any]:
    project = get_category_project(category_id or "", store)
    if not project:
        return {"category_id": None, "veto_hits": [], "routing_hits": [], "weakness_locks": []}
    norm = _norm_text(text)
    redlines = project.get("strategy_redlines") or {}
    veto_hits = [term for term in redlines.get("p0_veto_terms") or [] if _norm_text(term) and _norm_text(term) in norm]
    routing_hits = [
        {"matched_terms": matched, "target_sku": rule.get("target_sku", ""), "rule_note": rule.get("rule_note", "")}
        for rule in redlines.get("cross_sku_routing_rules") or []
        if (matched := [t for t in rule.get("trigger_terms") or [] if _norm_text(t) and _norm_text(t) in norm])
    ]
    return {"category_id": project["category_id"], "display_name": project["display_name"], "veto_hits": veto_hits, "routing_hits": routing_hits, "weakness_locks": list(redlines.get("avoid_weakness_locks") or [])}


def category_blitz_brands(category_id: str, store: Any = None) -> list[dict[str, Any]]:
    project = get_category_project(category_id, store)
    if not project:
        raise ValueError(f"unknown category_id: {category_id}")
    cid = project["category_id"]
    bg_map = {"pump_core": ("PUMP_CORE", "breast_pump"), "intimate_bra": ("INTIMATE_BRA", "nursing_bra"), "feeding_gear": ("FEEDING_GEAR", "nursing_appliance"), "baby_monitor_bm04": ("BABY_MONITOR", "baby_monitor")}
    battleground, zone = bg_map.get(cid, ("CUSTOM_CATEGORY", "custom_category"))
    default_sku = (project["own_flagship_skus"][0].get("stock_anchor_sku") if project["own_flagship_skus"] else "M5") or "M5"
    combined = [(r, "direct", "P0") for r in project["direct_rivals"]] + [(r, "reference", "P1") for r in project["reference_rivals"]]
    out: list[dict[str, Any]] = []
    for rank, (rival, camp, tier) in enumerate(combined, 1):
        markets_str = str(rival.get("markets") or ("NA+EU" if rival.get("eu_domains") else "NA"))
        out.append({
            "rank": rank, "id": f"{rank:02d}", "brand_id": rival["brand_id"], "name": rival["brand_name"], "brand_name": rival["brand_name"],
            "battleground": battleground, "zone": zone, "priority": tier, "threat_tier": tier, "camp": camp, "category_id": cid,
            "domain": rival["primary_domain"], "primary_domain": rival["primary_domain"], "eu_domains": tuple(rival.get("eu_domains") or ()),
            "markets": tuple(m for m in markets_str.split("+") if m), "anchor": rival.get("search_anchor") or project["display_name"],
            "search_anchor": rival.get("search_anchor") or rival["brand_name"].lower(), "search_alias": rival["brand_name"].lower(),
            "negative_terms": tuple(rival.get("negative_terms") or ()), "stock_anchor_sku": rival.get("stock_anchor_sku") or default_sku,
            "momcozy_counter_line": rival.get("stock_anchor_sku") or default_sku, "display_product_line": project["display_name"],
        })
    return out
