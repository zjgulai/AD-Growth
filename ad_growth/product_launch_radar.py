"""2.1.2 Dual-Source Competitor Product Launch Radar: Shopify /products.json + Sitemap /sitemap.xml
+ optional Exa probe under validate_public_http_url SSRF guard, negative_terms noise filtering,
$220 monthly / $15 daily budget locks, AD_NEW_LP_FIRST_SEEN resonance, Feishu brief & CSV keywords.
"""
from __future__ import annotations

import csv, hashlib, io, json, math, re, urllib.parse, uuid, xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable

from ad_growth import data_hub_store as hub
from ad_growth.category_projects import evaluate_category_redlines, get_category_project
from ad_growth.creative_velocity import analyze_creative_velocity, landing_page_path, normalize_landing_page_url, resolve_velocity_category
from ad_growth.data_router_budget import monthly_budget_exceeded, release_paid_daily_budget, reserve_paid_daily_budget
from ad_growth.db_lock import DB_WRITE_LOCK
from ad_growth.exa_client import search_editorial_and_affiliate_pages
from ad_growth.security import safe_fetch_bytes, validate_public_http_url
from ad_growth.workspace_slots import current_slot

LAUNCH_TABLE = "competitor_launch_events"
FetchFn = Callable[..., Awaitable[tuple[bytes, str]]]
_PRODUCT_PATH_RX = re.compile(r"/(?:products?|p|shop|items?|baby-monitors?|monitors?|breast-pumps?)/([a-z0-9][a-z0-9_-]{2,90})", re.I)
_DEFAULT_BRAND_NEGATIVES: dict[str, tuple[str, ...]] = {
    "eufy": ("robovac", "vacuum", "doorbell", "floodlight", "smart lock", "lawn mower", "scale"),
    "vtech": ("cordless phone", "dect", "landline", "answering system", "toy"),
    "motorola": ("razr", "smartphone", "edge 50", "moto g", "router", "cable modem"),
    "vava": ("dash cam", "projector", "4k laser tv", "usb hub"),
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_launch_radar_table(store: Any) -> None:
    with DB_WRITE_LOCK, store._conn() as con:
        con.execute(
            f"CREATE TABLE IF NOT EXISTS {LAUNCH_TABLE} ("
            "launch_id VARCHAR PRIMARY KEY, workspace_slot VARCHAR, category_id VARCHAR, brand_name VARCHAR, "
            "model_name VARCHAR, price_text VARCHAR, detection_source VARCHAR, source_label VARCHAR, "
            "normalized_url VARCHAR, highlight_note VARCHAR, variant_count_7d INTEGER, "
            "counter_sku VARCHAR, detected_at VARCHAR)"
        )


def _merged_negatives(brand_name: str, explicit: list[str] | tuple[str, ...] | None) -> list[str]:
    out = [str(x).strip().lower() for x in (explicit or ()) if str(x).strip()]
    bl = str(brand_name or "").lower()
    for key, terms in _DEFAULT_BRAND_NEGATIVES.items():
        if key in bl:
            out.extend(t for t in terms if t not in out)
    return out


def matches_negative_noise(text: str, negative_terms: list[str] | tuple[str, ...]) -> str:
    hay = re.sub(r"[-_/]+", " ", str(text or "").lower())
    for term in negative_terms:
        clean = re.sub(r"[-_/]+", " ", str(term or "").strip().lower())
        if clean and clean in hay:
            return clean
    return ""


def _slug_to_title(brand_name: str, slug: str) -> str:
    words = [w.upper() if re.fullmatch(r"[a-z]{1,3}\d{1,4}[a-z]*", w) else w.capitalize() for w in slug.strip("/").split("-") if w]
    title = " ".join(words) or "New Model"
    return title if brand_name.lower().split()[0] in title.lower() else f"{brand_name} {title}"


def parse_shopify_products_payload(
    raw_payload: bytes | str | dict[str, Any], *, base_domain: str, brand_name: str, negative_terms: list[str] | tuple[str, ...] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    data = json.loads(raw_payload.decode("utf-8", errors="replace") if isinstance(raw_payload, (bytes, bytearray)) else raw_payload) if not isinstance(raw_payload, dict) else raw_payload
    products = data.get("products") if isinstance(data, dict) else []
    negs = _merged_negatives(brand_name, list(negative_terms))
    host = base_domain.strip().lower().removeprefix("https://").removeprefix("http://").strip("/")
    kept, filtered = [], []
    for item in (products if isinstance(products, list) else [])[:50]:
        if not isinstance(item, dict):
            continue
        title, handle = str(item.get("title") or "").strip(), str(item.get("handle") or "").strip().strip("/")
        if not title or not handle:
            continue
        tags = ", ".join(item.get("tags") or []) if isinstance(item.get("tags"), list) else str(item.get("tags") or "")
        ptype = str(item.get("product_type") or "")
        hit = matches_negative_noise(f"{title} {handle} {ptype} {tags}", negs)
        if hit:
            filtered.append({"title": title, "matched_negative": hit})
            continue
        variants = item.get("variants") if isinstance(item.get("variants"), list) else []
        raw_price = str((variants[0].get("price") if variants and isinstance(variants[0], dict) else "") or "").strip()
        price_text = f"${float(raw_price):.2f}" if raw_price and re.fullmatch(r"\d+(?:\.\d+)?", raw_price) else (raw_price or "—")
        kept.append({
            "brand_name": brand_name, "model_name": title if brand_name.lower().split()[0] in title.lower() else f"{brand_name} {title}",
            "price_text": price_text, "normalized_url": normalize_landing_page_url(f"https://{host}/products/{handle}"),
            "origin_kind": "shopify_products_json", "published_at": str(item.get("published_at") or item.get("created_at") or ""),
            "highlight_note": f"Shopify 新品接口捕获 ({ptype or '官方独立站上新'})",
        })
    return kept, filtered


def parse_sitemap_products_xml(
    raw_xml: bytes | str, *, base_domain: str, brand_name: str, negative_terms: list[str] | tuple[str, ...] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    xml_text = raw_xml.decode("utf-8", errors="replace") if isinstance(raw_xml, (bytes, bytearray)) else str(raw_xml or "")
    if "<!DOCTYPE" in xml_text.upper() or "<!ENTITY" in xml_text.upper():
        raise ValueError("拒绝包含 DTD/ENTITY 的不安全 Sitemap XML")
    negs = _merged_negatives(brand_name, list(negative_terms))
    kept, filtered, seen = [], [], set()
    for elem in ET.fromstring(xml_text.strip()).iter():
        if not elem.tag.endswith("url"):
            continue
        loc = next((c.text.strip() for c in elem if c.tag.endswith("loc") and c.text), "")
        lastmod = next((c.text.strip() for c in elem if c.tag.endswith("lastmod") and c.text), "")
        norm_url = normalize_landing_page_url(loc) if loc else ""
        path = landing_page_path(norm_url)
        m = _PRODUCT_PATH_RX.search(path)
        if not m or norm_url in seen:
            continue
        seen.add(norm_url)
        hit = matches_negative_noise(f"{path} {m.group(1)}", negs)
        if hit:
            filtered.append({"url": norm_url, "matched_negative": hit})
            continue
        kept.append({"brand_name": brand_name, "model_name": _slug_to_title(brand_name, m.group(1)), "price_text": "—", "normalized_url": norm_url, "origin_kind": "sitemap_xml", "published_at": lastmod, "highlight_note": f"官网 Sitemap 新增商品路径 ({path})"})
    return kept[:50], filtered


def _source_label(code: str) -> str:
    return {"DUAL_SOURCE_CONFIRMED": "官网 Sitemap + 新落地页双命中", "SITE_NEW_ONLY": "官网新品接口命中"}.get(code, "广告新专题页首投")


def _demo_launches(slot: str, cid: str) -> list[dict[str, Any]]:
    ts = "2026-12-18T09:00:00Z"
    specs = (
        [
            ("LAUNCH-PUMP-01", "Eufy Baby", "Eufy Wearable S1 Pro 加热旗舰款", "$349.99", "DUAL_SOURCE_CONFIRMED", "官网 Sitemap + 新落地页双命中", "https://eufy.com/products/eufy-s1-pro", "磁吸充电盒恒温加热，7日内集中上新 22 条变体", 22, "M9"),
            ("LAUNCH-PUMP-02", "Elvie", "Elvie Stride 2 Ultra-Quiet", "$269.99", "SITE_NEW_ONLY", "官网新品接口命中", "https://elvie.com/products/elvie-stride-2", "医用级硅胶软杯升级，独立站刚上架暂未大规模投流", 0, "AIR_1"),
            ("LAUNCH-PUMP-03", "MomMed", "MomMed S21 职场双杯礼盒版", "$129.99", "AD_NEW_LP_FIRST_SEEN", "广告新专题页首投", "https://mommed.com/pages/s21-holiday-bundle", "买赠储奶袋专题落地页首投，主攻性价比人群", 9, "M5"),
        ]
        if cid == "pump_core" else
        [
            ("LAUNCH-BM04-01", "eufy Baby", "eufy Baby Monitor E21", "$229.99", "DUAL_SOURCE_CONFIRMED", "官网 Sitemap + 新落地页双命中", "https://eufy.com/products/eufy-e21", "4K双模，7日内集中上新 24 条变体", 24, "BM04"),
            ("LAUNCH-BM04-02", "VTech", "VTech RM7768HD", "$179.95", "SITE_NEW_ONLY", "官网新品接口命中", "https://vtechphones.com/products/rm7768hd", "7寸屏暂未投流", 0, "BM04"),
            ("LAUNCH-BM04-03", "Nanit", "Nanit Pro 出行礼盒", "$299.00", "AD_NEW_LP_FIRST_SEEN", "广告新专题页首投", "https://nanit.com/pages/nanit-pro-travel-bundle", "便携支架与呼吸带礼盒装，主打假期出行", 8, "BM04"),
        ]
    )
    cols = ("launch_id", "brand_name", "model_name", "price_text", "detection_source", "source_label", "normalized_url", "highlight_note", "variant_count_7d", "counter_sku")
    return [{**dict(zip(cols, s)), "workspace_slot": slot, "category_id": cid, "detected_at": ts} for s in specs]


def _fetch_persisted_launches(store: Any, slot: str, cid: str) -> list[dict[str, Any]]:
    ensure_launch_radar_table(store)
    cols = ("launch_id", "workspace_slot", "category_id", "brand_name", "model_name", "price_text", "detection_source", "source_label", "normalized_url", "highlight_note", "variant_count_7d", "counter_sku", "detected_at")
    with store._conn() as con:
        rows = con.execute(f"SELECT * FROM {LAUNCH_TABLE} WHERE workspace_slot=? AND category_id=? ORDER BY variant_count_7d DESC, detected_at DESC", [slot, cid]).fetchall()
    return [dict(zip(cols, r)) for r in rows]


def list_product_launches(store: Any, *, category_id: str = "baby_monitor_bm04") -> dict[str, Any]:
    slot, cid = current_slot(), resolve_velocity_category(category_id)
    persisted = _fetch_persisted_launches(store, slot, cid)
    mode, items = ("persisted_launches", persisted) if persisted else ("demo_sandbox_benchmark", _demo_launches(slot, cid))
    return {"status": "OK", "workspace_slot": slot, "category_id": cid, "data_source_mode": mode, "launches": items, "total_count": len(items), "dual_confirmed_count": sum(1 for x in items if x["detection_source"] == "DUAL_SOURCE_CONFIRMED")}


async def scan_competitor_launches(
    store: Any, *, category_id: str = "baby_monitor_bm04", targets: list[dict[str, Any]] | None = None,
    use_exa: bool = False, max_cost_usd: float = 0.0, fetcher: FetchFn | None = None,
) -> dict[str, Any]:
    if isinstance(max_cost_usd, bool) or not math.isfinite(float(max_cost_usd or 0.0)) or float(max_cost_usd or 0.0) < 0.0:
        raise ValueError("max_cost_usd 必须为 >= 0 的有限数值")
    slot, cid, now = current_slot(), resolve_velocity_category(category_id), _now_iso()
    fetch = fetcher or safe_fetch_bytes
    proj = get_category_project(cid, store)
    default_sku = ((proj.get("own_flagship_skus") or [{}])[0].get("sku_code") if proj else "BM04") or "BM04"
    rivals = list(targets) if targets is not None else ([*(proj.get("direct_rivals") or []), *(proj.get("reference_rivals") or [])] if proj else [])

    for r in rivals:
        dom = str(r.get("primary_domain") or r.get("domain") or "").strip().removeprefix("https://").removeprefix("http://").strip("/")
        st = str(r.get("site_type") or "shopify").strip().lower()
        validate_public_http_url(str(r.get("probe_url") or (f"https://{dom}/sitemap.xml" if st == "sitemap" else f"https://{dom}/products.json?limit=50")).strip())

    policy = hub.get_policy(store)
    daily_cap, monthly_cap = min(15.0, float(policy.get("daily_workspace_cap_usd", 15.0))), float(policy.get("monthly_workspace_cap_usd", 220.0))
    token: str | None = None
    if use_exa or float(max_cost_usd or 0.0) > 0.0:
        if policy.get("max_cost_zero_lock"):
            return {"status": "BLOCKED_MAX_COST_ZERO_LOCK", "launches_detected": 0, "filtered_negative_count": 0}
        check_amt = max(round(0.007 * max(1, min(5, len(rivals))), 6), 0.004) if use_exa else float(max_cost_usd)
        if monthly_budget_exceeded(store, check_amt, monthly_cap):
            return {"status": "BLOCKED_MONTHLY_BUDGET_CAP", "spend_month_usd": hub.spend_month_usd(store), "monthly_workspace_cap_usd": monthly_cap, "launches_detected": 0}
        token = reserve_paid_daily_budget(store, check_amt, daily_cap, enforce_positive=True)
        if token is None:
            return {"status": "BLOCKED_DAILY_BUDGET_CAP", "spend_today_usd": hub.spend_today_usd(store), "daily_cap_usd": daily_cap, "launches_detected": 0}

    site_hits, filtered_noise, charged_usd = {}, [], 0.0
    try:
        for r in rivals[:10]:
            brand = str(r.get("brand_name") or r.get("brand") or "Competitor").strip()
            dom = str(r.get("primary_domain") or r.get("domain") or "").strip().removeprefix("https://").removeprefix("http://").strip("/")
            st, negs, counter_sku = str(r.get("site_type") or "shopify").strip().lower(), list(r.get("negative_terms") or ()), str(r.get("stock_anchor_sku") or default_sku)
            probe_url = str(r.get("probe_url") or (f"https://{dom}/sitemap.xml" if st == "sitemap" else f"https://{dom}/products.json?limit=50")).strip()
            validate_public_http_url(probe_url)
            raw_bytes, _ = await fetch(probe_url, timeout_sec=12.0, max_bytes=4 * 1024 * 1024, max_redirects=2)
            base_dom = dom or urllib.parse.urlsplit(probe_url).hostname or ""
            kept, noise = parse_sitemap_products_xml(raw_bytes, base_domain=base_dom, brand_name=brand, negative_terms=negs) if (st == "sitemap" or probe_url.lower().endswith(".xml")) else parse_shopify_products_payload(raw_bytes, base_domain=base_dom, brand_name=brand, negative_terms=negs)
            filtered_noise.extend(noise)
            for item in kept:
                site_hits[item["normalized_url"]] = {**item, "counter_sku": counter_sku}
            if use_exa and dom:
                exa_out = await search_editorial_and_affiliate_pages(f"site:{dom} new launch {brand}", mode="lite", num_results=5, include_domains=[dom.split("/")[0]], store=store)
                charged_usd = round(charged_usd + float(exa_out.get("cost_usd") or 0.004), 6)
                for er in exa_out.get("results") or []:
                    nu = normalize_landing_page_url(str(er.get("url") or ""))
                    if nu and not matches_negative_noise(f"{er.get('title', '')} {nu}", _merged_negatives(brand, negs)) and nu not in site_hits:
                        site_hits[nu] = {"brand_name": brand, "model_name": str(er.get("title") or _slug_to_title(brand, landing_page_path(nu))), "price_text": "—", "normalized_url": nu, "origin_kind": "exa_recent_index", "highlight_note": "Exa 近期新收录商品页", "counter_sku": counter_sku}
        if charged_usd > 0.0:
            hub.save_ledger_entry(store, {"run_id": f"launch_{uuid.uuid4().hex[:10]}", "connector_id": "exa_launch_radar", "ts": now, "status": "COMPLETED", "billing_type": "PER_CALL", "cost_usd": charged_usd})
    finally:
        release_paid_daily_budget(token)

    vel = analyze_creative_velocity(store, category_id=cid)
    ad_lps = {x["normalized_lp"]: x for x in (vel.get("lp_concentration") or []) if not x.get("is_own_brand") and x.get("normalized_lp")}
    first_ad_lps = {x["normalized_lp"]: x for x in (vel.get("first_seen_lps") or []) if x.get("normalized_lp")}
    merged_events: list[dict[str, Any]] = []
    for norm_url, s_item in site_hits.items():
        ad_match = ad_lps.get(norm_url) or first_ad_lps.get(norm_url)
        vc, src = (int(ad_match["variant_count_7d"]) if ad_match else 0), ("DUAL_SOURCE_CONFIRMED" if ad_match else "SITE_NEW_ONLY")
        lid = "LAUNCH-" + hashlib.sha256(f"{slot}:{cid}:{norm_url}".encode("utf-8")).hexdigest()[:10].upper()
        note = f"{s_item['highlight_note']}，7日内集中上新 {vc} 条变体" if vc > 0 else f"{s_item['highlight_note']}，暂未投流"
        merged_events.append({"launch_id": lid, "workspace_slot": slot, "category_id": cid, "brand_name": s_item["brand_name"], "model_name": s_item["model_name"], "price_text": s_item["price_text"], "detection_source": src, "source_label": _source_label(src), "normalized_url": norm_url, "highlight_note": note, "variant_count_7d": vc, "counter_sku": s_item["counter_sku"], "detected_at": now})
    for norm_url, ad_item in first_ad_lps.items():
        if norm_url not in site_hits:
            lid = "LAUNCH-" + hashlib.sha256(f"{slot}:{cid}:{norm_url}".encode("utf-8")).hexdigest()[:10].upper()
            vc = int(ad_item.get("variant_count_7d") or 1)
            merged_events.append({"launch_id": lid, "workspace_slot": slot, "category_id": cid, "brand_name": ad_item["brand_name"], "model_name": ad_item.get("sample_headline") or _slug_to_title(ad_item["brand_name"], ad_item["lp_path"].split("/")[-1]), "price_text": "—", "detection_source": "AD_NEW_LP_FIRST_SEEN", "source_label": _source_label("AD_NEW_LP_FIRST_SEEN"), "normalized_url": norm_url, "highlight_note": f"广告历史首次出现新落地页 ({ad_item['lp_path']})，7日变体 {vc} 条", "variant_count_7d": vc, "counter_sku": default_sku, "detected_at": now})

    ensure_launch_radar_table(store)
    if merged_events:
        with DB_WRITE_LOCK, store._conn() as con:
            con.executemany(f"INSERT OR REPLACE INTO {LAUNCH_TABLE} VALUES ({','.join(['?'] * 13)})", [[e[k] for k in ("launch_id", "workspace_slot", "category_id", "brand_name", "model_name", "price_text", "detection_source", "source_label", "normalized_url", "highlight_note", "variant_count_7d", "counter_sku", "detected_at")] for e in merged_events])
    return {"status": "OK", "workspace_slot": slot, "category_id": cid, "launches_detected": len(merged_events), "dual_confirmed_count": sum(1 for e in merged_events if e["detection_source"] == "DUAL_SOURCE_CONFIRMED"), "filtered_negative_count": len(filtered_noise), "filtered_examples": filtered_noise[:10], "charged_cost_usd": charged_usd, "launches": merged_events}


def build_intercept_keyword_pack(store: Any, *, category_id: str = "baby_monitor_bm04", launch_id: str = "") -> dict[str, Any]:
    cid = resolve_velocity_category(category_id)
    items = list_product_launches(store, category_id=cid)["launches"]
    item = next((x for x in items if launch_id.strip() and x["launch_id"] == launch_id.strip()), items[0])
    redlines = (get_category_project(cid, store) or {}).get("strategy_redlines") or {}
    advs = list(redlines.get("core_advantages") or ["高性价比旗舰体验", "免订阅费省心守护"])
    locks = list(redlines.get("avoid_weakness_locks") or [])
    model_clean, brand_clean, sku = re.sub(r"[^\w\s-]", " ", item["model_name"]).strip(), item["brand_name"].strip(), (item.get("counter_sku") or "BM04")
    angle = "5寸双模分屏 · 零强制订阅月费 · 20小时VOX长续航" if cid == "baby_monitor_bm04" else f"{advs[0]} · {advs[1] if len(advs) > 1 else '主力现货迎战'}"
    candidates = [
        (f"{model_clean.lower()} alternative", "PHRASE", "竞品型号替代截流"),
        (f"{model_clean.lower()} vs momcozy", "EXACT", "高意向对比词防御"),
        (f"{brand_clean.lower()} review no subscription", "PHRASE", "免订阅费差异化截流"),
        (f"momcozy {'camera split screen' if cid == 'baby_monitor_bm04' else f'{sku.lower()} wearable pump'}", "EXACT", "自家优势高转化承接"),
    ]
    rows = [
        {"launch_id": item["launch_id"], "competitor_brand": brand_clean, "competitor_model": item["model_name"], "keyword": " ".join(kw.split()), "match_type": mt, "tactical_intent": intent, "momcozy_counter_sku": sku, "compliant_copy_angle": angle, "redline_guard": locks[0] if locks else "已通过 P0 医疗/避短红线校验"}
        for kw, mt, intent in candidates if not evaluate_category_redlines(f"{kw} {angle}", category_id=cid, store=store)["veto_hits"]
    ]
    return {"status": "OK", "workspace_slot": current_slot(), "category_id": cid, "launch": item, "keywords": rows, "keyword_count": len(rows)}


def export_intercept_keywords_csv(store: Any, *, category_id: str = "baby_monitor_bm04", launch_id: str = "") -> bytes:
    pack, buf = build_intercept_keyword_pack(store, category_id=category_id, launch_id=launch_id), io.StringIO()
    cols = ["launch_id", "competitor_brand", "competitor_model", "keyword", "match_type", "tactical_intent", "momcozy_counter_sku", "compliant_copy_angle", "redline_guard"]
    writer = csv.DictWriter(buf, fieldnames=cols)
    writer.writeheader()
    writer.writerows(pack["keywords"])
    return b"\xef\xbb\xbf" + buf.getvalue().encode("utf-8")


async def dispatch_launch_feishu_brief(
    store: Any, *, category_id: str = "baby_monitor_bm04", launch_id: str = "", target_group: str = "merchandising",
    webhook_url: str = "", dry_run: bool = True,
) -> dict[str, Any]:
    cid = resolve_velocity_category(category_id)
    pack = build_intercept_keyword_pack(store, category_id=cid, launch_id=launch_id)
    item = pack["launch"]
    grp_label = "运营组截流敏捷包" if str(target_group or "").strip().lower() in {"ops", "operations", "运营组"} else "选品飞书群新品情报"
    title = f"【{grp_label}】{item['model_name']} ({item['price_text']}) · {item['source_label']}"
    md = f"- 捕获来源: **{item['source_label']}** · 7日广告变体 `{item['variant_count_7d']} 条`\n- 归一化商品页: `{item['normalized_url']}`\n- 核心动态: {item['highlight_note']}\n- 迎战主力 SKU: **{item['counter_sku']}** · 已生成 `{pack['keyword_count']} 组` 合规截流词单"
    card = {"msg_type": "interactive", "card": {"header": {"template": "red" if item["detection_source"] == "DUAL_SOURCE_CONFIRMED" else "blue", "title": {"tag": "plain_text", "content": title}}, "elements": [{"tag": "markdown", "content": md}]}}
    if dry_run or not webhook_url.strip():
        return {"status": "preview_only", "dry_run": True, "target_group": grp_label, "launch": item, "feishu_card": card, "intercept_pack": pack}
    validate_public_http_url(webhook_url.strip())
    body, _ = await safe_fetch_bytes(webhook_url.strip(), method="POST", json_payload=card, max_redirects=1)
    return {"status": "dispatched", "dry_run": False, "target_group": grp_label, "response_preview": body.decode("utf-8", errors="ignore")[:200], "feishu_card": card}
